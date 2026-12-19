"""Allow running via `python -m obs_vertical`."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
