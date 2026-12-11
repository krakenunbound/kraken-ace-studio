import { useEffect, useRef, useState } from "react";
import { audioUrl, type Job } from "./api";
import { watchAmbientAudio } from "./ambientAudio";

const RATE = 48000;

export default function FlashPreview({ job, onListening }: { job: Job; onListening: (active: boolean) => void }) {
  const [context, setContext] = useState<AudioContext | null>(null);
  const [error, setError] = useState("");
  const latest = useRef(job);
  latest.current = job;
  const notify = useRef(onListening);
  notify.current = onListening;

  useEffect(() => {
    if (!context) return;
    notify.current(true);
    const meter = context.createAnalyser();
    meter.fftSize = 256;
    const unwatch = watchAmbientAudio(meter);
    const controller = new AbortController();
    let timer: number | undefined;
    let frame = 0;
    let queuedUntil = 0;

    async function playAvailable(ctx: AudioContext) {
      if (controller.signal.aborted) return;
      try {
        const { audio_frames = 0, preview_url } = latest.current;
        if (preview_url && frame < audio_frames && queuedUntil - ctx.currentTime < 3) {
          const end = Math.min(frame + RATE * 3, audio_frames);
          const url = await audioUrl(preview_url);
          const response = await fetch(url + "?start=" + frame + "&end=" + end, { signal: controller.signal });
          if (!response.ok) throw new Error("Flash preview is unavailable. The finished song will appear in your library.");
          const samples = new Float32Array(await response.arrayBuffer());
          if (controller.signal.aborted) return;
          if (samples.length !== (end - frame) * 2) throw new Error("Flash returned an incomplete preview chunk.");
          const buffer = ctx.createBuffer(2, end - frame, RATE);
          const left = buffer.getChannelData(0);
          const right = buffer.getChannelData(1);
          for (let i = 0; i < left.length; i++) {
            left[i] = samples[i * 2];
            right[i] = samples[i * 2 + 1];
          }
          const source = ctx.createBufferSource();
          source.buffer = buffer;
          source.connect(ctx.destination);
          source.connect(meter);
          const start = Math.max(ctx.currentTime + 0.04, queuedUntil);
          source.start(start);
          queuedUntil = start + buffer.duration;
          frame = end;
        }
        if (latest.current.status === "succeeded" && frame >= audio_frames && ctx.currentTime >= queuedUntil) {
          setContext(null);
          return;
        }
        if (!controller.signal.aborted) timer = window.setTimeout(() => void playAvailable(ctx), 180);
      } catch (cause) {
        if (!controller.signal.aborted) {
          setError(cause instanceof Error ? cause.message : String(cause));
          setContext(null);
        }
      }
    }

    void playAvailable(context);
    return () => {
      notify.current(false);
      unwatch();
      controller.abort();
      window.clearTimeout(timer);
      if (context.state !== "closed") void context.close();
    };
  }, [context]);

  async function toggle() {
    if (context) { setContext(null); return; }
    setError("");
    const next = new AudioContext();
    try {
      await next.resume();
      setContext(next);
    } catch (cause) {
      void next.close();
      setError(cause instanceof Error ? cause.message : String(cause));
    }
  }

  return <div className="flash-preview"><button type="button" onClick={() => void toggle()}>
    {context ? "Stop live preview" : "Listen as Flash generates"}
  </button><small>{error || (job.audio_frames ? Math.floor(job.audio_frames / RATE) + "s generated" : "Waiting for first audio…")}</small></div>;
}
