"""Install and locate the official local Demucs v4 checkpoints."""
from __future__ import annotations

import hashlib
import importlib.util
import shutil
import tempfile
import urllib.request
from pathlib import Path

STEMS_ROOT = Path(__file__).resolve().parents[1] / "models" / "stems"
VERSION = "4.1.0"
CHECKPOINTS = {
    "htdemucs": ("955717e8-8726e21a.th", "8726e21a993978c7ba086d3872e7608d7d5bfca646ca4aca459ffda844faa8b4"),
    "htdemucs_6s": ("5c90dfd2-34c22ccb.th", "34c22ccb381c6f9fdbf324f04e1e2fe21aaaf293f5ded163a162697ff9a02ddd"),
}
SOURCES = {
    "2": ("vocals", "no_vocals"),
    "4": ("vocals", "drums", "bass", "other"),
    "6": ("vocals", "drums", "bass", "guitar", "piano", "other"),
}


def install() -> None:
    from importlib.metadata import version

    if version("demucs") != VERSION:
        raise RuntimeError(f"Install Demucs {VERSION} before installing its models.")
    package = importlib.util.find_spec("demucs")
    config_root = Path(package.origin).parent / "remote"
    STEMS_ROOT.mkdir(parents=True, exist_ok=True)
    for model, (filename, digest) in CHECKPOINTS.items():
        target = STEMS_ROOT / filename
        verified = False
        if target.is_file():
            with target.open("rb") as existing:
                verified = hashlib.file_digest(existing, "sha256").hexdigest() == digest
        if not verified:
            print(f"Downloading {model}...", flush=True)
            url = f"https://dl.fbaipublicfiles.com/demucs/hybrid_transformer/{filename}"
            with tempfile.TemporaryDirectory(dir=STEMS_ROOT) as temp:
                download = Path(temp) / filename
                with urllib.request.urlopen(url, timeout=120) as source, download.open("wb") as output:
                    shutil.copyfileobj(source, output)
                with download.open("rb") as source:
                    if hashlib.file_digest(source, "sha256").hexdigest() != digest:
                        raise RuntimeError(f"Demucs download failed verification: {filename}")
                download.replace(target)
        shutil.copyfile(config_root / f"{model}.yaml", STEMS_ROOT / f"{model}.yaml")


if __name__ == "__main__":
    install()
