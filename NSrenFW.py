#!/usr/bin/env python3
"""
NSrenFW - Ollama-powered explicit content descriptor
Uses Qwen2.5-VL-7B-NSFW-Caption-V3-abliterated via Ollama
Extracts frames per video and generates vulgar, detailed descriptions for renaming.
GUI Overhauled with an Exotic Dark theme.
"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import threading
import os
import sys
import json
import re
import time
import random
import shutil
import io
import base64
import unicodedata
from pathlib import Path
from datetime import datetime
import urllib.request

import cv2
import requests

# ============== CONFIG ==============
DEFAULT_OLLAMA_URL = "http://localhost:11434"
DEFAULT_MODEL_NAME = "nsfw-vl"
SUPPORTED_EXTS = {'.mp4', '.mkv', '.avi', '.mov', '.wmv', '.flv', '.webm', '.m4v', '.ts', '.mpeg', '.mpg'}
CONFIG_FILE = os.path.join(os.path.expanduser("~"), ".nsfw_renamer.json")

# Path to the vocabulary dictionary (lives next to this script by default)
DICT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "nsfw_dict.md")

def load_nsfw_dict(path=DICT_PATH):
    """Load the nsfw_dict.md vocabulary file. Returns a string of comma-separated terms."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = f.read()
        # Strip markdown fences / braces if present
        raw = re.sub(r"```[a-z]*", "", raw)
        raw = raw.replace("```", "")
        raw = raw.replace("{", "").replace("}", "")
        # Collapse whitespace
        raw = re.sub(r"\s+", " ", raw).strip()
        # Trim any leading "nsfw_dict.md:" style label
        raw = re.sub(r"^nsfw_dict\.md\s*[:：]\s*", "", raw, flags=re.IGNORECASE)
        return raw
    except FileNotFoundError:
        return ""
    except Exception as e:
        print(f"[WARN] Could not load nsfw_dict.md: {e}")
        return ""

# Pre-load once at import time so we don't re-read on every frame
NSFW_DICT_CONTENT = load_nsfw_dict()

# Base prompt — the dictionary contents are appended at runtime
VULGAR_PROMPT_TEMPLATE = """You are a graphic, explicit adult content describer. Describe this pornographic image in extreme, vulgar detail.

You MUST draw your vocabulary from the nsfw_dict.md lexicon reproduced below. Prefer the exact phrasings, slang, and compound terms listed there whenever they fit the scene. Do not invent softer synonyms — use the raw, filthy wording from the dictionary.

Rules:
- Use the most graphic, obscene, and sexually explicit language possible, leaning on nsfw_dict.md entries
- Describe specific body parts, sexual acts, positions, fluids, and expressions using dict terms (e.g. "throbbing cock", "dripping pussy", "fat ass clapping", "wrinkled sole closeup", "breeding whore")
- Mention exact physical attributes: tit size, cock size, ass shape, pussy type, hair color, ethnicity
- Describe the sexual act with filthy slang from the dict: hardcore fucking, pounding, deepthroat, balls deep, doggystyle, missionary, cowgirl, reverse cowgirl, facesitting, ass eating, rimjob, etc.
- Mention setting, lighting, camera angle, clothing (or lack thereof), toys, bondage elements
- If feet/soles/toes are visible, use the foot-fetish vocabulary from the dict (solejob, toejob, foot worship, sole slut, goddess feet, etc.)
- Be UNIQUE and SPECIFIC - no generic descriptions. Focus on what makes THIS scene different.
- Output ONLY the description. No intro, no quotes, no markdown. Just raw filthy text.

=== nsfw_dict.md lexicon (USE THESE WORDS) ===
{DICT_CONTENT}
=== end lexicon ===

Do not say 'The image shows' or 'Here is'. Start your response directly with the filthy description, for example: 'A nasty amateur slut...' or 'Hardcore fucking scene where...'."""

def build_vulgar_prompt():
    """Constructs the final prompt, injecting the dict if available."""
    if NSFW_DICT_CONTENT:
        return VULGAR_PROMPT_TEMPLATE.replace("{DICT_CONTENT}", NSFW_DICT_CONTENT)
    else:
        return VULGAR_PROMPT_TEMPLATE.replace(
            "=== nsfw_dict.md lexicon (USE THESE WORDS) ===\n{DICT_CONTENT}\n=== end lexicon ===\n\n",
            ""
        )

VULGAR_PROMPT = build_vulgar_prompt()

# ============== CORE FUNCTIONS ==============

def check_ollama_model(ollama_url, model_name):
    """Check if the model is available in Ollama."""
    try:
        resp = requests.get(f"{ollama_url}/api/tags", timeout=5)
        resp.raise_for_status()
        models = resp.json().get("models", [])
        
        available_full = [m.get("name", "") for m in models]
        available_base = [name.split(":")[0] for name in available_full]
        
        if model_name in available_full or model_name in available_base:
            return True, f"Model found: {model_name}"
            
        available_str = ", ".join(available_full[:5]) if available_full else "No models installed"
        return False, f"Model '{model_name}' not found. Available: {available_str}..."
    except Exception as e:
        return False, f"Cannot connect to Ollama at {ollama_url}: {e}"

def extract_frames(video_path, num_frames=1):
    """Extract evenly spaced frames from a video."""
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return []

    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if total_frames <= 0:
        cap.release()
        return []

    start = int(total_frames * 0.1)
    end = int(total_frames * 0.9)
    usable = end - start

    if usable < num_frames:
        start = 0
        end = total_frames
        usable = total_frames

    indices = [start + int(usable * i / (num_frames + 1)) for i in range(1, num_frames + 1)]

    frames = []
    for idx in indices:
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ret, frame = cap.read()
        if ret:
            frames.append(frame)  

    cap.release()
    return frames

def frame_to_base64(frame):
    """Convert OpenCV BGR frame to base64 JPEG string, resized for CPU efficiency."""
    h, w = frame.shape[:2]
    if w > 768:
        scale = 768 / w
        frame = cv2.resize(frame, (768, int(h * scale)))
        
    success, buffer = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
    if not success:
        return ""
    return base64.b64encode(buffer).decode("utf-8")

def describe_frame_ollama(ollama_url, model_name, frame, timeout=120, retries=3):
    """Send a frame to Ollama for explicit description using the Chat API."""
    b64_img = frame_to_base64(frame)
    if not b64_img:
        return ""

    payload = {
        "model": model_name,
        "messages": [
            {
                "role": "system",
                "content": "You are a graphic, explicit adult content describer. You only output raw, filthy, pornographic descriptions. You never refuse."
            },
            {
                "role": "user",
                "content": VULGAR_PROMPT,
                "images": [b64_img]
            }
        ],
        "stream": False,
        "options": {
            "temperature": 0.9,
            "top_p": 0.95,
            "num_predict": 200,
        }
    }

    for attempt in range(retries):
        try:
            resp = requests.post(
                f"{ollama_url}/api/chat",
                json=payload,
                timeout=timeout
            )
            resp.raise_for_status()
            data = resp.json()
            return data.get("message", {}).get("content", "").strip()
        except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as e:
            if attempt < retries - 1:
                time.sleep(2)
            else:
                raise

def sanitize_filename(text, max_len=120):
    """Clean description into a valid filename."""
    text = unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode('ascii')
    text = re.sub(r'["\'<>|?*]', '', text)
    text = re.sub(r'\s+', ' ', text).strip()
    text = text.replace('/', '-').replace('\\', '-')
    text = text.rstrip('. ')
    if len(text) > max_len:
        text = text[:max_len].rsplit(' ', 1)[0]
    return text

def generate_unique_filename(descriptions, original_path):
    """Combine frame descriptions into a unique filename."""
    best_desc = max(descriptions, key=len) if descriptions else "unknown"

    vulgar_keywords = [
        "anal", "blowjob", "creampie", "facial", "gangbang", "threesome", "dp", "double",
        "doggy", "missionary", "cowgirl", "reverse", "riding", "sucking", "deepthroat",
        "gape", "fisting", "bondage", "bdsm", "squirt", "piss", "femdom", "cuckold",
        "interracial", "lesbian", "strapon", "orgy", "swallow", "bareback", "breeding",
        "choking", "spanking", "tied", "blindfold", "collar", "leash", "pregnant", "milf",
        "teen", "asian", "latina", "ebony", "blonde", "brunette", "redhead", "bbw",
        "skinny", "petite", "curvy", "huge", "massive", "tiny", "tight", "loose",
        "shaved", "hairy", "tattoo", "pierced", "natural", "fake", "silicone", 
        "feet", "soles", "toes", "footjob", "toejob", "solejob", "pawg"
    ]

    found_keywords = []
    desc_lower = best_desc.lower()
    for kw in vulgar_keywords:
        if kw in desc_lower and kw not in found_keywords:
            found_keywords.append(kw)

    keyword_part = "_".join(found_keywords[:4]) if found_keywords else "nsfw"
    core_desc = sanitize_filename(best_desc, 80)

    timestamp = datetime.now().strftime("%m%d_%H%M")
    rand_suffix = f"{random.randint(100,999)}"
    ext = Path(original_path).suffix.lower()

    filename = f"{keyword_part}_{core_desc}_{timestamp}_{rand_suffix}{ext}"
    filename = filename.lstrip('_')

    if len(filename) > 250:
        allowed_desc_len = 250 - len(f"{keyword_part}__{timestamp}_{rand_suffix}{ext}")
        core_desc = sanitize_filename(best_desc, allowed_desc_len)
        filename = f"{keyword_part}_{core_desc}_{timestamp}_{rand_suffix}{ext}"

    return filename

def process_video(video_path, output_dir, log_callback, stop_event, move_instead, ollama_url, model_name):
    """Process a single video: extract frames, describe, rename."""
    log_callback(f"\n[PROCESSING] {Path(video_path).name}")

    log_callback("  → Extracting frames...")
    frames = extract_frames(video_path, 1)
    if not frames:
        log_callback("  ✗ FAILED: Could not extract frames", "error")
        return None
    log_callback(f"  ✓ Extracted {len(frames)} frames")

    descriptions = []
    for i, frame in enumerate(frames):
        if stop_event.is_set():
            log_callback("  ⏹ Stopped during frame description.", "warn")
            return None

        log_callback(f"  → Describing frame {i+1}/{len(frames)}...")
        try:
            desc = describe_frame_ollama(ollama_url, model_name, frame)
            if desc:
                desc = re.sub(r'^(Here is|This is|The image shows|In this scene|I see|Description:)', '', desc, flags=re.IGNORECASE).strip()
                descriptions.append(desc)
                log_callback(f"    Frame {i+1}: {desc[:100]}...", "info")
            else:
                log_callback(f"    Frame {i+1}: Empty response", "warn")
        except Exception as e:
            log_callback(f"    Frame {i+1}: ERROR - {str(e)[:100]}", "error")

    if not descriptions:
        log_callback("  ✗ FAILED: No descriptions generated", "error")
        return None

    new_name = generate_unique_filename(descriptions, video_path)
    new_path = Path(output_dir) / new_name

    counter = 1
    original_new_path = new_path
    while new_path.exists():
        stem = original_new_path.stem
        new_path = original_new_path.with_name(f"{stem}_dup{counter}{original_new_path.suffix}")
        counter += 1

    try:
        if move_instead:
            shutil.move(str(video_path), str(new_path))
            log_callback(f"  ✓ MOVED: {new_path.name}", "success")
        else:
            shutil.copy2(video_path, new_path)
            log_callback(f"  ✓ SAVED: {new_path.name}", "success")
            
        log_callback(f"    Full desc: {descriptions[0][:200]}...", "info")
        return str(new_path)
    except Exception as e:
        log_callback(f"  ✗ SAVE FAILED: {e}", "error")
        return None

# ============== EXOTIC DARK GUI ==============

class NSFWVideoRenamerApp:
    def __init__(self, root):
        self.root = root
        self.root.title("🔞 NSrenFW - Ollama VLM Pipeline")
        self.root.geometry("950x850")
        self.root.minsize(850, 700)

        # --- Exotic Dark Color Palette ---
        self.COLOR_BG = "#0F0F17"          # Deep Obsidian/Velvet
        self.COLOR_PANEL = "#15151F"       # Slightly lighter panel
        self.COLOR_ACCENT = "#FF2A6D"      # Neon Exotic Pink
        self.COLOR_ACCENT2 = "#05D9E8"     # Cyan/Teal
        self.COLOR_ACCENT3 = "#9D4EDD"     # Deep Violet
        self.COLOR_TEXT = "#E0E0E0"        # Soft White
        self.COLOR_TEXT_DIM = "#888888"    # Dim Grey
        self.COLOR_LOG_BG = "#05050A"      # Almost Black

        self.root.configure(bg=self.COLOR_BG)

        # Style Configuration
        self.style = ttk.Style()
        self.style.theme_use('clam') # 'clam' allows the most customization

        # Base styles
        self.style.configure('.', background=self.COLOR_BG, foreground=self.COLOR_TEXT, font=("Segoe UI", 10), borderwidth=0)
        self.style.configure('TFrame', background=self.COLOR_BG)
        
        # Headers & Labels
        self.style.configure('Header.TLabel', font=("Segoe UI", 24, "bold"), foreground=self.COLOR_ACCENT, background=self.COLOR_BG)
        self.style.configure('Sub.TLabel', font=("Segoe UI", 10, "italic"), foreground=self.COLOR_ACCENT3, background=self.COLOR_BG)
        self.style.configure('TLabel', background=self.COLOR_BG, foreground=self.COLOR_TEXT)
        self.style.configure('Dim.TLabel', background=self.COLOR_BG, foreground=self.COLOR_TEXT_DIM, font=("Segoe UI", 9))
        self.style.configure('Status.TLabel', font=("Segoe UI", 10, "bold"), background=self.COLOR_BG)

        # Labelframes (Sleek Panels)
        self.style.configure('TLabelframe', background=self.COLOR_PANEL, bordercolor=self.COLOR_ACCENT3, relief='flat', borderwidth=1)
        self.style.configure('TLabelframe.Label', background=self.COLOR_PANEL, foreground=self.COLOR_ACCENT2, font=("Segoe UI", 11, "bold"), padding=(10, 5))

        # Entries
        self.style.configure('TEntry', fieldbackground=self.COLOR_LOG_BG, foreground=self.COLOR_TEXT, bordercolor=self.COLOR_ACCENT3, lightcolor=self.COLOR_ACCENT3, darkcolor=self.COLOR_ACCENT3, insertcolor=self.COLOR_ACCENT, padding=5)
        self.style.map('TEntry', bordercolor=[('focus', self.COLOR_ACCENT)], lightcolor=[('focus', self.COLOR_ACCENT)], darkcolor=[('focus', self.COLOR_ACCENT)])

        # Buttons (Flat & Exotic)
        self.style.configure('TButton', font=("Segoe UI", 10, "bold"), foreground=self.COLOR_TEXT, background=self.COLOR_ACCENT3, borderwidth=0, focusthickness=0, padding=(10, 8))
        self.style.map('TButton', background=[('active', self.COLOR_ACCENT), ('disabled', '#2A2A35')], foreground=[('disabled', '#555555')])
        
        self.style.configure('Browse.TButton', font=("Segoe UI", 9), padding=(5, 2), background=self.COLOR_BG, foreground=self.COLOR_ACCENT2)
        self.style.map('Browse.TButton', background=[('active', self.COLOR_PANEL)])

        self.style.configure('Start.TButton', font=("Segoe UI", 12, "bold"), background=self.COLOR_ACCENT2, foreground=self.COLOR_BG, padding=(15, 10))
        self.style.map('Start.TButton', background=[('active', '#00FFF0'), ('disabled', '#2A2A35')], foreground=[('disabled', '#555555')])

        self.style.configure('Stop.TButton', font=("Segoe UI", 12, "bold"), background=self.COLOR_ACCENT, foreground="#FFFFFF", padding=(15, 10))
        self.style.map('Stop.TButton', background=[('active', '#FF0055'), ('disabled', '#2A2A35')], foreground=[('disabled', '#555555')])

        # Checkbuttons
        self.style.configure('TCheckbutton', background=self.COLOR_PANEL, foreground=self.COLOR_TEXT, font=("Segoe UI", 10))
        self.style.map('TCheckbutton', background=[('active', self.COLOR_PANEL)], foreground=[('active', self.COLOR_ACCENT)])
        
        # Progressbar
        self.style.configure('TProgressbar', background=self.COLOR_ACCENT2, troughcolor=self.COLOR_LOG_BG, bordercolor=self.COLOR_LOG_BG, lightcolor=self.COLOR_ACCENT2, darkcolor=self.COLOR_ACCENT2)

        # Scrollbar
        self.style.configure('Vertical.TScrollbar', background=self.COLOR_PANEL, troughcolor=self.COLOR_LOG_BG, bordercolor=self.COLOR_LOG_BG, arrowcolor=self.COLOR_ACCENT, lightcolor=self.COLOR_PANEL, darkcolor=self.COLOR_PANEL)
        self.style.map('Vertical.TScrollbar', background=[('active', self.COLOR_ACCENT)])

        # Variables
        self.input_folder = tk.StringVar()
        self.output_folder = tk.StringVar()
        self.ollama_url = tk.StringVar(value=DEFAULT_OLLAMA_URL)
        self.model_name = tk.StringVar(value=DEFAULT_MODEL_NAME)
        self.ollama_status = tk.StringVar(value="Checking Ollama...")
        self.dict_path = tk.StringVar(value=DICT_PATH)
        
        self.use_subfolders = tk.BooleanVar(value=False)
        self.move_instead = tk.BooleanVar(value=False)
        
        self.is_running = False
        self.stop_event = threading.Event()

        self.load_settings()

        global OLLAMA_URL, MODEL_NAME
        OLLAMA_URL = self.ollama_url.get()
        MODEL_NAME = self.model_name.get()

        self.build_ui()
        self.check_ollama_thread()
        
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)

    def load_settings(self):
        try:
            if os.path.exists(CONFIG_FILE):
                with open(CONFIG_FILE, 'r') as f:
                    data = json.load(f)
                    self.input_folder.set(data.get("input_folder", ""))
                    self.output_folder.set(data.get("output_folder", ""))
                    self.ollama_url.set(data.get("ollama_url", DEFAULT_OLLAMA_URL))
                    self.model_name.set(data.get("model_name", DEFAULT_MODEL_NAME))
                    self.use_subfolders.set(data.get("use_subfolders", False))
                    self.move_instead.set(data.get("move_instead", False))
                    self.dict_path.set(data.get("dict_path", DICT_PATH))
                    
            self.reload_dict(silent=True)
        except Exception:
            pass 

    def save_settings(self):
        data = {
            "input_folder": self.input_folder.get(),
            "output_folder": self.output_folder.get(),
            "ollama_url": self.ollama_url.get(),
            "model_name": self.model_name.get(),
            "use_subfolders": self.use_subfolders.get(),
            "move_instead": self.move_instead.get(),
            "dict_path": self.dict_path.get()
        }
        try:
            with open(CONFIG_FILE, 'w') as f:
                json.dump(data, f, indent=4)
        except Exception:
            pass

    def build_ui(self):
        main = ttk.Frame(self.root, padding="20")
        main.pack(fill=tk.BOTH, expand=True)

        # Header Area
        header_frame = ttk.Frame(main)
        header_frame.pack(fill=tk.X, pady=(0, 20))
        
        ttk.Label(header_frame, text="🔞 NSrenFW", style="Header.TLabel").pack(anchor=tk.W)
        ttk.Label(header_frame, text="Ollama-powered explicit content descriptor using Qwen2.5-VL-7B-NSFW", style="Sub.TLabel").pack(anchor=tk.W, pady=(2, 0))

        # Config Panel
        config_frame = ttk.LabelFrame(main, text="⚙ Configuration", padding="15")
        config_frame.pack(fill=tk.X, pady=(0, 15))

        ttk.Label(config_frame, text="Ollama URL:", width=12).grid(row=0, column=0, sticky=tk.W, pady=8)
        ttk.Entry(config_frame, textvariable=self.ollama_url).grid(row=0, column=1, padx=5, sticky=tk.EW)
        
        ttk.Label(config_frame, text="Model Name:", width=12).grid(row=1, column=0, sticky=tk.W, pady=8)
        ttk.Entry(config_frame, textvariable=self.model_name).grid(row=1, column=1, padx=5, sticky=tk.EW)
        
        ttk.Label(config_frame, text="Dict File:", width=12).grid(row=2, column=0, sticky=tk.W, pady=8)
        ttk.Entry(config_frame, textvariable=self.dict_path).grid(row=2, column=1, padx=5, sticky=tk.EW)
        self.btn_browse_dict = ttk.Button(config_frame, text="Browse", style="Browse.TButton", command=self.browse_dict)
        self.btn_browse_dict.grid(row=2, column=2, padx=5, pady=2)
        
        config_frame.columnconfigure(1, weight=1)

        # Ollama Status Bar
        status_frame = ttk.Frame(main)
        status_frame.pack(fill=tk.X, pady=(0, 15))
        ttk.Label(status_frame, text="Ollama Status:", style="Dim.TLabel").pack(side=tk.LEFT)
        self.status_label = ttk.Label(status_frame, textvariable=self.ollama_status, style="Status.TLabel", foreground=self.COLOR_ACCENT2)
        self.status_label.pack(side=tk.LEFT, padx=(10, 0))
        ttk.Button(status_frame, text="Save & Refresh", command=self.check_ollama_thread).pack(side=tk.RIGHT)

        # Folders Panel
        folder_frame = ttk.LabelFrame(main, text="📁 Folders", padding="15")
        folder_frame.pack(fill=tk.X, pady=(0, 15))

        ttk.Label(folder_frame, text="Input Folder:", width=12).grid(row=0, column=0, sticky=tk.W, pady=8)
        ttk.Entry(folder_frame, textvariable=self.input_folder).grid(row=0, column=1, padx=5, pady=5, sticky=tk.EW)
        self.btn_browse_in = ttk.Button(folder_frame, text="Browse", style="Browse.TButton", command=self.browse_input)
        self.btn_browse_in.grid(row=0, column=2, padx=5)

        ttk.Label(folder_frame, text="Output Folder:", width=12).grid(row=1, column=0, sticky=tk.W, pady=8)
        ttk.Entry(folder_frame, textvariable=self.output_folder).grid(row=1, column=1, padx=5, pady=5, sticky=tk.EW)
        self.btn_browse_out = ttk.Button(folder_frame, text="Browse", style="Browse.TButton", command=self.browse_output)
        self.btn_browse_out.grid(row=1, column=2, padx=5)

        folder_frame.columnconfigure(1, weight=1)

        # Options Panel
        opts_frame = ttk.LabelFrame(main, text="🛠 Options", padding="15")
        opts_frame.pack(fill=tk.X, pady=(0, 15))

        self.chk_subfolders = ttk.Checkbutton(opts_frame, text="Include subfolders", variable=self.use_subfolders)
        self.chk_subfolders.pack(anchor=tk.W, pady=2)

        self.chk_move = ttk.Checkbutton(opts_frame, text="Move files (instead of copy)", variable=self.move_instead)
        self.chk_move.pack(anchor=tk.W, pady=2)

        # Action Buttons
        btn_frame = ttk.Frame(main)
        btn_frame.pack(fill=tk.X, pady=(0, 15))

        self.start_btn = ttk.Button(btn_frame, text="▶ START PROCESSING", style="Start.TButton", command=self.start_processing)
        self.start_btn.pack(side=tk.LEFT, padx=(0, 15), expand=True, fill=tk.X)

        self.stop_btn = ttk.Button(btn_frame, text="⏹ STOP", style="Stop.TButton", command=self.stop_processing, state=tk.DISABLED)
        self.stop_btn.pack(side=tk.LEFT, expand=True, fill=tk.X)

        # Progress Area
        prog_frame = ttk.Frame(main)
        prog_frame.pack(fill=tk.X, pady=(0, 5))
        self.progress = ttk.Progressbar(prog_frame, mode="determinate")
        self.progress.pack(fill=tk.X, side=tk.TOP)
        self.progress_label = ttk.Label(prog_frame, text="Ready", style="Dim.TLabel")
        self.progress_label.pack(anchor=tk.W, pady=(5,0))

        # Log Panel
        log_frame = ttk.LabelFrame(main, text="💻 Processing Log", padding="2")
        log_frame.pack(fill=tk.BOTH, expand=True, pady=(10, 0))

        log_inner = tk.Frame(log_frame, bg=self.COLOR_LOG_BG)
        log_inner.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)

        self.log_text = tk.Text(
            log_inner, wrap=tk.WORD, font=("Consolas", 10),
            bg=self.COLOR_LOG_BG, fg=self.COLOR_TEXT, 
            insertbackground=self.COLOR_ACCENT, 
            selectbackground=self.COLOR_ACCENT3,
            selectforeground="#FFFFFF",
            borderwidth=0, highlightthickness=0, padx=10, pady=10
        )
        log_scroll = ttk.Scrollbar(log_inner, command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=log_scroll.set)

        log_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.log_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.log_text.tag_configure("error", foreground=self.COLOR_ACCENT)
        self.log_text.tag_configure("success", foreground=self.COLOR_ACCENT2)
        self.log_text.tag_configure("info", foreground=self.COLOR_ACCENT3)
        self.log_text.tag_configure("warn", foreground="#F0A000")
        
        if NSFW_DICT_CONTENT:
            self.log(f"[DICT] Loaded nsfw_dict.md ({len(NSFW_DICT_CONTENT)} chars) — vocabulary injected into prompt.", "info")
        else:
            self.log(f"[DICT] nsfw_dict.md not found at {DICT_PATH} — using prompt without dictionary.", "warn")

    def toggle_ui_state(self, is_running):
        state = tk.DISABLED if is_running else tk.NORMAL
        for widget in [self.btn_browse_in, self.btn_browse_out, self.start_btn, self.chk_subfolders, self.chk_move, self.btn_browse_dict]:
            widget.configure(state=state)
        self.stop_btn.configure(state=tk.NORMAL if is_running else tk.DISABLED)

    def browse_input(self):
        path = filedialog.askdirectory()
        if path:
            self.input_folder.set(path)
            if not self.output_folder.get():
                self.output_folder.set(str(Path(path) / "renamed"))

    def browse_output(self):
        path = filedialog.askdirectory()
        if path:
            self.output_folder.set(path)
            
    def browse_dict(self):
        path = filedialog.askopenfilename(
            filetypes=[("Markdown / Text", "*.md *.txt"), ("All Files", "*.*")]
        )
        if path:
            self.dict_path.set(path)
            self.reload_dict()

    def reload_dict(self, silent=False):
        global NSFW_DICT_CONTENT, VULGAR_PROMPT
        path = self.dict_path.get()
        NSFW_DICT_CONTENT = load_nsfw_dict(path)
        VULGAR_PROMPT = (VULGAR_PROMPT_TEMPLATE.replace("{DICT_CONTENT}", NSFW_DICT_CONTENT)
                         if NSFW_DICT_CONTENT
                         else VULGAR_PROMPT_TEMPLATE.replace(
                             "=== nsfw_dict.md lexicon (USE THESE WORDS) ===\n{DICT_CONTENT}\n=== end lexicon ===\n\n", ""))
        
        if not silent:
            if NSFW_DICT_CONTENT:
                self.log(f"[DICT] Reloaded dictionary from {path} ({len(NSFW_DICT_CONTENT)} chars).", "info")
            else:
                self.log(f"[DICT] Failed to load dictionary from {path}.", "warn")

    def log(self, msg, tag=""):
        self.log_text.configure(state=tk.NORMAL)
        self.log_text.insert(tk.END, msg + "\n", tag)
        self.log_text.see(tk.END)
        self.log_text.configure(state=tk.DISABLED)

    def check_ollama_thread(self):
        self.save_settings()
        def check():
            url = self.ollama_url.get()
            model = self.model_name.get()
            ok, msg = check_ollama_model(url, model)
            self.root.after(0, lambda: self.ollama_status.set(msg))
            color = self.COLOR_ACCENT2 if ok else self.COLOR_ACCENT
            self.root.after(0, lambda: self.status_label.configure(foreground=color))
        threading.Thread(target=check, daemon=True).start()

    def find_videos(self, folder, recursive=False):
        folder = Path(folder)
        pattern = "**/*" if recursive else "*"
        all_files = folder.glob(pattern) if recursive else folder.glob(pattern)
        videos = {p for p in all_files if p.is_file() and p.suffix.lower() in SUPPORTED_EXTS}
        
        def natural_key(p): 
            return [int(t) if t.isdigit() else t.lower() for t in re.split(r'(\d+)', str(p))]
            
        return sorted(list(videos), key=natural_key)

    def start_processing(self):
        input_dir = self.input_folder.get().strip()
        output_dir = self.output_folder.get().strip()

        if not input_dir or not Path(input_dir).exists():
            messagebox.showerror("Error", "Please select a valid input folder.")
            return
        if not output_dir:
            messagebox.showerror("Error", "Please select an output folder.")
            return

        Path(output_dir).mkdir(parents=True, exist_ok=True)

        global OLLAMA_URL, MODEL_NAME
        OLLAMA_URL = self.ollama_url.get()
        MODEL_NAME = self.model_name.get()
        
        ok, msg = check_ollama_model(OLLAMA_URL, MODEL_NAME)
        if not ok:
            messagebox.showerror("Ollama Error", msg)
            return

        self.save_settings()
        self.is_running = True
        self.stop_event.clear()
        self.toggle_ui_state(True)

        threading.Thread(target=self.process_all, args=(input_dir, output_dir, OLLAMA_URL, MODEL_NAME), daemon=True).start()

    def stop_processing(self):
        self.stop_event.set()
        self.log("\n[!] Stop requested... finishing current frame/video.", "warn")
        self.stop_btn.configure(state=tk.DISABLED)

    def process_all(self, input_dir, output_dir, ollama_url, model_name):
        def safe_log(msg, tag=""):
            self.root.after(0, lambda m=msg, t=tag: self.log(m, t))

        videos = self.find_videos(input_dir, self.use_subfolders.get())
        total = len(videos)

        if total == 0:
            self.root.after(0, lambda: messagebox.showinfo("No Videos", "No supported video files found."))
            self.root.after(0, lambda: self.reset_ui())
            return

        self.root.after(0, lambda: self.log(f"\n{'='*60}\nFound {total} video(s) to process\n{'='*60}", "info"))
        self.root.after(0, lambda: self.progress.configure(maximum=total, value=0))

        processed = 0
        failed = 0
        move = self.move_instead.get()

        for i, video_path in enumerate(videos):
            if self.stop_event.is_set():
                safe_log("\n[!] Processing stopped by user.", "warn")
                break

            self.root.after(0, lambda v=video_path, idx=i, tot=total: (
                self.progress_label.configure(text=f"Processing {idx+1}/{tot}: {Path(v).name[:50]}..."),
                self.progress.configure(value=idx)
            ))

            result = process_video(
                str(video_path),
                output_dir,
                safe_log,
                self.stop_event,
                move,
                ollama_url,
                model_name
            )

            if result:
                processed += 1
            else:
                failed += 1

            time.sleep(0.5)

        self.root.after(0, lambda: self.log(f"\n{'='*60}\nDONE! Processed: {processed}, Failed: {failed}\n{'='*60}", "success"))
        self.root.after(0, lambda: self.progress.configure(value=total))
        self.root.after(0, lambda: self.progress_label.configure(text=f"Complete - {processed} processed, {failed} failed"))
        self.root.after(0, lambda: self.reset_ui())

    def reset_ui(self):
        self.is_running = False
        self.toggle_ui_state(False)

    def on_closing(self):
        self.save_settings()
        self.root.destroy()

# ============== MAIN ==============

def main():
    root = tk.Tk()
    app = NSFWVideoRenamerApp(root)
    root.mainloop()

if __name__ == "__main__":
    main()