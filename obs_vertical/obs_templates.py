"""Generate standalone 1080x1920 OBS Studio profile and scene collection files.

No third-party OBS plugins (like Aitum Vertical) are required. Users can run
a second lightweight OBS instance (`obs64.exe --multi`) using the generated
profile and scene collection for simultaneous horizontal + vertical streaming.
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path

from .presets import Preset


def _obs_uuid() -> str:
    return str(uuid.uuid4())


def generate_basic_ini(preset: Preset) -> str:
    """Generate an OBS profile basic.ini configured for 1080x1920 TikTok LIVE."""
    out = preset.output
    return f"""[General]
Name=TikTok_Vertical

[Video]
BaseCX={out.width}
BaseCY={out.height}
OutputCX={out.width}
OutputCY={out.height}
FPSType=0
FPSCommon={out.fps}
ScaleType=bicubic
ColorFormat=NV12
ColorSpace=709
ColorRange=Partial

[Output]
Mode=Simple
FilenameFormatting=%CCYY-%MM-%DD %hh-%mm-%ss-vertical

[SimpleOutput]
VBitrate=4500
ABitrate=160
StreamEncoder=nvenc
UseAdvanced=false
Preset=p4
RecQuality=Stream
RecFormat2=mkv

[Audio]
SampleRate={out.audio_rate}
ChannelSetup=Stereo
"""


def generate_scene_collection(preset: Preset, name: str = "TikTok_Vertical") -> dict:
    """Generate an importable OBS Studio Scene Collection JSON for 9:16 layouts."""
    out_w = preset.output.width
    out_h = preset.output.height
    top_h = int(round(out_h * preset.cam_height_pct))

    split_scene = {
        "name": "Vertical - Split Screen",
        "uuid": _obs_uuid(),
        "id": "scene",
        "versioned_id": "scene",
        "settings": {
            "id_counter": 3,
            "custom_size": False,
            "items": [
                {
                    "name": "Gameplay",
                    "id": 1,
                    "visible": True,
                    "pos": {"x": 0.0, "y": float(top_h)},
                    "scale": {"x": 1.0, "y": 1.0},
                    "rot": 0.0,
                    "bounds": {"x": float(out_w), "y": float(out_h - top_h)},
                    "bounds_type": 2,  # OBS_BOUNDS_SCALE_OUTER (cover)
                    "bounds_align": 0,
                    "align": 5,
                    "crop_left": 0,
                    "crop_top": 0,
                    "crop_right": 0,
                    "crop_bottom": 0,
                },
                {
                    "name": "Facecam",
                    "id": 2,
                    "visible": True,
                    "pos": {"x": 0.0, "y": 0.0},
                    "scale": {"x": 1.0, "y": 1.0},
                    "rot": 0.0,
                    "bounds": {"x": float(out_w), "y": float(top_h)},
                    "bounds_type": 2,
                    "bounds_align": 0,
                    "align": 5,
                    "crop_left": 0,
                    "crop_top": 0,
                    "crop_right": 0,
                    "crop_bottom": 0,
                },
            ],
        },
        "mixers": 0,
        "sync": 0,
        "flags": 0,
        "volume": 1.0,
        "balance": 0.5,
        "enabled": True,
        "muted": False,
        "monitoring_type": 0,
        "private_settings": {},
    }

    blurred_scene = {
        "name": "Vertical - Blurred BG",
        "uuid": _obs_uuid(),
        "id": "scene",
        "versioned_id": "scene",
        "settings": {
            "id_counter": 3,
            "custom_size": False,
            "items": [
                {
                    "name": "Gameplay_BG",
                    "id": 1,
                    "visible": True,
                    "pos": {"x": 0.0, "y": 0.0},
                    "scale": {"x": 1.0, "y": 1.0},
                    "rot": 0.0,
                    "bounds": {"x": float(out_w), "y": float(out_h)},
                    "bounds_type": 2,
                    "bounds_align": 0,
                    "align": 5,
                    "crop_left": 0,
                    "crop_top": 0,
                    "crop_right": 0,
                    "crop_bottom": 0,
                },
                {
                    "name": "Gameplay",
                    "id": 2,
                    "visible": True,
                    "pos": {"x": 0.0, "y": float((out_h - 608) // 2)},
                    "scale": {"x": 1.0, "y": 1.0},
                    "rot": 0.0,
                    "bounds": {"x": float(out_w), "y": 608.0},
                    "bounds_type": 1,  # OBS_BOUNDS_SCALE_INNER (fit)
                    "bounds_align": 0,
                    "align": 5,
                    "crop_left": 0,
                    "crop_top": 0,
                    "crop_right": 0,
                    "crop_bottom": 0,
                },
            ],
        },
        "mixers": 0,
        "sync": 0,
        "flags": 0,
        "volume": 1.0,
        "balance": 0.5,
        "enabled": True,
        "muted": False,
        "monitoring_type": 0,
        "private_settings": {},
    }

    return {
        "current_scene": "Vertical - Split Screen",
        "current_program_scene": "Vertical - Split Screen",
        "name": name,
        "scene_order": [
            {"name": "Vertical - Split Screen"},
            {"name": "Vertical - Blurred BG"},
        ],
        "sources": [split_scene, blurred_scene],
    }


def export_obs_bundle(output_dir: Path, preset: Preset) -> dict[str, Path]:
    """Write OBS vertical profile, scene collection JSON, and launcher script."""
    output_dir.mkdir(parents=True, exist_ok=True)

    ini_path = output_dir / "basic.ini"
    ini_path.write_text(generate_basic_ini(preset), encoding="utf-8")

    scene_path = output_dir / "TikTok_Vertical.json"
    scene_path.write_text(
        json.dumps(generate_scene_collection(preset), indent=2),
        encoding="utf-8",
    )

    launcher_path = output_dir / "launch_vertical_obs.bat"
    launcher_path.write_text(
        '@echo off\r\n'
        'echo Launching second OBS Studio instance for vertical TikTok LIVE...\r\n'
        'start "" "C:\\Program Files\\obs-studio\\bin\\64bit\\obs64.exe" '
        '--multi --profile "TikTok_Vertical" --collection "TikTok_Vertical"\r\n',
        encoding="utf-8",
    )

    return {
        "basic_ini": ini_path,
        "scene_collection": scene_path,
        "launcher": launcher_path,
    }
