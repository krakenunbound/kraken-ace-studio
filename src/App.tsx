import { useEffect, useMemo, useRef, useState } from "react";
import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import "./App.css";
import AmbientBackdrop from "./AmbientBackdrop";
import { watchAmbientAudio } from "./ambientAudio";
import { openUrl } from "@tauri-apps/plugin-opener";
import { STYLE_PRESETS } from "./flashPresets";
import FlashPreview from "./FlashPreview";
import acousticBluegrassArt from "./assets/templates/acoustic-bluegrass.webp";
import afrobeatsSunsetArt from "./assets/templates/afrobeats-sunset.webp";
import ambientTranceArt from "./assets/templates/ambient-trance.webp";
import brazilianPhonkArt from "./assets/templates/brazilian-phonk.webp";
import cinematicAltRockArt from "./assets/templates/cinematic-alt-rock.webp";
import darkSynthPopArt from "./assets/templates/dark-synth-pop.webp";
import deepHouseRelaxArt from "./assets/templates/deep-house-relax.webp";
import heroicAnimeOpeningArt from "./assets/templates/heroic-anime-opening.webp";
import lofiStudyBeatsArt from "./assets/templates/lofi-study-beats.webp";
import modernMetalArt from "./assets/templates/modern-metal.webp";
import nordicRitualFolkArt from "./assets/templates/nordic-ritual-folk.webp";
import synthwaveArt from "./assets/templates/synthwave.webp";
import Logs from "./Logs";
import KeysDrawer from "./KeysDrawer";
import SongStudio from "./SongStudio";
import RadioPage, { type RadioControls } from "./RadioPage";
import KaraokeLyrics from "./KaraokeLyrics";
import EffectsPage from "./EffectsPage";
import VoiceProfilesPanel from "./VoiceProfilesPanel";
import EasyCreate, { type EasyPack } from "./EasyCreate";
import { DEFAULT_LYRICS, EMPTY_VOICE_SLOTS, defaultCreateForm, isCreateFormDirty, SAMPLE_DESCRIPTION, FLASH_TEXT_LIMIT, flashTextLength, preparePastedLyrics, lyricsHaveWords, type ScoreMode, type VoiceSlots } from "./createForm";
import type { VoiceProfile } from "./voiceProfiles";
import { addSongToPlaylist, assistWriting, audioUrl, cancelJob, clearMemory, convertAudio, createPlaylist, createWorkspace, deletePlaylist, deleteSong, deleteWorkspace, downloadUrl, ensureLyrics, extractStems, generate, getJob, getLibrary, getPlaylists, getStatus, getVoiceProfiles, getWorkspaces, moveSongToWorkspace, openOutputs, openSongFolder, rateSong, refreshModels, regenerateCover, removeSongFromPlaylist, saveAiKeys, synchronizeLyrics, updateSong, uploadSongCover, videoStudioUrl, type Job, type Playlist, type Song, type Status, type TimedLyrics, type Workspace } from "./api";

const SAMPLE = SAMPLE_DESCRIPTION;
const DRAWER_LABELS = { logs: "Logs", keys: "Keys", system: "System", job: "Job", details: "Details" } as const;
type Drawer = keyof typeof DRAWER_LABELS;
function normalizeMetre(value?: string | number | null) {
  return value == null ? "" : String(value).split("/")[0].trim();
}
const LYRIC_LANGUAGES = [
  ["en", "English"], ["is", "Icelandic / Old Norse approximation"], ["es", "Spanish"], ["fr", "French"],
  ["de", "German"], ["it", "Italian"], ["pt", "Portuguese"], ["nl", "Dutch"], ["sv", "Swedish"],
  ["no", "Norwegian"], ["da", "Danish"], ["fi", "Finnish"], ["pl", "Polish"], ["uk", "Ukrainian"],
  ["ru", "Russian"], ["ja", "Japanese"], ["ko", "Korean"], ["zh", "Chinese"], ["ar", "Arabic"], ["hi", "Hindi"],
] as const;

const TEMPLATE_ART: Record<string, string> = {
  "Cinematic alt rock": cinematicAltRockArt,
  "Dark synth-pop": darkSynthPopArt,
  "Nordic ritual folk": nordicRitualFolkArt,
  "Ambient trance": ambientTranceArt,
  "Modern metal": modernMetalArt,
  Synthwave: synthwaveArt,
  "Acoustic bluegrass": acousticBluegrassArt,
  "Deep house relax": deepHouseRelaxArt,
  "Brazilian phonk": brazilianPhonkArt,
  "Lo-fi study beats": lofiStudyBeatsArt,
  "Heroic anime opening": heroicAnimeOpeningArt,
  "Afrobeats sunset": afrobeatsSunsetArt,
};
const LYRIC_SECTION = /^\s*\[[^\]\n]+\]\s*$/m;

function splitCaptionAndLyrics(text: string): { description: string; lyrics: string } {
  const body = text.trim();
  const match = body.match(LYRIC_SECTION);
  if (!match || match.index == null) {
    return /global metadata/i.test(body) ? { description: body, lyrics: "" } : { description: "", lyrics: body };
  }
  const before = body.slice(0, match.index).trim();
  const after = body.slice(match.index).trim();
  if (/global metadata|vocal details|^arrangement\b/im.test(before)) return { description: before, lyrics: after };
  return { description: "", lyrics: body };
}

function unwrapWriting(raw: string): { lyrics: string; title: string; description: string } {
  const text = raw.trim().replace(/^```(?:json|text)?\s*/i, "").replace(/\s*```$/, "").trim();
  const grab = (name: string) => {
    const match = text.match(new RegExp(`"${name}"\\s*:\\s*"((?:\\\\.|[^"\\\\])*)"`, "s"));
    if (!match) return "";
    try { return JSON.parse(`"${match[1]}"`) as string; }
    catch { return match[1].replace(/\\n/g, "\n").replace(/\\"/g, '"'); }
  };
  let lyrics = grab("lyrics");
  let title = grab("title");
  if (!lyrics) {
    const titled = text.match(/^title\s*:\s*(.+)\n+([\s\S]+)$/i);
    if (titled) { title = titled[1].trim().replace(/^"|"$/g, ""); lyrics = titled[2].trim(); }
    else lyrics = text;
  }
  const split = splitCaptionAndLyrics(lyrics);
  return { lyrics: split.lyrics, title, description: split.description };
}

function songFolderName(song: Song) {
  return song.folder_name || song.folder.split(/[\\/]/).filter(Boolean).at(-1) || "";
}

function stemLabel(file: string) {
  const stem = file.replace(/\.wav$/i, "");
  if (stem === "no_vocals") return "Instrumental";
  if (stem === "other") return "Other instruments";
  return stem.charAt(0).toUpperCase() + stem.slice(1);
}

function jobClock(seconds: number) {
  const whole = Math.max(0, Math.floor(seconds));
  const hours = Math.floor(whole / 3600);
  const minutes = Math.floor((whole % 3600) / 60);
  const remainder = whole % 60;
  return hours ? `${hours}:${String(minutes).padStart(2, "0")}:${String(remainder).padStart(2, "0")}` : `${minutes}:${String(remainder).padStart(2, "0")}`;
}

function elapsedLabel(job: Job) {
  return jobClock((job.finished_at ?? Date.now() / 1000) - job.created_at);
}

function remainingLabel(job: Job) {
  if (job.status !== "running" || job.eta_seconds == null || job.eta_seconds <= 0) return "";
  const time = jobClock(Math.ceil(job.eta_seconds));
  if (job.kind === "flash") {
    if (job.phase.includes("thumbnail")) return `About ${time} for cover art`;
    if (job.phase.startsWith("Loading") || job.phase.startsWith("Warming")) return `About ${time} for warm-up`;
    if (job.phase.startsWith("Rendering")) return `About ${time} to render planned length`;
  }
  return `About ${time} for this stage`;
}

// Track length, from the duration measured off the finished WAV.
function trackLength(seconds?: number) {
  if (!seconds || !Number.isFinite(seconds) || seconds <= 0) return "";
  const total = Math.round(seconds);
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")}`;
}

function timingLabel(job: Job) {
  if (job.status === "queued") return `${elapsedLabel(job)} in queue`;
  if (job.status !== "running") return "";
  const remaining = remainingLabel(job);
  return `${elapsedLabel(job)} elapsed${remaining ? ` · ${remaining}` : ""}`;
}

function playbackTime(value: number) {
  if (!Number.isFinite(value) || value < 0) return "0:00";
  const seconds = Math.floor(value);
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}

function SongVisualizer({ src, timedLyrics, onEnded }: { src: string; timedLyrics?: TimedLyrics | null; onEnded: () => void }) {
  const audio = useRef<HTMLAudioElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const [isPlaying, setIsPlaying] = useState(true);
  const [currentTime, setCurrentTime] = useState(0);
  const [totalTime, setTotalTime] = useState(0);
  const [volume, setVolume] = useState(1);
  const [lyricsVisible, setLyricsVisible] = useState(() => localStorage.getItem("music3-lyrics-visible") !== "false");
  const hasTimedLyrics = Boolean(timedLyrics?.lines?.length);
  useEffect(() => {
    const element = audio.current; const surface = canvas.current;
    if (!element || !surface) return;
    type CapturableAudio = HTMLAudioElement & { captureStream?: () => MediaStream; mozCaptureStream?: () => MediaStream };
    let context: AudioContext | null = null; let analyser: AnalyserNode | null = null; let source: MediaStreamAudioSourceNode | null = null;
    let unwatch: (() => void) | undefined;
    let data = new Uint8Array(64); const paint = surface.getContext("2d"); let frame = 0;
    const beginAnalysis = async () => {
      if (context) { if (context.state === "suspended") await context.resume(); return; }
      const capturable = element as CapturableAudio;
      const stream = capturable.captureStream?.() ?? capturable.mozCaptureStream?.();
      if (!stream?.getAudioTracks().length) return;
      context = new AudioContext(); analyser = context.createAnalyser(); analyser.fftSize = 128; analyser.smoothingTimeConstant = 0.78;
      source = context.createMediaStreamSource(stream); source.connect(analyser); data = new Uint8Array(analyser.frequencyBinCount);
      unwatch = watchAmbientAudio(analyser, () => element.paused || element.muted ? 0 : element.volume);
      await context.resume();
    };
    const draw = () => {
      frame = requestAnimationFrame(draw); analyser?.getByteFrequencyData(data);
      const ratio = window.devicePixelRatio || 1; const width = surface.clientWidth; const height = surface.clientHeight;
      if (surface.width !== width * ratio || surface.height !== height * ratio) { surface.width = width * ratio; surface.height = height * ratio; paint?.setTransform(ratio, 0, 0, ratio, 0, 0); }
      if (!paint) return; paint.clearRect(0, 0, width, height);
      const bars = 42; const gap = 3; const barWidth = Math.max(2, (width - gap * (bars - 1)) / bars);
      const gradient = paint.createLinearGradient(0, height, width, 0); gradient.addColorStop(0, "#55e6ee"); gradient.addColorStop(.58, "#7d65f4"); gradient.addColorStop(1, "#b654ff"); paint.fillStyle = gradient;
      for (let index = 0; index < bars; index += 1) { const sample = data[Math.floor(index * data.length / bars)] / 255; const barHeight = Math.max(2, sample * height); paint.fillRect(index * (barWidth + gap), height - barHeight, barWidth, barHeight); }
    };
    element.addEventListener("playing", beginAnalysis); draw();
    if (!element.paused) void beginAnalysis();
    return () => { element.removeEventListener("playing", beginAnalysis); cancelAnimationFrame(frame); unwatch?.(); source?.disconnect(); analyser?.disconnect(); if (context) void context.close(); };
  }, [src]);
  useEffect(() => {
    const element = audio.current; if (!element) return;
    const updateTime = () => setCurrentTime(element.currentTime || 0);
    const updateDuration = () => setTotalTime(Number.isFinite(element.duration) ? element.duration : 0);
    const playingNow = () => setIsPlaying(true); const pausedNow = () => setIsPlaying(false);
    let animationFrame = 0;
    const followPlayback = () => { if (!element.paused) setCurrentTime(element.currentTime || 0); animationFrame = requestAnimationFrame(followPlayback); };
    element.addEventListener("timeupdate", updateTime); element.addEventListener("durationchange", updateDuration); element.addEventListener("loadedmetadata", updateDuration); element.addEventListener("play", playingNow); element.addEventListener("pause", pausedNow);
    animationFrame = requestAnimationFrame(followPlayback);
    return () => { cancelAnimationFrame(animationFrame); element.removeEventListener("timeupdate", updateTime); element.removeEventListener("durationchange", updateDuration); element.removeEventListener("loadedmetadata", updateDuration); element.removeEventListener("play", playingNow); element.removeEventListener("pause", pausedNow); };
  }, [src]);
  const togglePlayback = () => { const element = audio.current; if (!element) return; if (element.paused) void element.play(); else element.pause(); };
  const stopPlayback = () => { const element = audio.current; if (!element) return; element.pause(); element.currentTime = 0; setCurrentTime(0); setIsPlaying(false); };
  const seek = (value: number) => { const element = audio.current; if (!element) return; element.currentTime = value; setCurrentTime(value); };
  const changeVolume = (value: number) => { const element = audio.current; if (!element) return; element.volume = value; setVolume(value); };
  const toggleLyrics = () => setLyricsVisible((visible) => { const next = !visible; localStorage.setItem("music3-lyrics-visible", String(next)); return next; });
  return <div className={`song-visualizer ${lyricsVisible && hasTimedLyrics ? "lyrics-visible" : "lyrics-hidden"}`}>
    {lyricsVisible && <KaraokeLyrics lyrics={timedLyrics} currentTime={currentTime} />}
    <canvas ref={canvas} />
    <div className="song-transport">
      <button className="transport-play" aria-label={isPlaying ? "Pause" : "Play"} title={isPlaying ? "Pause" : "Play"} onClick={togglePlayback}>{isPlaying ? "Ⅱ" : "▶"}</button>
      <button className="transport-stop" aria-label="Stop and return to the beginning" title="Stop and return to 0:00" onClick={stopPlayback}>■</button>
      <button className={`transport-lyrics ${lyricsVisible && hasTimedLyrics ? "active" : ""}`} disabled={!hasTimedLyrics} aria-label={`${lyricsVisible ? "Hide" : "Show"} synchronized lyrics`} aria-pressed={lyricsVisible && hasTimedLyrics} title={hasTimedLyrics ? `${lyricsVisible ? "Hide" : "Show"} synchronized lyrics` : "This song has no synchronized lyrics"} onClick={toggleLyrics}>Lyrics</button>
      <time>{playbackTime(currentTime)}</time>
      <input className="transport-seek" aria-label="Song position" type="range" min="0" max={Math.max(totalTime, 0.01)} step="0.01" value={Math.min(currentTime, Math.max(totalTime, 0.01))} onChange={(event) => seek(Number(event.target.value))} style={{ "--seek": `${totalTime ? (currentTime / totalTime) * 100 : 0}%` } as React.CSSProperties} />
      <time>{playbackTime(totalTime)}</time>
      <span className="transport-volume-icon" aria-hidden="true">VOL</span>
      <input className="transport-volume" aria-label="Volume" type="range" min="0" max="1" step="0.01" value={volume} onChange={(event) => changeVolume(Number(event.target.value))} style={{ "--volume": `${volume * 100}%` } as React.CSSProperties} />
    </div>
    <audio ref={audio} autoPlay crossOrigin="anonymous" src={src} onEnded={() => { setIsPlaying(false); setCurrentTime(0); onEnded(); }} />
  </div>;
}

export default function App() {
  const [status, setStatus] = useState<Status | null>(null);
  const [songs, setSongs] = useState<Song[]>([]);
  const [playlists, setPlaylists] = useState<Playlist[]>([]);
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [librarySection, setLibrarySection] = useState<"songs" | "playlists" | "workspaces" | "projects">("songs");
  const [activePlaylistId, setActivePlaylistId] = useState<string | null>(null);
  const [activeWorkspaceId, setActiveWorkspaceId] = useState<string | null>(null);
  const [collectionDialog, setCollectionDialog] = useState<"playlist" | "workspace" | null>(null);
  const [collectionName, setCollectionName] = useState("");
  const [title, setTitle] = useState("");
  const [artist, setArtist] = useState(() => localStorage.getItem("music3-default-artist") || "");
  const [album, setAlbum] = useState("");
  const [genre, setGenre] = useState("");
  const [description, setDescription] = useState(SAMPLE);
  const [lyrics, setLyrics] = useState(DEFAULT_LYRICS);
  const [englishTranslation, setEnglishTranslation] = useState("");
  const [lyricsLanguage, setLyricsLanguage] = useState("en");
  const [instrumental, setInstrumental] = useState(false);
  const [duration, setDuration] = useState(120);
  const [autoDuration, setAutoDuration] = useState(true);
  const [bpm, setBpm] = useState("");
  const [keyscale, setKeyscale] = useState("");
  const [metre, setMetre] = useState("");
  const [scoreMode, setScoreMode] = useState<ScoreMode>("compose");
  const [score, setScore] = useState("");
  const [previewActive, setPreviewActive] = useState(false);
  const previewActiveRef = useRef(false);
  const submitLock = useRef(false);
  const [createStage, setCreateStage] = useState<"writing" | "submitting" | null>(null);
  const latestDraftInput = useRef({ title, description, lyrics, instrumental });
  latestDraftInput.current = { title, description, lyrics, instrumental };
  const [generationJob, setGenerationJob] = useState<Job | null>(null);
  const [utilityJob, setUtilityJob] = useState<Job | null>(null);
  const [error, setError] = useState("");
  const [serviceReachable, setServiceReachable] = useState(true);
  const [playing, setPlaying] = useState<string | null>(null);
  const [expandedStems, setExpandedStems] = useState<string | null>(null);
  const [audioSources, setAudioSources] = useState<Record<string, string>>({});
  const [coverSources, setCoverSources] = useState<Record<string, string>>({});
  const [openMenu, setOpenMenu] = useState<string | null>(null);
  const [openSongSubmenu, setOpenSongSubmenu] = useState<string | null>(null);
  const [songMenuPosition, setSongMenuPosition] = useState<{ left: number; top: number; maxHeight: number; side: "left" | "right" } | null>(null);
  const [editingSong, setEditingSong] = useState<Song | null>(null);
  const [editTitle, setEditTitle] = useState("");
  const [editArtist, setEditArtist] = useState("");
  const [editAlbum, setEditAlbum] = useState("");
  const [editGenre, setEditGenre] = useState("");
  const [editYear, setEditYear] = useState("");
  const [editTrackNumber, setEditTrackNumber] = useState("");
  const [editCoverDirection, setEditCoverDirection] = useState("");
  const [editDescription, setEditDescription] = useState("");
  const [editLyrics, setEditLyrics] = useState("");
  const [editTranslation, setEditTranslation] = useState("");
  const [editLyricsLanguage, setEditLyricsLanguage] = useState("en");
  const [deleteTargets, setDeleteTargets] = useState<Song[]>([]);
  const [deleteError, setDeleteError] = useState("");
  const [selectedSongIds, setSelectedSongIds] = useState<string[]>([]);
  const [bulkMenu, setBulkMenu] = useState<"playlist" | "workspace" | "download" | null>(null);
  const [attachSelection, setAttachSelection] = useState(false);
  const [coverTarget, setCoverTarget] = useState<Song | null>(null);
  const [coverDirection, setCoverDirection] = useState("");
  const [stemTarget, setStemTarget] = useState<Song | null>(null);
  const [stemMode, setStemMode] = useState<"2" | "4" | "6">("6");
  const [libraryBusy, setLibraryBusy] = useState(false);
  const [radioVisited, setRadioVisited] = useState(false);
  const radioControls = useRef<RadioControls>(null);

  function pauseMusic() {
    setPlaying(null);
    radioControls.current?.pause();
  }

  const [studioView, setStudioView] = useState<"create" | "library" | "radio" | "effects">("create");
  const [createMode, setCreateMode] = useState<"easy" | "custom">(() => (localStorage.getItem("ace-create-mode") === "custom" ? "custom" : "easy"));
  const [lyricAssist, setLyricAssist] = useState<{ source: "create" | "edit"; mode: "generate" | "optimize"; lyricsOnly: boolean } | null>(null);
  const [lyricIdea, setLyricIdea] = useState("");
  const [lyricPreview, setLyricPreview] = useState("");
  const [lyricPlan, setLyricPlan] = useState<Pick<EasyPack, "bpm" | "keyscale" | "timesignature">>({});
  const [lyricPreviewTitle, setLyricPreviewTitle] = useState("");
  const [lyricPreviewDescription, setLyricPreviewDescription] = useState("");
  const [lyricBusy, setLyricBusy] = useState(false);
  const [lyricError, setLyricError] = useState("");
  const [refreshingModels, setRefreshingModels] = useState(false);
  const [drawer, setDrawer] = useState<Drawer | null>(null);
  const [selectedSongId, setSelectedSongId] = useState<string | null>(null);
  const [editorSong, setEditorSong] = useState<Song | null>(null);
  const [editorSource, setEditorSource] = useState("");
  const [videoTool, setVideoTool] = useState<{ song: Song; url: string } | null>(null);
  const lyricsField = useRef<HTMLTextAreaElement>(null);
  const coverUploadInput = useRef<HTMLInputElement>(null);
  const [leftDrawerWidth, setLeftDrawerWidth] = useState(() => Number(localStorage.getItem("music3-left-drawer-width")) || 420);
  const [promptHelpOpen, setPromptHelpOpen] = useState(false);
  const [templatesOpen, setTemplatesOpen] = useState(false);
  const [moreOptions, setMoreOptions] = useState(false);
  const [lockedSeed, setLockedSeed] = useState("");
  const [captionDraft, setCaptionDraft] = useState("");
  const [arrangementDraft, setArrangementDraft] = useState("");
  const [productionDraft, setProductionDraft] = useState("");
  const [downloadNotice, setDownloadNotice] = useState("");
  const downloadNoticeTimer = useRef<number | null>(null);
  const [voiceProfiles, setVoiceProfiles] = useState<VoiceProfile[]>([]);
  const [voiceSlots, setVoiceSlots] = useState<VoiceSlots>({ ...EMPTY_VOICE_SLOTS });
  const [voiceSnapshots, setVoiceSnapshots] = useState<VoiceProfile[]>([]);
  const [confirmClear, setConfirmClear] = useState(false);

  function showDownloadNotice(filename: string) {
    if (downloadNoticeTimer.current != null) window.clearTimeout(downloadNoticeTimer.current);
    setDownloadNotice(`Download started — ${filename} is being saved to your Downloads folder.`);
    downloadNoticeTimer.current = window.setTimeout(() => setDownloadNotice(""), 4200);
  }

  useEffect(() => () => {
    if (downloadNoticeTimer.current != null) window.clearTimeout(downloadNoticeTimer.current);
  }, []);

  async function refresh() {
    const [nextStatus, library, playlistData, workspaceData, voices] = await Promise.all([
      getStatus(), getLibrary(), getPlaylists(), getWorkspaces(),
      getVoiceProfiles(true).catch(() => ({ items: [] as VoiceProfile[] })),
    ]);
    setServiceReachable(true);
    setStatus(nextStatus); setSongs(library.items); setPlaylists(playlistData.items); setWorkspaces(workspaceData.items); setVoiceProfiles(voices.items);
    const active = nextStatus.jobs.filter((item) => ["queued", "running"].includes(item.status));
    const restoredGeneration = active.find((item) => item.kind === "flash");
    const restoredUtility = active.find((item) => item.kind !== "flash");
    if (restoredGeneration) setGenerationJob(restoredGeneration);
    if (restoredUtility) setUtilityJob(restoredUtility);
  }

  function beginDrawerResize(event: React.PointerEvent) {
    event.preventDefault();
    const startX = event.clientX;
    const startWidth = leftDrawerWidth;
    const maximum = Math.max(360, Math.min(960, window.innerWidth - 110));
    let finalWidth = startWidth;
    document.body.classList.add("resizing-drawer");
    const move = (moveEvent: PointerEvent) => {
      const delta = moveEvent.clientX - startX;
      finalWidth = Math.max(320, Math.min(maximum, startWidth + delta));
      setLeftDrawerWidth(finalWidth);
    };
    const stop = () => {
      window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", stop);
      document.body.classList.remove("resizing-drawer");
      localStorage.setItem("music3-left-drawer-width", String(Math.round(finalWidth)));
    };
    window.addEventListener("pointermove", move); window.addEventListener("pointerup", stop, { once: true });
  }

  useEffect(() => {
    let stopped = false;
    const boot = async () => {
      if ("__TAURI_INTERNALS__" in window) {
        const startupError = await invoke<string | null>("sidecar_error").catch(() => null);
        if (startupError) setError(`The local ACE Studio service could not start: ${startupError}`);
      }
      for (let i = 0; i < 40 && !stopped; i += 1) {
        try { await refresh(); return; } catch { await new Promise((resolve) => setTimeout(resolve, 500)); }
      }
    };
    void boot();
    const timer = window.setInterval(() => void getStatus().then((next) => { setStatus(next); setServiceReachable(true); }).catch(() => setServiceReachable(false)), 3000);
    return () => { stopped = true; window.clearInterval(timer); };
  }, []);

  useEffect(() => {
    const receiveVideoStudioEvent = (event: MessageEvent) => {
      if (event.data?.type === "kraken-audio:video-studio-playback") pauseMusic();
      if (event.data?.type === "codex-song-studio-refresh-library" || event.data?.type === "codex-song-studio-cover-art-updated") void refresh();
    };
    window.addEventListener("message", receiveVideoStudioEvent);
    return () => window.removeEventListener("message", receiveVideoStudioEvent);
  }, []);

  useEffect(() => {
    if (!("__TAURI_INTERNALS__" in window)) return;
    const restarted = listen("sidecar-restarted", () => { setError("The local service restarted. Any active generation stopped."); setGenerationJob(null); setUtilityJob(null); void refresh(); });
    const failed = listen<string>("sidecar-error", (event) => setError(`The local ACE Studio service could not start: ${event.payload}`));
    return () => { void restarted.then((stop) => stop()); void failed.then((stop) => stop()); };
  }, []);

  useEffect(() => {
    if (!generationJob || ["succeeded", "failed", "cancelled"].includes(generationJob.status)) return;
    const timer = window.setInterval(async () => {
      try {
        const result = await getJob(generationJob.id); setGenerationJob(result.job);
        if (result.job.status === "succeeded") { await refresh(); if (createMode !== "easy" && !previewActiveRef.current) setStudioView("library"); }
      } catch {
        void getStatus().then((next) => {
          setStatus(next);
          if (!next.jobs.some((item) => item.id === generationJob.id)) {
            setGenerationJob({ ...generationJob, status: "failed", phase: "Generation interrupted", error: "The local service no longer has this job. You can start another song." });
          }
        }).catch(() => undefined);
      }
    }, 1500);
    return () => window.clearInterval(timer);
  }, [generationJob?.id, generationJob?.status, createMode]);

  useEffect(() => {
    if (!utilityJob || ["succeeded", "failed", "cancelled"].includes(utilityJob.status)) return;
    const timer = window.setInterval(async () => {
      try {
        const result = await getJob(utilityJob.id); setUtilityJob(result.job);
        if (result.job.status === "succeeded") await refresh();
      } catch {
        void getStatus().then((next) => {
          setStatus(next);
          if (!next.jobs.some((item) => item.id === utilityJob.id)) {
            setUtilityJob({ ...utilityJob, status: "failed", phase: "Task interrupted", error: "The local service no longer has this task." });
          }
        }).catch(() => undefined);
      }
    }, 1500);
    return () => window.clearInterval(timer);
  }, [utilityJob?.id, utilityJob?.status]);

  useEffect(() => {
    void Promise.all(songs.map(async (song) => [song.id, await audioUrl(song.audio_url)] as const)).then((pairs) => setAudioSources(Object.fromEntries(pairs)));
    void Promise.all(songs.filter((song) => song.cover_url).map(async (song) => [song.id, await audioUrl(song.cover_url!)] as const)).then((pairs) => setCoverSources(Object.fromEntries(pairs)));
  }, [songs]);

  useEffect(() => {
    if (!editingSong) return;
    const latest = songs.find((song) => song.id === editingSong.id);
    if (!latest || latest.cover_url === editingSong.cover_url) return;
    setEditingSong((current) => current && current.id === latest.id ? { ...current, cover_url: latest.cover_url, cover_error: latest.cover_error } : current);
  }, [songs, editingSong?.id, editingSong?.cover_url]);

  useEffect(() => {
    const dismiss = (event: PointerEvent) => {
      if (!(event.target instanceof Element) || !event.target.closest("[data-song-menu]")) { setOpenMenu(null); setOpenSongSubmenu(null); setSongMenuPosition(null); }
      if (!(event.target instanceof Element) || !event.target.closest("[data-bulk-bar]")) setBulkMenu(null);
    };
    const escape = (event: KeyboardEvent) => {
      if (event.key === "Escape") { setOpenMenu(null); setOpenSongSubmenu(null); setSongMenuPosition(null); setExpandedStems(null); setEditingSong(null); setDeleteTargets([]); setBulkMenu(null); setCoverTarget(null); setStemTarget(null); setLyricAssist(null); setDrawer(null); setEditorSong(null); setVideoTool(null); setPromptHelpOpen(false); setTemplatesOpen(false); }
    };
    window.addEventListener("pointerdown", dismiss);
    window.addEventListener("keydown", escape);
    return () => { window.removeEventListener("pointerdown", dismiss); window.removeEventListener("keydown", escape); };
  }, []);

  function toggleSongMenu(songId: string, button: HTMLButtonElement) {
    if (openMenu === songId) { setOpenMenu(null); setOpenSongSubmenu(null); setSongMenuPosition(null); return; }
    setDrawer(null);
    const rect = button.getBoundingClientRect();
    const menuWidth = 220; const gap = 9; const edge = 10;
    const estimatedHeight = Math.min(520, Math.max(180, window.innerHeight - 76));
    const opensRight = window.innerWidth - rect.right >= menuWidth + gap + edge;
    const left = opensRight ? rect.right + gap : Math.max(edge, rect.left - menuWidth - gap);
    const desiredTop = rect.top + rect.height / 2 - estimatedHeight / 2;
    const top = Math.max(66, Math.min(desiredTop, window.innerHeight - estimatedHeight - edge));
    setOpenSongSubmenu(null); setSongMenuPosition({ left, top, maxHeight: Math.max(180, window.innerHeight - top - edge), side: opensRight ? "right" : "left" }); setOpenMenu(songId);
  }

  useEffect(() => {
    if (!openMenu) return;
    const closeForViewportMove = (event: Event) => {
      if (event.target instanceof Element && event.target.closest(".song-menu")) return;
      setOpenMenu(null); setOpenSongSubmenu(null); setSongMenuPosition(null);
    };
    window.addEventListener("resize", closeForViewportMove);
    document.addEventListener("scroll", closeForViewportMove, true);
    return () => { window.removeEventListener("resize", closeForViewportMove); document.removeEventListener("scroll", closeForViewportMove, true); };
  }, [openMenu]);

  const ready = Boolean(status?.model.ready && status?.service.online && serviceReachable);
  const blocker = !serviceReachable
    ? "The local ACE Studio service stopped answering. Close extra Studio windows, then reopen this app."
    : (status?.service.detail ?? "Connecting to the local studio…");
  const gpu = status?.gpu;
  const modelSize = status ? (status.model.size_bytes / 1024 ** 3).toFixed(1) : "0.0";
  const activeJobs = useMemo(() => status?.jobs.filter((item) => ["queued", "running"].includes(item.status)).length ?? 0, [status]);
  const selectedSong = songs.find((song) => song.id === selectedSongId) ?? null;
  const activeEditorSong = editorSong ? (songs.find((song) => song.id === editorSong.id) ?? editorSong) : null;
  const cancellableGeneration = generationJob && ["queued", "running"].includes(generationJob.status) ? generationJob : null;
  const displayJob = utilityJob && ["queued", "running"].includes(utilityJob.status) ? utilityJob : generationJob ?? utilityJob;
  const activePlaylist = playlists.find((item) => item.id === activePlaylistId) ?? null;
  const activeWorkspace = workspaces.find((item) => item.id === activeWorkspaceId) ?? null;
  const librarySongs = librarySection === "projects" ? songs.filter((song) => Boolean(song.studio || song.studio_imports?.length || song.studio_mixes?.length)) : librarySection === "playlists" && activePlaylist ? songs.filter((song) => activePlaylist.song_ids.includes(song.id)) : librarySection === "workspaces" && activeWorkspace ? songs.filter((song) => activeWorkspace.song_ids.includes(song.id)) : songs;
  useEffect(() => { setSelectedSongIds([]); setBulkMenu(null); }, [librarySection, activePlaylistId, activeWorkspaceId]);
  const showLibrarySongs = librarySection === "songs" || librarySection === "projects" || Boolean(activePlaylist) || Boolean(activeWorkspace);
  const writing = status?.ai?.writing;
  const writingConfigured = Boolean(writing?.configured);
  const writingEnabled = Boolean(writing?.enabled);

  const writerReady = writingConfigured && writingEnabled;
  const needsVocalLyrics = !instrumental && !lyricsHaveWords(lyrics);

  function openLyricAssist(source: "create" | "edit", mode: "generate" | "optimize", lyricsOnly = false) {
    const currentLyrics = source === "edit" ? editLyrics : lyrics;
    if (mode === "optimize" && !currentLyrics.replace(/\[[^\]]+\]/g, "").trim()) {
      setError("Write or paste some lyrics first, then Optimize.");
      return;
    }
    if (!writingConfigured) {
      setDrawer("keys");
      setError("Save a Writing key in KEYS, then use Write song.");
      return;
    }
    setLyricError(""); setLyricPlan({}); setLyricPreview(""); setLyricPreviewTitle(""); setLyricPreviewDescription("");
    setLyricIdea(mode === "generate" ? (source === "create" ? description : editDescription) : "");
    setLyricAssist({ source, mode, lyricsOnly });
    const cleaned = unwrapWriting(currentLyrics);
    if (cleaned.lyrics && (/"lyrics"\s*:/.test(currentLyrics) || cleaned.description)) {
      setLyricPreview(cleaned.lyrics);
      setLyricPreviewTitle(cleaned.title);
      setLyricPreviewDescription(cleaned.description);
    }
  }

  async function runLyricAssist(random = false) {
    if (!lyricAssist) return;
    setLyricBusy(true); setLyricError("");
    try {
      if (writingConfigured && !writingEnabled) {
        await saveAiKeys({ capabilities: { writing: { enabled: true, provider: writing?.provider || "gemini" } } });
        await refresh();
      }
      const sourceCreate = lyricAssist.source === "create";
      const existing = unwrapWriting(sourceCreate ? lyrics : editLyrics);
      const result = await assistWriting({
        action: lyricAssist.mode === "optimize" ? "optimize" : "generate",
        random: lyricAssist.mode === "generate" && random,
        idea: lyricIdea,
        title: sourceCreate ? title : editTitle,
        description: (sourceCreate ? description : editDescription) || existing.description,
        lyrics: existing.lyrics || (sourceCreate ? lyrics : editLyrics),
        language: sourceCreate ? lyricsLanguage : editLyricsLanguage,
        voice_slots: sourceCreate ? (instrumental ? undefined : voiceSlots) : editingSong?.voice_slots,
        voice_snapshots: sourceCreate ? voiceSnapshots : editingSong?.voice_snapshots,
      });
      const cleaned = unwrapWriting(result.lyrics || "");
      if (!lyricsHaveWords(cleaned.lyrics)) throw new Error("The writer returned no words to sing. Try another draft.");
      setLyricPreview(cleaned.lyrics);
      setLyricPlan({ bpm: result.bpm, keyscale: result.keyscale, timesignature: result.timesignature });
      setLyricPreviewTitle((result.title || cleaned.title || "").trim());
      setLyricPreviewDescription((result.description || cleaned.description || "").trim());
    } catch (reason: any) {
      setLyricError(reason?.message ?? String(reason));
    } finally { setLyricBusy(false); }
  }

  function applyLyricAssist() {
    if (!lyricAssist || !lyricsHaveWords(lyricPreview)) return;
    const cleaned = unwrapWriting(lyricPreview);
    const nextTitle = (lyricPreviewTitle || cleaned.title).trim();
    const nextDescription = (lyricPreviewDescription || cleaned.description).trim();
    if (lyricAssist.source === "edit") {
      setEditLyrics(cleaned.lyrics);
      if (nextTitle) setEditTitle(nextTitle);
      if (nextDescription) setEditDescription(nextDescription);
    } else if (lyricAssist.lyricsOnly) {
      setLyrics(cleaned.lyrics);
    } else {
      setLyrics(cleaned.lyrics);
      if (lyricPlan.bpm != null) setBpm(String(lyricPlan.bpm));
      if (lyricPlan.keyscale) setKeyscale(lyricPlan.keyscale);
      if (lyricPlan.timesignature) setMetre(normalizeMetre(lyricPlan.timesignature));
      if (nextTitle) setTitle(nextTitle);
      if (nextDescription) setDescription(nextDescription);
    }
    setLyricAssist(null);
  }

  function applyEasyPack(pack: EasyPack) {
    setTitle(pack.title); setDescription(pack.description); setLyrics(pack.lyrics);
    setInstrumental(pack.instrumental); setEnglishTranslation(""); setLyricsLanguage("en");
    setBpm(pack.bpm?.toString() ?? ""); setKeyscale(pack.keyscale ?? "");
    setMetre(normalizeMetre(pack.timesignature));
    setScoreMode("compose"); setScore(""); setAutoDuration(true); setLockedSeed("");
    setVoiceSlots({ ...EMPTY_VOICE_SLOTS }); setVoiceSnapshots([]);
  }

  async function createSong(pack?: EasyPack, onDrafted?: (words: string) => void) {
    if (submitLock.current || (generationJob && ["queued", "running"].includes(generationJob.status))) return;
    submitLock.current = true;
    setCreateStage("submitting");
    setError("");
    try {
      const caption = (pack?.description ?? description).trim();
      const noVocals = pack?.instrumental ?? instrumental;
      let sung = noVocals ? "" : (pack?.lyrics ?? lyrics).trim();
      if (!caption) throw new Error("Describe the music before creating a song.");
      if (flashTextLength(caption, sung) > FLASH_TEXT_LIMIT) throw new Error("Shorten the caption or lyrics to fit 4,096 characters.");
      const seed = pack || !lockedSeed ? null : Number(lockedSeed);
      if (seed !== null && (!Number.isSafeInteger(seed) || seed > 4294967295)) throw new Error("Choose a seed between 0 and 4294967295.");
      if (!pack && bpm && (Number(bpm) <= 0 || Number(bpm) > 300)) throw new Error("Choose a tempo up to 300 BPM.");
      if (!pack && scoreMode === "follow" && !score.trim()) throw new Error("Paste an ABC score or choose a different score option.");
      if (!noVocals && !lyricsHaveWords(sung)) {
        if (!writerReady) {
          throw new Error("Enter lyrics or save a Writing key and enable Writing in Keys to generate lyrics automatically.");
        }
        setCreateStage("writing");
        const draft = await assistWriting({
          action: "draft_lyrics", title: pack?.title ?? title, description: caption, lyrics: sung,
          language: pack ? "en" : lyricsLanguage, duration: pack || autoDuration ? undefined : duration,
          voice_slots: pack ? undefined : voiceSlots, voice_snapshots: pack ? undefined : voiceSnapshots,
        });
        sung = draft.lyrics.trim();
        if (!lyricsHaveWords(sung)) throw new Error("The writer returned no words to sing. Try again or enter your own lyrics.");
        if (pack) {
          onDrafted?.(sung);
        } else {
          const current = latestDraftInput.current;
          if (current.title === title && current.description === description && current.lyrics === lyrics && !current.instrumental) {
            setLyrics(sung);
          }
        }
        if (flashTextLength(caption, sung) > FLASH_TEXT_LIMIT) throw new Error("Shorten the drafted lyrics to fit the 4,096-character Flash limit.");
        setCreateStage("submitting");
      }
      const cleanArtist = artist.trim();
      localStorage.setItem("music3-default-artist", cleanArtist);
      const result = await generate({
        title: (pack?.title ?? title).trim() || "Untitled Song", artist: cleanArtist, album: pack ? "" : album.trim(),
        genre: pack ? "" : genre.trim(), description: caption, lyrics: sung, instrumental: noVocals,
        lyrics_language: pack ? "en" : lyricsLanguage, english_translation: noVocals || pack ? "" : englishTranslation,
        duration: pack || autoDuration ? 600 : duration, auto_duration: Boolean(pack || autoDuration), seed,
        voice_slots: noVocals || pack ? EMPTY_VOICE_SLOTS : voiceSlots,
        voice_snapshots: noVocals || pack ? [] : voiceSnapshots,
        bpm: pack ? pack.bpm ?? null : bpm ? Number(bpm) : null,
        keyscale: pack ? pack.keyscale ?? "" : keyscale.trim(),
        timesignature: pack ? Number(normalizeMetre(pack.timesignature)) || null : Number(metre) || null,
        abc: Boolean(pack || scoreMode !== "off"), score: !pack && scoreMode === "follow" ? score.trim() : "",
      });
      setGenerationJob(result.job);
    } catch (reason: any) { setError(reason?.message ?? String(reason)); }
    finally { submitLock.current = false; setCreateStage(null); }
  }

  function choosePreset(name: string) {
    const preset = STYLE_PRESETS[name];
    setInstrumental(Boolean(preset.instrumental));
    setDescription(preset.caption);
    setTemplatesOpen(false);
  }

  function openCaptionBuilder() {
    setCaptionDraft(description); setArrangementDraft(""); setProductionDraft(""); setPromptHelpOpen(true);
  }

  function createFormSnapshot() {
    return {
      title, artist, album, genre, description, lyrics, englishTranslation, lyricsLanguage,
      instrumental, duration, autoDuration, bpm, keyscale, metre, scoreMode, score, lockedSeed, voiceSlots,
    };
  }

  function applyCreateDefaults() {
    const next = defaultCreateForm(localStorage.getItem("music3-default-artist") || "");
    setTitle(next.title); setArtist(next.artist); setAlbum(next.album); setGenre(next.genre);
    setDescription(next.description); setLyrics(next.lyrics); setEnglishTranslation(next.englishTranslation);
    setLyricsLanguage(next.lyricsLanguage); setInstrumental(next.instrumental); setDuration(next.duration);
    setAutoDuration(next.autoDuration); setBpm(next.bpm); setKeyscale(next.keyscale); setMetre(next.metre);
    setScoreMode(next.scoreMode); setScore(next.score); setLockedSeed(next.lockedSeed);
    setVoiceSlots({ ...next.voiceSlots }); setVoiceSnapshots([]);
    setMoreOptions(false); setConfirmClear(false);
  }

  function requestClearForm() {
    if (isCreateFormDirty(createFormSnapshot(), localStorage.getItem("music3-default-artist") || "")) {
      setConfirmClear(true);
      return;
    }
    applyCreateDefaults();
  }

  function insertLyricDirection(tag: string) {
    const field = lyricsField.current;
    const start = field?.selectionStart ?? lyrics.length;
    const end = field?.selectionEnd ?? start;
    const before = lyrics.slice(0, start);
    const after = lyrics.slice(end);
    const prefix = before && !before.endsWith("\n") ? "\n" : "";
    const suffix = after && !after.startsWith("\n") ? "\n" : "";
    const inserted = `${prefix}[${tag}]\n${suffix}`;
    setLyrics(before + inserted + after);
    window.setTimeout(() => { field?.focus(); field?.setSelectionRange(start + inserted.length, start + inserted.length); }, 0);
  }

  function formatCurrentLyrics() {
    setLyrics(preparePastedLyrics(lyrics));
    window.setTimeout(() => lyricsField.current?.focus(), 0);
  }

  async function openOutputFolder() {
    const song = selectedSong;
    if (song) {
      try { await openSongFolder(songFolderName(song)); return; }
      catch (reason: any) { setError(reason?.message ?? String(reason)); }
    }
    try { await openOutputs(); }
    catch {
      try { await invoke<string>("open_outputs_folder"); }
      catch (reason: any) { setError(reason?.message ?? String(reason)); }
    }
  }

  function editSong(song: Song) {
    setOpenMenu(null); setEditingSong(song); setEditTitle(song.title); setEditArtist(song.artist || ""); setEditAlbum(song.album || ""); setEditGenre(song.genre || ""); setEditYear(song.year || song.created_at?.slice(0, 4) || ""); setEditTrackNumber(song.track_number || ""); setEditCoverDirection(""); setEditDescription(song.description); setEditLyrics(song.lyrics || ""); setEditTranslation(song.english_translation || ""); setEditLyricsLanguage(song.lyrics_language || "en");
  }

  function reuseSong(song: Song) {
    setTitle(song.title); setArtist(song.artist || ""); setAlbum(song.album || ""); setGenre(song.genre || ""); setDescription(song.description); setLyrics(song.lyrics || ""); setEnglishTranslation(song.english_translation || ""); setLyricsLanguage(song.lyrics_language || "en"); setInstrumental(song.instrumental);
    setLockedSeed("");
    setAutoDuration(Boolean(song.auto_duration));
    setDuration(Math.max(1, Math.min(600, Math.round(song.requested_duration ?? song.duration ?? 120))));
    setBpm(song.bpm?.toString() ?? ""); setKeyscale(song.keyscale ?? ""); setMetre(normalizeMetre(song.timesignature));
    setScore(song.score ?? ""); setScoreMode(song.score ? "follow" : song.abc === false ? "off" : "compose");
    setVoiceSnapshots(song.voice_snapshots ?? []);
    setCreateMode("custom"); localStorage.setItem("ace-create-mode", "custom");
    setVoiceSlots({ female: song.voice_slots?.female || "", male: song.voice_slots?.male || "", backing: song.voice_slots?.backing || "" });
    setOpenMenu(null);
    setStudioView("create");
    document.querySelector(".composer")?.scrollTo({ top: 0, behavior: "smooth" });
  }

  async function saveSongDetails() {
    if (!editingSong || !editTitle.trim()) return;
    setLibraryBusy(true); setError("");
    try {
      await updateSong(songFolderName(editingSong), { title: editTitle.trim(), artist: editArtist.trim(), album: editAlbum.trim(), genre: editGenre.trim(), year: editYear.trim(), track_number: editTrackNumber.trim(), description: editDescription, lyrics: editLyrics, english_translation: editTranslation, lyrics_language: editLyricsLanguage });
      await refresh(); setEditingSong(null);
    } catch (reason: any) { setError(reason?.message ?? String(reason)); }
    finally { setLibraryBusy(false); }
  }

  async function uploadEditedCover(file: File) {
    if (!editingSong) return;
    setLibraryBusy(true); setError("");
    try {
      const result = await uploadSongCover(songFolderName(editingSong), file);
      const coverSource = await audioUrl(result.cover_url);
      setCoverSources((current) => ({ ...current, [editingSong.id]: coverSource }));
      setEditingSong({ ...editingSong, cover_url: result.cover_url, cover_error: null });
      await refresh();
    } catch (reason: any) { setError(reason?.message ?? String(reason)); }
    finally { setLibraryBusy(false); if (coverUploadInput.current) coverUploadInput.current.value = ""; }
  }

  async function regenerateEditedCover() {
    if (!editingSong) return;
    setLibraryBusy(true); setError("");
    try {
      await updateSong(songFolderName(editingSong), { title: editTitle.trim(), artist: editArtist.trim(), album: editAlbum.trim(), genre: editGenre.trim(), year: editYear.trim(), track_number: editTrackNumber.trim(), description: editDescription, lyrics: editLyrics, english_translation: editTranslation, lyrics_language: editLyricsLanguage });
      const result = await regenerateCover(songFolderName(editingSong), editCoverDirection.trim());
      setUtilityJob(result.job);
    } catch (reason: any) { setError(reason?.message ?? String(reason)); }
    finally { setLibraryBusy(false); }
  }

  function downloadSong(song: Song) {
    const link = document.createElement("a");
    link.href = audioSources[song.id] || song.audio_url;
    link.download = "";
    document.body.appendChild(link); link.click(); link.remove(); setOpenMenu(null);
    showDownloadNotice(`${song.title || "song"}.wav`);
  }

  async function exportSong(song: Song, format: "mp3" | "flac") {
    setOpenMenu(null); setLibraryBusy(true); setError("");
    try {
      const result = await convertAudio(songFolderName(song), format);
      const link = document.createElement("a"); link.href = await downloadUrl(result.download_url);
      link.download = result.filename;
      document.body.appendChild(link); link.click(); link.remove();
      showDownloadNotice(result.filename);
    } catch (reason: any) { setError(reason?.message ?? String(reason)); }
    finally { setLibraryBusy(false); }
  }

  async function startCover() {
    if (!coverTarget) return;
    setLibraryBusy(true); setError("");
    try { const result = await regenerateCover(songFolderName(coverTarget), coverDirection); setUtilityJob(result.job); setCoverTarget(null); setDrawer("job"); }
    catch (reason: any) { setError(reason?.message ?? String(reason)); }
    finally { setLibraryBusy(false); }
  }

  async function startStems() {
    if (!stemTarget) return;
    setLibraryBusy(true); setError("");
    try { const result = await extractStems(songFolderName(stemTarget), stemMode); setUtilityJob(result.job); setDrawer("job"); }
    catch (reason: any) { setError(reason?.message ?? String(reason)); }
    finally { setLibraryBusy(false); }
  }

  const playingFolder = songs.find(song => song.id === playing)?.folder_name;
  const playingLyricsJob = playingFolder && status?.jobs.find(item => item.kind === "lyrics_sync" && item.folder === playingFolder);

  function ensureSongLyrics(song: Song) {
    if (song.instrumental || song.timed_lyrics?.lines?.length || !status?.lyrics_sync.ready) return;
    void ensureLyrics(songFolderName(song)).then(async ({ job }) => {
      // A different player or the generation queue may already have finished.
      if (!job) setSongs((await getLibrary()).items);
    }).catch(reason => setError(reason instanceof Error ? reason.message : String(reason)));
  }

  const completedLyrics = status?.jobs.filter(item => item.kind === "lyrics_sync" && item.status === "succeeded")
    .map(item => item.id).join(",") ?? "";
  useEffect(() => {
    if (!completedLyrics) return;
    let current = true;
    void getLibrary().then(data => { if (current) setSongs(data.items); }).catch(() => undefined);
    return () => { current = false; };
  }, [completedLyrics]);

  async function startLyricsSync(song: Song) {
    setOpenMenu(null); setError("");
    try {
      const result = await synchronizeLyrics(songFolderName(song));
      setUtilityJob(result.job); setDrawer("job");
    } catch (reason: any) { setError(reason?.message ?? String(reason)); }
  }

  async function openStudioFromNav() {
    const lastId = (() => { try { return localStorage.getItem("music3-last-studio-song"); } catch { return null; } })();
    const projectSongs = songs.filter((song) => Boolean(song.studio || song.studio_imports?.length || song.studio_mixes?.length));
    const song = selectedSong
      ?? songs.find((item) => item.id === lastId)
      ?? projectSongs[0]
      ?? songs[0]
      ?? null;
    if (!song) {
      setStudioView("library");
      setError("Create or select a song first, then open Studio.");
      return;
    }
    setError("");
    await openAudioEditor(song);
  }

  async function openStudioFromEffects(folder: string) {
    try {
      const data = await getLibrary();
      setSongs(data.items);
      const song = data.items.find((item) => songFolderName(item) === folder);
      if (song) await openAudioEditor(song);
    } catch (reason: any) { setError(reason?.message ?? String(reason)); }
  }

  async function openAudioEditor(song: Song) {
    const source = audioSources[song.id] || await audioUrl(song.audio_url);
    setSelectedSongId(song.id); setOpenMenu(null); setExpandedStems(null); setDrawer(null); setEditorSource(source); setEditorSong(song); pauseMusic();
    try { localStorage.setItem("music3-last-studio-song", song.id); } catch { /* ignore quota */ }
    const activeStemJob = status?.jobs.find((job) => job.kind === "stems" && ["queued", "running"].includes(job.status));
    if (!(song.stems?.length) && status?.stems.ready && !activeStemJob) {
      try { const result = await extractStems(songFolderName(song), "6"); setUtilityJob(result.job); }
      catch (reason: any) { setError(reason?.message ?? String(reason)); }
    }
  }

  async function openVideoStudio(song: Song) {
    const workspace = workspaces.find((item) => item.song_ids.includes(song.id))?.name || "My Workspace";
    setOpenMenu(null); setOpenSongSubmenu(null); setSongMenuPosition(null); pauseMusic(); setDrawer(null);
    try { setVideoTool({ song, url: await videoStudioUrl(song, workspace) }); }
    catch (reason: any) { setError(reason?.message ?? String(reason)); }
  }

  async function startStudioStems() {
    if (!activeEditorSong) return;
    setError("");
    try { const result = await extractStems(songFolderName(activeEditorSong), "6"); setUtilityJob(result.job); }
    catch (reason: any) { setError(reason?.message ?? String(reason)); }
  }

  async function removeSong() {
    if (!deleteTargets.length) return;
    const targets = deleteTargets;
    setLibraryBusy(true); setError("");
    setDeleteError("");
    try {
      if (targets.some((song) => song.id === playing)) setPlaying(null);
      setAudioSources((current) => { const next = { ...current }; for (const song of targets) delete next[song.id]; return next; });
      setCoverSources((current) => { const next = { ...current }; for (const song of targets) delete next[song.id]; return next; });
      await new Promise<void>((resolve) => window.requestAnimationFrame(() => window.requestAnimationFrame(() => window.setTimeout(resolve, 50))));
      for (const target of targets) await deleteSong(songFolderName(target));
      const removed = new Set(targets.map((song) => song.id));
      setSongs((current) => current.filter((song) => !removed.has(song.id)));
      if (selectedSongId && removed.has(selectedSongId)) setSelectedSongId(null);
      setSelectedSongIds((current) => current.filter((id) => !removed.has(id)));
      await refresh(); setDeleteTargets([]);
    } catch (reason: any) { setDeleteError(reason?.message ?? String(reason)); }
    finally { setLibraryBusy(false); }
  }

  function toggleSongChecked(id: string) {
    setSelectedSongIds((current) => current.includes(id) ? current.filter((item) => item !== id) : [...current, id]);
  }

  function selectedLibrarySongs() {
    return librarySongs.filter((song) => selectedSongIds.includes(song.id));
  }

  async function bulkAddToPlaylist(playlist: Playlist) {
    const targets = selectedLibrarySongs();
    if (!targets.length) return;
    setLibraryBusy(true); setError("");
    try {
      for (const song of targets) {
        if (!playlist.song_ids.includes(song.id)) await addSongToPlaylist(playlist.id, song.id);
      }
      await refresh(); setBulkMenu(null);
    } catch (reason: any) { setError(reason?.message ?? String(reason)); }
    finally { setLibraryBusy(false); }
  }

  async function bulkMoveToWorkspace(workspace: Workspace) {
    const targets = selectedLibrarySongs();
    if (!targets.length) return;
    setLibraryBusy(true); setError("");
    try {
      for (const song of targets) {
        if (!workspace.song_ids.includes(song.id)) await moveSongToWorkspace(workspace.id, song.id);
      }
      await refresh(); setBulkMenu(null); setSelectedSongIds([]);
    } catch (reason: any) { setError(reason?.message ?? String(reason)); }
    finally { setLibraryBusy(false); }
  }

  function bulkDownload(format?: "wav" | "mp3" | "flac") {
    const targets = selectedLibrarySongs();
    if (format === "mp3" || format === "flac") {
      void (async () => {
        for (const song of targets) await exportSong(song, format);
      })();
      return;
    }
    for (const song of targets) downloadSong(song);
    setBulkMenu(null);
  }

  async function saveCollection() {
    const name = collectionName.trim(); if (!collectionDialog || !name) return;
    setLibraryBusy(true); setError("");
    try {
      const result = collectionDialog === "playlist" ? await createPlaylist(name) : await createWorkspace(name);
      if (collectionDialog === "playlist") {
        const playlist = (result as { playlist: Playlist }).playlist;
        if (attachSelection) {
          for (const song of selectedLibrarySongs()) {
            if (!playlist.song_ids.includes(song.id)) await addSongToPlaylist(playlist.id, song.id);
          }
        }
        setActivePlaylistId(playlist.id); setLibrarySection("playlists");
      } else {
        const workspace = (result as { workspace: Workspace }).workspace;
        if (attachSelection) {
          for (const song of selectedLibrarySongs()) {
            if (!workspace.song_ids.includes(song.id)) await moveSongToWorkspace(workspace.id, song.id);
          }
          setSelectedSongIds([]);
        }
        setActiveWorkspaceId(workspace.id); setLibrarySection("workspaces");
      }
      setCollectionDialog(null); setCollectionName(""); setAttachSelection(false); await refresh();
    } catch (reason: any) { setError(reason?.message ?? String(reason)); }
    finally { setLibraryBusy(false); }
  }

  async function addToPlaylist(song: Song, playlist: Playlist) {
    setLibraryBusy(true); setError("");
    try { await addSongToPlaylist(playlist.id, song.id); await refresh(); setOpenMenu(null); setOpenSongSubmenu(null); setSongMenuPosition(null); }
    catch (reason: any) { setError(reason?.message ?? String(reason)); }
    finally { setLibraryBusy(false); }
  }

  async function removeFromActivePlaylist(song: Song) {
    if (!activePlaylist) return;
    setLibraryBusy(true); setError("");
    try { await removeSongFromPlaylist(activePlaylist.id, song.id); await refresh(); setOpenMenu(null); setOpenSongSubmenu(null); setSongMenuPosition(null); }
    catch (reason: any) { setError(reason?.message ?? String(reason)); }
    finally { setLibraryBusy(false); }
  }

  async function moveToWorkspace(song: Song, workspace: Workspace) {
    setLibraryBusy(true); setError("");
    try { await moveSongToWorkspace(workspace.id, song.id); await refresh(); setOpenMenu(null); setOpenSongSubmenu(null); setSongMenuPosition(null); }
    catch (reason: any) { setError(reason?.message ?? String(reason)); }
    finally { setLibraryBusy(false); }
  }

  async function removeCurrentCollection() {
    setLibraryBusy(true); setError("");
    try {
      if (librarySection === "playlists" && activePlaylist) { await deletePlaylist(activePlaylist.id); setActivePlaylistId(null); }
      else if (librarySection === "workspaces" && activeWorkspace && activeWorkspace.id !== "my-workspace") { await deleteWorkspace(activeWorkspace.id); setActiveWorkspaceId(null); }
      await refresh();
    } catch (reason: any) { setError(reason?.message ?? String(reason)); }
    finally { setLibraryBusy(false); }
  }

  return <div className="app" onPlayCapture={event => {
    if (!(event.target instanceof HTMLMediaElement)) return;
    if (event.target.closest(".radio-station")) setPlaying(null);
    else {
      radioControls.current?.pause();
      if (!event.target.closest(".song-visualizer")) setPlaying(null);
    }
  }}>
    {!activeEditorSong && !videoTool && <AmbientBackdrop />}
    <header className="topbar">
      <div className="brand"><strong>Kraken Ace Studio</strong></div>
      <nav className="top-modes" aria-label="Studio modes"><button className={studioView === "create" && !editorSong ? "active" : ""} onClick={() => setStudioView("create")}>Create</button><button className={studioView === "library" && !editorSong ? "active" : ""} onClick={() => setStudioView("library")}>Library</button><button className={studioView === "radio" && !editorSong ? "active" : ""} onClick={() => { setRadioVisited(true); setStudioView("radio"); }}>Radio</button><button className={studioView === "effects" && !editorSong ? "active" : ""} onClick={() => setStudioView("effects")}>Effects</button><button className={editorSong ? "active" : ""} onClick={() => void openStudioFromNav()}>Studio</button></nav>
      <span className={`pill ${ready ? "ok" : "warn"}`}><i />{ready ? "ACE Studio ready" : "engine unavailable"}</span>
      {gpu?.detected && <span className="pill ok desktop-status"><i />{gpu.name?.replace("NVIDIA GeForce ", "")}</span>}
      <span className="spacer" />
      <a className="model-credit" href="https://acemusic.ai" target="_blank" rel="noreferrer" onClick={event => {
        if ("__TAURI_INTERNALS__" in window) {
          event.preventDefault();
          void openUrl("https://acemusic.ai").catch(reason => setError(String(reason)));
        }
      }}>ACE Music</a>
    </header>

    <main className="studio-shell">
      <nav className="edge-tabs" aria-label="Studio panels">
        {(Object.keys(DRAWER_LABELS) as Drawer[]).map(panel => (
          <button key={panel} aria-label={DRAWER_LABELS[panel]} aria-expanded={drawer === panel}
            className={drawer === panel ? "active" : ""}
            onClick={() => setDrawer(open => open === panel ? null : panel)}>
            <span aria-hidden="true">{[...DRAWER_LABELS[panel].toUpperCase()].map((letter, i) => <b key={i}>{letter}</b>)}</span>
          </button>
        ))}
      </nav>

      <section className={`composer main-view ${studioView === "create" ? "active" : ""}`}>
        <nav className="create-mode-tabs" aria-label="Create mode">
          <button type="button" className={createMode === "easy" ? "active" : ""} disabled={Boolean(createStage)} onClick={() => { setCreateMode("easy"); localStorage.setItem("ace-create-mode", "easy"); }}>Easy</button>
          <button type="button" className={createMode === "custom" ? "active" : ""} disabled={Boolean(createStage)} onClick={() => { setCreateMode("custom"); localStorage.setItem("ace-create-mode", "custom"); }}>Custom</button>
        </nav>
        {createMode === "custom" && <><div className="eyebrow">CREATE</div><h1>Make a full song</h1></>}
        {createMode === "easy" && <EasyCreate
          templates={Object.entries(STYLE_PRESETS).map(([name, preset]) => ({ name, art: TEMPLATE_ART[name], genre: preset.genre, mood: preset.mood, caption: preset.caption }))}
          writingConfigured={writerReady}
          writingLyrics={createStage === "writing"}
          engineReady={ready}
          generating={Boolean(createStage || (generationJob && ["queued", "running"].includes(generationJob.status)))}
          job={generationJob}
          coverSrc={generationJob?.result?.id ? coverSources[generationJob.result.id] : undefined}
          song={generationJob?.result?.id ? songs.find((item) => item.id === generationJob.result.id) ?? null : null}
          audioSrc={!previewActive && generationJob?.result?.id ? audioSources[generationJob.result.id] : undefined}
          onNeedKeys={() => { setDrawer("keys"); setError("Save a key and enable Writing, or enter your own lyrics."); }}
          onCreate={createSong}
          onOpenCustom={(pack) => { applyEasyPack(pack); setCreateMode("custom"); localStorage.setItem("ace-create-mode", "custom"); }}
          onOpenLibrary={(song) => { setSelectedSongId(song.id); setStudioView("library"); setLibrarySection("songs"); }}
          onOpenStudio={(song) => void openAudioEditor(song)}
        />}
        {createMode === "custom" && <div className="create-grid" inert={Boolean(createStage)}>
          <div className="create-direction">
            <div className="song-identity-grid"><label>Song title<input value={title} onChange={(event) => setTitle(event.target.value)} placeholder="Untitled Song" /></label><label>Artist name<input value={artist} onChange={(event) => setArtist(event.target.value)} placeholder="Your artist or band name" /></label></div>
            <label>Music description<textarea value={description} onChange={(event) => setDescription(event.target.value)} rows={6} placeholder="Describe the genre, voice, lead instruments, and how the arrangement changes." />
              <div className="prompt-actions"><button type="button" className="templates-button" onClick={() => setTemplatesOpen(true)}>▦ Templates</button><button type="button" className="prompt-help-button" onClick={openCaptionBuilder}>✦ Build caption</button><button type="button" className="field-clear-button" disabled={!description.trim()} onClick={() => setDescription("")}>Clear description</button></div>
            </label>
            <VoiceProfilesPanel onCaptionChange={setDescription} onSectionLyricsChange={setLyrics} profiles={voiceProfiles} slots={voiceSlots} lyrics={lyrics} description={description} instrumental={instrumental} snapshots={voiceSnapshots} onSlotsChange={(next) => { setVoiceSlots(next); setVoiceSnapshots(old => old.filter(profile => Object.values(next).includes(profile.id))); }} onReload={async () => { const voices = await getVoiceProfiles(true); setVoiceProfiles(voices.items); }} />
            <div className="create-options">
              <label className="switch"><input type="checkbox" checked={instrumental} onChange={(event) => setInstrumental(event.target.checked)} /><span />Instrumental</label>
            </div>
            {needsVocalLyrics && <div className="auto-duration-note" role="status">
              <strong>{writerReady ? "Automatic lyrics" : "Vocal lyrics needed"}</strong>
              <span>{writerReady ? "Create song uses your Writing provider to write lyrics from the music description, then starts Flash." : "Enter the words to sing, or save a key and enable Writing in Keys for automatic lyrics."}</span>
              <div className="prompt-actions"><button type="button" onClick={() => lyricsField.current?.focus()}>Enter lyrics</button>
                {writerReady ? <button type="button" onClick={() => openLyricAssist("create", "generate", true)}>Preview a lyric draft</button>
                  : <button type="button" onClick={() => setDrawer("keys")}>Set up Writing</button>}</div>
            </div>}
            <label className="switch duration-switch"><input type="checkbox" checked={autoDuration} onChange={(event) => setAutoDuration(event.target.checked)} /><span />Auto duration</label>
            {autoDuration
              ? <div className="auto-duration-note"><strong>Natural ending</strong><span>Flash plans a length from the caption and lyrics, up to 10 minutes.</span></div>
              : <label className="duration-control">Target duration <div className="range-row"><input type="range" min="1" max="600" step="1" value={duration} onChange={(event) => setDuration(Number(event.target.value))} /><b>{Math.floor(duration / 60)}:{String(duration % 60).padStart(2, "0")}</b></div></label>}
            <button type="button" className={`more-options-button ${moreOptions ? "open" : ""}`} aria-expanded={moreOptions} aria-controls="music3-more-options" onClick={() => setMoreOptions((open) => !open)}><svg className="options-sliders" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h10M18 7h2M4 17h2M10 17h10M14 4v6M8 14v6" /></svg><span>More options</span><i className="options-chevron" aria-hidden="true" /></button>
            {moreOptions && <section className="more-options-card" id="music3-more-options">
              <div className="metadata-grid"><label>Album <input value={album} onChange={(event) => setAlbum(event.target.value)} placeholder="Optional album name" /></label><label>Genre <input value={genre} onChange={(event) => setGenre(event.target.value)} placeholder="Optional genre" /></label></div>
              <div className="metadata-grid">
                <label>Tempo (BPM)<input type="number" min="1" max="300" value={bpm} onChange={event => setBpm(event.target.value)} placeholder="Model decides" /></label>
                <label>Key<input value={keyscale} onChange={event => setKeyscale(event.target.value)} placeholder="e.g. F# minor" /></label>
                <label>Beats per bar<select value={metre} onChange={event => setMetre(event.target.value)}><option value="">Model decides</option>{[2,3,4,6].map(n => <option key={n}>{n}</option>)}</select></label>
                <label>Seed<input inputMode="numeric" value={lockedSeed} onChange={event => setLockedSeed(event.target.value.replace(/\D/g, ""))} placeholder="Random" /></label>
              </div>
              <label>Score<select value={scoreMode} onChange={event => setScoreMode(event.target.value as ScoreMode)}>
                <option value="off">Generate music directly</option><option value="compose">Compose an ABC score first</option><option value="follow">Follow my ABC score</option>
              </select></label>
              {scoreMode === "follow" && <label>ABC notation<textarea rows={7} value={score} onChange={event => setScore(event.target.value)} placeholder={"X:1\nT:Melody\nM:4/4\nL:1/8\nK:C\nCDEF GABc|"} /><small>Include a K: header and at least one complete bar. Values entered above override the score’s tempo, key and metre.</small></label>}
            </section>}
          </div>
          <div className="create-lyrics">
            {!instrumental ? <><label>Lyrics<div className="lyrics-toolbar"><div className="lyric-direction-pills"><span>Insert:</span>{["Verse 1 - Female Lead", "Verse 2 - Male Lead", "Chorus - Duet", "Guitar Solo", "Outro"].map((tag) => <button type="button" key={tag} onClick={() => insertLyricDirection(tag)}>{tag}</button>)}</div><div className="lyric-ai-actions"><button type="button" className="lyric-ai-button" title={writingConfigured ? (writingEnabled ? "Rewrite the current lyrics" : "Uses your Writing key (turns Enable on)") : "Save a Writing key in KEYS first"} disabled={!lyrics.replace(/\[[^\]]+\]/g, "").trim()} onClick={() => openLyricAssist("create", "optimize")}>Optimize</button><button type="button" className="lyric-ai-button generate" title={writingConfigured ? "Write title, style prompt, and lyrics from one idea" : "Save a Writing key in KEYS first"} onClick={() => openLyricAssist("create", "generate")}>Write song</button><button type="button" className="prepare-lyrics-button" disabled={!lyrics.trim()} onClick={formatCurrentLyrics}>↻ Prepare pasted lyrics</button><button type="button" className="field-clear-button" disabled={!lyrics.trim() && !englishTranslation.trim()} onClick={() => { setLyrics(DEFAULT_LYRICS); setEnglishTranslation(""); }}>Clear lyrics</button></div></div><textarea ref={lyricsField} value={lyrics} onChange={(event) => setLyrics(event.target.value)} rows={18} placeholder="[Verse]\nWords to sing…" /><small>Write each chorus in full. Add vocal or instrument cues inside section tags. Vocal tracks need at least one sung line.</small></label><div className="translation-grid"><label>Writing and karaoke language<select value={lyricsLanguage} onChange={(event) => setLyricsLanguage(event.target.value)}>{LYRIC_LANGUAGES.map(([code, name]) => <option value={code} key={code}>{name}</option>)}</select></label><label>English translation (display only)<textarea value={englishTranslation} onChange={(event) => setEnglishTranslation(event.target.value)} rows={7} placeholder="One translated line for each sung lyric line. Section tags are optional." /><small>Saved for karaoke display. Flash detects the sung language from the lyrics.</small></label></div></> : <div className="instrumental-stage"><span>♫</span><strong>Instrumental song</strong><p>Flash will arrange this track from your caption.</p></div>}
          </div>
        </div>}
        {(createMode === "custom" || cancellableGeneration) && <div className="create-footer">
          {createMode === "custom" && <small>{flashTextLength(description, instrumental ? "" : lyrics).toLocaleString()} / 4,096 caption and lyric characters before voice directions</small>}
          <div className="create-action-row">
            {createMode === "custom" && <button className="primary" disabled={!ready || !description.trim() || Boolean(createStage) || (needsVocalLyrics && !writerReady) || flashTextLength(description, instrumental ? "" : lyrics) > FLASH_TEXT_LIMIT || Boolean(cancellableGeneration)} onClick={() => void createSong()}>{createStage === "writing" ? "Writing lyrics…" : createStage === "submitting" ? "Starting Flash…" : "Create song"}</button>}
            {cancellableGeneration && <button className="danger" onClick={() => void cancelJob(cancellableGeneration.id)}>Cancel</button>}
            {createMode === "custom" && <button type="button" className="clear-fields-button" disabled={Boolean(createStage)} onClick={requestClearForm}>Clear fields</button>}
          </div>
        </div>}
        {generationJob && <div className={`job-banner create-job-banner ${generationJob.status}`}>
          <div><strong>{generationJob.phase}</strong><span>{generationJob.error || timingLabel(generationJob)}</span></div>
          <div className="progress"><i style={{ width: `${Math.round(generationJob.progress * 100)}%` }} /></div>
        </div>}
        {studioView === "create" && generationJob?.kind === "flash" && (generationJob.status === "running" || (generationJob.status === "succeeded" && previewActive)) && <FlashPreview key={generationJob.id} job={generationJob} onListening={active => { if (active) pauseMusic(); previewActiveRef.current = active; setPreviewActive(active); }} />}
        {!ready && <div className="truth-note">{blocker}</div>}
        {error && <div className="error">{error}</div>}
      </section>

      <section className={`library-pane main-view ${studioView === "library" ? "active" : ""}`}>
        <div className="library-head"><div><div className="eyebrow">LIBRARY</div><h2>{activePlaylist?.name ?? activeWorkspace?.name ?? (librarySection === "projects" ? "Studio Projects" : librarySection === "playlists" ? "Playlists" : librarySection === "workspaces" ? "Workspaces" : "My songs")}</h2></div><div className="library-head-actions">{(librarySection === "playlists" || librarySection === "workspaces") && <button onClick={() => { setCollectionName(""); setAttachSelection(false); setCollectionDialog(librarySection === "playlists" ? "playlist" : "workspace"); }}>+ New {librarySection === "playlists" ? "playlist" : "workspace"}</button>}{((librarySection === "playlists" && activePlaylist) || (librarySection === "workspaces" && activeWorkspace?.id !== "my-workspace")) && <button className="danger" disabled={libraryBusy} onClick={() => void removeCurrentCollection()}>Delete</button>}<span>{librarySongs.length} songs · {activeJobs} active</span></div></div>
        <nav className="library-sections" aria-label="Library sections"><button className={librarySection === "songs" ? "active" : ""} onClick={() => { setLibrarySection("songs"); setActivePlaylistId(null); setActiveWorkspaceId(null); }}>My songs</button><button className={librarySection === "playlists" ? "active" : ""} onClick={() => { setLibrarySection("playlists"); setActivePlaylistId(null); }}>Playlists</button><button className={librarySection === "workspaces" ? "active" : ""} onClick={() => { setLibrarySection("workspaces"); setActiveWorkspaceId(null); }}>Workspaces</button><button className={librarySection === "projects" ? "active" : ""} onClick={() => setLibrarySection("projects")}>Studio Projects</button></nav>
        {librarySection === "playlists" && !activePlaylist && <div className="collection-grid">{playlists.map((playlist) => <button key={playlist.id} onClick={() => setActivePlaylistId(playlist.id)}><span className="collection-icon">♫</span><strong>{playlist.name}</strong><small>{playlist.song_ids.length} songs</small></button>)}{playlists.length === 0 && <div className="collection-empty">Create a playlist to collect songs without moving them from their workspace.</div>}</div>}
        {librarySection === "workspaces" && !activeWorkspace && <div className="collection-grid">{workspaces.map((workspace) => <button key={workspace.id} onClick={() => setActiveWorkspaceId(workspace.id)}><span className="collection-icon workspace-icon">▣</span><strong>{workspace.name}</strong><small>{workspace.song_ids.length} songs</small></button>)}</div>}
        {(activePlaylist || activeWorkspace) && <button className="collection-back" onClick={() => { setActivePlaylistId(null); setActiveWorkspaceId(null); }}>← Back to {librarySection}</button>}
        {generationJob && <div className={`job-banner ${generationJob.status}`}><div><strong>{generationJob.phase}</strong><span>{generationJob.error || timingLabel(generationJob)}</span></div><div className="progress"><i style={{ width: `${Math.round(generationJob.progress * 100)}%` }} /></div>{generationJob.stage_progress != null && generationJob.phase.includes("thumbnail") && <div className="stage-progress"><span>Thumbnail</span><b>{Math.round(generationJob.stage_progress * 100)}%</b><div className="progress"><i style={{ width: `${Math.round(generationJob.stage_progress * 100)}%` }} /></div></div>}</div>}
        {showLibrarySongs && selectedSongIds.length > 0 && <div className="bulk-bar" data-bulk-bar>
          <strong>{selectedSongIds.length} selected</strong>
          <button type="button" onClick={() => setSelectedSongIds(librarySongs.map((song) => song.id))}>Select all</button>
          <button type="button" onClick={() => { setSelectedSongIds([]); setBulkMenu(null); }}>Clear</button>
          <span className="spacer" />
          <div className={`bulk-pop ${bulkMenu === "playlist" ? "open" : ""}`}>
            <button type="button" disabled={libraryBusy} onClick={() => setBulkMenu(bulkMenu === "playlist" ? null : "playlist")}>Add to playlist</button>
            {bulkMenu === "playlist" && <div className="bulk-pop-menu" role="menu">{playlists.map((playlist) => <button key={playlist.id} disabled={libraryBusy} onClick={() => void bulkAddToPlaylist(playlist)}>{playlist.name}</button>)}<button onClick={() => { setBulkMenu(null); setCollectionName(""); setAttachSelection(true); setCollectionDialog("playlist"); }}>＋ New playlist</button></div>}
          </div>
          <div className={`bulk-pop ${bulkMenu === "workspace" ? "open" : ""}`}>
            <button type="button" disabled={libraryBusy} onClick={() => setBulkMenu(bulkMenu === "workspace" ? null : "workspace")}>Move to workspace</button>
            {bulkMenu === "workspace" && <div className="bulk-pop-menu" role="menu">{workspaces.map((workspace) => <button key={workspace.id} disabled={libraryBusy} onClick={() => void bulkMoveToWorkspace(workspace)}>{workspace.name}</button>)}<button onClick={() => { setBulkMenu(null); setCollectionName(""); setAttachSelection(true); setCollectionDialog("workspace"); }}>＋ New workspace</button></div>}
          </div>
          <div className={`bulk-pop ${bulkMenu === "download" ? "open" : ""}`}>
            <button type="button" disabled={libraryBusy} onClick={() => setBulkMenu(bulkMenu === "download" ? null : "download")}>Download</button>
            {bulkMenu === "download" && <div className="bulk-pop-menu" role="menu">
              <button onClick={() => bulkDownload("wav")}>Download WAV</button>
              {status?.exports.ready && <button disabled={libraryBusy} onClick={() => bulkDownload("mp3")}>Download MP3 V0</button>}
              {status?.exports.ready && <button disabled={libraryBusy} onClick={() => bulkDownload("flac")}>Download FLAC</button>}
            </div>}
          </div>
          <button type="button" className="danger" disabled={libraryBusy} onClick={() => { setDeleteError(""); setDeleteTargets(selectedLibrarySongs()); }}>Delete</button>
        </div>}
        {showLibrarySongs && <div className="song-list">{librarySongs.length === 0 && <div className="empty"><strong>{librarySection === "projects" ? "No Studio projects yet" : "No songs here yet"}</strong><span>{librarySection === "projects" ? "Open a song in Studio and save the session to create a project." : "Add songs from their action menu."}</span></div>}
          {librarySongs.map((song) => <article className={`song ${openMenu === song.id ? "menu-open" : ""} ${selectedSongId === song.id ? "selected" : ""} ${selectedSongIds.includes(song.id) ? "checked" : ""} ${expandedStems === song.id ? "stems-open" : ""}`} key={song.id} onClick={() => setSelectedSongId(song.id)}>
            <div className="song-thumb">
              <label className="song-check" onClick={(event) => event.stopPropagation()} onPointerDown={(event) => event.stopPropagation()}>
                <input type="checkbox" checked={selectedSongIds.includes(song.id)} onChange={() => toggleSongChecked(song.id)} aria-label={`Select ${song.title}`} />
                <i />
              </label>
              <button className={`play ${coverSources[song.id] ? "has-cover" : ""}`} style={coverSources[song.id] ? { backgroundImage: `linear-gradient(rgba(5,8,20,.25),rgba(5,8,20,.42)),url(${coverSources[song.id]})` } : undefined} onClick={() => { if (playing !== song.id) ensureSongLyrics(song); setPlaying(playing === song.id ? null : song.id); }}>{playing === song.id ? "Ⅱ" : "▶"}</button>
            </div>
            {Boolean(song.stems?.length) && <button
              className="stem-tree-button"
              style={coverSources[song.id] ? { backgroundImage: `linear-gradient(rgba(7,10,25,.68),rgba(21,17,48,.88)),url(${coverSources[song.id]})` } : undefined}
              title="Stems"
              aria-label={`Stems for ${song.title}`}
              aria-expanded={expandedStems === song.id}
              onClick={(event) => { event.stopPropagation(); setOpenMenu(null); setExpandedStems(expandedStems === song.id ? null : song.id); }}
            ><span className="stem-tree-icon" aria-hidden="true"><i /><i /><i /></span><b>{song.stems?.length}</b></button>}
            <div className="song-copy"><strong>{song.title}</strong><p>{song.description}</p><span>{trackLength(song.duration) ? `${trackLength(song.duration)} · ` : ""}{song.artist ? `${song.artist} · ` : ""}{song.album ? `${song.album} · ` : ""}{song.instrumental ? "Instrumental" : "Vocal song"} · seed {song.seed} · {song.created_at}</span></div>
            <div className="song-menu-anchor" data-song-menu>
              <button className="dots" aria-label={`More actions for ${song.title}`} aria-expanded={openMenu === song.id} onClick={(event) => { event.stopPropagation(); toggleSongMenu(song.id, event.currentTarget); }}>•••</button>
              {openMenu === song.id && songMenuPosition && <div className={`song-menu side-popout side-${songMenuPosition.side}`} style={{ left: songMenuPosition.left, top: songMenuPosition.top, maxHeight: songMenuPosition.maxHeight }} role="menu">
                <button onClick={() => reuseSong(song)}><span className="menu-icon" aria-hidden="true">↻</span>Reuse as new song</button>
                <button onClick={() => void openAudioEditor(song)}><span className="menu-icon" aria-hidden="true">≋</span>Open in Studio</button>
                <button onClick={() => void openVideoStudio(song)}><span className="menu-icon" aria-hidden="true">▶</span>Make video</button>
                <button onClick={() => editSong(song)}><span className="menu-icon" aria-hidden="true">✎</span>Edit song details</button>
                {status?.cover_art.ready && <button onClick={() => { setOpenMenu(null); setCoverDirection(""); setCoverTarget(song); }}><span className="menu-icon" aria-hidden="true">✦</span>Generate cover art</button>}
                {status?.lyrics_sync.ready && !song.instrumental && <button onClick={() => void startLyricsSync(song)}><span className="menu-icon" aria-hidden="true">≡</span>{song.timed_lyrics?.lines?.length ? "Re-sync lyrics" : song.lyrics?.trim() ? "Sync lyrics" : "Extract lyrics"}</button>}
                {status?.stems.ready && <button onClick={() => { setOpenMenu(null); if (utilityJob?.kind === "stems" && !["queued", "running"].includes(utilityJob.status)) setUtilityJob(null); setStemTarget(song); }}><span className="menu-icon" aria-hidden="true">⑂</span>Extract stems</button>}
                {librarySection === "playlists" && activePlaylist?.song_ids.includes(song.id) && <button onClick={() => void removeFromActivePlaylist(song)}><span className="menu-icon" aria-hidden="true">−</span>Remove from playlist</button>}
                <button onClick={() => void openSongFolder(songFolderName(song)).then(() => setOpenMenu(null)).catch((reason) => setError(reason.message))}><span className="menu-icon" aria-hidden="true">▣</span>Open song folder</button>
                <button className="menu-danger" onClick={() => { setOpenMenu(null); setOpenSongSubmenu(null); setDeleteError(""); setDeleteTargets([song]); }}><span className="menu-icon" aria-hidden="true">⌫</span>Delete song</button>
                <div className={`song-submenu-anchor ${openSongSubmenu === `playlist:${song.id}` ? "open" : ""}`}>
                  <button className="submenu-trigger" aria-haspopup="menu" aria-expanded={openSongSubmenu === `playlist:${song.id}`} onClick={(event) => { event.stopPropagation(); setOpenSongSubmenu(openSongSubmenu === `playlist:${song.id}` ? null : `playlist:${song.id}`); }}><span className="menu-icon" aria-hidden="true">＋</span>Add to playlist<span className="submenu-chevron" aria-hidden="true">›</span></button>
                  <div className="song-download-menu collection-submenu" role="menu">{playlists.map((playlist) => <button key={playlist.id} disabled={playlist.song_ids.includes(song.id)} onClick={() => void addToPlaylist(song, playlist)}><span className="menu-icon" aria-hidden="true">♫</span>{playlist.name}{playlist.song_ids.includes(song.id) && <small>Added</small>}</button>)}<button onClick={() => { setOpenMenu(null); setSongMenuPosition(null); setCollectionName(""); setAttachSelection(false); setCollectionDialog("playlist"); }}><span className="menu-icon" aria-hidden="true">＋</span>New playlist</button></div>
                </div>
                <div className={`song-submenu-anchor ${openSongSubmenu === `workspace:${song.id}` ? "open" : ""}`}>
                  <button className="submenu-trigger" aria-haspopup="menu" aria-expanded={openSongSubmenu === `workspace:${song.id}`} onClick={(event) => { event.stopPropagation(); setOpenSongSubmenu(openSongSubmenu === `workspace:${song.id}` ? null : `workspace:${song.id}`); }}><span className="menu-icon" aria-hidden="true">▣</span>Move to workspace<span className="submenu-chevron" aria-hidden="true">›</span></button>
                  <div className="song-download-menu collection-submenu" role="menu">{workspaces.map((workspace) => <button key={workspace.id} disabled={workspace.song_ids.includes(song.id)} onClick={() => void moveToWorkspace(song, workspace)}><span className="menu-icon" aria-hidden="true">▣</span>{workspace.name}{workspace.song_ids.includes(song.id) && <small>Current</small>}</button>)}<button onClick={() => { setOpenMenu(null); setSongMenuPosition(null); setCollectionName(""); setAttachSelection(false); setCollectionDialog("workspace"); }}><span className="menu-icon" aria-hidden="true">＋</span>New workspace</button></div>
                </div>
                <div className={`song-submenu-anchor ${openSongSubmenu === `download:${song.id}` ? "open" : ""}`}>
                  <button className="submenu-trigger" aria-haspopup="menu" aria-expanded={openSongSubmenu === `download:${song.id}`} onClick={(event) => { event.stopPropagation(); setOpenSongSubmenu(openSongSubmenu === `download:${song.id}` ? null : `download:${song.id}`); }}><span className="menu-icon" aria-hidden="true">⇩</span>Download<span className="submenu-chevron" aria-hidden="true">›</span></button>
                  <div className="song-download-menu" role="menu">
                    <button onClick={() => downloadSong(song)}><span className="menu-icon format-icon" aria-hidden="true">W</span>Download WAV</button>
                    {status?.exports.ready && <button disabled={libraryBusy} onClick={() => void exportSong(song, "mp3")}><span className="menu-icon format-icon" aria-hidden="true">M</span>Download MP3 <small>V0</small></button>}
                    {status?.exports.ready && <button disabled={libraryBusy} onClick={() => void exportSong(song, "flac")}><span className="menu-icon format-icon" aria-hidden="true">F</span>Download FLAC</button>}
                  </div>
                </div>
              </div>}
            </div>
            {playing === song.id && audioSources[song.id] && <SongVisualizer src={audioSources[song.id]} timedLyrics={song.timed_lyrics} onEnded={() => setPlaying(null)} />}
            {playing === song.id && playingLyricsJob && ["queued", "running", "failed"].includes(playingLyricsJob.status) && <p className="modal-note" role="status">{playingLyricsJob.error ?? playingLyricsJob.phase}{playingLyricsJob.status === "failed" && <button onClick={() => void startLyricsSync(song)}>Retry lyrics</button>}</p>}
            {expandedStems === song.id && Boolean(song.stems?.length) && <section className="stem-branch-panel" onClick={(event) => event.stopPropagation()} aria-label={`Separated stems for ${song.title}`}>
              <div className="stem-branch-copy"><span className="stem-trunk" aria-hidden="true" />{song.stems?.map((file) => <span className={`stem-child stem-${file.replace(/\.wav$/i, "").replace(/_/g, "-")}`} key={file}>{stemLabel(file)}</span>)}</div>
              <button className="primary move-stems-button" onClick={() => void openAudioEditor(song)}>Move stems to Studio</button>
            </section>}
          </article>)}
        </div>}
      </section>

      {radioVisited && <RadioPage active={studioView === "radio" && !editorSong} ref={radioControls}
        songs={songs} playlists={playlists} workspaces={workspaces} audioSources={audioSources} coverSources={coverSources}
        releasingSongIds={deleteTargets.map(song => song.id)} coverArtReady={Boolean(status?.cover_art.ready)}
        lyricsSyncReady={Boolean(status?.lyrics_sync.ready)} lyricsJobs={status?.jobs.filter(job => job.kind === "lyrics_sync") ?? []}
        onSyncLyrics={startLyricsSync} onEnsureLyrics={ensureSongLyrics}
        onRateSong={async (song, rating) => { await rateSong(songFolderName(song), rating); setSongs(items => items.map(item => item.id === song.id ? { ...item, rating } : item)); }}
        onAddToPlaylist={addToPlaylist} onEditSong={editSong}
        onGenerateCover={song => { setCoverDirection(""); setCoverTarget(song); }}
        onDeleteSong={song => setDeleteTargets([song])} />}

      {studioView === "effects" && <EffectsPage ready={Boolean(status?.sound_effects.ready)}
        onPreviewPlay={pauseMusic} detail={status?.sound_effects.detail ?? "Install the local sound-effects model and runtime to enable generation."}
        cloud={status?.ai?.sound_effects} onOpenKeys={() => { setDrawer("keys"); }}
        songs={songs} onOpenStudio={(folder) => void openStudioFromEffects(folder)} />}

    </main>

    {drawer === "system" && <aside className="system-drawer left-drawer" style={{ width: leftDrawerWidth }}><div className="drawer-resizer right" role="separator" aria-label="Resize System panel" onPointerDown={beginDrawerResize} />
      <div className="drawer-head"><div><div className="eyebrow">SYSTEM</div><h2>Local resources</h2></div><button aria-label="Close System" onClick={() => setDrawer(null)}>✕</button></div>
      <button className={`memory memory-top ${status?.service.worker_loaded ? "memory-loaded" : "memory-empty"}`} disabled={activeJobs > 0 || !status?.service.worker_loaded} onClick={() => void clearMemory().then(refresh).catch((reason) => setError(reason.message))}>{status?.service.worker_loaded ? "Unload Flash models" : "Flash models unloaded"}</button>
      <p className="drawer-note">{status?.service.worker_loaded ? "Release the loaded Flash models when you finish generating." : "Flash models are unloaded."}</p>
      <div className="eyebrow">GPU</div>
      <section className="card kv"><span>device</span><b>{gpu?.name ?? "—"}</b><span>usage</span><b>{gpu?.usage == null ? "—" : `${gpu.usage}%`}</b><span>temperature</span><b>{gpu?.temperature == null ? "—" : `${gpu.temperature} °C`}</b><span>VRAM free</span><b>{gpu?.vram_free_mb ? `${(gpu.vram_free_mb / 1024).toFixed(1)} GB` : "—"}</b><span>driver</span><b>{gpu?.driver ?? "—"}</b></section>
      <div className="eyebrow">ACE MUSIC V1 FLASH</div>
      <section className="card kv"><span>checkpoint</span><b>{status?.model.ready ? "complete" : "not installed"}</b><span>detected</span><b>{modelSize} GB</b><span>components</span><b>{status ? `${status.model.present}/${status.model.required}` : "—"}</b></section>
      <p className="path">{status?.model.root}</p>
      <div className="eyebrow">COVER ART MODEL</div>
      <section className="card kv"><span>status</span><b>{status?.cover_art.ready ? "installed" : "not installed"}</b><span>automatic art</span><b>{status?.cover_art.ready ? "enabled" : "disabled"}</b><span>renderer</span><b>SD 1.5 · 512×512</b></section>
      <p className="path">{status?.cover_art.detail}</p>
      <div className="eyebrow">STEM EXTRACTION</div>
      <section className="card kv"><span>status</span><b>{status?.stems.ready ? "ready" : "not installed"}</b><span>model</span><b>{status?.stems.model ?? "Demucs"}</b><span>processor</span><b>CUDA GPU</b></section>
      <p className="path">{status?.stems.detail}</p>
      <div className="eyebrow">SOUND-EFFECT GENERATION</div>
      <section className="card kv"><span>status</span><b>{status?.sound_effects.ready ? "ready" : status?.sound_effects.runtime_ready ? "model missing" : "setup needed"}</b><span>model</span><b>{status?.sound_effects.model ?? "Stable Audio 3 Small SFX"}</b><span>processor</span><b>{status?.sound_effects.processor ?? "CPU"}</b></section>
      <p className="path">{status?.sound_effects.detail}</p>
      <div className="eyebrow">LYRIC SYNCHRONIZATION</div>
      <section className="card kv"><span>status</span><b>{status?.lyrics_sync.ready ? "ready" : "optional setup needed"}</b><span>aligner</span><b>{status?.lyrics_sync.model ?? "WhisperX"}</b><span>processor</span><b>CUDA GPU</b></section>
      <p className="path">{status?.lyrics_sync.detail}</p>
      <button className="system-action" disabled={refreshingModels} onClick={() => { setRefreshingModels(true); void refreshModels().then(refresh).catch((reason) => setError(reason.message)).finally(() => setRefreshingModels(false)); }}>{refreshingModels ? "Checking Flash files…" : "Check Flash files"}</button>
      <button className="system-action" onClick={openOutputFolder}>Open output folder</button>
      <div className="eyebrow">RUNTIME</div>
      <section className={`runtime-card ${ready ? "ready" : "blocked"}`}><strong>{ready ? "Ready to generate" : "Setup needed"}</strong><p>{blocker}</p><code>Local Flash service</code></section>
    </aside>}
    <Logs open={drawer === "logs"} onClose={() => setDrawer(null)} width={leftDrawerWidth} onResizeStart={beginDrawerResize} />
    <KeysDrawer open={drawer === "keys"} focusCategory={studioView === "effects" ? "sound_effects" : undefined}
      onClose={() => setDrawer(null)} width={leftDrawerWidth} onResizeStart={beginDrawerResize} />
    {drawer === "job" && <aside className="left-drawer job-drawer" style={{ width: leftDrawerWidth }}><div className="drawer-resizer right" role="separator" aria-label="Resize Job panel" onPointerDown={beginDrawerResize} /><div className="drawer-head"><div><div className="eyebrow">CURRENT JOB</div><h2>{displayJob?.kind === "flash" ? "Song generation" : displayJob?.kind === "cover_art" ? "Cover art" : displayJob?.kind === "stems" ? "Stem extraction" : displayJob?.kind === "lyrics_sync" ? "Lyric synchronization" : "Generation"}</h2></div><button aria-label="Close Job" onClick={() => setDrawer(null)}>✕</button></div>{displayJob ? <><div className={`job-banner ${displayJob.status}`}><div><strong>{displayJob.phase}</strong><span>{displayJob.error || timingLabel(displayJob)}</span></div><div className="progress"><i style={{ width: `${Math.round(displayJob.progress * 100)}%` }} /></div>{displayJob.stage_progress != null && displayJob.phase.includes("thumbnail") && <div className="stage-progress"><span>Thumbnail</span><b>{Math.round(displayJob.stage_progress * 100)}%</b><div className="progress"><i style={{ width: `${Math.round(displayJob.stage_progress * 100)}%` }} /></div></div>}</div><section className="card kv"><span>status</span><b>{displayJob.status}</b><span>progress</span><b>{Math.round(displayJob.progress * 100)}%</b><span>elapsed</span><b>{elapsedLabel(displayJob)}</b><span>remaining</span><b>{remainingLabel(displayJob) || "—"}</b><span>active jobs</span><b>{activeJobs}</b></section>{["queued", "running"].includes(displayJob.status) && <button className="danger memory" onClick={() => void cancelJob(displayJob.id)}>Cancel {displayJob.kind === "flash" ? "generation" : "task"}</button>}</> : <div className="drawer-empty"><span>♫</span><strong>No active generation</strong><p>Your next Flash job will appear here with live progress and cancellation.</p></div>}</aside>}
    {drawer === "details" && <aside className="left-drawer details-drawer" style={{ width: leftDrawerWidth }}><div className="drawer-resizer right" role="separator" aria-label="Resize Details panel" onPointerDown={beginDrawerResize} /><div className="drawer-head"><div><div className="eyebrow">SONG DETAILS</div><h2>{selectedSong?.title ?? "No song selected"}</h2></div><button aria-label="Close Details" onClick={() => setDrawer(null)}>✕</button></div>{selectedSong ? <><p className="details-summary">{selectedSong.description}</p><section className="card kv"><span>artist</span><b>{selectedSong.artist || "Not set"}</b><span>album</span><b>{selectedSong.album || "Not set"}</b><span>genre</span><b>{selectedSong.genre || "Not set"}</b><span>year / track</span><b>{[selectedSong.year, selectedSong.track_number].filter(Boolean).join(" / ") || "Not set"}</b><span>type</span><b>{selectedSong.instrumental ? "Instrumental" : "Vocal"}</b><span>seed</span><b>{selectedSong.seed}</b>{selectedSong.plan && Object.entries(selectedSong.plan).filter(([key]) => ["bpm", "keyscale", "timesignature", "language", "duration"].includes(key)).map(([key, value]) => <div key={key} style={{ display: "contents" }}><span>{({ bpm: "planned BPM", keyscale: "planned key", timesignature: "beats per bar", language: "sung language", duration: "planned seconds" } as Record<string, string>)[key]}</span><b>{String(value)}</b></div>)}<span>lyrics</span><b>{selectedSong.timed_lyrics?.lines?.length ? `${selectedSong.timed_lyrics.lines.length} timed lines` : "not synchronized"}</b><span>created</span><b>{selectedSong.created_at}</b></section>{(selectedSong.generated_score || selectedSong.score) && <details className="details-lyrics"><summary>ABC score</summary><pre>{selectedSong.generated_score || selectedSong.score}</pre><button onClick={() => { reuseSong(selectedSong); setScore(selectedSong.generated_score || selectedSong.score || ""); setScoreMode("follow"); setMoreOptions(true); setDrawer(null); }}>Use this score in Create</button></details>}{selectedSong.lyrics && <section className="details-lyrics"><div className="eyebrow">LYRICS</div><pre>{selectedSong.lyrics}</pre></section>}{selectedSong.english_translation && <section className="details-lyrics"><div className="eyebrow">ENGLISH TRANSLATION</div><pre>{selectedSong.english_translation}</pre></section>}<div className="detail-actions"><button onClick={() => editSong(selectedSong)}>Edit details</button><button disabled={!status?.lyrics_sync.ready || selectedSong.instrumental} onClick={() => void startLyricsSync(selectedSong)}>{selectedSong.timed_lyrics?.lines?.length ? "Re-sync lyrics" : selectedSong.lyrics?.trim() ? "Sync lyrics" : "Extract lyrics"}</button><button onClick={() => void openAudioEditor(selectedSong)}>Studio</button><button onClick={() => void openVideoStudio(selectedSong)}>Make video</button><button onClick={() => reuseSong(selectedSong)}>Reuse song</button><button onClick={() => downloadSong(selectedSong)}>Download WAV</button><button onClick={() => void openSongFolder(songFolderName(selectedSong))}>Open folder</button></div></> : <div className="drawer-empty"><span>♫</span><strong>Select a song</strong><p>Choose a library song to see its saved prompt, seed, lyrics, and actions.</p></div>}</aside>}
    {videoTool && <section className="tool-workspace video-tool-workspace" aria-label={`Video Studio for ${videoTool.song.title}`}><header className="tool-head"><div><div className="eyebrow">STUDIO TOOL</div><h2>Video Studio</h2><span>{videoTool.song.title} · local visualizer and MP4 renderer</span></div><button onClick={() => setVideoTool(null)}>Close</button></header><iframe title={`Video Studio — ${videoTool.song.title}`} src={videoTool.url} allow="autoplay" /></section>}
    {activeEditorSong && <SongStudio key={activeEditorSong.id} song={activeEditorSong} mixUrl={editorSource} stemJob={utilityJob?.kind === "stems" ? utilityJob : null} stemsReady={Boolean(status?.stems.ready)} soundEffectsReady={Boolean(status?.sound_effects.ready)} soundEffectsDetail={status?.sound_effects.detail ?? "Sound-effects setup is not installed."} onStartStems={() => void startStudioStems()} onClose={() => { setEditorSong(null); void refresh(); }} />}
    {templatesOpen && <div className="modal-backdrop" role="presentation" onPointerDown={(event) => { if (event.target === event.currentTarget) setTemplatesOpen(false); }}>
      <section className="template-browser" role="dialog" aria-modal="true" aria-labelledby="template-browser-title">
        <div className="modal-head template-head"><div><div className="eyebrow">FLASH TEMPLATES</div><h2 id="template-browser-title">Start with a template</h2></div><button aria-label="Close templates" onClick={() => setTemplatesOpen(false)}>✕</button></div>
        <div className="template-grid">{Object.entries(STYLE_PRESETS).map(([name, preset]) => <button type="button" className="template-card" key={name} onClick={() => choosePreset(name)}><img className="template-art" src={TEMPLATE_ART[name]} alt="" /><span><strong>{name}</strong><small>{preset.genre}. {preset.mood}</small></span><b>Use template</b></button>)}</div>
      </section>
    </div>}
    {promptHelpOpen && <div className="modal-backdrop" role="presentation" onPointerDown={(event) => { if (event.target === event.currentTarget) setPromptHelpOpen(false); }}>
      <section className="modal-card prompt-helper" role="dialog" aria-modal="true" aria-labelledby="prompt-helper-title">
        <div className="modal-head"><h2 id="prompt-helper-title">Build a Flash caption</h2><button aria-label="Close" onClick={() => setPromptHelpOpen(false)}>✕</button></div>
        <label>Sound and voice<textarea rows={4} value={captionDraft} onChange={event => setCaptionDraft(event.target.value)} placeholder="Dusty soul with a close, breathy alto and electric piano." /></label>
        <label>Arrangement<textarea rows={2} value={arrangementDraft} onChange={event => setArrangementDraft(event.target.value)} placeholder="A brushed snare enters in the second verse. Backing voices answer the final hook." /></label>
        <label>Mix and mood<textarea rows={2} value={productionDraft} onChange={event => setProductionDraft(event.target.value)} placeholder="Warm tape saturation, a small room and a wistful finish." /></label>
        <div className="modal-actions"><button onClick={() => setPromptHelpOpen(false)}>Cancel</button><button className="primary" disabled={![captionDraft, arrangementDraft, productionDraft].some(v => v.trim())} onClick={() => { setDescription([captionDraft, arrangementDraft, productionDraft].map(v => v.trim()).filter(Boolean).join(" ")); setPromptHelpOpen(false); }}>Use caption</button></div>
      </section>
    </div>}
    {confirmClear && <div className="modal-backdrop" role="presentation" onPointerDown={(event) => { if (event.target === event.currentTarget) setConfirmClear(false); }}>
      <section className="modal-card" role="dialog" aria-modal="true" aria-labelledby="clear-fields-title">
        <div className="modal-head"><div><div className="eyebrow">CREATE</div><h2 id="clear-fields-title">Clear the song form?</h2></div><button type="button" aria-label="Close" onClick={() => setConfirmClear(false)}>✕</button></div>
        <p className="modal-note">This resets title, description, lyrics, extras, and prompt-voice slots to the Create defaults. Saved songs, templates, playlists, workspaces, and Studio projects stay untouched.</p>
        <div className="modal-actions"><button type="button" onClick={() => setConfirmClear(false)}>Keep writing</button><button type="button" className="danger" onClick={applyCreateDefaults}>Clear fields</button></div>
      </section>
    </div>}
    {lyricAssist && <div className="modal-backdrop" role="presentation" onPointerDown={(event) => { if (event.target === event.currentTarget && !lyricBusy) setLyricAssist(null); }}>
      <section className="modal-card lyric-assist-modal" role="dialog" aria-modal="true" aria-labelledby="lyric-assist-title">
        <div className="modal-head"><div><div className="eyebrow">WRITING</div><h2 id="lyric-assist-title">{lyricAssist.mode === "optimize" ? "Optimize lyrics" : lyricAssist.lyricsOnly ? "Draft lyrics from description" : "What kind of song do you want?"}</h2></div><button aria-label="Close" disabled={lyricBusy} onClick={() => setLyricAssist(null)}>✕</button></div>
        {lyricAssist.mode === "generate" && !lyricPreview && <label>Describe the song — genre, story, who it is for.<textarea rows={5} autoFocus value={lyricIdea} onChange={(event) => setLyricIdea(event.target.value)} placeholder="A techno song about my dog Charlie…" /></label>}
        {lyricAssist.mode === "optimize" && !lyricPreview && <p className="modal-note">This rewrites the current lyrics with Flash section tags. Meaning stays; repeats get tightened. Preview before Apply.</p>}
        {lyricPreview && lyricAssist.mode === "generate" && !lyricAssist.lyricsOnly && <label>Title<input value={lyricPreviewTitle} onChange={(event) => setLyricPreviewTitle(event.target.value)} placeholder="Song title" /></label>}
        {lyricPreview && lyricPreviewDescription && !lyricAssist.lyricsOnly && <label>Music description<textarea rows={8} value={lyricPreviewDescription} onChange={(event) => setLyricPreviewDescription(event.target.value)} /><small>Apply writes this into Music Description.</small></label>}
        {lyricPreview && <label>{lyricAssist.mode === "generate" ? "Lyrics" : "Lyrics preview"}<textarea rows={lyricAssist.mode === "generate" ? 10 : 14} value={lyricPreview} onChange={(event) => setLyricPreview(event.target.value)} /><small>{lyricAssist.lyricsOnly ? "Applying this draft fills the Lyrics field." : lyricAssist.mode === "generate" ? "Apply fills title, music description, and lyrics on Create." : "Section tags only. Apply writes this into the lyrics box."}</small></label>}
        {lyricError && <div className="error">{lyricError}</div>}
        <p className="modal-note">{writingEnabled ? "This uses your enabled Writing key." : writingConfigured ? "The first generate turns Writing Enable on so this key can be used. Uncheck Enable in KEYS later to stop spending." : "Save a Writing key in KEYS first."}</p>
        <div className="modal-actions">
          <button disabled={lyricBusy} onClick={() => setLyricAssist(null)}>Cancel</button>
          {!lyricPreview && lyricAssist.mode === "generate" && <button disabled={lyricBusy} onClick={() => void runLyricAssist(true)}>{lyricBusy ? "Writing…" : "Surprise me"}</button>}
          {!lyricPreview && <button className="primary" disabled={lyricBusy} onClick={() => void runLyricAssist(false)}>{lyricBusy ? "Writing…" : lyricAssist.mode === "optimize" ? "Optimize" : "Write song"}</button>}
          {lyricPreview && <button disabled={lyricBusy} onClick={() => void runLyricAssist(lyricAssist.mode === "generate" && !lyricIdea.trim())}>Try again</button>}
          {lyricPreview && <button className="primary" disabled={!lyricsHaveWords(lyricPreview)} onClick={applyLyricAssist}>{lyricAssist.lyricsOnly ? "Use these lyrics" : lyricAssist.mode === "generate" ? "Apply song" : "Apply to lyrics"}</button>}
        </div>
      </section>
    </div>}
    {collectionDialog && <div className="modal-backdrop" role="presentation" onPointerDown={(event) => { if (event.target === event.currentTarget) setCollectionDialog(null); }}><section className="modal-card collection-dialog" role="dialog" aria-modal="true" aria-labelledby="collection-dialog-title"><div className="modal-head"><div><div className="eyebrow">LIBRARY</div><h2 id="collection-dialog-title">New {collectionDialog}</h2></div><button onClick={() => setCollectionDialog(null)}>✕</button></div><label>{collectionDialog === "playlist" ? "Playlist" : "Workspace"} name<input autoFocus maxLength={80} value={collectionName} onChange={(event) => setCollectionName(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter") void saveCollection(); }} placeholder={collectionDialog === "playlist" ? "Road trip favorites" : "Album project"} /></label><p className="modal-note">{collectionDialog === "playlist" ? "A song can appear in as many playlists as you like." : "Moving a song here changes its primary workspace. Every song belongs to one workspace."}</p>{error && <div className="error">{error}</div>}<div className="modal-actions"><button onClick={() => setCollectionDialog(null)}>Cancel</button><button className="primary" disabled={libraryBusy || !collectionName.trim()} onClick={() => void saveCollection()}>{libraryBusy ? "Creating…" : `Create ${collectionDialog}`}</button></div></section></div>}
    {editingSong && <div className="modal-backdrop" role="presentation" onPointerDown={(event) => { if (event.target === event.currentTarget) setEditingSong(null); }}>
      <section className="modal-card" role="dialog" aria-modal="true" aria-labelledby="edit-song-title">
        <div className="modal-head"><div><div className="eyebrow">LIBRARY</div><h2 id="edit-song-title">Edit song details</h2></div><button aria-label="Close" onClick={() => setEditingSong(null)}>✕</button></div>
        <section className="edit-cover-section"><div className={`edit-cover-preview ${coverSources[editingSong.id] ? "has-cover" : ""}`} style={coverSources[editingSong.id] ? { backgroundImage: `url(${coverSources[editingSong.id]})` } : undefined}>{!coverSources[editingSong.id] && <span>♪</span>}</div><div className="edit-cover-actions"><strong>Cover artwork</strong><p>This artwork is embedded in MP3 and FLAC downloads.</p><input ref={coverUploadInput} className="cover-upload-input" type="file" accept="image/png,image/jpeg,image/webp" onChange={(event) => { const file = event.target.files?.[0]; if (file) void uploadEditedCover(file); }} /><button type="button" disabled={libraryBusy} onClick={() => coverUploadInput.current?.click()}>Upload your own art</button><label>AI visual direction<input value={editCoverDirection} onChange={(event) => setEditCoverDirection(event.target.value)} placeholder="Optional — leave blank to use the song details" /></label><button type="button" className="cover-regenerate-button" disabled={libraryBusy || !status?.cover_art.ready || Boolean(utilityJob && utilityJob.kind === "cover_art" && ["queued", "running"].includes(utilityJob.status))} onClick={() => void regenerateEditedCover()}>{utilityJob && utilityJob.kind === "cover_art" && ["queued", "running"].includes(utilityJob.status) ? "Generating cover…" : "Regenerate cover art"}</button>{utilityJob?.kind === "cover_art" && ["queued", "running"].includes(utilityJob.status) && <div className="edit-cover-job"><span>{utilityJob.phase}</span><b>{Math.round(utilityJob.progress * 100)}%</b><div className="progress"><i style={{ width: `${Math.round(utilityJob.progress * 100)}%` }} /></div></div>}{utilityJob?.kind === "cover_art" && utilityJob.status === "failed" && <div className="error">{utilityJob.error || "Cover generation failed."}</div>}</div></section>
        <label>Song title<input autoFocus value={editTitle} maxLength={120} onChange={(event) => setEditTitle(event.target.value)} /></label>
        <div className="metadata-grid"><label>Artist<input value={editArtist} maxLength={160} onChange={(event) => setEditArtist(event.target.value)} placeholder="Artist or band name" /></label><label>Album<input value={editAlbum} maxLength={160} onChange={(event) => setEditAlbum(event.target.value)} placeholder="Album name" /></label><label>Genre<input value={editGenre} maxLength={120} onChange={(event) => setEditGenre(event.target.value)} placeholder="Genre" /></label><label>Year<input value={editYear} inputMode="numeric" maxLength={4} onChange={(event) => setEditYear(event.target.value.replace(/\D/g, "").slice(0, 4))} placeholder="2026" /></label><label>Track number<input value={editTrackNumber} maxLength={7} onChange={(event) => setEditTrackNumber(event.target.value.replace(/[^\d/]/g, ""))} placeholder="1 or 1/12" /></label></div>
        <label>Music description<textarea rows={7} value={editDescription} onChange={(event) => setEditDescription(event.target.value)} /></label>
        {!editingSong.instrumental && <><label>Lyrics language<select value={editLyricsLanguage} onChange={(event) => setEditLyricsLanguage(event.target.value)}>{LYRIC_LANGUAGES.map(([code, name]) => <option value={code} key={code}>{name}</option>)}</select></label><label>Lyrics<div className="lyrics-toolbar edit-lyrics-toolbar"><div className="lyric-ai-actions"><button type="button" className="lyric-ai-button" disabled={!editLyrics.replace(/\[[^\]]+\]/g, "").trim()} onClick={() => openLyricAssist("edit", "optimize")}>Optimize</button><button type="button" className="lyric-ai-button generate" onClick={() => openLyricAssist("edit", "generate")}>Write song</button></div></div><textarea rows={10} value={editLyrics} onChange={(event) => setEditLyrics(event.target.value)} /></label><label>English translation (display only)<textarea rows={8} value={editTranslation} onChange={(event) => setEditTranslation(event.target.value)} placeholder="One translated line for each sung line" /><small>The translation appears beneath synchronized lyrics and is never sung.</small></label></>}
        <p className="modal-note">This updates the saved library details. If lyrics changed, run Re-sync lyrics so playback timing matches the new words.</p>
        <div className="modal-actions"><button onClick={() => setEditingSong(null)}>Cancel</button><button className="primary" disabled={libraryBusy || !editTitle.trim()} onClick={() => void saveSongDetails()}>{libraryBusy ? "Saving…" : "Save changes"}</button></div>
      </section>
    </div>}
    {deleteTargets.length > 0 && <div className="modal-backdrop" role="presentation" onPointerDown={(event) => { if (event.target === event.currentTarget) setDeleteTargets([]); }}>
      <section className="modal-card confirm-card" role="alertdialog" aria-modal="true" aria-labelledby="delete-song-title">
        <div className="eyebrow">{deleteTargets.length > 1 ? "DELETE SONGS" : "DELETE SONG"}</div>
        <h2 id="delete-song-title">{deleteTargets.length === 1 ? `Remove “${deleteTargets[0].title}”?` : `Remove ${deleteTargets.length} songs?`}</h2>
        <p>{deleteTargets.length === 1 ? "This permanently removes its WAV file and saved details from the Studio library." : "This permanently removes their WAV files and saved details from the Studio library."}</p>
        {deleteError && <div className="error">{deleteError}</div>}
        <div className="modal-actions"><button onClick={() => setDeleteTargets([])}>Keep {deleteTargets.length === 1 ? "song" : "songs"}</button><button className="danger" disabled={libraryBusy} onClick={() => void removeSong()}>{libraryBusy ? "Deleting…" : deleteTargets.length === 1 ? "Delete song" : `Delete ${deleteTargets.length} songs`}</button></div>
      </section>
    </div>}
    {coverTarget && <div className="modal-backdrop" role="presentation" onPointerDown={(event) => { if (event.target === event.currentTarget) setCoverTarget(null); }}>
      <section className="modal-card cover-dialog" role="dialog" aria-modal="true" aria-labelledby="cover-title">
        <div className="modal-head"><div><div className="eyebrow">COVER ART</div><h2 id="cover-title">Regenerate “{coverTarget.title}”</h2></div><button onClick={() => setCoverTarget(null)}>✕</button></div>
        <div className="cover-dialog-preview">{coverSources[coverTarget.id] ? <img src={coverSources[coverTarget.id]} alt="Current cover" /> : <span>♫</span>}<p>The new image replaces this cover only after generation succeeds.</p></div>
        <label>Optional visual direction<textarea autoFocus rows={5} value={coverDirection} onChange={(event) => setCoverDirection(event.target.value)} placeholder="Example: close-up red high heels beside a neon dance floor. Leave blank to use the saved song details." /></label>
        <p className="modal-note">The saved title, music description, and lyrics are always included. This box lets you steer the subject or composition.</p>
        <div className="modal-actions"><button onClick={() => setCoverTarget(null)}>Cancel</button><button className="primary" disabled={libraryBusy} onClick={() => void startCover()}>{libraryBusy ? "Starting…" : "Generate new cover"}</button></div>
      </section>
    </div>}
    {downloadNotice && <div className="download-toast" role="status" aria-live="polite"><span aria-hidden="true">✓</span><div><strong>Download started</strong><p>{downloadNotice.replace(/^Download started — /, "")}</p></div><button aria-label="Dismiss download message" onClick={() => setDownloadNotice("")}>✕</button></div>}
    {stemTarget && <div className="modal-backdrop" role="presentation" onPointerDown={(event) => { if (event.target === event.currentTarget && utilityJob?.kind !== "stems") setStemTarget(null); }}>
      <section className="modal-card stems-dialog" role="dialog" aria-modal="true" aria-labelledby="stems-title">
        <div className="modal-head"><div><div className="eyebrow">STEM EXTRACTION</div><h2 id="stems-title">Separate “{stemTarget.title}”</h2></div><button onClick={() => setStemTarget(null)}>✕</button></div>
        {utilityJob?.kind === "stems" && utilityJob.status === "succeeded" && utilityJob.result?.folder === songFolderName(stemTarget) && utilityJob.result?.files ? <><p className="modal-note">Your stems are ready. The original WAV was not changed.</p><div className="stem-downloads">{utilityJob.result.files.map((file: any) => <button key={file.name} onClick={() => void downloadUrl(file.url).then((url) => { const link = document.createElement("a"); link.href = url; link.download = file.name; link.click(); })}>Download {file.name}</button>)}</div><div className="modal-actions"><button className="primary" onClick={() => setStemTarget(null)}>Done</button></div></> : <>
          <p className="modal-note">Demucs runs locally on your GPU. Flash generation waits while separation is running so the two models do not fight over VRAM.</p>
          <div className="stem-choices"><button className={stemMode === "2" ? "active" : ""} onClick={() => setStemMode("2")}><strong>2 stems</strong><span>Vocals + Instrumental</span></button><button className={stemMode === "4" ? "active" : ""} onClick={() => setStemMode("4")}><strong>4 stems</strong><span>Vocals, Drums, Bass + Other</span></button><button className={stemMode === "6" ? "active" : ""} onClick={() => setStemMode("6")}><strong>6 stems</strong><span>Vocals, Drums, Bass, Guitar, Piano + Other</span></button></div>
          {utilityJob?.kind === "stems" && ["queued", "running"].includes(utilityJob.status) ? <div className="job-banner"><strong>{utilityJob.phase}</strong><div className="progress"><i style={{ width: `${Math.round(utilityJob.progress * 100)}%` }} /></div><div className="modal-actions"><button className="danger" onClick={() => void cancelJob(utilityJob.id)}>Cancel extraction</button></div></div> : <div className="modal-actions"><button onClick={() => setStemTarget(null)}>Cancel</button><button className="primary" disabled={libraryBusy} onClick={() => void startStems()}>{libraryBusy ? "Starting…" : "Extract stems"}</button></div>}
        </>}
      </section>
    </div>}
  </div>;
}
