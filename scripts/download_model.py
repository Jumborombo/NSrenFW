"""Download the pinned model files (useful for offline prep and CI testing)."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if sys.stdout is not None:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

from model_manager import DownloadCancelled, ModelManager, human_size


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model-dir", default="", help="Override the model directory")
    args = parser.parse_args()

    manager = ModelManager(args.model_dir or None)
    if manager.installed():
        print("Model is already installed.")
        return 0

    last = time.monotonic()

    def progress(done, total, speed, label):
        nonlocal last
        now = time.monotonic()
        if now - last >= 1.0 or done >= total:
            percent = (done / total * 100) if total else 0
            print(
                f"\r{label}: {human_size(done)} / {human_size(total)} "
                f"({percent:.1f}%) at {human_size(speed)}/s",
                end="",
                flush=True,
            )
            last = now

    try:
        manager.download(progress=progress, status=lambda message: print(f"\n{message}"))
    except DownloadCancelled:
        print("\nCancelled.")
        return 1
    except Exception as exc:
        print(f"\nDownload failed: {exc}")
        return 1
    print("\nDone.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
