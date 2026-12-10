"""Fine-tune Whisper with noise/speed augmentation of the TRAIN split only (model M2).

Same recipe as scripts/compare_finetuned_asr.py (3 epochs, AdamW 1e-5, batch 4, seed 42,
last decoder layer, lowest validation loss) — the only change is the training data:
each training clip is kept and three extra copies are added:

    babble   other train-speaker commands behind the clip, random SNR 5-20 dB
    white    white noise, random SNR 5-20 dB
    speed    0.9x or 1.1x playback

Validation and test clips are untouched (clean), and no test audio is used anywhere.
The phone-8k condition is never used in training, so it measures generalization.

    python -m scripts.finetune_augmented --candidate whisper-tiny.en --output models/asr-local-aug
"""
import argparse
import csv
from hashlib import sha256
from pathlib import Path
import random

import numpy as np

from scripts.robustness_experiment import babble, change_speed, mix_at_snr, read_wav, write_wav

SEED = 1234  # different from the test-set seed (42), so noise realizations differ


def build_augmented_manifest(manifest, copies_dir="audio-aug"):
    """Write <manifest dir>/metadata-augmented.csv; returns its path."""
    with manifest.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
        fields = list(rows[0])
    rng = random.Random(SEED)
    noise_rng = np.random.default_rng(SEED)
    train = [row for row in rows if row["split"] == "train" and row["review_status"] == "confirmed"]
    pool = [read_wav(manifest.parent / row["file"]) for row in train]
    out_rows = list(rows)
    for row in train:
        clean = read_wav(manifest.parent / row["file"])
        stem = Path(row["file"]).stem
        variants = {
            "babble": mix_at_snr(clean, babble(pool, len(clean), rng), rng.uniform(5, 20))[0],
            "white": mix_at_snr(clean, noise_rng.standard_normal(len(clean)).astype(np.float32),
                                rng.uniform(5, 20))[0],
            "speed": change_speed(clean, rng.choice((0.9, 1.1))),
        }
        for name, samples in variants.items():
            relative = Path(copies_dir) / f"{stem}_{name}.wav"
            write_wav(manifest.parent / relative, samples)
            out_rows.append({**row, "file": relative.as_posix(), "notes": f"augmented: {name}"})
    target = manifest.parent / "metadata-augmented.csv"
    with target.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(out_rows)
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--candidate", default="whisper-tiny.en", choices=("whisper-tiny.en", "whisper-base.en"))
    parser.add_argument("--manifest", type=Path, default=Path("dataset/prepared-v2/metadata-final.csv"))
    parser.add_argument("--models", type=Path, default=Path("models"))
    parser.add_argument("--output", type=Path, default=Path("models/asr-local-aug"))
    parser.add_argument("--threads", type=int, default=6)
    args = parser.parse_args()

    from scripts.compare_finetuned_asr import CANDIDATES, train
    from scripts.finetune_whisper_pilot import confirmed_clips

    augmented = build_augmented_manifest(args.manifest)
    splits = confirmed_clips(augmented)
    counts = {key: len(rows) for key, rows in splits.items()}
    print("clips per split:", counts, flush=True)
    if counts["validation"] != 60 or counts["test"] != 60 or counts["train"] != 4 * 174:
        raise ValueError(f"Unexpected augmented split: {counts}")
    train(args.candidate, augmented, splits, args.models / CANDIDATES[args.candidate][1],
          args.output / args.candidate, args.threads, sha256(augmented.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
