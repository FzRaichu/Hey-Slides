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

Model M3 adds non-speech clips with an EMPTY transcript, so the model learns that
noise alone is not a command (M2 turned quiet room sound into "go to slide nine"):

    room     windows of a real room recording (--nonspeech-wav), gain 0.5-4x
    white    white noise only, -55 to -30 dBFS
    babble   three train-speaker clips overlapped, -50 to -30 dBFS, no foreground speaker

    python -m scripts.finetune_augmented --nonspeech-wav dataset/room-noise/room-train.wav \
        --output models/asr-local-aug-ns
"""
import argparse
import csv
from hashlib import sha256
from pathlib import Path
import random

import numpy as np

from scripts.robustness_experiment import babble, change_speed, mix_at_snr, read_wav, write_wav

SEED = 1234  # different from the test-set seed (42), so noise realizations differ
NONSPEECH_SEED = 4321
LOUD_DBFS = -30  # room windows with a frame louder than this may hold nearby speech: skip them


def dbfs(samples):
    return 20 * np.log10(max(float(np.sqrt(np.mean(np.square(samples, dtype=np.float64)))), 1e-9))


def at_level(samples, level_dbfs):
    return (samples * (10 ** (level_dbfs / 20) / max(10 ** (dbfs(samples) / 20), 1e-9))).astype(np.float32)


def quiet_enough(window, frame=400):
    frames = window[:len(window) // frame * frame].reshape(-1, frame)
    return all(dbfs(f) <= LOUD_DBFS for f in frames)


def nonspeech_clips(room, pool, per_kind, rng):
    """Yield (kind, samples) noise-only clips 0.6-2.5 s long (typical buffered utterance length)."""
    noise_rng = np.random.default_rng(NONSPEECH_SEED)
    made = 0
    for _ in range(per_kind * 50):
        if made == per_kind:
            break
        length = int(rng.uniform(0.6, 2.5) * 16000)
        start = rng.randrange(0, len(room) - length)
        window = room[start:start + length]
        if quiet_enough(window):
            made += 1
            yield "room", np.clip(window * rng.uniform(0.5, 4.0), -0.98, 0.98).astype(np.float32)
    if made < per_kind:
        raise ValueError(f"Only {made} quiet room windows; record a quieter room")
    for _ in range(per_kind):
        length = int(rng.uniform(0.6, 2.5) * 16000)
        yield "white", at_level(noise_rng.standard_normal(length).astype(np.float32), rng.uniform(-55, -30))
    for _ in range(per_kind):
        length = int(rng.uniform(0.6, 2.5) * 16000)
        yield "babble", at_level(babble(pool, length, rng), rng.uniform(-50, -30))


def build_augmented_manifest(manifest, copies_dir="audio-aug", nonspeech_wav=None, nonspeech_per_kind=58):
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
    nonspeech = []
    if nonspeech_wav:
        # Separate RNG so the M2 copies above stay byte-identical.
        ns_rng = random.Random(NONSPEECH_SEED)
        for index, (kind, samples) in enumerate(nonspeech_clips(read_wav(nonspeech_wav), pool,
                                                                nonspeech_per_kind, ns_rng)):
            relative = Path("audio-nonspeech") / f"nonspeech_{index:03d}_{kind}.wav"
            write_wav(manifest.parent / relative, samples)
            row = {"file": relative.as_posix(), "split": "train", "review_status": "nonspeech",
                   "transcript": "", "speaker": "nonspeech", "source": f"nonspeech-{kind}",
                   "notes": f"nonspeech: {kind}"}
            nonspeech.append({key: row.get(key, "") for key in fields})
    name = "metadata-augmented-nonspeech.csv" if nonspeech_wav else "metadata-augmented.csv"
    target = manifest.parent / name
    with target.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(out_rows + nonspeech)
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--candidate", default="whisper-tiny.en", choices=("whisper-tiny.en", "whisper-base.en"))
    parser.add_argument("--manifest", type=Path, default=Path("dataset/prepared-v2/metadata-final.csv"))
    parser.add_argument("--models", type=Path, default=Path("models"))
    parser.add_argument("--output", type=Path, default=Path("models/asr-local-aug"))
    parser.add_argument("--threads", type=int, default=6)
    parser.add_argument("--nonspeech-wav", type=Path,
                        help="room recording for empty-transcript clips (model M3); omit for M2")
    parser.add_argument("--nonspeech-per-kind", type=int, default=58)
    args = parser.parse_args()

    from scripts.compare_finetuned_asr import CANDIDATES, train
    from scripts.finetune_whisper_pilot import confirmed_clips

    augmented = build_augmented_manifest(args.manifest, nonspeech_wav=args.nonspeech_wav,
                                         nonspeech_per_kind=args.nonspeech_per_kind)
    splits = confirmed_clips(augmented)  # confirmed command rows only; checks split overlap
    extra = 0
    if args.nonspeech_wav:
        with augmented.open(encoding="utf-8", newline="") as stream:
            nonspeech = [row for row in csv.DictReader(stream) if row["review_status"] == "nonspeech"]
        splits["train"] += nonspeech
        extra = len(nonspeech)
    counts = {key: len(rows) for key, rows in splits.items()}
    print("clips per split:", counts, f"(non-speech in train: {extra})", flush=True)
    if counts["validation"] != 60 or counts["test"] != 60 or counts["train"] != 4 * 174 + extra:
        raise ValueError(f"Unexpected augmented split: {counts}")
    train(args.candidate, augmented, splits, args.models / CANDIDATES[args.candidate][1],
          args.output / args.candidate, args.threads, sha256(augmented.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
