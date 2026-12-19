# obs-vertical

Format **OBS Studio** recordings and live streams into **9:16 vertical (1080×1920)** for **TikTok**—with **no third-party OBS plugins** required.

## Features
- **TikTok Clip Converter (FFmpeg):**
  - **Split-Screen Layout:** Facecam cropped on top (35%) + gameplay/screen on bottom (65%) with optional divider line.
  - **Blurred-Background Layout:** Full 16:9 frame centered over a blurred, darkened 9:16 background.
  - Auto-detects hardware encoders (`h264_nvenc`, `h264_amf`, `h264_qsv`) with `libx264` fallback.
- **Standalone Vertical OBS Profile Generator:**
  - Exports a ready-to-import `1080×1920` `basic.ini`, `TikTok_Vertical.json` scene collection, and `launch_vertical_obs.bat` to run a second OBS instance (`obs64.exe --multi`) for dual streaming without plugins.
- **OBS WebSocket Auto-Clipper (v5):**
  - Connects to OBS Studio's built-in WebSocket server and automatically converts saved Replay Buffer clips and recordings into `TikTok_Ready/`.
- **Dark-mode Desktop GUI + Scriptable CLI.**

## Quickstart (Windows)

1. **Install FFmpeg** (one-time, free):
   ```powershell
   winget install Gyan.FFmpeg
   ```
2. **Install Python dependencies:**
   ```powershell
   pip install -r requirements.txt
   ```
3. **Launch the GUI:**
   Double-click `run.bat` or run:
   ```powershell
   python -m obs_vertical
   ```

## CLI Examples

```powershell
# Convert a single clip (split-screen)
python -m obs_vertical convert clip.mkv --layout split_screen -o clip_tiktok.mp4

# Convert a whole folder (blurred background)
python -m obs_vertical batch "C:\Users\You\Videos" --layout blurred_bg -o TikTok_Ready

# Generate standalone 1080x1920 OBS profile + scene collection + launcher
python -m obs_vertical generate-obs -o obs_vertical_bundle

# Auto-convert OBS replay buffer saves over WebSocket
python -m obs_vertical watch --host localhost --port 4455 --password yourpassword
```

## Running Tests

```powershell
pytest -v
```

## License

[MIT](LICENSE)
