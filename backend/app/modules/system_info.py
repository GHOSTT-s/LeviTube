"""Hardware, dependency, and Ollama capability detection."""

from __future__ import annotations

import platform
import shutil
import subprocess
from pathlib import Path

import httpx
import psutil

from app.config import settings
from app.models import ModelRecommendation, SystemSpecsResponse


def _detect_cpu_model() -> str:
    proc = platform.processor()
    if proc:
        return proc
    try:
        if platform.system() == "Linux":
            for line in Path("/proc/cpuinfo").read_text(encoding="utf-8", errors="ignore").splitlines():
                if line.lower().startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.machine() or "Unknown CPU"


def _detect_gpu() -> tuple[str, bool]:
    if shutil.which("nvidia-smi"):
        try:
            out = subprocess.check_output(
                ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=3,
            ).strip()
            if out:
                return out.splitlines()[0].strip(), True
        except (subprocess.SubprocessError, OSError):
            pass

    if platform.system() == "Windows" and shutil.which("powershell"):
        try:
            out = subprocess.check_output(
                [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    "(Get-CimInstance Win32_VideoController | Select-Object -ExpandProperty Name) -join ', '",
                ],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=4,
            ).strip()
            if out:
                dedicated = any(k in out.lower() for k in ("rtx", "gtx", "radeon rx", "arc a"))
                return out, dedicated
        except (subprocess.SubprocessError, OSError):
            pass

    if shutil.which("lspci"):
        try:
            out = subprocess.check_output(["lspci"], stderr=subprocess.DEVNULL, text=True, timeout=3)
            for line in out.splitlines():
                lower = line.lower()
                if any(tag in lower for tag in ("vga compatible", "3d controller", "display controller")):
                    name = line.split(":", 2)[-1].strip()
                    dedicated = any(k in lower for k in ("nvidia", "radeon rx", "rtx", "gtx"))
                    return name, dedicated
        except (subprocess.SubprocessError, OSError):
            pass

    return "Integrated / CPU-only (no dedicated GPU detected)", False


def detect_ffmpeg() -> tuple[bool, str]:
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        return False, "Not installed"
    try:
        out = subprocess.check_output(
            [ffmpeg_bin, "-version"],
            stderr=subprocess.STDOUT,
            text=True,
            timeout=3,
        )
        first_line = out.splitlines()[0].strip() if out else "Installed"
        return True, first_line
    except (subprocess.SubprocessError, OSError):
        return False, "Installed but failed to execute"


def detect_ollama(base_url: str | None = None) -> tuple[bool, list[str]]:
    url = (base_url or settings.ollama_base_url).rstrip("/")
    try:
        with httpx.Client(timeout=1.5) as client:
            resp = client.get(f"{url}/api/tags")
            if resp.status_code == 200:
                payload = resp.json()
                models = [m.get("name", "") for m in payload.get("models", []) if m.get("name")]
                return True, models
    except (httpx.HTTPError, ValueError):
        pass
    return False, []


def recommend_models(ram_total_gb: float, dedicated_gpu: bool) -> list[ModelRecommendation]:
    recs: list[ModelRecommendation] = [
        ModelRecommendation(
            name="qwen2.5:3b",
            size_hint="~2.0 GB",
            min_ram_gb=6,
            reason="Fast on CPU-only laptops (Ryzen 5 / 8 GB RAM); good structured script output.",
        ),
        ModelRecommendation(
            name="llama3.2:3b",
            size_hint="~2.0 GB",
            min_ram_gb=6,
            reason="Lightweight general-purpose narration and summarization model for CPU inference.",
        ),
    ]
    if ram_total_gb >= 12 or dedicated_gpu:
        recs.append(
            ModelRecommendation(
                name="qwen2.5:7b",
                size_hint="~4.7 GB",
                min_ram_gb=12,
                reason="Higher-quality long-form scripts and tighter research adherence when 12+ GB RAM is available.",
            )
        )
    if ram_total_gb >= 16 and dedicated_gpu:
        recs.append(
            ModelRecommendation(
                name="llama3.1:8b",
                size_hint="~4.9 GB",
                min_ram_gb=16,
                reason="Strong narrative writing when GPU acceleration is present.",
            )
        )
    return recs


def get_system_specs() -> SystemSpecsResponse:
    vm = psutil.virtual_memory()
    settings.ensure_directories()
    disk = psutil.disk_usage(str(settings.projects_dir))

    ram_total_gb = round(vm.total / (1024**3), 2)
    ram_available_gb = round(vm.available / (1024**3), 2)
    disk_total_gb = round(disk.total / (1024**3), 2)
    disk_free_gb = round(disk.free / (1024**3), 2)

    gpu_name, dedicated_gpu = _detect_gpu()
    ffmpeg_ok, ffmpeg_ver = detect_ffmpeg()
    ollama_ok, ollama_models = detect_ollama()

    warnings: list[str] = []
    if not ffmpeg_ok:
        warnings.append("FFmpeg is not available on PATH. Video rendering will be unavailable until FFmpeg is installed.")
    if not ollama_ok:
        warnings.append(
            f"Ollama is not reachable at {settings.ollama_base_url}. Install/start Ollama before local AI script generation."
        )
    if disk_free_gb < 10:
        warnings.append(f"Low disk space ({disk_free_gb} GB free). At least 10 GB is recommended for models and renders.")
    if ram_total_gb < 8:
        warnings.append(f"Detected {ram_total_gb} GB RAM. Stick to 3B quantized models and lower-resolution previews.")

    return SystemSpecsResponse(
        os=f"{platform.system()} {platform.release()} ({platform.machine()})",
        cpu_model=_detect_cpu_model(),
        cpu_cores_logical=psutil.cpu_count(logical=True) or 1,
        ram_total_gb=ram_total_gb,
        ram_available_gb=ram_available_gb,
        disk_total_gb=disk_total_gb,
        disk_free_gb=disk_free_gb,
        gpu_detected=gpu_name,
        dedicated_gpu=dedicated_gpu,
        ffmpeg_available=ffmpeg_ok,
        ffmpeg_version=ffmpeg_ver,
        ollama_available=ollama_ok,
        ollama_url=settings.ollama_base_url,
        ollama_models=ollama_models,
        recommended_models=recommend_models(ram_total_gb, dedicated_gpu),
        warnings=warnings,
    )
