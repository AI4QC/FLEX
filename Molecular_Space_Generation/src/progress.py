from __future__ import annotations

import sys
import threading
import time


def _format_duration(seconds: float) -> str:
    seconds = max(0, int(seconds))
    minutes, sec = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours}h{minutes:02d}m"
    if minutes:
        return f"{minutes}m{sec:02d}s"
    return f"{sec}s"


class ProgressBar:
    def __init__(self, label: str, total: int, *, width: int = 28, mode: str = "auto") -> None:
        self.label = label
        self.total = max(0, int(total))
        self.width = max(10, int(width))
        self.current = 0
        self.started_at = time.monotonic()
        self.lock = threading.Lock()
        normalized_mode = str(mode or "auto").lower()
        self.enabled = bool(self.total) and (
            normalized_mode == "on" or (normalized_mode == "auto" and sys.stderr.isatty())
        )

    def update(self, step: int = 1, suffix: str = "") -> None:
        if not self.enabled:
            return
        with self.lock:
            self.current = min(self.total, self.current + max(0, int(step)))
            elapsed = max(time.monotonic() - self.started_at, 1e-6)
            rate = self.current / elapsed if self.current else 0.0
            eta = (self.total - self.current) / rate if rate > 0 else 0.0
            fraction = self.current / self.total if self.total else 1.0
            filled = min(self.width, int(round(self.width * fraction)))
            bar = "#" * filled + "-" * (self.width - filled)
            detail = f" {suffix}" if suffix else ""
            sys.stderr.write(
                f"\r{self.label} [{bar}] {self.current}/{self.total} "
                f"elapsed={_format_duration(elapsed)} eta={_format_duration(eta)}{detail}"
            )
            sys.stderr.flush()

    def close(self) -> None:
        if not self.enabled:
            return
        with self.lock:
            sys.stderr.write("\n")
            sys.stderr.flush()
