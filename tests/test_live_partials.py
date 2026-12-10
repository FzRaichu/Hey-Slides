import unittest

import numpy as np

from app import config
from app import live_whisper
from app.live_whisper import UtteranceRecognizer


class FakeModel:
    """Returns a word per 100 ms of audio so partials grow as speech grows."""

    words = ["go", "to", "slide", "four", "please", "now", "ok", "yes", "and", "then"]

    def __init__(self):
        self.calls = []

    def transcribe(self, samples, check_speech=True):
        self.calls.append(len(samples))
        count = max(1, len(samples) * 10 // config.SAMPLE_RATE)
        return " ".join(self.words[:count])


def block(loud):
    value = 3000 if loud else 0
    return np.full(config.AUDIO_BLOCK_SAMPLES, value, dtype="<i2").tobytes()


def run(recognizer, pattern):
    events = []
    for loud in pattern:
        event = recognizer.feed(block(loud))
        if event:
            events.append(event)
    return events


class LivePartialTests(unittest.TestCase):
    def test_partials_grow_while_speaking_and_final_follows_pause(self):
        model = FakeModel()
        # 1 s of speech (40 blocks of 25 ms), then 0.5 s of silence.
        events = run(UtteranceRecognizer(model), [True] * 40 + [False] * 20)
        partials = [e for e in events if e["kind"] == "partial"]
        finals = [e for e in events if e["kind"] == "final"]
        self.assertGreaterEqual(len(partials), 2, "partial text must appear before the pause")
        self.assertEqual(len(finals), 1)
        self.assertIs(events[-1], finals[0])
        heard = [e["audio_ms"] for e in partials]
        self.assertEqual(heard, sorted(heard))
        self.assertTrue(all(b - a >= live_whisper.PARTIAL_INTERVAL_MS for a, b in zip(heard, heard[1:])))
        self.assertGreaterEqual(heard[0], live_whisper.PARTIAL_MIN_MS)
        self.assertGreater(len(finals[0]["text"]), len(partials[0]["text"]))

    def test_no_partials_during_trailing_silence_or_when_disabled(self):
        model = FakeModel()
        recognizer = UtteranceRecognizer(model)
        events = run(recognizer, [True] * 20 + [False] * 17)
        last_partial = max(e["audio_ms"] for e in events if e["kind"] == "partial")
        self.assertLessEqual(last_partial, 20 * 25 + 6 * 25)  # never decoded the quiet tail
        off = run(UtteranceRecognizer(FakeModel(), partials=False), [True] * 40 + [False] * 20)
        self.assertEqual([e["kind"] for e in off], ["final"])

    def test_slow_model_gets_longer_partial_interval(self):
        model = FakeModel()
        recognizer = UtteranceRecognizer(model)
        clock = iter(np.arange(0, 1000, 0.6))  # every perf_counter step looks like 600 ms
        original = live_whisper.perf_counter
        live_whisper.perf_counter = lambda: next(clock)
        try:
            events = run(recognizer, [True] * 80)
        finally:
            live_whisper.perf_counter = original
        heard = [e["audio_ms"] for e in events if e["kind"] == "partial"]
        self.assertTrue(all(b - a >= 900 for a, b in zip(heard, heard[1:])), heard)

    def test_partials_skip_the_speech_check_but_finals_keep_it(self):
        class Recorder(FakeModel):
            def transcribe(self, samples, check_speech=True):
                self.calls.append(check_speech)
                return "" if check_speech else "go to"

        model = Recorder()
        events = run(UtteranceRecognizer(model), [True] * 30 + [False] * 20)
        self.assertIn(False, model.calls[:-1])
        self.assertIs(model.calls[-1], True)  # the final decode is still speech-checked
        final = events[-1]
        self.assertEqual((final["kind"], final["text"]), ("final", ""))
        self.assertTrue(final["changed"], "an empty final must still clear the shown partial")

    def test_state_resets_for_next_utterance(self):
        model = FakeModel()
        recognizer = UtteranceRecognizer(model)
        first = run(recognizer, [True] * 20 + [False] * 20)
        second = run(recognizer, [True] * 20 + [False] * 20)
        self.assertEqual([e["kind"] for e in first], [e["kind"] for e in second])


if __name__ == "__main__":
    unittest.main()
