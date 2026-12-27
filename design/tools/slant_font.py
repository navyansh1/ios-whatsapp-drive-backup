import math
from fontTools.ttLib import TTFont
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.subset import Subsetter, Options
f = TTFont("Anton.ttf")
o = Options(); o.layout_features = ["kern", "liga", "mark", "ccmp"]; o.name_IDs = ["*"]; o.notdef_outline = True
s = Subsetter(o); s.populate(unicodes=[*range(0x20, 0x180), *range(0x2010, 0x2027), 0x2032, 0x20AC, 0x20B9, 0x2122, 0x2212]); s.subset(f)
angle, glyphs = math.radians(9), f.getGlyphSet(); made = {}
for name in f.getGlyphOrder():
    pen = TTGlyphPen(None); from fontTools.pens.recordingPen import DecomposingRecordingPen
    flat = DecomposingRecordingPen(glyphs); glyphs[name].draw(flat); flat.replay(TransformPen(pen, (1, 0, math.tan(angle), 1, 0, 0))); made[name] = pen.glyph()
for name, g in made.items():
    f["glyf"][name] = g; g.recalcBounds(f["glyf"])
    f["hmtx"][name] = (f["hmtx"][name][0], getattr(g, "xMin", 0) or 0)       # keeps each letter where it was
for t in ("fpgm", "prep", "cvt ", "gasp", "hdmx", "DSIG"):
    if t in f: del f[t]
f["post"].italicAngle = -9
for r in f["name"].names:
    if r.nameID in (1, 4, 16): r.string = "My Attic Display"
    if r.nameID == 6: r.string = "MyAtticDisplay"
    if r.nameID in (2, 17): r.string = "Regular"
f.save("MyAtticDisplay.ttf"); f.flavor = "woff2"; f.save("my-attic-display.woff2"); print("glyphs", len(made))
