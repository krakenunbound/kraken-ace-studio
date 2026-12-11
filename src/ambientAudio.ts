type Meter = {
  analyser: AnalyserNode;
  samples: Uint8Array<ArrayBuffer>;
  volume: () => number;
};

const meters = new Set<Meter>();

// Each player keeps ownership of its audio graph. The backdrop only reads it.
export function watchAmbientAudio(analyser: AnalyserNode, volume = () => 1) {
  const meter = { analyser, samples: new Uint8Array(analyser.fftSize), volume };
  meters.add(meter);
  return () => { meters.delete(meter); };
}

export function ambientLevel() {
  let loudest = 0;
  for (const { analyser, samples, volume } of meters) {
    const gain = volume();
    if (gain <= 0 || analyser.context.state !== "running") continue;
    analyser.getByteTimeDomainData(samples);
    let energy = 0;
    for (const sample of samples) energy += ((sample - 128) / 128) ** 2;
    loudest = Math.max(loudest, Math.sqrt(energy / samples.length) * gain);
  }
  return Math.min(1, loudest * 3);
}

// Short previews normally play directly through the media element. Capture a
// read-only copy on WebView2 so audio keeps playing if analysis is unavailable.
export function watchPreviewAudio(element: HTMLAudioElement) {
  const media = element as HTMLAudioElement & { captureStream?: () => MediaStream };
  let context: AudioContext | undefined;
  let source: MediaStreamAudioSourceNode | undefined;
  let unwatch: (() => void) | undefined;
  const stop = () => {
    unwatch?.();
    unwatch = undefined;
    source?.disconnect();
    source = undefined;
    if (context && context.state !== "closed") void context.close().catch(() => undefined);
    context = undefined;
  };
  const start = () => {
    if (context || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    try {
      const stream = media.captureStream?.();
      if (!stream?.getAudioTracks().length) return;
      context = new AudioContext();
      source = context.createMediaStreamSource(stream);
      const analyser = context.createAnalyser();
      analyser.fftSize = 256;
      source.connect(analyser);
      unwatch = watchAmbientAudio(analyser, () => element.muted ? 0 : element.volume);
      void context.resume().catch(() => undefined);
    } catch { stop(); }
  };
  element.addEventListener("playing", start);
  element.addEventListener("pause", stop);
  element.addEventListener("ended", stop);
  if (!element.paused) start();
  return () => {
    element.removeEventListener("playing", start);
    element.removeEventListener("pause", stop);
    element.removeEventListener("ended", stop);
    stop();
  };
}
