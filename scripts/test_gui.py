"""Dev-only GUI end-to-end test. Runs the real app logic without clicking."""

from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))
if sys.stdout is not None:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# Keep this test from overwriting the real user settings.
os.environ["APPDATA"] = tempfile.mkdtemp(prefix="nsrenfw-test-config-")

import tkinter as tk

import NSrenFW

sys.path.insert(0, str(PROJECT / "scripts"))
from test_pipeline import make_clip


def main() -> int:
    input_dir = PROJECT / "test_output"
    output_dir = input_dir / "gui_out"
    input_dir.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)
    for old in output_dir.glob("*.mp4"):
        old.unlink()
    clip = input_dir / "test_clip.mp4"
    if not clip.exists():
        make_clip(clip)
    print(f"Input:  {input_dir}")
    print(f"Output: {output_dir}")

    root = tk.Tk()
    app = NSrenFW.NSFWVideoRenamerApp(root)
    app.input_folder.set(str(input_dir))
    app.output_folder.set(str(output_dir))
    app.backend_mode.set("Auto (Vulkan GPU)")
    app.mmproj_offload.set(True)
    root.update()

    started = time.monotonic()
    app.start_processing()
    deadline = started + 600
    while app.is_running and time.monotonic() < deadline:
        root.update()
        time.sleep(0.1)
    root.update()

    log_text = app.log_text.get("1.0", tk.END)
    print("---- log ----")
    print(log_text[-4000:])
    print("---- end log ----")

    app.backend.stop()
    root.destroy()

    outputs = list(output_dir.glob("*.mp4"))
    print(f"Output files: {[p.name for p in outputs]}")
    print(f"Elapsed: {time.monotonic() - started:.1f}s")
    if not outputs:
        print("FAILED: no output files")
        return 1
    if "DONE!" not in log_text:
        print("FAILED: completion marker missing")
        return 1
    print("GUI TEST PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
