"""Layout presets and configuration serialization for obs-vertical."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal

LayoutMode = Literal["split_screen", "blurred_bg"]


@dataclass
class CropRegion:
    """Normalized or pixel crop region inside a source frame.

    Coordinates are stored as fractions in [0.0, 1.0] so presets work across
    1080p, 1440p, and 4K OBS recordings without manual resizing.
    """

    x: float = 0.0
    y: float = 0.0
    w: float = 1.0
    h: float = 1.0

    def clamp(self) -> "CropRegion":
        """Clamp region values to valid normalized bounds."""
        w = max(0.05, min(1.0, float(self.w)))
        h = max(0.05, min(1.0, float(self.h)))
        x = max(0.0, min(1.0 - w, float(self.x)))
        y = max(0.0, min(1.0 - h, float(self.y)))
        return CropRegion(x=x, y=y, w=w, h=h)

    def to_pixels(self, src_w: int, src_h: int) -> tuple[int, int, int, int]:
        """Convert normalized region to even pixel coordinates (x, y, w, h)."""
        r = self.clamp()
        px_w = max(2, int(round(r.w * src_w)) & ~1)
        px_h = max(2, int(round(r.h * src_h)) & ~1)
        px_x = max(0, min(src_w - px_w, int(round(r.x * src_w)) & ~1))
        px_y = max(0, min(src_h - px_h, int(round(r.y * src_h)) & ~1))
        return px_x, px_y, px_w, px_h


@dataclass
class OutputConfig:
    """Output video/audio encoding settings optimized for TikTok."""

    width: int = 1080
    height: int = 1920
    fps: int = 60
    codec: str = "auto"  # "auto", "h264_nvenc", "h264_amf", "h264_qsv", "libx264"
    crf: int = 20
    video_bitrate: str = "8000k"
    audio_bitrate: str = "160k"
    audio_rate: int = 48000


@dataclass
class Preset:
    """Complete vertical formatting preset."""

    name: str = "default"
    layout: LayoutMode = "split_screen"
    # Split-screen settings
    cam_crop: CropRegion = field(
        default_factory=lambda: CropRegion(x=0.72, y=0.68, w=0.26, h=0.30)
    )
    main_crop: CropRegion = field(
        default_factory=lambda: CropRegion(x=0.25, y=0.0, w=0.50, h=1.0)
    )
    cam_height_pct: float = 0.35  # Top 35% facecam, bottom 65% gameplay
    divider_height: int = 4
    divider_color: str = "0xFFFFFF"
    # Blurred-background settings
    blur_sigma: int = 20
    bg_brightness: float = -0.12
    fg_zoom: float = 1.0
    # Output settings
    output: OutputConfig = field(default_factory=OutputConfig)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Preset":
        cam = CropRegion(**data.get("cam_crop", {})).clamp()
        main = CropRegion(**data.get("main_crop", {})).clamp()
        out = OutputConfig(**data.get("output", {}))
        layout = data.get("layout", "split_screen")
        if layout not in ("split_screen", "blurred_bg"):
            layout = "split_screen"
        return cls(
            name=str(data.get("name", "default")),
            layout=layout,  # type: ignore[arg-type]
            cam_crop=cam,
            main_crop=main,
            cam_height_pct=max(0.15, min(0.65, float(data.get("cam_height_pct", 0.35)))),
            divider_height=max(0, min(20, int(data.get("divider_height", 4)))),
            divider_color=str(data.get("divider_color", "0xFFFFFF")),
            blur_sigma=max(2, min(60, int(data.get("blur_sigma", 20)))),
            bg_brightness=max(-0.5, min(0.2, float(data.get("bg_brightness", -0.12)))),
            fg_zoom=max(0.5, min(2.0, float(data.get("fg_zoom", 1.0)))),
            output=out,
        )

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "Preset":
        return cls.from_dict(json.loads(path.read_text(encoding="utf-8")))


DEFAULT_PRESETS: dict[str, Preset] = {
    "default": Preset(name="default", layout="split_screen"),
    "blurred": Preset(name="blurred", layout="blurred_bg"),
    "cam_top_left": Preset(
        name="cam_top_left",
        layout="split_screen",
        cam_crop=CropRegion(x=0.02, y=0.02, w=0.26, h=0.30),
        main_crop=CropRegion(x=0.25, y=0.0, w=0.50, h=1.0),
    ),
}
