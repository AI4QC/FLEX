"""Small shared helpers for screening review-figure scripts."""

from __future__ import annotations

import os
from pathlib import Path

from PIL import ImageFont


MODEL_DISPLAY = {
    "claude": "Claude",
    "gemini": "Gemini",
    "gpt": "GPT",
    "minimax": "MiniMax",
    "qwen": "Qwen",
}


def repo_root_from_script() -> Path:
    return Path(__file__).resolve().parents[2]


def find_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    filename = "arialbd.ttf" if bold else "arial.ttf"
    dejavu = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    windows = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    candidates = [
        windows / filename,
        Path("/System/Library/Fonts/Supplemental") / ("Arial Bold.ttf" if bold else "Arial.ttf"),
        Path("/usr/share/fonts/truetype/dejavu") / dejavu,
        Path(dejavu),
    ]
    for candidate in candidates:
        try:
            return ImageFont.truetype(str(candidate), size=size)
        except OSError:
            continue
    return ImageFont.load_default()
