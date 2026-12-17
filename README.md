# Hey Slides — local speech recognition prototype

## Windows release

The Windows release opens with **Whisper Tiny English fine-tuned (M1)**
when its checkpoint is available. Whisper Base English and Wav2Vec2 English
are also available as release profiles. See the [Windows release guide](report/WINDOWS_RELEASE.md)
for the launcher, model files, and installer build.

## Original prototype

The original prototype used a pretrained local Vosk model for English speech-to-text,
**Direct commands** by default, an optional **Hey Slides** prefix, an internal five-slide viewer,
and a Windows PowerPoint slideshow adapter.
The student confirmed English–Indonesian presentations on 19 October. The live
desktop recognizer is still English-only; multilingual Whisper is currently an
offline evaluation/review candidate, not a live microphone option.
Pretrained models were accepted by the lecturer according to the student on
17 October 2026. The exact acceptance of the separate manual-feature branch
still needs to be established.

## Lecturer demo interface, 20 October 2026

The main screen now shows **Pengenalan pretrained** and **MFCC manual** side by
side, with Start/Stop, target selection, slide status, and action history. Vosk
still supplies all voice navigation. MFCC shows the real heatmap and numeric
features; it is explicitly **not a second trained recognizer** and supplies no
words or slide actions. No MFCC classifier has been added.

Audio/model/mode selectors, opt-in recording, playback, timing diagnostics,
feature export, and the text-only parser test are under **Pengaturan**. The
PowerPoint connect button appears when that target is selected. Defaults remain
Light English + Direct commands + Command assist; microphone and recording stay
off until the user starts/enables them. Detailed guide:
[Petunjuk demo untuk dosen](report/PANDUAN_DEMO_PROTOTIPE.md).

The UI layout lives in `app/demo_view.py`; session, inference, parser, MFCC math,
and PowerPoint routing retain their existing responsibilities. UI-only action
history is shortened but full source/target information remains in the local log.

Verification: 61 unit/regression tests, existing desktop integration, and new
layout checks at 960x660 and 1120x740 passed. The new check verifies hidden
settings, complete panel text, numeric feature output without navigation, and
settings accessibility. Test-window renders use simulated events and synthetic
feature input, not a real speech-accuracy demonstration:

```powershell
.\.venv\Scripts\python.exe -m scripts.verify_ui
.\.venv\Scripts\python.exe -m scripts.verify_demo_layout
# Optional: Windows render of the test window only, no microphone or Office.
.\.venv\Scripts\python.exe -m scripts.verify_demo_layout --capture logs/demo-ui-qa.png
```

## Run on this computer

Double-click **Start Prototype.cmd**, or use PowerShell:

```powershell
cd 'C:\Binus Semester 5\Speech Recognition\voice-slide'
& '.venv\Scripts\python.exe' -m app.main
```

Choose a microphone, click **Mulai mendengarkan**, and speak English. Audio is
processed locally. The microphone stays off until Start is clicked.

- Select **Direct commands (no wake phrase)**. This is the new application default.
- Say `Next slide` / `Next slides`, or `Previous slide` / `Previous slides`.
- Say `Go to slide five`, `Go to slides seven`, or `Go to slide one two` (slide 12).
- No held key or wake phrase is required while listening in Direct mode.
- Pause after each command so it can finalize. Additional words in the same
  utterance are not accepted as a command; normal speech still appears as text.
- Stop before changing the **Command mode** selector. **Require Hey Slides**
  retains the earlier prefix-based behavior: `Hey Slides, next slide` or
  `Hey Slide, previous slide`. A separately spoken prefix authorizes the next
  utterance within four seconds after prefix finalization.
- Direct mode accepts bare commands only; switch to wake mode to use a prefix.
- The text-only parser check bypasses recognition and is clearly labeled in the
  transcript/action history; it is for debugging, not proof of ASR accuracy.
- Stop disables actions immediately. Any remaining recognized text is preserved
  without executing it.

## Command assist and checking captured audio (Phase 7b)

Restart the application after updating. **Light English + Command assist** is
the initial configuration. Command assist is experimental and enabled by default;
uncheck it before Start to return to the original unrestricted-transcript parser.

The same PCM audio feeds two decoders sharing the pretrained model:

- Unrestricted ASR produces the actual `[MIC]` transcript. It remains unrestricted
  and is not silently corrected to resemble a command.
- Focused ASR uses a phrase grammar for next, previous, and numbered-slide
  commands; wake phrases are included only in **Require Hey Slides** mode.
  An accepted final candidate appears as
  `[COMMAND ASR]` and goes through the existing strict command parser.

When assist is enabled, only the focused channel can authorize voice actions;
the unrestricted transcript cannot execute a second copy of the same command.
Partial hypotheses never execute. `[unk]` hypotheses, missing/invalid word
scores, a minimum word score below 0.55, or a mean below 0.80 reject the candidate
and cancel pending wake authorization. These are experimental model-score
heuristics, **not calibrated probabilities or proof of intent**. Valid complete
command grammar remains required; the prefix is required only in wake mode.
A restricted decoder may still force incorrect
words or miss speech; real positive and negative recordings are essential.
The unrestricted recognizer's completed-utterance boundary also closes/resets
the focused segment so ordinary speech is not carried into the next command.
Focused word timestamps restart with each segment; they are not directly
comparable to wall-clock times or the unrestricted decoder's full-stream times.

To diagnose the audio instead of guessing from bad text:

1. Select the microphone carrying your voice and enable **Rekam input untuk evaluasi**.
2. Select Direct commands and click Start. Say a short ordinary sentence, then
   `Next slides` and `Previous slides`, pausing after each phrase.
3. Click Stop, then **Putar rekaman terakhir**.
4. Check whether your voice is clear, loud enough, and played at a natural speed.
   Silence, a distant voice, distortion, or unexpected speakers suggest checking
   microphone selection, Windows gain, or Remote Desktop redirection before
   judging the model. Clear audio can still expose an accent/model mismatch.

Recording is **off by default**. Enabling the checkbox writes only the PCM samples
actually processed by ASR into local `logs/input-<session>.wav`. No recording is
uploaded automatically. Capture is 16 kHz mono PCM16. An interrupted/overloaded
session can produce a partial file; its status is recorded in the session log.
Playback is disabled until listening stops to avoid feeding it back into ASR.
The operating system opens the captured WAV in its associated audio application.

For a repeatable comparison on that exact recording (no slide actions are sent):

```powershell
& '.venv\Scripts\python.exe' -m scripts.compare_command_decoders 'logs\input-YOUR-SESSION.wav' --command-mode direct --output 'logs\command-comparison.json'
```

The output preserves both transcripts, rejection reasons, word scores, and proposed
commands. EOF finalization in a file comparison is not evidence of live latency.
Command assist changes decoding constraints; it does **not** fine-tune the acoustic
model or change the role of our separate manual MFCC analysis.

## PowerPoint Windows (Phase 6)

1. Install the updated dependencies with the command below if this is an older checkout.
2. Open your presentation in **Windows desktop PowerPoint** and start its slideshow
   (F5, or Shift+F5 from the current slide). Use **All slides** in Set Up Slide Show.
3. In Hey Slides choose **PowerPoint**, then click **Hubungkan PowerPoint**.
   Exactly one slideshow must be running when you connect.
4. Check the connected presentation name and slide number, then click **Mulai mendengarkan**.
5. Say a complete command, then pause so recognition can finalize it.

```powershell
& '.venv\Scripts\python.exe' -m pip install -r requirements-prototype.txt
```

The left panel shows the last slide index read back from PowerPoint, not a slide
thumbnail or continuous screen capture. Connect/refresh updates it after manual
navigation; each action also reads the current index again before moving.
Buttons and the text-only parser check use the selected target too.

Next/previous navigate to a **different slide**, skip hidden slides, and stop at
the boundaries without ending the show. They do not step through individual
animations. An explicit go-to command can target a hidden slide. Number input
supports written digits 1–999, spoken cardinal numbers 1–99, or up to three
spoken digits (`one zero zero` = 100). The actual deck length limits the target.
`one hundred` and custom/range shows are not supported in this version.

The adapter uses COM directly, so keystrokes do not depend on the foreground
application. It attaches to the selected running show, never opens/saves/closes
your presentation, and never falls back to demo navigation on a failure. If the
show ends, changes identity, or PowerPoint becomes unavailable, reconnect before
continuing. Closing Office dialogs may resolve busy errors. Switching targets or
reconnecting stops microphone listening and clears command authorization. Stop
prevents later queued recognition events from dispatching actions; it does not
undo a command already dispatched to PowerPoint.

## Fresh installation (Python 3.12 recommended)

```powershell
py -3.12 -m venv .venv   # or: python -m venv .venv, if python is already 3.12
& '.venv\Scripts\python.exe' -m pip install -r requirements-prototype.txt
& '.venv\Scripts\python.exe' -m scripts.download_model
& '.venv\Scripts\python.exe' -m scripts.check_prototype
& '.venv\Scripts\python.exe' -m app.main
```

The default Light English model download is about 40 MB; installation requires internet,
but recognition does not. The app never downloads models automatically or sends
audio to a cloud API. Use `requirements-prototype.txt` and `check_prototype` for
this version. The original `requirements.txt`, dataset scripts, root planning
documents, and Bab 1–3 draft describe the earlier MFCC/SVM direction and have
not yet been consolidated or rewritten.

## Voice latency measurement

Every final recognition result is logged as a `latency` record in
`logs\session-*.jsonl`, measured from the end of the last recognized word (Vosk word
timestamps mapped to the time each 25 ms audio block reached the app; driver input
latency before the callback is not included):

- `endpoint_ms`: word end → recognizer emitted the final result (Vosk trailing-silence wait)
- `l1_ms`: word end → text shown in the transcript
- `l2_ms`: word end → slide changed and redrawn (executed commands only)

The last values are shown in Pengaturan → Diagnostik and in each Riwayat aksi row.
Summarize a measurement session (speak about 20 commands, then Stop):

```powershell
& '.venv\Scripts\python.exe' -m scripts.latency_report --out logs\latency-summary.md --csv logs\latency.csv
```

`scripts.endpoint_sweep` replays a recorded WAV (enable "Rekam input" in Pengaturan)
with different Vosk endpoint silence settings and reports the endpoint wait and when
the complete command first appeared as a partial result:

```powershell
& '.venv\Scripts\python.exe' -m scripts.endpoint_sweep logs\input-<session>.wav --silence 0.5 0.3 0.2 --expect next,previous,goto:3
```

On a synthetic Windows TTS recording (4 commands), the live app measured L2 median
≈1015 ms, almost all of it the endpoint wait (≈940 ms). Lowering the endpoint silence
from 0.5 s to 0.2 s cut the offline wait from ≈905 ms to ≈560 ms, while the full
command text already appeared as a partial ≈205 ms after the last word. These are
TTS numbers only; real speakers must be measured with the commands above.

**Endpoint silence (default 0.3 s).** Commands run only on final results, and Vosk
finalizes after a stretch of silence. Pengaturan → "Jeda akhir perintah" chooses
0.3 s (default, measured best on the 23 Nov recording: 19–20/20 correct, L2 median
≈1032 → ≈737 ms) or the Vosk default 0.5 s. Vosk 0.3.45 reads this from
`conf/model.conf` at load time, so the app rewrites endpoint rules 2–4 there and keeps
the first original as `model.conf.original`. Offline scripts that load the model
afterwards use the same setting; `scripts.endpoint_sweep` sets its own values. See
`report/Latency_Evaluation_2026-11-23.md`.

At session start the general recognizer decodes 2 s of synthetic audio and resets
(`StreamingRecognizer.warm_up`). Without this, the first spoken word triggered a
one-time ≈560 ms decode that could exceed the 500 ms stale-audio limit and stop
listening.

## Portable Windows build (.exe)

Build a folder that runs on Windows 10/11 without Python or internet. Do this after
the fresh installation above, so `.venv` and the Light English model exist:

```powershell
& '.venv\Scripts\python.exe' -m pip install -r requirements-build.txt
powershell -ExecutionPolicy Bypass -File scripts\build_exe.ps1
```

Output:

- `dist\HeySlides\HeySlides.exe`: double-click to open the app.
- `dist\HeySlides-win64.zip` (about 80 MB): share this zip with testers.
  They extract the whole folder and run the `.exe`. The `models` and `_internal`
  folders must stay next to it.

The Vosk model is bundled under `models\` beside the exe. Session logs and WAV
recordings are written to `logs\` beside the exe. `HeySlides.exe --self-test`
loads the model, checks the microphone at 16 kHz mono and pywin32 COM, writes
`logs\self-test.txt`, and exits with code 0 (pass) or 1 (fail). The build is
unsigned, so Windows SmartScreen may warn on first launch ("More info" → "Run anyway").
During development keep using `python -m app.main`.

## Recognition quality and model comparison (Phase 7a)

The **ASR model** selector offers two unrestricted English recognizers:

| Profile | Model | Download |
|---|---|---|
| Light English (default / original baseline) | vosk-model-small-en-us-0.15 | About 40 MB |
| Balanced English (experimental) | vosk-model-en-us-0.22-lgraph | About 128 MB |

Vosk publishes lower errors for the balanced model on its listed LibriSpeech and
TED-LIUM benchmarks. This motivates trying it, but does not prove improvement
on your accent, microphone, or room. It also costs more CPU/memory; the model
download size is not its runtime memory usage. Both modes retain full English
transcription; neither forces every utterance into our command vocabulary.

**Live-stream caveat:** the balanced model passed offline decoding, but real-time
synthetic callback replay on the development computer exceeded stale-audio limits,
including a trial at 2500 ms. It is therefore experimental and is **not the new
default or a validated fix**. Prefer offline recording comparison first. In live
mode it may stop rather than execute a delayed action. The final limits are
500 ms / 12 queued blocks for Light and 1000 ms / 48 blocks for Balanced;
limits apply before and after decoding. These limits are safeguards, not achieved
latencies. No claim of 200 ms compliance follows from either setting.

Stop listening before changing models. The model is reloaded on the next Start.
Missing models produce an installation instruction instead of silently falling
back to another recognizer. To install either profile explicitly:

```powershell
& '.venv\Scripts\python.exe' -m scripts.download_model --profile balanced
& '.venv\Scripts\python.exe' -m scripts.download_model --profile light
```

For a Direct-mode test, say **Next slides** as one phrase, then pause.
Repeat with **Previous slides** and **Go to slide seven** (use a deck with at
least seven slides). In Require Hey Slides mode, prepend the wake phrase.
Wrong words such as `next line` or `a slight`
are not automatically rewritten into commands; guessing those could cause false
actions. A correctly transcribed command can still be rejected if additional
words are included in the same utterance, because the grammar remains strict.

The input-level label reports RMS in dBFS. `quiet / no speech` below -40 dBFS and
the near-clipping indicator are diagnostic heuristics, not calibrated loudness,
SNR, or confidence scores. Silence naturally appears quiet. Check the level
**while speaking**: persistently quiet speech suggests checking the selected
microphone, distance, and Windows input gain. Clipping suggests reducing gain.
Audio-level summaries and the selected model profile are included in local logs;
raw microphone audio is saved only if the diagnostic recording checkbox is enabled.

When using Remote Desktop, ensure the selected input actually carries your
forwarded microphone rather than the remote computer's room microphone. Compare
with a direct local microphone test if possible. The application cannot infer
this routing from a wrong transcript.

For a repeatable comparison of the same real recording:

```powershell
& '.venv\Scripts\python.exe' -m scripts.transcribe_wav 'your-recording.wav' --profile light --output 'logs\light.json'
& '.venv\Scripts\python.exe' -m scripts.transcribe_wav 'your-recording.wav' --profile balanced --output 'logs\balanced.json'
```

Compare reference text, command success, ordinary-speech false actions, and
processing time. Swapping models is not training or fine-tuning. The separate
manual MFCC branch remains separate and unchanged.

## Architecture and manual features

```text
Microphone (16 kHz mono PCM16, 25 ms blocks)
  -> bounded audio queue -> unrestricted Vosk -> MIC transcript
                         -> focused Vosk -> score/unknown gate (assist enabled)
  -> strict completed-phrase parser from the selected recognition channel
  -> selected target: internal slide viewer OR PowerPoint COM adapter
  -> slide state read-back / explicit error

Same audio -> one-second rolling buffer -> manual NumPy MFCC -> feature panel
```

`app/features.py` explicitly implements framing (25 ms / 10 ms hop), Hamming
window, FFT power spectrum (512 points), 40 triangular HTK-Mel filters,
natural log energies, and orthonormal DCT-II (13 coefficients). Delta and
delta-delta use edge replication; mean/std/min/max pooling produces 156 values.
There is no pre-emphasis, liftering, or automatic gain normalization in this
educational branch. Incomplete frames are not centered or filled with future
audio; very short inputs are padded to one frame. Heatmap normalization is for
display only. The optional save button exports features and metadata to JSON.

**These manual features are not the inputs to Vosk.** Vosk's pretrained model
uses its own internal feature pipeline. Allowing pretrained models does not by
itself establish that this arrangement meets the lecturer's manual-extraction
requirement. If the manually extracted features must drive recognition, the
recognizer integration needs a separate design decision. We do not claim that
the current app implements full ASR from our own MFCC features.

## Timing and known limits

- Decode call time, MFCC analysis time, and queue age are separate measurements.
  None is the complete time from a spoken word ending to text appearing.
- Commands execute only on completed utterances. Endpoint detection may wait
  for silence. The maximum 200 ms target is **not validated** and this initial
  implementation may exceed it.
- The transcript decoder has no restricted grammar. Command assist adds a
  separate restricted decoder; it does not turn free transcription into commands.
- Strict parsing intentionally rejects embedded/negated/extra-word phrases.
  It cannot understand intent; an example command spoken exactly like a real
  command can still trigger. Recognition mistakes can miss or falsely produce
  a prefix. Actual recordings and user testing are necessary.
- Repeated partial hypotheses never trigger actions. Replayed final event IDs
  are ignored; separate identical commands remain valid.
- The audio queue is bounded. Overflow or excessive backlog stops listening
  instead of dispatching commands from stale audio. Devices must support 16 kHz
  mono input; select another input if the driver rejects this format.
- Canva integration, completed real-speaker evaluation, and the user
  study are not included yet. Previous project report sections need revision before
  submission because the model choice and scope have changed.

## Checks and reproducible file decoding

```powershell
& '.venv\Scripts\python.exe' -m unittest discover -s tests -v
& '.venv\Scripts\python.exe' -m scripts.check_prototype
& '.venv\Scripts\python.exe' -m scripts.verify_ui
& '.venv\Scripts\python.exe' -m scripts.transcribe_wav 'your-recording.wav' --output 'logs\file-result.json'
```

WAV input must be uncompressed mono 16 kHz, signed 16-bit PCM. Add `--realtime`
to feed samples at audio speed. File replay uses the same recognizer/parser;
its EOF flush is labeled and is not proof of live recognition latency.
Unit tests verify command rules and DSP properties, not recognition quality.

The PowerPoint unit tests use COM-like fakes and the UI integration check does
not open Office. To opt into a real adapter check, close PowerPoint first and run:

```powershell
& '.venv\Scripts\python.exe' -m scripts.verify_powerpoint_live --run
```

This creates only an unsaved blank test presentation, checks actual navigation
and closed-show rejection, and closes its own fixture. It refuses to run if
PowerPoint is already running. It does not capture speech or measure spoken
command latency. `adapter_ms` in action logs measures the COM call and slide-index
read-back, not visible rendering completion or word-to-action latency.

Session logs contain recognized text, decisions, action sources, and processing
measurements in local `logs/*.jsonl`. Raw microphone audio is saved only through
the opt-in diagnostic recording control. Logs
and downloaded models are ignored by Git. Synthetic-audio smoke tests, if
present in logs, are engineering checks and must not be reported as user-study
results or real-speaker WER.

### Verified during initial development, 17 October 2026

- 14 unit tests passed, covering command authorization, replay suppression,
  intentional repeats, boundaries, and MFCC mathematical properties.
- Desktop widget/event smoke checks passed, including partial text not executing
  and a final event queued before Stop not causing an action afterward.
- Runtime packages and the local model loaded successfully. The default input
  device reported support for 16 kHz mono PCM16; actual live microphone
  recognition still needs the student's spoken test.
- Windows synthetic speech was decoded by the actual Vosk model: the ordinary
  sentence was transcribed without an action, and both Hey Slides commands were
  transcribed and parsed correctly. Initial short files finalized at EOF;
  this is not evidence of live endpoint response time or accuracy on real users.
- A continuous synthetic recording with silence between the three phrases also
  produced the expected ordinary/next/previous results through normal endpoint
  finalization, without relying on EOF to finalize those phrases.

### Phase 6 verification, 17 October 2026

- Command/feature/PowerPoint unit checks and desktop integration checks passed.
  Adapter fakes cover connection failures, hidden slides, manual navigation,
  read-back mismatch, stale show identity, slide boundaries, and invalid numbers.
- A separate real PowerPoint run passed: 1 → 3 skipped hidden slide 2,
  previous returned to 1, go-to reached 4, next at the last slide kept it at 4,
  and a command after ending the show was rejected. No user presentation was used.
- This validates the adapter, not recognition of a real user's voice. The 200 ms
  requirement, accents/noise, and the manual-feature requirement still need evaluation.

### Phase 7a engineering checks, 17 October 2026

- Both official model profiles loaded and transcribed the same continuous
  synthetic recording. The ordinary sentence produced no action, and next /
  previous phrases produced the expected parser decisions with both models.
  These samples do not establish that either model is better for the student.
- Real-time callback replay exposed unacceptable decode bursts for the balanced
  model. Light remains the default; the balanced model is an offline comparison
  candidate and experimental live option. Further model/decoder work is needed.
- Model-path selection, reload-on-profile-change, plural command handling,
  input indicators, and existing regression/UI checks passed.
- Real recordings, comparison metrics, the user study, and latency evaluation
  remain outstanding. Phase 7 as a whole is not complete.

### Phase 7b engineering checks, 17 October 2026

- Unit checks cover score rejection, both prefix variants, strict parsing after
  focused decoding, endpoint coordination, channel separation, exact PCM capture,
  duplicate suppression, and existing behavior. Desktop integration checks passed.
- Actual Light-model decoding of synthetic speech recognized next/previous and
  the singular-prefix/plural-command variant. Tested ordinary, similar-sounding,
  negated, quoted-example, and Marvin-without-a-configured-prefix samples did not
  propose actions. These limited samples do not establish a false-action rate.
- A continuous ordinary-speech/command replay passed through the real-time
  callback/queue path with both decoders and MFCC active, without queue errors.
  Endpoint coordination avoids carrying old
  unknown speech into a later command. These are synthetic engineering checks,
  not proof of performance with the student's voice or of the 200 ms constraint.
- Captured real audio and the corresponding reference text are still required
  to determine whether the recognition problem is audio delivery, model mismatch,
  or both. Phase 7 remains incomplete.

### Phase 7c recorded-audio evaluation, 17 October 2026

The [evaluation report](report/Phase_7c_Evaluation.md) covers six real recordings
(192.35 seconds), their live action logs, and a local Whisper base.en comparison.
The latest recording executed next, previous, and goto 7. Earlier recordings
remain inconsistent. On the only complete confirmed reference (12 words),
unrestricted Vosk had 11 word errors and unrestricted Whisper had 3; focused
Vosk had none on this command-only clip. This does not measure general speech
accuracy. Whisper still missed wake phrases and omitted earlier speech in the
longest clip, so the desktop recognizer has not been replaced.

Optional offline evaluation setup, from the repository in PowerShell:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-evaluation.txt
.\.venv\Scripts\python.exe -m scripts.download_whisper_evaluation
$clips = Get-ChildItem logs/input-*.wav
.\.venv\Scripts\python.exe -m scripts.benchmark_recognizers @($clips.FullName)
.\.venv\Scripts\python.exe -m scripts.audit_recorded_sessions logs/session-YOUR-SESSION.jsonl
```

Downloading dependencies/model requires internet; decoding uses local model files
only and uploads no recordings. The download pins the resolved Hub revision and
checks the published model SHA256. If the Hub transfer helper stalls, retry with
`$env:HF_HUB_DISABLE_XET = '1'` before the download command.
The benchmark reads validated PCM WAVs directly into arrays, avoiding a PyAV file
reader API incompatibility found in the evaluation environment.

To score WER, pass `--references logs/evaluation-references.json`. Its JSON maps
WAV basenames to objects with `text`, `confirmed: true`, and `complete: true`.
Only provide a complete, human-confirmed transcript of the entire clip. Missing
or partial references remain unscored. Raw hypotheses, references, audio hashes,
and timing results stay in ignored `logs/`. Do not commit private recordings or
transcripts. Offline proposed actions include EOF finalization and are not actual
slide actions. Offline RTF is throughput, not proof of the 200 ms requirement.

### Phase 7d direct command experiment, 19 October 2026

- The desktop default is now **Direct commands (no wake phrase)**. The selector
  retains **Require Hey Slides** for comparison and is locked during listening.
- Parser and focused decoder use the same mode. Score gates, unknown rejection,
  full-transcript separation, event deduplication, Stop protection, and
  PowerPoint deck validation remain active. Model weights have not changed.
- Automated checks: 55 unit/regression tests and desktop integration passed.
  Actual Vosk decoding of Windows synthetic speech proposed next, previous,
  and goto 7 for bare commands. Ordinary, embedded-command, and negated-command
  samples proposed no actions. This is a limited engineering check, not a user
  accuracy or false-action-rate result. The student must test fresh bare-command
  recordings; old recordings containing a wake phrase are not matched test data.
- Say a normal presentation sentence between commands and check action history
  for unwanted navigation. Direct mode removes explicit wake authorization, so
  recognition errors can still result in an unintended valid-looking command.
- File comparison tools keep wake mode as their backward-compatible default;
  pass `--command-mode direct` to `scripts.compare_command_decoders` for this mode.
  The existing Phase 7c benchmark/report remains a historical wake-mode evaluation.

The current deliverable is a Windows desktop application. A browser interface
deployed on Vercel is a later deliverable, not implemented or deployed in this
phase. Recognition, MFCC, and command modules are separate from Tkinter and can
be reused behind a browser interface or another audio adapter. A future web
deployment must choose where ASR runs and use browser-based slides or a local
companion for Windows PowerPoint. Hosted code cannot use this laptop's COM
adapter directly. Keep both interfaces against shared command semantics rather
than duplicating recognition logic. No hosting architecture is committed yet.

### Phase 7e Whisper small.en and segmentation, 19 October 2026

The [comparison report](report/Phase_7e_Whisper_Comparison.md) records all five
model/segmentation configurations, including the historical base.en baseline.
Small.en did not consistently beat base.en: its best tested configuration tied
the prior 25% WER on the only complete confirmed 12-word reference. Tiny isolated
VAD spans caused errors and substantial decoding cost. Grouped context recovered
more distinctions in the long clip but is not validated general transcription.
The live desktop recognizers remain unchanged; `app/whisper_recognition.py` is
currently an evaluation module, not a new option on the microphone screen.

Download the optional candidate and compare local recordings:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-evaluation.txt
.\.venv\Scripts\python.exe -m scripts.download_whisper_evaluation --model small.en
$clips = Get-ChildItem logs/input-*.wav
.\.venv\Scripts\python.exe -m scripts.benchmark_recognizers @($clips.FullName) --whisper-model models/faster-whisper-small.en --segmentation context --references logs/evaluation-references.json --output logs/benchmark-small-context.json
```

Use `--segmentation whole` for the old internal-VAD path or `--segmentation vad`
for independently decoded VAD spans. Keep outputs separate. The default command
comparison mode is wake, matching the older recordings; add `--command-mode
direct` for new bare-command recordings. Decoding uses no answer prompt, command
hotwords, cloud service, or presentation actions. It consumes the full generator.
The downloader now uses standard HTTPS for model weights, reports progress, and
checks the published SHA256 before installing them. `--model base.en` remains
available. No models or private speech are committed.

Next use the [controlled reading script](report/Recognition_Test_Script.md) to
obtain a complete ordinary-speech reference and direct-command action checks.
The script is not ground truth until the actual spoken wording is confirmed.
Only English recognition has been compared here; Indonesian or mixed-language
presentations require a multilingual candidate. These offline timings do not
validate live CPU coexistence or the 200 ms target. Sixty regression tests pass.

### Phase 7f multilingual preparation, 19 October 2026

The [multilingual preparation report](report/Phase_7f_Multilingual_Preparation.md)
records the change in target and its evidence limits.
After the student confirmed English–Indonesian presentation speech, the target
candidate changed from `small.en` to multilingual **small**. English-only models
are not the appropriate target for Indonesian passages. Automatic language
detection and `task=transcribe` are supported by the evaluation helpers; the
task requests transcription rather than translation, but code-switching can
still fail or be rendered in the dominant language. A real mixed-language
recording with a verified transcript is required before judging accuracy.

```powershell
.\.venv\Scripts\python.exe -m scripts.download_whisper_evaluation --model small
.\.venv\Scripts\python.exe -m scripts.transcribe_whisper_wav logs/input-YOUR-SESSION.wav --model small --language auto --output logs/mixed-review.json
```

The review tool prints the transcript and saves JSON locally. It opens no
microphone and sends no slide actions. It defaults to multilingual small;
English-only candidates require explicit `--language en`. To compare models on
new direct-command recordings, the benchmark also accepts `--language auto`
and `--command-mode direct` with `--whisper-model models/faster-whisper-small`.

Follow the [mixed-language reading script](report/Mixed_Language_Test_Script.md)
for the next capture. Desktop `[MIC]` remains Vosk English, even when the
multilingual model is downloaded. The capture WAV is reviewed separately.
Navigation commands remain English. This phase does not integrate a new live
backend or claim mixed-language accuracy or 200 ms compliance.

Both multilingual whole/auto and grouped-context/auto completed all six older
clips. Each had three substitutions on the only confirmed 12-word clip (25% WER).
Total offline decoding was 49.75s and 57.62s respectively for 192.35s of audio.
Grouped context reduced the long-clip repetition seen in whole mode, but errors
remain. These English-command recordings do not validate bilingual recognition.
The review CLI ran successfully on a real saved WAV; 61 regression tests pass.

## Phase commits

The prototype baseline (Phases 2–5) is commit `8e272ec`. Phase 6 adds PowerPoint
control and slide-number commands. Phase 7a adds a selectable larger recognizer
and audio diagnostics in response to real recognition failures. Complete and check one phase, then commit
its code, tests, documentation, and AI log together. Exclude environments,
downloaded models, recordings, and local logs. Phase 7 is evaluation; Phase 8 is
final documentation and delivery. Allowing pretrained ASR is settled; lecturer
acceptance of our separate manual-MFCC analysis branch is still pending.

Phase 7b adds command-focused decoding alongside transcription and opt-in input
capture. It is a recognition-improvement experiment, not a completed user study.

## Sources

- Vosk model list and Apache-2.0 license for the selected model:
  https://alphacephei.com/vosk/models
- Vosk Python streaming API example (consulted for interface behavior):
  https://github.com/alphacep/vosk-api/blob/master/python/example/test_microphone.py
- Vosk restricted-vocabulary example and audio-quality debugging guidance:
  https://github.com/alphacep/vosk-api/blob/master/python/example/test_words.py
  https://alphacephei.com/vosk/accuracy
- Kaldi feature extraction background:
  https://kaldi-asr.org/doc/feat.html
- PowerPoint GotoSlide and current-slide read-back:
  https://learn.microsoft.com/en-us/office/vba/api/powerpoint.slideshowview.gotoslide
  https://learn.microsoft.com/en-us/office/vba/api/powerpoint.slideshowview.slide

The NumPy MFCC implementation, command grammar, application, and tests are
project code. Model accuracy must be evaluated on our own recordings.
