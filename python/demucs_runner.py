"""Run trusted local Demucs checkpoints with live, parseable progress."""
from __future__ import annotations

import sys

import tqdm


class LineProgress(tqdm.tqdm):
    def display(self, msg=None, pos=None):
        total = float(self.total or 0)
        percent = min(100, round(100 * float(self.n) / total)) if total else 0
        print(f"STEM_PROGRESS {percent}", flush=True)


tqdm.tqdm = LineProgress

from demucs.separate import main  # noqa: E402


if __name__ == "__main__":
    main(sys.argv[1:])
