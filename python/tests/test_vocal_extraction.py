import json
import sys
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lyrics_sync
import main
from jobs import Job


class VocalExtractionTests(TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder = root / "track"
        self.folder.mkdir()
        self.manifest = self.folder / "song.json"
        self.metadata = {"id": "track", "instrumental": False, "lyrics": "", "title": "Track"}
        self.manifest.write_text(json.dumps(self.metadata), encoding="utf-8")
        (self.folder / "song.wav").write_bytes(b"wav")
        self.enterContext(patch.object(main, "LIBRARY_ROOT", root))
        self.enterContext(patch.object(lyrics_sync, "status", return_value={"ready": True}))

    def test_legacy_timings_refresh_on_play_but_transcribed_text_remains_editable(self):
        cached = {"alignment_method": "whisperx-recognized-vocals", "source": "transcription",
                  "lines": [{"text": "Heard words", "start": 0.0, "end": 1.0}]}
        path = lyrics_sync.result_path(self.folder)
        path.parent.mkdir()
        path.write_text(json.dumps(cached))
        song = main.library()[0]
        self.assertEqual(song["lyrics"], "Heard words")
        self.assertIsNone(song["timed_lyrics"])
        with patch.object(main.manager, "list", return_value=[]), patch.object(main.manager, "submit") as submit:
            main.ensure_song_lyrics("track")
            submit.assert_called_once()
            cached["timing_version"] = lyrics_sync.TIMING_VERSION
            path.write_text(json.dumps(cached))
            self.assertIsNone(main.ensure_song_lyrics("track")["job"])
            submit.assert_called_once()

    def test_unmatched_written_lines_keep_their_own_translation(self):
        payload = {"source": "written", "lines": [{"index": 2, "text": "second"}]}
        lyrics_sync.attach_translations(payload, "one\ntwo")
        self.assertEqual("two", payload["lines"][0]["translation"])

    def test_auto_and_manual_coalesce_and_cached_silence_is_complete(self):
        job = Job("job", "lyrics_sync", {"folder": "track"})
        with patch.object(main.manager, "submit", return_value=job) as submit:
            with patch.object(main.manager, "list", return_value=[]):
                self.assertEqual(main.ensure_song_lyrics("track")["job"]["id"], "job")
            with patch.object(main.manager, "list", return_value=[job]):
                self.assertEqual(main.start_lyrics_synchronization("track")["job"]["id"], "job")
                self.assertEqual(main.ensure_song_lyrics("track")["job"]["id"], "job")
            path = lyrics_sync.result_path(self.folder)
            path.parent.mkdir()
            path.write_text(json.dumps({"source": "transcription", "lines": []}))
            self.assertIsNone(main.ensure_song_lyrics("track")["job"])
            self.assertEqual(submit.call_count, 1)

    def test_transcript_visible_and_editable_without_overwriting_authored_lyrics(self):
        payload = {"source": "transcription", "language": "en", "lines": [{"text": "Words I heard"}]}
        path = lyrics_sync.result_path(self.folder)
        path.parent.mkdir()
        path.write_text(json.dumps(payload))
        self.assertEqual(main.library()[0]["lyrics"], "Words I heard")
        main.update_song("track", main.SongUpdateRequest(title="Track", lyrics="Words I heard"))
        self.assertEqual(json.loads(self.manifest.read_text())["lyrics"], "")
        self.assertTrue(path.is_file())
        main.update_song("track", main.SongUpdateRequest(title="Track", lyrics="Words I wrote"))
        self.assertEqual(main.library()[0]["lyrics"], "Words I wrote")
        self.assertFalse(path.is_file())
        self.assertEqual(lyrics_sync.visible_lyrics({"lyrics": "Written score"}, payload), "Written score")

    def test_instrumental_never_submitted_and_stale_result_never_published(self):
        with patch.object(main.manager, "submit") as submit:
            self.assertIsNone(main.queue_song_lyrics(self.folder, {"instrumental": True}, automatic=True))
            submit.assert_not_called()
        job = Job("job", "lyrics_sync", {"automatic": True})
        def edit_during_worker(*args):
            self.manifest.write_text(json.dumps({**self.metadata, "lyrics": "Live edit"}))
            return {"lines": [], "source": "transcription"}
        with patch.object(lyrics_sync, "_run_worker", side_effect=edit_during_worker), self.assertRaisesRegex(RuntimeError, "Lyrics changed"):
            lyrics_sync.run(job, self.folder, self.metadata, self.folder / "song.wav")
        self.assertFalse(lyrics_sync.result_path(self.folder).exists())
        self.assertEqual(json.loads(self.manifest.read_text())["lyrics"], "Live edit")
