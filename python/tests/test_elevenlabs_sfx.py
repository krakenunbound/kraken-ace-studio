import asyncio
import io
import json
import sys
import tempfile
import threading
import wave
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import httpx
from httpx import AsyncClient
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ai_vault
import elevenlabs_sfx
import main
import stable_sfx
from jobs import Job


class ElevenLabsEffectsTests(TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.effects = self.root / "effects"
        self.enterContext(patch.object(stable_sfx, "EFFECTS_ROOT", self.effects))
        self.vault = self.enterContext(patch.object(ai_vault, "require_enabled",
                                                  return_value={"key": "test-only", "provider": "elevenlabs"}))
        self.params = {"provider": "elevenlabs", "name": "Chimes", "prompt": "Three wind chimes",
                       "duration": 0.5, "loop": True}

    def use_transport(self, handler):
        client = AsyncClient(transport=httpx.MockTransport(handler))
        self.enterContext(patch.object(elevenlabs_sfx.httpx, "AsyncClient", return_value=client))

    def test_library_round_trip_with_stereo_wav(self):
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wav:
            wav.setparams((2, 2, 32000, 0, "NONE", "not compressed"))
            wav.writeframes(b"\x01\x00\xff\xff" * 16000)
        requests = []

        def serve(request):
            requests.append(request)
            return httpx.Response(200, content=buf.getvalue())

        self.use_transport(serve)
        queued = Job("job-one", "elevenlabs_sfx", self.params)
        with patch.object(main.manager, "submit", return_value=queued) as submit:
            main.generate_effect(main.SoundEffectRequest(**self.params))
        kind, params, generate = submit.call_args.args
        self.assertEqual(kind, queued.kind)
        self.assertEqual(self.params, params)
        result = generate(queued)
        self.assertEqual(self.vault.call_count, 2)
        self.assertEqual(len(requests), 1)
        req = requests[0]
        self.assertEqual(req.url.path, "/v1/sound-generation")
        self.assertEqual(req.url.params["output_format"], "wav_32000")
        self.assertEqual(req.headers["xi-api-key"], "test-only")
        self.assertEqual(json.loads(req.content), {"model_id": elevenlabs_sfx.MODEL, "text": self.params["prompt"],
                                                 "loop": True, "duration_seconds": 0.5})
        self.assertEqual(result, stable_sfx.list_effects()[0])
        audio, metadata = stable_sfx.get_effect(result["id"])
        self.assertEqual(audio.read_bytes(), buf.getvalue())
        self.assertEqual(metadata["duration"], 0.5)
        self.assertNotIn("test-only", str(metadata))
        song = self.root / "song"
        song.mkdir()
        (song / "song.json").write_text("{}")
        track = stable_sfx.add_to_song(result["id"], song)
        self.assertEqual((track["provider"], track["source"], track["seed"], track["loop"]),
                         ("elevenlabs", elevenlabs_sfx.MODEL, None, True))

    def test_disabled_or_invalid_cloud_request_never_queues(self):
        with patch.object(main.manager, "submit") as submit:
            for override in ({"duration": 31}, {"seed": 10}, {"negative_prompt": "wind"}):
                with self.subTest(override=override), self.assertRaises(HTTPException) as error:
                    main.generate_effect(main.SoundEffectRequest(**(self.params | override)))
                self.assertEqual(error.exception.status_code, 422)
            self.vault.side_effect = PermissionError("disabled")
            with self.assertRaises(HTTPException) as error:
                main.generate_effect(main.SoundEffectRequest(**self.params))
            self.assertEqual(error.exception.status_code, 409)
            submit.assert_not_called()
        with patch.object(elevenlabs_sfx.httpx, "AsyncClient") as client, self.assertRaises(PermissionError):
            elevenlabs_sfx.generate(Job("job", "elevenlabs_sfx", self.params))
        client.assert_not_called()
        self.assertEqual(stable_sfx.list_effects(), [])

    def test_streamed_wav_header_sizes_are_finalized_and_fixed_length_truncation_is_rejected(self):
        audio = self.root / "stream.wav"
        with wave.open(str(audio), "wb") as wav:
            wav.setparams((1, 2, 32000, 0, "NONE", "not compressed"))
            wav.writeframes(b"\x01\x00" * 16000)
        complete = audio.read_bytes()
        streamed = bytearray(complete)
        streamed[4:8] = streamed[40:44] = b"\xff" * 4
        audio.write_bytes(streamed)
        self.assertEqual(elevenlabs_sfx._duration(audio), 0.5)
        self.assertEqual(audio.read_bytes(), complete)
        audio.write_bytes(complete[:-2])
        with self.assertRaisesRegex(RuntimeError, "incomplete WAV"):
            elevenlabs_sfx._duration(audio)

    def test_invalid_wav_and_provider_errors_do_not_leave_library_files(self):
        for status, content, error in ((200, b"broken wav", "WAV"), (401, b"test-only", "HTTP 401")):
            with self.subTest(status=status):
                self.use_transport(lambda request: httpx.Response(status, content=content))
                with self.assertRaisesRegex(RuntimeError, error) as caught:
                    elevenlabs_sfx.generate(Job("job", "elevenlabs_sfx", self.params))
                self.assertNotIn("test-only", str(caught.exception))
                self.assertEqual(list(self.effects.iterdir()), [])

    def test_cancel_while_waiting_for_headers(self):
        sent = threading.Event()
        async def serve(request):
            sent.set()
            await asyncio.sleep(10)
            raise AssertionError("Request was not interrupted")

        self.use_transport(serve)
        job = Job("job-cancel", "elevenlabs_sfx", self.params)
        failures = []
        def run():
            try:
                elevenlabs_sfx.generate(job)
            except RuntimeError as error:
                failures.append(str(error))

        worker = threading.Thread(target=run)
        worker.start()
        try:
            self.assertTrue(sent.wait(2))
        finally:
            job.cancel.set()
            elevenlabs_sfx.cancel(job)
            worker.join(2)
        self.assertFalse(worker.is_alive())
        self.assertEqual(failures, ["Sound effect cancelled"])
        self.assertEqual(list(self.effects.iterdir()), [])
