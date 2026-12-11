from pathlib import Path
import sys
from unittest import TestCase
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import flash_engine
from jobs import Job


class FlashTimingTest(TestCase):
    def follow(self, events, options=None):
        job = Job("demo", "flash", {}, status="running")
        snapshots = []
        pages = [
            {"events": [{**e, "seq": i}], "status": "complete" if i == len(events) else "running"}
            for i, e in enumerate(events, start=1)
        ]
        job.emit = lambda: snapshots.append(job.snapshot())
        with patch.object(flash_engine, "_json", side_effect=pages), patch.object(job.cancel, "wait"):
            flash_engine._follow(job, "", "", options or {})
        return snapshots

    def test_score_activity_and_conditioned_duration_before_first_audio(self):
        plan, score, composition = self.follow([
            {"event": "metadata", "metadata": {"duration": 240}, "condition": {"duration_seconds": 120}},
            {"event": "lm_progress", "stage": "abc", "tokens": 3100, "seconds": 30},
            {"event": "lm_progress", "stage": "music", "tokens": 500, "seconds": 10},
        ])
        self.assertIsNone(plan["eta_seconds"])
        self.assertIn("3,100 tokens", score["phase"])
        self.assertIsNone(score["eta_seconds"])
        self.assertIn("500 tokens", composition["phase"])
        self.assertIsNone(composition["eta_seconds"])

    def test_audio_eta_uses_recent_event_time_and_expires_at_plan_overrun(self):
        snapshots = self.follow([
            {"event": "audio", "elapsed": 90, "end": 48000 * 5},
            {"event": "audio", "elapsed": 100, "end": 48000 * 25},
            {"event": "audio", "elapsed": 110, "end": 48000 * 45},
            {"event": "audio", "elapsed": 120, "end": 48000 * 65},
            {"event": "audio", "elapsed": 130, "end": 48000 * 85},
            {"event": "audio", "elapsed": 140, "end": 48000 * 105},
        ], {"duration": 100})
        self.assertIsNone(snapshots[0]["eta_seconds"])
        self.assertIsNone(snapshots[1]["eta_seconds"])
        self.assertIsNone(snapshots[2]["eta_seconds"])
        self.assertAlmostEqual(snapshots[3]["eta_seconds"], 17.5, delta=.1)
        self.assertAlmostEqual(snapshots[4]["eta_seconds"], 7.5, delta=.1)
        self.assertIsNone(snapshots[5]["eta_seconds"])
        self.assertIn("beyond planned length", snapshots[5]["phase"])

    def test_a_slow_chunk_and_a_fast_preview_do_not_dominate_the_forecast(self):
        chunks = [(40, 4), (40.2, 20), (90, 40), (100, 60), (110, 80), (120, 100)]
        snapshots = self.follow([
            {"event": "audio", "elapsed": elapsed, "end": audio * 48000}
            for elapsed, audio in chunks
        ], {"duration": 300})
        self.assertTrue(all(row["eta_seconds"] is None for row in snapshots[:4]))
        self.assertAlmostEqual(snapshots[4]["eta_seconds"], 110, delta=.1)
        self.assertAlmostEqual(snapshots[5]["eta_seconds"], 100, delta=.1)

    def test_audio_without_duration_still_reports_activity(self):
        result = self.follow([{"event": "audio", "elapsed": 90, "end": 48000 * 5}])[0]
        self.assertIn("5.0s ready", result["phase"])
        self.assertIsNone(result["eta_seconds"])

    def test_polled_eta_counts_down_and_disappears_on_stall_or_completion(self):
        job = Job("demo", "flash", {}, status="running")
        with patch("jobs.time.monotonic", return_value=100):
            job.set_eta(75, valid_for=20)
        with patch("jobs.time.monotonic", return_value=108):
            self.assertEqual(job.snapshot()["eta_seconds"], 67)
        with patch("jobs.time.monotonic", return_value=121):
            self.assertIsNone(job.snapshot()["eta_seconds"])
            job.eta_seconds = 5
            job.status = "succeeded"
            self.assertIsNone(job.snapshot()["eta_seconds"])
