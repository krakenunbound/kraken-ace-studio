export type StylePreset = {
  art: string;
  genre: string;
  mood: string;
  caption: string;
  instrumental?: boolean;
  language?: string;
  lyrics?: string;
};

// Opening lines from Hávamál (stanza 76) and Pangur Bán, in their original languages.
const OLD_NORSE = "[Verse 1]\nDeyr fé\nDeyja frændr\nDeyr sjálfr it sama";
const OLD_IRISH = "[Verse 1]\nMesse ocus Pangur Bán\nCechtar nathar fria saindán";

export const STYLE_PRESETS: Record<string, StylePreset> = {
  "Detroit techno": {
    art: "techno", genre: "Detroit techno", mood: "Machine swing and warm chords",
    caption: "Instrumental Detroit techno. A dry kick keeps time under syncopated drum-machine toms. A minor-seventh synth chord hangs over the bar line while the bass answers in short octaves. Drop to ride and chords for eight bars, then bring the kick back.",
    instrumental: true,
  },
  "New wave": {
    art: "dark-synth-pop", genre: "Guitar new wave", mood: "Nervous verses, bright refrain",
    caption: "Early eighties new wave with a clipped tenor, trebly downstroke guitar and a melodic picked bass. The drummer snaps the snare shut after each hit. A bright single-note synth doubles the vocal hook while the guitar switches to open chords.",
  },
  "Nordic ritual folk": {
    art: "nordic-ritual-folk", genre: "Nordic ritual folk", mood: "Old Norse call and response",
    caption: "Nordic ritual folk sung in Old Norse. A lone contralto stretches the first line over a rough bowed lyre drone. A low chorus answers her in unison, one skin-drum stroke to each footfall. Leave the last response exposed in a resonant wooden room.",
    language: "non", lyrics: OLD_NORSE,
  },
  "Kentucky high lonesome": {
    art: "acoustic-bluegrass", genre: "Kentucky bluegrass", mood: "High tenor and close trio harmony",
    caption: "Kentucky bluegrass with a high lonesome tenor. A five-string banjo roll runs against the mandolin backbeat and upright bass. Close trio harmony enters on the refrain. The fiddle takes one break before all five players cut off together.",
  },
  "Celtic harp chant": {
    art: "contemporary-folk", genre: "Celtic ritual folk", mood: "Old Irish solo over a harp ostinato",
    caption: "Celtic ritual folk sung in Old Irish. A clear alto chants a narrow, lilting melody over a repeating plucked harp figure. A frame drum taps under the response, two voices meet on the same pitch, and the harp rings out alone.",
    language: "sga", lyrics: OLD_IRISH,
  },
  "Festival progressive house": {
    art: "edm", genre: "Progressive house / EDM", mood: "Piano breakdown and a wide melodic drop",
    caption: "Instrumental progressive house. A pulsing bass and kick tuck under a short piano motif. Strip the beat away so the piano plays the hook alone, then widen the same melody into layered saw leads over the returning kick.",
    instrumental: true,
  },
  "Dub techno": {
    art: "dark-techno", genre: "Dub techno", mood: "Deep bass and decaying chord echoes",
    caption: "Instrumental dub techno. A low kick and soft sub pulse steadily beneath a single minor chord stab. Each stab sends a different trail of tape echo across the stereo field. Thin the hats in the middle and let the chords decay over the final downbeat.",
    instrumental: true,
  },
  "Acid techno": {
    art: "80s-techno", genre: "Acid techno", mood: "Sliding bass, rising resonance",
    caption: "Instrumental acid techno. An accented, sliding monosynth circles a hard four-beat kick. Open its resonant filter by degrees while short claps keep the backbeat dry. Drop to the bass sequence alone, then slam the ride and kick back in.",
    instrumental: true,
  },
  "Industrial techno": {
    art: "cyberpunk", genre: "Industrial techno", mood: "Steel percussion in a cavernous room",
    caption: "Instrumental industrial techno with a distorted kick, a stubborn two-note bass pattern and metallic strikes on the offbeats. A long room tail hangs behind each strike. At the peak the strikes lock into a tight pattern, then the kick cuts out.",
    instrumental: true,
  },
  "Minimal techno": {
    art: "techno", genre: "Minimal techno", mood: "Tiny changes in a taut groove",
    caption: "Instrumental minimal techno. A small dry kick, a rim click every third beat and a rubbery bass note make a sparse interlocking groove. Shift the rim accents against the bar while the kick stays fixed. Finish on the original bare pattern.",
    instrumental: true,
  },
  "Eighties electro": {
    art: "80s-techno", genre: "Electro", mood: "Broken drum-machine beat and robot bass",
    caption: "Instrumental eighties electro. A snapping drum-machine snare sits across a broken kick pattern. A short, buzzy bass figure talks back to high portamento synth notes. Peel the arrangement down to handclaps before the bass returns.",
    instrumental: true,
  },
  "Liquid drum and bass": {
    art: "drum-and-bass", genre: "Liquid drum and bass", mood: "Fast breaks under floating harmony",
    caption: "Instrumental liquid drum and bass. A fast rolling breakbeat skips over a long, round sub note. Rhodes chords and a soft string line move at half the pace of the drums. Let the strings carry the break, then bring the ghost snares back underneath.",
    instrumental: true,
  },
  "Uplifting trance": {
    art: "ambient-trance", genre: "Uplifting trance", mood: "Long suspended build and melodic release",
    caption: "Instrumental uplifting trance. A rolling offbeat bass drives a bright plucked arpeggio. The kick falls silent for a long suspended chord under a rising lead melody. Bring that melody back in stacked octaves over the full rhythm section.",
    instrumental: true,
  },
  "Psytrance": {
    art: "cyberpunk", genre: "Psytrance", mood: "Fast rolling triplets and darting synths",
    caption: "Instrumental psytrance. A tight kick punctuates a fast rolling bass pattern. Small resonant synth calls dart between channels and trade phrases with the hats. Cut to a single pulsing oscillator before the next bass entrance.",
    instrumental: true,
  },
  "French filter house": {
    art: "deep-house-relax", genre: "French house", mood: "Pumping disco chords",
    caption: "Instrumental French filter house. A muted disco guitar chop and octave bass circle a solid four-beat kick. Slowly open the filter on a bright string chord until it fills the mix. Cut back to the guitar for the turnaround.",
    instrumental: true,
  },
  "UK garage": {
    art: "drum-and-bass", genre: "Two-step garage", mood: "Swung percussion and a late-night vocal",
    caption: "Two-step UK garage with a close, airy alto. Skipping kicks leave holes around the swung hi-hats and clipped snare. A warm sub slides between the vocal phrases. Stack the hook in soft thirds over electric piano.",
  },
  "Big-room EDM": {
    art: "edm", genre: "Big-room EDM", mood: "Sparse drop and a crowd-sized lead",
    caption: "Instrumental big-room EDM. A short brass-like synth motif fills the breakdown. A rising snare roll cuts to a beat of silence, then a huge pitched kick answers the motif one note at a time. Let the final hook ring over a bare downbeat.",
    instrumental: true,
  },
  "Cold wave": {
    art: "dark-synth-pop", genre: "Cold wave", mood: "Low detached voice and stark pulse",
    caption: "Minimal cold wave with a low, nearly spoken contralto. A square-wave bass ticks in straight eighths beside a dry drum machine. One wiry guitar note hangs behind the verse. The refrain adds a high, thin synth counterline.",
  },
  "New romantic": {
    art: "city-pop", genre: "New romantic synth-pop", mood: "Theatrical vocal and sweeping pads",
    caption: "New romantic synth-pop with a resonant baritone. A fretless bass slides under wide string pads and a crisp electronic snare. The voice starts conversationally, rises into long ornamented chorus notes, and shares the last refrain with a high harmony.",
  },
  "Synthwave": {
    art: "synthwave", genre: "Retro synthwave", mood: "Restless late-night drive",
    caption: "Retro synthwave with a softly doubled lead vocal. Octave bass sets a steady pace under gated snare and a bright analog arpeggio. The chorus holds one high note while the chords change below it. Tape echo trails the last word.",
  },
  "Ambient trance": {
    art: "ambient-trance", genre: "Ambient trance", mood: "Weightless, slow-building pulse",
    caption: "Instrumental ambient trance. A muted kick surfaces slowly beneath a glassy arpeggio. Broad pads shift by a single note at a time, with a soft bass swell on each change. Let the pulse recede until only the arpeggio remains.",
    instrumental: true,
  },
  "Deep house relax": {
    art: "deep-house-relax", genre: "Deep house", mood: "Warm, unhurried groove",
    caption: "Instrumental deep house. A rounded kick and offbeat bass leave room for brushed hats. Electric piano chords drift through stereo delay. A muted trumpet answers the upper notes, carrying the same phrase back after the breakdown.",
    instrumental: true,
  },
  "Dark synth-pop": {
    art: "dark-synth-pop", genre: "Analog synth-pop", mood: "Nocturnal and bittersweet",
    caption: "Nocturnal synth-pop with a smoky mezzo close to the mic. A glassy arpeggio repeats against a muted analog bass pulse. Gated drums and warm pads open the hook, then fall away while the last vocal line repeats in delay.",
  },
  "Space ambient": {
    art: "ambient-trance", genre: "Space ambient", mood: "Slow harmonic drift without drums",
    caption: "Instrumental space ambient. A low, warm drone shifts beneath two slowly beating pad tones. Sparse bell notes enter far apart, each with a long diffuse tail. The upper pad climbs by one step and hangs there as the bass fades.",
    instrumental: true,
  },
  "Kentucky fiddle breakdown": {
    art: "acoustic-bluegrass", genre: "Bluegrass breakdown", mood: "Fast bowing and traded banjo breaks",
    caption: "Instrumental Kentucky bluegrass breakdown. A fiddle kicks off a brisk two-part dance tune over guitar boom-chuck and clipped mandolin chops. Banjo picks up the second strain, the fiddle returns in double stops, and the band lands a short tag together.",
    instrumental: true,
  },
  "Acoustic bluegrass": {
    art: "acoustic-bluegrass", genre: "Acoustic bluegrass waltz", mood: "Gentle three-beat sway",
    caption: "Acoustic bluegrass waltz. A plainspoken tenor leans into the first beat while mandolin marks the next two. Fiddle slips into the spaces between lines. A high harmony joins the refrain, followed by a quiet dobro turnaround.",
  },
  "Old Norse drum procession": {
    art: "nordic-ritual-folk", genre: "Nordic drum chant", mood: "Old Norse voices over a walking beat",
    caption: "Nordic processional chant in Old Norse. A low solo voice calls across a slow alternating pair of frame drums. A small group takes up the line an octave higher. Rattles thicken the walking rhythm, then the voices finish together on a bare fifth.",
    language: "non", lyrics: OLD_NORSE,
  },
  "Old Irish circle chant": {
    art: "fantasy-adventure", genre: "Celtic drum chant", mood: "Old Irish voices in a circling refrain",
    caption: "Celtic circle chant sung in Old Irish. A single midrange voice sets a short phrase to a hand-drum pulse. The group repeats it in unison over a low string drone. Stagger the last response across the circle and end on one drum stroke.",
    language: "sga", lyrics: OLD_IRISH,
  },
  "Cinematic alt rock": {
    art: "cinematic-alt-rock", genre: "Cinematic alternative rock", mood: "Intimate verses, cathartic chorus",
    caption: "Cinematic alternative rock. A warm alto opens over a fingerpicked electric guitar, the amp just starting to break up. Floor toms double the pulse into a wide distorted chorus. A half-time bridge clears space for the opening guitar figure to return.",
  },
  "Modern metal": {
    art: "modern-metal", genre: "Progressive metal", mood: "Tense stop-start riffs and a melodic lift",
    caption: "Progressive metal with a weathered tenor and low-tuned guitars. The kick shadows a syncopated palm-muted riff. Open chords ring under a sustained chorus melody. Two lead guitars trade harmonized lines across a heavy half-time bridge.",
  },
  "Heroic anime opening": {
    art: "heroic-anime-opening", genre: "Japanese pop rock", mood: "Fast bright guitars and an urgent hook",
    caption: "Up-tempo Japanese pop rock with a bright soprano. Fast palm-muted guitars and live drums push the verse forward. The bass climbs through the pre-chorus, the guitars open into a harmonized hook, and a short lead flourish closes the song.",
  },
  "Afrobeats sunset": {
    art: "afrobeats-sunset", genre: "Afrobeats", mood: "Easygoing and sunlit",
    caption: "Warm Afrobeats with a relaxed tenor. A lilting guitar phrase crosses the shaker rhythm while the bass leaves space after each line. Short backing responses echo the hook. Soft brass joins the last chorus and answers the guitar.",
  },
  "City pop": {
    art: "city-pop", genre: "City pop", mood: "Breezy vocal with a dusk-lit groove",
    caption: "City pop with a clear, relaxed mezzo. Clean sixteenth-note guitar scratches around a fluid electric bass line while electric piano voices rich seventh chords. A saxophone answers the chorus hook and takes a brief melodic break.",
  },
  "Chamber strings": {
    art: "orchestra", genre: "Chamber orchestra", mood: "A quiet motif grows into a full ensemble",
    caption: "Instrumental chamber strings. Violas begin a measured walking figure and a solo cello introduces a four-note theme. The violins take it up in wider intervals while the basses sustain a pedal. Return the final phrase to the cello alone.",
    instrumental: true,
  },
};

export const TEMPLATE_CARDS = Object.entries(STYLE_PRESETS).map(([name, preset]) => ({
  ...preset, name, art: new URL(`./assets/templates/${preset.art}.webp`, import.meta.url).href,
}));

export function isTemplateLyric(text: string) {
  return !text.trim() || Object.values(STYLE_PRESETS).some(preset => preset.lyrics === text);
}
