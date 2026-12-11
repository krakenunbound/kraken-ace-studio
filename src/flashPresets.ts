type StylePreset = { genre: string; mood: string; caption: string; instrumental?: boolean };

export const STYLE_PRESETS: Record<string, StylePreset> = {
  "Cinematic alt rock": {
    genre: "Cinematic alternative rock", mood: "Intimate verses, cathartic chorus",
    caption: "Cinematic alternative rock. A warm alto opens over clean electric guitar. Live drums and gritty rhythm guitars widen the chorus. A half-time bridge gives way to the original fingerpicked figure.",
  },
  "Dark synth-pop": {
    genre: "Analog synth-pop", mood: "Nocturnal and bittersweet",
    caption: "Nocturnal synth-pop with a smoky mezzo close to the mic. Muted analog bass pulses under a glassy arpeggio. Gated drums and warm pads open up in the hook, then fall away under a delayed vocal.",
  },
  "Nordic ritual folk": {
    genre: "Nordic ritual folk", mood: "Cold, solemn invocation",
    caption: "Nordic ritual folk with a slow footfall pulse and a bowed lyre drone. An earthy contralto carries the melody, with a low male response at the refrain. A skin drum and dry rattles enter gradually in a resonant wooden room.",
  },
  "Ambient trance": {
    genre: "Ambient trance", mood: "Weightless, slow-building", instrumental: true,
    caption: "Instrumental ambient trance. A soft four-on-the-floor kick grows under shimmering arpeggios and slowly shifting pads. Filtered chords spread across the stereo field before dissolving into a long, airy outro.",
  },
  "Modern metal": {
    genre: "Progressive metal", mood: "Tense and defiant",
    caption: "Progressive metal with low-tuned syncopated riffs, tight kick drums and a weathered tenor. The clipped verse opens into a soaring melodic chorus. Guitars trade short harmonized lines across a heavy half-time bridge.",
  },
  Synthwave: {
    genre: "Retro synthwave", mood: "Restless late-night drive",
    caption: "Retro synthwave with softly doubled androgynous vocals. Octave bass, gated snare and a bright analog lead drive the verses. A sustained chorus melody hangs above wide pads and a trailing tape echo.",
  },
  "Acoustic bluegrass": {
    genre: "Acoustic bluegrass", mood: "Warm and quick-footed",
    caption: "Acoustic bluegrass with bright tenor lead and close three-part chorus harmony. Banjo rolls and mandolin chops frame a walking upright bass. Fiddle takes the instrumental break before a crisp ensemble ending.",
  },
  "Deep house relax": {
    genre: "Deep house", mood: "Warm, unhurried groove", instrumental: true,
    caption: "Instrumental deep house with a rounded kick, a soft offbeat bassline and brushed hi-hats. Electric piano chords drift through a wide stereo delay. A muted trumpet phrase returns after the breakdown.",
  },
  "Brazilian phonk": {
    genre: "Brazilian phonk", mood: "Gritty and propulsive", instrumental: true,
    caption: "Instrumental Brazilian phonk with a syncopated tamborzão groove, pitched cowbell motif and clipped percussion. A distorted bass hit answers every other bar. The beat drops to handclaps before the full groove returns.",
  },
  "Lo-fi study beats": {
    genre: "Lo-fi hip-hop", mood: "Quiet and reflective", instrumental: true,
    caption: "Instrumental lo-fi hip-hop with a loose swung kick and rimshot, felt piano and mellow upright bass. A muted guitar answers the piano in the middle section. Soft vinyl crackle sits behind the groove.",
  },
  "Heroic anime opening": {
    genre: "Japanese pop rock", mood: "Bright, urgent lift",
    caption: "Up-tempo Japanese pop rock. A bright soprano sings over fast palm-muted guitars and live drums. The bass climbs through the pre-chorus into an open, harmonized hook. A short lead-guitar flourish closes the song.",
  },
  "Afrobeats sunset": {
    genre: "Afrobeats", mood: "Easygoing and sunlit",
    caption: "Warm Afrobeats with a relaxed tenor, lilting guitar and syncopated shakers. A round bassline leaves space for the lead. Backing vocals answer the hook in short phrases as soft brass enters the final chorus.",
  },
};
