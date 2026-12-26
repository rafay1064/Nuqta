"""Draw the Nuqta logo and every icon file from one description.

A nuqta is the diamond-shaped dot a reed pen leaves in Urdu calligraphy, and the
unit the height of each letter is measured in. Stacked one, two, three, the dots
are also a rising bar chart.

Run: python packaging/make_brand.py  (needs pillow, fonttools, brotli, uharfbuzz and the two font files)
"""

from __future__ import annotations

import io
import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
INK, PAPER, GOLD = "#1E2F66", "#F4F6FC", "#F0A52A"
R, PITCH_X, PITCH_Y, TURN = 60, 122, 119, 6  # dot radius, spacing, and the tilt of the pen
DOTS = [(col, row) for col in range(3) for row in range(col + 1)]


def centre(col: int, row: int) -> tuple[float, float]:
    return 256 + (col - 1) * PITCH_X, 256 + (1 - row) * PITCH_Y


def diamond(cx: float, cy: float, r: float = R) -> list[tuple[float, float]]:
    return [(cx + r * math.cos(math.radians(a - TURN)), cy + r * math.sin(math.radians(a - TURN))) for a in (0, 90, 180, 270)]


def path(points: list[tuple[float, float]]) -> str:
    return "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in points) + "Z"


def dots(light: str = PAPER) -> str:
    out = []
    for col, row in DOTS:
        fill = GOLD if (col, row) == (2, 2) else light
        out.append(f'<path d="{path(diamond(*centre(col, row), R - 5))}" fill="{fill}" stroke="{fill}" stroke-width="10" stroke-linejoin="round"/>')
    return "\n  ".join(out)


def icon_svg() -> str:
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" role="img" aria-label="Nuqta">\n  <rect width="512" height="512" rx="116" fill="{INK}"/>\n  {dots()}\n</svg>\n'


def draw(size: int, pad: float = 0.0) -> Image.Image:
    k = 4
    big = Image.new("RGBA", (size * k, size * k), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    inner = size * k * (1 - 2 * pad)
    s, o = inner / 512, size * k * pad
    d.rounded_rectangle([o, o, o + inner - 1, o + inner - 1], 116 * s, fill=INK)
    for col, row in DOTS:
        fill = GOLD if (col, row) == (2, 2) else PAPER
        pts = [(o + x * s, o + y * s) for x, y in diamond(*centre(col, row), R - 5)]
        d.polygon(pts, fill=fill)
        for i in range(4):  # round the corners the way the SVG stroke does
            d.line([pts[i], pts[(i + 1) % 4]], fill=fill, width=max(1, round(10 * s)))
            x, y = pts[i]
            d.ellipse([x - 5 * s, y - 5 * s, x + 5 * s, y + 5 * s], fill=fill)
    return big.resize((size, size), Image.LANCZOS)


def outline(font_file: str, text: str, axes: dict[str, float], size: float, urdu: bool = False) -> tuple[str, tuple[float, float, float, float]]:
    import uharfbuzz as hb
    from fontTools.pens.boundsPen import BoundsPen
    from fontTools.pens.svgPathPen import SVGPathPen
    from fontTools.pens.transformPen import TransformPen
    from fontTools.ttLib import TTFont
    from fontTools.varLib import instancer

    font = instancer.instantiateVariableFont(TTFont(font_file), axes)
    font.flavor = None
    raw = io.BytesIO()
    font.save(raw)
    face = hb.Face(raw.getvalue())
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    if urdu:
        buf.direction, buf.script, buf.language = "rtl", "Arab", "ur"
    hb.shape(hb.Font(face), buf)
    glyphs, order, k = font.getGlyphSet(), font.getGlyphOrder(), size / face.upem
    pen, box, x, y = SVGPathPen(glyphs, ntos=lambda v: f"{v:.1f}"), BoundsPen(glyphs), 0, 0
    for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
        t = (k, 0, 0, -k, (x + pos.x_offset) * k, -(y + pos.y_offset) * k)
        for target in (pen, box):
            glyphs[order[info.codepoint]].draw(TransformPen(target, t))
        x, y = x + pos.x_advance, y + pos.y_advance
    return pen.getCommands(), box.bounds


def wordmark(latin: str, nastaliq: str, ink: str, light: str) -> str:
    name, nb = outline(latin, "Nuqta", {"wght": 680, "wdth": 112}, 300)
    urdu, ub = outline(nastaliq, "نقطہ", {"wght": 500}, 200, urdu=True)
    x = 600
    ux = x + nb[2] + 70
    width = ux + (ub[2] - ub[0]) + 20
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:.0f} 512" role="img" aria-label="Nuqta">\n  <g><rect width="512" height="512" rx="116" fill="{INK}"/>\n  {dots()}</g>\n'
            f'  <path transform="translate({x - nb[0]:.1f} 352)" d="{name}" fill="{ink}"/>\n  <path transform="translate({ux - ub[0]:.1f} {352 - ub[3] + 6:.1f})" d="{urdu}" fill="{light}"/>\n</svg>\n')


if __name__ == "__main__":
    here = ROOT / "packaging"
    (here / "logo.svg").write_text(icon_svg(), encoding="utf-8")
    public = ROOT / "frontend" / "public"
    public.mkdir(parents=True, exist_ok=True)
    (public / "logo.svg").write_text(icon_svg(), encoding="utf-8")
    draw(512).save(here / "logo.png")
    draw(192).save(public / "icon-192.png")
    draw(512).save(public / "icon-512.png")
    draw(256).save(here / "icon.ico", sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])
    draw(1024, pad=0.09).save(here / "icon.icns")
    if len(sys.argv) == 3:
        (here / "logo-wordmark.svg").write_text(wordmark(sys.argv[1], sys.argv[2], "#141C33", "#8A6A1E"), encoding="utf-8")
        (here / "logo-wordmark-dark.svg").write_text(wordmark(sys.argv[1], sys.argv[2], "#EEF1FA", "#F0A52A"), encoding="utf-8")
