import { isTemplateLyric, type StylePreset } from "./flashPresets";
import { FLASH_TEXT_LIMIT, briefError, flashTextLength, lyricsHaveWords } from "./createForm";
import { useEffect, useRef, useState } from "react";
import { watchPreviewAudio } from "./ambientAudio";
import { assistWriting, type Job, type Song } from "./api";

export type EasyPack = { idea: string; title: string; description: string; lyrics: string; instrumental: boolean; language: string;
  bpm?: number; keyscale?: string; timesignature?: string | number };

type TemplateCard = StylePreset & { name: string };

const STARTERS = [
  { label: "I want to write a song for someone", idea: "A personal song for someone I care about. Warm, specific, and singable." },
  { label: "A song for a wedding, graduation, or special day", idea: "A song for a wedding, graduation, or other special day. Uplifting, memorable, and sincere." },
  { label: "Silky R&B — smooth vibes, late night mood", idea: "Silky contemporary R&B. Smooth late-night mood, warm bass, intimate vocal." },
];

type Props = {
  templates: TemplateCard[];
  writingConfigured: boolean;
  writingLyrics: boolean;
  engineReady: boolean;
  generating: boolean;
  job: Job | null;
  coverSrc?: string;
  song?: Song | null;
  audioSrc?: string;
  onNeedKeys: () => void;
  onCreate: (pack: EasyPack, onDrafted?: (words: string) => void) => Promise<void>;
  onOpenCustom: (pack: EasyPack) => void;
  onOpenLibrary: (song: Song) => void;
  onOpenStudio: (song: Song) => void;
};

function EasyPlayer({ src, title, cover, onEnded }: { src: string; title: string; cover?: string; onEnded: () => void }) {
  const audio = useRef<HTMLAudioElement>(null);
  const [playing, setPlaying] = useState(false);
  const [current, setCurrent] = useState(0);
  const [total, setTotal] = useState(0);
  useEffect(() => {
    const element = audio.current;
    if (!element) return;
    const onTime = () => setCurrent(element.currentTime || 0);
    const onMeta = () => setTotal(Number.isFinite(element.duration) ? element.duration : 0);
    const onPlay = () => setPlaying(true);
    const onPause = () => setPlaying(false);
    const unwatch = watchPreviewAudio(element);
    element.addEventListener("timeupdate", onTime);
    element.addEventListener("loadedmetadata", onMeta);
    element.addEventListener("durationchange", onMeta);
    element.addEventListener("play", onPlay);
    element.addEventListener("pause", onPause);
    return () => {
      element.removeEventListener("timeupdate", onTime);
      element.removeEventListener("loadedmetadata", onMeta);
      element.removeEventListener("durationchange", onMeta);
      element.removeEventListener("play", onPlay);
      element.removeEventListener("pause", onPause);
      unwatch();
    };
  }, [src]);
  const stamp = (value: number) => `${Math.floor(value / 60)}:${String(Math.floor(value % 60)).padStart(2, "0")}`;
  return (
    <div className="easy-player">
      {cover && <img src={cover} alt="" />}
      <div className="easy-player-body">
        <strong>{title}</strong>
        <div className="easy-player-row">
          <button type="button" className="easy-play" onClick={() => { const element = audio.current; if (!element) return; if (element.paused) void element.play(); else element.pause(); }}>{playing ? "Ⅱ" : "▶"}</button>
          <span>{stamp(current)}</span>
          <input type="range" min={0} max={Math.max(total, 0.01)} step={0.01} value={Math.min(current, Math.max(total, 0.01))} onChange={(event) => { const element = audio.current; if (!element) return; element.currentTime = Number(event.target.value); setCurrent(Number(event.target.value)); }} />
          <span>{stamp(total)}</span>
        </div>
      </div>
      <audio ref={audio} crossOrigin="anonymous" src={src} onEnded={() => { setPlaying(false); setCurrent(0); onEnded(); }} />
    </div>
  );
}

export default function EasyCreate({ templates, writingConfigured, writingLyrics, engineReady, generating, job, coverSrc, song, audioSrc, onNeedKeys, onCreate, onOpenCustom, onOpenLibrary, onOpenStudio }: Props) {
  const [idea, setIdea] = useState("");
  const [lyricSource, setLyricSource] = useState<"instrumental" | "own" | "writer">("instrumental");
  const [ownLyrics, setOwnLyrics] = useState("");
  const [language, setLanguage] = useState("en");
  const [allTemplates, setAllTemplates] = useState(false);
  const submitLock = useRef(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [userLine, setUserLine] = useState("");
  const [pack, setPack] = useState<EasyPack | null>(null);

  async function submit(raw: string) {
    const text = raw.trim();
    if (!text || submitLock.current || generating) return;
    const invalid = briefError(text, lyricSource === "own" ? ownLyrics : "");
    if (invalid) { setError(invalid); return; }
    const needsWriter = lyricSource === "writer" || (lyricSource === "own" && !lyricsHaveWords(ownLyrics));
    if (needsWriter && !writingConfigured) {
      onNeedKeys();
      return;
    }
    if (!engineReady) {
      setError("The local Flash engine needs setup. Open System for details.");
      return;
    }
    setError("");
    submitLock.current = true;
    setUserLine(text);
    setPack(null);
    setBusy(true);
    try {
      let next: EasyPack = { language, idea: text, title: text.slice(0, 64), description: text, lyrics: lyricSource === "own" ? ownLyrics.trim() : "", instrumental: lyricSource === "instrumental" };
      if (lyricSource === "writer") {
        const result = await assistWriting({ action: "generate", idea: text, random: false, language });
        if (!lyricsHaveWords(result.lyrics ?? "") || !result.description?.trim()) throw new Error("The writer returned an incomplete draft. Try again.");
        next = { language, idea: text, title: result.title.trim(), description: [...text].length > FLASH_TEXT_LIMIT ? text : result.description.trim(), lyrics: result.lyrics.trim(), instrumental: false,
          bpm: result.bpm, keyscale: result.keyscale, timesignature: result.timesignature };
      }
      setPack(next);
      setIdea(text);
      await onCreate(next, keepDraft);
    } catch (reason: any) {
      setError(reason?.message ?? String(reason));
    } finally {
      submitLock.current = false;
      setBusy(false);
    }
  }

  function keepDraft(words: string) {
    setPack(current => current ? { ...current, lyrics: words } : current);
    setOwnLyrics(words);
  }

  function useTemplate(card: TemplateCard) {
    setIdea(card.caption);
    setLyricSource(card.instrumental ? "instrumental" : "own");
    if (isTemplateLyric(ownLyrics)) {
      setLanguage(card.language ?? "en");
      setOwnLyrics(card.lyrics ?? "");
    }
    setAllTemplates(false);
  }

  function startOver() {
    setUserLine("");
    setPack(null);
    setError("");
  }

  return (
    <div className="easy-mode">
      <div className="easy-copy">
        <h1>Create with ACE Studio</h1>
        <p>Describe the sound for ACE Music v1 Flash. Choose vocals to sing your own words or have your Writing provider draft them.</p>
      </div>

      {!userLine && !busy && (
        <>
          <div className="easy-starters">
            {STARTERS.map((item) => (
              <button type="button" key={item.label} className="easy-starter" onClick={() => { setIdea(item.idea); if (isTemplateLyric(ownLyrics)) { setOwnLyrics(""); setLanguage("en"); } }}>
                <span>{item.label}</span><i>→</i>
              </button>
            ))}
          </div>
          <div className="easy-templates-head">
            <strong>Start with a template</strong>{" "}
            <button type="button" onClick={() => setAllTemplates(!allTemplates)}>{allTemplates ? "Show fewer" : `See all ${templates.length}`}</button>
          </div>
          <div className="easy-templates">
            {(allTemplates ? templates : templates.slice(0, 6)).map((card) => (
              <button type="button" key={card.name} className="easy-template" onClick={() => useTemplate(card)}>
                <img src={card.art} alt="" />
                <span>
                  <b>{card.name}</b>
                  <small>{card.mood}</small>
                </span>
              </button>
            ))}
          </div>
        </>
      )}

      {(userLine || busy || pack) && (
        <div className="easy-thread">
          {userLine && <div className="easy-bubble user">{userLine}</div>}
          {(busy || generating) && (
            <div className="easy-pending">
              <div className="easy-skeleton"><i /><span>{writingLyrics ? "Writing lyrics…" : busy && lyricSource === "writer" && !pack ? "Writing the song" : job?.phase || "Sending to Flash"}</span></div>
            </div>
          )}
          {pack && !busy && (
            <div className="easy-reply">
              {song && audioSrc && job?.status === "succeeded" && (
                <EasyPlayer src={audioSrc} title={song.title || pack.title} cover={coverSrc} onEnded={() => undefined} />
              )}
              {coverSrc && job?.status !== "succeeded" && <img className="easy-cover" src={coverSrc} alt="" />}
              {pack.title && <h3>{pack.title}</h3>}
              {pack.description && <pre className="easy-brief">{pack.description}</pre>}
              {pack.lyrics && <pre className="easy-lyrics">{pack.lyrics}</pre>}
              <div className="easy-reply-actions">
                <button type="button" disabled={generating} onClick={() => onOpenCustom(pack)}>Open in Custom</button>
                {song && job?.status === "succeeded" && <button type="button" onClick={() => onOpenLibrary(song)}>Open in Library</button>}
                {song && job?.status === "succeeded" && <button type="button" className="primary" onClick={() => void onOpenStudio(song)}>Open in Studio</button>}
                {job?.status === "succeeded" && <button type="button" className="easy-new" disabled={generating || !engineReady} onClick={() => void onCreate(pack, keepDraft)}>Make another</button>}
                {job?.status !== "succeeded" && <button type="button" className="primary" disabled={generating || !engineReady} onClick={() => void onCreate(pack, keepDraft)}>{generating ? "Creating…" : "Create song"}</button>}
              </div>
            </div>
          )}
        </div>
      )}

      {error && <div className="error">{error}</div>}

      <form className="easy-dock" onSubmit={(event) => { event.preventDefault(); void submit(idea); }}>
        <label>Music caption<textarea
          rows={2}
          value={idea}
          disabled={busy || generating}
          onChange={(event) => setIdea(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.shiftKey) {
              event.preventDefault();
              void submit(idea);
            }
          }}
          placeholder={userLine ? "Send again for another take, or change the idea…" : "A techno song about my dog Charlie the Pug…"}
        /></label>
        {flashTextLength(idea, lyricSource === "own" ? ownLyrics : "") > FLASH_TEXT_LIMIT && <small>Studio keeps the full description and selects phrases for the Flash caption.</small>}
        <label>Vocals<select value={lyricSource} disabled={busy || generating} onChange={event => setLyricSource(event.target.value as typeof lyricSource)}>
          <option value="instrumental">Instrumental</option><option value="own">Vocal song</option><option value="writer">Use configured AI writer</option>
        </select></label>
        {lyricSource === "own" && <label>Lyrics<textarea rows={3} value={ownLyrics} disabled={busy || generating} onChange={event => setOwnLyrics(event.target.value)} placeholder="Enter words to sing, or leave blank to write from your caption." />
          {!lyricsHaveWords(ownLyrics) && <small>{writingConfigured ? "Create song uses your Writing provider to write lyrics from the caption." : "Enter lyrics or enable a Writing key for automatic lyrics."}</small>}</label>}
        <div className="easy-dock-foot">
          {(userLine || pack) && <button type="button" className="easy-reset" disabled={busy || generating} onClick={startOver}>
            <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3.2 3.2A6.2 6.2 0 0 1 13 5.5M12.8 12.8A6.2 6.2 0 0 1 3 10.5" /><path d="M13 2.2v3.4H9.6M3 13.8V10.4h3.4" /></svg>
            Start over
          </button>}
          {pack && job?.status === "succeeded" && <button type="button" className="easy-new" disabled={generating || !engineReady} onClick={() => void onCreate(pack, keepDraft)}>Make another</button>}
          <span className="spacer" />
          <button type="submit" className="easy-send" disabled={busy || generating || !idea.trim()} aria-label="Create song">↑</button>
        </div>
      </form>
    </div>
  );
}
