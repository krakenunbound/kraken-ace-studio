"""Fetch and verify the Flash model set selected for this machine by ACE Music."""
import subprocess

from flash_runtime import FLASH_CLI, FLASH_MODELS, flash_env, flash_model_status


def main() -> int:
    if not FLASH_CLI.is_file():
        raise SystemExit("Run Setup ACE Music Flash.bat to install the Flash runtime.")
    result = subprocess.call([str(FLASH_CLI), "download", "--models", str(FLASH_MODELS)], env=flash_env())
    if result == 0 and not flash_model_status()["models"]:
        raise SystemExit("The Flash model set is incomplete. Run setup again to resume.")
    return result


if __name__ == "__main__":
    raise SystemExit(main())
