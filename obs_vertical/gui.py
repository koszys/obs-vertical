"""Organized dark-mode desktop control center for obs-vertical."""

from __future__ import annotations

import json
import shutil
import subprocess
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

from .ffmpeg_engine import convert_video, render_preview_frame
from .obs_templates import (
    clone_scene_collection_to_vertical,
    export_obs_bundle,
    install_obs_vertical,
    list_obs_scene_collections,
)
from .obs_watcher import OBSWatcher, SyncRecorder
from .presets import CropRegion, DEFAULT_PRESETS, Preset


def launch_gui() -> None:
    try:
        import customtkinter as ctk  # type: ignore[import-untyped]

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
        app = _ModernApp(ctk)
        app.root.mainloop()
    except ImportError:
        _FallbackApp().root.mainloop()


class _ModernApp:
    def __init__(self, ctk) -> None:
        self.ctk = ctk
        self.root = ctk.CTk()
        self.root.title("OBS Vertical Formatter — Control Center")
        self.root.geometry("760x640")
        self.root.minsize(700, 560)

        self.preset = Preset()
        self.watcher: OBSWatcher | None = None
        self.is_recording_vertical = False
        self.launcher_path = Path.cwd() / "launch_vertical_obs.bat"
        self.config_path = Path.cwd() / "config.local.json"

        # Shared state
        self.input_path = tk.StringVar()
        self.output_dir = tk.StringVar(value=str(Path.home() / "Videos" / "TikTok_Ready"))
        self.layout_var = tk.StringVar(value="split_screen")
        self.preset_name = tk.StringVar(value="default")

        # Crop / layout state
        self.cam_height_pct = tk.DoubleVar(value=self.preset.cam_height_pct)
        self.blur_sigma = tk.IntVar(value=self.preset.blur_sigma)
        self.fg_zoom = tk.DoubleVar(value=self.preset.fg_zoom)
        self.divider_height = tk.IntVar(value=self.preset.divider_height)
        self.cam_x = tk.DoubleVar(value=self.preset.cam_crop.x)
        self.cam_y = tk.DoubleVar(value=self.preset.cam_crop.y)
        self.cam_w = tk.DoubleVar(value=self.preset.cam_crop.w)
        self.cam_h = tk.DoubleVar(value=self.preset.cam_crop.h)
        self.main_x = tk.DoubleVar(value=self.preset.main_crop.x)
        self.main_y = tk.DoubleVar(value=self.preset.main_crop.y)
        self.main_w = tk.DoubleVar(value=self.preset.main_crop.w)
        self.main_h = tk.DoubleVar(value=self.preset.main_crop.h)
        self.out_res = tk.StringVar(value="1080x1920")
        self.out_fps = tk.StringVar(value="60")
        self.out_codec = tk.StringVar(value="auto")

        # OBS WebSocket state
        self.ws_host = tk.StringVar(value="localhost")
        self.ws_port = tk.StringVar(value="4455")
        self.ws_vport = tk.StringVar(value="4456")
        self.ws_pass = tk.StringVar(value="")

        self._load_settings()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        # Header
        header = ctk.CTkFrame(self.root, corner_radius=0, height=48)
        header.pack(fill="x")
        ctk.CTkLabel(
            header,
            text="OBS Vertical Formatter",
            font=("Segoe UI", 16, "bold"),
        ).pack(side="left", padx=16, pady=10)
        self.conn_badge = ctk.CTkLabel(
            header,
            text="● Disconnected",
            text_color="#95a5a6",
            font=("Segoe UI", 12, "bold"),
        )
        self.conn_badge.pack(side="right", padx=16)

        tabs = ctk.CTkTabview(self.root)
        tabs.pack(fill="both", expand=True, padx=14, pady=12)
        self.tabs = tabs

        self._build_quickstart_tab(tabs.add("Quick Start"))
        self._build_convert_tab(tabs.add("Convert"))
        self._build_presets_tab(tabs.add("Presets & Layout"))
        self._build_obs_tab(tabs.add("OBS Control"))
        self._build_system_tab(tabs.add("System & Help"))

    # ------------------------------------------------------------------
    # Tab 0: Quick Start (First Tab)
    # ------------------------------------------------------------------
    def _build_quickstart_tab(self, parent) -> None:
        ctk = self.ctk

        setup_card = ctk.CTkFrame(parent)
        setup_card.pack(fill="x", padx=12, pady=(12, 8))
        ctk.CTkLabel(
            setup_card, text="Setup (One-Time)", font=("Segoe UI", 14, "bold")
        ).pack(anchor="w", padx=14, pady=(12, 6))
        s_row = ctk.CTkFrame(setup_card, fg_color="transparent")
        s_row.pack(fill="x", padx=14, pady=(0, 14))
        ctk.CTkButton(
            s_row,
            text="1. Install Vertical Profile into OBS",
            height=40,
            command=self._install_obs_vertical,
        ).pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkButton(
            s_row,
            text="2. Launch Vertical OBS",
            height=40,
            command=self._launch_vertical_obs,
        ).pack(side="right", fill="x", expand=True, padx=(8, 0))
        ctk.CTkButton(
            setup_card,
            text="Clone My Main Scenes → Vertical",
            height=34,
            fg_color="#34495e",
            command=self._clone_main_scenes,
        ).pack(fill="x", padx=14, pady=(0, 12))

        live_card = ctk.CTkFrame(parent)
        live_card.pack(fill="x", padx=12, pady=8)
        ctk.CTkLabel(
            live_card, text="Live Recording Control", font=("Segoe UI", 14, "bold")
        ).pack(anchor="w", padx=14, pady=(12, 6))
        l_row1 = ctk.CTkFrame(live_card, fg_color="transparent")
        l_row1.pack(fill="x", padx=14, pady=(0, 8))
        self.qs_rec_btn = ctk.CTkButton(
            l_row1,
            text="● Record Vertical",
            height=44,
            fg_color="#c0392b",
            hover_color="#962d22",
            font=("Segoe UI", 13, "bold"),
            command=self._toggle_vertical_record,
        )
        self.qs_rec_btn.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.qs_watch_btn = ctk.CTkButton(
            l_row1,
            text="Connect & Auto-Clip Watch",
            height=44,
            font=("Segoe UI", 13, "bold"),
            command=self._toggle_watch,
        )
        self.qs_watch_btn.pack(side="right", fill="x", expand=True, padx=(8, 0))

        l_row2 = ctk.CTkFrame(live_card, fg_color="transparent")
        l_row2.pack(fill="x", padx=14, pady=(0, 14))
        ctk.CTkButton(
            l_row2,
            text="Save Replay Now",
            height=38,
            command=self._save_replay,
        ).pack(fill="x", expand=True)

        clip_card = ctk.CTkFrame(parent)
        clip_card.pack(fill="x", padx=12, pady=8)
        ctk.CTkLabel(
            clip_card, text="TikTok Clip Converter", font=("Segoe UI", 14, "bold")
        ).pack(anchor="w", padx=14, pady=(12, 6))
        c_row = ctk.CTkFrame(clip_card, fg_color="transparent")
        c_row.pack(fill="x", padx=14, pady=(0, 14))
        ctk.CTkButton(
            c_row,
            text="Open Clip Converter →",
            height=38,
            command=lambda: self.tabs.set("Convert"),
        ).pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkButton(
            c_row,
            text="Presets & Layout →",
            height=38,
            fg_color="#34495e",
            command=lambda: self.tabs.set("Presets & Layout"),
        ).pack(side="right", fill="x", expand=True, padx=(8, 0))

    # ------------------------------------------------------------------
    # Tab 1: Convert
    # ------------------------------------------------------------------
    def _build_convert_tab(self, parent) -> None:
        ctk = self.ctk
        card = ctk.CTkFrame(parent)
        card.pack(fill="x", padx=10, pady=(10, 8))

        ctk.CTkLabel(card, text="Source Recording (16:9)", font=("Segoe UI", 13, "bold")).pack(
            anchor="w", padx=14, pady=(12, 4)
        )
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=14, pady=(0, 10))
        ctk.CTkEntry(row, textvariable=self.input_path, placeholder_text="Select an .mp4 / .mkv file...").pack(
            side="left", fill="x", expand=True, padx=(0, 8)
        )
        ctk.CTkButton(row, text="Clear", width=65, fg_color="#555555", command=self._clear_input).pack(side="right", padx=(6, 0))
        ctk.CTkButton(row, text="Browse File", width=105, command=self._browse_input).pack(side="right")

        ctk.CTkLabel(card, text="Output Folder", font=("Segoe UI", 13, "bold")).pack(
            anchor="w", padx=14, pady=(4, 4)
        )
        row2 = ctk.CTkFrame(card, fg_color="transparent")
        row2.pack(fill="x", padx=14, pady=(0, 12))
        ctk.CTkEntry(row2, textvariable=self.output_dir).pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkButton(row2, text="Choose Folder", width=105, command=self._browse_output).pack(side="right")

        opts = ctk.CTkFrame(parent)
        opts.pack(fill="x", padx=10, pady=8)
        ctk.CTkLabel(opts, text="Layout Mode", font=("Segoe UI", 13, "bold")).pack(
            anchor="w", padx=14, pady=(12, 6)
        )
        ctk.CTkSegmentedButton(
            opts,
            values=["split_screen", "blurred_bg"],
            variable=self.layout_var,
        ).pack(anchor="w", padx=14, pady=(0, 14))

        prog_card = ctk.CTkFrame(parent)
        prog_card.pack(fill="x", padx=10, pady=8)
        self.progress = ctk.CTkProgressBar(prog_card)
        self.progress.set(0)
        self.progress.pack(fill="x", padx=14, pady=(16, 6))
        self.status_label = ctk.CTkLabel(prog_card, text="Ready to convert.")
        self.status_label.pack(anchor="w", padx=14, pady=(0, 12))

        ctk.CTkButton(
            parent,
            text="Convert to 1080×1920 MP4 (TikTok Ready)",
            height=42,
            font=("Segoe UI", 13, "bold"),
            command=self._start_convert,
        ).pack(fill="x", padx=10, pady=12)

    # ------------------------------------------------------------------
    # Tab 2: Presets & Layout
    # ------------------------------------------------------------------
    def _build_presets_tab(self, parent) -> None:
        ctk = self.ctk
        top = ctk.CTkFrame(parent)
        top.pack(fill="x", padx=10, pady=10)
        ctk.CTkLabel(top, text="Built-in Preset:", font=("Segoe UI", 13, "bold")).pack(side="left", padx=(14, 8), pady=12)
        ctk.CTkOptionMenu(
            top,
            values=list(DEFAULT_PRESETS.keys()),
            variable=self.preset_name,
            command=self._apply_named_preset,
        ).pack(side="left", padx=4)
        ctk.CTkButton(top, text="Save Preset JSON", width=130, command=self._save_preset).pack(side="right", padx=(6, 14))
        ctk.CTkButton(top, text="Load Preset JSON", width=130, command=self._load_preset).pack(side="right", padx=6)

        sliders = ctk.CTkScrollableFrame(parent)
        sliders.pack(fill="both", expand=True, padx=10, pady=6)

        fmt_row = ctk.CTkFrame(sliders, fg_color="transparent")
        fmt_row.pack(fill="x", padx=14, pady=(6, 6))
        ctk.CTkLabel(fmt_row, text="Res:").pack(side="left", padx=(0, 4))
        ctk.CTkOptionMenu(fmt_row, values=["1080x1920", "720x1280"], variable=self.out_res, width=110).pack(side="left", padx=(0, 10))
        ctk.CTkLabel(fmt_row, text="FPS:").pack(side="left", padx=(0, 4))
        ctk.CTkOptionMenu(fmt_row, values=["60", "30"], variable=self.out_fps, width=65).pack(side="left", padx=(0, 10))
        ctk.CTkLabel(fmt_row, text="Codec:").pack(side="left", padx=(0, 4))
        ctk.CTkOptionMenu(fmt_row, values=["auto", "h264_nvenc", "libx264"], variable=self.out_codec, width=110).pack(side="left")

        prev_src = ctk.CTkFrame(sliders, fg_color="transparent")
        prev_src.pack(fill="x", padx=14, pady=(2, 6))
        ctk.CTkEntry(
            prev_src,
            textvariable=self.input_path,
            placeholder_text="Select a video to preview / convert...",
        ).pack(side="left", fill="x", expand=True, padx=(0, 6))
        ctk.CTkButton(prev_src, text="Browse", width=75, command=self._browse_input).pack(side="left", padx=(0, 6))
        ctk.CTkButton(prev_src, text="Clear", width=60, fg_color="#555555", command=self._clear_input).pack(side="left")

        self.preview_btn = ctk.CTkButton(
            sliders,
            text="Preview 9:16 Frame",
            height=36,
            command=self._preview_frame,
        )
        self.preview_btn.pack(fill="x", padx=14, pady=(2, 10))
        self.input_path.trace_add("write", lambda *_: self._update_preview_btn_state())
        self._update_preview_btn_state()

        self._add_slider(sliders, "Facecam Height % (Split-Screen)", self.cam_height_pct, 0.20, 0.60)
        self._add_slider(sliders, "Divider Line Height (px)", self.divider_height, 0, 16)
        self._add_slider(sliders, "Background Blur Sigma (Blurred BG)", self.blur_sigma, 4, 48)
        self._add_slider(sliders, "Foreground Zoom (Blurred BG)", self.fg_zoom, 0.70, 1.40)

        ctk.CTkLabel(sliders, text="Facecam Crop (normalized 0–1)", font=("Segoe UI", 12, "bold")).pack(anchor="w", padx=14, pady=(10, 2))
        self._add_slider(sliders, "Cam X", self.cam_x, 0.0, 0.90)
        self._add_slider(sliders, "Cam Y", self.cam_y, 0.0, 0.90)
        self._add_slider(sliders, "Cam Width", self.cam_w, 0.10, 1.0)
        self._add_slider(sliders, "Cam Height", self.cam_h, 0.10, 1.0)

        ctk.CTkLabel(sliders, text="Gameplay Crop (normalized 0–1)", font=("Segoe UI", 12, "bold")).pack(anchor="w", padx=14, pady=(10, 2))
        self._add_slider(sliders, "Main X", self.main_x, 0.0, 0.90)
        self._add_slider(sliders, "Main Y", self.main_y, 0.0, 0.90)
        self._add_slider(sliders, "Main Width", self.main_w, 0.10, 1.0)
        self._add_slider(sliders, "Main Height", self.main_h, 0.10, 1.0)

    def _add_slider(self, parent, label: str, var, from_: float, to: float) -> None:
        ctk = self.ctk
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=14, pady=10)
        ctk.CTkLabel(row, text=label, width=260, anchor="w").pack(side="left")
        val_lbl = ctk.CTkLabel(row, text=f"{var.get():.2f}" if isinstance(var, tk.DoubleVar) else str(var.get()), width=55)
        val_lbl.pack(side="right")

        def _on_change(v: float) -> None:
            if isinstance(var, tk.IntVar):
                val_lbl.configure(text=str(int(round(v))))
            else:
                val_lbl.configure(text=f"{v:.2f}")

        ctk.CTkSlider(row, from_=from_, to=to, variable=var, command=_on_change).pack(
            side="left", fill="x", expand=True, padx=10
        )

    # ------------------------------------------------------------------
    # Tab 3: OBS Control
    # ------------------------------------------------------------------
    def _build_obs_tab(self, parent) -> None:
        ctk = self.ctk

        setup = ctk.CTkFrame(parent)
        setup.pack(fill="x", padx=10, pady=(10, 6))
        ctk.CTkLabel(setup, text="Vertical OBS Instance Setup (No Plugins)", font=("Segoe UI", 13, "bold")).pack(
            anchor="w", padx=14, pady=(10, 6)
        )
        setup_row = ctk.CTkFrame(setup, fg_color="transparent")
        setup_row.pack(fill="x", padx=14, pady=(0, 12))
        ctk.CTkButton(setup_row, text="1. Install into OBS", width=150, command=self._install_obs_vertical).pack(side="left", padx=(0, 8))
        ctk.CTkButton(setup_row, text="2. Launch Vertical OBS", width=165, command=self._launch_vertical_obs).pack(side="left", padx=(0, 8))
        ctk.CTkButton(setup_row, text="Export Bundle...", width=130, fg_color="#34495e", command=self._generate_obs_bundle).pack(side="left")

        ws = ctk.CTkFrame(parent)
        ws.pack(fill="x", padx=10, pady=6)
        ctk.CTkLabel(ws, text="WebSocket Connection & Sync Recording", font=("Segoe UI", 13, "bold")).pack(
            anchor="w", padx=14, pady=(10, 6)
        )
        grid = ctk.CTkFrame(ws, fg_color="transparent")
        grid.pack(fill="x", padx=14)
        ctk.CTkEntry(grid, textvariable=self.ws_host, placeholder_text="Host", width=150).pack(side="left", padx=(0, 6))
        ctk.CTkEntry(grid, textvariable=self.ws_port, placeholder_text="Horiz", width=70).pack(side="left", padx=(0, 6))
        ctk.CTkEntry(grid, textvariable=self.ws_vport, placeholder_text="Vert", width=70).pack(side="left", padx=(0, 6))
        ctk.CTkEntry(grid, textvariable=self.ws_pass, placeholder_text="Password", show="*", width=160).pack(side="left")

        btn_row = ctk.CTkFrame(ws, fg_color="transparent")
        btn_row.pack(fill="x", padx=14, pady=12)
        self.watch_btn = ctk.CTkButton(btn_row, text="Connect & Watch", width=150, command=self._toggle_watch)
        self.watch_btn.pack(side="left", padx=(0, 8))
        ctk.CTkButton(btn_row, text="Save Replay", width=120, command=self._save_replay).pack(side="left", padx=(0, 8))
        self.obs_rec_btn = ctk.CTkButton(
            btn_row,
            text="● Record Vertical",
            width=150,
            fg_color="#c0392b",
            hover_color="#962d22",
            command=self._toggle_vertical_record,
        )
        self.obs_rec_btn.pack(side="left")

        log_frame = ctk.CTkFrame(parent)
        log_frame.pack(fill="both", expand=True, padx=10, pady=(6, 10))
        ctk.CTkLabel(log_frame, text="Activity Log", font=("Segoe UI", 12, "bold")).pack(anchor="w", padx=14, pady=(8, 2))
        self.log_box = ctk.CTkTextbox(log_frame, height=150)
        self.log_box.pack(fill="both", expand=True, padx=14, pady=(0, 12))

    # ------------------------------------------------------------------
    # Tab 4: System & Help
    # ------------------------------------------------------------------
    def _build_system_tab(self, parent) -> None:
        ctk = self.ctk
        card = ctk.CTkFrame(parent)
        card.pack(fill="x", padx=10, pady=10)
        ctk.CTkLabel(card, text="Environment Status", font=("Segoe UI", 13, "bold")).pack(
            anchor="w", padx=14, pady=(12, 8)
        )
        ffmpeg_ok = shutil.which("ffmpeg") is not None
        obs_ok = Path(r"C:\Program Files\obs-studio\bin\64bit\obs64.exe").exists()
        ctk.CTkLabel(
            card,
            text=f"FFmpeg on PATH: {'✓ Installed' if ffmpeg_ok else '✗ Not found (run: winget install Gyan.FFmpeg)'}",
            text_color="#2ecc71" if ffmpeg_ok else "#e74c3c",
        ).pack(anchor="w", padx=14, pady=2)
        ctk.CTkLabel(
            card,
            text=f"OBS Studio: {'✓ Found' if obs_ok else '✗ Not found at default path'}",
            text_color="#2ecc71" if obs_ok else "#e74c3c",
        ).pack(anchor="w", padx=14, pady=(2, 12))

        guide = ctk.CTkFrame(parent)
        guide.pack(fill="x", padx=10, pady=8)
        ctk.CTkLabel(guide, text="Quick Setup Checklist", font=("Segoe UI", 13, "bold")).pack(
            anchor="w", padx=14, pady=(12, 6)
        )
        steps = (
            "1. In OBS Studio: Tools → WebSocket Server Settings → Enable WebSocket server (port 4455).\n"
            "2. In the OBS Control tab, click '1. Install into OBS' once.\n"
            "3. Click '2. Launch Vertical OBS' to open the 1080×1920 second instance (port 4456).\n"
            "4. Use '● Record Both' / '■ Stop Both' to record horizontal and vertical together."
        )
        ctk.CTkLabel(guide, text=steps, justify="left").pack(anchor="w", padx=14, pady=(0, 14))

    # ------------------------------------------------------------------
    # Settings persistence (config.local.json - gitignored)
    # ------------------------------------------------------------------
    def _load_settings(self) -> None:
        if not self.config_path.exists():
            return
        try:
            data = json.loads(self.config_path.read_text(encoding="utf-8"))
            self.input_path.set(data.get("input_path", self.input_path.get()))
            self.output_dir.set(data.get("output_dir", self.output_dir.get()))
            self.layout_var.set(data.get("layout", self.layout_var.get()))
            self.preset_name.set(data.get("preset_name", self.preset_name.get()))
            self.cam_height_pct.set(float(data.get("cam_height_pct", self.cam_height_pct.get())))
            self.divider_height.set(int(data.get("divider_height", self.divider_height.get())))
            self.blur_sigma.set(int(data.get("blur_sigma", self.blur_sigma.get())))
            self.fg_zoom.set(float(data.get("fg_zoom", self.fg_zoom.get())))
            self.ws_host.set(data.get("ws_host", self.ws_host.get()))
            self.ws_port.set(str(data.get("ws_port", self.ws_port.get())))
            self.ws_vport.set(str(data.get("ws_vport", self.ws_vport.get())))
            self.ws_pass.set(data.get("ws_pass", self.ws_pass.get()))
        except Exception:
            pass

    def _save_settings(self) -> None:
        try:
            data = {
                "input_path": self.input_path.get(),
                "output_dir": self.output_dir.get(),
                "layout": self.layout_var.get(),
                "preset_name": self.preset_name.get(),
                "cam_height_pct": float(self.cam_height_pct.get()),
                "divider_height": int(self.divider_height.get()),
                "blur_sigma": int(self.blur_sigma.get()),
                "fg_zoom": float(self.fg_zoom.get()),
                "ws_host": self.ws_host.get(),
                "ws_port": self.ws_port.get(),
                "ws_vport": self.ws_vport.get(),
                "ws_pass": self.ws_pass.get(),
            }
            self.config_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        except Exception:
            pass

    def _on_close(self) -> None:
        self._save_settings()
        if self.watcher is not None:
            self.watcher.stop()
        self.root.destroy()

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    def _build_current_preset(self) -> Preset:
        from .presets import OutputConfig

        w_str, h_str = self.out_res.get().split("x")
        return Preset(
            name=self.preset_name.get(),
            layout=self.layout_var.get(),  # type: ignore[arg-type]
            cam_crop=CropRegion(self.cam_x.get(), self.cam_y.get(), self.cam_w.get(), self.cam_h.get()).clamp(),
            main_crop=CropRegion(self.main_x.get(), self.main_y.get(), self.main_w.get(), self.main_h.get()).clamp(),
            cam_height_pct=float(self.cam_height_pct.get()),
            divider_height=int(self.divider_height.get()),
            blur_sigma=int(self.blur_sigma.get()),
            fg_zoom=float(self.fg_zoom.get()),
            output=OutputConfig(
                width=int(w_str),
                height=int(h_str),
                fps=int(self.out_fps.get()),
                codec=self.out_codec.get(),
            ),
        )

    def _preview_frame(self) -> None:
        src = Path(self.input_path.get().strip())
        if not src.exists():
            messagebox.showwarning("No Video", "Select a source video in the Convert tab first.")
            return
        preview_path = Path.cwd() / "preview_frame.jpg"
        preset = self._build_current_preset()

        def _worker() -> None:
            try:
                render_preview_frame(src, preview_path, preset)
                self.root.after(0, lambda: self._show_preview_window(preview_path))
            except Exception as exc:
                self.root.after(0, lambda: messagebox.showerror("Preview failed", str(exc)))

        threading.Thread(target=_worker, daemon=True).start()

    def _show_preview_window(self, preview_path: Path) -> None:
        from PIL import Image

        win = self.ctk.CTkToplevel(self.root)
        win.title("9:16 Layout Preview")
        win.geometry("340x600")
        img = Image.open(preview_path)
        ctk_img = self.ctk.CTkImage(light_image=img, dark_image=img, size=(315, 560))
        lbl = self.ctk.CTkLabel(win, image=ctk_img, text="")
        lbl.image = ctk_img  # keep reference
        lbl.pack(padx=12, pady=12)

    def _apply_named_preset(self, name: str) -> None:
        p = DEFAULT_PRESETS.get(name, Preset())
        self.layout_var.set(p.layout)
        self.cam_height_pct.set(p.cam_height_pct)
        self.divider_height.set(p.divider_height)
        self.blur_sigma.set(p.blur_sigma)
        self.fg_zoom.set(p.fg_zoom)

    def _save_preset(self) -> None:
        path = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("JSON", "*.json")])
        if path:
            self._build_current_preset().save(Path(path))
            self._log(f"Saved preset: {path}")

    def _load_preset(self) -> None:
        path = filedialog.askopenfilename(filetypes=[("JSON", "*.json")])
        if path:
            p = Preset.load(Path(path))
            self.preset_name.set(p.name)
            self.layout_var.set(p.layout)
            self.cam_height_pct.set(p.cam_height_pct)
            self.divider_height.set(p.divider_height)
            self.blur_sigma.set(p.blur_sigma)
            self.fg_zoom.set(p.fg_zoom)
            self._log(f"Loaded preset: {path}")

    def _browse_input(self) -> None:
        path = filedialog.askopenfilename(
            filetypes=[("Video Files", "*.mp4 *.mkv *.mov *.flv *.webm"), ("All Files", "*.*")]
        )
        if path:
            self.input_path.set(path)

    def _update_preview_btn_state(self) -> None:
        if not hasattr(self, "preview_btn"):
            return
        has_input = bool(self.input_path.get().strip())
        if has_input:
            self.preview_btn.configure(state="normal", text="Preview 9:16 Frame")
        else:
            self.preview_btn.configure(state="disabled", text="Preview 9:16 Frame (Select a video first)")

    def _clear_input(self) -> None:
        self.input_path.set("")
        self.progress.set(0)
        self.status_label.configure(text="Ready to convert.")
        self._update_preview_btn_state()

    def _browse_output(self) -> None:
        path = filedialog.askdirectory()
        if path:
            self.output_dir.set(path)

    def _log(self, msg: str) -> None:
        self.root.after(0, lambda: (self.log_box.insert("end", msg + "\n"), self.log_box.see("end")))

    def _set_conn_badge(self, connected: bool) -> None:
        if connected:
            self.conn_badge.configure(text="● Connected", text_color="#2ecc71")
            self.watch_btn.configure(text="Disconnect", fg_color="#555555")
            self.qs_watch_btn.configure(text="Disconnect Auto-Clip Watch", fg_color="#555555")
        else:
            self.conn_badge.configure(text="● Disconnected", text_color="#95a5a6")
            self.watch_btn.configure(text="Connect & Watch", fg_color="#1f6aa5")
            self.qs_watch_btn.configure(text="Connect & Auto-Clip Watch", fg_color="#1f6aa5")

    def _set_rec_buttons(self, recording: bool) -> None:
        self.is_recording_vertical = recording
        if recording:
            self.qs_rec_btn.configure(text="■ Stop Vertical", fg_color="#555555", hover_color="#444444")
            self.obs_rec_btn.configure(text="■ Stop Vertical", fg_color="#555555", hover_color="#444444")
        else:
            self.qs_rec_btn.configure(text="● Record Vertical", fg_color="#c0392b", hover_color="#962d22")
            self.obs_rec_btn.configure(text="● Record Vertical", fg_color="#c0392b", hover_color="#962d22")

    def _start_convert(self) -> None:
        src = Path(self.input_path.get().strip())
        if not src.exists():
            messagebox.showerror("Missing file", "Please select a valid input video file.")
            return
        out_dir = Path(self.output_dir.get().strip())
        dest = out_dir / f"{src.stem}_vertical.mp4"
        preset = self._build_current_preset()

        self.status_label.configure(text=f"Converting {src.name}...")
        self.progress.set(0)

        def _worker() -> None:
            try:
                convert_video(
                    src,
                    dest,
                    preset,
                    progress_cb=lambda pct, txt: self.root.after(
                        0,
                        lambda: (
                            self.progress.set(pct / 100.0),
                            self.status_label.configure(text=f"{pct:.1f}% — {txt}"),
                        ),
                    ),
                )
                self.root.after(0, lambda: messagebox.showinfo("Done", f"Saved to:\n{dest}"))
            except Exception as exc:
                self.root.after(0, lambda: messagebox.showerror("Error", str(exc)))

        threading.Thread(target=_worker, daemon=True).start()

    def _clone_main_scenes(self) -> None:
        collections = list_obs_scene_collections()
        if not collections:
            self._log("No existing OBS scene collections found to clone.")
            messagebox.showwarning("Not found", "No existing OBS scene collections found in AppData.")
            return
        src = collections[0]
        if len(collections) > 1:
            picked = filedialog.askopenfilename(
                title="Select OBS Scene Collection to Clone",
                initialdir=str(src.parent),
                filetypes=[("OBS Scene Collection", "*.json")],
            )
            if not picked:
                return
            src = Path(picked)
        try:
            dest = clone_scene_collection_to_vertical(src, self._build_current_preset())
            self._log(f"Cloned '{src.name}' -> {dest}")
            messagebox.showinfo(
                "Scenes Cloned",
                f"Copied '{src.name}' into TikTok_Vertical.json!\n\n"
                "Tip: On Windows, if your webcam is already open in your main OBS, "
                "use Virtual Camera in your main OBS to share it with the vertical instance.",
            )
        except Exception as exc:
            self._log(f"Clone failed: {exc}")
            messagebox.showerror("Clone failed", str(exc))

    def _install_obs_vertical(self) -> None:
        try:
            vport = int(self.ws_vport.get().strip() or 4456)
            out_dir = Path(self.output_dir.get().strip()) if self.output_dir.get().strip() else None
            installed = install_obs_vertical(
                self._build_current_preset(),
                vertical_ws_port=vport,
                rec_path=out_dir,
            )
            self.launcher_path = installed["launcher"]
            self._log("Installed TikTok_Vertical into OBS Studio:")
            for k, p in installed.items():
                self._log(f"  {k}: {p}")
        except Exception as exc:
            self._log(f"Install failed: {exc}")

    def _launch_vertical_obs(self) -> None:
        if not self.launcher_path.exists():
            self._install_obs_vertical()
        try:
            subprocess.Popen(["cmd", "/c", str(self.launcher_path)], cwd=str(self.launcher_path.parent))
            self._log("Launched vertical OBS Studio instance.")
        except Exception as exc:
            self._log(f"Launch failed: {exc}")

    def _sync_recorder(self) -> SyncRecorder:
        return SyncRecorder(
            host=self.ws_host.get().strip(),
            horizontal_port=int(self.ws_port.get().strip() or 4455),
            vertical_port=int(self.ws_vport.get().strip() or 4456),
            password=self.ws_pass.get(),
            on_log=self._log,
        )

    def _toggle_vertical_record(self) -> None:
        rec = self._sync_recorder()
        if not self.is_recording_vertical:
            def _start() -> None:
                ok = rec.start_recording_vertical()
                if ok:
                    self.root.after(0, lambda: self._set_rec_buttons(True))
            threading.Thread(target=_start, daemon=True).start()
        else:
            def _stop() -> None:
                ok = rec.stop_recording_vertical()
                if ok:
                    self.root.after(0, lambda: self._set_rec_buttons(False))
            threading.Thread(target=_stop, daemon=True).start()

    def _generate_obs_bundle(self) -> None:
        dest = filedialog.askdirectory(title="Select folder for OBS Vertical Bundle")
        if not dest:
            return
        bundle = export_obs_bundle(Path(dest), self._build_current_preset())
        self._log("Generated OBS vertical bundle:")
        for k, p in bundle.items():
            self._log(f"  {k}: {p}")

    def _toggle_watch(self) -> None:
        if self.watcher is not None:
            self.watcher.stop()
            self.watcher = None
            self._set_conn_badge(False)
            return
        self.watcher = OBSWatcher(
            host=self.ws_host.get().strip(),
            port=int(self.ws_port.get().strip() or 4455),
            password=self.ws_pass.get(),
            output_dir=Path(self.output_dir.get().strip()),
            preset=self._build_current_preset(),
            on_log=self._log,
        )
        threading.Thread(target=self._safe_start_watch, daemon=True).start()

    def _safe_start_watch(self) -> None:
        try:
            assert self.watcher is not None
            self.watcher.start()
            self.root.after(0, lambda: self._set_conn_badge(True))
        except Exception as exc:
            self._log(f"Connection failed: {exc}")
            self.watcher = None
            self.root.after(0, lambda: self._set_conn_badge(False))

    def _save_replay(self) -> None:
        if not self.watcher:
            self._log("Not connected to OBS WebSocket.")
            return
        try:
            self.watcher.save_replay_now()
        except Exception as exc:
            self._log(f"Error: {exc}")


class _FallbackApp:
    def __init__(self) -> None:
        self.root = tk.Tk()
        self.root.title("OBS Vertical Formatter")
        tk.Label(
            self.root,
            text="Install UI deps for the full dark-mode interface:\n\npip install -r requirements.txt",
            padx=24,
            pady=24,
        ).pack()
