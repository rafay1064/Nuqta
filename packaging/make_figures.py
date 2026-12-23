"""Make the ten digits used in tables: Mona Sans shapes, all one width, so columns of numbers line up.

Mona Sans has its own fixed-width digits, but they are drawn in a code style (slashed zero, serifed one).
The licence reserves the name "Mona", so the result is called Nuqta Figures.

    python packaging/make_figures.py
"""
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "frontend/node_modules/@fontsource-variable/mona-sans/files/mona-sans-latin-standard-normal.woff2"
WIDTH = {400: 580, 600: 604, 700: 620}

for weight, width in WIDTH.items():
    font = instancer.instantiateVariableFont(TTFont(SOURCE), {"wght": weight, "wdth": 100})
    options = subset.Options(layout_features=[], name_IDs=[1, 2, 4, 6, 13, 14], notdef_outline=False)
    cut = subset.Subsetter(options)
    cut.populate(text="0123456789")
    cut.subset(font)
    glyf, hmtx, cmap = font["glyf"], font["hmtx"], font.getBestCmap()
    for code in range(0x30, 0x3A):
        name = cmap[code]
        glyph = glyf[name]
        glyph.recalcBounds(glyf)
        shift = round((width - (glyph.xMax - glyph.xMin)) / 2) - glyph.xMin
        glyph.coordinates.translate((shift, 0))
        glyph.recalcBounds(glyf)
        hmtx[name] = (width, glyph.xMin)
    for record in font["name"].names:
        if record.nameID in (1, 4, 6):
            record.string = "NuqtaFigures" if record.nameID == 6 else "Nuqta Figures"
    font.flavor = "woff2"
    out = ROOT / f"frontend/src/fonts/figures-{weight}.woff2"
    font.save(out)
    print(out.name, out.stat().st_size, "bytes")
