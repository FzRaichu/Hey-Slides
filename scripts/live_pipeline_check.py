"""End-to-end system check: recorded speech -> microphone session -> recognizer -> parser -> slides.

A fixed script of 15 commands and 4 ordinary sentences is played through the app's own
MicrophoneSession (the same worker the UI uses), and every accepted command is sent to a
real PowerPoint slideshow (or the demo deck). After each step the slide number is compared
with where the presenter meant to be.

    # software path: audio blocks are injected at microphone speed (no speaker/mic involved)
    python -m scripts.live_pipeline_check --input replay --target powerpoint

    # acoustic path: clips are played on the laptop speaker and captured by the real microphone
    python -m scripts.live_pipeline_check --input speaker --target powerpoint

The speech is the recorded test speaker (and Windows TTS for ordinary sentences), not a live
human. It checks the integrated system; it does not replace user testing.
"""
import argparse
import csv
import json
from pathlib import Path
import threading
import time
from unittest.mock import patch

import numpy as np

from app import config

BLOCK = config.AUDIO_BLOCK_SAMPLES
GAP_S = 1.5
SCRIPT = [  # (kind, transcript) in presentation order
    ("command", "next slide"), ("command", "next slide"), ("command", "previous slide"),
    ("command", "go to slide seven"), ("noncommand", "The next slide shows our evaluation results."),
    ("command", "go to slide three"), ("command", "go to slide ten"), ("command", "previous slide"),
    ("noncommand", "On the previous slide we explained the data flow."),
    ("command", "go to slide one"), ("command", "go to slide five"), ("command", "go to slide nine"),
    ("noncommand", "Please do not change the slide yet."),
    ("command", "go to slide two"), ("command", "go to slide four"), ("command", "go to slide six"),
    ("command", "go to slide eight"), ("noncommand", "Before the next topic, let us take a short break."),
    ("command", "next slide"),
]


def pick_clips(manifest, noncommand_dir):
    from scripts.robustness_experiment import read_wav

    with manifest.open(encoding="utf-8-sig", newline="") as stream:
        test = [r for r in csv.DictReader(stream) if r["split"] == "test" and r["review_status"] == "confirmed"]
    sentences = {Path(p).read_text(encoding="utf-8-sig").strip(): Path(p).with_suffix(".wav")
                 for p in noncommand_dir.glob("*.txt")}
    used, steps = {}, []
    for kind, text in SCRIPT:
        if kind == "command":
            takes = [r for r in test if r["transcript"] == text]
            row = takes[used.get(text, 0) % len(takes)]  # use a different recording each time
            used[text] = used.get(text, 0) + 1
            path = manifest.parent / row["file"]
        else:
            path = sentences[text]
        steps.append({"kind": kind, "text": text, "path": path, "samples": read_wav(path)})
    return steps


def expected_slides(steps, count=10):
    from app.commands import CommandParser, SlideDeck

    deck = SlideDeck(count=count)
    for step in steps:
        decision = CommandParser(require_prefix=False).accept(step["text"], "expected")
        if step["kind"] == "command" and decision.action:
            deck.apply(decision.action, decision.target_slide)
        step["expected_slide"] = deck.index + 1


class InjectedStream:
    """Stands in for sounddevice.RawInputStream: feeds a PCM timeline at microphone speed."""

    timeline = None

    def __init__(self, callback=None, **kwargs):
        self.callback = callback
        self.stop = threading.Event()

    def __enter__(self):
        def run():
            start = time.perf_counter()
            for index in range(len(self.timeline) // BLOCK):
                if self.stop.is_set():
                    return
                wait = start + (index + 1) * BLOCK / config.SAMPLE_RATE - time.perf_counter()
                if wait > 0:
                    time.sleep(wait)
                self.callback(self.timeline[index * BLOCK:(index + 1) * BLOCK].tobytes(), BLOCK, None, False)
        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.stop.set()


def open_slideshow(deck_path):
    import win32com.client

    app = win32com.client.Dispatch("PowerPoint.Application")
    presentation = app.Presentations.Open(str(deck_path.resolve()), WithWindow=True)
    presentation.SlideShowSettings.Run()
    time.sleep(2)
    return app, presentation


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", choices=("replay", "speaker"), default="replay")
    parser.add_argument("--target", choices=("powerpoint", "demo"), default="powerpoint")
    parser.add_argument("--model", default=config.DEFAULT_LIVE_MODEL_PROFILE,
                        help="profile key from app/config.py LIVE_MODEL_PROFILES")
    parser.add_argument("--manifest", type=Path, default=Path("dataset/prepared-v2/metadata-final.csv"))
    parser.add_argument("--noncommand-dir", type=Path, default=Path("dataset/noncommand-tts"))
    parser.add_argument("--deck", type=Path, default=Path("../user-testing/Deck-Latihan-10-Slide.pptx"))
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()

    from app.commands import CommandParser, SlideDeck
    from app.powerpoint import PowerPointAdapter
    from app.session import MicrophoneSession

    steps = pick_clips(args.manifest, args.noncommand_dir)
    expected_slides(steps)
    gap = np.zeros(int(GAP_S * config.SAMPLE_RATE), dtype=np.float32)
    pieces, cursor = [gap], len(gap)
    for step in steps:  # offsets inside the timeline, in seconds from stream start
        step["start_s"] = cursor / config.SAMPLE_RATE
        cursor += len(step["samples"])
        step["end_s"] = cursor / config.SAMPLE_RATE
        pieces += [step["samples"], gap]
        cursor += len(gap)
    timeline = np.concatenate(pieces + [gap])
    total_s = len(timeline) / config.SAMPLE_RATE

    app = presentation = None
    if args.target == "powerpoint":
        app, presentation = open_slideshow(args.deck)
        target = PowerPointAdapter()
        state = target.connect()
        current = state.slide
    else:
        target, current = SlideDeck(count=10), 1

    session = MicrophoneSession()
    command_parser = CommandParser(require_prefix=False)
    records, history = [], []
    stream_patch = None
    if args.input == "replay":
        InjectedStream.timeline = np.clip(np.round(timeline * 32767), -32768, 32767).astype("<i2")
        stream_patch = patch("sounddevice.RawInputStream", InjectedStream)
        stream_patch.start()
    try:
        session.start(None, model_profile=args.model, command_assist=False, command_mode="direct")
        began = None
        deadline = time.perf_counter() + 120
        while time.perf_counter() < deadline:
            try:
                event = session.events.get(timeout=0.05)
            except Exception:
                if began and time.perf_counter() - began > total_s + 2:
                    break
                continue
            now = time.perf_counter()
            kind = event["kind"]
            if kind == "status" and event["text"].startswith("Listening") and began is None:
                began = now
                if args.input == "speaker":
                    def play():
                        import winsound
                        time.sleep(GAP_S)
                        for step in steps:
                            step["played_at"] = time.perf_counter() - began
                            winsound.PlaySound(str(step["path"]), winsound.SND_FILENAME)
                            time.sleep(GAP_S)
                    threading.Thread(target=play, daemon=True).start()
                    deadline = now + total_s + 30
            elif kind == "error":
                raise RuntimeError(event["text"])
            elif kind in ("partial", "final") and began is not None:
                record = {"kind": kind, "t": now - began, "text": event["text"],
                          "latency_ms": event.get("latency_ms")}
                if kind == "final" and event["text"] and event.get("allow_action"):
                    decision = command_parser.accept(event["text"], event["utterance_id"])
                    if decision.action:
                        if args.target == "powerpoint":
                            current = target.apply(decision.action, decision.target_slide).state.slide
                        else:
                            target.apply(decision.action, decision.target_slide)
                            current = target.index + 1
                        record["action"] = [decision.action, decision.target_slide]
                        record["slide"] = current
                        if event.get("speech_end_at"):
                            record["end_to_end_ms"] = (time.perf_counter() - event["speech_end_at"]) * 1000
                        history.append((now - began, current))
                records.append(record)
    finally:
        session.stop()
        if stream_patch:
            # let the worker leave its stream before removing the patch
            for _ in range(100):
                if not session.running:
                    break
                time.sleep(0.05)
            stream_patch.stop()
        if presentation is not None:
            try:
                presentation.SlideShowWindow.View.Exit()
            except Exception:
                pass
            presentation.Close()
            if app.Presentations.Count == 0:
                app.Quit()

    # Attribute each event to the step being spoken (or just finished) at that moment.
    for index, step in enumerate(steps):
        offset = step.get("played_at", step["start_s"]) - step["start_s"]
        step["start_s"] += offset
        step["end_s"] += offset
    for index, step in enumerate(steps):
        window_end = steps[index + 1]["start_s"] if index + 1 < len(steps) else float("inf")
        inside = [r for r in records if step["start_s"] <= r["t"] < window_end]
        step["partials"] = [r["text"] for r in inside if r["kind"] == "partial" and r["text"]]
        step["finals"] = [r["text"] for r in inside if r["kind"] == "final" and r["text"]]
        step["actions"] = [r for r in inside if "action" in r]
        step["first_partial_ms"] = next(((r["t"] - step["start_s"]) * 1000 for r in inside
                                         if r["kind"] == "partial" and r["text"]), None)
        before = [slide for t, slide in history if t < window_end]
        step["actual_slide"] = before[-1] if before else 1
        step["ok"] = step["actual_slide"] == step["expected_slide"] and (
            step["kind"] == "command" or not step["actions"])

    print(f"\n{'#':>2} {'spoken':<48} {'final text':<34} slide exp/act  ok")
    for number, step in enumerate(steps, 1):
        heard = " | ".join(step["finals"]) or "-"
        print(f"{number:>2} {step['text'][:48]:<48} {heard[:34]:<34} {step['expected_slide']:>4}/{step['actual_slide']:<4} "
              f"{'OK' if step['ok'] else 'FAIL'}")
    commands = [s for s in steps if s["kind"] == "command"]
    others = [s for s in steps if s["kind"] == "noncommand"]
    e2e = [a["end_to_end_ms"] for s in steps for a in s["actions"] if "end_to_end_ms" in a]
    first = [s["first_partial_ms"] for s in commands if s["first_partial_ms"] is not None]
    summary = {
        "input": args.input, "target": args.target, "model": args.model,
        "commands_on_target": sum(s["ok"] for s in commands), "commands": len(commands),
        "false_actions": sum(len(s["actions"]) for s in others), "noncommand_sentences": len(others),
        "commands_with_partial_text": sum(bool(s["partials"]) for s in commands),
        "end_to_end_median_ms": float(np.median(e2e)) if e2e else None,
        "first_partial_median_ms": float(np.median(first)) if first else None,
    }
    print("\n" + json.dumps(summary, indent=2))
    out = args.out or Path("dataset") / f"live-check-{args.input}-{args.target}.json"
    out.write_text(json.dumps({"summary": summary, "steps": [
        {k: v for k, v in s.items() if k not in ("samples",)} | {"path": str(s["path"])} for s in steps
    ], "events": records}, indent=2, default=str), encoding="utf-8")
    print(f"Saved {out}")


if __name__ == "__main__":
    main()
