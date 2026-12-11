export const SAMPLE_DESCRIPTION =
  "Cinematic alternative rock. A close alto sings over fingerpicked electric guitar. Live drums and an overdriven bass lift the chorus, then the clean guitar returns alone.";
export const DEFAULT_LYRICS = "";
export const FLASH_TEXT_LIMIT = 4096;
export const EMPTY_VOICE_SLOTS = { female: "", male: "", backing: "" };
export type VoiceSlots = typeof EMPTY_VOICE_SLOTS;
export type ScoreMode = "off" | "compose" | "follow";

export function lyricsHaveWords(lyrics: string) {
  return Boolean(lyrics.replace(/\[[^\]]+\]/g, "").trim());
}

export function flashTextLength(caption: string, lyrics: string) {
  return [...caption.trim()].length + [...lyrics.trim()].length;
}

export function defaultCreateForm(artist = "") {
  return {
    title: "", artist, album: "", genre: "", description: SAMPLE_DESCRIPTION, lyrics: DEFAULT_LYRICS,
    englishTranslation: "", lyricsLanguage: "en", instrumental: false, duration: 120, autoDuration: true,
    bpm: "", keyscale: "", metre: "", scoreMode: "compose" as ScoreMode, score: "", lockedSeed: "",
    voiceSlots: { ...EMPTY_VOICE_SLOTS },
  };
}

export function isCreateFormDirty(form: ReturnType<typeof defaultCreateForm>, defaultArtist = "") {
  const defaults = defaultCreateForm(defaultArtist);
  return (Object.keys(defaults) as Array<keyof typeof defaults>).some(key => {
    if (key === "voiceSlots") return Object.values(form.voiceSlots).some(Boolean);
    return form[key] !== defaults[key];
  });
}

export function preparePastedLyrics(value: string) {
  return value.replace(/\r\n?/g, "\n").split("\n")
    .map(line => line.trim().replace(/^(\[[^\]]+\])\s*(\S.*)$/, "$1\n$2"))
    .join("\n").replace(/\n{3,}/g, "\n\n").trim();
}
