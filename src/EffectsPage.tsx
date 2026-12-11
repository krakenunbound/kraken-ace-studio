import { watchPreviewAudio } from "./ambientAudio";
import { useEffect, useRef, useState } from "react";
import { openUrl } from "@tauri-apps/plugin-opener";
import { addEffectToStudio, audioUrl, cancelJob, deleteEffect, generateEffect, getEffects, getJob, type AiCapabilityStatus, type EffectProvider, type Job, type Song, type SoundEffect } from "./api";

const ELEVENLABS_KEYS_URL = "https://elevenlabs.io/app/developers/api-keys";

const PRESETS = [
  ["Doorbell", "A clean two-tone residential doorbell chime, close and dry, one complete ding-dong"],
  ["Car pass", "A high-performance sports car races past from left to right, rapid Doppler shift, tire and engine detail"],
  ["Thunder", "A close thunder crack followed by a long rolling storm rumble across a wide open valley"],
  ["Footsteps", "Heavy leather boots walking slowly across an old wooden floor, individual creaks, close perspective"],
  ["Ocean", "Cold ocean waves breaking against dark rocks, foamy retreat, distant wind, natural field recording"],
  ["Impact", "A deep cinematic metal impact with a short sub-bass tail, no music, clean production sound effect"],
] as const;

function clock(value: number) {
  const seconds = Math.max(0, Math.floor(value || 0));
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}

function songFolder(song: Song) {
  return song.folder_name || song.folder.split(/[\\/]/).filter(Boolean).at(-1) || "";
}

type Props = { onPreviewPlay: () => void; ready: boolean; detail: string; cloud?: AiCapabilityStatus; songs: Song[]; onOpenKeys: () => void; onOpenStudio?: (folder: string) => void };

export default function EffectsPage({ onPreviewPlay, ready, detail, cloud, songs, onOpenKeys, onOpenStudio }: Props) {
  const [items, setItems] = useState<SoundEffect[]>([]);
  const [sources, setSources] = useState<Record<string, string>>({});
  const [name, setName] = useState("");
  const [prompt, setPrompt] = useState("");
  const [avoid, setAvoid] = useState("music, speech, singing, narration, clipping, distortion");
  const [duration, setDuration] = useState(5);
  const [seed, setSeed] = useState("");
  const [provider, setProvider] = useState<EffectProvider>("local");
  const [loop, setLoop] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const pending = useRef(false);
  const [job, setJob] = useState<Job | null>(null);
  const [targetSong, setTargetSong] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [playing, setPlaying] = useState<string | null>(null);
  const [currentTime, setCurrentTime] = useState(0);
  const [confirmDelete, setConfirmDelete] = useState<string | null>(null);
  const [addedFolder, setAddedFolder] = useState("");
  const audio = useRef<HTMLAudioElement | null>(null);
  const unwatch = useRef<(() => void) | null>(null);

  const refresh = async () => {
    const response = await getEffects();
    setItems(response.items);
  };

  useEffect(() => { void refresh().catch((reason) => setError(reason.message)); }, []);
  useEffect(() => {
    if (!targetSong && songs[0]) setTargetSong(songFolder(songs[0]));
  }, [songs, targetSong]);
  useEffect(() => {
    void Promise.all(items.map(async (item) => [item.id, await audioUrl(item.url)] as const)).then((pairs) => setSources(Object.fromEntries(pairs)));
  }, [items]);
  useEffect(() => {
    if (!job || ["succeeded", "failed", "cancelled"].includes(job.status)) return;
    const timer = window.setInterval(async () => {
      try {
        const result = await getJob(job.id);
        setJob(result.job);
        if (result.job.status === "succeeded") {
          await refresh();
          setMessage("Sound effect saved to the Effects library.");
        }
      } catch (reason: any) { setError(reason?.message ?? String(reason)); }
    }, 800);
    return () => window.clearInterval(timer);
  }, [job?.id, job?.status]);
  useEffect(() => () => { unwatch.current?.(); audio.current?.pause(); }, []);

  const active = Boolean(job && ["queued", "running"].includes(job.status));
  const isCloud = provider === "elevenlabs";
  const canGenerate = isCloud ? Boolean(cloud?.enabled && cloud.configured && cloud.provider === "elevenlabs") : ready;
  const statusLabel = isCloud
    ? (canGenerate ? "ElevenLabs enabled" : cloud?.configured ? "ElevenLabs disabled" : "ElevenLabs key needed")
    : (ready ? "Stable Audio 3 SFX ready" : "Sound model unavailable");

  function choosePreset(label: string, value: string) {
    setName(label); setPrompt(value); setMessage(""); setError("");
  }

  async function start() {
    if (!canGenerate || prompt.trim().length < 3 || active || pending.current) return;
    pending.current = true;
    setSubmitting(true);
    setMessage(""); setError("");
    try {
      const common = { prompt: prompt.trim(), name: name.trim(), duration };
      const response = await generateEffect(isCloud
        ? { ...common, provider: "elevenlabs", loop }
        : { ...common, provider: "local", negative_prompt: avoid.trim(), seed: seed ? Number(seed) : null });
      setJob(response.job);
    } catch (reason: any) { setError(reason?.message ?? String(reason)); }
    finally { pending.current = false; setSubmitting(false); }
  }

  function stopPreview() {
    unwatch.current?.(); unwatch.current = null;
    if (audio.current) { audio.current.pause(); audio.current.currentTime = 0; }
    setPlaying(null); setCurrentTime(0);
  }

  function togglePreview(item: SoundEffect) {
    if (playing === item.id) { stopPreview(); return; }
    stopPreview();
    const player = new Audio();
    player.crossOrigin = "anonymous";
    player.src = sources[item.id];
    unwatch.current = watchPreviewAudio(player);
    audio.current = player;
    player.ontimeupdate = () => setCurrentTime(player.currentTime);
    player.onplay = onPreviewPlay;
    player.onended = () => { if (audio.current === player) stopPreview(); };
    setPlaying(item.id); setCurrentTime(0);
    void player.play().catch((reason) => { if (audio.current === player) { setError(reason.message); stopPreview(); } });
  }

  async function addToStudio(item: SoundEffect) {
    if (!targetSong) return;
    setMessage(""); setError("");
    try {
      await addEffectToStudio(item.id, targetSong);
      const song = songs.find((candidate) => songFolder(candidate) === targetSong);
      setAddedFolder(targetSong);
      setMessage(`“${item.name}” added as a new Studio track${song ? ` in “${song.title}”` : ""}. Open Studio to place the ${item.duration.toFixed(1)}s clip.`);
    } catch (reason: any) { setError(reason?.message ?? String(reason)); }
  }

  async function remove(item: SoundEffect) {
    try {
      if (playing === item.id) stopPreview();
      await deleteEffect(item.id); setConfirmDelete(null); await refresh();
      setMessage(`“${item.name}” removed from the Effects library.`);
    } catch (reason: any) { setError(reason?.message ?? String(reason)); }
  }

  return <section className="effects-page main-view active">
    <header className="effects-hero">
      <div><h1>Effects</h1><p>Generate sound effects with Stable Audio or ElevenLabs, then add them to a Studio session.</p></div>
      <span className={`effects-engine ${canGenerate ? "ready" : "blocked"}`}><i />{statusLabel}</span>
    </header>

    <div className="effects-layout">
      <section className="effects-generator">
        <div className="eyebrow">CREATE AN EFFECT</div><h2>Describe the sound</h2>
        <label>Generator<select value={provider} disabled={submitting || active}
          onChange={event => { setProvider(event.target.value === "elevenlabs" ? "elevenlabs" : "local"); setError(""); setMessage(""); }}>
          <option value="local">Stable Audio 3 Small SFX · Local</option>
          <option value="elevenlabs">ElevenLabs SFX v3 · Cloud</option>
        </select>{isCloud && <small>Generating sends your sound description to ElevenLabs and uses account credits.</small>}</label>
        {isCloud && <div className="effect-provider-setup">
          {!canGenerate && <button type="button" onClick={onOpenKeys}>{cloud?.configured ? "Enable ElevenLabs in Keys" : "Set up ElevenLabs in Keys"}</button>}
          <details><summary>ElevenLabs setup</summary>
            <p>Get a key with Sound Effects access from the <a href={ELEVENLABS_KEYS_URL} target="_blank" rel="noreferrer" onClick={event => {
              if ("__TAURI_INTERNALS__" in window) {
                event.preventDefault();
                void openUrl(ELEVENLABS_KEYS_URL).catch(reason => setError(String(reason)));
              }
            }}>ElevenLabs API keys page</a>. In Studio, open Keys → Sound effects, paste the key, enable cloud generation and save.</p>
            <p><strong>Optional CLI setup</strong><br />Add ElevenLabs to my project: run <code>npx -y @elevenlabs/cli@latest onboard init</code> and follow what it prints.</p>
          </details>
        </div>}
        <div className="effect-presets">{PRESETS.map(([label, value]) => <button type="button" key={label} onClick={() => choosePreset(label, value)}>{label}</button>)}</div>
        <label>Name <input value={name} maxLength={80} onChange={(event) => setName(event.target.value)} placeholder="Optional library name" /></label>
        <label>Sound description <textarea rows={7} value={prompt} maxLength={1000} onChange={(event) => setPrompt(event.target.value)} placeholder="A heavy oak door slams in a stone hallway, close perspective, natural reverberation…" /></label>
        {!isCloud && <label>Avoid <input value={avoid} maxLength={500} onChange={(event) => setAvoid(event.target.value)} /><small>Negative guidance sent directly to Stable Audio.</small></label>}
        <label>Length <div className="range-row"><input type="range" min="0.5" max="30" step="0.5" value={duration} onChange={(event) => setDuration(Number(event.target.value))} /><b>{duration.toFixed(1)}s</b></div></label>
        {isCloud
          ? <label className="effect-loop"><input type="checkbox" checked={loop} onChange={event => setLoop(event.target.checked)} /> Generate a seamless loop</label>
          : <label>Seed <input inputMode="numeric" value={seed} onChange={(event) => setSeed(event.target.value.replace(/\D/g, ""))} placeholder="Random each time" /></label>}
        {job && <div className={`job-banner effect-job ${job.status}`}><div><strong>{job.phase}</strong><span>{job.error || `${Math.round(job.progress * 100)}%`}</span></div><div className="progress"><i style={{ width: `${Math.round(job.progress * 100)}%` }} /></div></div>}
        <div className="effect-create-actions"><button className="primary" disabled={!canGenerate || prompt.trim().length < 3 || submitting || active} onClick={() => void start()}>{active || submitting ? "Generating sound…" : isCloud ? "Generate with ElevenLabs" : "Generate effect"}</button>{active && <button className="danger" onClick={() => void cancelJob(job!.id)}>Cancel</button>}</div>
        {!isCloud && !ready && <div className="truth-note">{detail}</div>}
      </section>

      <section className="effects-library">
        <div className="effects-library-head"><div><div className="eyebrow">EFFECT LIBRARY</div><h2>Your sounds</h2></div><label>Send effects to<select value={targetSong} onChange={(event) => setTargetSong(event.target.value)}><option value="">Choose a song…</option>{songs.map((song) => <option value={songFolder(song)} key={song.id}>{song.title}</option>)}</select></label></div>
        {message && <div className="effect-message">{message}{addedFolder && onOpenStudio && <button type="button" className="open-studio-button" onClick={() => onOpenStudio(addedFolder)}>Open Studio</button>}</div>}{error && <div className="error">{error}</div>}
        {!items.length && <div className="empty"><strong>No sound effects yet</strong><span>Generate a sound on the left. It will be saved here—not in Songs.</span></div>}
        <div className="effect-grid">{items.map((item) => <article className={`effect-card ${playing === item.id ? "playing" : ""}`} key={item.id}>
          <button className="effect-play" onClick={() => togglePreview(item)} aria-label={`${playing === item.id ? "Stop" : "Play"} ${item.name}`}>{playing === item.id ? "■" : "▶"}</button>
          <div className="effect-copy"><strong>{item.name}</strong><p>{item.prompt}</p><span>{item.provider === "elevenlabs" ? "ElevenLabs" : "Stable Audio"} · {item.duration.toFixed(1)} sec{item.loop ? " · loop" : ""}{item.seed != null ? ` · seed ${item.seed}` : ""} · {item.created_at}</span>{playing === item.id && <div className="effect-playback"><i style={{ width: `${Math.min(100, currentTime / item.duration * 100)}%` }} /><b>{clock(currentTime)} / {clock(item.duration)}</b></div>}</div>
          <div className="effect-actions"><button disabled={!targetSong} onClick={() => void addToStudio(item)}>Add to Studio</button><a href={sources[item.id]} download={`${item.name}.wav`}>WAV</a><button className="effect-delete" onClick={() => setConfirmDelete(item.id)}>Delete</button></div>
          {confirmDelete === item.id && <div className="effect-confirm"><span>Remove this effect?</span><button onClick={() => setConfirmDelete(null)}>Keep</button><button className="danger" onClick={() => void remove(item)}>Delete</button></div>}
        </article>)}</div>
      </section>
    </div>
  </section>;
}
