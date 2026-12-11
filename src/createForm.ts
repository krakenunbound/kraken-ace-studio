export const DEFAULT_LYRICS = "";
export const FLASH_TEXT_LIMIT = 4096;
export const BRIEF_LIMIT = 64000;

export function briefError(description: string, lyrics: string) {
  if ([...description.trim()].length > BRIEF_LIMIT) return "Keep the music description within 64,000 characters.";
  // Flash validates the rendered lyrics after Studio converts section and singer cues.
  if ([...lyrics.trim()].length > 24000) return "Keep the editable lyrics within 24,000 characters.";
  return "";
}
export const EMPTY_VOICE_SLOTS = { female: "", male: "", backing: "" };
export type VoiceSlots = typeof EMPTY_VOICE_SLOTS;
export type ScoreMode = "off" | "compose" | "follow";

export function lyricsHaveWords(lyrics: string) {
  return Boolean(lyrics.replace(/\[[^\]]+\]/g, "").trim());
}

export function flashTextLength(caption: string, lyrics: string) {
  return [...caption.trim()].length + [...lyrics.trim()].length;
}

export function defaultCreateForm() {
  return {
    title: "", artist: "", album: "", genre: "", description: "", lyrics: DEFAULT_LYRICS,
    englishTranslation: "", lyricsLanguage: "en", instrumental: false, duration: 120, autoDuration: true,
    bpm: "", keyscale: "", metre: "", scoreMode: "compose" as ScoreMode, score: "", lockedSeed: "",
    voiceSlots: { ...EMPTY_VOICE_SLOTS },
  };
}

export function isCreateFormDirty(form: ReturnType<typeof defaultCreateForm>) {
  const defaults = defaultCreateForm();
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
