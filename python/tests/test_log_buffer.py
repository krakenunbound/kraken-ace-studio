import logging
from pathlib import Path
import sys
import unittest

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from log_buffer import RingHandler


class GenerationLogTests(unittest.TestCase):
    def test_successful_polls_do_not_evict_milestones_or_failures(self):
        ring = RingHandler(capacity=4)
        logger = logging.getLogger("httpx")
        self.addCleanup(logger.setLevel, logger.level)
        logger.setLevel(logging.INFO)
        logger.addHandler(ring)
        self.addCleanup(logger.removeHandler, ring)

        def reply(request):
            return httpx.Response(503 if request.url.path == "/failed" else 200)

        with httpx.Client(transport=httpx.MockTransport(reply), base_url="http://localhost") as client:
            client.post("/api/sessions")
            client.get("/failed")
            logger.warning("Connection lost")
            ring.handle(logging.LogRecord("studio", logging.INFO, "", 0, "Song saved", (), None))
            for _ in range(20):
                client.get("/api/startup")
                client.get("/api/sessions/test/events?since=42")

        messages = [row["message"] for row in ring.snapshot()]
        self.assertEqual(len(messages), 4)
        self.assertIn("POST", messages[0])
        self.assertIn("503", messages[1])
        self.assertEqual(messages[2:], ["Connection lost", "Song saved"])
