"""Fine-tune three local ASR candidates before scoring the frozen test split."""
import argparse
import gc
from hashlib import file_digest, sha256
import json
from pathlib import Path
import random
from statistics import median, quantiles
from time import perf_counter
import wave

import numpy as np
import torch
import transformers
from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor, WhisperProcessor

from app.commands import CommandParser
from scripts.evaluation_metrics import tokens, word_errors
from scripts.finetune_whisper_final import (
    BASE_HASH, DECODER, REVISION, batches, encode, epoch_loss, load, save_json,
)
from scripts.finetune_whisper_pilot import confirmed_clips, digest, prepare_examples

CANDIDATES = {
    "whisper-base.en": ("openai/whisper-base.en", "whisper-base.en-trainable"),
    "whisper-tiny.en": ("openai/whisper-tiny.en", "whisper-tiny.en-comparison-source"),
    "wav2vec2-base-960h": ("facebook/wav2vec2-base-960h", "wav2vec2-base-960h-comparison-source"),
}
CONFIG = {"epochs": 3, "seed": 42, "batch_size": 4, "learning_rate": 1e-5,
          "optimizer": "AdamW", "selection": "lowest validation loss", "device": "cpu"}
NUMBERS = {str(n): word for n, word in enumerate(
    ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")
)}


def read_samples(path):
    with wave.open(str(path), "rb") as stream:
        if (stream.getnchannels(), stream.getsampwidth(), stream.getframerate()) != (1, 2, 16000):
            raise ValueError(f"Expected 16 kHz mono PCM16: {path}")
        return np.frombuffer(stream.readframes(stream.getnframes()), dtype="<i2").astype(np.float32) / 32768


def file_hash(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def source_info(name, source):
    repo = CANDIDATES[name][0]
    if name == "whisper-base.en":
        provenance = {"repo": repo, "revision": REVISION}
    else:
        provenance = json.loads((source / "upstream.json").read_text(encoding="utf-8"))
        if provenance["repo"] != repo or not provenance["revision"]:
            raise ValueError(f"Incorrect upstream metadata: {source}")
    weight_hash = file_hash(source / "model.safetensors")
    if name == "whisper-base.en" and weight_hash != BASE_HASH:
        raise ValueError("The Whisper base checkpoint does not match the original baseline")
    return {**provenance, "weights_sha256": weight_hash}


def load_candidate(name, path):
    if name.startswith("whisper"):
        return load(path), WhisperProcessor.from_pretrained(path, local_files_only=True)
    model = Wav2Vec2ForCTC.from_pretrained(path, local_files_only=True, use_safetensors=True)
    model.config.ctc_loss_reduction = "mean"
    return model.eval(), Wav2Vec2Processor.from_pretrained(path, local_files_only=True)


def ctc_examples(processor, manifest, rows):
    result = []
    for row in rows:
        inputs = processor.feature_extractor(
            read_samples(manifest.parent / row["file"]), sampling_rate=16000, return_tensors="pt",
        ).input_values
        labels = processor.tokenizer(row["transcript"].upper(), return_tensors="pt").input_ids
        if (labels == processor.tokenizer.unk_token_id).any():
            raise ValueError(f"Transcript contains an unknown CTC token: {row['file']}")
        result.append((inputs, labels))
    return result


def ctc_epoch(model, examples, size, optimizer=None):
    total = 0.0
    for batch in batches(examples, size):
        if optimizer is not None:
            optimizer.zero_grad(set_to_none=True)
        # Unpadded utterances keep the real CTC input length for each example.
        for inputs, labels in batch:
            loss = model(input_values=inputs, labels=labels).loss
            if not torch.isfinite(loss):
                raise RuntimeError("Non-finite CTC loss")
            if optimizer is not None:
                (loss / len(batch)).backward()
            total += loss.item()
        if optimizer is not None:
            optimizer.step()
    return total / len(examples)


def train(name, manifest, splits, source, target, threads, manifest_hash):
    provenance = source_info(name, source)
    target.mkdir(parents=True, exist_ok=False)
    torch.set_num_threads(threads)
    torch.manual_seed(CONFIG["seed"])
    rng = random.Random(CONFIG["seed"])
    model, processor = load_candidate(name, source)
    model.requires_grad_(False)
    whisper = name.startswith("whisper")
    if whisper:
        model.model.decoder.layers[-1].requires_grad_(True)
        trainable = "last decoder layer"
        fit_epoch = epoch_loss
        examples = {
            key: encode(model, prepare_examples(processor, model, manifest, splits[key]), CONFIG["batch_size"])
            for key in ("train", "validation")
        }
    else:
        model.wav2vec2.encoder.layers[-1].requires_grad_(True)
        model.lm_head.requires_grad_(True)
        trainable = "last encoder layer and pretrained CTC head"
        fit_epoch = ctc_epoch
        examples = {key: ctc_examples(processor, manifest, splits[key]) for key in ("train", "validation")}

    params = [(name, p) for name, p in model.named_parameters() if p.requires_grad]
    before = digest(params)
    originals = [p.detach().clone() for _, p in params]
    optimizer = torch.optim.AdamW([p for _, p in params], lr=CONFIG["learning_rate"])
    history = []
    best_loss = float("inf")
    for epoch in range(1, CONFIG["epochs"] + 1):
        rng.shuffle(examples["train"])
        train_loss = fit_epoch(model, examples["train"], CONFIG["batch_size"], optimizer)
        with torch.no_grad():
            validation_loss = fit_epoch(model, examples["validation"], CONFIG["batch_size"])
        result = {"epoch": epoch, "train_loss": train_loss, "validation_loss": validation_loss}
        history.append(result)
        print(name, result, flush=True)
        save_json(target / "training-progress.json", history)
        if validation_loss < best_loss:
            best_loss = validation_loss
            selected_epoch = epoch
            best_weights = [p.detach().clone() for _, p in params]
    with torch.no_grad():
        for (_, p), best in zip(params, best_weights):
            p.copy_(best)
    after = digest(params)
    changed = sum(torch.count_nonzero(p.detach() != old).item() for (_, p), old in zip(params, originals))
    if after == before or not changed:
        raise RuntimeError(f"{name}: no pretrained weights changed")
    model.save_pretrained(target, safe_serialization=True)
    processor.save_pretrained(target)
    names = {name for name, _ in params}
    del model, processor, optimizer, params, examples
    saved, _ = load_candidate(name, target)
    reloaded = [(key, p) for key, p in saved.named_parameters() if key in names]
    if digest(reloaded) != after:
        raise RuntimeError(f"{name}: saved weights differ after reload")
    save_json(target / "training.json", {
        "source": provenance, "manifest_sha256": manifest_hash,
        "environment": {"torch": torch.__version__, "transformers": transformers.__version__},
        "config": {**CONFIG, "training_threads": threads, "trainable": trainable,
                   "dropout": "disabled", "ctc_loss_reduction": None if whisper else "mean"},
        "history": history, "selected_epoch": selected_epoch, "changed_values": changed,
        "trainable_before_sha256": before, "trainable_after_sha256": after,
        "saved_weights_sha256": file_hash(target / "model.safetensors"), "reload_weights_verified": True,
    })
    print(f"{name}: saved and verified, {changed} changed values", flush=True)


def normalize_numbers(text):
    words = tokens(text)
    for i in range(1, len(words)):
        if words[i - 1] in ("slide", "slides"):
            words[i] = NUMBERS.get(words[i], words[i])
    return " ".join(words)


def intent(text):
    decision = CommandParser(require_prefix=False).accept(text, "offline")
    return decision.action, decision.target_slide


def decode(model, processor, samples, whisper):
    inputs = processor.feature_extractor(
        samples, sampling_rate=16000, return_tensors="pt", **({"return_attention_mask": True} if whisper else {}),
    )
    if whisper:
        ids = model.generate(**inputs, **DECODER)
        return processor.batch_decode(ids, skip_special_tokens=True)[0].strip()
    ids = model(input_values=inputs.input_values).logits.argmax(dim=-1)
    return processor.batch_decode(ids)[0].strip()


def evaluate(name, checkpoint, examples):
    model, processor = load_candidate(name, checkpoint)
    whisper = name.startswith("whisper")
    results = []
    with torch.inference_mode():
        for _, samples in examples[:3]:
            decode(model, processor, samples, whisper)
        for row, samples in examples:
            start = perf_counter()
            text = decode(model, processor, samples, whisper)
            elapsed = (perf_counter() - start) * 1000
            reference = row["transcript"]
            expected, actual = intent(reference), intent(text)
            results.append({
                "file": row["file"], "audio_sha256": row["audio_sha256"],
                "reference": reference, "hypothesis": text,
                "word_errors": word_errors(reference, text),
                "number_normalized_errors": word_errors(normalize_numbers(reference), normalize_numbers(text)),
                "expected_intent": expected, "predicted_intent": actual,
                "correct_command": bool(expected[0]) and expected == actual,
                "processing_ms": elapsed,
            })
    for row, _ in examples:
        if not intent(row["transcript"])[0]:
            raise ValueError(f"Reference does not map to a command: {row['file']}")
    times = [clip["processing_ms"] for clip in results]
    return {
        "count": len(results), "correct_commands": sum(c["correct_command"] for c in results),
        "wer": sum(c["word_errors"]["errors"] for c in results) /
               sum(c["word_errors"]["reference_words"] for c in results),
        "number_normalized_wer": sum(c["number_normalized_errors"]["errors"] for c in results) /
                                 sum(c["number_normalized_errors"]["reference_words"] for c in results),
        "processing_median_ms": median(times),
        "processing_p95_ms": quantiles(times, n=20, method="inclusive")[18],
        "clips": results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("train", "compare"))
    parser.add_argument("--candidate", choices=CANDIDATES)
    parser.add_argument("--manifest", type=Path, default=Path("dataset/prepared-v2/metadata-final.csv"))
    parser.add_argument("--models", type=Path, default=Path("models"))
    parser.add_argument("--output", type=Path, default=Path("models/asr-comparison-v1"))
    parser.add_argument("--threads", type=int)
    args = parser.parse_args()
    if args.stage == "compare" and args.candidate:
        parser.error("Comparison always includes every candidate")
    if args.threads is not None and args.threads < 1:
        parser.error("--threads must be positive")

    splits = confirmed_clips(args.manifest)
    counts = {key: len(rows) for key, rows in splits.items()}
    if counts != {"train": 174, "validation": 60, "test": 60}:
        raise ValueError(f"Expected the finalized split, got {counts}")
    manifest_hash = sha256(args.manifest.read_bytes()).hexdigest()
    threads = args.threads or (6 if args.stage == "train" else 4)
    if args.stage == "train":
        for name in ([args.candidate] if args.candidate else CANDIDATES):
            train(name, args.manifest, splits, args.models / CANDIDATES[name][1],
                  args.output / name, threads, manifest_hash)
            gc.collect()
        return

    evidence = {}
    for name, (_, folder) in CANDIDATES.items():
        target = args.output / name
        training = json.loads((target / "training.json").read_text(encoding="utf-8"))
        source = source_info(name, args.models / folder)
        if (training["manifest_sha256"] != manifest_hash or training["source"] != source
                or training["saved_weights_sha256"] != file_hash(target / "model.safetensors")
                or not training["reload_weights_verified"] or not training["changed_values"]):
            raise ValueError(f"Training evidence does not match {name}")
        evidence[name] = training

    torch.set_num_threads(threads)
    examples = [(row, read_samples(args.manifest.parent / row["file"])) for row in splits["test"]]
    results = {"manifest_sha256": manifest_hash, "split_counts": counts,
               "test_speaker_count": len({row["speaker"] for row, _ in examples}),
               "protocol": {
                   "device": "cpu", "threads": threads, "batch_size": 1, "warmup_clips": 3,
                   "whisper_decoding": DECODER, "ctc_decoding": "greedy",
                   "processing_time": "feature extraction, model inference and text decoding on pre-cut WAV",
                   "actions": "offline parser intent and destination, no slide execution",
               }, "models": {}}
    for name, (_, folder) in CANDIDATES.items():
        baseline = evaluate(name, args.models / folder, examples)
        tuned = evaluate(name, args.output / name, examples)
        results["models"][name] = {"training": evidence[name], "baseline": baseline, "fine_tuned": tuned}
        for label, scores in (("baseline", baseline), ("fine-tuned", tuned)):
            print(name, label, {k: v for k, v in scores.items() if k != "clips"}, flush=True)
    save_json(args.output / "comparison.json", results)


if __name__ == "__main__":
    main()
