"""Generate standalone 1080x1920 OBS Studio profile and scene collection files.

No third-party OBS plugins (like Aitum Vertical) are required. Users can run
a second lightweight OBS instance (`obs64.exe --multi`) using the generated
profile and scene collection for simultaneous horizontal + vertical streaming.
"""

from __future__ import annotations

import json
import os
import uuid
from pathlib import Path

from .presets import Preset


def _obs_uuid() -> str:
    return str(uuid.uuid4())


def generate_basic_ini(preset: Preset, rec_path: Path | None = None) -> str:
    """Generate an OBS profile basic.ini configured for 1080x1920 TikTok LIVE."""
    out = preset.output
    file_path_line = f"FilePath={str(rec_path).replace(chr(92), '/')}\n" if rec_path else ""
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
{file_path_line}VBitrate=4500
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
        'start "" /d "C:\\Program Files\\obs-studio\\bin\\64bit" "obs64.exe" '
        '--multi --safe-mode --profile "TikTok_Vertical" --collection "TikTok_Vertical"\r\n',
        encoding="utf-8",
    )

    return {
        "basic_ini": ini_path,
        "scene_collection": scene_path,
        "launcher": launcher_path,
    }


def get_obs_appdata_dir() -> Path:
    """Return the default Windows OBS Studio AppData directory."""
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / "obs-studio"
    return Path.home() / "AppData" / "Roaming" / "obs-studio"


def install_obs_vertical(
    preset: Preset,
    obs_config_dir: Path | None = None,
    vertical_ws_port: int = 4456,
    launcher_dir: Path | None = None,
    rec_path: Path | None = None,
) -> dict[str, Path]:
    """Auto-install TikTok_Vertical profile & scene collection directly into OBS."""
    base = obs_config_dir or get_obs_appdata_dir()
    profile_dir = base / "basic" / "profiles" / "TikTok_Vertical"
    scenes_dir = base / "basic" / "scenes"
    profile_dir.mkdir(parents=True, exist_ok=True)
    scenes_dir.mkdir(parents=True, exist_ok=True)

    ini_path = profile_dir / "basic.ini"
    ini_path.write_text(generate_basic_ini(preset, rec_path=rec_path), encoding="utf-8")

    scene_path = scenes_dir / "TikTok_Vertical.json"
    scene_path.write_text(
        json.dumps(generate_scene_collection(preset), indent=2),
        encoding="utf-8",
    )

    # Pre-enable obs-websocket on the vertical port so Record Vertical works immediately
    ws_cfg_dir = base / "plugin_config" / "obs-websocket"
    ws_cfg_dir.mkdir(parents=True, exist_ok=True)
    ws_cfg_path = ws_cfg_dir / "config.json"
    if not ws_cfg_path.exists():
        ws_cfg_path.write_text(
            json.dumps(
                {
                    "alerts_enabled": False,
                    "auth_required": False,
                    "first_load": False,
                    "server_enabled": True,
                    "server_password": "",
                    "server_port": vertical_ws_port,
                },
                indent=2,
            ),
            encoding="utf-8",
        )

    out_launcher_dir = launcher_dir or Path.cwd()
    out_launcher_dir.mkdir(parents=True, exist_ok=True)
    launcher_path = out_launcher_dir / "launch_vertical_obs.bat"
    launcher_path.write_text(
        "@echo off\r\n"
        "echo Launching vertical OBS Studio instance (WebSocket port "
        f"{vertical_ws_port})...\r\n"
        'start "" /d "C:\\Program Files\\obs-studio\\bin\\64bit" "obs64.exe" '
        '--multi --disable-shutdown-check '
        '--profile "TikTok_Vertical" '
        '--collection "TikTok_Vertical" '
        f'--websocket_port {vertical_ws_port}\r\n',
        encoding="utf-8",
    )

    return {
        "profile_ini": ini_path,
        "scene_collection": scene_path,
        "launcher": launcher_path,
    }


def list_obs_scene_collections(obs_config_dir: Path | None = None) -> list[Path]:
    """List existing OBS Studio scene collection JSON files (excluding TikTok_Vertical)."""
    base = obs_config_dir or get_obs_appdata_dir()
    scenes_dir = base / "basic" / "scenes"
    if not scenes_dir.exists():
        return []
    return sorted(
        p for p in scenes_dir.glob("*.json") if p.stem != "TikTok_Vertical"
    )


def clone_scene_collection_to_vertical(
    source_json: Path,
    preset: Preset,
    obs_config_dir: Path | None = None,
) -> Path:
    """Copy a user's main OBS scene collection into TikTok_Vertical.json.

    Preserves all sources and scenes while renaming the collection to
    `TikTok_Vertical` so the vertical OBS instance opens with the user's
    existing scenes/sources ready to arrange for 1080x1920.
    """
    base = obs_config_dir or get_obs_appdata_dir()
    scenes_dir = base / "basic" / "scenes"
    scenes_dir.mkdir(parents=True, exist_ok=True)

    data = json.loads(source_json.read_text(encoding="utf-8"))
    data["name"] = "TikTok_Vertical"
    dest = scenes_dir / "TikTok_Vertical.json"
    dest.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return dest
