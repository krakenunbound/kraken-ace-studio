"""Cloud assist. Every call attaches the job's how-to pack; a key alone is not a prompt."""
from __future__ import annotations

import json
import logging
import re
import urllib.error
import urllib.request
from typing import Any, Literal

import ai_guides
import ai_vault
import voice_profiles

log = logging.getLogger("studio.assist")

ENDPOINTS = {
    "gemini": "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
    "xai": "https://api.x.ai/v1/chat/completions",
    "groq": "https://api.groq.com/openai/v1/chat/completions",
    "openai": "https://api.openai.com/v1/chat/completions",
    "anthropic": "https://api.anthropic.com/v1/messages",
    "nvidia": "https://integrate.api.nvidia.com/v1/chat/completions",
}


def prepare(capability: str, orientation: Literal["landscape", "portrait"] = "landscape") -> dict[str, Any]:
    """Refuse unless Enable is on, then bind the matching instruction pack."""
    access = ai_vault.require_enabled(capability)
    guide = ai_guides.pack(capability, orientation=orientation)
    return {
        "provider": access["provider"],
        "model": access["model"],
        "key": access["key"],
        "system": guide["system"],
        "constraints": guide["constraints"],
        "orientation": guide.get("orientation"),
    }


def write(action: str, *, idea: str = "", random: bool = False, title: str = "", description: str = "",
          lyrics: str = "", language: str = "en", duration: float | None = None,
          voice_slots: dict[str, str] | None = None, voice_snapshots: list[dict] | None = None) -> dict[str, Any]:
    if action not in {"generate", "optimize", "title", "draft_lyrics"}:
        raise ValueError("Unknown writing action")
    packed = prepare("writing")
    assigned = voice_profiles.resolve_assigned(voice_slots, voice_snapshots) if voice_slots and action != "title" else {}
    caption = voice_profiles.vocal_caption(description.strip(), assigned)
    directed_lyrics = voice_profiles.voice_section_tags(lyrics, assigned)
    if action == "draft_lyrics":
        return _draft_lyrics(packed, description.strip(), title, language, directed_lyrics, duration, assigned)
    user = _writing_user(action, idea=idea, random=random, title=title, description=caption, lyrics=directed_lyrics, language=language)
    if assigned:
        user += "\n" + _CAST_DIRECTION
    systems = {
        "generate": ai_guides.song_system(),
        "optimize": ai_guides.lyrics_system(),
        "title": "Suggest a short original song title from the given material. Return one line beginning with Title:.",
    }
    raw = _complete(packed["provider"], packed["model"], packed["key"], systems[action], user)
    metadata = ai_guides.parse_metadata(raw) if action == "generate" else {}
    parsed = _parse_writing(ai_guides.strip_metadata(raw) if action == "generate" else raw, split_caption=action == "generate")
    out_lyrics = str(parsed.get("lyrics") or "").strip()
    out_title = str(parsed.get("title") or "").strip()
    out_description = str(parsed.get("description") or "").strip()
    if action != "title" and _looks_like_json_junk(out_lyrics):
        raise RuntimeError("The writing model returned raw JSON instead of lyrics. Try Generate again.")
    if action != "title" and not out_lyrics:
        raise RuntimeError("The writing model returned empty lyrics")
    if action == "generate" and not out_description:
        raise RuntimeError("The writing model skipped the music description. Try Write song again.")
    if action == "title" and not out_title:
        raise RuntimeError("The writing model returned an empty title")
    if action != "title":
        out_lyrics = voice_profiles.voice_section_tags(out_lyrics, assigned)
        if out_description and assigned:
            out_description = voice_profiles.cast_description(out_description, assigned)
        effective_caption = voice_profiles.vocal_caption(out_description, assigned) if action == "generate" else caption
        prompt_length = len(effective_caption) + len(voice_profiles.render_sections(out_lyrics, assigned)[0])
        if prompt_length > ai_guides.PROMPT_MAX_CHARS:
            raise ValueError(
                f"The proposed caption and lyrics total {prompt_length:,} characters. "
                f"Flash accepts {ai_guides.PROMPT_MAX_CHARS:,}. Try a shorter draft."
            )
    if metadata:
        log.info("Writing assistant proposed Flash plan settings: %s", metadata)
    return {"lyrics": out_lyrics, "title": out_title, "description": out_description, **metadata}


_CAST_DIRECTION = ("Use the assigned vocal traits in the caption as the cast. Keep singer cues in lyric "
                   "section tags consistent with those registers, including when adapting an older draft. "
                   "Keep casting directions out of the sung words.")


def _draft_lyrics(access: dict, description: str, title: str, language: str, outline: str,
                  duration: float | None, assigned: dict) -> dict:
    if not description:
        raise ValueError("Describe the song before requesting lyrics.")
    if not voice_profiles.is_instrumental(outline):
        raise ValueError("Automatic drafting requires a blank lyric field or a section outline.")
    caption = voice_profiles.vocal_caption(description, assigned)
    budget = ai_guides.PROMPT_MAX_CHARS - len(caption)
    if budget <= 0:
        raise ValueError("Shorten the caption or voice directions to leave room for lyrics.")
    prompt = (
        "Write original sung lyrics for this vocal song. Build the verses around the subject and viewpoint "
        "in the brief. Use its genre and mood to shape the rhythm and hook. If it gives only a musical style, "
        "invent a concrete scene that fits. Return just section tags and singable lines, in plain text.\n"
        f"Music description: {caption}\nLanguage of the sung words: {language}\n"
        f"Maximum lyric characters, including tags and line breaks: {budget}."
    )
    if assigned:
        prompt += "\n" + _CAST_DIRECTION
    if title.strip():
        prompt += f"\nSong title: {title.strip()}"
    if outline.strip():
        prompt += f"\nUse this section order and its performance cues:\n{outline.strip()}"
    if duration is not None:
        prompt += f"\nWrite an amount of material that can be sung in {duration:g} seconds."
    raw = _complete(access["provider"], access["model"], access["key"], ai_guides.lyrics_system(), prompt)
    parsed = _parse_writing(ai_guides.strip_metadata(raw))
    draft = parsed["lyrics"].strip().replace("\r\n", "\n").replace("\r", "\n")
    sung = re.sub(r"\[[^\]]*\]", "", draft)
    if draft.startswith("{") or _looks_like_json_junk(draft) or not any(char.isalnum() for char in sung):
        raise RuntimeError("The writing provider returned no usable sung words. Try drafting again or enter lyrics.")
    draft = voice_profiles.voice_section_tags(draft, assigned)
    if len(voice_profiles.render_sections(draft, assigned)[0]) > budget:
        raise ValueError("The drafted lyrics and caption exceed Flash's 4,096-character limit with the selected voices. Shorten the caption or try a shorter draft.")
    return {"lyrics": draft, "title": "", "description": ""}


def _writing_user(action: str, **fields: Any) -> str:
    language = fields.get("language") or "en"
    title = str(fields.get("title") or "").strip()
    description = str(fields.get("description") or "").strip()
    lyrics = str(fields.get("lyrics") or "").strip()
    idea = str(fields.get("idea") or "").strip()
    if action == "optimize":
        task = (
            "Revise the supplied lyrics for ACE Music v1 Flash. Preserve their story and language. "
            "Improve phrasing and section cues. Reply with the lyric stream, beginning with a section tag."
        )
    elif action == "title":
        task = "Suggest a short original title. Return only Title: followed by the title."
    elif fields.get("random"):
        task = "Invent a song with a specific setting, style and story. Return the full Flash song draft."
    elif idea:
        task = f"Write a full Flash song draft from this idea:\n{idea}"
    else:
        task = "Write a full Flash song draft based on the supplied title, caption and lyrics."
    return (
        f"{task}\n\n"
        f"Language: {language}\n"
        f"Current title: {title or '(empty)'}\n"
        f"Music description:\n{description or '(none)'}\n\n"
        f"Current lyrics:\n{lyrics or '(empty)'}"
    )


def _complete(provider: str, model: str, key: str, system: str, user: str) -> str:
    if provider == "gemini":
        return _gemini(model, key, system, user)
    if provider == "anthropic":
        return _anthropic(model, key, system, user)
    if provider in {"xai", "groq", "openai", "nvidia"}:
        return _openai_compat(provider, model, key, system, user)
    raise ValueError(f"Writing is not wired for {provider}")


def _gemini(model: str, key: str, system: str, user: str) -> str:
    url = ENDPOINTS["gemini"].format(model=model or "gemini-3.5-flash")
    configs = (
        # Songwriting is a reasoning task. thinkingLevel MINIMAL at temperature 0.9
        # is the fastest way to get generic, cliche output.
        {"temperature": 0.95, "maxOutputTokens": 8192, "thinkingConfig": {"thinkingLevel": "MEDIUM"}},
        {"temperature": 0.95, "maxOutputTokens": 8192, "thinkingConfig": {"thinkingLevel": "LOW"}},
        {"temperature": 0.9, "maxOutputTokens": 8192, "thinkingConfig": {"thinkingBudget": 0}},
        {"temperature": 0.9, "maxOutputTokens": 8192},
    )
    last_error: Exception | None = None
    for config in configs:
        payload = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": config,
        }
        request = urllib.request.Request(
            url, data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "X-goog-api-key": key},
            method="POST",
        )
        try:
            body = _http(request)
            parts = body["candidates"][0]["content"]["parts"]
            return "".join(str(part.get("text") or "") for part in parts if not part.get("thought"))
        except RuntimeError as error:
            last_error = error
            if "HTTP 400" not in str(error):
                raise
        except (KeyError, IndexError, TypeError) as error:
            raise RuntimeError("Gemini returned an unexpected response") from error
    raise RuntimeError(str(last_error) if last_error else "Gemini request failed")


def _openai_compat(provider: str, model: str, key: str, system: str, user: str) -> str:
    defaults = {"xai": "grok-3", "groq": "llama-3.3-70b-versatile", "openai": "gpt-4.1-mini",
                "nvidia": "minimaxai/minimax-m3"}
    payload = {
        "model": model or defaults[provider],
        "temperature": 0.9,
        "max_tokens": 4096,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
    }
    request = urllib.request.Request(
        ENDPOINTS[provider], data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
        method="POST",
    )
    body = _http(request)
    try:
        return str(body["choices"][0]["message"]["content"] or "")
    except (KeyError, IndexError, TypeError) as error:
        raise RuntimeError(f"{provider} returned an unexpected response") from error


def _anthropic(model: str, key: str, system: str, user: str) -> str:
    payload = {
        "model": model or "claude-sonnet-4-5",
        "max_tokens": 4000,
        "system": system,
        "messages": [{"role": "user", "content": user}],
    }
    request = urllib.request.Request(
        ENDPOINTS["anthropic"], data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-api-key": key, "anthropic-version": "2023-06-01"},
        method="POST",
    )
    body = _http(request)
    try:
        return "".join(str(block.get("text") or "") for block in body.get("content") or [] if block.get("type") == "text")
    except TypeError as error:
        raise RuntimeError("Anthropic returned an unexpected response") from error


def _http(request: urllib.request.Request) -> dict[str, Any]:
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")[:400]
        raise RuntimeError(f"Writing provider HTTP {error.code}: {detail}") from error
    except urllib.error.URLError as error:
        raise RuntimeError(f"Could not reach the writing provider ({error.reason})") from error
    try:
        return json.loads(raw)
    except json.JSONDecodeError as error:
        raise RuntimeError("Writing provider did not return JSON") from error


def _looks_like_json_junk(text: str) -> bool:
    stripped = text.strip()
    if not stripped:
        return False
    if stripped in {"{", "}", "{}", "[", "]"}:
        return True
    if re.match(r'^[{\s]*"(?:title|lyrics)"\s*:', stripped):
        return True
    return stripped.startswith("{") and "[Verse]" not in stripped and "[Chorus]" not in stripped and "[Intro]" not in stripped


def _unescape_json_string(value: str) -> str:
    try:
        return json.loads(f'"{value}"')
    except json.JSONDecodeError:
        return value.replace("\\n", "\n").replace("\\t", "\t").replace('\\"', '"').replace("\\\\", "\\")


def _field(text: str, name: str) -> str:
    quoted = re.search(rf'"{name}"\s*:\s*"((?:\\.|[^"\\])*)"', text, re.S)
    if quoted:
        return _unescape_json_string(quoted.group(1)).strip()
    block = re.search(rf'"{name}"\s*:\s*"""([\s\S]*?)"""', text)
    if block:
        return block.group(1).strip()
    return ""


def _parse_writing(raw: str, *, split_caption: bool = True) -> dict[str, Any]:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json|text)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
        text = text.strip()
    parsed = _parse_json(text)
    lyrics = str(parsed.get("lyrics") or "").strip() or _field(text, "lyrics")
    title = str(parsed.get("title") or "").strip() or _field(text, "title")
    description = str(parsed.get("description") or "").strip() or _field(text, "description")
    if not lyrics and not title:
        title_match = re.match(r"(?i)^title[ \t]*:[ \t]*([^\r\n]+)(?:\r?\n([\s\S]*))?$", text)
        if title_match:
            title = title_match.group(1).strip().strip('"')
            lyrics = (title_match.group(2) or "").strip()
        else:
            lyrics = text
    split_description = ""
    if split_caption and not description:
        split_description, lyrics = _split_caption_and_lyrics(lyrics)
    return {"lyrics": lyrics, "title": title, "description": description or split_description}


SECTION_LINE = re.compile(r"(?m)^[ \t]*\[[^\[\]\r\n]+\][ \t]*\r?$")


def _split_caption_and_lyrics(text: str) -> tuple[str, str]:
    body = (text or "").strip()
    if not body:
        return "", ""
    match = SECTION_LINE.search(body)
    if not match:
        if re.search(r"(?im)^(?:#{1,6}\s*)?Global Metadata\b", body):
            return body, ""
        return "", body
    before = body[: match.start()].strip()
    after = body[match.start():].strip()
    if before:
        return before, after
    return "", body


def _parse_json(raw: str) -> dict[str, Any]:
    text = raw.strip().lstrip("\ufeff")
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
        text = text.strip()
    candidates = [text]
    if not text.startswith("{"):
        candidates.append("{" + text)
    for candidate in list(candidates):
        trimmed = candidate.rstrip()
        while trimmed.endswith("}") and trimmed.count("}") > trimmed.count("{"):
            extra = trimmed[:-1].rstrip()
            candidates.append(extra)
            trimmed = extra
        if not trimmed.endswith("}"):
            candidates.append(trimmed + "}")
    for candidate in candidates:
        try:
            parsed = json.loads(candidate)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            continue
    match = re.search(r"\{.*\}", text, re.S)
    if match:
        try:
            parsed = json.loads(match.group(0))
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass
    lyrics, title = _field(text, "lyrics"), _field(text, "title")
    if lyrics or title:
        return {"lyrics": lyrics, "title": title}
    return {}
