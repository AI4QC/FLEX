"""
Build the FLEX primary mark.

The letter F is formed by white dots on a deliberate grid, given small radius and
position variation so it reads as molecules rather than as a dot-matrix font. The
dim dots behind it are the project's real molecular space: every one is a row of
the stage-10 SMILES Transformer projection, normalized into the tile. Real points
that would collide with a letter dot are dropped so the F stays clean.

So the F is drawn, and the space around it is data. Dot density in the background
is a thinned sample and is not a faithful density map - this is a brand asset, not
a figure.

Usage (from repository root):

    python assets/logo/build_logo.py
"""

from __future__ import annotations

import argparse
import csv
import random
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PROJECTION = (
    ROOT
    / "Molecular_Space_Definition"
    / "outputs"
    / "space_analysis"
    / "stage_10_expanded_24327"
    / "data"
    / "st"
    / "smiles_transformer_projection.csv"
)
DEFAULT_OUT = ROOT / "assets" / "logo" / "flex-mark.svg"

SIZE = 256
MARGIN = 22
CORNER = 44
JITTER_SEED = 24327

TILE = "#0D6E63"
DOT_SPACE = "#2E8C81"
DOT_LETTER = "#FFFFFF"
NUMBER = "#7FD8CD"

# Letter-F stencil in the 256 coordinate space: stem, top bar, mid bar.
# Shifted +6/+5 off geometric centre on purpose. An F carries its ink in the top
# left, so a bbox-centred F reads as pushed up and left. This offset splits the
# difference between the bounding-box centre and the ink centre of mass.
F_STROKES = ((91, 109, 65, 205), (91, 178, 65, 81), (91, 160, 125, 141))
LETTER_SPACING = 7.5
LETTER_JITTER = 1.3
LETTER_RADIUS = (1.6, 2.4)
SPACE_RADIUS = 1.7

NUMBER_BOX = (34, 74, 42, 90)
TARGET_SPACE_DOTS = 260


def in_strokes(x: float, y: float, pad: float = 0.0) -> bool:
    return any(
        x0 - pad <= x <= x1 + pad and y0 - pad <= y <= y1 + pad
        for x0, x1, y0, y1 in F_STROKES
    )


def letter_dots() -> list[tuple[float, float, float]]:
    """Fill the F strokes with dots the same size as the background scatter.

    A jittered grid rather than a rigid one: at this dot size the F has to read
    from density, and a perfect lattice would read as a dot-matrix font instead of
    as molecules.
    """
    rng = random.Random(JITTER_SEED)
    xs = [x0 for x0, x1, y0, y1 in F_STROKES]
    dots = []
    x = min(xs)
    while x <= max(x1 for _, x1, _, _ in F_STROKES):
        y = min(y0 for _, _, y0, _ in F_STROKES)
        while y <= max(y1 for _, _, _, y1 in F_STROKES):
            if in_strokes(x, y):
                dots.append(
                    (
                        x + rng.uniform(-LETTER_JITTER, LETTER_JITTER),
                        y + rng.uniform(-LETTER_JITTER, LETTER_JITTER),
                        rng.uniform(*LETTER_RADIUS),
                    )
                )
            y += LETTER_SPACING
        x += LETTER_SPACING
    return dots


def load_points(path: Path) -> list[tuple[float, float]]:
    with path.open(encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    points = [
        (float(row["x"]), float(row["y"]))
        for row in rows
        if row.get("x") and row.get("y")
    ]
    if not points:
        raise RuntimeError(f"no x/y coordinates found in {path}")
    return points


def to_canvas(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    span = SIZE - 2 * MARGIN
    scale = min(span / (max(xs) - min(xs)), span / (max(ys) - min(ys)))
    # Flip y: projection space is y-up, SVG is y-down.
    return [
        (MARGIN + (x - min(xs)) * scale, SIZE - MARGIN - (y - min(ys)) * scale)
        for x, y in points
    ]


def build_svg(projection: Path) -> tuple[str, dict[str, int]]:
    letters = letter_dots()
    canvas = to_canvas(load_points(projection))

    x0, x1, y0, y1 = NUMBER_BOX
    keep = []
    for x, y in canvas:
        if x0 <= x <= x1 and y0 <= y <= y1:
            continue
        if in_strokes(x, y, pad=3.0):
            continue
        keep.append((x, y))

    step = max(1, len(keep) // TARGET_SPACE_DOTS)
    space = keep[::step]

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {SIZE} {SIZE}"'
        ' role="img" aria-label="FLEX">',
        "<title>FLEX</title>",
        f'<rect x="0" y="0" width="{SIZE}" height="{SIZE}" rx="{CORNER}" fill="{TILE}"/>',
    ]
    for x, y in space:
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{SPACE_RADIUS}" fill="{DOT_SPACE}"/>')
    for x, y, r in letters:
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" fill="{DOT_LETTER}"/>')
    parts.append(
        '<text x="42" y="80" font-family="Helvetica Neue, Helvetica, Arial, sans-serif"'
        f' font-size="34" font-weight="500" fill="{NUMBER}">9</text>'
    )
    parts.append("</svg>")

    stats = {
        "molecules_in_projection": len(canvas),
        "background_dots_drawn": len(space),
        "letter_dots_drawn": len(letters),
    }
    return "\n".join(parts) + "\n", stats


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--projection", type=Path, default=DEFAULT_PROJECTION)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()

    svg, stats = build_svg(args.projection)
    args.out.write_text(svg, encoding="utf-8")
    print(f"wrote {args.out}")
    for key, value in stats.items():
        print(f"  {key}: {value}")


if __name__ == "__main__":
    main()
