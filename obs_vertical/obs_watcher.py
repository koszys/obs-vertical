"""OBS WebSocket v5 watcher that auto-converts saved clips/recordings to 9:16."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Callable

from .ffmpeg_engine import convert_video
from .presets import Preset

LogCallback = Callable[[str], None]


class OBSWatcher:
    """Connects to OBS Studio WebSocket v5 and auto-formats new recordings."""

    def __init__(
        self,
        host: str = "localhost",
        port: int = 4455,
        password: str = "",
        output_dir: Path | None = None,
        preset: Preset | None = None,
        on_log: LogCallback | None = None,
    ) -> None:
        self.host = host
        self.port = port
        self.password = password
        self.output_dir = output_dir or Path("TikTok_Ready")
        self.preset = preset or Preset()
        self.on_log = on_log or print
        self._req_client = None
        self._evt_client = None
        self._running = False

    def start(self) -> None:
        import obsws_python as obs  # type: ignore[import-untyped]

        if self._running:
            return
        self.on_log(f"Connecting to OBS WebSocket at {self.host}:{self.port}...")
        self._req_client = obs.ReqClient(host=self.host, port=self.port, password=self.password)
        self._evt_client = obs.EventClient(host=self.host, port=self.port, password=self.password)
        self._evt_client.callback.register([self.on_replay_buffer_saved, self.on_record_state_changed])
        self._running = True
        self.on_log("Connected! Watching for saved replays and recordings.")

    def stop(self) -> None:
        self._running = False
        if self._evt_client is not None:
            try:
                self._evt_client.disconnect()
            except Exception:
                pass
            self._evt_client = None
        if self._req_client is not None:
            try:
                self._req_client.disconnect()
            except Exception:
                pass
            self._req_client = None
        self.on_log("Disconnected from OBS WebSocket.")

    def save_replay_now(self) -> None:
        if not self._req_client:
            raise RuntimeError("Not connected to OBS WebSocket.")
        self._req_client.save_replay_buffer()
        self.on_log("Requested OBS to save replay buffer.")

    def on_replay_buffer_saved(self, data) -> None:
        saved_path = getattr(data, "saved_replay_path", None)
        if saved_path:
            self._queue_convert(Path(saved_path))

    def on_record_state_changed(self, data) -> None:
        state = getattr(data, "output_state", "")
        out_path = getattr(data, "output_path", None)
        if state == "OBS_WEBSOCKET_OUTPUT_STOPPED" and out_path:
            self._queue_convert(Path(out_path))

    def _queue_convert(self, src: Path) -> None:
        dest = self.output_dir / f"{src.stem}_vertical.mp4"
        self.on_log(f"Auto-converting {src.name} -> {dest.name}...")

        def _worker() -> None:
            try:
                convert_video(src, dest, self.preset)
                self.on_log(f"Finished: {dest}")
            except Exception as exc:
                self.on_log(f"Conversion failed for {src.name}: {exc}")

        threading.Thread(target=_worker, daemon=True).start()


class SyncRecorder:
    """Starts/stops recording on both horizontal and vertical OBS instances together."""

    def __init__(
        self,
        host: str = "localhost",
        horizontal_port: int = 4455,
        vertical_port: int = 4456,
        password: str = "",
        on_log: LogCallback | None = None,
    ) -> None:
        self.host = host
        self.horizontal_port = horizontal_port
        self.vertical_port = vertical_port
        self.password = password
        self.on_log = on_log or print

    def _connect(self, port: int):
        import obsws_python as obs  # type: ignore[import-untyped]

        return obs.ReqClient(host=self.host, port=port, password=self.password)

    def start_recording_vertical(self) -> bool:
        """Start recording on the vertical OBS instance only."""
        try:
            client = self._connect(self.vertical_port)
            client.start_record()
            client.disconnect()
            self.on_log(f"[Vertical:{self.vertical_port}] Started recording.")
            return True
        except Exception as exc:
            self.on_log(f"[Vertical:{self.vertical_port}] Failed to start recording: {exc}")
            return False

    def stop_recording_vertical(self) -> bool:
        """Stop recording on the vertical OBS instance only."""
        try:
            client = self._connect(self.vertical_port)
            client.stop_record()
            client.disconnect()
            self.on_log(f"[Vertical:{self.vertical_port}] Stopped recording.")
            return True
        except Exception as exc:
            self.on_log(f"[Vertical:{self.vertical_port}] Failed to stop recording: {exc}")
            return False

    def start_recording_both(self) -> None:
        """Start recording on both horizontal and vertical OBS instances."""
        for label, port in (
            ("Horizontal", self.horizontal_port),
            ("Vertical", self.vertical_port),
        ):
            try:
                client = self._connect(port)
                client.start_record()
                client.disconnect()
                self.on_log(f"[{label}:{port}] Started recording.")
            except Exception as exc:
                self.on_log(f"[{label}:{port}] Failed to start recording: {exc}")

    def stop_recording_both(self) -> None:
        """Stop recording on both horizontal and vertical OBS instances."""
        for label, port in (
            ("Horizontal", self.horizontal_port),
            ("Vertical", self.vertical_port),
        ):
            try:
                client = self._connect(port)
                client.stop_record()
                client.disconnect()
                self.on_log(f"[{label}:{port}] Stopped recording.")
            except Exception as exc:
                self.on_log(f"[{label}:{port}] Failed to stop recording: {exc}")
