"""Shared installation paths and offline readiness checks for Studio's Flash service."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FLASH_HOME = ROOT / "python" / "flash"
FLASH_CLI = FLASH_HOME / "bin" / "acemusic.exe"
FLASH_MODELS = ROOT / "models" / "ace-music-v1-flash"
FLASH_RUNTIME = FLASH_HOME / "runtime"
RUNTIME_REVISION = "6cc8f89289cd4346132029ddf142e051c1b4f7de3f3344d9b4dec580983bcd1a"


def flash_env() -> dict[str, str]:
    env = os.environ.copy()
    env["ACEMUSIC_RUNTIME_DIR"] = str(FLASH_RUNTIME)
    env["PYTHONUTF8"] = "1"
    env["VLLM_NO_USAGE_STATS"] = "1"
    env["HF_HUB_DISABLE_TELEMETRY"] = "1"
    # Windows PowerShell 5 initializes its own module path for upstream's uv installer.
    env.pop("PSMODULEPATH", None)
    return env


def flash_model_status() -> dict:
    runtime = FLASH_RUNTIME / RUNTIME_REVISION
    explicit = os.environ.get("ACEMUSIC_PYTHON")
    runtime_ok = Path(explicit).is_file() if explicit else (
        (runtime / "ready").is_file() and (runtime / "venv/Scripts/python.exe").is_file()
    )
    # Upstream downloads into hash-suffixed .part files until verification succeeds.
    # Include the tokenizer and recurrent weights, both required to start the LM.
    lm_files = ("model.safetensors", "loop/weights.safetensors", "loop/config.json",
                "config.json", "tokenizer.json", "tokenizer_config.json", "chat_template.jinja")
    parts = {
        "dit": ("config.json", "weights.safetensors", "tokenizer/tokenizer.json",
                "tokenizer/tokenizer_config.json", "tokenizer/vocab.json", "tokenizer/merges.txt"),
        "decoder": ("config.json", "weights.safetensors"),
    }

    def installed(folder: Path, required: tuple[str, ...]) -> bool:
        return all((folder / name).is_file() and (folder / name).stat().st_size > 0 for name in required)

    components = {"cli": FLASH_CLI.is_file(), "runtime": runtime_ok,
                  "lm": any(installed(FLASH_MODELS / folder, lm_files) for folder in
                            ("lm", "lm-int8", "lm-int4", "lm-fp8", "lm-mxfp8"))}
    for name, files in parts.items():
        components[name] = installed(FLASH_MODELS / name, files)
    return {
        "ready": all(components.values()), "cli": components["cli"], "runtime": runtime_ok,
        "models": all(components[name] for name in ("lm", "dit", "decoder")),
        "components": components, "missing": [name for name, ok in components.items() if not ok],
        "cli_path": str(FLASH_CLI), "model_root": str(FLASH_MODELS),
        "size_bytes": sum(path.stat().st_size for path in FLASH_MODELS.glob("**/*.safetensors")),
    }
