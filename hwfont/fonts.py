"""Find a font with broad Unicode coverage for printing reference characters."""
import os
from pathlib import Path

CANDIDATES = [
    "/Library/Fonts/Arial Unicode.ttf",
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",
    "C:/Windows/Fonts/seguisym.ttf",
    "C:/Windows/Fonts/arial.ttf",
]


def find_unicode_font():
    env = os.environ.get("HWFONT_UNICODE_FONT")
    for p in ([env] if env else []) + CANDIDATES:
        if p and Path(p).exists():
            return p
    raise FileNotFoundError(
        "No Unicode font found. Set HWFONT_UNICODE_FONT to a .ttf with math symbols (for example DejaVuSans.ttf).")
