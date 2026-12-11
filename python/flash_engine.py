"""Run the official ACE Music v1 Flash service as a Studio-owned child process."""
from __future__ import annotations

import json
import logging
import math
import os
import subprocess
import threading
import time
import wave
from collections import deque
from pathlib import Path
from urllib.parse import quote

import httpx

from config import LOGS_ROOT, OUTPUTS_ROOT
from flash_runtime import FLASH_CLI, FLASH_MODELS, flash_env, flash_model_status

log = logging.getLogger("ace.flash")
SONG_ENGINE = "ace-music-v1-flash"
SESSION_ROOT = OUTPUTS_ROOT / "flash-sessions"
SERVICE_LOG = LOGS_ROOT / "flash-service.log"
_LOCK = threading.Lock()
_process: subprocess.Popen | None = None
_address: str | None = None
_http = httpx.Client(trust_env=False)
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
# The v1 Flash LM emits 25 semantic tokens per second of stereo output.
MUSIC_TOKENS_PER_SECOND = 25


def model_status(installation: dict | None = None) -> dict:
    install = installation if installation is not None else flash_model_status()
    components = [
        {"kind": name, "present": bool(ok)}
        for name, ok in install["components"].items() if name not in {"cli", "runtime"}
    ]
    missing = [item["kind"] for item in components if not item["present"]]
    return {
        "root": str(FLASH_MODELS), "exists": FLASH_MODELS.is_dir(), "ready": bool(install["models"]),
        "missing": missing, "present": len(components) - len(missing), "required": len(components),
        "size_bytes": install["size_bytes"], "components": components,
        "source": "https://huggingface.co/ACE-Music/ACE-Music-V1-Flash",
    }


def runtime_status(installation: dict | None = None) -> dict:
    install = installation if installation is not None else flash_model_status()
    online = bool(install["ready"])
    return {
        "online": online, "ready": bool(install["cli"] and install["runtime"]),
        "standalone": True, "worker_loaded": _address is not None and _alive(),
        "url": _address or "Local Flash service", "engine": str(FLASH_CLI),
        "detail": "ACE Music v1 Flash installed" if online else
                  "Run Setup ACE Music Flash.bat. Missing: " + ", ".join(install["missing"]),
    }


def _alive() -> bool:
    return _process is not None and _process.poll() is None


def _response_error(response: httpx.Response) -> str:
    try:
        data = response.json()
        return str(data.get("error") or data.get("detail") or response.text)
    except (AttributeError, ValueError):
        return response.text[:2000] or str(response.status_code)


def _json(address: str, path: str, body: dict | None = None, timeout: float = 15) -> dict:
    response = _http.request("GET" if body is None else "POST", address + path, json=body, timeout=timeout)
    if response.is_error:
        raise RuntimeError(f"Flash {path.split('?')[0]}: {_response_error(response)}")
    return response.json()


def _log_tail() -> str:
    try:
        with SERVICE_LOG.open("rb") as handle:
            handle.seek(max(0, os.fstat(handle.fileno()).st_size - 1500))
            return handle.read().decode("utf-8", errors="replace").strip()
    except OSError:
        return ""


def _start(job) -> str:
    global _process, _address
    with _LOCK:
        if _alive() and _address:
            return _address
        if job.cancel.is_set():
            raise RuntimeError("Cancelled")
        env = flash_env()
        env["HF_HUB_OFFLINE"] = "1"
        # The CLI announces its bound port here. Keep discovery private to this app.
        config_dir = SESSION_ROOT / "config"
        # Flash writes this measured time after warm-up. Read the previous run
        # before starting the service, which can replace the metrics file.
        prior_warmup = None
        try:
            metrics = json.loads((SESSION_ROOT / "versions" / "warmup-metrics.json").read_text(encoding="utf-8"))
            if metrics.get("readiness") == "ready":
                prior_warmup = _positive_number(metrics.get("seconds"))
        except (OSError, ValueError, AttributeError):
            pass
        env["XDG_CONFIG_HOME"] = str(config_dir)
        state_file = config_dir / "acemusic" / "service.json"
        LOGS_ROOT.mkdir(parents=True, exist_ok=True)
        command = [str(FLASH_CLI), "serve", "--port", "0", "--models", str(FLASH_MODELS),
                   "--out", str(SESSION_ROOT)]
        with SERVICE_LOG.open("ab") as output:
            _process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=output,
                                        stderr=subprocess.STDOUT, env=env, creationflags=_NO_WINDOW)
        process = _process
        _address = None

    job.phase = "Loading Flash language model, DiT and audio decoder"
    job.emit()
    deadline = time.monotonic() + 600
    try:
        while not job.cancel.is_set():
            if process.poll() is not None:
                raise RuntimeError(f"Flash exited during startup ({process.returncode}). {_log_tail()}")
            if time.monotonic() > deadline:
                raise RuntimeError(f"Flash did not finish loading within ten minutes. See {SERVICE_LOG}")
            try:
                state = json.loads(state_file.read_text(encoding="utf-8"))
                if state["pid"] == process.pid:
                    address = f"http://127.0.0.1:{int(state['port'])}"
                    startup = _json(address, "/api/startup", timeout=2)
                    if startup["readiness"] == "ready":
                        job.eta_seconds = None
                        _address = address
                        return address
                    if startup["readiness"] == "failed":
                        raise RuntimeError(f"Flash could not load its models: {startup}. {_log_tail()}")
                    loading = [model["name"] for model in startup.get("models", []) if model["status"] == "loading"]
                    warming = [name for name, state in startup.get("warmup", {}).items() if state["status"] == "warming"]
                    phase = ("Loading " + ", ".join(loading)) if loading else (
                        "Warming up " + (", ".join(warming) or "Flash on this GPU")
                    )
                    elapsed = startup.get("seconds", startup.get("warmup_seconds"))
                    if prior_warmup and isinstance(elapsed, (float, int)) and elapsed >= 0:
                        job.eta_seconds = prior_warmup - elapsed
                        prior_warmup = None
                    if phase != job.phase:
                        job.phase = phase
                        job.emit()
            except (OSError, ValueError, KeyError, httpx.TransportError):
                pass  # The process announces itself before its HTTP listener is ready.
            job.cancel.wait(.75)
        raise RuntimeError("Cancelled")
    except BaseException:
        unload()
        raise


def unload() -> dict:
    global _process, _address
    with _LOCK:
        process, address = _process, _address
        _process = _address = None
        if process is None or process.poll() is not None:
            return {"cleared": True, "had_worker": False}
        if address:
            try:
                _json(address, "/api/shutdown", {}, timeout=3)
                process.wait(timeout=10)
            except (httpx.HTTPError, RuntimeError, subprocess.TimeoutExpired):
                pass
        if process.poll() is None:
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"],
                               capture_output=True, creationflags=_NO_WINDOW)
            else:
                process.terminate()
            process.wait(timeout=10)
        return {"cleared": True, "had_worker": True}


def session_payload(request: dict) -> dict:
    payload = {
        "caption": request["generation_description"],
        "lyrics": request["rendered_lyrics"],
        "abc": bool(request.get("abc", True) or request.get("score")),
        "streaming": True,
    }
    if not request.get("auto_duration", True):
        payload["duration"] = request["duration"]
    for key in ("seed", "bpm", "keyscale", "timesignature", "score"):
        if request.get(key) not in (None, ""):
            payload[key] = request[key]
    return payload


def inspect_wav(path: Path) -> dict:
    with wave.open(str(path), "rb") as audio:
        rate, frames = audio.getframerate(), audio.getnframes()
        if rate <= 0 or frames <= 0 or audio.getnchannels() != 2:
            raise RuntimeError("Flash returned an empty or non-stereo WAV")
        # A partial transfer may leave a valid header and an incomplete final frame.
        audio.setpos(frames - 1)
        if len(audio.readframes(1)) != audio.getsampwidth() * audio.getnchannels():
            raise RuntimeError("Flash returned a truncated WAV")
    return {"sample_rate": rate, "duration": frames / rate}


def _positive_number(value) -> float | None:
    try:
        number = float(value)
    except (ValueError, TypeError):
        return None
    return number if math.isfinite(number) and number > 0 else None


def _follow(job, address: str, path: str, options: dict) -> dict:
    seen = 0
    plan = {}
    score = options.get("score", "")
    duration = _positive_number(options.get("duration"))
    last_error = ""
    # Service timestamps survive batched event delivery and exclude time spent
    # loading models or writing the score. Use recent complete audio chunks.
    audio_samples = deque(maxlen=5)
    past_preview = False
    while not job.cancel.is_set():
        page = _json(address, f"{path}/events?since={seen}")
        events = page["events"]
        for event in events:
            seen = event["seq"]
            kind = event["event"]
            if kind == "metadata":
                plan = event.get("metadata") or {}
                condition = event.get("condition") or {}
                duration = _positive_number(condition.get("duration_seconds")) or duration
            elif kind in {"abc", "abc_final"}:
                score = event.get("text") or score
            elif kind == "lm_progress" and not job.audio_frames:
                stage = event.get("stage")
                tokens = event.get("tokens") or 0
                job.phase = {"plan": "Planning the song", "abc": "Writing the ABC score",
                             "music": "Composing the music"}.get(stage, "Generating")
                if tokens:
                    job.phase += f" · {tokens:,} tokens"
                seconds = _positive_number(event.get("seconds"))
                if stage == "music" and duration and tokens and seconds:
                    target = duration * MUSIC_TOKENS_PER_SECOND
                    job.set_eta((target - tokens) * seconds / tokens, valid_for=5)
            elif kind == "audio":
                frames = int(event["end"])
                if frames <= job.audio_frames:
                    continue
                job.audio_frames = frames
                seconds = job.audio_frames / 48000
                job.phase = f"Rendering music · {seconds:.1f}s ready"
                job.eta_seconds = None
                if duration:
                    job.progress = .07 + .80 * min(1, seconds / duration)
                    if seconds > duration:
                        job.phase = f"Rendering beyond planned length · {seconds:.1f}s ready"
                    elapsed = _positive_number(event.get("elapsed"))
                    if elapsed is not None:
                        # The first decoder window can release a short preview
                        # and the rest of the same batch almost simultaneously.
                        if audio_samples and not past_preview:
                            if elapsed - audio_samples[0][0] < 3:
                                audio_samples.clear()
                            past_preview = True
                        audio_samples.append((elapsed, seconds))
                        span = elapsed - audio_samples[0][0]
                        if span > 0 and (span >= 3 or len(audio_samples) >= 3):
                            rate = (seconds - audio_samples[0][1]) / span
                            interval = elapsed - audio_samples[-2][0]
                            job.set_eta((duration - seconds) / rate, valid_for=max(10, 3 * interval))
            elif kind == "error":
                last_error = event.get("message") or "Generation failed"
            elif kind == "warning":
                log.warning("Flash: %s", event.get("message"))
        if events:
            job.emit()
        if len(events) >= 256:
            continue  # Drain the remaining events, including score and terminal errors.
        status = page["status"]
        if status == "complete":
            return {"plan": plan, "generated_score": score}
        if status in {"failed", "paused", "stopped"}:
            raise RuntimeError(last_error or f"Flash session {status}")
        job.cancel.wait(.35)
    raise RuntimeError("Cancelled")


def generate(job, request: dict, output: Path) -> dict:
    address = _start(job)
    if job.cancel.is_set():
        raise RuntimeError("Cancelled")
    song = _json(address, "/api/sessions", session_payload(request))
    session_id = song["id"]
    path = "/api/sessions/" + quote(session_id, safe="")
    job.flash_session_id = session_id
    job.phase, job.progress = "Planning the song", .07
    job.emit()
    options = song["options"]
    try:
        result = _follow(job, address, path, options)
    except Exception:
        # This stops only this job's Flash session. A queued Studio job owns no session.
        try:
            _json(address, path + "/stop", {})
        except (httpx.HTTPError, RuntimeError):
            log.warning("Could not stop Flash session %s", session_id, exc_info=True)
            unload()
        raise
    job.phase, job.progress, job.eta_seconds = "Saving the 48 kHz stereo master", .89, None
    job.emit()
    with _http.stream("GET", address + path + "/wav", timeout=180) as response:
        if response.is_error:
            response.read()
            raise RuntimeError("Flash WAV export failed: " + _response_error(response))
        with output.open("wb") as handle:
            for chunk in response.iter_bytes(256 * 1024):
                if job.cancel.is_set():
                    raise RuntimeError("Cancelled")
                handle.write(chunk)
    return {**inspect_wav(output), **result, "flash_session_id": session_id,
            "seed": options["seed"], "flash_options": options}


def preview(job, start: int, end: int) -> bytes:
    if not 0 <= start < end <= job.audio_frames or end - start > 32 * 48000:
        raise ValueError("Preview range must be available and at most 32 seconds")
    address = _address
    if not address or not _alive() or not job.flash_session_id:
        raise RuntimeError("Flash preview is unavailable")
    path = f"/api/sessions/{quote(job.flash_session_id, safe='')}/pcm?start={start}&end={end}&mix=preview"
    response = _http.get(address + path, timeout=15)
    if response.is_error:
        raise RuntimeError(_response_error(response))
    return response.content
