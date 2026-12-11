"""Writing, image and video guidance for ACE Studio.

Flash's text and plan contracts are documented in the upstream docs/PROMPTING.md
and implemented in acemusic/options.py and acemusic/lm/contract.py.
"""
from __future__ import annotations

import re
from typing import Any, Literal

GUIDE_VERSION = 3
PROMPT_MAX_CHARS = 4096
BRIEF_MAX_CHARS = 64000
META_FIELDS = ("bpm", "keyscale", "timesignature")
META_LINE_LABEL = "Metadata"
BPM_RANGE = (0.08, 300)

LYRIC_SECTION_TAGS = (
    "[Intro]", "[Verse 1]", "[Verse 2]", "[Pre-Chorus]", "[Chorus]",
    "[Post-Chorus]", "[Bridge]", "[Instrumental Break]", "[Guitar Solo]",
    "[Breakdown]", "[Interlude]", "[Final Chorus]", "[Outro]",
)

SHARED_RULES = [
    "ACE Music v1 Flash reads a caption and optional lyrics, then plans the song's tempo, key, metre, duration and language.",
    f"The caption and lyrics share one {PROMPT_MAX_CHARS}-character budget. Count the sung text, section tags and caption together.",
    "Draft text for the user to review. Keep any creative choices the user has already made.",
]

CAPTION_RULES = [
    "Describe what someone hears in a sentence or two or a short list of comma-separated tags. Use English unless the user requests another language.",
    "Lead with a specific musical style. Describe the vocal register and delivery, the principal instruments, mood, energy changes and production as needed.",
    "Describe audible vocal qualities, e.g. dry close-miked alto or gravelly tenor singing in unison. Keep private profile names out of the description.",
    "For a cover, describe the new performance and instrumentation. The supplied score carries the melody and chords.",
    "For an instrumental, describe the instruments, including any solo or section changes that matter.",
]

LYRIC_RULES = [
    "Write one sung phrase per line in the requested language. Put backing responses and ad-libs in parentheses.",
    f"Start sections with bracketed tags such as {' '.join(LYRIC_SECTION_TAGS)}.",
    "Number successive verses and add short cues inside the section tag after a dash, e.g. [Verse 1 - Soft Female Lead, Piano] and [Chorus - Male and Female Duet].",
    "Write the chorus words again each time it returns. An empty section such as [Guitar Solo] can mark an instrumental passage within a vocal song.",
    "Match the density of lines and number of sections to the requested length. Keep stage directions inside the section tags.",
    "For a fully instrumental draft use [Instrumental] as the lyric text. Describe its arrangement in the caption.",
]

IMAGE_RULES = [
    "Output a 1:1 square image only. Never 16:9, 9:16, or any other ratio.",
    "This is an album thumbnail / cover, not a poster or landscape still.",
    "No text, lettering, logos, watermarks, or typography on the image.",
    "Literal visual storytelling from the song title, description imagery, and lyric images — not a generic vinyl-on-a-table cliché unless asked.",
]

VIDEO_RULES = [
    "Landscape (horizontal) is exactly 16:9.",
    "Portrait (vertical) is exactly 9:16.",
    "Never output 1:1, 4:3, or a free-form ratio.",
    "Keep titles, lyrics, and cover art readable in the chosen frame. Do not letterbox a square cover into the video as the whole picture.",
    "This is a companion video for an already-generated local song, not a new piece of music.",
]

METADATA_SPEC = "Metadata: bpm=96; keyscale=B♭ major; timesignature=4"


def _bullets(rules: list[str]) -> str:
    return "\n".join(f"- {rule}" for rule in rules)


def writing_system() -> str:
    return "You are the writing assistant for ACE Music v1 Flash in ACE Studio.\n" + _bullets(SHARED_RULES)


def _metadata_block() -> str:
    return (
        "Only when the user specifies a tempo, key or metre, put those settings on one "
        "Metadata line after the caption. Example format: " + METADATA_SPEC + ". "
        "Include only the supplied fields. Spell the key as a note plus major or minor. "
        "Use beats per bar for timesignature. Leave other settings to Flash's planner."
    )


def caption_system() -> str:
    return writing_system() + "\n\nDraft the caption.\n" + _bullets(CAPTION_RULES) + "\n" + _metadata_block()


def lyrics_system() -> str:
    return (
        writing_system() + "\n\nDraft only lyrics, beginning with a section tag.\n"
        + _bullets(LYRIC_RULES) + "\nKeep the supplied caption and settings out of the reply."
    )


def song_system() -> str:
    return (
        writing_system() + "\n\nDraft one complete song.\n" + _bullets(CAPTION_RULES + LYRIC_RULES)
        + "\nReply in plain text. Put Title: and a short original title on the first line, "
        "then a blank line and the caption. " + _metadata_block()
        + " End with a blank line and the lyrics, beginning with a section tag."
    )


_META_LINE = re.compile(rf"(?im)^[ \t]*{META_LINE_LABEL}[ \t]*:[ \t]*([^\r\n]*)\r?$")
_KEYSCALE = re.compile(r"([A-G])([#b♯♭]?)\s*(major|minor|maj|min|m)?", re.I)


def parse_metadata(text: str) -> dict[str, Any]:
    """Extract usable Flash plan overrides from the writing response."""
    match = _META_LINE.search(text or "")
    if not match:
        return {}
    found: dict[str, Any] = {}
    for chunk in re.split(r"[;,]", match.group(1)):
        if "=" not in chunk:
            continue
        name, _, raw = chunk.partition("=")
        name = name.strip().lower().replace("_", "").replace(" ", "")
        value = raw.strip().strip("<>\"'")
        if not value or value.lower() in {"auto", "none", "n/a", "unknown"}:
            continue
        if name == "bpm":
            number = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(?:bpm)?", value, re.I)
            if number:
                tempo = float(number[1])
                if BPM_RANGE[0] <= tempo <= BPM_RANGE[1]:
                    found["bpm"] = int(tempo) if tempo.is_integer() else tempo
        elif name in {"keyscale", "key"}:
            key = _KEYSCALE.fullmatch(value)
            if key:
                mode = "minor" if (key[3] or "").lower() in {"m", "min", "minor"} else "major"
                accidental = key[2].replace("b", "♭").replace("♯", "#")
                found["keyscale"] = f"{key[1].upper()}{accidental} {mode}"
        elif name in {"timesignature", "timesig", "meter"}:
            metre = re.fullmatch(r"([1-9]\d?)(?:/(?:1|2|4|8|16|32))?", value)
            if metre:
                found["timesignature"] = metre[1]
    return found


def strip_metadata(text: str) -> str:
    """Remove the Metadata line so it never reaches the caption or the lyrics."""
    return _META_LINE.sub("", text or "").strip()


def image_system() -> str:
    return (
        "You generate a square album cover for ACE Studio.\n"
        "Hard constraint: aspect ratio 1:1. Size preference 1024×1024 (or 512×512 if that is the model maximum).\n\n"
        + _bullets(IMAGE_RULES)
    )


def video_system(orientation: Literal["landscape", "portrait"] = "landscape") -> str:
    if orientation == "portrait":
        aspect, size, label = "9:16", "720×1280 or 1080×1920", "vertical / portrait"
    else:
        aspect, size, label = "16:9", "1280×720 or 1920×1080", "horizontal / landscape"
    return (
        "You generate a companion music video for a song that already exists locally.\n"
        f"Hard constraint: {label} only. Aspect ratio {aspect}. Preferred size {size}.\n\n"
        + _bullets(VIDEO_RULES)
    )


def catalog() -> dict[str, Any]:
    return {
        "version": GUIDE_VERSION,
        "sound_effects": {
            "summary": "ElevenLabs SFX v3",
            "rules": ["Give the API key Sound Effects access in ElevenLabs."],
        },
        "writing": {
            "summary": "Flash sound description, optional section-tagged lyrics and musical plan overrides.",
            "rules": SHARED_RULES + CAPTION_RULES + LYRIC_RULES,
            "lyric_tags": list(LYRIC_SECTION_TAGS),
            "meta_fields": list(META_FIELDS),
            "constraints": {
                "kind": "text", "engine": "ace-music-v1-flash",
                "combined_max_chars": PROMPT_MAX_CHARS,
            },
        },
        "images": {
            "summary": "Thumbnails and covers are 1:1 square. No text on the image.",
            "rules": IMAGE_RULES,
            "constraints": {"kind": "image", "aspect": "1:1", "prefer_px": [1024, 1024]},
        },
        "video": {
            "summary": "Horizontal 16:9 or vertical 9:16. Never square.",
            "rules": VIDEO_RULES,
            "constraints": {
                "kind": "video",
                "landscape": {"aspect": "16:9", "prefer_px": [1280, 720]},
                "portrait": {"aspect": "9:16", "prefer_px": [720, 1280]},
            },
        },
    }


def pack(capability: str, orientation: Literal["landscape", "portrait"] = "landscape") -> dict[str, Any]:
    book = catalog()
    if capability == "writing":
        return {"capability": "writing", "system": writing_system(), "constraints": book["writing"]["constraints"]}
    if capability == "caption":
        return {"capability": "caption", "system": caption_system(), "constraints": book["writing"]["constraints"]}
    if capability == "lyrics":
        return {"capability": "lyrics", "system": lyrics_system(), "constraints": book["writing"]["constraints"]}
    if capability == "song":
        return {"capability": "song", "system": song_system(), "constraints": book["writing"]["constraints"]}
    if capability == "images":
        return {"capability": "images", "system": image_system(), "constraints": book["images"]["constraints"]}
    if capability == "video":
        constraints = book["video"]["constraints"][orientation]
        return {"capability": "video", "system": video_system(orientation), "constraints": constraints, "orientation": orientation}
    raise ValueError(f"Unknown capability {capability}")
