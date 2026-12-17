import json
import tempfile
from pathlib import Path
import unittest

import numpy as np

from app import config
from app.live_whisper import UtteranceRecognizer
from scripts import whisper_latency as wl


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class SlowModel:
    """Pretends each decode costs `cost` seconds of wall time."""

    def __init__(self, clock, cost):
        self.clock, self.cost = clock, cost

    def transcribe(self, samples, check_speech=True):
        self.clock.now += self.cost
        return "go to slide four"


def speech(seconds=1.0):
    t = np.arange(int(seconds * config.SAMPLE_RATE)) / config.SAMPLE_RATE
    return (0.2 * np.sin(2 * np.pi * 300 * t)).astype(np.float32)


class ReplayTests(unittest.TestCase):
    def test_end_to_end_is_endpoint_wait_plus_decode(self):
        for endpoint in (450, 300):
            clock = FakeClock()
            recognizer = UtteranceRecognizer(SlowModel(clock, 0.17), partials=False, endpoint_ms=endpoint)
            result = wl.replay(recognizer, speech(), clock=clock, sleep=clock.sleep)
            self.assertEqual(result["text"], "go to slide four")
            self.assertGreaterEqual(result["end_to_end_ms"], endpoint + 170 - 1)
            self.assertLessEqual(result["end_to_end_ms"], endpoint + 170 + 30)
            self.assertIsNone(result["first_partial_ms"])

    def test_partials_appear_during_speech_and_slow_decodes_add_delay(self):
        clock = FakeClock()
        result = wl.replay(UtteranceRecognizer(SlowModel(clock, 0.17)), speech(1.5),
                           clock=clock, sleep=clock.sleep)
        self.assertGreater(result["partials"], 0)
        self.assertLess(result["first_partial_ms"], 1000)  # text shows while still speaking
        self.assertGreaterEqual(result["end_to_end_ms"], 450 + 170 - 1)

    def test_silent_clip_is_skipped(self):
        clock = FakeClock()
        recognizer = UtteranceRecognizer(SlowModel(clock, 0.1))
        self.assertIsNone(wl.replay(recognizer, np.zeros(16000, dtype=np.float32),
                                    clock=clock, sleep=clock.sleep))

    def test_log_summary_reads_release_logs(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        lines = [{"kind": "start"}, {"kind": "slide_action", "end_to_end_ms": 600, "processing_ms": 170},
                 {"kind": "slide_action", "end_to_end_ms": 700, "processing_ms": 180}]
        (folder / "release-1.jsonl").write_text("\n".join(json.dumps(x) for x in lines), encoding="utf-8")
        summary = wl.summarize_logs(folder)
        self.assertEqual(summary["slide_actions"], 2)
        self.assertEqual(summary["end_to_end"]["median_ms"], 650)


if __name__ == "__main__":
    unittest.main()
