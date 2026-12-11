import { watchAmbientAudio } from "./ambientAudio";
import { useEffect, useImperativeHandle, useMemo, useRef, useState, type RefObject } from "react";
import { type Job, type Playlist, type Song, type Workspace } from "./api";
import EqPanel from "./EqPanel";
import KaraokeLyrics from "./KaraokeLyrics";
import { EQ_BANDS as BANDS } from "./eqProfiles";
import useAutoEq from "./useAutoEq";
import { eqHeadroomGain } from "./eqHeadroom";
import { RADIO_FILTERS_KEY, emptyRadioFilters, loadRadioFilters, filterRadioSongs, radioFilterOptions, type RadioFilters } from "./radioFilters";

import "./RadioPage.css";

function clock(value: number) {
  const seconds = Math.max(0, Math.floor(value || 0));
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}

type RepeatMode = "off" | "all" | "one";

// Keep word-by-word animation local so it does not rerender the whole station queue.
function RadioKaraoke({ audio, song }: { audio: RefObject<HTMLAudioElement | null>; song: Song }) {
  const [time, setTime] = useState(0);
  useEffect(() => {
    const element = audio.current;
    if (!element) return;
    const update = () => setTime(element.currentTime || 0);
    let frame = 0;
    const follow = () => {
      if (!element.paused) update();
      frame = requestAnimationFrame(follow);
    };
    update();
    element.addEventListener("timeupdate", update);
    element.addEventListener("seeking", update);
    element.addEventListener("loadedmetadata", update);
    frame = requestAnimationFrame(follow);
    return () => {
      cancelAnimationFrame(frame);
      element.removeEventListener("timeupdate", update);
      element.removeEventListener("seeking", update);
      element.removeEventListener("loadedmetadata", update);
    };
  }, [audio, song.id]);
  return <KaraokeLyrics lyrics={song.timed_lyrics} currentTime={time} />;
}

export type RadioControls = { pause: () => void };

type Props = {
  active: boolean;
  ref: RefObject<RadioControls | null>;
  songs: Song[];
  releasingSongIds?: string[];
  playlists: Playlist[];
  workspaces: Workspace[];
  audioSources: Record<string, string>;
  coverSources: Record<string, string>;
  coverArtReady: boolean;
  lyricsSyncReady: boolean;
  lyricsJobs: Job[];
  onSyncLyrics: (song: Song) => Promise<void>;
  onRateSong: (song: Song, rating: number) => Promise<void>;
  onEnsureLyrics: (song: Song) => void;
  onAddToPlaylist: (song: Song, playlist: Playlist) => Promise<void>;
  onEditSong: (song: Song) => void;
  onGenerateCover: (song: Song) => void;
  onDeleteSong: (song: Song) => void;
};

export default function RadioPage({ active: visible, ref, songs, releasingSongIds, playlists, workspaces, audioSources, coverSources, coverArtReady, lyricsSyncReady, lyricsJobs, onSyncLyrics, onRateSong, onEnsureLyrics, onAddToPlaylist, onEditSong, onGenerateCover, onDeleteSong }: Props) {
  const audio = useRef<HTMLAudioElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const graph = useRef<{ context: AudioContext; source: MediaElementAudioSourceNode; preamp: GainNode; filters: BiquadFilterNode[]; analyser: AnalyserNode; unwatch: () => void } | null>(null);
  const [sourceKey, setSourceKey] = useState(() => localStorage.getItem("ace-radio-source") || "all");
  const [stationFilters, setStationFilters] = useState<RadioFilters>(() => {
    try { return loadRadioFilters(localStorage.getItem(RADIO_FILTERS_KEY)); } catch { return emptyRadioFilters(); }
  });
  const [filterDraft, setFilterDraft] = useState<RadioFilters | null>(null);
  const filterDialog = useRef<HTMLDialogElement>(null);
  useEffect(() => { if (visible && filterDraft && filterDialog.current && !filterDialog.current.open) filterDialog.current.showModal(); }, [filterDraft, visible]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [playing, setPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [volume, setVolume] = useState(1);
  const [shuffle, setShuffle] = useState(false);
  const [repeat, setRepeat] = useState<RepeatMode>("all");
  const [eqLive, setEqLive] = useState(false);
  const [error, setError] = useState("");
  const [actionSongId, setActionSongId] = useState<string | null>(null);
  const [lyricsVisible, setLyricsVisible] = useState(true);
  const [syncSubmitting, setSyncSubmitting] = useState(false);
  const [ratingSaving, setRatingSaving] = useState(false);
  const ratingPending = useRef(false);
  const wantPlay = useRef(false);
  const pendingPlayId = useRef<string | null>(null);
  const shuffleHistory = useRef<string[]>([]);

  useImperativeHandle(ref, () => ({
    pause() {
      wantPlay.current = false;
      pendingPlayId.current = null;
      audio.current?.pause();
    },
  }), []);

  const sourceSongs = useMemo(() => {
    if (sourceKey.startsWith("playlist:")) {
      const list = playlists.find((item) => item.id === sourceKey.slice(9));
      const ids = new Set(list?.song_ids || []);
      return songs.filter((song) => ids.has(song.id));
    }
    if (sourceKey.startsWith("workspace:")) {
      const space = workspaces.find((item) => item.id === sourceKey.slice(10));
      const ids = new Set(space?.song_ids || []);
      return songs.filter((song) => ids.has(song.id));
    }
    return songs;
  }, [songs, playlists, workspaces, sourceKey]);
  const queue = useMemo(() => filterRadioSongs(sourceSongs, stationFilters), [sourceSongs, stationFilters]);
  const genreOptions = useMemo(() => radioFilterOptions(songs, "genre"), [songs]);
  const languageOptions = useMemo(() => radioFilterOptions(songs, "language"), [songs]);
  const filterCount = stationFilters.genres.length + stationFilters.languages.length + stationFilters.kinds.length + Number(Boolean(stationFilters.search));

  function changeFilters(next: RadioFilters) {
    shuffleHistory.current = [];
    const nextQueue = filterRadioSongs(sourceSongs, next);
    const nextIndex = nextQueue.findIndex(song => song.id === current?.id);
    // Preserve playback when the current song still matches. Otherwise pause
    // before changing the queue, so an unrelated replacement never auto-starts.
    if (nextIndex < 0) { wantPlay.current = false; pendingPlayId.current = null; audio.current?.pause(); }
    setActionSongId(null);
    setSelectedId(nextQueue[Math.max(0, nextIndex)]?.id ?? null);
    setStationFilters(next);
    try { localStorage.setItem(RADIO_FILTERS_KEY, JSON.stringify(next)); } catch { /* keep in memory */ }
  }
  function toggleFilter(group: "genres" | "languages" | "kinds", value: string, checked: boolean) {
    if (!filterDraft) return;
    setFilterDraft({ ...filterDraft, [group]: checked ? [...filterDraft[group], value] : filterDraft[group].filter(item => item !== value) });
  }

  const index = Math.max(0, queue.findIndex(song => song.id === selectedId));
  const current = queue[index] ?? null;
  const src = current ? audioSources[current.id] : undefined;
  const currentFolder = current?.folder_name || current?.folder?.split(/[\\/]/).filter(Boolean).at(-1);
  const lyricsJob = currentFolder ? lyricsJobs.find(job => job.folder === currentFolder) : undefined;
  const lyricsSyncBusy = lyricsJob?.status === "queued" || lyricsJob?.status === "running";
  const lyricsError = lyricsJob?.status === "failed" ? lyricsJob.error || "Lyric extraction failed." : null;
  const releasing = Boolean(current && releasingSongIds?.includes(current.id));
  const { autoEq, setAutoEq, autoPreset, preset, displayGains, displayGainsRef, applyPreset, setBand } = useAutoEq(current);

  useEffect(() => { localStorage.setItem("ace-radio-source", sourceKey); }, [sourceKey]);

  useEffect(() => {
    const element = audio.current;
    return () => {
      element?.pause();
      if (element) { element.removeAttribute("src"); element.load(); }
      const active = graph.current;
      graph.current = null;
      active?.unwatch();
      if (active) void active.context.close().catch(() => undefined);
    };
  }, []);

  useEffect(() => {
    const element = audio.current;
    if (!element) return;
    setCurrentTime(0); setDuration(0); setPlaying(false); setError("");
    if (!src || releasing) {
      element.pause(); element.removeAttribute("src"); element.load();
      return;
    }
    element.src = src;
    if (current && selectedId !== current.id) setSelectedId(current.id);
    if (pendingPlayId.current === current?.id) {
      pendingPlayId.current = null;
      playElement(element);
    }
  }, [current?.id, src, releasing]);

  function connectGraph(element: HTMLAudioElement) {
    const active = graph.current;
    if (active) {
      if (active.context.state === "suspended") void active.context.resume().catch(reason => setError(String(reason)));
      return;
    }
    const context = new AudioContext();
    try {
      const source = context.createMediaElementSource(element);
      const filters = BANDS.map((frequency, band) => {
        const filter = context.createBiquadFilter();
        filter.type = band === 0 ? "lowshelf" : band === BANDS.length - 1 ? "highshelf" : "peaking";
        filter.frequency.value = frequency;
        filter.Q.value = band === 0 || band === BANDS.length - 1 ? 0.7 : 1;
        filter.gain.value = displayGainsRef.current[band] ?? 0;
        return filter;
      });
      const analyser = context.createAnalyser();
      analyser.fftSize = 256;
      analyser.smoothingTimeConstant = 0.82;
      const preamp = context.createGain();
      preamp.gain.value = eqHeadroomGain(filters, context.sampleRate);
      source.connect(preamp);
      preamp.connect(filters[0]);
      filters.forEach((filter, band) => filter.connect(filters[band + 1] || analyser));
      analyser.connect(context.destination);
      const unwatch = watchAmbientAudio(analyser, () => element.paused || element.muted ? 0 : 1);
      graph.current = { context, source, preamp, filters, analyser, unwatch };
      setEqLive(true);
      void context.resume().catch(reason => setError(String(reason)));
    } catch (reason) {
      void context.close().catch(() => undefined);
      throw reason;
    }
  }

  function playElement(element: HTMLAudioElement) {
    try { connectGraph(element); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "Could not connect the equalizer."); return; }
    void element.play().catch(reason => {
      if (reason?.name === "AbortError") return;
      wantPlay.current = false;
      setError(reason instanceof Error ? reason.message : "Could not play this song.");
    });
  }

  useEffect(() => {
    const active = graph.current;
    if (!active) return;
    active.filters.forEach((filter, band) => { filter.gain.value = displayGains[band] ?? 0; });
    active.preamp.gain.value = eqHeadroomGain(active.filters, active.context.sampleRate);
  }, [displayGains]);

  useEffect(() => {
    const element = audio.current; const surface = canvas.current;
    if (!visible || !element || !surface) return;
    const paint = surface.getContext("2d");
    const data = new Uint8Array(128);
    let frame = 0;
    const draw = () => {
      frame = requestAnimationFrame(draw);
      const analyser = graph.current?.analyser;
      if (analyser) analyser.getByteFrequencyData(data);
      const ratio = window.devicePixelRatio || 1;
      const width = surface.clientWidth; const height = surface.clientHeight;
      if (surface.width !== width * ratio || surface.height !== height * ratio) {
        surface.width = width * ratio; surface.height = height * ratio; paint?.setTransform(ratio, 0, 0, ratio, 0, 0);
      }
      if (!paint) return;
      paint.clearRect(0, 0, width, height);
      const bars = 48; const gap = 3; const barWidth = Math.max(2, (width - gap * (bars - 1)) / bars);
      const gradient = paint.createLinearGradient(0, height, width, 0);
      gradient.addColorStop(0, "#55e6ee"); gradient.addColorStop(0.55, "#7d65f4"); gradient.addColorStop(1, "#b654ff");
      paint.fillStyle = gradient;
      for (let i = 0; i < bars; i += 1) {
        const sample = analyser ? data[Math.floor(i * data.length / bars)] / 255 : 0.08;
        paint.fillRect(i * (barWidth + gap), height - Math.max(2, sample * height), barWidth, Math.max(2, sample * height));
      }
    };
    draw();
    return () => cancelAnimationFrame(frame);
  }, [current?.id, visible]);

  function go(step: number) {
    if (!queue.length) return;
    let next = index + step;
    if (shuffle && queue.length > 1) {
      const history = shuffleHistory.current;
      if (step < 0 && history.length) {
        const previous = history.pop();
        next = Math.max(0, queue.findIndex(song => song.id === previous));
      } else {
        const played = new Set([...history, current?.id]);
        let candidates = queue.filter(song => !played.has(song.id));
        if (!candidates.length) {
          if (repeat === "off") { wantPlay.current = false; audio.current?.pause(); return; }
          history.length = 0;
          candidates = queue.filter(song => song.id !== current?.id);
        }
        if (current) history.push(current.id);
        const picked = candidates[Math.floor(Math.random() * candidates.length)];
        next = queue.indexOf(picked);
      }
    } else {
      if (next >= queue.length) {
        if (repeat === "all") next = 0;
        else { wantPlay.current = false; audio.current?.pause(); return; }
      }
      if (next < 0) next = repeat === "all" ? queue.length - 1 : 0;
    }
    if (wantPlay.current) startTrack(next);
    else setSelectedId(queue[next].id);
  }

  function startTrack(songIndex: number) {
    const song = queue[songIndex];
    if (!song || releasingSongIds?.includes(song.id)) return;
    wantPlay.current = true;
    const element = audio.current;
    if (!element) return;
    if (current?.id !== song.id) {
      pendingPlayId.current = song.id;
      setSelectedId(song.id);
      return;
    }
    if (!src) { pendingPlayId.current = song.id; return; }
    playElement(element);
  }

  function toggle() {
    const element = audio.current; if (!element) return;
    if (element.paused) startTrack(index);
    else { wantPlay.current = false; element.pause(); }
  }

  async function rateCurrent(rating: number) {
    if (!current || ratingPending.current) return;
    ratingPending.current = true;
    setRatingSaving(true);
    setError("");
    try { await onRateSong(current, rating); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "Could not save your rating. Please try again."); }
    finally { ratingPending.current = false; setRatingSaving(false); }
  }

  async function syncCurrentLyrics() {
    if (!current || syncSubmitting || lyricsSyncBusy) return;
    setSyncSubmitting(true);
    setLyricsVisible(true);
    try { await onSyncLyrics(current); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "Could not start lyric synchronization."); }
    finally { setSyncSubmitting(false); }
  }

  return <section className={`radio-station main-view ${visible ? "active" : ""}`} aria-label="Radio station">
    <audio ref={audio} preload="metadata" crossOrigin="anonymous"
      onTimeUpdate={event => setCurrentTime(event.currentTarget.currentTime)}
      onDurationChange={event => setDuration(Number.isFinite(event.currentTarget.duration) ? event.currentTarget.duration : 0)}
      onPlay={() => { setPlaying(true); if (current && !current.instrumental && !current.timed_lyrics?.lines?.length) onEnsureLyrics(current); }}
      onPause={() => setPlaying(false)}
      onEnded={event => { if (repeat === "one") { event.currentTarget.currentTime = 0; playElement(event.currentTarget); } else go(1); }}
      onError={event => { if (event.currentTarget.error && event.currentTarget.getAttribute("src")) setError("This song could not be played. Check that its audio file is available."); }} />
    {visible && <>
    <div className="library-head"><div><div className="eyebrow">RADIO</div><h2>Station</h2></div><span>{queue.length} tracks</span></div>
    <div className="radio-layout">
      <aside className="radio-queue card">
        <label>Source
          <select value={sourceKey} onChange={(event) => { wantPlay.current = false; pendingPlayId.current = null; audio.current?.pause(); setActionSongId(null); shuffleHistory.current = []; setSourceKey(event.target.value); setSelectedId(null); }}>
            <option value="all">All songs</option>
            {workspaces.map((space) => <option key={space.id} value={`workspace:${space.id}`}>{space.name} (workspace)</option>)}
            {playlists.map((list) => <option key={list.id} value={`playlist:${list.id}`}>{list.name} (playlist)</option>)}
          </select>
        </label>
        <div className="radio-refine-bar">
          <input aria-label="Search station" type="search" value={stationFilters.search} placeholder="Search tracks…" onChange={event => changeFilters({ ...stationFilters, search: event.target.value })} />
          <button type="button" className={filterCount ? "radio-refine-button selected" : "radio-refine-button"} onClick={() => setFilterDraft({ ...stationFilters })}><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16" /><circle cx="8" cy="7" r="2" fill="currentColor" /><circle cx="16" cy="12" r="2" fill="currentColor" /><circle cx="10" cy="17" r="2" fill="currentColor" /></svg>Filters{filterCount > 0 && <span>{filterCount}</span>}</button>
        </div>
        {filterCount > 0 && <div className="radio-active-filters"><span>{[...stationFilters.genres.map(value => genreOptions.find(option => option.value === value)?.label || value), ...stationFilters.languages.map(value => languageOptions.find(option => option.value === value)?.label || value), ...stationFilters.kinds.map(value => value === "vocal" ? "Vocal" : "Instrumental")].join(" · ") || "Search active"}</span><button type="button" aria-label="Clear station filters" title="Clear filters" onClick={() => changeFilters(emptyRadioFilters())}>×</button></div>}
        <div className="radio-match-count">{queue.length} tracks{filterCount ? " · of " + sourceSongs.length + " in source" : ""}</div>
        <div className="radio-track-list">
          {queue.length === 0 && <p className="modal-note">{sourceSongs.length ? "No songs match these filters. Clear filters or choose different options." : "No songs in this source yet. Generate some in Create, or add tracks to a playlist."}</p>}
          {queue.map((song, songIndex) => <div className="radio-track-row" key={song.id}>
            <button type="button" className={`radio-track ${song.id === current?.id ? "active" : ""}`} onClick={() => { shuffleHistory.current = []; setActionSongId(null); startTrack(songIndex); }}>
              {coverSources[song.id] ? <img src={coverSources[song.id]} alt="" /> : <span className="radio-track-placeholder" aria-hidden="true">♫</span>}
              <span><strong>{song.title}</strong><small>{clock(song.duration || 0)}{Boolean(song.rating) && <span className="radio-queue-rating" aria-label={`${song.rating} out of 5 stars`}> · {"★".repeat(Math.max(0, Math.min(5, song.rating || 0)))}</span>}</small></span>
            </button>
            <button type="button" className="dots radio-track-dots" aria-label={`Curate ${song.title}`} aria-expanded={actionSongId === song.id} onClick={(event) => { event.stopPropagation(); setActionSongId((open) => open === song.id ? null : song.id); }}>•••</button>
            {actionSongId === song.id && <div className="radio-track-actions" role="menu">
              {playlists.length > 0 && <div className="radio-action-label">Add to playlist</div>}
              {playlists.map((playlist) => <button key={playlist.id} type="button" disabled={playlist.song_ids.includes(song.id)} onClick={() => { setActionSongId(null); void onAddToPlaylist(song, playlist); }}><span>♫</span>{playlist.name}{playlist.song_ids.includes(song.id) && <small>Added</small>}</button>)}
              {playlists.length > 0 && <div className="radio-action-divider" />}
              <button type="button" onClick={() => { setActionSongId(null); onEditSong(song); }}><span>✎</span>Edit details / rename</button>
              {coverArtReady && <button type="button" onClick={() => { setActionSongId(null); onGenerateCover(song); }}><span>✦</span>Generate cover art</button>}
              <button type="button" className="menu-danger" onClick={() => { setActionSongId(null); onDeleteSong(song); }}><span>⌫</span>Delete song</button>
            </div>}
          </div>)}
        </div>
      </aside>
      <div className="radio-stage card">
        {current ? <>
          <div className="radio-now">
            {coverSources[current.id] ? <img src={coverSources[current.id]} alt="" /> : <div className="radio-now-empty">♫</div>}
            <div><div className="eyebrow">NOW PLAYING</div><h3>{current.title}</h3><p>{current.instrumental ? "Instrumental" : "Vocal"}{current.genre ? ` · ${current.genre}` : ""}</p>
              <div className="radio-rating" role="group" aria-label={`Rate ${current.title}`} aria-busy={ratingSaving}>
                {[1, 2, 3, 4, 5].map((star) => <button key={star} type="button" className={(current.rating || 0) >= star ? "rated" : ""} aria-label={`Rate ${star} out of 5 stars`} aria-pressed={current.rating === star} title={`${star} out of 5 stars`} disabled={ratingSaving} onClick={() => void rateCurrent(star)}>★</button>)}
                <span aria-live="polite">{ratingSaving ? "Saving…" : current.rating ? `${current.rating}/5` : "Not rated"}</span>
                {Boolean(current.rating) && <button type="button" className="radio-rating-clear" disabled={ratingSaving} onClick={() => void rateCurrent(0)} aria-label="Clear rating">Clear</button>}
              </div>
            </div>
          </div>
          <canvas ref={canvas} className="radio-viz" />
          <div className="radio-transport">
            <button type="button" onClick={() => go(-1)} aria-label="Previous track" title="Previous">⏮</button>
            <button type="button" className="primary" onClick={toggle}>{playing ? "Pause" : "Play"}</button>
            <button type="button" onClick={() => go(1)} aria-label="Next track" title="Next">⏭</button>
            <button type="button" className={shuffle ? "active" : ""} aria-pressed={shuffle} onClick={() => { shuffleHistory.current = []; setShuffle(value => !value); }} title="Shuffle">Shuffle</button>
            <button type="button" className={repeat !== "off" ? "active" : ""} onClick={() => setRepeat((value) => value === "off" ? "all" : value === "all" ? "one" : "off")} title="Repeat">{repeat === "one" ? "Repeat one" : repeat === "all" ? "Repeat all" : "Repeat off"}</button>
          </div>
          <div className="radio-seek">
            <time>{clock(currentTime)}</time>
            <input aria-label="Song position" type="range" min={0} max={Math.max(duration, 0.01)} step="0.01" value={Math.min(currentTime, duration || 0)} onChange={(event) => { const value = Number(event.target.value); if (audio.current) audio.current.currentTime = value; setCurrentTime(value); }} />
            <time>{clock(duration || current.duration || 0)}</time>
            <span>VOL</span>
            <input aria-label="Volume" type="range" min={0} max={1} step="0.01" value={volume} onChange={(event) => { const value = Number(event.target.value); setVolume(value); if (audio.current) audio.current.volume = value; }} />
          </div>
          {!current.instrumental && <section className="radio-lyrics" aria-label="Radio karaoke">
            <div className="radio-lyrics-tools">
              <div className="eyebrow">KARAOKE LYRICS</div>
              <button type="button" aria-pressed={lyricsVisible} disabled={!current.timed_lyrics?.lines?.length} onClick={() => setLyricsVisible((visible) => !visible)}>{lyricsVisible ? "Hide lyrics" : "Show lyrics"}</button>
              <button type="button" disabled={!lyricsSyncReady || lyricsSyncBusy || syncSubmitting} onClick={() => void syncCurrentLyrics()}>{syncSubmitting || lyricsSyncBusy ? "Extracting…" : lyricsError ? "Retry extraction" : current.timed_lyrics?.lines?.length ? "Re-sync lyrics" : "Extract lyrics"}</button>
            </div>
            {lyricsSyncBusy && <p className="modal-note" role="status">{lyricsJob.phase || (lyricsJob.status === "queued" ? "Lyrics queued" : "Extracting lyrics")} · {Math.round(lyricsJob.progress * 100)}%</p>}
            {lyricsError && <p className="error" role="alert">{lyricsError}</p>}
            {lyricsVisible && (current.timed_lyrics?.lines?.length
              ? <RadioKaraoke key={current.id} audio={audio} song={current} />
              : !lyricsSyncBusy && !lyricsError && <p className="modal-note">{lyricsSyncReady ? "Play this track to extract and time its lyrics automatically." : "No timed lyrics yet."}</p>)}
            {!lyricsSyncReady && <p className="modal-note">Run Setup Lyrics Sync.bat in the ACE Studio folder to enable lyric extraction.</p>}
          </section>}
        </> : <div className="empty"><strong>{sourceSongs.length ? "No matching songs" : "Station is empty"}</strong><p>{sourceSongs.length ? "Change or clear the station filters to find tracks." : "Make a song or pick a playlist with tracks."}</p></div>}
        {error && <div className="error">{error}</div>}
      </div>
      <aside className="radio-eq card">
        <div className="eyebrow">10-BAND EQ</div>
        <EqPanel autoEq={autoEq} setAutoEq={setAutoEq} autoPreset={autoPreset} preset={preset} displayGains={displayGains} applyPreset={applyPreset} setBand={setBand} note={eqLive && autoEq ? "Auto EQ follows the track’s genre and description." : autoEq ? "Play a track to hear its automatic EQ preset." : "Your manual settings are saved on this computer."} />
      </aside>
    </div>
    {filterDraft && <dialog ref={filterDialog} className="radio-filter-dialog" aria-labelledby="radio-filter-title" onCancel={() => setFilterDraft(null)} onClick={event => { if (event.target === event.currentTarget) { const rect = event.currentTarget.getBoundingClientRect(); if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) setFilterDraft(null); } }}>
      <div className="radio-filter-heading"><div><h2 id="radio-filter-title">Station filters</h2></div><button type="button" aria-label="Close filters" autoFocus onClick={() => setFilterDraft(null)}>×</button></div>
      <div className="radio-filter-body">
        {[{key: "kinds" as const, title: "Voices", options: [{value: "vocal", label: "Vocal"}, {value: "instrumental", label: "Instrumental"}]}, {key: "genres" as const, title: "Genre & style", options: genreOptions}, {key: "languages" as const, title: "Language", options: languageOptions}].map(group => <section className="radio-filter-group" key={group.key} aria-label={group.title}>
          <div className="radio-filter-group-heading"><h3>{group.title}</h3><span>{filterDraft[group.key].length ? filterDraft[group.key].length + " selected" : "Any"}</span></div>
          <div className="radio-filter-choices">{group.options.map(option => <label className={filterDraft[group.key].includes(option.value) ? "radio-filter-choice checked" : "radio-filter-choice"} key={option.value}><input type="checkbox" checked={filterDraft[group.key].includes(option.value)} onChange={event => toggleFilter(group.key, option.value, event.target.checked)} /><span className="radio-choice-mark" aria-hidden="true">✓</span><span>{option.label}</span></label>)}</div>
        </section>)}
      </div>
      <div className="radio-filter-bottom"><div><strong>{filterRadioSongs(sourceSongs, filterDraft).length}</strong><span> matching tracks</span><small>Choose several. Leave a group empty for any.</small></div><div className="radio-filter-buttons"><button type="button" onClick={() => setFilterDraft({ ...emptyRadioFilters(), search: filterDraft.search })}>Reset</button><button type="button" className="primary" onClick={() => { changeFilters(filterDraft); setFilterDraft(null); }}>Apply filters</button></div></div>
    </dialog>}
    </>}
  </section>;
}
