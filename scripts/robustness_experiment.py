"""Robustness experiment: the frozen test split under harder listening conditions.

Two stages, so the audio can be built on any machine and scored where the models are:

    # 1) build degraded copies of the 60 test clips (numpy only, no models needed)
    python -m scripts.robustness_experiment make --manifest dataset/prepared-v2/metadata-final.csv --out dataset/robustness-v1

    # 2) score every condition with each local checkpoint (needs torch + transformers)
    python -m scripts.robustness_experiment evaluate --set dataset/robustness-v1

Conditions (all derived from the same test clips; nothing is re-recorded):
    clean              baseline, the original clip
    babble-snr20/10/5  other speakers' commands (train split only) mixed behind the clip
    white-snr20/10/5   broadband white noise
    room-snr20/10/5    optional: a real background recording passed with --noise-wav
    speed-0.9 / 1.1    slower / faster playback (pitch shifts too, as in Kaldi speed perturbation)
    phone-8k           300-3400 Hz band and 8-bit mu-law, like a telephone line

Non-command sentences (false-trigger check) can be added with --noncommand-dir: a folder of
16 kHz mono WAV files, each with a .txt transcript next to it. A correct result for those is
that the parser proposes NO slide action.

The degraded audio is simulated. Report it as such.
"""
import argparse
import csv
import json
from pathlib import Path
import random
from statistics import median
import wave

import numpy as np

SAMPLE_RATE = 16000
SNRS = (20, 10, 5)
SEED = 42
DEFAULT_MODELS = {
    # label: folder under models/ (as in app/config.py LIVE_MODEL_PROFILES)
    "tiny-pretrained": "whisper-tiny.en-comparison-source",
    "tiny-finetuned": "asr-comparison-v1/whisper-tiny.en",
    "base-pretrained": "whisper-base.en-trainable",
    "base-finetuned": "whisper-base.en-final-v1",
}


# --------------------------------------------------------------------------- audio helpers
def read_wav(path):
    with wave.open(str(path), "rb") as stream:
        if (stream.getnchannels(), stream.getsampwidth(), stream.getframerate()) != (1, 2, SAMPLE_RATE):
            raise ValueError(f"Expected 16 kHz mono PCM16: {path}")
        return np.frombuffer(stream.readframes(stream.getnframes()), dtype="<i2").astype(np.float32) / 32768


def write_wav(path, samples):
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = np.clip(np.round(samples * 32767), -32768, 32767).astype("<i2")
    with wave.open(str(path), "wb") as stream:
        stream.setparams((1, 2, SAMPLE_RATE, 0, "NONE", "not compressed"))
        stream.writeframes(pcm.tobytes())


def rms(samples):
    return float(np.sqrt(np.mean(np.square(samples, dtype=np.float64))))


def fit_length(noise, length, rng):
    """Loop the noise if needed and take a random window of the right length."""
    if len(noise) < length:
        noise = np.tile(noise, length // len(noise) + 1)
    start = rng.randrange(0, len(noise) - length + 1)
    return noise[start:start + length]


def mix_at_snr(speech, noise, snr_db):
    """Add noise so that 10*log10(P_speech / P_noise) == snr_db, avoiding clipping."""
    noise = noise * (rms(speech) / max(rms(noise), 1e-9)) / (10 ** (snr_db / 20))
    mixed = speech + noise
    peak = float(np.max(np.abs(mixed)))
    return (mixed * (0.98 / peak) if peak > 0.98 else mixed), noise


def change_speed(samples, factor):
    """Play `factor` times faster (shorter) by resampling, like sox `speed`."""
    length = int(round(len(samples) / factor))
    return np.interp(np.arange(length) * factor, np.arange(len(samples)), samples).astype(np.float32)


def telephone(samples):
    """Keep 300-3400 Hz and apply 8-bit mu-law companding (G.711-like)."""
    spectrum = np.fft.rfft(samples)
    freqs = np.fft.rfftfreq(len(samples), 1 / SAMPLE_RATE)
    spectrum[(freqs < 300) | (freqs > 3400)] = 0
    band = np.fft.irfft(spectrum, len(samples))
    mu = 255.0
    encoded = np.sign(band) * np.log1p(mu * np.minimum(np.abs(band), 1.0)) / np.log1p(mu)
    quantized = np.round((encoded + 1) * 127.5) / 127.5 - 1
    return (np.sign(quantized) * np.expm1(np.abs(quantized) * np.log1p(mu)) / mu).astype(np.float32)


def babble(pool, length, rng, talkers=3):
    """Overlap several other-speaker clips into speech-like background noise."""
    mix = np.zeros(length, dtype=np.float32)
    for clip in rng.sample(pool, talkers):
        mix += fit_length(clip / max(rms(clip), 1e-9), length, rng)
    return mix


# --------------------------------------------------------------------------- stage 1: make
def load_manifest(manifest):
    with manifest.open(encoding="utf-8-sig", newline="") as stream:
        rows = [row for row in csv.DictReader(stream) if row["review_status"] == "confirmed"]
    if not rows:
        raise ValueError("No confirmed rows in the manifest")
    return rows


def make(manifest, out, noise_wav=None, noncommand_dir=None):
    if out.exists():
        raise FileExistsError(f"{out} already exists; choose a new folder so results stay reproducible")
    rng = random.Random(SEED)
    noise_rng = np.random.default_rng(SEED)
    rows = load_manifest(manifest)
    test = [row for row in rows if row["split"] == "test"]
    pool = [read_wav(manifest.parent / row["file"]) for row in rows if row["split"] == "train"]
    room = read_wav(noise_wav) if noise_wav else None
    if not test or not pool:
        raise ValueError("Need test clips to degrade and train clips for babble noise")

    records = []

    def add(row, condition, group, level, samples, **extra):
        name = Path(row["file"]).stem
        relative = Path("audio") / condition / f"{name}.wav"
        write_wav(out / relative, samples)
        records.append({"file": relative.as_posix(), "condition": condition, "group": group,
                        "level": level, "source_file": row["file"], "speaker": row["speaker"],
                        "transcript": row["transcript"], "kind": "command", **extra})

    for row in test:
        clean = read_wav(manifest.parent / row["file"])
        add(row, "clean", "baseline", "", clean)
        for snr in SNRS:
            noise = babble(pool, len(clean), rng)
            add(row, f"babble-snr{snr}", "babble noise", snr, mix_at_snr(clean, noise, snr)[0])
            white = noise_rng.standard_normal(len(clean)).astype(np.float32)
            add(row, f"white-snr{snr}", "white noise", snr, mix_at_snr(clean, white, snr)[0])
            if room is not None:
                add(row, f"room-snr{snr}", "room noise", snr,
                    mix_at_snr(clean, fit_length(room, len(clean), rng), snr)[0])
        for factor in (0.9, 1.1):
            add(row, f"speed-{factor}", "speaking speed", factor, change_speed(clean, factor))
        add(row, "phone-8k", "audio quality", "8k mu-law", telephone(clean))

    if noncommand_dir:
        for path in sorted(Path(noncommand_dir).glob("*.wav")):
            text = path.with_suffix(".txt").read_text(encoding="utf-8-sig").strip()
            relative = Path("audio") / "noncommand" / path.name
            write_wav(out / relative, read_wav(path))
            records.append({"file": relative.as_posix(), "condition": "noncommand", "group": "false trigger",
                            "level": "", "source_file": path.name, "speaker": "", "transcript": text,
                            "kind": "noncommand"})

    with (out / "conditions.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
    (out / "make.json").write_text(json.dumps({
        "manifest": str(manifest), "seed": SEED, "snrs_db": SNRS, "test_clips": len(test),
        "babble_pool_clips": len(pool), "room_noise": str(noise_wav) if noise_wav else None,
        "files": len(records), "note": "All conditions are simulated from the recorded test clips.",
    }, indent=2), encoding="utf-8")
    print(f"Wrote {len(records)} files for {len(test)} test clips to {out}")
    return records


def make_nonspeech(manifest, room_wav, out, per_condition=20):
    """Noise-only clips (no speaker at all): every slide action on them is a false action.

    Room windows come from a held-out recording (not the one used for training M3);
    babble uses VALIDATION-split clips, so no training audio appears here.
    """
    from scripts.finetune_augmented import at_level, quiet_enough

    if out.exists():
        raise FileExistsError(f"{out} already exists; choose a new folder so results stay reproducible")
    rng = random.Random(SEED)
    noise_rng = np.random.default_rng(SEED)
    rows = load_manifest(manifest)
    pool = [read_wav(manifest.parent / row["file"]) for row in rows if row["split"] == "validation"]
    room = read_wav(room_wav)
    records = []

    def length():
        return int(rng.uniform(0.6, 2.5) * SAMPLE_RATE)

    def add(condition, index, samples, level):
        relative = Path("audio") / condition / f"{condition}_{index:02d}.wav"
        write_wav(out / relative, samples)
        records.append({"file": relative.as_posix(), "condition": condition, "group": "no speech",
                        "level": level, "source_file": str(room_wav) if condition.startswith("room") else "",
                        "speaker": "", "transcript": "", "kind": "noncommand"})

    for gain, condition in ((1.0, "room-only-x1"), (3.0, "room-only-x3")):
        index = 0
        while index < per_condition:
            size = length()
            start = rng.randrange(0, len(room) - size)
            window = room[start:start + size]
            if quiet_enough(window):
                add(condition, index, np.clip(window * gain, -0.98, 0.98).astype(np.float32), gain)
                index += 1
    for index in range(per_condition):
        level = rng.uniform(-50, -30)
        add("white-only", index, at_level(noise_rng.standard_normal(length()).astype(np.float32), level),
            round(level, 1))
    for index in range(per_condition):
        level = rng.uniform(-45, -30)
        add("babble-only", index, at_level(babble(pool, length(), rng), level), round(level, 1))
    with (out / "conditions.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
    (out / "make.json").write_text(json.dumps({
        "manifest": str(manifest), "room_wav": str(room_wav), "seed": SEED, "files": len(records),
        "note": "Noise-only clips; a model should output no command for any of them.",
    }, indent=2), encoding="utf-8")
    print(f"Wrote {len(records)} noise-only files to {out}")
    return records


# --------------------------------------------------------------------------- stage 2: evaluate
NUMBERS = {str(n): word for n, word in enumerate(
    ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"))}


def normalize_numbers(text):
    """Same rule as scripts/compare_finetuned_asr.py: 'slide 4' counts as 'slide four'."""
    from scripts.evaluation_metrics import tokens

    words = tokens(text)
    for i in range(1, len(words)):
        if words[i - 1] in ("slide", "slides"):
            words[i] = NUMBERS.get(words[i], words[i])
    return " ".join(words)


def intent(text):
    from app.commands import CommandParser

    decision = CommandParser(require_prefix=False).accept(text, "offline")
    return decision.action, decision.target_slide


def score_clip(record, hypothesis):
    """WER and command correctness for one clip; noncommand rows score false triggers."""
    from scripts.evaluation_metrics import word_errors

    predicted = intent(hypothesis)
    result = {"hypothesis": hypothesis, "predicted_intent": list(predicted)}
    if record["kind"] == "noncommand":
        result["false_trigger"] = bool(predicted[0])
        return result
    expected = intent(record["transcript"])
    result.update(
        word_errors=word_errors(record["transcript"], hypothesis),
        number_normalized_errors=word_errors(normalize_numbers(record["transcript"]),
                                             normalize_numbers(hypothesis)),
        expected_intent=list(expected),
        correct_command=bool(expected[0]) and expected == predicted,
    )
    return result


def summarize(clips):
    commands = [clip for clip in clips if "correct_command" in clip]
    others = [clip for clip in clips if "false_trigger" in clip]
    summary = {}
    if commands:
        words = sum(c["word_errors"]["reference_words"] for c in commands)
        summary.update(
            count=len(commands),
            correct_commands=sum(c["correct_command"] for c in commands),
            wer=sum(c["word_errors"]["errors"] for c in commands) / words,
            number_normalized_wer=sum(c["number_normalized_errors"]["errors"] for c in commands) / words,
            substitutions=sum(c["word_errors"]["substitutions"] for c in commands),
            deletions=sum(c["word_errors"]["deletions"] for c in commands),
            insertions=sum(c["word_errors"]["insertions"] for c in commands),
        )
    if others:
        summary.update(noncommand_count=len(others), false_triggers=sum(c["false_trigger"] for c in others))
    times = [clip["processing_ms"] for clip in clips if "processing_ms" in clip]
    if times:
        summary["processing_median_ms"] = median(times)
    return summary


def score_condition_set(records, transcribe):
    """Run `transcribe(samples) -> text` on every record; returns per-condition summaries."""
    from time import perf_counter

    clips = []
    for record in records:
        samples = read_wav(record["path"])
        began = perf_counter()
        text = transcribe(samples)
        clips.append({**{k: record[k] for k in ("file", "condition", "transcript", "kind")},
                      **score_clip(record, text), "processing_ms": (perf_counter() - began) * 1000})
    by_condition = {}
    for clip in clips:
        by_condition.setdefault(clip["condition"], []).append(clip)
    return {condition: summarize(items) for condition, items in by_condition.items()}, clips


def markdown_table(results, conditions):
    labels = list(results)
    lines = ["| Condition | " + " | ".join(labels) + " |", "|---|" + "---:|" * len(labels)]
    for condition in conditions:
        cells = []
        for label in labels:
            s = results[label]["conditions"].get(condition, {})
            if "false_triggers" in s:
                cells.append(f"{s['false_triggers']}/{s['noncommand_count']} false actions")
            elif s:
                cells.append(f"{s['correct_commands']}/{s['count']} · WER {s['wer']:.1%} "
                             f"(norm {s['number_normalized_wer']:.1%})")
            else:
                cells.append("—")
        lines.append(f"| {condition} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def error_examples(results, limit=25):
    rows = ["| Model | Condition | Reference | Output | Command ok |", "|---|---|---|---|---|"]
    count = 0
    for label, data in results.items():
        for clip in data["clips"]:
            wrong = clip.get("false_trigger") or (
                "word_errors" in clip and clip["number_normalized_errors"]["errors"])
            if wrong and count < limit:
                ok = "false action" if clip.get("false_trigger") else ("yes" if clip.get("correct_command") else "no")
                rows.append(f"| {label} | {clip['condition']} | {clip['transcript']} | {clip['hypothesis']} | {ok} |")
                count += 1
    return "\n".join(rows)


def evaluate(set_dir, models_dir, labels, threads):
    import torch

    from app.live_whisper import LiveWhisper

    with (set_dir / "conditions.csv").open(encoding="utf-8", newline="") as stream:
        records = [{**row, "path": set_dir / row["file"]} for row in csv.DictReader(stream)]
    conditions = list(dict.fromkeys(row["condition"] for row in records))
    results = {}
    for label in labels:
        label, _, folder = label.partition("=")  # "name=folder/under/models" is also accepted
        folder = models_dir / (folder or DEFAULT_MODELS.get(label, label))
        if not (folder / "model.safetensors").is_file():
            print(f"skip {label}: no checkpoint at {folder}")
            continue
        print(f"scoring {label} on {len(records)} files ...", flush=True)
        model = LiveWhisper(folder)
        torch.set_num_threads(threads)
        for record in records[:3]:  # warm-up, not timed
            model.transcribe(read_wav(record["path"]))
        summary, clips = score_condition_set(records, model.transcribe)
        results[label] = {"checkpoint": str(folder), "conditions": summary, "clips": clips}
        for condition in conditions:
            print(f"  {condition:>14}: {summary[condition]}", flush=True)
        del model
    if not results:
        raise SystemExit("No checkpoints found. Pass --models-dir pointing at the models/ folder.")
    report = {"set": str(set_dir), "threads": threads,
              "note": "Simulated conditions from recorded test clips; same decoder for every model.",
              "models": results}
    (set_dir / "robustness-results.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    text = ("# Robustness results\n\nCorrect commands / clips · WER (number-normalized WER)\n\n"
            + markdown_table(results, conditions)
            + "\n\n## Error examples\n\n" + error_examples(results) + "\n")
    (set_dir / "robustness-results.md").write_text(text, encoding="utf-8")
    print(f"\nSaved {set_dir / 'robustness-results.json'} and robustness-results.md")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    stages = parser.add_subparsers(dest="stage", required=True)
    build = stages.add_parser("make", help="build degraded copies of the test split")
    build.add_argument("--manifest", type=Path, default=Path("dataset/prepared-v2/metadata-final.csv"))
    build.add_argument("--out", type=Path, default=Path("dataset/robustness-v1"))
    build.add_argument("--noise-wav", type=Path, help="optional real background recording (16 kHz mono WAV)")
    build.add_argument("--noncommand-dir", type=Path, help="optional folder of non-command WAV + TXT pairs")
    quiet = stages.add_parser("make-nonspeech", help="build noise-only clips (false-action check)")
    quiet.add_argument("--manifest", type=Path, default=Path("dataset/prepared-v2/metadata-final.csv"))
    quiet.add_argument("--room-wav", type=Path, default=Path("dataset/room-noise/room-eval.wav"))
    quiet.add_argument("--out", type=Path, default=Path("dataset/nonspeech-v1"))
    run = stages.add_parser("evaluate", help="score every condition with local checkpoints")
    run.add_argument("--set", type=Path, default=Path("dataset/robustness-v1"))
    run.add_argument("--models-dir", type=Path, default=Path("models"))
    run.add_argument("--model", action="append", dest="models",
                     help=f"label or folder under models/ (default: {', '.join(DEFAULT_MODELS)})")
    run.add_argument("--threads", type=int, default=4)
    args = parser.parse_args()
    if args.stage == "make":
        make(args.manifest, args.out, args.noise_wav, args.noncommand_dir)
    elif args.stage == "make-nonspeech":
        make_nonspeech(args.manifest, args.room_wav, args.out)
    else:
        evaluate(args.set, args.models_dir, args.models or list(DEFAULT_MODELS), args.threads)


if __name__ == "__main__":
    main()
