"""Install the released Windows Flash service and its matching private environment."""
from __future__ import annotations

import hashlib
import io
import os
import platform
import subprocess
import tempfile
import urllib.request
import zipfile
from pathlib import Path

from flash_runtime import FLASH_CLI, FLASH_MODELS, flash_env

RELEASE = "https://github.com/ACE-Music/ACE-Music-V1-Flash/releases/download/v0.1.0"
ARCHIVE_SHA256 = "1a1982e825ebe60ac4088f393bdfd11f14eb8864d9f640ed6420a7e033697475"
EXE_SHA256 = "081633e8b17a1eb5688065e3e17846509a4a1ab03767c56e2471a6affe29ab17"


def install_cli() -> None:
    if FLASH_CLI.is_file() and hashlib.sha256(FLASH_CLI.read_bytes()).hexdigest() == EXE_SHA256:
        return
    if os.name != "nt" or platform.machine().lower() not in {"amd64", "x86_64"}:
        raise SystemExit("The ACE Studio desktop installer requires Windows x64.")
    print("Downloading the official ACE Music v1 Flash 0.1.0 service…", flush=True)
    with urllib.request.urlopen(f"{RELEASE}/acemusic-windows-amd64.zip", timeout=90) as response:
        archive = response.read()
    if hashlib.sha256(archive).hexdigest() != ARCHIVE_SHA256:
        raise SystemExit("The downloaded archive failed its release checksum.")
    with zipfile.ZipFile(io.BytesIO(archive)) as bundle:
        executable = bundle.read("acemusic.exe")
    FLASH_CLI.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=FLASH_CLI.parent, delete=False) as staged:
        staged.write(executable)
    try:
        os.replace(staged.name, FLASH_CLI)
    finally:
        Path(staged.name).unlink(missing_ok=True)


def main() -> int:
    install_cli()
    return subprocess.call([str(FLASH_CLI), "setup", "--models", str(FLASH_MODELS)], env=flash_env())


if __name__ == "__main__":
    raise SystemExit(main())
