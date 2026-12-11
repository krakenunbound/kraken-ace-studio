from __future__ import annotations

import json
import math
import struct
import sys
from fastapi import HTTPException
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

PYTHON_ROOT = Path(__file__).resolve().parents[1]
if str(PYTHON_ROOT) not in sys.path:
    sys.path.insert(0, str(PYTHON_ROOT))

import main
import lyrics_sync
import stable_sfx
import stable_sfx_worker


class StudioTest(TestCase):
    def test_stems_use_manifest_set_for_playback_and_mix(self) -> None:
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temp:
            song = Path(temp).resolve() / "demo"
            legacy = song / "stems" / "htdemucs"
            current = legacy.parent / ("set-" + "3" * 32)
            legacy.mkdir(parents=True)
            current.mkdir()
            (legacy / "vocals.wav").write_bytes(b"legacy")
            for name in ("guitar.wav", "piano.wav", "vocals.wav"):
                (current / name).write_bytes(b"current")
            metadata = {"stems": ["vocals.wav"]}
            manifest = song / "song.json"
            with patch.object(main, "LIBRARY_ROOT", Path(temp)):
                manifest.write_text(json.dumps(metadata))
                self.assertEqual(main.stem_file("demo", "vocals.wav").path, legacy / "vocals.wav")
                metadata.update(stems=["vocals.wav", "piano.wav", "guitar.wav"], stems_folder=current.name)
                manifest.write_text(json.dumps(metadata))
                self.assertEqual(main.stem_file("demo", "vocals.wav").path, current / "vocals.wav")
                request = main.StudioBounceRequest(variant="instrumental", tracks=[
                    main.StudioTrackState(name=name) for name in metadata["stems"]])
                self.assertEqual([path for path, _ in main._studio_sources(song, metadata, request)],
                                 [current / "piano.wav", current / "guitar.wav"])
                metadata.update(stems_folder="../elsewhere")
                with self.assertRaises(HTTPException):
                    main._studio_sources(song, metadata, request)

    def test_stable_sfx_worker_forces_prompt_encoder_to_local_folder(self) -> None:
        config = {"model": {"conditioning": {"configs": [{"type": "t5gemma", "config": {"repo_id": "remote/model", "subfolder": "remote-folder"}}]}}}
        localized = stable_sfx_worker.localize_model_config(config, Path("C:/local/sfx"))
        conditioner = localized["model"]["conditioning"]["configs"][0]["config"]
        self.assertNotIn("repo_id", conditioner)
        self.assertNotIn("subfolder", conditioner)
        self.assertEqual(str(Path("C:/local/sfx/t5gemma-b-b-ul2")), conditioner["model_path"])

    def test_stable_sfx_status_requires_model_config_weight_and_private_runtime(self) -> None:
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temp:
            root = Path(temp); runtime = root / "stable_audio_3"; text_encoder = root / "t5gemma-b-b-ul2"
            with patch.object(stable_sfx, "MODEL_ROOT", root), patch.object(stable_sfx, "MODEL_FILE", root / "model.safetensors"), patch.object(stable_sfx, "MODEL_CONFIG", root / "model_config.json"), patch.object(stable_sfx, "TEXT_ENCODER_ROOT", text_encoder), patch.object(stable_sfx, "RUNTIME_PYTHON", root / "python.exe"), patch.object(stable_sfx, "RUNTIME_PACKAGE", runtime):
                self.assertFalse(stable_sfx.status()["ready"])
                (root / "model.safetensors").write_bytes(b"weights")
                (root / "model_config.json").write_text("{}", encoding="utf-8")
                text_encoder.mkdir()
                for name in stable_sfx.TEXT_ENCODER_FILES:
                    (text_encoder / name).write_bytes(b"local")
                (root / "python.exe").write_bytes(b"python")
                runtime.mkdir()
                ready = stable_sfx.status()
        self.assertTrue(ready["ready"])
        self.assertEqual("CPU", ready["processor"])

    def test_studio_sound_generation_queues_a_local_job_with_random_seed(self) -> None:
        from jobs import Job
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temp:
            root = Path(temp); song = root / "song-one"; song.mkdir()
            (song / "song.json").write_text("{}", encoding="utf-8")
            captured = {}
            def submit(kind, params, fn):
                captured.update({"kind": kind, "params": params, "fn": fn})
                return Job("sound-job", kind, params)
            request = main.SoundEffectRequest(prompt="A brass doorbell chime", duration=3)
            with patch.object(main, "LIBRARY_ROOT", root), patch.object(main.stable_sfx, "status", return_value={"ready": True}), patch.object(main.manager, "submit", side_effect=submit):
                result = main.generate_studio_sound("song-one", request)
        self.assertEqual("stable_sfx", captured["kind"])
        self.assertIsInstance(captured["params"]["seed"], int)
        self.assertEqual("sound-job", result["job"]["id"])

    def test_effect_library_is_separate_and_can_copy_an_effect_into_studio(self) -> None:
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temp:
            root = Path(temp); effects = root / "effects"; song = root / "song-one"
            effect = effects / "doorbell-1"; effect.mkdir(parents=True); song.mkdir()
            (effect / "effect.wav").write_bytes(b"RIFF" + b"audio" * 300)
            (effect / "effect.json").write_text(json.dumps({"id": "doorbell-1", "name": "Doorbell", "prompt": "A two-tone doorbell", "negative_prompt": "music", "duration": 2.0, "seed": 42, "created_at": "2026-08-14 12:00:00"}), encoding="utf-8")
            (song / "song.json").write_text("{}", encoding="utf-8")
            with patch.object(stable_sfx, "EFFECTS_ROOT", effects):
                listed = stable_sfx.list_effects()
                imported = stable_sfx.add_to_song("doorbell-1", song)
            metadata = json.loads((song / "song.json").read_text(encoding="utf-8"))
        self.assertEqual(["doorbell-1"], [item["id"] for item in listed])
        self.assertIn("doorbell", imported["file"])
        self.assertEqual("doorbell-1", metadata["studio_imports"][0]["effect_id"])

    def test_top_level_effect_generation_queues_without_a_song(self) -> None:
        from jobs import Job
        captured = {}
        def submit(kind, params, fn):
            captured.update({"kind": kind, "params": params, "fn": fn})
            return Job("effect-job", kind, params)
        request = main.SoundEffectRequest(prompt="A close thunder crack", duration=4)
        with patch.object(main.stable_sfx, "status", return_value={"ready": True}), patch.object(main.manager, "submit", side_effect=submit):
            result = main.generate_effect(request)
        self.assertEqual("stable_sfx", captured["kind"])
        self.assertEqual("effect-job", result["job"]["id"])
        self.assertIsInstance(captured["params"]["seed"], int)

    def test_queued_sfx_job_is_logged_as_a_sound_effect(self) -> None:
        import jobs as jobs_mod
        with self.assertLogs("music3.jobs", level="INFO") as captured:
            job = jobs_mod.manager.submit("stable_sfx", {"prompt": "boots"}, lambda active: {"ok": True})
        self.assertTrue(any("Queued sound effect job" in line and job.id[:8] in line for line in captured.output))
        self.assertFalse(any(f"Queued ACE-Step job {job.id[:8]}" in line for line in captured.output))

    def test_song_menu_uses_nested_download_formats_without_placeholder_actions(self) -> None:
        source = (PYTHON_ROOT.parent / "src" / "App.tsx").read_text(encoding="utf-8")
        self.assertIn("song-download-menu", source)
        self.assertIn("Download WAV", source)
        self.assertIn("Download MP3", source)
        self.assertIn("Download FLAC", source)
        self.assertNotIn("Video Studio will be copied from KAS next", source)
        self.assertNotIn("Playlists are not connected yet", source)
        self.assertIn("song-check", source)
        self.assertIn("bulk-bar", source)

    def test_studio_playhead_keeps_the_animation_loop_alive_after_the_song_ends(self) -> None:
        source = (PYTHON_ROOT.parent / "src" / "SongStudio.tsx").read_text(encoding="utf-8")
        follow = source.split("const follow = () => {", 1)[1]
        follow = follow.split("useEffect(() => { animation.current = requestAnimationFrame(follow)", 1)[0]
        first_raf = follow.find("requestAnimationFrame(follow)")
        end_guard = follow.find("timelineTime >= contentEnd")
        self.assertGreater(first_raf, -1)
        self.assertGreater(end_guard, -1)
        self.assertLess(first_raf, end_guard, "follow() must schedule the next frame before the song-end return")
        self.assertIn("clockRef.current.running && timelineTime >= contentEnd", follow)
        arm = source.split("const armClock = ", 1)[1].split("const togglePlayback", 1)[0]
        self.assertIn("requestAnimationFrame(follow)", arm)

    def test_translation_lines_ignore_section_tags_and_follow_sung_lines(self) -> None:
        payload = {
            "lines": [
                {"text": "Kom heim", "start": 1.0, "end": 2.0, "words": []},
                {"text": "yfir stein", "start": 2.2, "end": 3.1, "words": []},
            ]
        }
        translated = lyrics_sync.attach_translations(
            payload,
            "[Chorus]\nCome home\n\nover stone",
        )
        self.assertEqual("Come home", translated["lines"][0]["translation"])
        self.assertEqual("over stone", translated["lines"][1]["translation"])
        self.assertEqual(2, translated["translation_line_count"])

    def test_flash_preserves_numbered_sections_unicode_and_performance_directions(self) -> None:
        lyrics = "[Verse 1 — whispered]\nVið hliðit kom\n\n[Chorus]\nKom heim"
        prepared = main.prepare_generation_params(main.GenerateRequest(
            description="A bowed lyre and whispered alto.", lyrics=lyrics,
        ).model_dump())
        self.assertEqual(lyrics, prepared["rendered_lyrics"])
        self.assertEqual("A bowed lyre and whispered alto.", prepared["generation_description"])

    def test_flash_uses_empty_lyrics_for_instrumentals_and_omits_auto_duration(self) -> None:
        for lyrics, instrumental in [("", True), ("[Instrumental]", None), ("words", True)]:
            with self.subTest(lyrics=lyrics):
                prepared = main.prepare_generation_params(main.GenerateRequest(
                    description="Soft piano", lyrics=lyrics, instrumental=instrumental,
                    voice_slots={"female": "some-profile"},
                ).model_dump())
                payload = main.flash_engine.session_payload(prepared)
                self.assertEqual("", payload["lyrics"])
                self.assertEqual("Soft piano", payload["caption"])
                self.assertNotIn("duration", payload)
                self.assertNotIn("seed", payload)
                self.assertTrue(prepared["instrumental"])
                self.assertEqual([], prepared["voice_snapshots"])

    def test_vocal_mode_cannot_silently_queue_an_instrumental(self) -> None:
        from fastapi.testclient import TestClient
        client = TestClient(main.app)
        payload = {"description": "Dark techno about making music at home.",
                   "instrumental": False, "voice_slots": {"female": "voice-smoky-mezzo"}}
        with patch.object(main.manager, "submit") as submit:
            for lyrics in ["", "  ", "[Verse]\n[Chorus]"]:
                response = client.post("/api/generate", json={**payload, "lyrics": lyrics})
                self.assertEqual(422, response.status_code)
                self.assertIn("words to sing", response.json()["detail"])
            submit.assert_not_called()

    def test_score_and_manual_controls_reach_the_flash_session(self) -> None:
        score = "X:1\nM:3/4\nK:Fm\nCDEF|"
        prepared = main.prepare_generation_params(main.GenerateRequest(
            description="Waltz", auto_duration=False, duration=600, score=score, abc=False,
            bpm=99.5, timesignature=3, keyscale="F minor", seed=17,
        ).model_dump())
        self.assertEqual(
            {"caption":"Waltz", "lyrics":"", "abc":True, "streaming":True, "duration":600,
             "score":score, "bpm":99.5, "timesignature":3, "keyscale":"F minor", "seed":17},
            main.flash_engine.session_payload(prepared),
        )

    def test_cancel_only_marks_the_selected_flash_job(self) -> None:
        from jobs import Job
        job = Job("one", "flash", {})
        other = Job("two", "flash", {})
        job.status = "running"
        with patch.dict(main.manager.jobs, {job.id:job, other.id:other}), patch.object(main.flash_engine, "unload") as unload:
            main.cancel(job.id)
            self.assertTrue(job.cancel.is_set())
            self.assertFalse(other.cancel.is_set())
            unload.assert_not_called()

    def test_audio_export_creates_mp3_and_flac(self) -> None:
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temp:
            song = Path(temp)
            (song / "song.wav").write_bytes(b"wav")
            commands = []
            def fake_run(command, **_kwargs):
                commands.append(command)
                Path(command[-1]).write_bytes(b"encoded")
                return type("Result", (), {"returncode": 0, "stderr": ""})()
            with patch.object(main, "ffmpeg_path", return_value="ffmpeg"), patch.object(main.subprocess, "run", side_effect=fake_run):
                (song / "cover.png").write_bytes(b"cover")
                (song / "song.json").write_text(json.dumps({"title": "My Song", "artist": "The Artist", "album": "The Album", "genre": "Dark Folk", "year": "2026", "track_number": "2/10", "description": "A local song", "cover": "cover.png"}), encoding="utf-8")
                for fmt in ("mp3", "flac"):
                    result = main.export_audio(song, fmt)
                    self.assertEqual(f"My Song.{fmt}", result["filename"])
            mp3 = commands[0]
            self.assertIn("-q:a", mp3)
            self.assertEqual("0", mp3[mp3.index("-q:a") + 1])
            self.assertIn("artist=The Artist", mp3)
            self.assertIn("album=The Album", mp3)
            self.assertIn("genre=Dark Folk", mp3)
            self.assertIn("date=2026", mp3)
            self.assertIn("track=2/10", mp3)
            self.assertIn("attached_pic", mp3)

    def test_uploaded_cover_is_normalized_and_saved_for_future_exports(self) -> None:
        from fastapi.testclient import TestClient
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temp:
            root = Path(temp); song = root / "song-one"; song.mkdir()
            (song / "song.json").write_text(json.dumps({"id": "one", "title": "Song", "cover": None}), encoding="utf-8")
            def fake_run(command, **_kwargs):
                Path(command[-1]).write_bytes(b"normalized-cover")
                return type("Result", (), {"returncode": 0, "stderr": ""})()
            with patch.object(main, "LIBRARY_ROOT", root), patch.object(main, "ffmpeg_path", return_value="ffmpeg"), patch.object(main.subprocess, "run", side_effect=fake_run):
                response = TestClient(main.app).post("/api/library/song-one/cover/upload?filename=my-art.jpg", content=b"image-bytes", headers={"Content-Type": "image/jpeg"})
            saved = json.loads((song / "song.json").read_text(encoding="utf-8"))
        self.assertEqual(200, response.status_code)
        self.assertEqual("cover.png", saved["cover"])
        self.assertIn("?v=", response.json()["cover_url"])

    def test_studio_session_is_saved_with_the_song(self) -> None:
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temp:
            root = Path(temp); song = root / "song-one"; song.mkdir()
            (song / "song.json").write_text(json.dumps({"title": "Studio Song"}), encoding="utf-8")
            request = main.StudioSessionRequest(tracks=[main.StudioTrackState(name="vocals.wav", gain=.8, muted=False, solo=True)])
            with patch.object(main, "LIBRARY_ROOT", root):
                result = main.save_studio_session("song-one", request)
            saved = json.loads((song / "song.json").read_text(encoding="utf-8"))
        self.assertTrue(result["saved"])
        self.assertEqual(.8, saved["studio"]["tracks"][0]["gain"])
        self.assertTrue(saved["studio"]["tracks"][0]["solo"])

    def test_studio_bounce_uses_only_audible_stem_lanes(self) -> None:
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temp:
            root = Path(temp); song = root / "song-one"; stems = song / "stems" / "htdemucs"; stems.mkdir(parents=True)
            for name in ("vocals.wav", "drums.wav", "bass.wav", "other.wav"):
                (stems / name).write_bytes(b"wav")
            (song / "song.json").write_text(json.dumps({"title": "Studio Song", "stems": ["vocals.wav", "drums.wav", "bass.wav", "other.wav"]}), encoding="utf-8")
            request = main.StudioBounceRequest(variant="custom", tracks=[
                main.StudioTrackState(name="vocals.wav", gain=.9, muted=True),
                main.StudioTrackState(name="drums.wav", gain=.7),
                main.StudioTrackState(name="bass.wav", gain=.85),
                main.StudioTrackState(name="other.wav", gain=1.0, muted=True),
            ])
            commands = []
            def fake_run(command, **_kwargs):
                commands.append(command); Path(command[-1]).write_bytes(b"mix")
                return type("Result", (), {"returncode": 0, "stderr": ""})()
            with patch.object(main, "LIBRARY_ROOT", root), patch.object(main, "ffmpeg_path", return_value="ffmpeg"), patch.object(main.subprocess, "run", side_effect=fake_run):
                result = main.bounce_studio_mix("song-one", request)
            saved = json.loads((song / "song.json").read_text(encoding="utf-8"))
        command = commands[0]
        input_paths = {Path(value).resolve() for value in command if isinstance(value, str) and value.endswith(".wav")}
        self.assertIn((stems / "drums.wav").resolve(), input_paths)
        self.assertIn((stems / "bass.wav").resolve(), input_paths)
        self.assertNotIn((stems / "vocals.wav").resolve(), input_paths)
        self.assertIn("custom", result["filename"])
        self.assertEqual("custom", saved["studio_mixes"][0]["variant"])

    def test_studio_import_keeps_source_and_prepares_editable_wav(self) -> None:
        from fastapi.testclient import TestClient
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temp:
            root = Path(temp); song = root / "song-one"; song.mkdir()
            (song / "song.json").write_text(json.dumps({"title": "Studio Song"}), encoding="utf-8")

            def fake_run(command, **_kwargs):
                Path(command[-1]).write_bytes(b"RIFF prepared")
                return type("Result", (), {"returncode": 0, "stderr": ""})()

            with patch.object(main, "LIBRARY_ROOT", root), patch.object(main, "ffmpeg_path", return_value="ffmpeg"), patch.object(main.subprocess, "run", side_effect=fake_run):
                response = TestClient(main.app).post("/api/library/song-one/studio/import?filename=Doorbell.mp3", content=b"pretend audio", headers={"Content-Type": "audio/mpeg"})

            saved = json.loads((song / "song.json").read_text(encoding="utf-8"))
            entry = saved["studio_imports"][0]
            prepared = song / "studio" / "tracks" / entry["file"]
            original = song / "studio" / "imports" / entry["original"]
        self.assertEqual(200, response.status_code)
        self.assertEqual("Doorbell", response.json()["name"])
        self.assertTrue(prepared.name.endswith("_doorbell.wav"))
        self.assertTrue(original.name.endswith("_doorbell.mp3"))

    def test_studio_bounce_honors_track_edits_and_selected_range(self) -> None:
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temp:
            root = Path(temp); song = root / "song-one"; tracks = song / "studio" / "tracks"; tracks.mkdir(parents=True)
            imported = tracks / "doorbell.wav"; imported.write_bytes(b"wav")
            (song / "song.json").write_text(json.dumps({"title": "Studio Song", "studio_imports": [{"file": imported.name, "name": "Doorbell"}]}), encoding="utf-8")
            request = main.StudioBounceRequest(
                variant="custom",
                selection=main.StudioRange(start=10, end=20),
                tracks=[main.StudioTrackState(name=imported.name, gain=.75, offset=2.5, trim_start=3.0, trim_end=12.5, fade_in=1.25, fade_out=2.0, cuts=[main.StudioRange(start=7, end=8)])],
            )
            commands = []

            def fake_run(command, **_kwargs):
                commands.append(command); Path(command[-1]).write_bytes(b"mix")
                return type("Result", (), {"returncode": 0, "stderr": ""})()

            with patch.object(main, "LIBRARY_ROOT", root), patch.object(main, "ffmpeg_path", return_value="ffmpeg"), patch.object(main.subprocess, "run", side_effect=fake_run):
                main.bounce_studio_mix("song-one", request)
        graph = commands[0][commands[0].index("-filter_complex") + 1]
        self.assertIn("volume=0.75000", graph)
        self.assertIn("between(t,4.50000,5.50000)", graph)
        self.assertIn("afade=t=in:st=0.50000:d=1.25000", graph)
        self.assertIn("afade=t=out:st=8.00000:d=2.00000", graph)
        self.assertIn("adelay=2500:all=1", graph)
        self.assertIn("atrim=start=10.00000:end=20.00000", graph)

    def test_legacy_session_migrates_offset_trim_and_cuts_into_clips(self) -> None:
        track = main.StudioTrackState(name="vocals.wav", offset=3, trim_start=3, trim_end=13, fade_in=1, fade_out=2, cuts=[main.StudioRange(start=7, end=8)])
        clips = main.resolve_studio_clips(track)
        self.assertEqual(2, len(clips))
        self.assertEqual(3.0, clips[0].start)
        self.assertEqual(0.0, clips[0].source_in)
        self.assertAlmostEqual(4.0, clips[0].source_out)
        self.assertEqual(8.0, clips[1].start)
        self.assertAlmostEqual(5.0, clips[1].source_in)

    def test_studio_bounce_places_split_clips_and_does_not_pad_the_workspace(self) -> None:
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temp:
            root = Path(temp); song = root / "song-one"; tracks = song / "studio" / "tracks"; tracks.mkdir(parents=True)
            imported = tracks / "count.wav"; imported.write_bytes(b"wav")
            (song / "song.json").write_text(json.dumps({"title": "Studio Song", "audio": "song.wav", "studio_imports": [{"file": imported.name, "name": "Count"}]}), encoding="utf-8")
            (song / "song.wav").write_bytes(b"song")
            request = main.StudioBounceRequest(tracks=[
                main.StudioTrackState(name="song.wav", use_clips=True, clips=[main.StudioClip(id="song-a", start=3, source_in=0, source_out=60, fade_in=0.5, fade_out=0)]),
                main.StudioTrackState(name=imported.name, use_clips=True, clips=[main.StudioClip(id="count-a", start=0, source_in=0, source_out=3)]),
            ])
            commands = []

            def fake_run(command, **_kwargs):
                commands.append(command); Path(command[-1]).write_bytes(b"mix")
                return type("Result", (), {"returncode": 0, "stderr": ""})()

            with patch.object(main, "LIBRARY_ROOT", root), patch.object(main, "ffmpeg_path", return_value="ffmpeg"), patch.object(main.subprocess, "run", side_effect=fake_run):
                main.bounce_studio_mix("song-one", request)
        graph = commands[0][commands[0].index("-filter_complex") + 1]
        self.assertIn("atrim=start=0.00000:end=60.00000", graph)
        self.assertIn("adelay=3000:all=1", graph)
        self.assertIn("afade=t=in:st=0:d=0.50000:curve=qsin", graph)
        self.assertIn("atrim=start=0.00000:end=3.00000", graph)
        self.assertNotIn("apad", graph)

    def test_custom_mix_can_combine_original_song_with_imported_audio(self) -> None:
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temp:
            root = Path(temp); song = root / "song-one"; imported_root = song / "studio" / "tracks"; imported_root.mkdir(parents=True)
            original = song / "song.wav"; imported = imported_root / "car.wav"
            original.write_bytes(b"song"); imported.write_bytes(b"effect")
            (song / "song.json").write_text(json.dumps({"title": "Studio Song", "audio": "song.wav", "studio_imports": [{"file": "car.wav", "name": "Car"}]}), encoding="utf-8")
            request = main.StudioBounceRequest(tracks=[main.StudioTrackState(name="song.wav"), main.StudioTrackState(name="car.wav", offset=8)])
            command = []

            def fake_run(args, **_kwargs):
                command.extend(args); Path(args[-1]).write_bytes(b"mix")
                return type("Result", (), {"returncode": 0, "stderr": ""})()

            with patch.object(main, "LIBRARY_ROOT", root), patch.object(main, "ffmpeg_path", return_value="ffmpeg"), patch.object(main.subprocess, "run", side_effect=fake_run):
                main.bounce_studio_mix("song-one", request)
        inputs = [Path(command[index + 1]).name for index, value in enumerate(command[:-1]) if value == "-i"]
        self.assertEqual(["song.wav", "car.wav"], inputs)

    def test_original_reference_is_never_doubled_after_stems_exist(self) -> None:
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temp:
            root = Path(temp); song = root / "song-one"; stems = song / "stems" / "htdemucs"; stems.mkdir(parents=True)
            (song / "song.wav").write_bytes(b"song"); (stems / "vocals.wav").write_bytes(b"stem")
            (song / "song.json").write_text(json.dumps({"title": "Studio Song", "audio": "song.wav", "stems": ["vocals.wav"]}), encoding="utf-8")
            request = main.StudioBounceRequest(tracks=[main.StudioTrackState(name="song.wav"), main.StudioTrackState(name="vocals.wav")])
            command = []

            def fake_run(args, **_kwargs):
                command.extend(args); Path(args[-1]).write_bytes(b"mix")
                return type("Result", (), {"returncode": 0, "stderr": ""})()

            with patch.object(main, "LIBRARY_ROOT", root), patch.object(main, "ffmpeg_path", return_value="ffmpeg"), patch.object(main.subprocess, "run", side_effect=fake_run):
                main.bounce_studio_mix("song-one", request)
        inputs = [Path(command[index + 1]).name for index, value in enumerate(command[:-1]) if value == "-i"]
        self.assertEqual(["vocals.wav"], inputs)

    def test_real_ffmpeg_bounce_accepts_every_region_effect(self) -> None:
        if not main.ffmpeg_path(): self.skipTest("FFmpeg is not installed")
        import wave
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temp:
            root = Path(temp); song = root / "song-one"; stems = song / "stems" / "htdemucs"; stems.mkdir(parents=True)
            source = stems / "vocals.wav"
            with wave.open(str(source), "wb") as handle:
                handle.setnchannels(2); handle.setsampwidth(2); handle.setframerate(44100)
                frames = bytearray()
                for index in range(44100 * 2):
                    value = int(math.sin(index * 2 * math.pi * 440 / 44100) * 6000)
                    frames.extend(struct.pack("<hh", value, value))
                handle.writeframes(frames)
            (song / "song.json").write_text(json.dumps({"title": "Effects", "stems": ["vocals.wav"]}), encoding="utf-8")
            effects = [main.StudioEffectRegion(id=f"fx-{kind}", kind=kind, amount=.5, start=.2, end=1.2) for kind in ("gain_up", "gain_down", "clarity", "auto_level", "echo", "reverb", "compressor", "normalize", "auto_pan", "low_pass", "high_pass", "telephone", "saturation", "tremolo", "stereo_widen", "limiter")]
            request = main.StudioBounceRequest(tracks=[main.StudioTrackState(name="vocals.wav", effects=effects)])
            with patch.object(main, "LIBRARY_ROOT", root):
                result = main.bounce_studio_mix("song-one", request)
            output = next((song / "mixes").glob("*.wav"))
            with wave.open(str(output), "rb") as handle:
                frame_count = handle.getnframes(); channels = handle.getnchannels()
        self.assertGreater(frame_count, 44100)
        self.assertEqual(2, channels)
        self.assertIn("custom", result["filename"])

    def test_region_effect_keeps_number_and_user_selected_fades(self) -> None:
        effect = main.StudioEffectRegion(
            id="echo-3", kind="echo", amount=.6, instance=3,
            start=2, end=6, fade_in=.75, fade_out=0,
        )
        saved = effect.model_dump()
        self.assertEqual(3, saved["instance"])
        self.assertEqual(.75, saved["fade_in"])
        self.assertEqual(0, saved["fade_out"])
        envelope = main._effect_envelope(2, 6, effect.fade_in, effect.fade_out)
        self.assertIn("clip((t-2.00000)/0.75000", envelope)
        self.assertNotIn("6.00000-t)/", envelope)

    def test_region_effect_can_have_no_automatic_fades(self) -> None:
        self.assertEqual("between(t,1.00000,4.00000)", main._effect_envelope(1, 4, 0, 0))

    def test_removing_imported_track_cleans_only_the_studios_local_copies(self) -> None:
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temp:
            root = Path(temp); song = root / "song-one"; imported_root = song / "studio" / "tracks"; source_root = song / "studio" / "imports"
            imported_root.mkdir(parents=True); source_root.mkdir(parents=True)
            (imported_root / "doorbell.wav").write_bytes(b"prepared"); (source_root / "doorbell.mp3").write_bytes(b"copy")
            (song / "song.json").write_text(json.dumps({"title": "Studio Song", "studio_imports": [{"file": "doorbell.wav", "name": "Doorbell", "original": "doorbell.mp3"}]}), encoding="utf-8")
            with patch.object(main, "LIBRARY_ROOT", root):
                result = main.remove_studio_track("song-one", "doorbell.wav")
            saved = json.loads((song / "song.json").read_text(encoding="utf-8"))
            prepared_exists = (imported_root / "doorbell.wav").exists(); copied_source_exists = (source_root / "doorbell.mp3").exists()
        self.assertTrue(result["removed"])
        self.assertFalse(prepared_exists)
        self.assertFalse(copied_source_exists)
        self.assertEqual([], saved["studio_imports"])

    def test_wav_inspection_uses_actual_duration_and_accepts_quiet_audio(self) -> None:
        import struct
        import wave
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temp:
            audible = Path(temp) / "audible.wav"
            silent = Path(temp) / "silent.wav"
            for path, value in ((audible, 1200), (silent, 0)):
                with wave.open(str(path), "wb") as handle:
                    handle.setnchannels(2); handle.setsampwidth(2); handle.setframerate(1000)
                    handle.writeframes(struct.pack("<h", value) * 2000)
            self.assertAlmostEqual(1.0, main.flash_engine.inspect_wav(audible)["duration"])
            self.assertAlmostEqual(1.0, main.flash_engine.inspect_wav(silent)["duration"])

    def test_flash_combined_budget_is_checked_before_job_submission(self) -> None:
        from fastapi.testclient import TestClient
        with patch.object(main.manager, "submit") as submit:
            result = TestClient(main.app).post("/api/generate", json={"description":"🎻", "lyrics":"é" * 4096})
            self.assertEqual(422, result.status_code)
            self.assertIn("4,097", result.json()["detail"])
            submit.assert_not_called()
        prepared = main.prepare_generation_params(main.GenerateRequest(
            description="🎻", lyrics="é" * 4095).model_dump())
        self.assertEqual(4096, prepared["prompt_characters"])

    def test_long_brief_is_saved_and_preview_matches_flash_with_lyrics_and_cast(self):
        from fastapi.testclient import TestClient

        brief = "Kentucky bluegrass. " + "Mandolin chop and upright bass. " * 900 + "End with solo fiddle."
        lyrics = "[Verse]\n" + "Along the ridge we roam\n" * 35
        slots = {"female": "voice-clear-alto"}
        client = TestClient(main.app)
        preview = client.post("/api/voices/compile", json={"description": brief, "slots": slots, "lyrics": lyrics.strip()})
        self.assertEqual(200, preview.status_code)
        request = main.GenerateRequest(description=brief, lyrics=lyrics, voice_slots=slots)
        prepared = main.prepare_generation_params(request.model_dump())
        payload = main.flash_engine.session_payload(prepared)
        self.assertEqual(brief, prepared["description"])
        self.assertEqual(lyrics.strip(), payload["lyrics"])
        self.assertEqual(preview.json()["description"], payload["caption"])
        for part in ("Kentucky bluegrass.", "End with solo fiddle.", "Female vocal:"):
            self.assertIn(part, payload["caption"])
        self.assertLessEqual(len(payload["lyrics"]) + len(payload["caption"]), 4096)
        instrumental = main.prepare_generation_params(request.model_dump() | {"instrumental": True})
        self.assertEqual("", instrumental["rendered_lyrics"])
        self.assertNotIn("Female vocal:", instrumental["generation_description"])

    def test_flash_preview_limits_frames_per_request(self) -> None:
        from jobs import Job
        job = Job("one", "flash", {}, audio_frames=48000 * 50)
        for start, end in [(-1, 1), (3, 3), (0, 33 * 48000), (job.audio_frames, job.audio_frames + 1)]:
            with self.subTest(start=start,end=end), self.assertRaises(ValueError):
                main.flash_engine.preview(job, start, end)

    def test_cover_prompt_uses_structured_description_fields(self) -> None:
        description = "Global Metadata\nBasic Attributes: Nordic ritual folk, 54 BPM.\nGlobal Emotional Progression: cold grief.\n\nVocal Details\nSinger A.\n\nArrangement\nSparse drum."
        prompt = main.cover_art.build_prompt("Kom Heim", description, "[Verse]\nKom heim")
        self.assertIn("Nordic ritual folk", prompt)
        self.assertIn("cold grief", prompt)
        self.assertNotIn(", Global Metadata,", prompt)
    def test_retired_browser_editor_is_not_mounted(self) -> None:
        self.assertFalse(hasattr(main, "EDITOR_DIR"))
        self.assertNotIn("/editor", {route.path for route in main.app.routes})

    def test_flash_status_separates_model_files_from_runtime(self) -> None:
        installation = {"components":{"cli":True, "runtime":False, "lm":True, "dit":True, "decoder":False},
                        "models":False, "ready":False, "size_bytes":123,
                        "cli":True, "runtime":False, "missing":["runtime", "decoder"]}
        model = main.flash_engine.model_status(installation)
        self.assertEqual(["decoder"], model["missing"])
        self.assertEqual((2,3), (model["present"], model["required"]))
        self.assertFalse(main.flash_engine.runtime_status(installation)["online"])

    def test_library_ignores_broken_manifests(self) -> None:
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temp:
            root = Path(temp)
            broken = root / "bad"
            broken.mkdir()
            (broken / "song.json").write_text("not json", encoding="utf-8")
            with patch.object(main, "LIBRARY_ROOT", root):
                self.assertEqual([], main.library())

    def test_startup_and_library_listing_preserve_existing_assets(self) -> None:
        from tempfile import TemporaryDirectory
        from fastapi.testclient import TestClient
        with TemporaryDirectory() as temp:
            root = Path(temp)
            legacy = root / "old-track"
            legacy.mkdir()
            manifest = legacy / "song.json"
            manifest.write_text('{"id":"old","title":"Previous song","sample_rate":44100}', encoding="utf-8")
            audio = legacy / "song.wav"
            audio.write_bytes(b"previous master")
            partial = root / "in-progress"
            partial.mkdir()
            (partial / "take.wav").write_bytes(b"user audio")
            with patch.object(main, "LIBRARY_ROOT", root), TestClient(main.app) as client:
                self.assertEqual("old", client.get("/api/library").json()["items"][0]["id"])
            self.assertEqual(b"previous master", audio.read_bytes())
            self.assertEqual(b"user audio", (partial / "take.wav").read_bytes())
            self.assertEqual({"id":"old","title":"Previous song","sample_rate":44100},
                             json.loads(manifest.read_text(encoding="utf-8")))

    def test_orphan_cleanup_removes_only_incomplete_folders(self) -> None:
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temp:
            root = Path(temp)
            incomplete = root / "incomplete"; incomplete.mkdir(); (incomplete / "song.wav").write_bytes(b"RIFF")
            complete = root / "complete"; complete.mkdir(); (complete / "song.json").write_text("{}", encoding="utf-8")
            with patch.object(main, "LIBRARY_ROOT", root):
                self.assertEqual(1, main.cleanup_orphan_library())
            self.assertFalse(incomplete.exists())
            self.assertTrue(complete.exists())

    def test_generate_names_wav_after_title(self) -> None:
        from jobs import Job
        from tempfile import TemporaryDirectory

        def fake_generate(job, request, output):
            output.write_bytes(b"RIFF")
            return {"duration": 12, "sample_rate": 44100}

        params = main.GenerateRequest(title="Kom Heim", description="A song").model_dump()
        params["seed"] = 1
        job = Job("abcdef123456", "music3", params)
        with TemporaryDirectory() as temp, patch.object(main, "LIBRARY_ROOT", Path(temp)), patch.object(main.flash_engine, "generate", side_effect=fake_generate), patch.object(main.cover_art, "available", return_value=False), patch.object(main, "queue_song_lyrics") as queue_lyrics:
            result = main.generate(job)
            folder = Path(result["folder"])
            self.assertEqual("Kom Heim.wav", result["audio"])
            self.assertTrue(result["audio_url"].endswith("/Kom%20Heim.wav"))
            self.assertTrue((folder / "Kom Heim.wav").is_file())
            self.assertFalse((folder / "song.wav").exists())
            self.assertEqual(folder, queue_lyrics.call_args.args[0])
            self.assertTrue(queue_lyrics.call_args.kwargs["automatic"])

    def test_failed_generation_removes_its_incomplete_folder(self) -> None:
        from jobs import Job
        from tempfile import TemporaryDirectory
        params = main.GenerateRequest(description="A song").model_dump()
        params["seed"] = 1
        job = Job("abcdef123456", "music3", params)
        with TemporaryDirectory() as temp, patch.object(main, "LIBRARY_ROOT", Path(temp)), patch.object(main.flash_engine, "generate", side_effect=RuntimeError("boom")):
            with self.assertRaisesRegex(RuntimeError, "boom"):
                main.generate(job)
            self.assertEqual([], list(Path(temp).iterdir()))

    def test_library_exposes_saved_wav(self) -> None:
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temp:
            root = Path(temp)
            folder = root / "song-one"
            folder.mkdir()
            (folder / "song.wav").write_bytes(b"RIFF")
            (folder / "song.json").write_text(json.dumps({"id": "one", "title": "One", "audio": "song.wav", "created_at": "2026"}), encoding="utf-8")
            with patch.object(main, "LIBRARY_ROOT", root):
                items = main.library()
            self.assertEqual("One", items[0]["title"])
            self.assertEqual("/api/library/song-one/song.wav", items[0]["audio_url"])
            self.assertEqual("song-one", items[0]["folder_name"])
            self.assertTrue((folder / "song.wav").is_file())
            self.assertFalse((folder / "One.wav").exists())

    def test_song_details_can_be_updated(self) -> None:
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temp:
            root = Path(temp)
            folder = root / "song-one"
            folder.mkdir()
            (folder / "song.wav").write_bytes(b"RIFF")
            (folder / "song.json").write_text(json.dumps({"id": "one", "title": "Old", "audio": "song.wav"}), encoding="utf-8")
            with patch.object(main, "LIBRARY_ROOT", root):
                result = main.update_song("song-one", main.SongUpdateRequest(title="New", artist="Kraken", album="Sea Songs", genre="Ritual folk", year="2026", track_number="3", description="Changed", lyrics="Words"))
            saved = json.loads((folder / "song.json").read_text(encoding="utf-8"))
            self.assertTrue(result["updated"])
            self.assertEqual("New", saved["title"])
            self.assertEqual("New.wav", saved["audio"])
            self.assertTrue((folder / "New.wav").is_file())
            self.assertFalse((folder / "song.wav").exists())
            self.assertEqual("Changed", saved["description"])
            self.assertEqual("Kraken", saved["artist"])
            self.assertEqual("Sea Songs", saved["album"])
            self.assertEqual("Ritual folk", saved["genre"])
            self.assertEqual("2026", saved["year"])
            self.assertEqual("3", saved["track_number"])

    def test_editing_translation_updates_timed_lines_without_resync(self) -> None:
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temp:
            root = Path(temp)
            folder = root / "song-one"
            sync = folder / "lyrics_sync"
            sync.mkdir(parents=True)
            (folder / "song.json").write_text(json.dumps({"id": "one", "title": "Old", "lyrics": "Kom heim", "audio": "song.wav"}), encoding="utf-8")
            (sync / "timed_lyrics.json").write_text(json.dumps({"lines": [{"text": "Kom heim", "start": 0, "end": 1, "words": []}]}), encoding="utf-8")
            request = main.SongUpdateRequest(title="Old", description="", lyrics="Kom heim", english_translation="Come home", lyrics_language="is")
            with patch.object(main, "LIBRARY_ROOT", root):
                main.update_song("song-one", request)
            timed = json.loads((sync / "timed_lyrics.json").read_text(encoding="utf-8"))
        self.assertEqual("Come home", timed["lines"][0]["translation"])

    def test_editing_lyrics_invalidates_stale_timing(self) -> None:
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temp:
            root = Path(temp)
            folder = root / "song-one"
            sync = folder / "lyrics_sync"
            sync.mkdir(parents=True)
            (folder / "song.json").write_text(json.dumps({"id": "one", "title": "Old", "lyrics": "old words", "lyrics_sync": {"status": "ready"}}), encoding="utf-8")
            (sync / "timed_lyrics.json").write_text(json.dumps({"lines": []}), encoding="utf-8")
            request = main.SongUpdateRequest(title="Old", description="", lyrics="new words", english_translation="", lyrics_language="en")
            with patch.object(main, "LIBRARY_ROOT", root):
                main.update_song("song-one", request)
            saved = json.loads((folder / "song.json").read_text(encoding="utf-8"))
        self.assertFalse(sync.exists())
        self.assertNotIn("lyrics_sync", saved)

    def test_song_folder_rejects_path_traversal(self) -> None:
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temp:
            with patch.object(main, "LIBRARY_ROOT", Path(temp)):
                with self.assertRaises(HTTPException):
                    main.resolve_song_folder("../outside")

    def test_delete_song_removes_only_selected_folder(self) -> None:
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temp:
            root = Path(temp)
            selected = root / "selected"
            untouched = root / "untouched"
            selected.mkdir(); untouched.mkdir()
            (selected / "song.wav").write_bytes(b"RIFF")
            with patch.object(main, "LIBRARY_ROOT", root):
                result = main.delete_song("selected")
            self.assertTrue(result["deleted"])
            self.assertFalse(selected.exists())
            self.assertTrue(untouched.exists())

    def test_delete_song_retries_a_temporarily_open_windows_file(self) -> None:
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temp:
            root = Path(temp)
            selected = root / "selected"
            selected.mkdir()
            real_rmtree = main.shutil.rmtree
            attempts = 0

            def briefly_locked(path):
                nonlocal attempts
                attempts += 1
                if attempts < 3:
                    raise PermissionError("file in use")
                return real_rmtree(path)

            with patch.object(main, "LIBRARY_ROOT", root), patch.object(main.shutil, "rmtree", side_effect=briefly_locked), patch.object(main.time, "sleep"):
                result = main.delete_song("selected")
            self.assertTrue(result["deleted"])
            self.assertEqual(3, attempts)

    def test_expected_windows_disconnect_is_not_a_job_failure(self) -> None:
        error = ConnectionResetError(10054, "remote host closed")
        error.winerror = 10054
        self.assertTrue(main.is_expected_windows_disconnect({
            "message": "Exception in callback _ProactorBasePipeTransport._call_connection_lost(None)",
            "exception": error,
        }))

    def test_download_filename_uses_saved_song_title(self) -> None:
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            (folder / "song.json").write_text(json.dumps({"title": "Kom Heim"}), encoding="utf-8")
            self.assertEqual("Kom Heim.wav", main.download_filename(folder, ".wav"))

    def test_log_poll_resets_when_sidecar_ids_restart(self) -> None:
        latest = [{"id": 3, "ts": 1, "level": "INFO", "logger": "test", "message": "new process"}]
        with patch.object(main.ring, "snapshot", return_value=latest):
            result = main.logs(limit=10, since_id=900)
        self.assertTrue(result["reset"])
        self.assertEqual(latest, result["items"])

    def test_playlist_persists_song_membership_and_removal(self) -> None:
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temp:
            root = Path(temp)
            library_root = root / "library"
            song_folder = library_root / "song-one"
            song_folder.mkdir(parents=True)
            (song_folder / "song.wav").write_bytes(b"RIFF")
            (song_folder / "song.json").write_text(
                json.dumps({"id": "one", "title": "One", "audio": "song.wav"}), encoding="utf-8"
            )
            playlists_file = root / "playlists.json"
            with patch.object(main, "LIBRARY_ROOT", library_root), patch.object(main, "PLAYLISTS_FILE", playlists_file):
                created = main.create_playlist(main.PlaylistCreateRequest(name="Road Songs"))["playlist"]
                main.add_song_to_playlist(created["id"], "one")
                self.assertEqual(["one"], main.load_playlists()[0]["song_ids"])
                main.remove_song_from_playlist(created["id"], "one")
                self.assertEqual([], main.load_playlists()[0]["song_ids"])
                main.delete_playlist(created["id"])
                self.assertEqual([], main.load_playlists())

    def test_workspace_is_exclusive_and_deleted_workspace_returns_songs_home(self) -> None:
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temp:
            root = Path(temp)
            library_root = root / "library"
            song_folder = library_root / "song-one"
            song_folder.mkdir(parents=True)
            (song_folder / "song.wav").write_bytes(b"RIFF")
            (song_folder / "song.json").write_text(
                json.dumps({"id": "one", "title": "One", "audio": "song.wav"}), encoding="utf-8"
            )
            workspaces_file = root / "workspaces.json"
            with patch.object(main, "LIBRARY_ROOT", library_root), patch.object(main, "WORKSPACES_FILE", workspaces_file):
                initial = main.load_workspaces()
                self.assertEqual(["one"], initial[0]["song_ids"])
                created = main.create_workspace(main.PlaylistCreateRequest(name="Album Two"))["workspace"]
                main.move_song_to_workspace(created["id"], "one")
                moved = main.load_workspaces()
                self.assertEqual([], main.find_workspace(moved, "my-workspace")["song_ids"])
                self.assertEqual(["one"], main.find_workspace(moved, created["id"])["song_ids"])
                main.delete_workspace(created["id"])
                remaining = main.load_workspaces()
                self.assertEqual(["one"], main.find_workspace(remaining, "my-workspace")["song_ids"])

    def test_my_workspace_cannot_be_deleted(self) -> None:
        with self.assertRaises(HTTPException) as context:
            main.delete_workspace("my-workspace")
        self.assertEqual(409, context.exception.status_code)

    def test_video_studio_assets_and_routes_are_local(self) -> None:
        route_paths = {route.path for route in main.app.routes}
        self.assertIn("/video-studio", route_paths)
        self.assertIn("/api/video/render", route_paths)
        script = (main.VIDEO_STUDIO_ROOT / "video_studio.js").read_text(encoding="utf-8")
        page = (main.VIDEO_STUDIO_ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn("/api/video/render", script)
        self.assertIn("/api/library/${encodeURIComponent(songId)}/lyrics-sync", script)
        self.assertIn("Local Cover Art", page)
        self.assertNotIn("ComfyUI Cover Art", page)
        self.assertNotIn("Style / Prompt", page)
        self.assertNotIn('id="track-summary"', page)
        self.assertIn('ctx.textAlign = "left"', script)
        self.assertIn('data-particle="warp"', page)
        self.assertIn("setParticleStyle", script)
        self.assertIn('id="center-image-off"', page)
        self.assertIn("state.centerImage", script)
        self.assertNotIn("particle.life -= 0.0022", script)
        self.assertNotIn("height - 80 - barHeight", script)
        self.assertIn("height * (portrait ? 0.18 : 0.32)", script)
        self.assertIn("lastStartedLyricIndex", script)
        self.assertNotRegex(script, r"if \(currentIndex < 0\) \{\s*return 0;")

    def test_generate_preflight_allows_tauri_webview(self) -> None:
        from fastapi.testclient import TestClient
        client = TestClient(main.app)
        response = client.options("/api/generate", headers={
            "Origin": "https://tauri.localhost",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
            "Access-Control-Request-Private-Network": "true",
        })
        self.assertIn(response.status_code, {200, 204})
        self.assertEqual(response.headers.get("access-control-allow-origin"), "https://tauri.localhost")
        self.assertEqual(response.headers.get("access-control-allow-private-network"), "true")

    def test_health_identifies_the_matching_desktop_protocol(self) -> None:
        payload = main.health()
        self.assertTrue(payload["ok"])
        self.assertEqual("ACE Studio", payload["service"])
        self.assertEqual(3, payload["protocol"])

    def test_minimax_songs_are_treated_as_legacy(self) -> None:
        self.assertTrue(main.is_legacy_minimax_song({"sample_rate": 44100, "cfg": 1.5, "steps": 30}))
        self.assertFalse(main.is_legacy_minimax_song({"engine": "ace-step-1.5", "sample_rate": 48000, "cfg": 7}))
        self.assertFalse(main.is_legacy_minimax_song({"sample_rate": 48000, "cfg": 7, "steps": 50}))

    def test_migrate_moves_minimax_songs_out_of_the_ace_library(self) -> None:
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temp:
            root = Path(temp)
            library = root / "library"
            archive = root / "library-minimax"
            old = library / "old-minimax"
            new = library / "new-ace"
            old.mkdir(parents=True)
            new.mkdir(parents=True)
            (old / "song.json").write_text(json.dumps({"id": "old1", "sample_rate": 44100, "cfg": 1.5, "title": "Old"}), encoding="utf-8")
            (new / "song.json").write_text(json.dumps({"id": "new1", "engine": "ace-step-1.5", "sample_rate": 48000, "cfg": 7, "title": "New"}), encoding="utf-8")
            with patch.object(main, "LIBRARY_ROOT", library), patch.object(main, "LEGACY_LIBRARY_ROOT", archive):
                moved = main.migrate_minimax_library()
            self.assertEqual(1, moved)
            self.assertFalse((old / "song.json").is_file())
            self.assertTrue((archive / "old-minimax" / "song.json").is_file())
            self.assertTrue((new / "song.json").is_file())

    def test_desktop_retires_stale_sidecar_before_starting_its_own(self) -> None:
        source = (PYTHON_ROOT.parent / "src-tauri" / "src" / "lib.rs").read_text(encoding="utf-8")
        setup = source[source.index("if owns_sidecar {"):source.index("thread::spawn(move ||", source.index("if owns_sidecar {"))]
        self.assertIn("terminate_existing_sidecars();", setup)
        self.assertIn("wait_for_port_free", setup)
        self.assertIn("start_owned_sidecar", setup)
        self.assertNotIn("if already_listening()", setup)
        self.assertIn("payload.get(\"protocol\")", source)

    def test_desktop_watchdog_never_uses_http_timeout_to_restart_a_live_generation(self) -> None:
        source = (PYTHON_ROOT.parent / "src-tauri" / "src" / "lib.rs").read_text(encoding="utf-8")
        watchdog = source[source.index("thread::spawn(move ||", source.index("if owns_sidecar {")):source.index("            Ok(())", source.index("thread::spawn(move ||", source.index("if owns_sidecar {")))]
        self.assertIn("child.try_wait()", watchdog)
        self.assertIn("if child_running { continue; }", watchdog)
        self.assertNotIn("if sidecar_healthy()", watchdog)
        self.assertIn("start_owned_sidecar", watchdog)

    def test_video_studio_exposes_saved_timed_lyrics(self) -> None:
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temp:
            root = Path(temp)
            folder = root / "song-one"
            sync = folder / "lyrics_sync"
            sync.mkdir(parents=True)
            (folder / "song.json").write_text(json.dumps({"id": "one", "title": "One"}), encoding="utf-8")
            payload = {"language": "en", "lines": [{"index": 1, "text": "Sing", "start": 0.2, "end": 1.0, "words": []}]}
            (sync / "timed_lyrics.json").write_text(json.dumps(payload), encoding="utf-8")
            with patch.object(main, "LIBRARY_ROOT", root):
                loaded = main.get_timed_lyrics("song-one")
        self.assertEqual("Sing", loaded["lines"][0]["text"])
