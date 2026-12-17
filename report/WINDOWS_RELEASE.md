# Hey Slides Windows release

## Build on Windows x64

Use Python 3.12 and the repository's virtual environment on the build
machine. The installed application has its own Python and CPU inference
runtime. It uses the three local fine-tuned checkpoints below.

| Release model | Checkpoint directory under models |
|---|---|
| Whisper Tiny English, fine-tuned (M1, default) | asr-comparison-v1/whisper-tiny.en |
| Whisper Base English | whisper-base.en-final-v1 |
| Wav2Vec2 English | asr-comparison-v1/wav2vec2-base-960h |

If the Tiny M1 weights are missing when launching from source, the app
selects the first available release checkpoint. The installer build
requires all three checkpoints. Keep each model's configuration, tokenizer,
and weights together.
The preparation scripts and checkpoint provenance are described in
[the comparison report](ASR_MODEL_COMPARISON.md). The private training
recordings and checkpoint files are distributed outside Git.

~~~powershell
.\.venv\Scripts\python.exe -m pip install torch==2.7.1+cpu --index-url https://download.pytorch.org/whl/cpu
.\.venv\Scripts\python.exe -m pip install -r requirements-release.txt -r requirements-build.txt
.\scripts\build_exe.ps1
~~~

PyInstaller stages the portable app at dist/release/HeySlides. Check it
before packaging. The following invokes the packaged self-test on a
short local 16 kHz mono PCM16 WAV that contains a spoken command.

~~~powershell
$exe = (Resolve-Path 'dist/release/HeySlides/HeySlides.exe').Path
$wav = (Resolve-Path 'path/to/command.wav').Path
$result = Start-Process $exe -ArgumentList @('--self-test','--test-wav',('"' + $wav + '"')) -Wait -PassThru
Get-Content "$env:LOCALAPPDATA/HeySlides/logs/self-test.txt"
$result.ExitCode
~~~

Once the portable build is verified, compile HeySlides-Setup.exe with
Inno Setup. Pass the path to ISCC.exe if it is outside an ordinary
installation directory or the PATH. Use a matching -OutputRoot argument
in both build scripts if building into a different output directory.

~~~powershell
.\scripts\build_setup.ps1 -Compiler 'C:\Path\To\ISCC.exe'
~~~

## User installation

Run HeySlides-Setup.exe and open Hey Slides from Start. Open one
PowerPoint presentation and press F5. In Hey Slides, click Connect to
PowerPoint and then Start Listening. Change the microphone and practice
in Test Setup. The optional recording switch is in Diagnostics and
applies to the next microphone session.

The per-user installer writes the application under
%LOCALAPPDATA%\Programs\HeySlides by default. Session diagnostics and
optional WAV recordings are under %LOCALAPPDATA%\HeySlides\logs.
Uninstall Hey Slides from Settings > Apps. User logs and recordings
have a separate location and are retained after uninstall. Third-party
notices are available in the installed Licenses folder and Start Menu.

## Verification checklist

- Source self-test loads the three fine-tuned models, transcribes a
  command WAV, opens the available input at 16 kHz mono, and imports
  PowerPoint COM.
- Source UI regression tests cover model choices, explicit start and
  stop, microphone selection and unavailable-device guidance, missing
  Slide Show guidance, and isolation of Demo Slides from PowerPoint.
  PowerPoint behavior is exercised with a simulated COM object.
- A source-level probe with a disposable PowerPoint Slide Show and
  simulated recognition events confirmed that the connected presentation
  reached slide 2. Test Setup then moved its demo deck to slide 4 while
  the real PowerPoint presentation stayed at slide 2.
- Run the packaged self-test and launch the built app on an eligible
  Windows machine. Verify a clean install without Python and with the
  internet disconnected. Confirm Start Menu launch, microphone access,
  all three local models, PowerPoint routing, and uninstall.

On the build host, Windows Application Control blocked the generated
unsigned HeySlides.exe before it could run the packaged self-test. No clean
Windows VM was available for this run. The installer wizard identifies
this package as a Review Candidate. Complete the packaged and clean
install checks before distributing it to customers.
