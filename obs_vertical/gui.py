"""Dark-mode desktop GUI for obs-vertical (CustomTkinter with Tkinter fallback)."""

from __future__ import annotations

import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

from .ffmpeg_engine import convert_video
from .obs_templates import export_obs_bundle, install_obs_vertical
from .obs_watcher import OBSWatcher, SyncRecorder
from .presets import CropRegion, Preset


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
        self.root.title("OBS Vertical Formatter — TikTok 9:16")
        self.root.geometry("680x560")

        self.preset = Preset()
        self.watcher: OBSWatcher | None = None
        self.input_path = tk.StringVar()
        self.output_dir = tk.StringVar(value=str(Path.home() / "Videos" / "TikTok_Ready"))
        self.layout_var = tk.StringVar(value="split_screen")
        self.ws_host = tk.StringVar(value="localhost")
        self.ws_port = tk.StringVar(value="4455")
        self.ws_vport = tk.StringVar(value="4456")
        self.ws_pass = tk.StringVar(value="")

        tabs = ctk.CTkTabview(self.root)
        tabs.pack(fill="both", expand=True, padx=14, pady=14)

        self._build_convert_tab(tabs.add("Convert Clips"))
        self._build_obs_tab(tabs.add("Live / OBS"))

    def _build_convert_tab(self, parent) -> None:
        ctk = self.ctk
        ctk.CTkLabel(parent, text="Input Video (16:9 OBS Recording)").pack(anchor="w", padx=12, pady=(12, 2))
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=12)
        ctk.CTkEntry(row, textvariable=self.input_path).pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkButton(row, text="Browse", width=90, command=self._browse_input).pack(side="right")

        ctk.CTkLabel(parent, text="Output Folder").pack(anchor="w", padx=12, pady=(12, 2))
        row2 = ctk.CTkFrame(parent, fg_color="transparent")
        row2.pack(fill="x", padx=12)
        ctk.CTkEntry(row2, textvariable=self.output_dir).pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkButton(row2, text="Folder", width=90, command=self._browse_output).pack(side="right")

        ctk.CTkLabel(parent, text="Vertical Layout Mode").pack(anchor="w", padx=12, pady=(14, 4))
        seg = ctk.CTkSegmentedButton(
            parent,
            values=["split_screen", "blurred_bg"],
            variable=self.layout_var,
        )
        seg.pack(anchor="w", padx=12)

        self.progress = ctk.CTkProgressBar(parent)
        self.progress.set(0)
        self.progress.pack(fill="x", padx=12, pady=(28, 6))

        self.status_label = ctk.CTkLabel(parent, text="Ready.")
        self.status_label.pack(anchor="w", padx=12)

        ctk.CTkButton(
            parent,
            text="Convert to 1080×1920 MP4",
            height=40,
            command=self._start_convert,
        ).pack(fill="x", padx=12, pady=18)

    def _build_obs_tab(self, parent) -> None:
        ctk = self.ctk
        ctk.CTkLabel(
            parent,
            text="Standalone Vertical OBS Profile (No third-party plugins needed)",
            font=("Segoe UI", 13, "bold"),
        ).pack(anchor="w", padx=12, pady=(12, 6))

        setup_row = ctk.CTkFrame(parent, fg_color="transparent")
        setup_row.pack(fill="x", padx=12, pady=(0, 14))
        ctk.CTkButton(
            setup_row,
            text="1-Click Install into OBS",
            command=self._install_obs_vertical,
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            setup_row,
            text="Export Bundle...",
            command=self._generate_obs_bundle,
        ).pack(side="left")

        ctk.CTkLabel(parent, text="OBS WebSocket Auto-Clipper & Sync Recording (v5)").pack(
            anchor="w", padx=12, pady=(4, 4)
        )
        grid = ctk.CTkFrame(parent, fg_color="transparent")
        grid.pack(fill="x", padx=12)
        ctk.CTkEntry(grid, textvariable=self.ws_host, placeholder_text="Host", width=140).pack(side="left", padx=(0, 6))
        ctk.CTkEntry(grid, textvariable=self.ws_port, placeholder_text="Horiz", width=70).pack(side="left", padx=(0, 6))
        ctk.CTkEntry(grid, textvariable=self.ws_vport, placeholder_text="Vert", width=70).pack(side="left", padx=(0, 6))
        ctk.CTkEntry(grid, textvariable=self.ws_pass, placeholder_text="Password", show="*", width=140).pack(side="left")

        btn_row = ctk.CTkFrame(parent, fg_color="transparent")
        btn_row.pack(fill="x", padx=12, pady=12)
        ctk.CTkButton(btn_row, text="Connect & Watch", width=130, command=self._toggle_watch).pack(side="left", padx=(0, 6))
        ctk.CTkButton(btn_row, text="Save Replay", width=105, command=self._save_replay).pack(side="left", padx=(0, 6))
        ctk.CTkButton(btn_row, text="● Record Both", width=120, fg_color="#c0392b", hover_color="#962d22", command=self._sync_start).pack(side="left", padx=(0, 6))
        ctk.CTkButton(btn_row, text="■ Stop Both", width=110, command=self._sync_stop).pack(side="left")

        self.log_box = ctk.CTkTextbox(parent, height=180)
        self.log_box.pack(fill="both", expand=True, padx=12, pady=(4, 12))

    def _browse_input(self) -> None:
        path = filedialog.askopenfilename(
            filetypes=[("Video Files", "*.mp4 *.mkv *.mov *.flv *.webm"), ("All Files", "*.*")]
        )
        if path:
            self.input_path.set(path)

    def _browse_output(self) -> None:
        path = filedialog.askdirectory()
        if path:
            self.output_dir.set(path)

    def _log(self, msg: str) -> None:
        self.root.after(0, lambda: (self.log_box.insert("end", msg + "\n"), self.log_box.see("end")))

    def _start_convert(self) -> None:
        src = Path(self.input_path.get().strip())
        if not src.exists():
            messagebox.showerror("Missing file", "Please select a valid input video file.")
            return
        out_dir = Path(self.output_dir.get().strip())
        dest = out_dir / f"{src.stem}_vertical.mp4"
        preset = Preset(layout=self.layout_var.get(), cam_crop=CropRegion(0.72, 0.68, 0.26, 0.30))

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

    def _install_obs_vertical(self) -> None:
        try:
            vport = int(self.ws_vport.get().strip() or 4456)
            installed = install_obs_vertical(self.preset, vertical_ws_port=vport)
            self._log("Installed TikTok_Vertical into OBS Studio:")
            for k, p in installed.items():
                self._log(f"  {k}: {p}")
        except Exception as exc:
            self._log(f"Install failed: {exc}")

    def _sync_recorder(self) -> SyncRecorder:
        return SyncRecorder(
            host=self.ws_host.get().strip(),
            horizontal_port=int(self.ws_port.get().strip() or 4455),
            vertical_port=int(self.ws_vport.get().strip() or 4456),
            password=self.ws_pass.get(),
            on_log=self._log,
        )

    def _sync_start(self) -> None:
        threading.Thread(target=self._sync_recorder().start_recording_both, daemon=True).start()

    def _sync_stop(self) -> None:
        threading.Thread(target=self._sync_recorder().stop_recording_both, daemon=True).start()

    def _generate_obs_bundle(self) -> None:
        dest = filedialog.askdirectory(title="Select folder for OBS Vertical Bundle")
        if not dest:
            return
        bundle = export_obs_bundle(Path(dest), self.preset)
        self._log("Generated OBS vertical bundle:")
        for k, p in bundle.items():
            self._log(f"  {k}: {p}")

    def _toggle_watch(self) -> None:
        if self.watcher is not None:
            self.watcher.stop()
            self.watcher = None
            return
        self.preset.layout = self.layout_var.get()  # type: ignore[assignment]
        self.watcher = OBSWatcher(
            host=self.ws_host.get().strip(),
            port=int(self.ws_port.get().strip() or 4455),
            password=self.ws_pass.get(),
            output_dir=Path(self.output_dir.get().strip()),
            preset=self.preset,
            on_log=self._log,
        )
        threading.Thread(target=self._safe_start_watch, daemon=True).start()

    def _safe_start_watch(self) -> None:
        try:
            assert self.watcher is not None
            self.watcher.start()
        except Exception as exc:
            self._log(f"Connection failed: {exc}")
            self.watcher = None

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
