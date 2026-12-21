"""Synchronized SRT and ASS caption generation with word-level karaoke highlighting."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from app.models import CaptionStyle


@dataclass
class TimedCue:
    index: int
    start_sec: float
    end_sec: float
    words: list[str]


def _format_srt_time(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    hours = ms_total // 3_600_000
    minutes = (ms_total % 3_600_000) // 60_000
    secs = (ms_total % 60_000) // 1000
    millis = ms_total % 1000
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def _format_ass_time(seconds: float) -> str:
    cs_total = max(0, int(round(seconds * 100)))
    hours = cs_total // 360_000
    minutes = (cs_total % 360_000) // 6_000
    secs = (cs_total % 6_000) // 100
    centis = cs_total % 100
    return f"{hours}:{minutes:02d}:{secs:02d}.{centis:02d}"


def _escape_ass(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")


def build_cues(
    scenes: Sequence[dict],
    *,
    is_shorts: bool,
    pause_between_scenes_sec: float = 0.35,
) -> list[TimedCue]:
    max_words_per_cue = 4 if is_shorts else 9
    cues: list[TimedCue] = []
    cursor = 0.0
    cue_idx = 1

    for scene_pos, scene in enumerate(scenes):
        duration = max(0.5, float(scene.get("duration_sec") or 3.0))
        text = str(scene.get("caption_text") or scene.get("narration_text") or "").strip()
        words = text.split()
        if not words:
            cursor += duration + (pause_between_scenes_sec if scene_pos < len(scenes) - 1 else 0.0)
            continue

        chunks = [words[i : i + max_words_per_cue] for i in range(0, len(words), max_words_per_cue)]
        total_chars = sum(max(1, sum(len(w) for w in ch)) for ch in chunks)
        chunk_cursor = cursor

        for ch_idx, chunk in enumerate(chunks):
            weight = max(1, sum(len(w) for w in chunk)) / float(total_chars)
            ch_dur = duration * weight
            end = chunk_cursor + ch_dur if ch_idx < len(chunks) - 1 else cursor + duration
            cues.append(
                TimedCue(
                    index=cue_idx,
                    start_sec=chunk_cursor,
                    end_sec=max(chunk_cursor + 0.15, end),
                    words=chunk,
                )
            )
            cue_idx += 1
            chunk_cursor = end

        cursor += duration
        if scene_pos < len(scenes) - 1:
            cursor += pause_between_scenes_sec

    return cues


def generate_captions(
    captions_dir: Path,
    scenes: Sequence[dict],
    *,
    is_shorts: bool,
    width: int,
    height: int,
    style: CaptionStyle = "bold_clean",
    pause_between_scenes_sec: float = 0.35,
) -> tuple[Path, Path]:
    captions_dir.mkdir(parents=True, exist_ok=True)
    cues = build_cues(
        scenes,
        is_shorts=is_shorts,
        pause_between_scenes_sec=pause_between_scenes_sec,
    )

    srt_path = captions_dir / "subtitles.srt"
    srt_lines: list[str] = []
    for cue in cues:
        srt_lines.append(str(cue.index))
        srt_lines.append(f"{_format_srt_time(cue.start_sec)} --> {_format_srt_time(cue.end_sec)}")
        srt_lines.append(" ".join(cue.words))
        srt_lines.append("")
    srt_path.write_text("\n".join(srt_lines), encoding="utf-8")

    # Configure ASS style for resolution and format
    if style == "shorts_bold":
        font_size = max(36, int(height * 0.042))
        alignment = 2  # bottom-center
        margin_v = int(height * 0.18)
        primary_color = "&H0000FFFF"  # yellow highlight (BGR)
        secondary_color = "&H00FFFFFF"  # white before highlight
        outline = 5
    elif style == "standard":
        font_size = max(24, int(height * 0.036))
        alignment = 2
        margin_v = int(height * 0.06)
        primary_color = "&H00FFFFFF"
        secondary_color = "&H00DCDCDC"
        outline = 3
    else:  # bold_clean
        font_size = max(30, int(height * 0.038))
        alignment = 2
        margin_v = int(height * 0.11 if is_shorts else height * 0.07)
        primary_color = "&H0093C5FD"  # soft blue highlight (BGR -> FDC593? use crisp yellow/white)
        primary_color = "&H0055E6FF"
        secondary_color = "&H00FFFFFF"
        outline = 4

    ass_header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,DejaVu Sans,{font_size},{primary_color},{secondary_color},&H00000000,&H64000000,1,0,0,0,100,100,0,0,1,{outline},2,{alignment},48,48,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    ass_events: list[str] = []
    for cue in cues:
        cue_cs = max(10, int(round((cue.end_sec - cue.start_sec) * 100)))
        word_cs = max(5, cue_cs // max(1, len(cue.words)))
        karaoke_parts = [f"{{\\k{word_cs}}}{_escape_ass(w)}" for w in cue.words]
        text_line = " ".join(karaoke_parts)
        ass_events.append(
            f"Dialogue: 0,{_format_ass_time(cue.start_sec)},{_format_ass_time(cue.end_sec)},Default,,0,0,0,,{text_line}"
        )

    ass_path = captions_dir / "subtitles.ass"
    ass_path.write_text(ass_header + "\n".join(ass_events) + "\n", encoding="utf-8")
    return srt_path, ass_path
