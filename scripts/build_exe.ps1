# Build a Windows x64 onedir bundle with all three fine-tuned CPU models.
param([string]$OutputRoot = "dist/release")
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root
$python = Join-Path $root ".venv/Scripts/python.exe"
if (-not (Test-Path -LiteralPath $python)) { throw "Create the project's .venv first." }
$destination = [IO.Path]::GetFullPath((Join-Path $root $OutputRoot))
$distRoot = [IO.Path]::GetFullPath((Join-Path $root "dist"))
if (-not $destination.StartsWith($distRoot + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
    throw "OutputRoot must point to a subfolder of the repository's dist directory."
}
$dist = Join-Path $destination "HeySlides"
if (Test-Path -LiteralPath $dist) { throw "Build output already exists. Choose a fresh -OutputRoot." }
& $python -m scripts.stage_windows_release --check
if ($LASTEXITCODE) { throw "Release inputs are incomplete." }

$build = Join-Path $root "build/release"
New-Item -ItemType Directory -Force -Path $build | Out-Null
$flags = @(
    "--noconfirm", "--onedir", "--windowed", "--name", "HeySlides",
    "--specpath", $build, "--workpath", $build, "--distpath", $destination,
    "--collect-data", "customtkinter",
    "--collect-data", "faster_whisper",
    "--collect-submodules", "transformers.models.whisper",
    "--collect-submodules", "transformers.models.wav2vec2",
    "--hidden-import", "win32com.client",
    "--exclude-module", "vosk",
    "--exclude-module", "torchvision",
    "--exclude-module", "torchaudio",
    "--exclude-module", "tensorflow",
    "--exclude-module", "jax",
    (Join-Path $root "voice_slide_control.py")
)
& $python -m PyInstaller @flags
if ($LASTEXITCODE) { throw "PyInstaller failed with exit code $LASTEXITCODE." }
& $python -m scripts.stage_windows_release $dist
if ($LASTEXITCODE) { throw "Staging models or licenses failed." }
Write-Host "Portable application: $(Join-Path $dist 'HeySlides.exe')"
