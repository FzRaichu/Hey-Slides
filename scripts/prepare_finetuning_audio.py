"""Audit and segment command recordings locally. Filenames provide prompts only."""
import argparse
from dataclasses import replace
import csv
import hashlib
import json
import re
import shutil
import wave
from collections import Counter, defaultdict
from pathlib import Path

import av
import numpy as np
from faster_whisper.vad import VadOptions, get_speech_timestamps

from app.command_recognition import command_grammar
from app.commands import CommandParser
from app.whisper_recognition import load_whisper_model

RATE = 16000
NUMBERS = "one two three four five six seven eight nine ten".split()
SPEAKER_SPLITS = {"Dean": "validation", "Garren": "test", "Daryl": "train",
                  "Ferciano": "train", "Kaye": "train"}
VAD = VadOptions(threshold=0.45, min_speech_duration_ms=150,
                 min_silence_duration_ms=350, speech_pad_ms=180)


# Repetition counts from the recording team; the transcript still requires review.
CONFIRMED_COUNTS = {
    "Daryl/next.wav": 1, "Daryl/previous.wav": 1,
    "Dean/GoToSlide1(4) .wav": 1, "Ferciano/8.wav": 6, "Kaye/Slide 1.m4a": 6,
}
# Adjustments based on speech boundaries, independent of benchmark scores.
VAD_ADJUSTMENTS = {
    "Garren/go_to_slide_1.m4a": (0.55, 350),
    "Garren/go_to_slide_2.m4a": (0.60, 350),
    "Garren/go_to_slide_3.m4a": (0.55, 450),
    "Garren/go_to_slide_5.m4a": (0.55, 350),
    "Garren/go_to_slide_6.m4a": (0.50, 350),
    "Garren/go_to_slide_10.m4a": (0.45, 450),
    "Kaye/Next Slide.m4a": (0.45, 450),
    "Kaye/Previous slide.m4a": (0.45, 450),
    "Kaye/Slide 7.m4a": (0.45, 450),
    "Kaye/Slide 8.m4a": (0.45, 450),
}


def load_previous(root):
    if root is None:
        return {}, {}
    with (root / "sources.csv").open(encoding="utf-8-sig", newline="") as stream:
        sources = {row["source"]: row for row in csv.DictReader(stream)}
    metadata = defaultdict(list)
    with (root / "metadata.csv").open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            metadata[row["source"]].append(row)
    return sources, metadata


def prompt_from_name(stem):
    name = stem.strip().lower().replace("_", " ")
    if re.fullmatch(r"next(?: slide)?[1-5]?", name):
        return "next slide"
    if re.fullmatch(r"prev(?:ious)?(?: slide)?[1-5]?", name):
        return "previous slide"
    match = re.fullmatch(r"(?:go *to *)?(?:slide *)?(10|[1-9])(?:\([1-5]\))?", name)
    if match:
        return "go to slide " + NUMBERS[int(match[1]) - 1]
    return ""


def read_audio(path):
    resampler = av.AudioResampler(format="s16", layout="mono", rate=RATE)
    with av.open(str(path)) as container:
        codec = container.streams.audio[0].codec_context
        input_format = (codec.name, codec.sample_rate, codec.channels)
        frames = [converted.to_ndarray().ravel()
                  for frame in container.decode(audio=0)
                  for converted in resampler.resample(frame)]
        frames.extend(frame.to_ndarray().ravel() for frame in resampler.resample(None))
    if not frames:
        raise ValueError(f"No decoded audio: {path}")
    return input_format, np.concatenate(frames).astype(np.float32) / 32768


def hypothesis(model, samples):
    segments, _ = model.transcribe(samples, language="en", beam_size=3,
                                   condition_on_previous_text=False, vad_filter=False)
    return " ".join(segment.text.strip() for segment in segments)


def normalize(text):
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    return " ".join(NUMBERS[int(t) - 1] if t in {str(n) for n in range(1, 11)}
                    else t for t in tokens)


def save_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def prepare(source, out, model_path, reuse_from=None):
    if out.resolve().is_relative_to(source.resolve()):
        raise ValueError("Output must be outside original recordings")
    paths = sorted(p for p in source.rglob("*") if p.is_file() and p.suffix.lower() in {".m4a", ".wav"})
    if not paths:
        raise ValueError("No audio files found")
    out.mkdir(parents=True, exist_ok=False)
    (out / "audio").mkdir()
    previous_sources, previous_metadata = load_previous(reuse_from)
    model = load_whisper_model(model_path)
    audit, metadata = [], []
    for path in paths:
        rel = path.relative_to(source).as_posix()
        speaker = path.parent.name
        expected = CONFIRMED_COUNTS.get(rel, 1 if speaker == "Dean" else 5)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        previous = previous_sources.get(rel)
        if (previous and previous["source_sha256"] == digest
                and rel not in CONFIRMED_COUNTS and rel not in VAD_ADJUSTMENTS
                and int(previous["expected_count"]) == expected
                and previous_metadata.get(rel)):
            previous["expected_count"] = expected
            previous["detected_spans"] = int(previous["detected_spans"])
            previous["candidate_count"] = len(previous_metadata[rel])
            previous["seconds"] = float(previous["seconds"])
            audit.append(previous)
            for row in previous_metadata[rel]:
                shutil.copyfile(reuse_from / row["file"], out / row["file"])
                row["seconds"] = float(row["seconds"])
                metadata.append(row)
            continue
        prompt = prompt_from_name(path.stem)
        supported = bool(CommandParser(require_prefix=False).accept(prompt, "audit").action)
        supported = supported and prompt in command_grammar(require_prefix=False)
        input_format, samples = read_audio(path)
        threshold, gap = VAD_ADJUSTMENTS.get(rel, (VAD.threshold, VAD.min_silence_duration_ms))
        settings = replace(VAD, threshold=threshold, min_silence_duration_ms=gap)
        spans = get_speech_timestamps(samples, settings, sampling_rate=RATE)
        # Keep single utterances whole, even if VAD finds an internal pause.
        candidates = spans if expected > 1 and spans else [{"start": 0, "end": len(samples)}]
        source_flags = []
        if not supported or speaker not in SPEAKER_SPLITS:
            source_flags.append("unknown prompt or speaker")
        unexpected_single_spans = expected == 1 and len(spans) > 1 and rel not in CONFIRMED_COUNTS
        if len(candidates) != expected or not spans or unexpected_single_spans:
            source_flags.append("speech span count differs from expected")
        audit.append(dict(source=rel, speaker=speaker, extension=path.suffix.lower(),
                          codec=input_format[0], sample_rate=input_format[1], channels=input_format[2],
                          seconds=round(len(samples) / RATE, 3), intended_transcript=prompt,
                          source_sha256=digest,
                          expected_count=expected, detected_spans=len(spans),
                          source_review="; ".join(source_flags), candidate_count=len(candidates)))
        source_id = hashlib.sha256(rel.encode()).hexdigest()[:12]
        print(f"{rel}: {len(spans)}/{expected}", flush=True)
        for number, span in enumerate(candidates, 1):
            start, end = span["start"], span["end"]
            piece = samples[start:end]
            duration = len(piece) / RATE
            flags = list(source_flags)
            if duration < 0.45 or duration > 4.0:
                flags.append("duration outside 0.45–4 s")
            if duration < 0.45 or not np.any(np.abs(piece) >= 0.001):
                heard = ""
            else:
                heard = hypothesis(model, piece)
            if not prompt or normalize(heard) != prompt:
                flags.append("Whisper differs from filename prompt")
            if np.any(np.abs(piece) >= 0.999):
                flags.append("possible clipping")
            if any(s["start"] < int(0.05 * RATE) or
                   s["end"] > len(samples) - int(0.05 * RATE)
                   for s in spans if s["start"] < end and s["end"] > start):
                flags.append("speech near source edge")
            file = f"audio/{speaker.lower()}_{source_id}_{number:02}.wav"
            with wave.open(str(out / file), "wb") as wav:
                wav.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
                wav.writeframes((np.clip(piece, -1, 32767 / 32768) * 32768).astype("<i2").tobytes())
            metadata.append(dict(file=file, speaker=speaker, split=SPEAKER_SPLITS.get(speaker, "unassigned"),
                                 source=rel, start_s=round(start / RATE, 3), end_s=round(end / RATE, 3),
                                 seconds=round(duration, 3), intended_transcript=prompt,
                                 asr_hypothesis=heard, transcript="", review_status="needs_review" if flags else "auto_match",
                                 notes="; ".join(flags)))
    save_csv(out / "sources.csv", audit)
    save_csv(out / "metadata.csv", metadata)
    review = [row for row in metadata if row["review_status"] == "needs_review"]
    if review:
        save_csv(out / "review_queue.csv", review)
    counts = defaultdict(Counter)
    for row in metadata:
        counts[row["speaker"]][row["review_status"]] += 1
    summary = {"sources": len(audit), "candidates": len(metadata),
               "source_count_mismatches": sum(r["expected_count"] != r["candidate_count"] for r in audit),
               "raw_seconds": round(sum(r["seconds"] for r in audit), 2),
               "candidate_seconds": round(sum(r["seconds"] for r in metadata), 2),
               "by_speaker": counts, "speaker_splits": SPEAKER_SPLITS}
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path("dataset/original"))
    parser.add_argument("--out", type=Path, default=Path("dataset/prepared"))
    parser.add_argument("--audit-model", type=Path, default=Path("models/faster-whisper-base.en"))
    parser.add_argument("--reuse-from", type=Path, help="Reuse unchanged files from the first audit")
    args = parser.parse_args()
    prepare(args.source, args.out, args.audit_model, args.reuse_from)
