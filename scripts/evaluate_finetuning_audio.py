"""Score reviewed command clips using the same Vosk decoders as the app."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

from app.commands import CommandParser
from app.config import model_path
from app.recognition import load_model
from scripts.compare_command_decoders import compare
from scripts.evaluation_metrics import word_errors


def evaluate(metadata, model_dir, split, provisional):
    with metadata.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    selected = []
    for row in rows:
        if row["split"] != split:
            continue
        if row["review_status"] == "confirmed":
            if not row["transcript"].strip():
                raise ValueError(f"Confirmed clip missing transcript: {row['file']}")
            selected.append((row, row["transcript"]))
        elif provisional and row["review_status"] == "auto_match":
            selected.append((row, row["intended_transcript"]))
    if not selected:
        raise ValueError("No eligible clips. Review metadata or request a provisional baseline explicitly.")

    results = []
    model = load_model(model_dir)
    for row, reference in selected:
        path = metadata.parent / row["file"]
        expected = CommandParser(require_prefix=False).accept(row["intended_transcript"], "reference")
        if expected.action is None:
            raise ValueError(f"Unsupported expected command: {row['intended_transcript']}")
        decoded = compare(path, model=model, command_mode="direct")["results"]
        details = {}
        for name, events in decoded.items():
            candidate = [(event["proposed_action"], event["target_slide"])
                         for event in events if event["proposed_action"] is not None]
            streaming = [(event["proposed_action"], event["target_slide"])
                         for event in events if event["proposed_action"] is not None
                         and not event["finalized_at_eof"]]
            target = [(expected.action, expected.target_slide)]
            details[name] = {
                "word_errors": word_errors(reference, " ".join(event["text"] for event in events)),
                "correct_command": candidate == target,
                "correct_before_eof": streaming == target,
                "events": events,
            }
        results.append({"file": row["file"], "source": row["source"], "speaker": row["speaker"],
                        "review_status": row["review_status"], "reference": reference,
                        "audio_sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "results": details})
    totals = {}
    for name in ("unrestricted", "command_focused"):
        values = [r["results"][name] for r in results]
        totals[name] = {
            field: sum(v["word_errors"][field] for v in values)
            for field in ("reference_words", "errors", "insertions", "deletions", "substitutions")
        }
        totals[name]["wer"] = totals[name]["errors"] / totals[name]["reference_words"]
        totals[name]["correct_commands"] = sum(v["correct_command"] for v in values)
        totals[name]["correct_before_eof"] = sum(v["correct_before_eof"] for v in values)
        totals[name]["command_success"] = totals[name]["correct_commands"] / len(values)
    return {"split": split, "provisional": provisional, "count": len(results),
            "manifest_sha256": hashlib.sha256(metadata.read_bytes()).hexdigest(),
            "acoustic_model_sha256": hashlib.sha256((model_dir / "am" / "final.mdl").read_bytes()).hexdigest(),
            "model": model_dir.name, "totals": totals, "clips": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("metadata", type=Path)
    parser.add_argument("--model", type=Path, default=model_path())
    parser.add_argument("--split", choices=("validation", "test"), default="test")
    parser.add_argument("--provisional", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    data = evaluate(args.metadata, args.model, args.split, args.provisional)
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, indent=2)
    print(json.dumps({key: value for key, value in data.items() if key != "clips"}, indent=2))
