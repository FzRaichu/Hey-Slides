"""Record the dataset owner's transcript confirmations and audit the split."""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path

from scripts.finetune_whisper_pilot import confirmed_clips


COUNTS = {"Daryl/next.wav": 1, "Daryl/previous.wav": 1, "Dean/GoToSlide1(4) .wav": 1,
          "Ferciano/8.wav": 6, "Kaye/Slide 1.m4a": 6}
SPEAKERS = {"Daryl": "train", "Ferciano": "train", "Kaye": "train",
            "Dean": "validation", "Garren": "test"}


def confirm(root, receipt):
    original = root / "metadata.csv"
    with original.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        rows = list(reader)
        fields = reader.fieldnames
    with (root / "sources.csv").open(encoding="utf-8-sig", newline="") as stream:
        sources = {row["source"]: row for row in csv.DictReader(stream)}
    if len(rows) != 294 or len({r["file"] for r in rows}) != 294:
        raise ValueError("Expected 294 distinct clips")
    frequencies = Counter(row["source"] for row in rows)
    if len(sources) != 108 or frequencies.keys() != sources.keys():
        raise ValueError("Expected the 108 original sources")
    for source, row in sources.items():
        count = COUNTS.get(source, 1 if row["speaker"] == "Dean" else 5)
        if frequencies[source] != int(row["candidate_count"]) or frequencies[source] != count:
            raise ValueError(f"Unexpected clip count for {source}")
    for row in rows:
        source = sources[row["source"]]
        label = row["intended_transcript"]
        if (not label.strip() or label != source["intended_transcript"]
                or row["speaker"] != source["speaker"] or SPEAKERS.get(row["speaker"]) != row["split"]):
            raise ValueError(f"Inconsistent metadata: {row['file']}")
        row["transcript"] = label
        row["review_status"] = "confirmed"

    output = root / "metadata-final.csv"
    temporary = root / "metadata-final.pending.csv"
    if output.exists() or receipt.exists():
        raise FileExistsError("Final manifest or receipt already exists")
    with temporary.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    try:
        splits = confirmed_clips(temporary)
        evidence = {
            "label_basis": "Dataset owner confirmed all intended transcripts; ASR hypotheses retained",
            "manifest_sha256": hashlib.sha256(temporary.read_bytes()).hexdigest(),
            "source_manifest_sha256": hashlib.sha256(original.read_bytes()).hexdigest(),
            "source_count": len(sources),
            "clips_per_split": {name: len(items) for name, items in splits.items()},
            "speaker_splits": SPEAKERS,
            "confirmed_source_counts": COUNTS,
            "checks": ["audio readable as files", "no cross-split audio hash duplicates",
                       "unique clip paths", "speaker and source groups confined to one split"],
        }
        temporary.rename(output)
        with receipt.open("x", encoding="utf-8") as stream:
            stream.write(json.dumps(evidence, indent=2) + "\n")
        print(json.dumps(evidence, indent=2))
    finally:
        temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--receipt", required=True, type=Path)
    args = parser.parse_args()
    confirm(args.dataset, args.receipt)
