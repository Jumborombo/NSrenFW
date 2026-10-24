"""Dev-only end-to-end test: make a clip, run the backend, rename the clip."""

from __future__ import annotations

import argparse
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if sys.stdout is not None:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import cv2
import numpy as np

import NSrenFW
from llama_backend import LlamaBackend
from model_manager import ModelManager


def make_clip(path: Path, seconds: int = 3, fps: int = 30) -> None:
    width, height = 640, 480
    writer = cv2.VideoWriter(
        str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height)
    )
    if not writer.isOpened():
        raise RuntimeError("Could not create the test video")
    frames = seconds * fps
    for index in range(frames):
        image = np.zeros((height, width, 3), dtype=np.uint8)
        image[:] = (24, 18, 30)
        x = 60 + int((width - 240) * index / max(frames - 1, 1))
        cv2.rectangle(image, (x, 120), (x + 180, 300), (60, 200, 240), -1)
        cv2.circle(
            image,
            (width - x, 210),
            70,
            (240, 60, 180),
            -1,
        )
        cv2.putText(
            image,
            "NSrenFW PIPELINE TEST",
            (80, 420),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.9,
            (255, 255, 255),
            2,
            cv2.LINE_AA,
        )
        writer.write(image)
    writer.release()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cpu", action="store_true", help="Force CPU inference")
    parser.add_argument("--output", default="", help="Output directory")
    parser.add_argument("--keep", action="store_true", help="Keep generated files")
    args = parser.parse_args()

    manager = ModelManager()
    if not manager.installed():
        print("Model is not installed. Run scripts/download_model.py first.")
        return 2

    output_dir = (
        Path(args.output)
        if args.output
        else Path(__file__).resolve().parent.parent / "test_output"
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    clip = output_dir / "test_clip.mp4"
    make_clip(clip)
    print(f"Created {clip}")

    # Use a neutral prompt for the synthetic clip so the test is easy to read.
    NSrenFW.VULGAR_PROMPT = "Describe this image in one short sentence."

    backend = LlamaBackend(
        log_callback=lambda message, tag="": print(message),
        status_callback=lambda message: print(f"[status] {message}"),
    )
    try:
        started = time.monotonic()
        backend.start(
            manager.main_path,
            manager.mmproj_path,
            prefer="cpu" if args.cpu else "auto",
            mmproj_offload=not args.cpu,
            ctx=4096,
        )
        print(
            f"Backend ready in {time.monotonic() - started:.1f}s "
            f"({backend.backend_name}, {backend.device_name})"
        )

        started = time.monotonic()
        result = NSrenFW.process_video(
            str(clip),
            str(output_dir),
            lambda message, tag="": print(message),
            threading.Event(),
            False,
            backend,
        )
        print(f"Pipeline finished in {time.monotonic() - started:.1f}s")
        print(f"Result: {result}")
        if not result or not Path(result).is_file():
            return 1
        return 0
    finally:
        backend.stop()
        if not args.keep:
            try:
                clip.unlink(missing_ok=True)
            except OSError:
                pass


if __name__ == "__main__":
    raise SystemExit(main())
