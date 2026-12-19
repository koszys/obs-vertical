"""Unit tests for obs-vertical core modules."""

from __future__ import annotations

import json
from pathlib import Path

from obs_vertical.ffmpeg_engine import build_filter_complex
from obs_vertical.obs_templates import (
    export_obs_bundle,
    generate_basic_ini,
    generate_scene_collection,
    install_obs_vertical,
)
from obs_vertical.presets import CropRegion, Preset


def test_crop_region_clamp_and_pixels() -> None:
    r = CropRegion(x=0.9, y=0.9, w=0.5, h=0.5).clamp()
    assert 0.0 <= r.x <= 0.5
    assert 0.0 <= r.y <= 0.5
    px_x, px_y, px_w, px_h = r.to_pixels(1920, 1080)
    assert px_w % 2 == 0 and px_h % 2 == 0
    assert px_x + px_w <= 1920
    assert px_y + px_h <= 1080


def test_preset_roundtrip(tmp_path: Path) -> None:
    p = Preset(name="valorant", layout="blurred_bg", blur_sigma=24)
    path = tmp_path / "preset.json"
    p.save(path)
    loaded = Preset.load(path)
    assert loaded.name == "valorant"
    assert loaded.layout == "blurred_bg"
    assert loaded.blur_sigma == 24


def test_split_screen_filter_complex() -> None:
    p = Preset(layout="split_screen")
    filt = build_filter_complex(p, 1920, 1080)
    assert "vstack=inputs=2" in filt
    assert "drawbox=" in filt
    assert "[vout]" in filt


def test_blurred_bg_filter_complex() -> None:
    p = Preset(layout="blurred_bg", blur_sigma=18)
    filt = build_filter_complex(p, 1920, 1080)
    assert "gblur=sigma=18" in filt
    assert "overlay=" in filt
    assert "[vout]" in filt


def test_obs_bundle_export(tmp_path: Path) -> None:
    p = Preset()
    ini = generate_basic_ini(p)
    assert "BaseCX=1080" in ini
    assert "BaseCY=1920" in ini

    scene = generate_scene_collection(p)
    assert len(scene["sources"]) == 2
    names = {s["name"] for s in scene["sources"]}
    assert "Vertical - Split Screen" in names
    assert "Vertical - Blurred BG" in names

    bundle = export_obs_bundle(tmp_path / "out", p)
    assert bundle["basic_ini"].exists()
    assert bundle["scene_collection"].exists()
    assert bundle["launcher"].exists()
    data = json.loads(bundle["scene_collection"].read_text(encoding="utf-8"))
    assert data["name"] == "TikTok_Vertical"


def test_install_obs_vertical(tmp_path: Path) -> None:
    p = Preset()
    installed = install_obs_vertical(
        p,
        obs_config_dir=tmp_path / "obs-studio",
        vertical_ws_port=4456,
        launcher_dir=tmp_path / "bin",
    )
    assert installed["profile_ini"].exists()
    assert installed["scene_collection"].exists()
    assert installed["launcher"].exists()
    launcher_text = installed["launcher"].read_text(encoding="utf-8")
    assert "--websocket_port 4456" in launcher_text
    assert "--multi" in launcher_text
