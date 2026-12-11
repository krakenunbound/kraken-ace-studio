"""Generate one ElevenLabs SFX v3 effect and publish its WAV in Studio's Effects library."""
from __future__ import annotations

import asyncio
import shutil
import struct
import time
import wave
from pathlib import Path

import httpx

import ai_vault
import stable_sfx
from jobs import Job

MODEL = "eleven_text_to_sound_v3"
ENDPOINT = "https://api.elevenlabs.io/v1/sound-generation"


def cancel(job: Job) -> None:
    interrupt = job.client
    if interrupt:
        try:
            interrupt()
        except RuntimeError:
            # The worker can finish and close its event loop between lookup and cancellation.
            pass


def _provider_error(status: int) -> RuntimeError:
    detail = {
        400: "Check the description and effect settings.",
        401: "Check the saved API key, its permissions, and your ElevenLabs credit balance.",
        402: "Check your ElevenLabs credit balance.",
        403: "Check that your key has Sound Generation permission and your plan permits this format.",
        422: "Check the description and effect settings.",
        429: "The ElevenLabs request or concurrency limit was reached.",
    }.get(status, "Check the ElevenLabs service status.")
    return RuntimeError(f"ElevenLabs returned HTTP {status}. {detail}")


async def _download(job: Job, prompt: str, target: Path) -> None:
    loop = asyncio.get_running_loop()
    task = asyncio.current_task()
    job.client = lambda: loop.call_soon_threadsafe(task.cancel)
    try:
        if job.cancel.is_set():
            raise RuntimeError("Sound effect cancelled")
        key = ai_vault.require_enabled("sound_effects")["key"]
        if not key.isascii() or not key.isprintable():
            raise RuntimeError("The saved ElevenLabs API key contains invalid characters.")
        body = {"model_id": MODEL, "text": prompt, "duration_seconds": job.params["duration"],
                "loop": job.params["loop"]}
        job.phase, job.progress = "Generating with ElevenLabs", 0.15
        job.emit()
        async with httpx.AsyncClient(timeout=httpx.Timeout(120, connect=15)) as client:
            async with client.stream("POST", ENDPOINT, params={"output_format": "wav_32000"},
                                     headers={"xi-api-key": key}, json=body) as response:
                if response.status_code != 200:
                    raise _provider_error(response.status_code)
                job.phase, job.progress = "Downloading effect audio", 0.8
                job.emit()
                with target.open("wb") as output:
                    async for chunk in response.aiter_bytes():
                        if job.cancel.is_set():
                            raise RuntimeError("Sound effect cancelled")
                        output.write(chunk)
    except asyncio.CancelledError:
        raise RuntimeError("Sound effect cancelled") from None
    except httpx.RequestError:
        raise RuntimeError("The connection to ElevenLabs failed. Check your connection and ElevenLabs usage before retrying.") from None
    finally:
        job.client = None


def _finalize_stream_lengths(target: Path) -> None:
    # Encoders writing WAV to an unseekable HTTP stream can leave the RIFF and
    # final data sizes unspecified. Fill only those placeholders after EOF.
    size = target.stat().st_size
    with target.open("r+b") as file:
        header = file.read(12)
        if header[:4] != b"RIFF" or header[8:12] != b"WAVE":
            return
        riff_size = int.from_bytes(header[4:8], "little")
        if riff_size not in (0, 0xffffffff):
            return
        file.seek(4)
        file.write(struct.pack("<I", size - 8))
        offset = 12
        while offset + 8 <= size:
            file.seek(offset)
            name, length = struct.unpack("<4sI", file.read(8))
            if name == b"data":
                if length in (0, 0xffffffff):
                    file.seek(offset + 4)
                    file.write(struct.pack("<I", size - offset - 8))
                break
            offset += 8 + length + (length % 2)


def _duration(target: Path) -> float:
    try:
        _finalize_stream_lengths(target)
        with wave.open(str(target), "rb") as audio:
            frames, rate = audio.getnframes(), audio.getframerate()
            if not frames or not rate:
                raise ValueError()
            audio.setpos(frames - 1)
            if len(audio.readframes(1)) != audio.getnchannels() * audio.getsampwidth():
                raise ValueError()
            return frames / rate
    except (wave.Error, EOFError, ValueError):
        raise RuntimeError("ElevenLabs returned invalid or incomplete WAV audio.") from None


def generate(job: Job) -> dict:
    prompt = job.params["prompt"].strip()
    name = job.params["name"].strip() or prompt[:48]
    effect_dir = stable_sfx.EFFECTS_ROOT / f"{time.strftime('%Y%m%d-%H%M%S')}-elevenlabs-{job.id[:12]}"
    effect_dir.mkdir(parents=True, exist_ok=False)
    try:
        target = effect_dir / "effect.wav"
        asyncio.run(_download(job, prompt, target))
        duration = _duration(target)
        if job.cancel.is_set():
            raise RuntimeError("Sound effect cancelled")
        return stable_sfx.save_effect(effect_dir, {
            "id": effect_dir.name, "name": name, "provider": "elevenlabs", "source": MODEL,
            "prompt": prompt, "duration": duration, "requested_duration": job.params["duration"],
            "loop": job.params["loop"], "seed": None, "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        })
    except Exception:
        shutil.rmtree(effect_dir, ignore_errors=True)
        raise
