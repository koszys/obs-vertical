"""FFmpeg filtergraph builder and video conversion engine."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .presets import Preset

ProgressCallback = Callable[[float, str], None]


@dataclass
class MediaInfo:
    width: int
    height: int
    duration: float
    has_audio: bool


def find_binary(name: str, override: str | None = None) -> str:
    """Locate ffmpeg or ffprobe on PATH, WinGet Packages, or via override."""
    if override and Path(override).exists():
        return override
    found = shutil.which(name)
    if found:
        return found
    local_appdata = os.environ.get("LOCALAPPDATA")
    if local_appdata:
        winget_root = Path(local_appdata) / "Microsoft" / "WinGet" / "Packages"
        if winget_root.exists():
            exe = f"{name}.exe" if os.name == "nt" and not name.endswith(".exe") else name
            matches = list(winget_root.rglob(exe))
            if matches:
                return str(matches[0])
    raise FileNotFoundError(
        f"{name} was not found on PATH. Install FFmpeg on Windows with:\n"
        "  winget install Gyan.FFmpeg"
    )


def probe_media(input_path: Path, ffprobe_path: str | None = None) -> MediaInfo:
    """Inspect source video dimensions, duration, and audio presence."""
    ffprobe = find_binary("ffprobe", ffprobe_path)
    cmd = [
        ffprobe,
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(input_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    data = json.loads(res.stdout)

    width, height = 1920, 1080
    has_audio = False
    for stream in data.get("streams", []):
        if stream.get("codec_type") == "video" and width == 1920 and height == 1080:
            width = int(stream.get("width", 1920))
            height = int(stream.get("height", 1080))
        elif stream.get("codec_type") == "audio":
            has_audio = True

    duration = float(data.get("format", {}).get("duration", 0.0) or 0.0)
    return MediaInfo(width=width, height=height, duration=duration, has_audio=has_audio)


def detect_video_codec(ffmpeg_path: str | None = None) -> str:
    """Pick the fastest available H.264 encoder, falling back to libx264."""
    try:
        ffmpeg = find_binary("ffmpeg", ffmpeg_path)
        res = subprocess.run(
            [ffmpeg, "-hide_banner", "-encoders"],
            capture_output=True,
            text=True,
            check=False,
        )
        out = res.stdout
        for candidate in ("h264_nvenc", "h264_amf", "h264_qsv"):
            if candidate in out:
                return candidate
    except Exception:
        pass
    return "libx264"


def build_filter_complex(preset: Preset, src_w: int, src_h: int) -> str:
    """Build the FFmpeg -filter_complex string for the selected layout."""
    out_w = preset.output.width
    out_h = preset.output.height

    if preset.layout == "split_screen":
        top_h = int(round(out_h * preset.cam_height_pct)) & ~1
        bottom_h = out_h - top_h
        cam_x, cam_y, cam_w, cam_h = preset.cam_crop.to_pixels(src_w, src_h)
        main_x, main_y, main_w, main_h = preset.main_crop.to_pixels(src_w, src_h)

        parts = [
            f"[0:v]split=2[cam_in][main_in]",
            (
                f"[cam_in]crop={cam_w}:{cam_h}:{cam_x}:{cam_y},"
                f"scale={out_w}:{top_h}:force_original_aspect_ratio=increase,"
                f"crop={out_w}:{top_h},setsar=1[cam]"
            ),
            (
                f"[main_in]crop={main_w}:{main_h}:{main_x}:{main_y},"
                f"scale={out_w}:{bottom_h}:force_original_aspect_ratio=increase,"
                f"crop={out_w}:{bottom_h},setsar=1[main]"
            ),
            f"[cam][main]vstack=inputs=2[stacked]",
        ]
        if preset.divider_height > 0:
            dy = top_h - (preset.divider_height // 2)
            parts.append(
                f"[stacked]drawbox=x=0:y={dy}:w={out_w}:h={preset.divider_height}:"
                f"color={preset.divider_color}@0.9:t=fill[vout]"
            )
        else:
            parts.append("[stacked]null[vout]")
        return ";".join(parts)

    # blurred_bg mode
    sigma = preset.blur_sigma
    bright = preset.bg_brightness
    fg_w = int(round(out_w * preset.fg_zoom)) & ~1
    return (
        f"[0:v]split=2[bg_in][fg_in];"
        f"[bg_in]scale={out_w}:{out_h}:force_original_aspect_ratio=increase,"
        f"crop={out_w}:{out_h},gblur=sigma={sigma},"
        f"eq=brightness={bright},setsar=1[bg];"
        f"[fg_in]scale={fg_w}:-2,setsar=1[fg];"
        f"[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1[vout]"
    )


def build_ffmpeg_command(
    input_path: Path,
    output_path: Path,
    preset: Preset,
    media_info: MediaInfo,
    codec: str,
    ffmpeg_path: str | None = None,
) -> list[str]:
    """Assemble the complete FFmpeg command list."""
    ffmpeg = find_binary("ffmpeg", ffmpeg_path)
    filt = build_filter_complex(preset, media_info.width, media_info.height)
    out = preset.output

    cmd = [
        ffmpeg,
        "-y",
        "-i",
        str(input_path),
        "-filter_complex",
        filt,
        "-map",
        "[vout]",
    ]
    if media_info.has_audio:
        cmd.extend(["-map", "0:a:0?"])

    cmd.extend(["-r", str(out.fps), "-c:v", codec, "-pix_fmt", "yuv420p"])
    if codec == "libx264":
        cmd.extend(["-preset", "veryfast", "-crf", str(out.crf)])
    else:
        cmd.extend(["-b:v", out.video_bitrate, "-maxrate", out.video_bitrate, "-bufsize", "16000k"])

    if media_info.has_audio:
        cmd.extend(["-c:a", "aac", "-b:a", out.audio_bitrate, "-ar", str(out.audio_rate)])

    cmd.extend(["-movflags", "+faststart", str(output_path)])
    return cmd


_TIME_RE = re.compile(r"time=(\d+):(\d+):(\d+\.\d+)")


def convert_video(
    input_path: Path,
    output_path: Path,
    preset: Preset,
    ffmpeg_path: str | None = None,
    ffprobe_path: str | None = None,
    progress_cb: ProgressCallback | None = None,
) -> Path:
    """Convert a horizontal OBS recording into a 9:16 TikTok-ready MP4."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    info = probe_media(input_path, ffprobe_path)
    codec = preset.output.codec
    if codec == "auto":
        codec = detect_video_codec(ffmpeg_path)

    cmd = build_ffmpeg_command(input_path, output_path, preset, info, codec, ffmpeg_path)
    proc = subprocess.Popen(
        cmd,
        stderr=subprocess.PIPE,
        universal_newlines=True,
        encoding="utf-8",
        errors="replace",
    )

    assert proc.stderr is not None
    for line in proc.stderr:
        if progress_cb and info.duration > 0:
            match = _TIME_RE.search(line)
            if match:
                h, m, s = int(match.group(1)), int(match.group(2)), float(match.group(3))
                elapsed = h * 3600 + m * 60 + s
                pct = min(100.0, (elapsed / info.duration) * 100.0)
                progress_cb(pct, f"{elapsed:.1f}s / {info.duration:.1f}s")

    ret = proc.wait()
    if ret != 0:
        raise RuntimeError(f"FFmpeg exited with status {ret} while converting {input_path.name}")
    if progress_cb:
        progress_cb(100.0, "Done")
    return output_path


def render_preview_frame(
    input_path: Path,
    preview_path: Path,
    preset: Preset,
    timestamp: float = 2.0,
    ffmpeg_path: str | None = None,
    ffprobe_path: str | None = None,
) -> Path:
    """Render a single 9:16 JPEG preview frame quickly for crop tuning."""
    preview_path.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg = find_binary("ffmpeg", ffmpeg_path)
    info = probe_media(input_path, ffprobe_path)
    seek = min(timestamp, max(0.0, info.duration * 0.25))
    filt = build_filter_complex(preset, info.width, info.height)

    cmd = [
        ffmpeg,
        "-y",
        "-ss",
        f"{seek:.2f}",
        "-i",
        str(input_path),
        "-filter_complex",
        filt,
        "-map",
        "[vout]",
        "-frames:v",
        "1",
        "-q:v",
        "4",
        str(preview_path),
    ]
    subprocess.run(cmd, check=True, capture_output=True)
    return preview_path
