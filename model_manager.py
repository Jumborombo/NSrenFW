"""Download, resume, and verify the local vision model."""

from __future__ import annotations

import hashlib
import os
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

import requests

from app_paths import models_dir

MODEL_REPO = "mradermacher/Qwen2.5-VL-7B-NSFW-Caption-V3-abliterated-GGUF"
MODEL_REVISION = "e4e664000484edfaac1ae34d733ad6b5e16f4468"
HF_BASE = f"https://huggingface.co/{MODEL_REPO}/resolve/{MODEL_REVISION}"


@dataclass(frozen=True)
class ModelFile:
    filename: str
    size: int
    sha256: str
    label: str

    @property
    def url(self) -> str:
        return f"{HF_BASE}/{self.filename}"


MAIN_MODEL = ModelFile(
    filename="Qwen2.5-VL-7B-NSFW-Caption-V3-abliterated.Q4_K_M.gguf",
    size=4_683_072_992,
    sha256="f5fb6c2b3f773d64e7d25026c7c34bb80636cd2b5d3415cdd4afb60eb43fc615",
    label="Main model (Q4_K_M)",
)

MMPROJ_MODEL = ModelFile(
    filename="Qwen2.5-VL-7B-NSFW-Caption-V3-abliterated.mmproj-Q8_0.gguf",
    size=856_130_720,
    sha256="1665689dbe97ce4f9c338adcc19f0335ac7794392f71e05494baf7546ce05161",
    label="Vision projector (mmproj Q8_0)",
)


class DownloadCancelled(Exception):
    pass


class ModelError(Exception):
    pass


ProgressCallback = Callable[[int, int, float, str], None]
StatusCallback = Callable[[str], None]


def human_size(num_bytes: float) -> str:
    value = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{int(value)} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} TB"


class ModelManager:
    def __init__(self, model_dir: Optional[Path] = None):
        self.model_dir = Path(model_dir) if model_dir else models_dir()
        self.main_path: Path = self.model_dir / MAIN_MODEL.filename
        self.mmproj_path: Path = self.model_dir / MMPROJ_MODEL.filename
        self.custom_paths = False
        self._cancel = threading.Event()

    # ------------------------------------------------------------------ paths
    def set_paths(self, main_path: Path | str, mmproj_path: Path | str) -> None:
        self.main_path = Path(main_path)
        self.mmproj_path = Path(mmproj_path)
        self.custom_paths = True

    def use_default_paths(self) -> None:
        self.main_path = self.model_dir / MAIN_MODEL.filename
        self.mmproj_path = self.model_dir / MMPROJ_MODEL.filename
        self.custom_paths = False

    def installed(self) -> bool:
        if self.custom_paths:
            return self.main_path.is_file() and self.mmproj_path.is_file()
        return self._looks_complete(self.main_path, MAIN_MODEL.size) and self._looks_complete(
            self.mmproj_path, MMPROJ_MODEL.size
        )

    def missing_files(self) -> list[ModelFile]:
        if self.custom_paths:
            missing: list[ModelFile] = []
            if not self.main_path.is_file():
                missing.append(MAIN_MODEL)
            if not self.mmproj_path.is_file():
                missing.append(MMPROJ_MODEL)
            return missing
        missing = []
        if not self._looks_complete(self.main_path, MAIN_MODEL.size):
            missing.append(MAIN_MODEL)
        if not self._looks_complete(self.mmproj_path, MMPROJ_MODEL.size):
            missing.append(MMPROJ_MODEL)
        return missing

    @staticmethod
    def _looks_complete(path: Path, expected_size: int) -> bool:
        try:
            return path.is_file() and path.stat().st_size == expected_size
        except OSError:
            return False

    # --------------------------------------------------------------- download
    def cancel(self) -> None:
        self._cancel.set()

    def reset_cancel(self) -> None:
        self._cancel.clear()

    def download(
        self,
        progress: Optional[ProgressCallback] = None,
        status: Optional[StatusCallback] = None,
    ) -> None:
        self.reset_cancel()
        self.model_dir.mkdir(parents=True, exist_ok=True)
        missing = self.missing_files()
        if not missing:
            if status:
                status("Model files are already installed.")
            return

        total_bytes = sum(item.size for item in missing)
        done_before = 0
        for model_file in missing:
            if self._cancel.is_set():
                raise DownloadCancelled()
            target = self.main_path if model_file is MAIN_MODEL else self.mmproj_path
            self._download_with_retries(
                model_file, target, done_before, total_bytes, progress, status
            )
            done_before += model_file.size

        if status:
            status("Model download complete.")

    def _download_with_retries(
        self,
        model_file: ModelFile,
        target: Path,
        done_before: int,
        total_bytes: int,
        progress: Optional[ProgressCallback],
        status: Optional[StatusCallback],
    ) -> None:
        last_error: Optional[Exception] = None
        for attempt in range(3):
            if self._cancel.is_set():
                raise DownloadCancelled()
            try:
                self._download_one(
                    model_file, target, done_before, total_bytes, progress, status
                )
                return
            except DownloadCancelled:
                raise
            except requests.RequestException as exc:
                last_error = exc
                if attempt < 2:
                    if status:
                        status(f"Network error, resuming... ({attempt + 1}/3)")
                    time.sleep(2)
            except ModelError:
                raise
        raise ModelError(f"Download failed after 3 attempts: {last_error}")

    def _download_one(
        self,
        model_file: ModelFile,
        target: Path,
        done_before: int,
        total_bytes: int,
        progress: Optional[ProgressCallback],
        status: Optional[StatusCallback],
    ) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        part = target.with_suffix(target.suffix + ".part")

        if target.exists():
            try:
                if target.stat().st_size == model_file.size:
                    return
                target.unlink()
            except OSError:
                pass

        existing = part.stat().st_size if part.exists() else 0
        if existing > model_file.size:
            part.unlink(missing_ok=True)
            existing = 0

        if existing == model_file.size:
            self._verify_and_promote(part, target, model_file, status)
            if progress:
                progress(done_before + model_file.size, total_bytes, 0.0, model_file.label)
            return

        headers = {"User-Agent": "NSrenFW/1.0"}
        if existing:
            headers["Range"] = f"bytes={existing}-"

        if status:
            status(f"Downloading {model_file.label}...")

        session = requests.Session()
        session.trust_env = True
        try:
            response = session.get(
                model_file.url,
                headers=headers,
                stream=True,
                timeout=(20, 60),
                allow_redirects=True,
            )
            if response.status_code == 416 and existing:
                response.close()
                part.unlink(missing_ok=True)
                raise requests.RequestException("Server rejected the resume range; restarting.")
            if response.status_code not in (200, 206):
                detail = response.text[:300] if response.text else ""
                raise ModelError(
                    f"Download failed for {model_file.filename}: "
                    f"HTTP {response.status_code}. {detail}"
                )

            append = response.status_code == 206 and existing > 0
            downloaded = existing if append else 0
            start_time = time.monotonic()
            last_emit = 0.0
            try:
                with open(part, "ab" if append else "wb") as handle:
                    for chunk in response.iter_content(chunk_size=1024 * 1024):
                        if self._cancel.is_set():
                            raise DownloadCancelled()
                        if not chunk:
                            continue
                        handle.write(chunk)
                        downloaded += len(chunk)
                        now = time.monotonic()
                        if progress and (now - last_emit >= 0.4 or downloaded >= model_file.size):
                            elapsed = max(now - start_time, 0.001)
                            speed = (downloaded - (existing if append else 0)) / elapsed
                            progress(
                                done_before + downloaded,
                                total_bytes,
                                speed,
                                model_file.label,
                            )
                            last_emit = now
            finally:
                response.close()
        finally:
            session.close()

        if downloaded != model_file.size:
            raise ModelError(
                f"{model_file.filename} is incomplete "
                f"({downloaded} of {model_file.size} bytes). Re-run to resume."
            )

        self._verify_and_promote(part, target, model_file, status)
        if progress:
            progress(done_before + model_file.size, total_bytes, 0.0, model_file.label)

    def _verify_and_promote(
        self,
        part: Path,
        target: Path,
        model_file: ModelFile,
        status: Optional[StatusCallback],
    ) -> None:
        if status:
            status(f"Verifying {model_file.label}...")
        actual = self._sha256(part)
        if actual.lower() != model_file.sha256.lower():
            part.unlink(missing_ok=True)
            raise ModelError(
                f"Checksum mismatch for {model_file.filename}. "
                "The bad file was removed; please retry the download."
            )
        os.replace(part, target)

    @staticmethod
    def _sha256(path: Path) -> str:
        digest = hashlib.sha256()
        with open(path, "rb") as handle:
            for chunk in iter(lambda: handle.read(4 * 1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def verify(self) -> tuple[bool, str]:
        """Deep verification used by the self-test."""
        if not self.installed():
            return False, "Model files are missing or incomplete."
        if self.custom_paths:
            return True, "Custom model files are present."
        for model_file, path in ((MAIN_MODEL, self.main_path), (MMPROJ_MODEL, self.mmproj_path)):
            actual = self._sha256(path)
            if actual.lower() != model_file.sha256.lower():
                return False, f"Checksum mismatch for {model_file.filename}."
        return True, "Model files verified."
