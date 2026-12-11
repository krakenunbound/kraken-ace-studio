from __future__ import annotations

import argparse
import json
import math
import re
import time
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


LANGUAGES_WITHOUT_SPACES = {"ja", "zh", "ko"}
PUNCTUATION_CHARS = {
    ".",
    ",",
    "!",
    "?",
    ":",
    ";",
    "\"",
    "'",
    "(",
    ")",
    "[",
    "]",
    "{",
    "}",
    "<",
    ">",
    "/",
    "\\",
    "-",
    "_",
    "*",
    "#",
    "~",
    "…",
    "，",
    "。",
    "！",
    "？",
    "：",
    "；",
    "（",
    "）",
    "【",
    "】",
    "「",
    "」",
    "『",
    "』",
}


@dataclass
class TimedToken:
    token: str
    start: float
    end: float


def emit(event: str, **payload: Any) -> None:
    print(json.dumps({"event": event, **payload}, ensure_ascii=False), flush=True)


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def format_timestamp(seconds: float, separator: str = ".") -> str:
    safe_seconds = max(0.0, float(seconds))
    minutes = int(safe_seconds // 60)
    remainder = safe_seconds - (minutes * 60)
    whole = int(remainder)
    centiseconds = int(round((remainder - whole) * 100))
    if centiseconds == 100:
        centiseconds = 0
        whole += 1
        if whole == 60:
            whole = 0
            minutes += 1
    return f"{minutes:02d}:{whole:02d}{separator}{centiseconds:02d}"


def format_ass_timestamp(seconds: float) -> str:
    safe_seconds = max(0.0, float(seconds))
    hours = int(safe_seconds // 3600)
    minutes = int((safe_seconds % 3600) // 60)
    remainder = safe_seconds - (hours * 3600) - (minutes * 60)
    whole = int(remainder)
    centiseconds = int(round((remainder - whole) * 100))
    if centiseconds == 100:
        centiseconds = 0
        whole += 1
    if whole == 60:
        whole = 0
        minutes += 1
    if minutes == 60:
        minutes = 0
        hours += 1
    return f"{hours}:{minutes:02d}:{whole:02d}.{centiseconds:02d}"


def tokenize_for_match(text: str, language: str) -> List[str]:
    cleaned = str(text or "").strip()
    if not cleaned:
        return []
    if language in LANGUAGES_WITHOUT_SPACES:
        return [char for char in cleaned if char.strip() and char not in PUNCTUATION_CHARS]
    return [token for token in re.findall(r"[\w']+", cleaned.lower(), flags=re.UNICODE) if token]


def split_display_units(text: str, language: str) -> List[str]:
    cleaned = str(text or "").strip()
    if not cleaned:
        return []
    if language in LANGUAGES_WITHOUT_SPACES:
        return [char for char in cleaned if char.strip()]
    return [part for part in re.split(r"\s+", cleaned) if part]


def extract_lyric_lines(text: str, language: str) -> List[Dict[str, Any]]:
    lines: List[Dict[str, Any]] = []
    for raw_line in str(text or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("[") and line.endswith("]"):
            continue
        if line.startswith("(") and line.endswith(")"):
            continue
        # Strip leading section markers like "[Verse 1]" or "(Chorus)" from the
        # beginning of lyric lines so they do not pollute the alignment tokens.
        line = re.sub(r"^\[.*?\]\s*", "", line).strip()
        line = re.sub(r"^\(.*?\)\s*", "", line).strip()
        if not line:
            continue
        tokens = tokenize_for_match(line, language)
        if not tokens:
            continue
        lines.append({"text": line, "tokens": tokens})
    return lines


def build_transcription_prompt(lyrics_text: str, language: str, max_chars: int = 800) -> str:
    prompt_lines = [line["text"] for line in extract_lyric_lines(lyrics_text, language)[:16]]
    prompt = " ".join(prompt_lines).strip()
    if not prompt:
        return ""
    return prompt[:max_chars].strip()


def flatten_aligned_words(result: Dict[str, Any], language: str) -> List[TimedToken]:
    tokens: List[TimedToken] = []
    for segment in result.get("segments", []):
        if not isinstance(segment, dict):
            continue
        words = segment.get("words") or []
        for word in words:
            if not isinstance(word, dict):
                continue
            word_text = str(word.get("word") or word.get("text") or "").strip()
            start = word.get("start")
            end = word.get("end")
            if not word_text or start is None or end is None:
                continue
            start_time = float(start)
            end_time = float(end)
            if not math.isfinite(start_time) or not math.isfinite(end_time) or start_time < 0 or end_time <= start_time:
                continue
            word_tokens = tokenize_for_match(word_text, language)
            if not word_tokens:
                continue
            if len(word_tokens) > 1:
                span = end_time - start_time
                step = span / len(word_tokens)
                for index, token in enumerate(word_tokens):
                    token_start = start_time + (index * step)
                    token_end = end_time if index == len(word_tokens) - 1 else start_time + ((index + 1) * step)
                    tokens.append(TimedToken(token=token, start=token_start, end=token_end))
                continue
            tokens.append(TimedToken(token=word_tokens[0], start=start_time, end=end_time))
    return tokens


def token_match_score(left: str, right: str) -> float:
    if not left or not right:
        return -1.2
    if left == right:
        return 2.6
    ratio = SequenceMatcher(None, left, right).ratio()
    if ratio >= 0.92:
        return 2.2
    if ratio >= 0.8:
        return 1.6
    if ratio >= 0.68:
        return 0.8
    if left in right or right in left:
        return 0.7
    return -1.2


def align_token_sequences(lyric_tokens: List[str], aligned_tokens: List[TimedToken]) -> Tuple[List[Optional[int]], List[float]]:
    if not lyric_tokens or not aligned_tokens:
        return ([None] * len(lyric_tokens), [0.0] * len(lyric_tokens))

    lyric_gap_penalty = -0.95
    audio_gap_penalty = -0.35
    lyric_count = len(lyric_tokens)
    audio_count = len(aligned_tokens)
    stride = audio_count + 1
    backtrace = bytearray((lyric_count + 1) * (audio_count + 1))
    previous = [0.0] * (audio_count + 1)

    for audio_index in range(1, audio_count + 1):
        previous[audio_index] = previous[audio_index - 1] + audio_gap_penalty
        backtrace[audio_index] = 3

    for lyric_index in range(1, lyric_count + 1):
        current = [0.0] * (audio_count + 1)
        current[0] = previous[0] + lyric_gap_penalty
        backtrace[lyric_index * stride] = 2
        lyric_token = lyric_tokens[lyric_index - 1]
        row_offset = lyric_index * stride
        for audio_index in range(1, audio_count + 1):
            similarity = token_match_score(lyric_token, aligned_tokens[audio_index - 1].token)
            diagonal = previous[audio_index - 1] + similarity
            up = previous[audio_index] + lyric_gap_penalty
            left = current[audio_index - 1] + audio_gap_penalty
            best = diagonal
            move = 1
            if up > best:
                best = up
                move = 2
            if left > best:
                best = left
                move = 3
            current[audio_index] = best
            backtrace[row_offset + audio_index] = move
        previous = current

    matches: List[Optional[int]] = [None] * lyric_count
    match_scores: List[float] = [0.0] * lyric_count
    lyric_index = lyric_count
    audio_index = audio_count
    while lyric_index > 0 or audio_index > 0:
        move = backtrace[(lyric_index * stride) + audio_index]
        if move == 1:
            score = token_match_score(lyric_tokens[lyric_index - 1], aligned_tokens[audio_index - 1].token)
            if score > 0:
                matches[lyric_index - 1] = audio_index - 1
                match_scores[lyric_index - 1] = score
            lyric_index -= 1
            audio_index -= 1
        elif move == 2:
            lyric_index -= 1
        elif move == 3:
            audio_index -= 1
        else:
            break
    return matches, match_scores


def line_match_is_confident(
    lyric_tokens: List[str],
    matched_pairs: List[Tuple[int, float]],
    matched_window: List[TimedToken],
) -> bool:
    if not lyric_tokens or not matched_pairs or not matched_window:
        return False

    token_count = max(1, len(lyric_tokens))
    matched_count = len(matched_pairs)
    coverage = matched_count / token_count
    window_duration = max(0.0, float(matched_window[-1].end) - float(matched_window[0].start))
    average_score = sum(score for _, score in matched_pairs) / matched_count
    normalized_score = sum(score for _, score in matched_pairs) / token_count
    seconds_per_lyric_token = window_duration / token_count

    if token_count <= 2:
        min_matches = token_count
    elif token_count <= 4:
        min_matches = 2
    else:
        min_matches = 3

    if matched_count < min_matches:
        return False
    if coverage < 0.45 and not (matched_count >= 3 and average_score >= 2.0):
        return False
    if average_score < 1.15 and normalized_score < 1.0:
        return False
    if seconds_per_lyric_token < 0.12:
        return False
    return True


def align_lyric_lines(
    lyric_lines: List[Dict[str, Any]],
    aligned_tokens: List[TimedToken],
    duration_seconds: float,
    language: str,
) -> List[Dict[str, Any]]:
    if not lyric_lines:
        return []
    if not aligned_tokens:
        return []

    lyric_token_stream: List[str] = []
    line_ranges: List[Tuple[int, int]] = []
    for lyric_line in lyric_lines:
        start_index = len(lyric_token_stream)
        lyric_token_stream.extend(lyric_line["tokens"])
        line_ranges.append((start_index, len(lyric_token_stream)))

    token_matches, token_scores = align_token_sequences(lyric_token_stream, aligned_tokens)
    timed_lines = []
    for line_index, line in enumerate(lyric_lines):
        first, last = line_ranges[line_index]
        matches = token_matches[first:last]
        pairs = [(index, score) for index, score in zip(matches, token_scores[first:last]) if index is not None]
        measured = [aligned_tokens[index] for index, _ in pairs]
        if not line_match_is_confident(line["tokens"], pairs, measured):
            continue
        start = measured[0].start
        end = min(duration_seconds, measured[-1].end)
        if end <= start:
            continue

        # Only highlight individual words when each display unit has audio
        # evidence. A partial recognition can still support a line-level cue.
        words = []
        offset = 0
        if all(index is not None for index in matches):
            for unit in split_display_units(line["text"], language):
                size = len(tokenize_for_match(unit, language))
                if not size:
                    if words:
                        words[-1]["text"] += unit
                    continue
                tokens = measured[offset:offset + size]
                words.append({"text": unit, "start": round(tokens[0].start, 3), "end": round(tokens[-1].end, 3)})
                offset += size
        timed_lines.append({
            "index": line_index + 1, "text": line["text"], "start": round(start, 3), "end": round(end, 3),
            "matchScore": round(sum(score for _, score in pairs) / len(line["tokens"]), 4), "words": words,
        })
    return timed_lines


def build_lrc(lines: List[Dict[str, Any]]) -> str:
    rows = [f"[{format_timestamp(line['start'])}]{line['text']}" for line in lines]
    return "\n".join(rows).strip() + ("\n" if rows else "")


def build_ass(title: str, lines: List[Dict[str, Any]]) -> str:
    header = """[Script Info]
Title: {title}
ScriptType: v4.00+
WrapStyle: 2
PlayResX: 1280
PlayResY: 720
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Plus Jakarta Sans,34,&H00FFFFFF,&H004D8AFF,&H0011141A,&H6E000000,1,0,0,0,100,100,0,0,1,2.4,0,2,80,80,52,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    dialogue_rows: List[str] = []
    for line in lines:
        words = line.get("words") or []
        karaoke_parts: List[str] = []
        if words:
            previous_end = float(line["start"])
            for word in words:
                word_start = float(word["start"])
                word_end = float(word["end"])
                # ASS karaoke durations are cumulative; insert silent gaps so words
                # after a rest still highlight at their measured playback time.
                gap = round((word_start - previous_end) * 100)
                if gap > 0:
                    karaoke_parts.append(rf"{{\k{gap}}}")
                centiseconds = max(1, int(round((word_end - word_start) * 100)))
                karaoke_parts.append(rf"{{\k{centiseconds}}}{word['text']}")
                previous_end = word_end
        else:
            karaoke_parts.append(line["text"])
        dialogue_rows.append(
            f"Dialogue: 0,{format_ass_timestamp(float(line['start']))},{format_ass_timestamp(float(line['end']))},Default,,0,0,0,,{' '.join(karaoke_parts)}"
        )
    return header.format(title=title.replace("\n", " ").strip()) + "\n".join(dialogue_rows) + ("\n" if dialogue_rows else "")


def run_demucs(audio_path: Path, output_root: Path, device: str) -> Path:
    import subprocess
    from config import WORKER_PYTHON
    from stem_models import STEMS_ROOT

    emit("progress", phase="stems", message="Separating vocals with Demucs.")
    subprocess.run([
        str(WORKER_PYTHON), str(Path(__file__).with_name("demucs_runner.py")),
        "-n", "htdemucs", "--repo", str(STEMS_ROOT), "--two-stems", "vocals",
        "-o", str(output_root), "--filename", "{stem}.{ext}", "--segment", "7",
        "-d", device, str(audio_path),
    ], check=True)
    return output_root / "htdemucs" / "vocals.wav"


def choose_language(language: str) -> str:
    normalized = str(language or "").strip().lower()
    if not normalized or normalized == "instrumental":
        return "en"
    return normalized


def choose_device(requested: str) -> str:
    if requested in {"cpu", "cuda"}:
        return requested
    import torch

    return "cuda" if torch.cuda.is_available() else "cpu"


def count_aligned_words(result: Dict[str, Any], language: str) -> int:
    return len(flatten_aligned_words(result, language))


def transcribe_with_faster_whisper(
    audio_path: Path,
    language: str,
    device: str,
    model_name: str,
    lyrics_prompt: str,
) -> Dict[str, Any]:
    from faster_whisper import WhisperModel

    compute_type = "float16" if device == "cuda" else "int8"
    emit("progress", phase="transcribe", message=f"Transcribing vocals with Faster-Whisper on {device} using {model_name}.")
    model = WhisperModel(model_name, device=device, compute_type=compute_type)
    segments_iter, info = model.transcribe(
        str(audio_path),
        language=None if language == "auto" else language,
        beam_size=5,
        best_of=5,
        condition_on_previous_text=False,
        word_timestamps=True,
        # Speech VAD can discard an entire sung verse. Keep the master
        # timeline and allow the first word anywhere in a 30-second window.
        vad_filter=False,
        max_initial_timestamp=30.0,
        temperature=(0.0, 0.2, 0.4, 0.6, 0.8, 1.0),
        hallucination_silence_threshold=2.0,
        initial_prompt=lyrics_prompt or None,
    )
    segments: List[Dict[str, Any]] = []
    for segment in segments_iter:
        word_rows: List[Dict[str, Any]] = []
        for word in segment.words or []:
            word_rows.append(
                {
                    "word": str(word.word or ""),
                    "start": None if word.start is None else float(word.start),
                    "end": None if word.end is None else float(word.end),
                }
            )
        segments.append(
            {
                "start": float(segment.start),
                "end": float(segment.end),
                "text": str(segment.text or ""),
                "words": word_rows,
            }
        )
    aligned = {"segments": segments}
    detected_language = choose_language(str(getattr(info, "language", None) or language))
    return {
        "aligned": aligned,
        "language": detected_language,
        "device": device,
        "duration_seconds": float(getattr(info, "duration", 0.0) or 0.0),
        "transcript_word_count": count_aligned_words(aligned, detected_language),
        "aligned_audio_path": str(audio_path),
    }


def extract_sung_lyrics(audio_path: Path, device: str, model_name: str, language: str = "auto", lyrics_prompt: str = "") -> Dict[str, Any]:
    """Recognize what was sung, then refine its timestamps with WhisperX."""
    try:
        result = transcribe_with_faster_whisper(audio_path, language, device, model_name, lyrics_prompt)
    except RuntimeError:
        if device != "cuda":
            raise
        emit("progress", phase="transcribe", message="Retrying local transcription on CPU.")
        device = "cpu"
        result = transcribe_with_faster_whisper(audio_path, language, device, model_name, lyrics_prompt)
    result["alignment_method"] = "faster-whisper-word-timestamps"
    segments = result["aligned"]["segments"]
    if not segments:
        return result
    try:
        import whisperx
        language = result["language"]
        emit("progress", phase="align", message=f"Refining {language} vocal timestamps with WhisperX.")
        model, metadata = whisperx.load_align_model(language_code=language, device=device)
        audio = whisperx.load_audio(str(audio_path))
        aligned = whisperx.align(segments, model, metadata, audio, device=device,
                                 interpolate_method="ignore", return_char_alignments=False)
        refined_count = count_aligned_words(aligned, language)
        if refined_count and refined_count >= 0.8 * result["transcript_word_count"]:
            result["aligned"] = aligned
            result["alignment_method"] = "whisperx-recognized-vocals"
    except Exception as exc:
        emit("progress", phase="align", message=f"Using the recognizer's word timestamps: {exc}")
    return result


def transcript_lines(aligned: Dict[str, Any]) -> List[Dict[str, Any]]:
    lines = []
    for segment in aligned["segments"]:
        text = str(segment.get("text") or "").strip()
        if not text or segment["end"] <= segment["start"]:
            continue
        words = [{"text": word["word"].strip(), "start": word["start"], "end": word["end"]}
                 for word in segment.get("words") or [] if word.get("word", "").strip()
                 and word.get("start") is not None and word.get("end") is not None]
        words = [word for word in words if math.isfinite(word["start"]) and math.isfinite(word["end"])
                 and 0 <= word["start"] < word["end"]]
        if not words:
            continue
        lines.append({"index": len(lines) + 1, "start": words[0]["start"], "end": words[-1]["end"],
                      "text": text, "words": words})
    return lines


def main() -> None:
    parser = argparse.ArgumentParser(description="Align song lyrics to audio and emit karaoke subtitle files.")
    parser.add_argument("--audio", required=True)
    parser.add_argument("--lyrics-file", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--title", default="Untitled Song")
    parser.add_argument("--language", default="en")
    parser.add_argument("--device", default="auto")
    parser.add_argument("--model-name", default="large-v3-turbo")
    parser.add_argument("--extract", action="store_true", help="Recognize the sung words directly from audio.")
    parser.add_argument("--use-vocals-stem", action="store_true")
    parser.add_argument("--vocals-file", help="Previously separated vocals from the same master.")
    args = parser.parse_args()

    audio_path = Path(args.audio).resolve()
    lyrics_path = Path(args.lyrics_file).resolve()
    output_dir = Path(args.output_dir).resolve()

    if not audio_path.exists():
        raise SystemExit(f"Audio file not found: {audio_path}")
    if not lyrics_path.exists():
        raise SystemExit(f"Lyrics file not found: {lyrics_path}")

    language = choose_language(args.language)
    lyrics_text = read_text(lyrics_path)
    lyric_lines = extract_lyric_lines(lyrics_text, language)
    if not lyric_lines and not args.extract:
        raise SystemExit("No usable lyric lines were found. Instrumentals do not need lyric sync.")

    output_dir.mkdir(parents=True, exist_ok=True)
    aligned_audio_path = audio_path
    vocals_path: Optional[Path] = None
    try:
        if args.vocals_file and Path(args.vocals_file).is_file():
            vocals_path = Path(args.vocals_file).resolve()
            aligned_audio_path = vocals_path
        elif args.use_vocals_stem:
            stems_dir = output_dir / "stems"
            vocals_path = run_demucs(audio_path, stems_dir, choose_device(args.device))
            aligned_audio_path = vocals_path or audio_path
    except Exception as exc:
        emit("progress", phase="stems", message=f"Vocals stem failed, falling back to full mix: {exc}")
        aligned_audio_path = audio_path
        vocals_path = None

    chosen_device = choose_device(args.device)
    recognition_language = "auto" if args.extract or language in {"non", "sga"} else language
    prompt = "" if args.extract else build_transcription_prompt(lyrics_text, language)
    alignment_result = extract_sung_lyrics(aligned_audio_path, chosen_device, args.model_name, recognition_language, prompt)
    if vocals_path and not count_aligned_words(alignment_result["aligned"], alignment_result["language"]):
        vocals_path = None
        aligned_audio_path = audio_path
        alignment_result = extract_sung_lyrics(audio_path, chosen_device, args.model_name, recognition_language, prompt)
    aligned = alignment_result["aligned"]
    aligned_language = choose_language(alignment_result.get("language") or language)
    used_device = str(alignment_result.get("device") or choose_device(args.device))
    aligned_audio_path = Path(str(alignment_result.get("aligned_audio_path") or aligned_audio_path))
    duration_seconds = 0.0
    for segment in aligned.get("segments", []):
        if isinstance(segment, dict) and segment.get("end"):
            duration_seconds = max(duration_seconds, float(segment.get("end") or 0.0))
    reported_duration = float(alignment_result.get("duration_seconds") or 0.0)
    if reported_duration > duration_seconds:
        duration_seconds = reported_duration
    if duration_seconds <= 0:
        duration_seconds = max(1.0, 4.0 * len(lyric_lines))

    if args.extract:
        timed_lines = transcript_lines(aligned)
    else:
        emit("progress", phase="map", message="Matching your saved lyrics against the aligned vocal words.")
        aligned_tokens = flatten_aligned_words(aligned, aligned_language)
        timed_lines = align_lyric_lines(lyric_lines, aligned_tokens, duration_seconds, aligned_language)
        if not timed_lines:
            raise SystemExit("No saved lyric lines matched the recorded vocals.")

    emit("progress", phase="write", message="Writing JSON, LRC, and ASS karaoke files.")
    timed_json_path = output_dir / "timed_lyrics.json"
    lrc_path = output_dir / "timed_lyrics.lrc"
    ass_path = output_dir / "karaoke.ass"

    result_payload = {
        "title": args.title,
        "language": aligned_language,
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "audio_path": str(audio_path),
        "aligned_audio_path": str(aligned_audio_path),
        "vocals_path": str(vocals_path) if vocals_path else "",
        "duration_seconds": duration_seconds,
        "line_count": len(timed_lines),
        "unmatched_line_count": 0 if args.extract else len(lyric_lines) - len(timed_lines),
        "word_count": sum(len(line.get("words") or []) for line in timed_lines),
        "model_name": Path(args.model_name).name,
        "source": "transcription" if args.extract else "written",
        "device": used_device,
        "used_vocals_stem": bool(vocals_path),
        "alignment_method": str(alignment_result.get("alignment_method") or "transcription-fallback"),
        "lines": timed_lines,
    }
    write_json(timed_json_path, result_payload)
    write_text(lrc_path, build_lrc(timed_lines))
    write_text(ass_path, build_ass(args.title, timed_lines))

    emit(
        "result",
        status="completed",
        json_path=str(timed_json_path),
        lrc_path=str(lrc_path),
        ass_path=str(ass_path),
        vocals_path=str(vocals_path) if vocals_path else "",
        aligned_audio_path=str(aligned_audio_path),
        duration_seconds=duration_seconds,
        line_count=len(timed_lines),
        word_count=result_payload["word_count"],
        model_name=args.model_name,
        device=result_payload["device"],
        used_vocals_stem=result_payload["used_vocals_stem"],
        alignment_method=result_payload["alignment_method"],
    )


if __name__ == "__main__":
    main()
