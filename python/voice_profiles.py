"""Compile saved vocal traits and section cues into Flash caption and lyric inputs."""
from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
import textwrap
import uuid
from collections import deque
from copy import deepcopy
from typing import Any

from config import OUTPUTS_ROOT
from ai_guides import PROMPT_MAX_CHARS

log = logging.getLogger("studio.voices")
VOICES_PATH = OUTPUTS_ROOT / "settings" / "voice-profiles.json"
_LOCK = threading.RLock()

ROLES = ("female", "male", "backing", "any")
TRAIT_KEYS = (
    "register",
    "timbre",
    "delivery",
    "accent",
    "vibrato",
    "dynamics",
    "harmony",
    "effects",
)
SLOT_KEYS = ("female", "male", "backing")

_LEGACY_HEADING = re.compile(
    r"^[ \t]*(?:#{1,6}[ \t]*)?(Global Metadata|Vocal Details|Arrangement|Sonics & Production)[ \t]*:?[ \t]*$",
    re.IGNORECASE | re.MULTILINE,
)

_DEFAULTS: list[dict[str, Any]] = [
    {
        "id": "voice-clear-alto",
        "name": "Clear alto",
        "role": "female",
        "register": "clear natural alto",
        "timbre": "warm chest resonance, conversational diction, a trace of rasp only on emotional sustained notes",
        "delivery": "restrained intimate verses and a memorable open-throated chorus; preserve natural phrasing and audible breath",
        "accent": "",
        "vibrato": "minimal, controlled",
        "dynamics": "close and conversational, then open on the refrain",
        "harmony": "one low harmony and occasional octave support only at the largest refrain",
        "effects": "close-miked, no glossy pop stack",
        "audition_notes": "Default lead for cinematic alt-rock templates.",
        "expanded": "a clear natural alto with warm chest resonance, conversational diction, controlled breath and a trace of rasp only on emotional sustained notes",
        "built_in": True,
        "archived": False,
    },
    {
        "id": "voice-smoky-mezzo",
        "name": "Smoky mezzo",
        "role": "female",
        "register": "low smoky mezzo",
        "timbre": "dry close-mic intimacy, precise consonants, cool self-possessed center",
        "delivery": "nearly whispered low verses, a concise rising pre-chorus, a tuneful chorus",
        "accent": "",
        "vibrato": "restrained",
        "dynamics": "internal rather than belted",
        "harmony": "one soft octave double",
        "effects": "dry and close",
        "audition_notes": "Default lead for dark synth-pop.",
        "expanded": "a low smoky mezzo with dry close-mic intimacy, precise consonants, restrained vibrato and a cool self-possessed center",
        "built_in": True,
        "archived": False,
    },
    {
        "id": "voice-weathered-tenor",
        "name": "Weathered tenor",
        "role": "male",
        "register": "weathered high baritone to tenor",
        "timbre": "intelligible clean tone with controlled false-cord grit and a distinct human break between the two colors",
        "delivery": "tense pitched verses with short grit accents; chorus fully sung and memorable, not shouted",
        "accent": "",
        "vibrato": "controlled",
        "dynamics": "contained menace into a defiant refrain",
        "harmony": "gang support on no more than two climactic words",
        "effects": "dry band mix, no choir",
        "audition_notes": "Default lead for modern metal.",
        "expanded": "a weathered high baritone to tenor with intelligible clean tone, controlled false-cord grit and a distinct human break between the two colors",
        "built_in": True,
        "archived": False,
    },
    {
        "id": "voice-soft-androgynous",
        "name": "Soft midrange",
        "role": "any",
        "register": "androgynous soft midrange",
        "timbre": "intimate lower-register verses, clean open vowels, quietly confident upper register",
        "delivery": "fully melodic with a compact verse contour and a broad memorable chorus",
        "accent": "",
        "vibrato": "light",
        "dynamics": "night-drive intimacy",
        "harmony": "subtle unison doubles and one floating high harmony in the final refrain",
        "effects": "no spoken narration or exaggerated retro affect",
        "audition_notes": "Default lead for synthwave.",
        "expanded": "an androgynous soft midrange voice with intimate lower-register verses, clean open vowels and a quietly confident upper register",
        "built_in": True,
        "archived": False,
    },
    {
        "id": "voice-ground-baritone",
        "name": "Ground baritone",
        "role": "male",
        "register": "deep resonant bass-baritone",
        "timbre": "earthy subharmonic edge, clearly separate from the lead",
        "delivery": "answers selected phrases and supplies low open-vowel drones beneath choruses",
        "accent": "",
        "vibrato": "minimal",
        "dynamics": "ground register, never steals the principal melody",
        "harmony": "low drones and selected answering phrases only",
        "effects": "distinct rather than blended into a choir",
        "audition_notes": "Use in the Male slot under a female lead.",
        "expanded": "a deep resonant bass-baritone with an earthy subharmonic edge who answers selected phrases, supplies low open-vowel drones beneath choruses, and takes only the lyric lines explicitly assigned to him",
        "built_in": True,
        "archived": False,
    },
    {
        "id": "voice-warm-backing",
        "name": "Warm backing stack",
        "role": "backing",
        "register": "small supporting ensemble",
        "timbre": "brief warm responses, tightly phrased around the lead",
        "delivery": "enters only in the refrain or tagged call-and-response lines",
        "accent": "",
        "vibrato": "blended and short",
        "dynamics": "under the lead, never a pop choir",
        "harmony": "high and low support only where the arrangement asks",
        "effects": "no generic choir stack",
        "audition_notes": "Backing slot only.",
        "expanded": "a small group of supporting voices that provide brief warm responses without becoming a pop choir",
        "built_in": True,
        "archived": False,
    },
]


def _now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _blank_profile() -> dict[str, Any]:
    return {
        "id": "",
        "name": "",
        "role": "any",
        "register": "",
        "timbre": "",
        "delivery": "",
        "accent": "",
        "vibrato": "",
        "dynamics": "",
        "harmony": "",
        "effects": "",
        "audition_notes": "",
        "expanded": "",
        "built_in": False,
        "archived": False,
        "created_at": "",
        "updated_at": "",
    }


def _normalize_profile(raw: dict[str, Any] | None, *, built_in: bool = False) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    profile = _blank_profile()
    profile.update({key: raw[key] for key in profile if key in raw})
    profile["id"] = str(profile.get("id") or "").strip() or f"voice-{uuid.uuid4().hex[:10]}"
    profile["name"] = re.sub(r"\s+", " ", str(profile.get("name") or "").strip())[:80]
    if not profile["name"]:
        return None
    role = str(profile.get("role") or "any").strip().casefold()
    profile["role"] = role if role in ROLES else "any"
    for key in (*TRAIT_KEYS, "audition_notes", "expanded"):
        profile[key] = str(profile.get(key) or "").strip()[:800]
    profile["built_in"] = bool(built_in or raw.get("built_in"))
    profile["archived"] = bool(raw.get("archived"))
    profile["created_at"] = str(raw.get("created_at") or _now())
    profile["updated_at"] = str(raw.get("updated_at") or profile["created_at"])
    return profile


def _seeded() -> dict[str, Any]:
    stamped = []
    for item in _DEFAULTS:
        profile = _normalize_profile(item, built_in=True)
        if profile:
            stamped.append(profile)
    return {"version": 1, "profiles": stamped}


def _merge_defaults(data: dict[str, Any]) -> dict[str, Any]:
    known = {item["id"]: item for item in data.get("profiles") or [] if isinstance(item, dict) and item.get("id")}
    for seed in _seeded()["profiles"]:
        existing = known.get(seed["id"])
        if existing is None:
            known[seed["id"]] = seed
            continue
        # Keep user edits; only restore the built-in flag and missing ids.
        existing["built_in"] = True
    data["version"] = 1
    data["profiles"] = list(known.values())
    return data


def load() -> dict[str, Any]:
    with _LOCK:
        try:
            raw = json.loads(VOICES_PATH.read_text(encoding="utf-8"))
            data = raw if isinstance(raw, dict) else _seeded()
        except (OSError, json.JSONDecodeError):
            data = _seeded()
        return _merge_defaults(data)


def save(data: dict[str, Any]) -> dict[str, Any]:
    with _LOCK:
        payload = _merge_defaults(data)
        VOICES_PATH.parent.mkdir(parents=True, exist_ok=True)
        temporary = VOICES_PATH.with_suffix(".json.tmp")
        temporary.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(temporary, VOICES_PATH)
        return payload


def list_profiles(*, include_archived: bool = False) -> list[dict[str, Any]]:
    items = [_normalize_profile(item) for item in load()["profiles"]]
    profiles = [item for item in items if item]
    if not include_archived:
        profiles = [item for item in profiles if not item["archived"]]
    return sorted(profiles, key=lambda item: (item["archived"], item["role"], item["name"].casefold()))


def get_profile(profile_id: str) -> dict[str, Any] | None:
    needle = (profile_id or "").strip()
    for item in load()["profiles"]:
        if item.get("id") == needle:
            return _normalize_profile(item)
    return None


def upsert(payload: dict[str, Any], *, profile_id: str | None = None) -> dict[str, Any]:
    data = load()
    incoming = dict(payload)
    if profile_id:
        incoming["id"] = profile_id
    existing = next((item for item in data["profiles"] if item.get("id") == incoming.get("id")), None)
    if existing:
        incoming["built_in"] = bool(existing.get("built_in"))
        incoming["created_at"] = existing.get("created_at") or _now()
    incoming["updated_at"] = _now()
    profile = _normalize_profile(incoming, built_in=bool(incoming.get("built_in")))
    if not profile:
        raise ValueError("Voice profile needs a name")
    data["profiles"] = [item for item in data["profiles"] if item.get("id") != profile["id"]] + [profile]
    save(data)
    return profile


def duplicate(profile_id: str) -> dict[str, Any]:
    source = get_profile(profile_id)
    if not source:
        raise KeyError(profile_id)
    copy = deepcopy(source)
    copy["id"] = f"voice-{uuid.uuid4().hex[:10]}"
    copy["name"] = f"{source['name']} copy"[:80]
    copy["built_in"] = False
    copy["archived"] = False
    copy["created_at"] = _now()
    copy["updated_at"] = copy["created_at"]
    return upsert(copy)


def archive_or_delete(profile_id: str) -> dict[str, Any]:
    data = load()
    target = next((item for item in data["profiles"] if item.get("id") == profile_id), None)
    if not target:
        raise KeyError(profile_id)
    if target.get("built_in"):
        target["archived"] = True
        target["updated_at"] = _now()
        save(data)
        return {"id": profile_id, "archived": True, "deleted": False}
    data["profiles"] = [item for item in data["profiles"] if item.get("id") != profile_id]
    save(data)
    return {"id": profile_id, "archived": False, "deleted": True}


def import_profiles(raw_items: list[Any]) -> list[dict[str, Any]]:
    imported: list[dict[str, Any]] = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        payload = dict(item)
        payload["built_in"] = False
        payload["id"] = f"voice-{uuid.uuid4().hex[:10]}"
        payload["created_at"] = _now()
        imported.append(upsert(payload))
    return imported


def export_profiles() -> dict[str, Any]:
    return {"version": 1, "profiles": list_profiles(include_archived=True)}


def _strip_private_name(text: str, name: str) -> str:
    clean = text.strip()
    label = (name or "").strip()
    if label:
        clean = re.sub(rf"(?<!\w){re.escape(label)}(?!\w)(?:\s+is\s+)?", "", clean, flags=re.IGNORECASE)
    return re.sub(r"\s{2,}", " ", clean).strip(" ,;")


def expand_profile(profile: dict[str, Any]) -> str:
    """Public trait sentence. Never includes the private profile name."""
    private_name = _private_label(profile)
    expanded = _strip_private_name(str(profile.get("expanded") or ""), private_name)
    if expanded:
        return expanded
    parts: list[str] = []
    for key in TRAIT_KEYS:
        value = str(profile.get(key) or "").strip()
        if value:
            parts.append(_strip_private_name(value, private_name))
    return ", ".join(part for part in parts if part)


def _private_label(profile: dict[str, Any]) -> str:
    name = str(profile.get("name") or "")
    # The stock labels describe sounds. Removing "Smoky mezzo" from
    # "a low smoky mezzo with dry close-mic intimacy" erases the voice itself.
    for seed in _DEFAULTS:
        if seed["id"] == profile.get("id") and seed["name"] == name:
            return ""
    return name


def normalize_slots(raw: Any) -> dict[str, str]:
    slots = {key: "" for key in SLOT_KEYS}
    if not isinstance(raw, dict):
        return slots
    for key in SLOT_KEYS:
        slots[key] = str(raw.get(key) or "").strip()
    return slots


def resolve_assigned(slots: dict[str, str], snapshots: list[dict[str, Any]] | None = None) -> dict[str, dict[str, Any]]:
    catalog = {item["id"]: item for item in list_profiles(include_archived=True)}
    for item in snapshots or []:
        profile = _normalize_profile(item)
        if profile:
            catalog[profile["id"]] = profile
    assigned: dict[str, dict[str, Any]] = {}
    for key in SLOT_KEYS:
        profile_id = slots.get(key) or ""
        if profile_id and profile_id in catalog:
            assigned[key] = catalog[profile_id]
    return assigned


_TAG_LINE = re.compile(r"\[([^\[\]\n]+)\]")
_SLOT_LABELS = {"female": "Female vocal", "male": "Male vocal", "backing": "Backing vocals"}
_REGISTER = re.compile(r"\b(mezzo[ -]soprano|bass[ -]baritone|countertenor|contralto|soprano|mezzo|alto|baritone|tenor)\b", re.I)
_STOCK_REGISTERS = [re.escape(seed["register"]) for seed in _DEFAULTS if _REGISTER.search(seed["register"])]
_REGISTER_PHRASE = re.compile(r"\b(?:" + "|".join([*_STOCK_REGISTERS, _REGISTER.pattern]) + r")\b", re.I)
_INSTRUMENT = re.compile(r"^[-\s]+(?:sax(?:ophone)?|flute|clarinet|recorder|horn|guitar|ukulele|viola|trombone|drum|clef)\b", re.I)


def cast_description(text: str, assigned: dict) -> str:
    if not assigned:
        return text

    def replace(match: re.Match) -> str:
        register = _REGISTER.search(match[0])[0].casefold()
        before, after = text[:match.start()], text[match.end():]
        if _INSTRUMENT.match(after) or re.search(r"\bPalo\s+$", before, re.I):
            return match[0]
        slot = "female" if register in {"mezzo", "alto", "contralto", "soprano", "mezzo soprano", "mezzo-soprano"} else "male"
        if re.search(r"\b(backing|background)\s+$", before, re.I) or re.match(r"^\s+(?:backing|background)\b", after, re.I):
            slot = "backing"
        elif slot not in assigned and not re.search(r"\b(duet|female|male|harmony|response)\b", text, re.I) and len(_REGISTER_PHRASE.findall(text)) == 1:
            # A solo preset can start with an alto even when the user picks
            # only a male lead. Keep explicitly separate singers in a duet.
            slot = next((lead for lead in ("female", "male") if lead in assigned), slot)
        profile = assigned.get(slot)
        if not profile:
            return match[0]
        chosen = _strip_private_name(str(profile.get("register") or ""), _private_label(profile))
        if register in {word[0].casefold() for word in _REGISTER.finditer(chosen)}:
            return match[0]
        return chosen or ("backing vocals" if slot == "backing" else f"{slot} lead")

    return _REGISTER_PHRASE.sub(replace, text)


def voice_section_tags(lyrics: str, assigned: dict) -> str:
    if not assigned:
        return lyrics
    return _TAG_LINE.sub(lambda tag: "[" + cast_description(tag[1], assigned) + "]", lyrics)


def is_instrumental(lyrics: str) -> bool:
    """Flash treats blank and tag-only lyric streams as instrumental."""
    return all(
        not line.strip() or re.fullmatch(r"(?:\[[^\]]+\]\s*)+", line.strip())
        for line in lyrics.splitlines()
    )


def render_sections(lyrics: str, assigned: dict[str, dict[str, Any]]) -> tuple[str, list[str]]:
    """Fold standalone singer switches from saved songs into Flash section cues."""
    if not assigned:
        return lyrics, []
    labels = {
        "female": "Female lead", "woman": "Female lead",
        "male": "Male lead", "man": "Male lead",
        "backing": "Backing vocals", "backing vocals": "Backing vocals",
        "duet": "Duet", "call and response": "Call and response",
        "call-and-response": "Call and response",
    }
    if "female" in assigned or "male" in assigned:
        labels["singer a"] = "Female lead" if "female" in assigned else "Male lead"
    if "male" in assigned:
        labels["singer b"] = "Male lead"
    if "backing" in assigned:
        labels["singer c"] = "Backing vocals"

    lines = []
    cues = []
    section = "Verse"
    heading_index = None
    pending = ""
    for line in lyrics.splitlines():
        tag = _TAG_LINE.fullmatch(line.strip())
        if tag and tag[1].strip().casefold() in labels:
            pending = labels[tag[1].strip().casefold()]
            continue
        if tag:
            section = tag[1]
            heading_index = len(lines)
        elif line.strip() and pending and heading_index is None:
            # A singer change mid-section needs its own tagged passage.
            heading_index = len(lines)
            lines.append(f"[{section}]")
        if pending and (tag or line.strip()):
            header = lines[heading_index].strip()[1:-1] if not tag else section
            sep = ", " if re.search(r"\s[-–—]\s", header) else " - "
            marked = f"[{header}{sep}{pending}]"
            cues.append(marked)
            pending = ""
            if tag:
                line = marked
            else:
                lines[heading_index] = marked
        if not tag and line.strip():
            heading_index = None
        lines.append(line)
    return "\n".join(lines), cues


def apply_vocal_block(description: str, block: str) -> str:
    """Convert a stored structured brief to caption prose when applying vocal traits."""
    text = description.strip().replace("\r\n", "\n")
    if _LEGACY_HEADING.search(text):
        parts = []
        skip_vocals = False
        for line in text.splitlines():
            heading = _LEGACY_HEADING.fullmatch(line)
            if heading:
                skip_vocals = heading[1].casefold() == "vocal details"
            elif line.strip() and not skip_vocals:
                value = re.sub(r"^\s*(?:[-*]\s*)?(?:(?:Basic Attributes|Instrument Lifecycle):\s*)?", "", line, flags=re.I).strip()
                if value:
                    parts.append(value if value.endswith((".", "!", "?")) else value + ".")
        text = " ".join(parts)
    if text and not text.endswith((".", "!", "?")):
        text += "."
    return " ".join(part for part in (text, block) if part)


def vocal_caption(description: str, assigned: dict[str, dict[str, Any]]) -> str:
    if not assigned:
        return description
    sentences = []
    for slot, profile in assigned.items():
        traits = expand_profile(profile).strip(" .,")
        label = _SLOT_LABELS[slot]
        sentence = f"{label}: {traits}." if traits else f"{label}."
        if sentence not in description:
            sentences.append(sentence)
    return apply_vocal_block(cast_description(description, assigned), " ".join(sentences))


def fit_caption(description: str, assigned: dict, lyric_length: int) -> str:
    """Keep the original when it fits. On overflow reserve lyrics and cast first."""
    full = vocal_caption(description, assigned)
    available = PROMPT_MAX_CHARS - lyric_length
    if len(full) <= available:
        return full
    cast = vocal_caption("", assigned)
    budget = available - len(cast) - bool(cast)
    if budget < 1:
        raise ValueError(f"Caption, voice directions and lyrics use {len(full) + lyric_length:,} characters. "
                         f"The rendered lyrics use {lyric_length:,}. Shorten the lyrics or selected voice directions "
                         f"by at least {1 - budget:,} characters to leave room for the caption within {PROMPT_MAX_CHARS:,}.")
    body = cast_description(description, assigned)
    if assigned:
        body = apply_vocal_block(body, "").removesuffix(cast).strip()
    # Keep distinct phrases from across the arrangement, including the ending.
    parts = re.split(r"\n+|(?<=[.!?;,])\s+|(?<=[。！？；，])", body)
    phrases = list(dict.fromkeys(
        chunk for part in parts for chunk in textwrap.wrap(part.strip(), width=240, break_on_hyphens=False)
    ))
    picked: dict[int, str] = {}
    remaining = budget
    # Read the opening and ending, then the midpoint of each remaining span.
    spans = deque([(1, len(phrases) - 2)])
    order = list(dict.fromkeys([0, len(phrases) - 1])) if phrases else []
    while spans:
        left, right = spans.popleft()
        if left <= right:
            mid = (left + right) // 2
            order.append(mid)
            spans.extend(((left, mid - 1), (mid + 1, right)))
    for index in order:
        phrase = phrases[index]
        if len(phrase) > remaining:
            if picked:
                continue
            # A brief may be a single paragraph without punctuation.
            prefix = phrase[:remaining]
            phrase = prefix.rsplit(" ", 1)[0] if " " in prefix else prefix
        picked[index] = phrase
        remaining -= len(phrase) + 1
        if remaining < 1:
            break
    return " ".join([*(picked[i] for i in sorted(picked)), cast]).strip()


def compile_for_generation(
    description: str,
    slots: Any,
    lyrics: str = "",
    snapshots: list[dict[str, Any]] | None = None,
    *, preview_vocals: bool = False,
) -> dict[str, Any]:
    normalized = normalize_slots(slots)
    assigned = resolve_assigned(normalized, snapshots) if preview_vocals or not is_instrumental(lyrics) else {}
    section_lyrics = voice_section_tags(lyrics, assigned)
    rendered, cues = render_sections(section_lyrics, assigned)
    preview = fit_caption(description, assigned, len(rendered))
    return {
        "applied": bool(assigned),
        "description": preview,
        "cast_caption": cast_description(description, assigned) if assigned else description,
        "rendered_lyrics": rendered,
        "section_lyrics": section_lyrics,
        "slots": normalized,
        "snapshots": [{**profile, "slot": slot} for slot, profile in assigned.items()],
        "preview": preview,
        "assignments": cues,
    }
