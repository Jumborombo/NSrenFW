# 🔞 NSrenFW - Ollama VLM Pipeline

A Python GUI app that uses your locally-hosted **Qwen2.5-VL-7B-NSFW-Caption-V3-abliterated** model via Ollama to analyze pornographic videos and rename them with explicit, vulgar, content-aware descriptions.

---

## 📑 Table of Contents

- [How It Works](#how-it-works)
- [Prerequisites](#prerequisites)
- [Setup Guide](#setup-guide)
  - [Step 1 — Install Python](#step-1--install-python)
  - [Step 2 — Install Ollama](#step-2--install-ollama)
  - [Step 3 — Download the NSFW Vision Model](#step-3--download-the-nsfw-vision-model)
  - [Step 4 — Get the App Files](#step-4--get-the-app-files)
  - [Step 5 — Install Python Dependencies](#step-5--install-python-dependencies)
  - [Step 6 — Run the App](#step-6--run-the-app)
  - [Step 7 — First-Time Configuration](#step-7--first-time-configuration)
- [Usage Workflow](#usage-workflow)
- [The `nsfw_dict.md` Vocabulary File](#the-nsfw_dictmd-vocabulary-file)
- [Troubleshooting](#troubleshooting)
- [⚠️ Warning](#️-warning)

---

## How It Works

1. Scans a folder for video files (`.mp4`, `.mkv`, `.avi`, `.mov`, `.wmv`, `.flv`, `.webm`, `.m4v`, `.ts`, `.mpeg`, `.mpg`)
2. Extracts 1 frame from each video (evenly spaced, skipping intro/outro)
3. Sends the frame to your local Ollama instance running the NSFW VLM model
4. Generates a filthy, explicit description using vulgar slang and graphic detail, drawing vocabulary from `nsfw_dict.md`
5. Creates a unique filename combining **keywords + description + timestamp + random suffix**
6. Copies or Moves the renamed file to your output folder

---

## Prerequisites

| Requirement | Details |
|-------------|---------|
| **OS** | Windows 10/11, macOS, or Linux |
| **Python** | 3.9 or newer |
| **Ollama** | Installed and running ([https://ollama.com](https://ollama.com)) |
| **RAM** | 8 GB minimum (16 GB recommended) |
| **VRAM** | 6 GB+ for GPU inference (CPU works but is slow) |
| **Disk** | ~6 GB free for the model + workspace |
| **GPU** | NVIDIA, AMD, Apple Silicon, or CPU-only (in that order of speed) |

---

## Setup Guide

### Step 1 — Install Python

1. Go to [https://www.python.org/downloads/](https://www.python.org/downloads/) and download Python **3.9 or newer**.
2. During installation on Windows, **check the box** that says **"Add Python to PATH"** — this is critical.
3. Verify the install by opening a terminal / Command Prompt and running:

   ```bash
   python --version
   ```

   You should see something like `Python 3.11.x`.

> **Note:** `tkinter` ships with the official Python installers. If you're on Linux and installed Python via a package manager, you may also need:
> ```bash
> sudo apt install python3-tk
> ```

---

### Step 2 — Install Ollama

1. Download Ollama from [https://ollama.com/download](https://ollama.com/download) for your platform.
2. Run the installer.
3. After installation, Ollama runs as a background service. Verify it's running:

   ```bash
   ollama --version
   ```

   You should also be able to open [http://localhost:11434](http://localhost:11434) in your browser and see **"Ollama is running"**.

> On Linux, start the service manually if needed:
> ```bash
> sudo systemctl start ollama
> ```

---

### Step 3 — Download the NSFW Vision Model

We'll pull the 4-bit quantized GGUF version from Hugging Face and rename it to `nsfw-vl` for easy reference.

Open a terminal / Command Prompt and run **exactly** these commands:

```bash
# 1. Download the model (about 4.7 GB). This takes a while depending on your connection.
ollama run hf.co/mradermacher/Qwen2.5-VL-7B-NSFW-Caption-V3-abliterated-GGUF:Q4_K_M

# 2. Once the download finishes and drops you into a >>> prompt, type:
/bye

# 3. Clone/rename it to a simple, easy-to-use name:
ollama cp hf.co/mradermacher/Qwen2.5-VL-7B-NSFW-Caption-V3-abliterated-GGUF:Q4_K_M nsfw-vl
```

The model is now saved on your PC under the name **`nsfw-vl`**.

Verify it appears in your model list:

```bash
ollama list
```

You should see `nsfw-vl` in the list.

---

### Step 4 — Get the App Files

You need **two files** placed in the same folder:

1. **`NSrenFW.py`** — the main application
2. **`nsfw_dict.md`** — the vocabulary dictionary that the prompt injects (optional but highly recommended for best results)

Create a folder, for example:

- **Windows:** `C:\NSrenFW\`
- **macOS/Linux:** `~/NSrenFW/`

Place both files inside that folder. They must sit next to each other — the app looks for `nsfw_dict.md` in the same directory as the script by default.

Your folder should look like:

```
NSrenFW/
├── NSrenFW.py
└── nsfw_dict.md
```

---

### Step 5 — Install Python Dependencies

Open a terminal / Command Prompt **in the folder where you placed the script** and run:

```bash
pip install opencv-python requests
```

> **Note:** Pillow is no longer required as of the latest update.
> If you prefer to keep dependencies isolated, create a virtual environment first:
> ```bash
> python -m venv venv
> # Windows:
> venv\Scripts\activate
> # macOS/Linux:
> source venv/bin/activate
> pip install opencv-python requests
> ```

---

### Step 6 — Run the App

In the same terminal, launch the GUI:

```bash
python NSrenFW.py
```

The dark-themed window titled **"🔞 NSrenFW - Ollama VLM Pipeline"** should appear.

---

### Step 7 — First-Time Configuration

When the app opens for the first time, configure these fields in the **Configuration** panel:

| Field | Value |
|-------|-------|
| **Ollama URL** | `http://localhost:11434` (default — leave as-is unless Ollama is on another machine) |
| **Model Name** | `nsfw-vl` |
| **Dict File** | Auto-filled with the path next to the script. If you moved `nsfw_dict.md` elsewhere, click **Browse** and locate it. |

Then:

1. Click **Save & Refresh**.
2. Watch the **Ollama Status** line. It should turn **green** and say `Model found: nsfw-vl`.
   - If it's **red**, see [Troubleshooting](#troubleshooting).
3. In the **Folders** panel:
   - **Browse** → select your **Input Folder** (where your videos live).
   - **Browse** → select your **Output Folder** (where renamed copies go). *Tip: if you leave Output empty after picking Input, it auto-suggests an `renamed/` subfolder.*
4. In the **Options** panel, optionally check:
   - **Include subfolders** — recursively scan the input folder.
   - **Move files (instead of copy)** — moves originals instead of copying. Use with caution.
5. Click **▶ START PROCESSING**.

Settings are saved automatically to `~/.nsfw_renamer.json` and reloaded next launch.

---

## Usage Workflow

1. Launch the app: `python NSrenFW.py`
2. Confirm Ollama status is **green**.
3. Pick Input/Output folders.
4. Click **▶ START PROCESSING**.
5. Watch the log — each video logs frame extraction, the model's description, and the final filename.
6. To abort mid-run, click **⏹ STOP**. The current frame/video finishes, then processing halts.
7. Renamed files appear in your Output folder. Duplicates auto-suffix with `_dup1`, `_dup2`, etc.

### Filename Format

```
<keywords>_<description>_<MMDD_HHMM>_<random><.ext>
```

Example:
```
doggystyle creampie_milf with fat ass clapping while pounded_0715_2234_827.mp4
```

---

## The `nsfw_dict.md` Vocabulary File

This file is a comma-separated list of vulgar terms that gets injected into the model's prompt. It biases the model toward using the exact filthy phrasing you want.

- **Location:** defaults to the same folder as `NSrenFW.py`.
- **Customize it:** edit `nsfw_dict.md` and add/remove terms to taste.
- **Reload at runtime:** click **Browse** next to the Dict File field and re-select the file (or just re-select the same path) — the app reloads it immediately without restarting.
- **Without it:** the app still works, but descriptions will be less consistent with your preferred vocabulary.

The log prints `[DICT] Loaded nsfw_dict.md (XXXX chars)` on startup so you can confirm it loaded.

---

## Troubleshooting

| Problem | Solution |
|---------|----------|
| **"Model not found" / 404 error** | Make sure Ollama is running (`ollama serve`) and that you renamed the model to `nsfw-vl` using the `ollama cp` command in Step 3. Run `ollama list` to confirm. |
| **Ollama status stays red** | Check that [http://localhost:11434](http://localhost:11434) responds in your browser. If you run Ollama on a different PC, set the URL field to that machine's IP. |
| **Slow responses / timeouts** | Vision models are heavy. Each frame can take 30–120 seconds depending on hardware. CPU-only is the slowest. |
| **AMD GPU "Driver Timeout" / crash** | See AMD fix below. |
| **Duplicate filenames** | The app auto-appends `_dup1`, `_dup2`, etc. — no action needed. |
| **`nsfw_dict.md not found` warning** | Either place the file next to `NSrenFW.py`, or use **Browse** in the Config panel to point to it. |
| **`ModuleNotFoundError: No module named 'cv2'`** | Run `pip install opencv-python` again, in the same environment you use to launch the script. |
| **`ModuleNotFoundError: No module named 'tkinter'`** | Linux only — install with `sudo apt install python3-tk`. |
| **App window too tall for screen** | The window is resizable; drag the edges or reduce your display scaling. |

### AMD GPU Driver Timeout Fix

If you're on an AMD GPU and get a "Driver Timeout" error:

1. Open **AMD Adrenalin Settings** → **Gear Icon** → **Display** → turn **OFF** "AMD Crash Defender".
2. Press `Win + R`, type `regedit`. Navigate to:
   ```
   HKEY_LOCAL_MACHINE\System\CurrentControlSet\Control\GraphicsDrivers
   ```
3. Right-click → **New → DWORD (32-bit) Value**. Name it `TdrDelay`. Set value to `60` (Hexadecimal).
4. Create another DWORD named `TdrDdiDelay`. Set value to `60` (Hexadecimal).
5. **Restart your PC.**

---

## ⚠️ Warning

This tool generates **extremely explicit, vulgar, and offensive language**. The output is intentionally pornographic and obscene. Use responsibly and legally. Only process content you have the legal right to possess and modify in your jurisdiction.

---

**That's it — you're set up. Happy renaming.** 🔞