"""FFmpeg video orchestration, transitions, caption burn-in, audio mixing, and ffprobe validation."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import shutil
import subprocess
import uuid

from app.database import get_connection
from app.models import RenderRequest, RenderResponse, VideoValidationInfo
from app.modules import caption_engine, narration_engine, project_manager, script_review, visual_engine

logger = logging.getLogger(__name__)


class VideoRenderError(RuntimeError):
    """Raised when FFmpeg rendering or post-render validation fails."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _escape_ffmpeg_filter_path(path: Path) -> str:
    # Escape backslashes and colons for FFmpeg subtitles/ass filter (cross-platform Windows & Linux)
    s = str(path.resolve()).replace("\\", "/")
    s = s.replace(":", "\\:")
    s = s.replace("'", "\\'")
    return s


def validate_video(video_path: Path) -> VideoValidationInfo:
    if not video_path.is_file():
        raise VideoRenderError(f"Rendered video file is missing: {video_path}")
    size = video_path.stat().st_size
    if size < 1024:
        raise VideoRenderError(f"Rendered video file is too small/corrupted ({size} bytes).")

    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        raise VideoRenderError("ffprobe is not installed on PATH; cannot validate rendered video.")

    proc = subprocess.run(
        [
            ffprobe,
            "-v",
            "error",
            "-show_streams",
            "-show_format",
            "-of",
            "json",
            str(video_path),
        ],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if proc.returncode != 0:
        raise VideoRenderError(f"ffprobe validation failed: {proc.stderr.strip()}")

    data = json.loads(proc.stdout)
    streams = data.get("streams", [])
    fmt = data.get("format", {})

    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    width = int(v_stream.get("width", 0)) if v_stream else 0
    height = int(v_stream.get("height", 0)) if v_stream else 0
    duration = round(float(fmt.get("duration") or 0.0), 3)

    if not v_stream or not a_stream or width <= 0 or height <= 0 or duration <= 0:
        raise VideoRenderError(
            f"Video validation failed (video={bool(v_stream)}, audio={bool(a_stream)}, "
            f"resolution={width}x{height}, duration={duration}s)."
        )

    aspect = "9:16" if height > width else "16:9"
    return VideoValidationInfo(
        valid=True,
        width=width,
        height=height,
        aspect_ratio=aspect,
        duration_sec=duration,
        has_video=True,
        has_audio=True,
        file_size_bytes=size,
    )


def _render_scene_segment(
    ffmpeg: str,
    image_path: Path,
    out_mp4: Path,
    *,
    width: int,
    height: int,
    fps: int,
    duration_sec: float,
    fade_duration: float = 0.25,
) -> None:
    fade_out_start = max(0.0, duration_sec - fade_duration)
    vf = (
        f"scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},"
        f"setsar=1,"
        f"fade=t=in:st=0:d={fade_duration:.2f},"
        f"fade=t=out:st={fade_out_start:.2f}:d={fade_duration:.2f}"
    )
    proc = subprocess.run(
        [
            ffmpeg,
            "-y",
            "-loop",
            "1",
            "-i",
            str(image_path),
            "-t",
            f"{duration_sec:.3f}",
            "-vf",
            vf,
            "-r",
            str(fps),
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-pix_fmt",
            "yuv420p",
            "-threads",
            "2",
            "-an",
            str(out_mp4),
        ],
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    if proc.returncode != 0:
        raise VideoRenderError(f"FFmpeg scene render failed: {proc.stderr.strip()[-400:]}")


def render_project_video(project_id: str, req: RenderRequest) -> RenderResponse:
    project = project_manager.get_project(project_id)
    if not project:
        raise ValueError(f"Project not found: {project_id}")

    # Enforce script approval gate
    script_review.require_approved_script(project_id)

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise VideoRenderError("FFmpeg is not installed on PATH.")

    narration = narration_engine.get_narration(project_id)
    if not narration or not Path(narration.audio_path).is_file():
        raise ValueError("Generate narration audio before rendering the video.")

    visuals = visual_engine.list_project_visuals(project_id).assets
    visual_by_scene = {v.scene_id: Path(v.local_path) for v in visuals if v.scene_id}

    with get_connection() as conn:
        scene_rows = conn.execute(
            "SELECT * FROM scenes WHERE project_id = ? ORDER BY scene_index ASC",
            (project_id,),
        ).fetchall()
    scenes = [dict(r) for r in scene_rows]
    if not scenes:
        raise ValueError("Project has no scenes to render.")

    missing_visuals = [
        s["scene_index"]
        for s in scenes
        if s["id"] not in visual_by_scene or not visual_by_scene[s["id"]].is_file()
    ]
    if missing_visuals:
        raise ValueError(
            f"Missing visual assets for scene(s): {', '.join(map(str, missing_visuals))}. "
            "Source visuals in the Visuals tab first."
        )

    is_shorts = project.format == "shorts"
    if req.preview_mode:
        width, height = (540, 960) if is_shorts else (960, 540)
    else:
        width, height = (1080, 1920) if is_shorts else (1920, 1080)
    resolution_str = f"{width}x{height}"
    aspect_ratio = "9:16" if is_shorts else "16:9"

    workspace = Path(project.workspace_path)
    renders_dir = workspace / "renders"
    captions_dir = workspace / "captions"
    tmp_dir = renders_dir / "_tmp"
    renders_dir.mkdir(parents=True, exist_ok=True)
    tmp_dir.mkdir(parents=True, exist_ok=True)

    with get_connection() as conn:
        conn.execute(
            "UPDATE projects SET status = 'producing', updated_at = ? WHERE id = ?",
            (_utc_now(), project_id),
        )

    pause_sec = 0.35
    try:
        srt_path, ass_path = caption_engine.generate_captions(
            captions_dir=captions_dir,
            scenes=scenes,
            is_shorts=is_shorts,
            width=width,
            height=height,
            style=req.caption_style,
            pause_between_scenes_sec=pause_sec,
        )

        # Render individual scene clips synchronized to measured scene durations
        segment_paths: list[Path] = []
        for idx, scene in enumerate(scenes):
            dur = max(0.5, float(scene.get("duration_sec") or 3.0))
            if idx < len(scenes) - 1:
                dur += pause_sec
            seg_path = tmp_dir / f"seg_{idx + 1:02d}.mp4"
            _render_scene_segment(
                ffmpeg,
                visual_by_scene[scene["id"]],
                seg_path,
                width=width,
                height=height,
                fps=req.fps,
                duration_sec=dur,
            )
            segment_paths.append(seg_path)

        concat_list = tmp_dir / "concat.txt"
        concat_list.write_text(
            "\n".join(f"file '{p.resolve().as_posix()}'" for p in segment_paths) + "\n",
            encoding="utf-8",
        )
        concat_video = tmp_dir / "video_track.mp4"
        concat_proc = subprocess.run(
            [
                ffmpeg,
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(concat_list),
                "-c",
                "copy",
                str(concat_video),
            ],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        if concat_proc.returncode != 0:
            raise VideoRenderError(f"FFmpeg concat failed: {concat_proc.stderr.strip()[-400:]}")

        out_name = "preview.mp4" if req.preview_mode else "video.mp4"
        final_mp4 = renders_dir / out_name

        # Build final assembly command (optional caption burn-in + optional background music mix)
        cmd = [ffmpeg, "-y", "-i", str(concat_video), "-i", narration.audio_path]
        has_music = bool(req.bg_music_path.strip() and Path(req.bg_music_path.strip()).is_file())
        if has_music:
            cmd.extend(["-stream_loop", "-1", "-i", req.bg_music_path.strip()])

        filter_complex_parts: list[str] = []
        if req.caption_style != "none":
            escaped_ass = _escape_ffmpeg_filter_path(ass_path)
            filter_complex_parts.append(f"[0:v]ass='{escaped_ass}'[vout]")
            video_map = "[vout]"
        else:
            video_map = "0:v"

        if has_music:
            filter_complex_parts.append(
                f"[2:a]volume={req.bg_music_volume:.2f}[bg];"
                f"[1:a][bg]amix=inputs=2:duration=first:dropout_transition=2[aout]"
            )
            audio_map = "[aout]"
        else:
            audio_map = "1:a"

        if filter_complex_parts:
            cmd.extend(["-filter_complex", ";".join(filter_complex_parts)])

        cmd.extend(
            [
                "-map",
                video_map,
                "-map",
                audio_map,
                "-c:v",
                "libx264",
                "-preset",
                "veryfast" if req.preview_mode else "fast",
                "-crf",
                "26" if req.preview_mode else "21",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "160k",
                "-shortest",
                "-movflags",
                "+faststart",
                "-threads",
                "2",
                str(final_mp4),
            ]
        )

        final_proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=300,
            check=False,
        )
        if final_proc.returncode != 0:
            raise VideoRenderError(f"FFmpeg final render failed: {final_proc.stderr.strip()[-500:]}")

        validation = validate_video(final_mp4)
        now = _utc_now()

        with get_connection() as conn:
            existing = conn.execute(
                "SELECT id FROM render_settings WHERE project_id = ?", (project_id,)
            ).fetchone()
            status_label = "preview_ready" if req.preview_mode else "completed"
            if existing:
                conn.execute(
                    """
                    UPDATE render_settings
                    SET resolution = ?, fps = ?, aspect_ratio = ?, caption_style = ?,
                        bg_music_path = ?, bg_music_volume = ?, output_path = ?,
                        status = ?, updated_at = ?
                    WHERE project_id = ?
                    """,
                    (
                        resolution_str,
                        req.fps,
                        aspect_ratio,
                        req.caption_style,
                        req.bg_music_path.strip(),
                        req.bg_music_volume,
                        str(final_mp4),
                        status_label,
                        now,
                        project_id,
                    ),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO render_settings (
                        id, project_id, resolution, fps, aspect_ratio, caption_style,
                        bg_music_path, bg_music_volume, output_path, status, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        f"ren_{uuid.uuid4().hex[:10]}",
                        project_id,
                        resolution_str,
                        req.fps,
                        aspect_ratio,
                        req.caption_style,
                        req.bg_music_path.strip(),
                        req.bg_music_volume,
                        str(final_mp4),
                        status_label,
                        now,
                    ),
                )
            next_project_status = "script_approved" if req.preview_mode else "completed"
            conn.execute(
                "UPDATE projects SET status = ?, updated_at = ? WHERE id = ?",
                (next_project_status, now, project_id),
            )

        return RenderResponse(
            project_id=project_id,
            status=status_label,
            preview_mode=req.preview_mode,
            resolution=resolution_str,
            aspect_ratio=aspect_ratio,
            fps=req.fps,
            caption_style=req.caption_style,
            output_path=str(final_mp4),
            video_url=f"/api/projects/{project_id}/video/stream?t={int(datetime.now().timestamp())}",
            srt_path=str(srt_path),
            ass_path=str(ass_path),
            validation=validation,
            updated_at=now,
        )
    except Exception:
        with get_connection() as conn:
            conn.execute(
                "UPDATE projects SET status = 'script_approved', updated_at = ? WHERE id = ?",
                (_utc_now(), project_id),
            )
        raise
    finally:
        # Safe temporary file cleanup
        shutil.rmtree(tmp_dir, ignore_errors=True)


def get_render_status(project_id: str) -> RenderResponse | None:
    project = project_manager.get_project(project_id)
    if not project:
        return None
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM render_settings WHERE project_id = ?", (project_id,)
        ).fetchone()
    if not row or not row["output_path"]:
        return None
    out_path = Path(row["output_path"])
    if not out_path.is_file():
        return None

    try:
        validation = validate_video(out_path)
    except VideoRenderError:
        return None

    captions_dir = Path(project.workspace_path) / "captions"
    return RenderResponse(
        project_id=project_id,
        status=row["status"],
        preview_mode=row["status"] == "preview_ready",
        resolution=row["resolution"],
        aspect_ratio=row["aspect_ratio"],
        fps=int(row["fps"]),
        caption_style=row["caption_style"],
        output_path=str(out_path),
        video_url=f"/api/projects/{project_id}/video/stream",
        srt_path=str(captions_dir / "subtitles.srt"),
        ass_path=str(captions_dir / "subtitles.ass"),
        validation=validation,
        updated_at=row["updated_at"],
    )
