"""Validate release inputs and stage offline model assets and license notices."""
import argparse
from importlib.metadata import distributions
from pathlib import Path
from shutil import copy2
import sys

from app import config

WEIGHTS = ("config.json", "preprocessor_config.json", "tokenizer_config.json",
           "special_tokens_map.json", "vocab.json", "model.safetensors")
WHISPER = ("generation_config.json", "merges.txt", "normalizer.json", "added_tokens.json")
NOTICE_PREFIXES = ("license", "notice", "copying", "copyright", "thirdpartynotices")


def model_inputs():
    for key in config.RELEASE_MODEL_PROFILES:
        folder = Path(config.LIVE_MODEL_PROFILES[key]["name"])
        source = config.PROJECT_ROOT / "models" / folder
        names = WEIGHTS + WHISPER if key in config.WHISPER_LIVE_PROFILES else WEIGHTS
        files = [source / name for name in names]
        missing = [str(file) for file in files if not file.is_file() or not file.stat().st_size]
        if missing:
            raise FileNotFoundError("Missing release model files: " + ", ".join(missing))
        yield folder, files


def stage_notices(target):
    target.mkdir(parents=True, exist_ok=True)
    for file in (config.PROJECT_ROOT / "licenses").glob("*.txt"):
        copy2(file, target / file.name)
    for package in distributions():
        name = package.metadata["Name"]
        # Preserve package-level notices and embedded third-party attribution.
        for relative in package.files or []:
            if relative.name.lower().startswith(NOTICE_PREFIXES) and ".." not in relative.parts:
                source = Path(package.locate_file(relative))
                if source.is_file():
                    directory = target / name / relative.parent
                    directory.mkdir(parents=True, exist_ok=True)
                    copy2(source, directory / source.name)
    python_root = Path(sys.base_prefix)
    copy2(python_root / "LICENSE.txt", target / "CPython-LICENSE.txt")
    for file in (python_root / "tcl").glob("*/license.terms"):
        copy2(file, target / f"{file.parent.name}-license.terms")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path, nargs="?")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    inputs = list(model_inputs())
    if args.check:
        for folder, files in inputs:
            print(folder, f"{sum(p.stat().st_size for p in files) / 1024**2:.0f} MiB")
        return
    if args.bundle is None or not (args.bundle / "HeySlides.exe").is_file():
        parser.error("Expected the completed HeySlides onedir folder")
    for folder, files in inputs:
        destination = args.bundle / "models" / folder
        destination.mkdir(parents=True, exist_ok=True)
        for file in files:
            copy2(file, destination / file.name)
    stage_notices(args.bundle / "Licenses")
    (args.bundle / "README.txt").write_text(
        "Hey Slides for Windows x64\n\n"
        "Open HeySlides.exe, or use the Start Menu shortcut after installation.\n"
        "Start one desktop PowerPoint Slide Show (F5), then connect.\n"
        "Select Start Listening when ready. Test Setup uses its own demo deck.\n"
        "Models are bundled. Logs and optional recordings are under\n"
        "%LOCALAPPDATA%\\HeySlides\\logs. See Licenses for third-party notices.\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
