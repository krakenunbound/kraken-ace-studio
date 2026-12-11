"""Local vocal transcription and known-lyrics alignment for library songs."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
import tempfile
from pathlib import Path
from typing import Any

from config import ROOT, WORKER_PYTHON
from stem_models import CHECKPOINTS, STEMS_ROOT

RUNTIME_PYTHON = Path(os.environ.get(
    "MINIMAX_LYRICS_PYTHON",
    ROOT / "python" / "lyrics_runtime" / "Scripts" / "python.exe" if os.name == "nt"
    else ROOT / "python" / "lyrics_runtime" / "bin" / "python",
)).expanduser()
WORKER = ROOT / "python" / "lyrics_align_worker.py"
MODEL_ROOT = ROOT / "models" / "lyrics"
_NO_WINDOW = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
_PROCESS: subprocess.Popen[str] | None = None
_LOCK = threading.RLock()
PUBLISH_LOCK = threading.RLock()
WHISPERX_VERSION = "3.8.6"
TIMING_VERSION = 2


def status() -> dict[str, Any]:
    runtime_root = RUNTIME_PYTHON.parent.parent
    packages = runtime_root.glob("Lib/site-packages/whisperx-*.dist-info") if os.name == "nt" else runtime_root.glob("lib/python*/site-packages/whisperx-*.dist-info")
    installed = next((path.name.removeprefix("whisperx-").removesuffix(".dist-info") for path in packages), "")
    ready = RUNTIME_PYTHON.is_file() and WORKER.is_file() and installed == WHISPERX_VERSION
    return {
        "ready": ready,
        "runtime": str(RUNTIME_PYTHON),
        "model_root": str(MODEL_ROOT),
        "model": f"WhisperX {installed or WHISPERX_VERSION} · Whisper large-v3-turbo",
        "detail": (
            "Local vocal transcription and karaoke alignment are ready. Language models download on first use."
            if ready else f"Run Setup Lyrics Sync.bat to install WhisperX {WHISPERX_VERSION} and Whisper large-v3-turbo."
        ),
    }


def result_path(song_dir: Path) -> Path:
    return Path(song_dir) / "lyrics_sync" / "timed_lyrics.json"


def load(song_dir: Path) -> dict[str, Any] | None:
    path = result_path(song_dir)
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        return payload if isinstance(payload, dict) else None
    except (OSError, json.JSONDecodeError):
        return None


def display_lines(text: str) -> list[str]:
    lines: list[str] = []
    for raw in str(text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = raw.strip()
        if not line or re.fullmatch(r"\[[^\]]+\]|\([^)]*\)", line):
            continue
        line = re.sub(r"^(?:\[[^\]]+\]|\([^)]*\))\s*", "", line).strip()
        if line:
            lines.append(line)
    return lines


def playback_timing(payload: dict | None) -> dict | None:
    # Older Studio workers could persist a speculative timeline (or empty ASR
    # result). Keep their text available for editing while the player re-syncs.
    if payload and "alignment_method" in payload and payload.get("timing_version") != TIMING_VERSION:
        return None
    return payload


def attach_translations(payload: dict[str, Any], translation_text: str) -> dict[str, Any]:
    translations = display_lines(translation_text)
    lines = payload.get("lines") if isinstance(payload.get("lines"), list) else []
    for index, line in enumerate(lines):
        if isinstance(line, dict):
            number = line.get("index", index + 1) if payload.get("source") == "written" else index + 1
            line["translation"] = translations[number - 1] if isinstance(number, int) and 1 <= number <= len(translations) else ""
    payload["translation_language"] = "en" if translations else ""
    payload["translation_line_count"] = len(translations)
    return payload


def _stop_process(process: subprocess.Popen[str] | None = None) -> None:
    global _PROCESS
    with _LOCK:
        target = process or _PROCESS
        if target is None:
            return
        if target.poll() is None:
            try:
                if os.name == "nt":
                    subprocess.run(
                        ["taskkill", "/PID", str(target.pid), "/T", "/F"],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15,
                        creationflags=_NO_WINDOW,
                    )
                else:
                    target.kill()
            except Exception:
                target.kill()
        if target is _PROCESS:
            _PROCESS = None


def cancel() -> None:
    _stop_process()


def visible_lyrics(metadata: dict, timed: dict | None) -> str:
    written = str(metadata.get("lyrics") or "")
    if written.strip() or not timed or timed.get("source") != "transcription":
        return written
    return "\n".join(line["text"] for line in timed.get("lines", []) if line.get("text"))


def input_signature(metadata: dict) -> tuple:
    return (metadata.get("instrumental", False), str(metadata.get("lyrics") or "").strip(),
            metadata.get("lyrics_language") or "")


def translate_result(payload: dict, metadata: dict) -> None:
    translation = str(metadata.get("english_translation") or "")
    written = display_lines(str(metadata.get("lyrics") or ""))
    if written and payload.get("source") == "transcription" and written != [line["text"] for line in payload["lines"]]:
        translation = ""
    attach_translations(payload, translation)


def run(job: Any, song_dir: Path, metadata: dict[str, Any], audio: Path, vocals: Path | None = None) -> dict[str, Any]:
    runtime = status()
    if not runtime["ready"]:
        raise RuntimeError(runtime["detail"])
    if metadata.get("instrumental"):
        raise RuntimeError("Instrumentals do not need lyric extraction")
    with tempfile.TemporaryDirectory(prefix=".lyrics-", dir=song_dir) as work:
        sync_dir = Path(work)
        payload = _run_worker(job, metadata, audio, sync_dir, vocals)
        payload["timing_version"] = TIMING_VERSION
        with PUBLISH_LOCK:
            current = json.loads((song_dir / "song.json").read_text(encoding="utf-8"))
            if job.cancel.is_set() or input_signature(current) != input_signature(metadata):
                raise RuntimeError("Lyrics changed or extraction was cancelled. Re-sync to use the current text.")
            translate_result(payload, current)
            (sync_dir / "timed_lyrics.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
            target = result_path(song_dir).parent
            target.mkdir(exist_ok=True)
            for filename in ("timed_lyrics.lrc", "karaoke.ass", "timed_lyrics.json"):
                (sync_dir / filename).replace(target / filename)
        return {"folder": song_dir.name, "timed_lyrics": payload, "line_count": len(payload["lines"])}


def _run_worker(job: Any, metadata: dict, audio: Path, sync_dir: Path, vocals: Path | None) -> dict:
    global _PROCESS
    lyrics = str(metadata.get("lyrics") or "").strip()
    lyrics_file = sync_dir / "lyrics.txt"
    lyrics_file.write_text(lyrics, encoding="utf-8")
    language = str(metadata.get("lyrics_language") or "en").strip().lower() or "en"
    command = [
        str(RUNTIME_PYTHON), str(WORKER),
        "--audio", str(audio),
        "--lyrics-file", str(lyrics_file),
        "--output-dir", str(sync_dir),
        "--title", str(metadata.get("title") or "Untitled Song"),
        "--language", language,
        "--device", "auto",
        "--model-name", str(MODEL_ROOT / "large-v3-turbo") if (MODEL_ROOT / "large-v3-turbo" / "model.bin").is_file() else "large-v3-turbo",
    ]
    if not display_lines(lyrics):
        command.append("--extract")
    if vocals is not None:
        command.extend(["--vocals-file", str(vocals)])
    elif WORKER_PYTHON.is_file() and (STEMS_ROOT / CHECKPOINTS["htdemucs"][0]).is_file() and (STEMS_ROOT / "htdemucs.yaml").is_file():
        command.append("--use-vocals-stem")
    environment = os.environ.copy()
    environment.update({
        "HF_HOME": str(MODEL_ROOT / "huggingface"),
        "TORCH_HOME": str(MODEL_ROOT / "torch"),
        "HF_HUB_DISABLE_SYMLINKS_WARNING": "1",
        "PYTHONIOENCODING": "utf-8",
    })
    MODEL_ROOT.mkdir(parents=True, exist_ok=True)
    process = subprocess.Popen(
        command, cwd=str(ROOT), env=environment,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace", bufsize=1,
        creationflags=_NO_WINDOW,
    )
    with _LOCK:
        _PROCESS = process
    result_event: dict[str, Any] | None = None
    tail: list[str] = []
    phase_progress = {"stems": 0.10, "transcribe": 0.22, "align": 0.55, "map": 0.84, "write": 0.95}
    try:
        assert process.stdout is not None
        for raw in process.stdout:
            if job.cancel.is_set():
                _stop_process(process)
                raise RuntimeError("cancelled")
            line = raw.strip()
            if not line:
                continue
            tail.append(line)
            tail = tail[-40:]
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if event.get("event") == "progress":
                phase = str(event.get("phase") or "align")
                job.phase = str(event.get("message") or "Synchronizing lyrics")
                job.progress = phase_progress.get(phase, max(0.08, job.progress))
                job.emit()
            elif event.get("event") == "result":
                result_event = event
        return_code = process.wait(timeout=30)
        if job.cancel.is_set():
            raise RuntimeError("cancelled")
        if return_code != 0 or result_event is None:
            raise RuntimeError(tail[-1] if tail else "Lyric synchronization failed")

        return json.loads((sync_dir / "timed_lyrics.json").read_text(encoding="utf-8"))
    finally:
        with _LOCK:
            if process is _PROCESS:
                _PROCESS = None
        if process.poll() is None:
            _stop_process(process)
