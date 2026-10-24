"""Filesystem paths, logging, and small Windows helpers for NSrenFW."""

from __future__ import annotations

import ctypes
import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

APP_NAME = "NSrenFW"
APP_VERSION = "1.0.0"


def _env_path(name: str, fallback: Path) -> Path:
    value = os.environ.get(name)
    return Path(value) if value else fallback


def _ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def bundle_dir() -> Path:
    """Directory containing bundled read-only resources (PyInstaller _MEIPASS)."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent


def exe_dir() -> Path:
    """Directory containing the running EXE (or this script in dev mode)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def appdata_dir() -> Path:
    return _ensure_dir(_env_path("APPDATA", Path.home() / "AppData" / "Roaming") / APP_NAME)


def localappdata_dir() -> Path:
    return _ensure_dir(_env_path("LOCALAPPDATA", Path.home() / "AppData" / "Local") / APP_NAME)


def models_dir() -> Path:
    return _ensure_dir(localappdata_dir() / "models")


def logs_dir() -> Path:
    return _ensure_dir(localappdata_dir() / "logs")


CONFIG_PATH = appdata_dir() / "config.json"
LOG_PATH = logs_dir() / "nsrenfw.log"
LEGACY_CONFIG_PATH = Path.home() / ".nsfw_renamer.json"


def default_dict_path() -> Path:
    """Prefer a user-supplied dict next to the EXE, then the embedded copy."""
    external = exe_dir() / "nsfw_dict.md"
    if external.is_file():
        return external
    embedded = bundle_dir() / "nsfw_dict.md"
    if embedded.is_file():
        return embedded
    return Path(__file__).resolve().parent / "nsfw_dict.md"


def setup_logging() -> logging.Logger:
    logger = logging.getLogger("nsrenfw")
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
    try:
        handler = RotatingFileHandler(
            LOG_PATH, maxBytes=1_000_000, backupCount=3, encoding="utf-8"
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    except Exception:
        pass
    if sys.stderr is not None:
        stream = logging.StreamHandler()
        stream.setFormatter(formatter)
        logger.addHandler(stream)
    return logger


def enable_dpi_awareness() -> None:
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def open_in_explorer(path: Path) -> None:
    try:
        os.startfile(str(path))  # type: ignore[attr-defined]
    except Exception:
        pass
