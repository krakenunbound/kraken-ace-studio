import type { TimedLyrics } from "./api";

export default function KaraokeLyrics({ lyrics, currentTime }: { lyrics?: TimedLyrics | null; currentTime: number }) {
  const lines = lyrics?.lines ?? [];
  if (!lines.length) return null;
  if (currentTime < lines[0].start) {
    return <section className="karaoke karaoke-intro" aria-label="Synchronized lyrics">Waiting for vocals</section>;
  }
  const performingIndex = lines.findIndex((line) => currentTime >= line.start && currentTime < line.end);
  let focusIndex = performingIndex;
  if (focusIndex < 0) {
    const upcoming = lines.findIndex((line) => line.start > currentTime);
    focusIndex = upcoming >= 0 ? upcoming : lines.length - 1;
  }
  const lineHeight = 76;
  return <section className="karaoke" aria-label="Synchronized lyrics">
    <div className="karaoke-focus" aria-hidden="true" />
    <div className="karaoke-track" style={{ transform: `translateY(${104 - focusIndex * lineHeight}px)` }}>
      {lines.map((line, index) => <div className={`karaoke-line ${index === performingIndex ? "active" : currentTime >= line.end ? "past" : "future"}`} key={`${line.index}-${line.start}`}>
        <div className="karaoke-original">{line.words?.length ? line.words.map((word, wordIndex, words) => {
          const state = currentTime >= word.end ? "sung" : currentTime >= word.start ? "singing" : "waiting";
          return <span className={state} key={`${word.start}-${wordIndex}`}>{word.text}{wordIndex < words.length - 1 ? " " : ""}</span>;
        }) : line.text}</div>
        {line.translation && <div className="karaoke-translation">{line.translation}</div>}
      </div>)}
    </div>
  </section>;
}
