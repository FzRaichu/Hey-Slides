"""Measure real-time behaviour of the Whisper path the way the app runs it.

Each test clip is played into UtteranceRecognizer at microphone speed (25 ms blocks,
followed by silence), so partial re-decodes, the end-of-speech wait and the final decode
all compete for time exactly as they do live. For every endpoint setting it reports:

  * end-to-end latency: end of speech -> final text ready (what the presenter waits for)
  * first-partial delay: start of speech -> first partial text on screen (real-time feel)
  * commands still correct: a shorter endpoint must not cut "go to slide ... ten" in half

    python -m scripts.whisper_latency replay --model tiny-finetuned --endpoint 450 --endpoint 300
    python -m scripts.whisper_latency logs      # summarize live sessions (release-*.jsonl)

Parsing and the slide command add a few ms on top; live logs record that as end_to_end_ms.
"""
import argparse
import csv
import json
from pathlib import Path
from statistics import median, quantiles
import time

import numpy as np

from app import config

SAMPLE_RATE = config.SAMPLE_RATE
BLOCK = config.AUDIO_BLOCK_SAMPLES
LEAD_S, TAIL_S = 0.3, 1.2  # silence before and after each clip


def stats(values):
    values = [v for v in values if v is not None]
    if not values:
        return {"count": 0}
    p95 = quantiles(values, n=20, method="inclusive")[18] if len(values) > 1 else values[0]
    return {"count": len(values), "median_ms": round(median(values), 1), "p95_ms": round(p95, 1),
            "max_ms": round(max(values), 1)}


def speech_bounds(samples, threshold=0.006):
    """First/last 25 ms block whose RMS passes the recognizer's own speech threshold."""
    blocks = len(samples) // BLOCK
    active = [i for i in range(blocks)
              if np.sqrt(np.mean(np.square(samples[i * BLOCK:(i + 1) * BLOCK]))) >= threshold]
    if not active:
        return None
    return active[0] * BLOCK / SAMPLE_RATE, (active[-1] + 1) * BLOCK / SAMPLE_RATE


def replay(recognizer, samples, clock=time.perf_counter, sleep=time.sleep):
    """Feed one clip at real-time pace; returns timings relative to speech start/end."""
    lead = np.zeros(int(LEAD_S * SAMPLE_RATE), dtype=np.float32)
    tail = np.zeros(int(TAIL_S * SAMPLE_RATE), dtype=np.float32)
    audio = np.concatenate((lead, samples, tail))
    bounds = speech_bounds(samples)
    if bounds is None:
        return None
    pcm = np.clip(np.round(audio * 32767), -32768, 32767).astype("<i2")
    start = clock()
    speech_start = start + LEAD_S + bounds[0]
    speech_end = start + LEAD_S + bounds[1]
    first_partial = final = None
    partials = 0
    text = ""
    for index in range(len(pcm) // BLOCK):
        due = start + (index + 1) * BLOCK / SAMPLE_RATE  # a block exists once it is captured
        wait = due - clock()
        if wait > 0:
            sleep(wait)
        event = recognizer.feed(pcm[index * BLOCK:(index + 1) * BLOCK].tobytes())
        if not event:
            continue
        if event["kind"] == "partial" and event["text"]:
            partials += 1
            if first_partial is None:
                first_partial = (clock() - speech_start) * 1000
        elif event["kind"] == "final":
            final = (clock() - speech_end) * 1000
            text = event["text"]
            break
    return {"text": text, "end_to_end_ms": final, "first_partial_ms": first_partial, "partials": partials}


def run_replay(manifest, models_dir, label, endpoints, partials, limit):
    from app.live_whisper import LiveWhisper, UtteranceRecognizer
    from scripts.robustness_experiment import DEFAULT_MODELS, intent, read_wav

    with manifest.open(encoding="utf-8-sig", newline="") as stream:
        rows = [r for r in csv.DictReader(stream) if r["split"] == "test" and r["review_status"] == "confirmed"]
    rows = rows[:limit] if limit else rows
    folder = models_dir / DEFAULT_MODELS.get(label, label)
    model = LiveWhisper(folder)
    for row in rows[:3]:  # warm-up, not measured
        model.transcribe(read_wav(manifest.parent / row["file"]))
    report = {"model": label, "checkpoint": str(folder), "clips": len(rows), "partials": partials,
              "method": "real-time replay of recorded test clips, 25 ms blocks", "endpoints": {}}
    for endpoint in endpoints:
        results = []
        for row in rows:
            recognizer = UtteranceRecognizer(model, partials=partials, endpoint_ms=endpoint)
            timing = replay(recognizer, read_wav(manifest.parent / row["file"]))
            if timing is None:
                continue
            expected = intent(row["transcript"])
            timing.update(file=row["file"], reference=row["transcript"],
                          correct_command=bool(expected[0]) and intent(timing["text"]) == expected)
            results.append(timing)
        summary = {
            "correct_commands": sum(r["correct_command"] for r in results), "count": len(results),
            "end_to_end": stats([r["end_to_end_ms"] for r in results]),
            "first_partial": stats([r["first_partial_ms"] for r in results]),
        }
        report["endpoints"][str(endpoint)] = {"summary": summary, "clips": results}
        e2e, first = summary["end_to_end"], summary["first_partial"]
        print(f"endpoint {endpoint} ms: {summary['correct_commands']}/{summary['count']} correct | "
              f"end-to-end median {e2e.get('median_ms')} ms, p95 {e2e.get('p95_ms')} ms | "
              f"first partial median {first.get('median_ms')} ms", flush=True)
    return report


def summarize_logs(log_dir):
    rows = []
    for path in sorted(Path(log_dir).glob("release-*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            entry = json.loads(line)
            if entry.get("kind") == "slide_action":
                rows.append(entry)
    return {"slide_actions": len(rows),
            "end_to_end": stats([r.get("end_to_end_ms") for r in rows]),
            "processing": stats([r.get("processing_ms") for r in rows])}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    stages = parser.add_subparsers(dest="stage", required=True)
    run = stages.add_parser("replay")
    run.add_argument("--manifest", type=Path, default=Path("dataset/prepared-v2/metadata-final.csv"))
    run.add_argument("--models-dir", type=Path, default=Path("models"))
    run.add_argument("--model", default="tiny-finetuned")
    run.add_argument("--endpoint", type=int, action="append", dest="endpoints",
                     help="end-of-speech silence in ms (repeat to compare; default 450 300 250)")
    run.add_argument("--no-partials", action="store_true", help="measure without partial re-decoding")
    run.add_argument("--limit", type=int, help="only the first N test clips (quick check)")
    run.add_argument("--out", type=Path)
    logs = stages.add_parser("logs")
    logs.add_argument("--dir", type=Path, default=config.LOG_DIR)
    args = parser.parse_args()
    if args.stage == "logs":
        print(json.dumps(summarize_logs(args.dir), indent=2))
        return
    report = run_replay(args.manifest, args.models_dir, args.model, args.endpoints or [450, 300, 250],
                        not args.no_partials, args.limit)
    out = args.out or Path("dataset") / f"latency-{args.model}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Saved {out}")


if __name__ == "__main__":
    main()
