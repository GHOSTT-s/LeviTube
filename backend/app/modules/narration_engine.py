"""Local TTS narration engine with Kokoro, Piper, Windows SAPI, and espeak support."""

from __future__ import annotations

from datetime import datetime, timezone
import importlib.util
import json
import logging
from pathlib import Path
import platform
import shutil
import subprocess
import uuid
import wave

from app.database import get_connection
from app.models import NarrationRequest, NarrationResponse, SceneAudioClip, VoiceOption
from app.modules import project_manager, script_review

logger = logging.getLogger(__name__)


class NarrationError(RuntimeError):
    """Raised when local TTS synthesis or audio validation fails."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _kokoro_installed() -> bool:
    return (
        importlib.util.find_spec("kokoro") is not None
        and importlib.util.find_spec("soundfile") is not None
    )


def _piper_binary() -> str | None:
    return shutil.which("piper")


def _espeak_binary() -> str | None:
    return shutil.which("espeak-ng") or shutil.which("espeak")


def _windows_sapi_available() -> bool:
    return platform.system() == "Windows" and shutil.which("powershell") is not None


def list_available_voices() -> list[VoiceOption]:
    kokoro_ok = _kokoro_installed()
    piper_ok = _piper_binary() is not None
    sapi_ok = _windows_sapi_available()
    espeak_ok = _espeak_binary() is not None

    return [
        VoiceOption(
            id="af_heart",
            name="Kokoro — Heart (Warm Female)",
            engine="kokoro",
            language="en",
            available=kokoro_ok,
            notes="Install optional local Kokoro TTS (`pip install kokoro soundfile`) for neural voiceovers.",
        ),
        VoiceOption(
            id="am_michael",
            name="Kokoro — Michael (Clear Male)",
            engine="kokoro",
            language="en",
            available=kokoro_ok,
            notes="Neural male narrator via Kokoro TTS.",
        ),
        VoiceOption(
            id="bf_emma",
            name="Kokoro — Emma (British Female)",
            engine="kokoro",
            language="en",
            available=kokoro_ok,
            notes="Neural British female narrator via Kokoro TTS.",
        ),
        VoiceOption(
            id="bm_george",
            name="Kokoro — George (British Male)",
            engine="kokoro",
            language="en",
            available=kokoro_ok,
            notes="Neural British male narrator via Kokoro TTS.",
        ),
        VoiceOption(
            id="piper_en_us_lessac",
            name="Piper — en_US Lessac (Local ONNX)",
            engine="piper",
            language="en",
            available=piper_ok,
            notes="Fast CPU neural TTS when `piper` CLI and an ONNX voice model are installed.",
        ),
        VoiceOption(
            id="windows_sapi_default",
            name="Windows Built-in Offline Voice (SAPI)",
            engine="windows_sapi",
            language="en",
            available=sapi_ok,
            notes="Zero-install offline Windows 10/11 narration fallback.",
        ),
        VoiceOption(
            id="espeak_en",
            name="eSpeak-NG Offline Voice (Linux/Cross-platform)",
            engine="espeak",
            language="en",
            available=espeak_ok,
            notes="Lightweight offline fallback when espeak-ng/espeak is installed.",
        ),
    ]


def estimate_duration_sec(text: str, speed: float = 1.0) -> float:
    words = len(text.split())
    if words == 0:
        return 0.0
    base_wps = 2.5 * max(0.5, min(2.0, speed))
    return round(max(1.0, words / base_wps), 2)


def _resolve_engine(requested_engine: str, voice_id: str) -> str:
    if requested_engine != "auto":
        return requested_engine
    if voice_id.startswith(("af_", "am_", "bf_", "bm_")) and _kokoro_installed():
        return "kokoro"
    if voice_id.startswith("piper_") and _piper_binary():
        return "piper"
    if _kokoro_installed():
        return "kokoro"
    if _piper_binary():
        return "piper"
    if _windows_sapi_available():
        return "windows_sapi"
    if _espeak_binary():
        return "espeak"
    raise NarrationError(
        "No local TTS engine is installed. Install Kokoro (`pip install kokoro soundfile`), "
        "Piper CLI, or run on Windows 10/11 (built-in SAPI) / install `espeak-ng`."
    )


def _synthesize_kokoro(text: str, voice_id: str, out_wav: Path) -> None:
    try:
        import numpy as np  # type: ignore[import-not-found]
        import soundfile as sf  # type: ignore[import-not-found]
        from kokoro import KPipeline  # type: ignore[import-not-found]
    except ImportError as exc:
        raise NarrationError(
            "Kokoro TTS is not installed. Run `pip install kokoro soundfile` to enable it."
        ) from exc

    lang_code = "b" if voice_id.startswith(("bf_", "bm_")) else "a"
    pipeline = KPipeline(lang_code=lang_code)
    chunks = []
    for _gs, _ps, audio in pipeline(text, voice=voice_id):
        if audio is not None and len(audio) > 0:
            chunks.append(audio)
    if not chunks:
        raise NarrationError("Kokoro TTS produced no audio samples.")
    merged = np.concatenate(chunks)
    sf.write(str(out_wav), merged, 24000)


def _synthesize_piper(text: str, voice_id: str, out_wav: Path) -> None:
    piper_bin = _piper_binary()
    if not piper_bin:
        raise NarrationError("Piper CLI was not found on PATH.")
    cmd = [piper_bin, "--output_file", str(out_wav)]
    if Path(voice_id).is_file():
        cmd.extend(["--model", voice_id])
    proc = subprocess.run(
        cmd,
        input=text,
        text=True,
        capture_output=True,
        timeout=120,
        check=False,
    )
    if proc.returncode != 0:
        raise NarrationError(f"Piper synthesis failed: {proc.stderr.strip() or proc.stdout.strip()}")


def _synthesize_windows_sapi(text: str, voice_id: str, out_wav: Path) -> None:
    if not _windows_sapi_available():
        raise NarrationError("Windows SAPI is only available on Windows.")
    escaped_text = text.replace("'", "''")
    escaped_path = str(out_wav).replace("'", "''")
    voice_select = ""
    if voice_id and not voice_id.startswith(("windows_sapi", "af_", "am_", "bf_", "bm_", "piper_")):
        safe_voice = voice_id.replace("'", "''")
        voice_select = f"try {{ $s.SelectVoice('{safe_voice}') }} catch {{}}; "
    ps_script = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        f"{voice_select}"
        f"$s.SetOutputToWaveFile('{escaped_path}'); "
        f"$s.Speak('{escaped_text}'); "
        "$s.Dispose();"
    )
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-Command", ps_script],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    if proc.returncode != 0:
        raise NarrationError(f"Windows SAPI synthesis failed: {proc.stderr.strip()}")


def _synthesize_espeak(text: str, voice_id: str, out_wav: Path) -> None:
    bin_path = _espeak_binary()
    if not bin_path:
        raise NarrationError("espeak-ng / espeak was not found on PATH.")
    voice = "en" if voice_id in ("espeak_en", "af_heart", "am_michael") else voice_id
    proc = subprocess.run(
        [bin_path, "-v", voice, "-w", str(out_wav), text],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if proc.returncode != 0:
        raise NarrationError(f"eSpeak synthesis failed: {proc.stderr.strip()}")


def _synthesize_clip(text: str, voice_id: str, engine: str, out_wav: Path) -> None:
    if engine == "kokoro":
        _synthesize_kokoro(text, voice_id, out_wav)
    elif engine == "piper":
        _synthesize_piper(text, voice_id, out_wav)
    elif engine == "windows_sapi":
        _synthesize_windows_sapi(text, voice_id, out_wav)
    elif engine == "espeak":
        _synthesize_espeak(text, voice_id, out_wav)
    else:
        raise NarrationError(f"Unsupported TTS engine: {engine}")


def _apply_speed_volume(raw_wav: Path, out_wav: Path, speed: float, volume: float) -> None:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        shutil.copyfile(raw_wav, out_wav)
        return

    filters = [f"atempo={speed:.3f}", f"volume={volume:.3f}"]
    proc = subprocess.run(
        [
            ffmpeg,
            "-y",
            "-i",
            str(raw_wav),
            "-af",
            ",".join(filters),
            "-ar",
            "44100",
            "-ac",
            "1",
            "-c:a",
            "pcm_s16le",
            str(out_wav),
        ],
        capture_output=True,
        text=True,
        timeout=90,
        check=False,
    )
    if proc.returncode != 0:
        raise NarrationError(f"FFmpeg audio normalization failed: {proc.stderr.strip()[-300:]}")


def validate_wav(wav_path: Path) -> tuple[float, int]:
    if not wav_path.is_file():
        raise NarrationError(f"Expected audio file is missing: {wav_path}")
    size = wav_path.stat().st_size
    if size < 44:
        raise NarrationError(f"Audio file is empty or corrupted ({size} bytes): {wav_path}")
    try:
        with wave.open(str(wav_path), "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate()
            if frames <= 0 or rate <= 0:
                raise NarrationError(f"Audio file has zero duration: {wav_path}")
            duration = round(frames / float(rate), 3)
            return duration, size
    except wave.Error as exc:
        raise NarrationError(f"Invalid WAV audio file ({wav_path}): {exc}") from exc


def _create_silence_wav(path: Path, duration_sec: float = 0.35, sample_rate: int = 44100) -> None:
    n_frames = int(sample_rate * duration_sec)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b"\x00\x00" * n_frames)


def _concat_wav_files(clips: list[Path], out_wav: Path, pause_wav: Path) -> None:
    with wave.open(str(clips[0]), "rb") as first:
        params = first.getparams()

    with wave.open(str(out_wav), "wb") as out:
        out.setparams(params)
        for idx, clip in enumerate(clips):
            with wave.open(str(clip), "rb") as src:
                out.writeframes(src.readframes(src.getnframes()))
            if idx < len(clips) - 1 and pause_wav.is_file():
                with wave.open(str(pause_wav), "rb") as p:
                    if p.getframerate() == params.framerate and p.getnchannels() == params.nchannels:
                        out.writeframes(p.readframes(p.getnframes()))


def generate_narration(project_id: str, req: NarrationRequest) -> NarrationResponse:
    project = project_manager.get_project(project_id)
    if not project:
        raise ValueError(f"Project not found: {project_id}")

    # Enforce Phase 3 script approval gate
    approved_script = script_review.require_approved_script(project_id)
    engine = _resolve_engine(req.engine, req.voice_id)

    audio_dir = Path(project.workspace_path) / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)

    clip_paths: list[Path] = []
    scene_clips: list[SceneAudioClip] = []

    for idx, section in enumerate(approved_script.sections, start=1):
        text = section.narration.strip()
        if not text:
            continue
        raw_path = audio_dir / f"_raw_scene_{idx:02d}.wav"
        norm_path = audio_dir / f"scene_{idx:02d}.wav"
        _synthesize_clip(text, req.voice_id, engine, raw_path)
        _apply_speed_volume(raw_path, norm_path, req.speed, req.volume)
        raw_path.unlink(missing_ok=True)
        dur, _ = validate_wav(norm_path)
        clip_paths.append(norm_path)
        scene_clips.append(
            SceneAudioClip(
                scene_index=idx,
                section_name=section.heading,
                audio_path=str(norm_path),
                duration_sec=dur,
            )
        )

    if not clip_paths:
        raise NarrationError("Approved script had no spoken narration text to synthesize.")

    pause_path = audio_dir / "_pause.wav"
    _create_silence_wav(pause_path, duration_sec=0.35)
    final_wav = audio_dir / "narration.wav"
    _concat_wav_files(clip_paths, final_wav, pause_path)
    pause_path.unlink(missing_ok=True)

    total_duration, file_size = validate_wav(final_wav)
    now = _utc_now()

    with get_connection() as conn:
        existing = conn.execute(
            "SELECT id FROM narration_settings WHERE project_id = ?", (project_id,)
        ).fetchone()
        if existing:
            conn.execute(
                """
                UPDATE narration_settings
                SET voice_id = ?, engine = ?, speed = ?, volume = ?,
                    audio_path = ?, duration_sec = ?, updated_at = ?
                WHERE project_id = ?
                """,
                (
                    req.voice_id,
                    engine,
                    req.speed,
                    req.volume,
                    str(final_wav),
                    total_duration,
                    now,
                    project_id,
                ),
            )
        else:
            conn.execute(
                """
                INSERT INTO narration_settings (
                    id, project_id, voice_id, engine, speed, volume,
                    audio_path, duration_sec, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    f"nar_{uuid.uuid4().hex[:10]}",
                    project_id,
                    req.voice_id,
                    engine,
                    req.speed,
                    req.volume,
                    str(final_wav),
                    total_duration,
                    now,
                ),
            )

        # Sync real measured clip durations back into scenes table
        for clip in scene_clips:
            conn.execute(
                "UPDATE scenes SET duration_sec = ? WHERE project_id = ? AND scene_index = ?",
                (clip.duration_sec, project_id, clip.scene_index),
            )
        conn.execute(
            "UPDATE projects SET updated_at = ? WHERE id = ?",
            (now, project_id),
        )

    manifest = {
        "clips": [c.model_dump() for c in scene_clips],
        "duration_sec": total_duration,
        "engine_used": engine,
        "voice_id": req.voice_id,
        "updated_at": now,
    }
    (audio_dir / "narration_manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )

    return NarrationResponse(
        project_id=project_id,
        voice_id=req.voice_id,
        engine_used=engine,
        speed=req.speed,
        volume=req.volume,
        audio_path=str(final_wav),
        audio_url=f"/api/projects/{project_id}/narration/audio?t={int(datetime.now().timestamp())}",
        duration_sec=total_duration,
        file_size_bytes=file_size,
        clips=scene_clips,
        updated_at=now,
    )


def get_narration(project_id: str) -> NarrationResponse | None:
    project = project_manager.get_project(project_id)
    if not project:
        return None
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM narration_settings WHERE project_id = ?", (project_id,)
        ).fetchone()
    if not row or not row["audio_path"]:
        return None

    audio_path = Path(row["audio_path"])
    if not audio_path.is_file():
        return None

    clips: list[SceneAudioClip] = []
    manifest_path = audio_path.parent / "narration_manifest.json"
    if manifest_path.is_file():
        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
            clips = [SceneAudioClip.model_validate(c) for c in data.get("clips", [])]
        except Exception:
            clips = []

    return NarrationResponse(
        project_id=project_id,
        voice_id=row["voice_id"],
        engine_used=row["engine"],
        speed=float(row["speed"]),
        volume=float(row["volume"]),
        audio_path=str(audio_path),
        audio_url=f"/api/projects/{project_id}/narration/audio",
        duration_sec=float(row["duration_sec"] or 0.0),
        file_size_bytes=audio_path.stat().st_size,
        clips=clips,
        updated_at=row["updated_at"],
    )
