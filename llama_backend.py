"""Manage the bundled llama.cpp server used for local vision inference."""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import logging
import os
import re
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Callable, Optional

import requests

from app_paths import bundle_dir, logs_dir

logger = logging.getLogger("nsrenfw")

CREATE_NO_WINDOW = 0x08000000
KILL_ON_JOB_CLOSE = 0x2000
JOB_OBJECT_EXTENDED_LIMIT_INFORMATION_CLASS = 9


class BackendError(Exception):
    pass


class LlamaBackend:
    """Starts/stops llama-server and sends vision chat requests to it."""

    def __init__(
        self,
        log_callback: Optional[Callable[[str, str], None]] = None,
        status_callback: Optional[Callable[[str], None]] = None,
    ):
        self.log = log_callback or (lambda msg, tag="": None)
        self.status = status_callback or (lambda msg: None)

        self.process: Optional[subprocess.Popen] = None
        self.port: Optional[int] = None
        self.backend_name = ""
        self.device_name = ""
        self.model_path: Optional[Path] = None
        self.mmproj_path: Optional[Path] = None

        self._job = None
        self._log_file = None
        self._state_lock = threading.Lock()
        self._start_lock = threading.Lock()
        self._stop_requested = threading.Event()

        self._session = requests.Session()
        self._session.trust_env = False

    # ------------------------------------------------------------------ state
    @property
    def running(self) -> bool:
        process = self.process
        return process is not None and process.poll() is None

    @property
    def base_url(self) -> str:
        if not self.port:
            raise BackendError("The local AI backend is not running.")
        return f"http://127.0.0.1:{self.port}"

    def server_dir(self, backend: str) -> Path:
        name = "llama-vulkan" if backend == "vulkan" else "llama-cpu"
        candidates = [bundle_dir() / name]
        if not getattr(sys, "frozen", False):
            candidates.append(Path(__file__).resolve().parent / "vendor" / name)
        for candidate in candidates:
            if (candidate / "llama-server.exe").is_file():
                return candidate
        raise BackendError(
            f"Bundled llama.cpp backend '{name}' was not found. "
            "Run scripts/fetch_llama.ps1 and rebuild."
        )

    # --------------------------------------------------------------- detection
    def _list_devices(self, backend: str) -> tuple[list[tuple[str, str]], str]:
        server_dir = self.server_dir(backend)
        exe = server_dir / "llama-server.exe"
        try:
            completed = subprocess.run(
                [str(exe), "--list-devices"],
                cwd=str(server_dir),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=20,
                creationflags=CREATE_NO_WINDOW,
            )
        except Exception as exc:
            return [], f"{exc}"

        output = completed.stdout or ""
        devices: list[tuple[str, str]] = []
        for line in output.splitlines():
            match = re.match(r"\s*([A-Za-z]+\d+):\s*(.+?)\s*$", line)
            if not match:
                continue
            device_id, description = match.group(1), match.group(2)
            if re.search(r"virtual|basic render|microsoft|software", description, re.I):
                continue
            devices.append((device_id, description))
        return devices, output

    def detect(self) -> dict:
        devices, raw = self._list_devices("vulkan")
        if devices:
            def free_memory(item: tuple[str, str]) -> int:
                match = re.search(r"(\d+)\s*MiB free", item[1])
                return int(match.group(1)) if match else 0

            device_id, description = max(devices, key=free_memory)
            return {
                "backend": "vulkan",
                "device_id": device_id,
                "device_name": description,
                "raw": raw,
            }
        return {
            "backend": "cpu",
            "device_id": None,
            "device_name": "CPU",
            "raw": raw,
        }

    def detect_summary(self) -> tuple[bool, str]:
        try:
            result = self.detect()
            if result["backend"] == "vulkan":
                return True, f"Vulkan: {result['device_name']}"
            return False, "No Vulkan GPU detected - CPU fallback"
        except BackendError as exc:
            return False, str(exc)
        except Exception as exc:
            return False, f"GPU detection failed: {exc}"

    # ------------------------------------------------------------------- start
    def start(
        self,
        model_path: Path | str,
        mmproj_path: Path | str,
        prefer: str = "auto",
        mmproj_offload: bool = True,
        ctx: int = 4096,
    ) -> None:
        if self.running:
            return
        if not self._start_lock.acquire(blocking=False):
            raise BackendError("The local AI backend is already starting.")
        try:
            self._stop_requested.clear()
            attempts: list[tuple[str, Optional[dict], bool]] = []
            if prefer == "cpu":
                attempts.append(("cpu", None, False))
            else:
                detection: Optional[dict] = None
                try:
                    detection = self.detect()
                except Exception as exc:
                    self.log(f"[AI] GPU detection failed: {exc}", "warn")
                if detection and detection.get("backend") == "vulkan":
                    attempts.append(("vulkan", detection, mmproj_offload))
                    attempts.append(("vulkan", detection, not mmproj_offload))
                elif prefer == "vulkan":
                    raise BackendError(
                        "No Vulkan GPU was detected. Choose 'Auto (Vulkan GPU)' "
                        "or 'CPU only'."
                    )
                if prefer != "vulkan":
                    attempts.append(("cpu", None, False))

            last_error: Optional[Exception] = None
            for backend, detection, offload in attempts:
                if self._stop_requested.is_set():
                    raise BackendError("Backend start cancelled.")
                try:
                    self._start_once(
                        backend,
                        detection,
                        Path(model_path),
                        Path(mmproj_path),
                        offload,
                        ctx,
                    )
                    return
                except Exception as exc:
                    if self._stop_requested.is_set():
                        raise BackendError("Backend start cancelled.") from exc
                    last_error = exc
                    self.log(f"[AI] {backend} start failed: {exc}", "warn")
                    logger.exception("Backend start failed (%s)", backend)
                    with self._state_lock:
                        self._stop_locked()
            raise BackendError(f"Could not start the local AI backend. {last_error}")
        finally:
            self._start_lock.release()

    def _start_once(
        self,
        backend: str,
        detection: Optional[dict],
        model_path: Path,
        mmproj_path: Path,
        mmproj_offload: bool,
        ctx: int,
    ) -> None:
        server_dir = self.server_dir(backend)
        exe = server_dir / "llama-server.exe"
        port = self._free_port()

        command = [
            str(exe),
            "-m",
            str(model_path),
            "--mmproj",
            str(mmproj_path),
            "-c",
            str(ctx),
            "-np",
            "1",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--no-webui",
        ]
        if backend == "cpu":
            command += ["-ngl", "0"]
        else:
            command += ["-ngl", "auto", "-fit", "on", "--fit-target", "512"]
            if detection and detection.get("device_id"):
                command += ["--device", detection["device_id"]]
        if not mmproj_offload:
            command += ["--no-mmproj-offload"]

        log_path = logs_dir() / "llama-server.log"
        log_handle = open(log_path, "a", encoding="utf-8", errors="replace")
        log_handle.write(
            f"\n===== {time.strftime('%Y-%m-%d %H:%M:%S')} starting {backend} =====\n"
        )
        log_handle.flush()

        env = os.environ.copy()
        env["PATH"] = str(server_dir) + os.pathsep + env.get("PATH", "")

        try:
            process = subprocess.Popen(
                command,
                cwd=str(server_dir),
                stdout=log_handle,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                creationflags=CREATE_NO_WINDOW,
                env=env,
            )
        except Exception:
            log_handle.close()
            raise

        with self._state_lock:
            self.process = process
            self.port = port
            self.backend_name = backend
            self.device_name = detection["device_name"] if detection else "CPU"
            self.model_path = model_path
            self.mmproj_path = mmproj_path
            self._log_file = log_handle
            self._assign_job(process)

        self.status(f"Loading model on {self.device_name}...")
        self.log(
            f"[AI] Starting {backend} backend on {self.device_name} "
            f"(port {port}, vision encoder {'GPU' if mmproj_offload else 'CPU'})",
            "info",
        )
        self._wait_ready(timeout=300 if backend == "cpu" else 180)

    def _wait_ready(self, timeout: int) -> None:
        started = time.monotonic()
        deadline = started + timeout
        last_status = 0.0
        while time.monotonic() < deadline:
            if self._stop_requested.is_set():
                raise BackendError("Backend start cancelled.")
            process = self.process
            if process is None:
                raise BackendError("The local AI backend was stopped.")
            if process.poll() is not None:
                tail = self._log_tail()
                raise BackendError(
                    f"llama-server exited with code {process.returncode}.\n{tail}"
                )
            try:
                response = self._session.get(f"{self.base_url}/health", timeout=3)
                if response.status_code == 200:
                    self.status(f"Ready on {self.device_name}")
                    self.log(
                        f"[AI] Backend ready ({self.backend_name}, {self.device_name})",
                        "success",
                    )
                    return
            except requests.RequestException:
                pass
            now = time.monotonic()
            if now - last_status >= 5:
                elapsed = int(now - started)
                self.status(f"Loading model on {self.device_name}... ({elapsed}s)")
                last_status = now
            time.sleep(1.0)
        raise BackendError(
            f"Timed out waiting for llama-server after {timeout}s.\n{self._log_tail()}"
        )

    # -------------------------------------------------------------------- stop
    def stop(self) -> None:
        self._stop_requested.set()
        with self._state_lock:
            self._stop_locked()

    def _stop_locked(self) -> None:
        process = self.process
        self.process = None
        self.port = None
        if process is not None and process.poll() is None:
            try:
                process.terminate()
                process.wait(timeout=8)
            except Exception:
                try:
                    process.kill()
                except Exception:
                    pass
        if self._job:
            try:
                ctypes.windll.kernel32.CloseHandle(self._job)
            except Exception:
                pass
            self._job = None
        if self._log_file:
            try:
                self._log_file.flush()
                self._log_file.close()
            except Exception:
                pass
            self._log_file = None

    def _assign_job(self, process: subprocess.Popen) -> None:
        if sys.platform != "win32":
            return
        try:
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

            class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
                _fields_ = [
                    ("PerProcessUserTimeLimit", ctypes.c_int64),
                    ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", ctypes.c_uint32),
                    ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t),
                    ("ActiveProcessLimit", ctypes.c_uint32),
                    ("Affinity", ctypes.c_size_t),
                    ("PriorityClass", ctypes.c_uint32),
                    ("SchedulingClass", ctypes.c_uint32),
                ]

            class IO_COUNTERS(ctypes.Structure):
                _fields_ = [
                    ("ReadOperationCount", ctypes.c_uint64),
                    ("WriteOperationCount", ctypes.c_uint64),
                    ("OtherOperationCount", ctypes.c_uint64),
                    ("ReadTransferCount", ctypes.c_uint64),
                    ("WriteTransferCount", ctypes.c_uint64),
                    ("OtherTransferCount", ctypes.c_uint64),
                ]

            class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
                _fields_ = [
                    ("BasicLimitInformation", JOBOBJECT_BASIC_LIMIT_INFORMATION),
                    ("IoInfo", IO_COUNTERS),
                    ("ProcessMemoryLimit", ctypes.c_size_t),
                    ("JobMemoryLimit", ctypes.c_size_t),
                    ("PeakProcessMemoryUsed", ctypes.c_size_t),
                    ("PeakJobMemoryUsed", ctypes.c_size_t),
                ]

            kernel32.CreateJobObjectW.restype = wt.HANDLE
            kernel32.CreateJobObjectW.argtypes = [wt.LPVOID, wt.LPCWSTR]
            kernel32.SetInformationJobObject.argtypes = [
                wt.HANDLE,
                ctypes.c_int,
                wt.LPVOID,
                wt.DWORD,
            ]
            kernel32.AssignProcessToJobObject.argtypes = [wt.HANDLE, wt.HANDLE]
            kernel32.CloseHandle.argtypes = [wt.HANDLE]

            job = kernel32.CreateJobObjectW(None, None)
            if not job:
                return
            info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
            info.BasicLimitInformation.LimitFlags = KILL_ON_JOB_CLOSE
            if not kernel32.SetInformationJobObject(
                job,
                JOB_OBJECT_EXTENDED_LIMIT_INFORMATION_CLASS,
                ctypes.byref(info),
                ctypes.sizeof(info),
            ):
                kernel32.CloseHandle(job)
                return
            if not kernel32.AssignProcessToJobObject(job, int(process._handle)):
                kernel32.CloseHandle(job)
                return
            self._job = job
        except Exception:
            self._job = None

    # --------------------------------------------------------------- inference
    def describe_image(
        self,
        image_b64: str,
        prompt: str,
        system_prompt: str,
        timeout: int = 240,
    ) -> str:
        if not self.running:
            raise BackendError("The local AI backend is not running.")

        payload = {
            "model": "nsfw-vl",
            "messages": [
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/jpeg;base64,{image_b64}"
                            },
                        },
                    ],
                },
            ],
            "temperature": 0.9,
            "top_p": 0.95,
            "max_tokens": 200,
            "stream": False,
        }

        response = None
        try:
            response = self._session.post(
                f"{self.base_url}/v1/chat/completions",
                json=payload,
                timeout=(10, timeout),
            )
            response.raise_for_status()
            data = response.json()
        except requests.HTTPError as exc:
            detail = ""
            try:
                detail = response.text[:500] if response is not None else ""
            except Exception:
                pass
            status = response.status_code if response is not None else "?"
            raise BackendError(f"AI request failed (HTTP {status}). {detail}") from exc
        except requests.RequestException as exc:
            raise BackendError(f"AI request failed: {exc}") from exc

        choices = data.get("choices") or []
        if not choices:
            raise BackendError(f"AI response had no choices: {str(data)[:300]}")
        message = choices[0].get("message") or {}
        content = message.get("content")
        if isinstance(content, list):
            content = "".join(
                part.get("text", "")
                for part in content
                if isinstance(part, dict)
            )
        return (content or "").strip()

    # ----------------------------------------------------------------- helpers
    @staticmethod
    def _free_port() -> int:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind(("127.0.0.1", 0))
            return int(sock.getsockname()[1])

    def _log_tail(self, lines: int = 30) -> str:
        try:
            if self._log_file:
                self._log_file.flush()
            with open(
                logs_dir() / "llama-server.log", "r", encoding="utf-8", errors="replace"
            ) as handle:
                content = handle.readlines()
            return "".join(content[-lines:])
        except Exception:
            return ""
