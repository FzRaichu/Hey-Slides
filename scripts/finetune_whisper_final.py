"""Train Whisper on the finalized speaker split and verify the saved checkpoint."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import random

import torch
from torch.nn.utils.rnn import pad_sequence
from transformers import WhisperForConditionalGeneration, WhisperProcessor
from transformers.modeling_outputs import BaseModelOutput

from app.commands import CommandParser
from scripts.evaluation_metrics import word_errors
from scripts.finetune_whisper_pilot import confirmed_clips, digest, prepare_examples

REVISION = "911407f4214e0e1d82085af863093ec0b66f9cd6"
BASE_HASH = "d4dd5542fd6a1d35639e21384238f3bfe6c557c849d392b5905d33ee29e71db5"
DECODER = {"do_sample": False, "num_beams": 1, "max_new_tokens": 64}


def batches(items, size):
    for offset in range(0, len(items), size):
        yield items[offset:offset + size]


def audio_batch(examples):
    return {key: torch.cat([audio[key] for _, audio, _ in examples]) for key in examples[0][1]}


def load(path):
    model = WhisperForConditionalGeneration.from_pretrained(path, local_files_only=True, use_safetensors=True)
    model.config.forced_decoder_ids = None
    model.generation_config.forced_decoder_ids = None
    model.eval()
    return model


def evaluate(model, processor, examples, size):
    clips = []
    with torch.inference_mode():
        for batch in batches(examples, size):
            ids = model.generate(**audio_batch(batch), **DECODER)
            for (row, _, _), hypothesis in zip(batch, processor.batch_decode(ids, skip_special_tokens=True)):
                parser = CommandParser(require_prefix=False)
                expected = parser.accept(row["intended_transcript"], "expected")
                actual = parser.accept(hypothesis, "actual")
                reference = row["transcript"]
                clips.append({"file": row["file"], "audio_sha256": row["audio_sha256"],
                              "reference": reference, "hypothesis": hypothesis.strip(),
                              **word_errors(reference, hypothesis),
                              "correct_command": bool(expected.action) and
                              (actual.action, actual.target_slide) == (expected.action, expected.target_slide)})
    return {"wer": sum(c["errors"] for c in clips) / sum(c["reference_words"] for c in clips),
            "commands_correct": sum(c["correct_command"] for c in clips), "count": len(clips), "clips": clips}


def encode(model, examples, size):
    encoded = []
    with torch.no_grad():
        for batch in batches(examples, size):
            states = model.model.encoder(audio_batch(batch)["input_features"]).last_hidden_state
            encoded.extend((state, labels.squeeze(0)) for state, (_, _, labels) in zip(states, batch))
    return encoded


def loss_for(model, batch):
    states, labels = zip(*batch)
    return model(encoder_outputs=BaseModelOutput(last_hidden_state=torch.stack(states)),
                 labels=pad_sequence(labels, batch_first=True, padding_value=-100), use_cache=False).loss


def epoch_loss(model, examples, size, optimizer=None):
    losses, tokens = 0.0, 0
    for batch in batches(examples, size):
        if optimizer is not None:
            optimizer.zero_grad(set_to_none=True)
        loss = loss_for(model, batch)
        if not torch.isfinite(loss):
            raise RuntimeError("Non-finite loss")
        if optimizer is not None:
            loss.backward()
            optimizer.step()
        count = sum(label.numel() for _, label in batch)
        losses += loss.item() * count
        tokens += count
    return losses / tokens


def save_json(path, payload):
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def run(manifest, checkpoint, output, threads):
    config = {"seed": 42, "epochs": 3, "learning_rate": 1e-5, "batch_size": 4,
              "threads": threads, "optimizer": "AdamW", "device": "cpu",
              "trainable": "last decoder layer", "selection": "lowest validation token loss",
              "generation": DECODER}
    manifest_hash = hashlib.sha256(manifest.read_bytes()).hexdigest()
    if hashlib.sha256((checkpoint / "model.safetensors").read_bytes()).hexdigest() != BASE_HASH:
        raise ValueError("Expected the original OpenAI Whisper base.en checkpoint")
    splits = confirmed_clips(manifest)
    if [len(splits[k]) for k in ("train", "validation", "test")] != [174, 60, 60]:
        raise ValueError("Expected the finalized 174/60/60 split")
    output.mkdir(parents=True, exist_ok=False)
    size = config["batch_size"]
    torch.set_num_threads(threads)
    torch.manual_seed(config["seed"])
    rng = random.Random(config["seed"])
    processor = WhisperProcessor.from_pretrained(checkpoint, local_files_only=True)
    model = load(checkpoint)
    test = prepare_examples(processor, model, manifest, splits["test"])
    baseline = evaluate(model, processor, test, size)
    save_json(output / "baseline.json", {"manifest_sha256": manifest_hash, "config": config,
                                        "pretrained_sha256": BASE_HASH, **baseline})
    print("Baseline saved", {k: v for k, v in baseline.items() if k != "clips"}, flush=True)

    for p in model.parameters():
        p.requires_grad_(False)
    for p in model.model.decoder.layers[-1].parameters():
        p.requires_grad_(True)
    trained = [(name, p) for name, p in model.named_parameters() if p.requires_grad]
    initial = digest(trained)
    original = [p.detach().clone() for _, p in trained]
    encoded = {}
    for split in ("train", "validation"):
        encoded[split] = encode(model, prepare_examples(processor, model, manifest, splits[split]), size)
        print(f"Encoded {split}", flush=True)
    optimizer = torch.optim.AdamW([p for _, p in trained], lr=config["learning_rate"])
    history, best, best_epoch, best_weights = [], float("inf"), None, None
    with torch.no_grad():
        validation_baseline = epoch_loss(model, encoded["validation"], size)
    for epoch in range(1, config["epochs"] + 1):
        rng.shuffle(encoded["train"])
        # Whisper base.en has no training dropout in this frozen-feature run.
        train_loss = epoch_loss(model, encoded["train"], size, optimizer)
        with torch.no_grad():
            validation_loss = epoch_loss(model, encoded["validation"], size)
        history.append({"epoch": epoch, "train_loss": train_loss, "validation_loss": validation_loss})
        save_json(output / "training-progress.json", history)
        print(history[-1], flush=True)
        if validation_loss < best:
            best, best_epoch = validation_loss, epoch
            best_weights = [p.detach().clone() for _, p in trained]
    del encoded
    with torch.no_grad():
        for (_, parameter), best_value in zip(trained, best_weights):
            parameter.copy_(best_value)
    final = digest(trained)
    changed = sum(torch.count_nonzero(p.detach() != old).item() for (_, p), old in zip(trained, original))
    if final == initial or not changed:
        raise RuntimeError("No pretrained parameter changed")
    tuned = evaluate(model, processor, test, size)
    model.save_pretrained(output, safe_serialization=True)
    processor.save_pretrained(output)
    trainable_names = {name for name, _ in trained}
    del model, optimizer, trained
    saved = load(output)
    reloaded = [(name, p) for name, p in saved.named_parameters() if name in trainable_names]
    repeated = evaluate(saved, WhisperProcessor.from_pretrained(output, local_files_only=True), test, size)
    if digest(reloaded) != final or repeated != tuned:
        raise RuntimeError("Reload did not reproduce learned weights and test results")
    evidence = {"checkpoint_source": "openai/whisper-base.en", "checkpoint_revision": REVISION,
                "pretrained_sha256": BASE_HASH, "manifest_sha256": manifest_hash,
                "environment": {"python": platform.python_version(), "torch": torch.__version__},
                "config": config, "splits": splits, "validation_baseline_loss": validation_baseline,
                "history": history, "selected_epoch": best_epoch, "changed_values": changed,
                "trainable_before_sha256": initial, "trainable_after_sha256": final,
                "baseline": baseline, "fine_tuned": tuned, "reload_reproduced": True}
    save_json(output / "results.json", evidence)
    print("Fine-tuned and reloaded", {k: v for k, v in tuned.items() if k != "clips"}, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--checkpoint", type=Path, default=Path("models/whisper-base.en-trainable"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--threads", type=int, default=6)
    args = parser.parse_args()
    run(args.manifest, args.checkpoint, args.out, args.threads)
