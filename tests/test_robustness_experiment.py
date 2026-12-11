import csv
import random
import tempfile
from pathlib import Path
import unittest

import numpy as np

from scripts import robustness_experiment as rx


def tone(seconds=1.0, freq=440, amp=0.3):
    t = np.arange(int(seconds * rx.SAMPLE_RATE)) / rx.SAMPLE_RATE
    return (amp * np.sin(2 * np.pi * freq * t)).astype(np.float32)


class AudioConditionTests(unittest.TestCase):
    def test_mix_hits_requested_snr(self):
        speech = tone(amp=0.2)
        noise = np.random.default_rng(0).standard_normal(len(speech)).astype(np.float32)
        for snr in rx.SNRS:
            mixed, scaled = rx.mix_at_snr(speech, noise, snr)
            measured = 20 * np.log10(rx.rms(speech) / rx.rms(scaled))
            self.assertAlmostEqual(measured, snr, places=3)
            self.assertLessEqual(np.max(np.abs(mixed)), 0.98 + 1e-6)

    def test_speed_changes_length(self):
        clip = tone(1.0)
        self.assertEqual(len(rx.change_speed(clip, 1.1)), round(len(clip) / 1.1))
        self.assertEqual(len(rx.change_speed(clip, 0.9)), round(len(clip) / 0.9))

    def test_telephone_removes_out_of_band_energy(self):
        low, mid, high = tone(freq=100), tone(freq=1000), tone(freq=6000)
        self.assertLess(rx.rms(rx.telephone(low)), 0.05 * rx.rms(low))
        self.assertLess(rx.rms(rx.telephone(high)), 0.05 * rx.rms(high))
        self.assertGreater(rx.rms(rx.telephone(mid)), 0.8 * rx.rms(mid))

    def test_babble_has_requested_length(self):
        pool = [tone(0.5, f) for f in (200, 300, 400, 500)]
        self.assertEqual(len(rx.babble(pool, 24000, random.Random(1))), 24000)


class MakeAndScoreTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        rows = []
        for i, (split, text) in enumerate([("train", "next slide"), ("train", "previous slide"),
                                           ("train", "go to slide two"), ("test", "go to slide four")]):
            name = f"audio/c{i}.wav"
            rx.write_wav(self.root / name, tone(1.0, 300 + 100 * i))
            rows.append({"file": name, "speaker": "S" + split, "split": split, "transcript": text, "notes": "",
                         "review_status": "confirmed"})
        self.manifest = self.root / "metadata-final.csv"
        with self.manifest.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        extra = self.root / "noncommand"
        rx.write_wav(extra / "a.wav", tone(1.0))
        (extra / "a.txt").write_text("the next slide shows our results", encoding="utf-8")
        self.extra = extra

    def test_make_builds_every_condition_and_refuses_overwrite(self):
        out = self.root / "set"
        records = rx.make(self.manifest, out, noncommand_dir=self.extra)
        conditions = {r["condition"] for r in records}
        self.assertEqual(len(records), 11)  # 10 conditions x 1 test clip + 1 noncommand
        self.assertIn("phone-8k", conditions)
        self.assertTrue(all((out / r["file"]).is_file() for r in records))
        with self.assertRaises(FileExistsError):
            rx.make(self.manifest, out)

    def add_validation_clips(self):
        with self.manifest.open(encoding="utf-8", newline="") as stream:
            rows = list(csv.DictReader(stream))
        for i in range(3):
            name = f"audio/v{i}.wav"
            rx.write_wav(self.root / name, tone(1.0, 700 + 50 * i))
            rows.append({"file": name, "speaker": "Sval", "split": "validation", "transcript": "next slide", "notes": "",
                         "review_status": "confirmed"})
        with self.manifest.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)

    def test_make_nonspeech_builds_noise_only_false_action_set(self):
        self.add_validation_clips()
        room = self.root / "room.wav"
        rx.write_wav(room, 0.003 * np.random.default_rng(0).standard_normal(20 * rx.SAMPLE_RATE).astype(np.float32))
        out = self.root / "quiet"
        records = rx.make_nonspeech(self.manifest, room, out, per_condition=3)
        self.assertEqual(len(records), 12)
        self.assertEqual({r["condition"] for r in records},
                         {"room-only-x1", "room-only-x3", "white-only", "babble-only"})
        self.assertTrue(all(r["kind"] == "noncommand" and r["transcript"] == "" for r in records))
        self.assertTrue(all((out / r["file"]).is_file() for r in records))
        with self.assertRaises(FileExistsError):
            rx.make_nonspeech(self.manifest, room, out)

    def test_m3_manifest_adds_empty_transcript_clips_and_keeps_m2_copies(self):
        from scripts import finetune_augmented as fa

        room = self.root / "room.wav"
        rx.write_wav(room, 0.003 * np.random.default_rng(0).standard_normal(20 * rx.SAMPLE_RATE).astype(np.float32))
        plain = fa.build_augmented_manifest(self.manifest)
        m2_bytes = {p.name: p.read_bytes() for p in (self.root / "audio-aug").glob("*.wav")}
        with_noise = fa.build_augmented_manifest(self.manifest, nonspeech_wav=room, nonspeech_per_kind=2)
        self.assertNotEqual(plain, with_noise)
        self.assertEqual(m2_bytes, {p.name: p.read_bytes() for p in (self.root / "audio-aug").glob("*.wav")})
        with with_noise.open(encoding="utf-8", newline="") as stream:
            rows = [r for r in csv.DictReader(stream) if r["review_status"] == "nonspeech"]
        self.assertEqual(len(rows), 6)
        self.assertTrue(all(r["transcript"] == "" and r["split"] == "train" for r in rows))
        self.assertEqual({r["notes"] for r in rows}, {"nonspeech: room", "nonspeech: white", "nonspeech: babble"})

    def test_scoring_counts_commands_errors_and_false_triggers(self):
        out = self.root / "set"
        records = [{**r, "path": out / r["file"]}
                   for r in rx.make(self.manifest, out, noncommand_dir=self.extra)]

        def fake_transcribe(samples):
            return "go to slide 4" if len(samples) > 15000 else "go to slide for"

        summary, clips = rx.score_condition_set(records, fake_transcribe)
        self.assertEqual(summary["clean"]["correct_commands"], 1)
        self.assertEqual(summary["clean"]["number_normalized_wer"], 0)
        self.assertGreater(summary["clean"]["wer"], 0)          # "4" vs "four" stays visible in plain WER
        self.assertEqual(summary["speed-1.1"]["correct_commands"], 0)  # shorter clip -> "for"
        self.assertEqual(summary["noncommand"]["false_triggers"], 1)   # parser hears "go to slide 4"
        table = rx.markdown_table({"fake": {"conditions": summary}}, list(summary))
        self.assertIn("false actions", table)
        self.assertIn("go to slide for", rx.error_examples({"fake": {"clips": clips}}))


if __name__ == "__main__":
    unittest.main()
