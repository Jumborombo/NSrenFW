# 🔞 NSrenFW

A Windows GUI app that looks at a frame from each video and renames the file with an
explicit, content-aware description. Everything runs locally — no Python install, no
Ollama, no cloud API, no account.

**Download `NSrenFW.exe`, double-click it, wait for the one-time model download, and go.**

---

## Quick start

1. Download **`NSrenFW.exe`** from the [Releases](../../releases) page.
2. Double-click it. Windows may show **"Windows protected your PC"** because the EXE is
   not code-signed — click **More info → Run anyway**.
3. On first launch, click **Download model** (about **5.2 GB**). The download is
   resumable and checksum-verified. You only do this once.
4. Pick your **Input Folder** and **Output Folder**.
5. Click **▶ START PROCESSING**.

After the model is downloaded, the app is fully offline. It only talks to
`127.0.0.1` (the bundled AI server).

---

## What gets installed

| Thing | Location |
|---|---|
| The app | `NSrenFW.exe` (wherever you put it) |
| AI model | `%LOCALAPPDATA%\NSrenFW\models` (~5.2 GB) |
| Settings | `%APPDATA%\NSrenFW\config.json` |
| Logs | `%LOCALAPPDATA%\NSrenFW\logs` |

The EXE is a single file. The model is kept outside it so the EXE stays small, starts
quickly, and can be updated without re-downloading 5 GB.

To uninstall: delete the EXE. Delete the two `NSrenFW` folders under `%LOCALAPPDATA%`
and `%APPDATA%` if you also want to remove the model and settings.

---

## GPU support

The app bundles two llama.cpp backends:

- **Vulkan** — used automatically on AMD, NVIDIA, and Intel GPUs.
- **CPU** — fallback if Vulkan is unavailable or the model does not fit in VRAM.

On an **AMD Radeon RX 6600 (8 GB)**, the Q4_K_M model plus the vision projector fits with
room to spare. The app starts with automatic layer/context fitting (`-fit on`), and if
VRAM is tight it retries with the **vision encoder on CPU** before falling back to full
CPU mode.

If you want to force a mode, use the **Backend** dropdown:

| Mode | What it does |
|---|---|
| **Auto (Vulkan GPU)** | Tries Vulkan, then CPU. Recommended. |
| **Vulkan GPU only** | Never uses the CPU backend. |
| **CPU only** | Slowest, but works on any x64 Windows PC. |

The **Device** line shows what was detected, for example
`Vulkan: AMD Radeon RX 6600 (8176 MiB, 7378 MiB free)`.

> **AMD note:** You do **not** need ROCm, CUDA, or the AMD HIP SDK. The normal Adrenalin
> driver includes the Vulkan runtime. If Vulkan is missing, the app falls back to CPU.

---

## Usage

1. **Input Folder** — where your videos are.
2. **Output Folder** — where renamed files go. If you leave it empty after picking an
   input folder, the app suggests an `renamed/` subfolder.
3. Optional:
   - **Include subfolders** — scan recursively.
   - **Move files (instead of copy)** — move originals instead of copying.
   - **Offload vision encoder to GPU** — on by default. Uncheck to save ~1 GB VRAM.
4. Click **▶ START PROCESSING**.
5. Watch the log: frame extraction, the model's description, and the final filename.
6. Click **⏹ STOP** to abort after the current step.

Supported extensions: `.mp4`, `.mkv`, `.avi`, `.mov`, `.wmv`, `.flv`, `.webm`, `.m4v`,
`.ts`, `.mpeg`, `.mpg`.

### Filename format

```
<keywords>_<description>_<MMDD_HHMM>_<random><.ext>
```

Example:

```
doggystyle creampie_milf with fat ass clapping while pounded_0715_2234_827.mp4
```

Duplicate names get `_dup1`, `_dup2`, and so on.

---

## The `nsfw_dict.md` vocabulary file

The dictionary is embedded in the EXE, so it works with zero setup. It biases the model
toward specific vocabulary.

To customize it, put a **`nsfw_dict.md`** next to `NSrenFW.exe`; the app prefers that file
over the embedded copy. You can also click **Browse** next to **Dict File** and select any
`.md`/`.txt` file at runtime. The log prints `[DICT] Loaded ...` so you can confirm it.

---

## Offline / manual model install

The app downloads from a pinned Hugging Face revision and verifies SHA-256. If you want to
prepare the files on another machine, download these two files:

- `Qwen2.5-VL-7B-NSFW-Caption-V3-abliterated.Q4_K_M.gguf` — 4,683,072,992 bytes
- `Qwen2.5-VL-7B-NSFW-Caption-V3-abliterated.mmproj-Q8_0.gguf` — 856,130,720 bytes

From:
`https://huggingface.co/mradermacher/Qwen2.5-VL-7B-NSFW-Caption-V3-abliterated-GGUF/tree/e4e664000484edfaac1ae34d733ad6b5e16f4468`

Put both in `%LOCALAPPDATA%\NSrenFW\models`, or click **Browse** and select the main GGUF
(the app will find the `mmproj` file next to it).

SHA-256:

```
f5fb6c2b3f773d64e7d25026c7c34bb80636cd2b5d3415cdd4afb60eb43fc615  main Q4_K_M
1665689dbe97ce4f9c338adcc19f0335ac7794392f71e05494baf7546ce05161  mmproj Q8_0
```

---

## Troubleshooting

| Problem | Fix |
|---|---|
| **SmartScreen: "Windows protected your PC"** | The EXE is unsigned. Click **More info → Run anyway**. Only a code-signing certificate removes this prompt. |
| **Antivirus flags the EXE** | PyInstaller one-file EXEs are sometimes flagged heuristically. Add an exclusion or build from source. |
| **Model download fails** | Click **Download model** again. Partial `.part` files are kept and resumed. Check your internet/proxy. |
| **Model download is slow** | It is 5.2 GB. The dialog shows speed and ETA. You can cancel and resume later. |
| **"No Vulkan GPU detected"** | Update your GPU driver. The app will still run on CPU. |
| **Out of VRAM / backend fails** | Uncheck **Offload vision encoder to GPU**, or choose **CPU only**. |
| **CPU mode is very slow** | Expected: a 7B vision model on CPU can take minutes per frame. A Vulkan GPU is strongly recommended. |
| **Model verification fails** | Delete the files in `%LOCALAPPDATA%\NSrenFW\models` and download again. |
| **A video fails frame extraction** | Some codecs are unsupported by the bundled FFmpeg. Try remuxing to MP4/H.264. |
| **Need diagnostics** | Check `%LOCALAPPDATA%\NSrenFW\logs\nsrenfw.log` and `llama-server.log`. |

### AMD driver timeout

If the GPU driver resets during long runs:

1. AMD Adrenalin → **Gear icon → Display** → disable **AMD Crash Defender**.
2. `Win + R` → `regedit` →
   `HKEY_LOCAL_MACHINE\System\CurrentControlSet\Control\GraphicsDrivers`
3. Add DWORD `TdrDelay` = `60` (hex), and DWORD `TdrDdiDelay` = `60` (hex).
4. Reboot.

---

## Build from source

Requirements: Windows 10/11 x64, Python 3.12, PowerShell 5.1+.

```powershell
git clone https://github.com/Jumborombo/NSrenFW
cd NSrenFW
.\build.ps1
```

`build.ps1` creates `.venv-build`, installs the pinned dependencies, downloads the pinned
llama.cpp Vulkan + CPU builds (checksum-verified), generates the icon, and writes:

```
dist\NSrenFW.exe
dist\NSrenFW.exe.sha256
```

Useful flags:

```powershell
.\build.ps1 -SkipDeps      # reuse the existing build venv
.\build.ps1 -Clean         # delete build/ and dist/ first
```

Run from source:

```powershell
python -m pip install -r requirements.txt
python NSrenFW.py
```

Self-test (no GUI):

```powershell
python NSrenFW.py --selftest
python NSrenFW.py --selftest --inference --require-model --verify-model
```

The same flags work on the built EXE. Results are written to
`%LOCALAPPDATA%\NSrenFW\logs\nsrenfw.log`.

GitHub Actions builds the EXE on every push and publishes `NSrenFW.exe` plus its SHA-256
when a `v*` tag is pushed.

---

## Privacy

- No cloud API, no telemetry, no account.
- After the model download, the app makes no external network requests.
- The local AI server listens only on `127.0.0.1` on a random port.
- Descriptions and filenames stay on your machine.

---

## Licenses and attribution

- **NSrenFW** — GNU GPL v3.0 (see `LICENSE`). Source is this repository.
- **llama.cpp** — MIT. Bundled binaries are pinned to build `b11852`.
- **Qwen2.5-VL-7B-NSFW-Caption-V3-abliterated** — Apache-2.0. Model files are downloaded
  at runtime from Hugging Face, not bundled in the EXE.
- **OpenCV** — Apache-2.0. **Python** — PSF. **Tcl/Tk** — BSD-style.

The model repository is marked `not-for-all-audiences` on Hugging Face. It is intended for
adult content only.

---

## ⚠️ Warning

This tool generates **extremely explicit, vulgar, and offensive language**. The output is
intentionally pornographic and obscene. Use it responsibly and legally. Only process
content you have the legal right to possess and modify in your jurisdiction. Do not use it
with content involving minors.
