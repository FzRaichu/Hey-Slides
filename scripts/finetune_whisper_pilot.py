"""Fixed-step Whisper fine-tuning pilot on human-confirmed command clips."""
import argparse
import csv
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import wave

import numpy as np

from app.commands import CommandParser
from scripts.evaluation_metrics import word_errors


def confirmed_clips(manifest):
    with manifest.open(encoding="utf-8-sig", newline="") as stream:
        rows = [r for r in csv.DictReader(stream) if r["review_status"] == "confirmed"]
    splits = {name: [] for name in ("train", "validation", "test")}
    by_speaker, by_source, by_audio = {}, {}, {}
    for row in rows:
        split = row["split"]
        if split not in splits or not row["transcript"].strip():
            raise ValueError(f"Invalid confirmed row: {row['file']}")
        path = manifest.parent / row["file"]
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        for groups, key in ((by_speaker, row["speaker"]), (by_source, row["source"]), (by_audio, digest)):
            if groups.setdefault(key, split) != split:
                raise ValueError(f"Split overlap for {row['file']}")
        splits[split].append({**row, "audio_sha256": digest})
    if not splits["train"] or not splits["test"]:
        raise ValueError("At least one confirmed training and one confirmed test clip are required")
    return splits


def prepare_examples(processor, model, manifest, rows):
    examples = []
    for row in rows:
        with wave.open(str(manifest.parent / row["file"]), "rb") as wav:
            if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) != (1, 2, 16000):
                raise ValueError(f"Expected 16 kHz mono PCM16: {row['file']}")
            samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2").astype(np.float32) / 32768
        if not 0 < len(samples) <= 30 * 16000:
            raise ValueError(f"Expected audio from 0 to 30 seconds: {row['file']}")
        audio = processor.feature_extractor(samples, sampling_rate=16000, return_tensors="pt",
                                            return_attention_mask=True)
        labels = processor.tokenizer(row["transcript"], return_tensors="pt").input_ids
        if labels[0, 0].item() == model.config.decoder_start_token_id:
            labels = labels[:, 1:]
        examples.append((row, audio, labels))
    return examples


def score(model, processor, examples):
    import torch

    results = []
    model.eval()
    with torch.inference_mode():
        for row, audio, _ in examples:
            ids = model.generate(**audio, do_sample=False, max_new_tokens=24)
            text = processor.batch_decode(ids, skip_special_tokens=True)[0].strip()
            reference = row["transcript"]
            parser = CommandParser(require_prefix=False)
            expected = parser.accept(row["intended_transcript"], "expected")
            actual = parser.accept(text, "actual")
            results.append({"file": row["file"], "reference": reference, "hypothesis": text,
                            **word_errors(reference, text),
                            "correct_command": bool(expected.action) and
                            (actual.action, actual.target_slide) == (expected.action, expected.target_slide)})
    return {"wer": sum(r["errors"] for r in results) / sum(r["reference_words"] for r in results),
            "commands_correct": sum(r["correct_command"] for r in results),
            "count": len(results), "clips": results}


def digest(parameters):
    result = hashlib.sha256()
    for name, parameter in parameters:
        result.update(name.encode("utf-8"))
        result.update(parameter.detach().contiguous().cpu().numpy().tobytes())
    return result.hexdigest()


def run(manifest, checkpoint, output, steps, learning_rate, threads):
    import torch
    from transformers import WhisperForConditionalGeneration, WhisperProcessor

    if steps < 1 or learning_rate <= 0 or threads < 1:
        raise ValueError("Steps, learning rate and threads must be positive")
    splits = confirmed_clips(manifest)
    output.mkdir(parents=True, exist_ok=False)
    torch.set_num_threads(threads)
    torch.manual_seed(42)
    processor = WhisperProcessor.from_pretrained(checkpoint, local_files_only=True)
    model = WhisperForConditionalGeneration.from_pretrained(checkpoint, local_files_only=True, use_safetensors=True)
    # Whisper supplies the English transcription prefix. Drop the legacy
    # forced IDs in both configs so generation also works after save/reload.
    model.config.forced_decoder_ids = None
    model.generation_config.forced_decoder_ids = None
    for parameter in model.parameters():
        parameter.requires_grad_(False)
    for parameter in model.model.decoder.layers[-1].parameters():
        parameter.requires_grad_(True)
    trainable = [(name, p) for name, p in model.named_parameters() if p.requires_grad]
    initial = digest(trainable)
    original = {name: p.detach().clone() for name, p in trainable}
    train = prepare_examples(processor, model, manifest, splits["train"])
    test = prepare_examples(processor, model, manifest, splits["test"])
    baseline = score(model, processor, test)
    print("Baseline:", baseline, flush=True)

    # Fixed schedule chosen before testing. Test clips never enter the optimizer.
    optimizer = torch.optim.AdamW([p for _, p in trainable], lr=learning_rate)
    model.train()
    losses = []
    for step in range(steps):
        _, audio, labels = train[step % len(train)]
        optimizer.zero_grad(set_to_none=True)
        loss = model(**audio, labels=labels, use_cache=False).loss
        if not torch.isfinite(loss):
            raise RuntimeError(f"Non-finite loss on step {step + 1}")
        loss.backward()
        optimizer.step()
        losses.append(loss.item())
        print(f"Training step {step + 1}/{steps}, loss {losses[-1]:.5f}", flush=True)
    final = digest(trainable)
    changed_values = sum(torch.count_nonzero(p.detach() != original[name]).item() for name, p in trainable)
    if final == initial or changed_values == 0:
        raise RuntimeError("Optimizer did not update the pretrained weights")
    trained = score(model, processor, test)
    print("Fine-tuned:", trained, flush=True)

    model.save_pretrained(output, safe_serialization=True)
    processor.save_pretrained(output)
    evidence = {
        "checkpoint": str(checkpoint),
        "pretrained_sha256": hashlib.sha256((checkpoint / "model.safetensors").read_bytes()).hexdigest(),
        "manifest_sha256": hashlib.sha256(manifest.read_bytes()).hexdigest(),
        "versions": {package: version(package) for package in ("torch", "transformers")},
        "config": {"seed": 42, "steps": steps, "learning_rate": learning_rate, "threads": threads,
                   "optimizer": "AdamW", "trainable": "last decoder layer", "device": "cpu"},
        "splits": splits, "training_losses": losses, "changed_values": changed_values,
        "trainable_before_sha256": initial, "trainable_after_sha256": final,
        "baseline": baseline, "fine_tuned": trained,
    }
    (output / "pilot-results.json").write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--checkpoint", type=Path, default=Path("models/whisper-base.en-trainable"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--steps", type=int, default=6)
    parser.add_argument("--learning-rate", type=float, default=1e-5)
    parser.add_argument("--threads", type=int, default=4)
    args = parser.parse_args()
    run(args.manifest, args.checkpoint, args.out, args.steps, args.learning_rate, args.threads)
