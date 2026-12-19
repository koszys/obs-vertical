"""Command-line interface for obs-vertical."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from .ffmpeg_engine import convert_video
from .obs_templates import export_obs_bundle, install_obs_vertical
from .obs_watcher import OBSWatcher, SyncRecorder
from .presets import DEFAULT_PRESETS, Preset

VIDEO_EXTS = {".mp4", ".mkv", ".mov", ".flv", ".avi", ".webm"}


def _load_preset(preset_arg: str, layout: str | None) -> Preset:
    p = Path(preset_arg)
    if p.exists():
        preset = Preset.load(p)
    elif preset_arg in DEFAULT_PRESETS:
        preset = DEFAULT_PRESETS[preset_arg]
    else:
        preset = Preset(name=preset_arg)
    if layout in ("split_screen", "blurred_bg"):
        preset.layout = layout  # type: ignore[assignment]
    return preset


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="obs-vertical",
        description="Format OBS Studio recordings & streams to 9:16 vertical for TikTok.",
    )
    sub = parser.add_subparsers(dest="command")

    # convert
    p_conv = sub.add_parser("convert", help="Convert a single 16:9 video to 9:16 MP4.")
    p_conv.add_argument("input", type=Path, help="Input video file.")
    p_conv.add_argument("-o", "--out", type=Path, help="Output MP4 path.")
    p_conv.add_argument("--preset", default="default", help="Preset name or JSON path.")
    p_conv.add_argument("--layout", choices=["split_screen", "blurred_bg"])

    # batch
    p_batch = sub.add_parser("batch", help="Convert all videos in a folder to 9:16 MP4.")
    p_batch.add_argument("folder", type=Path, help="Folder containing OBS recordings.")
    p_batch.add_argument("-o", "--out", type=Path, default=Path("TikTok_Ready"))
    p_batch.add_argument("--preset", default="default", help="Preset name or JSON path.")
    p_batch.add_argument("--layout", choices=["split_screen", "blurred_bg"])

    # generate-obs
    p_obs = sub.add_parser(
        "generate-obs", help="Generate standalone 1080x1920 OBS profile & scene collection."
    )
    p_obs.add_argument("-o", "--out", type=Path, default=Path("obs_vertical_bundle"))
    p_obs.add_argument("--preset", default="default")

    # install-obs
    p_inst = sub.add_parser(
        "install-obs",
        help="Auto-install TikTok_Vertical profile & scenes directly into OBS AppData.",
    )
    p_inst.add_argument("--preset", default="default")
    p_inst.add_argument("--vertical-port", type=int, default=4456)

    # sync-record
    p_sync = sub.add_parser(
        "sync-record",
        help="Start or stop recording on both horizontal (4455) and vertical (4456) OBS.",
    )
    p_sync.add_argument("action", choices=["start", "stop"])
    p_sync.add_argument("--host", default="localhost")
    p_sync.add_argument("--horizontal-port", type=int, default=4455)
    p_sync.add_argument("--vertical-port", type=int, default=4456)
    p_sync.add_argument("--password", default="")

    # watch
    p_watch = sub.add_parser("watch", help="Watch OBS WebSocket and auto-convert clips.")
    p_watch.add_argument("--host", default="localhost")
    p_watch.add_argument("--port", type=int, default=4455)
    p_watch.add_argument("--password", default="")
    p_watch.add_argument("-o", "--out", type=Path, default=Path("TikTok_Ready"))
    p_watch.add_argument("--preset", default="default")
    p_watch.add_argument("--layout", choices=["split_screen", "blurred_bg"])

    # gui
    sub.add_parser("gui", help="Launch the desktop GUI (default when no args given).")

    args = parser.parse_args(argv)

    if args.command in (None, "gui"):
        from .gui import launch_gui

        launch_gui()
        return 0

    if args.command == "convert":
        preset = _load_preset(args.preset, args.layout)
        out = args.out or args.input.with_name(f"{args.input.stem}_vertical.mp4")

        def _prog(pct: float, msg: str) -> None:
            print(f"\r[{pct:5.1f}%] {msg}", end="", flush=True)

        convert_video(args.input, out, preset, progress_cb=_prog)
        print(f"\nSaved: {out}")
        return 0

    if args.command == "batch":
        preset = _load_preset(args.preset, args.layout)
        files = [f for f in sorted(args.folder.iterdir()) if f.suffix.lower() in VIDEO_EXTS]
        if not files:
            print(f"No video files found in {args.folder}")
            return 1
        for i, src in enumerate(files, 1):
            dest = args.out / f"{src.stem}_vertical.mp4"
            print(f"[{i}/{len(files)}] Converting {src.name}...")
            convert_video(src, dest, preset)
        print(f"All {len(files)} video(s) saved to {args.out}")
        return 0

    if args.command == "generate-obs":
        preset = _load_preset(args.preset, None)
        bundle = export_obs_bundle(args.out, preset)
        print("Generated OBS vertical bundle:")
        for key, path in bundle.items():
            print(f"  {key}: {path}")
        return 0

    if args.command == "install-obs":
        preset = _load_preset(args.preset, None)
        installed = install_obs_vertical(preset, vertical_ws_port=args.vertical_port)
        print("Installed TikTok_Vertical directly into OBS Studio:")
        for key, path in installed.items():
            print(f"  {key}: {path}")
        return 0

    if args.command == "sync-record":
        sync = SyncRecorder(
            host=args.host,
            horizontal_port=args.horizontal_port,
            vertical_port=args.vertical_port,
            password=args.password,
        )
        if args.action == "start":
            sync.start_recording_both()
        else:
            sync.stop_recording_both()
        return 0

    if args.command == "watch":
        preset = _load_preset(args.preset, args.layout)
        watcher = OBSWatcher(
            host=args.host,
            port=args.port,
            password=args.password,
            output_dir=args.out,
            preset=preset,
        )
        watcher.start()
        try:
            while True:
                time.sleep(0.5)
        except KeyboardInterrupt:
            watcher.stop()
        return 0

    return 0


if __name__ == "__main__":
    sys.exit(main())
