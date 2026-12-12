import sys
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_TICK_LABEL_POSITION

OUT = sys.argv[1]
INK = RGBColor(0x14, 0x21, 0x3D)
AMBER = RGBColor(0xE0, 0x8E, 0x0B)
TEAL = RGBColor(0x1B, 0x7F, 0x79)
RED = RGBColor(0xB2, 0x3A, 0x48)
GREY = RGBColor(0x5B, 0x63, 0x70)
TINT = RGBColor(0xEE, 0xF1, 0xF5)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
HEAD, BODY = "Cambria", "Calibri"

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
BLANK = prs.slide_layouts[6]


def text(slide, x, y, w, h, runs, size=14, color=INK, bold=False, font=BODY,
         align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, space_after=4):
    """runs: str, or list of paragraphs; each paragraph a str or list of (text, opts) tuples."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    for m in ("margin_left", "margin_right", "margin_top", "margin_bottom"):
        setattr(tf, m, 0)
    paras = runs if isinstance(runs, list) else [runs]
    for i, p in enumerate(paras):
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        para.alignment = align
        para.space_after = Pt(space_after)
        for t, o in ([(p, {})] if isinstance(p, str) else p):
            r = para.add_run()
            r.text = t
            f = r.font
            f.name = o.get("font", font)
            f.size = Pt(o.get("size", size))
            f.bold = o.get("bold", bold)
            f.italic = o.get("italic", False)
            f.color.rgb = o.get("color", color)
            if "base" in o:
                r._r.get_or_add_rPr().set("baseline", str(o["base"]))
    return tb


def card(slide, x, y, w, h, fill=TINT):
    s = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    s.adjustments[0] = 0.06
    s.fill.solid()
    s.fill.fore_color.rgb = fill
    s.line.fill.background()
    s.shadow.inherit = False
    return s


def table(slide, x, y, w, rows, col_w, size=13, bold_rows=(), hl_col=None):
    nr, nc = len(rows), len(rows[0])
    shp = slide.shapes.add_table(nr, nc, Inches(x), Inches(y), Inches(w), Inches(0.36 * nr))
    tbl = shp.table
    for j, cw in enumerate(col_w):
        tbl.columns[j].width = Inches(cw)
    for i, row in enumerate(rows):
        tbl.rows[i].height = Inches(0.36)
        for j, val in enumerate(row):
            c = tbl.cell(i, j)
            c.margin_left = c.margin_right = Inches(0.08)
            c.margin_top = c.margin_bottom = Inches(0.03)
            c.vertical_anchor = MSO_ANCHOR.MIDDLE
            c.fill.solid()
            c.fill.fore_color.rgb = INK if i == 0 else (TINT if i % 2 == 0 else WHITE)
            tf = c.text_frame
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.LEFT if j == 0 else PP_ALIGN.RIGHT
            r = p.add_run()
            r.text = val
            r.font.name, r.font.size = BODY, Pt(size)
            r.font.bold = i == 0 or i in bold_rows or (hl_col is not None and j == hl_col and i > 0)
            r.font.color.rgb = WHITE if i == 0 else (TEAL if hl_col is not None and j == hl_col else INK)
    return tbl


def title(slide, t, sub):
    text(slide, 0.6, 0.4, 12.1, 0.8, t, size=32, bold=True, font=HEAD)
    text(slide, 0.6, 1.12, 12.1, 0.4, sub, size=16, color=GREY)


def footer(slide, src):
    text(slide, 0.6, 6.95, 12.1, 0.35, src, size=10, color=GREY)


# ---------------- Slide 1: margin calibration ----------------
s = prs.slides.add_slide(BLANK)
title(s, "Calibration 1: reproducing the >4.5 dB margin gain",
      "Rebuilt from device-level losses in Wang et al. [5], checked against Cullen et al. [3], Fig. 2c")

# Model card (left)
card(s, 0.6, 1.75, 5.6, 2.55)
text(s, 0.85, 1.92, 5.1, 2.3, [
    [("Model", {"bold": True, "size": 18, "font": HEAD})],
    [("margin = P", {}), ("line", {"base": -25000}), (" − L", {}), ("TX", {"base": -25000}), (" − L", {}),
     ("RX", {"base": -25000}), (" − S(r)", {})],
    [("L", {}), ("TX", {"base": -25000}), (" = 12.22 dB + 0.10 dB × (N − 1)", {})],
    [("L", {}), ("RX", {"base": -25000}), (" = 1.82 dB + 0.10 dB × (N − 1)", {})],
    [("S(r) = −22.37 dBm + 10·log", {}), ("10", {"base": -25000}), ("(r / 16 Gb/s)", {})],
    [("N = rings per bus (16 / 11 / 8). Each line passes N − 1 other rings off resonance.",
      {"size": 13, "color": GREY})],
], size=15, space_after=6)

# What goes in (left, lower)
text(s, 0.6, 4.5, 5.6, 2.3, [
    [("Where each term comes from", {"bold": True, "size": 16, "font": HEAD})],
    [("Fixed TX: ", {"bold": True}), ("couplers, (de-)interleavers, propagation and the 6.45 dB modulation "
      "penalty at 1.3 Vpp ([3] §2); itemized in [5] Table I", {})],
    [("Ring loss: ", {"bold": True}), ("0.10 dB per off-resonance ring, measured ([5] Table I)", {})],
    [("Sensitivity: ", {"bold": True}), ("BER 10", {}), ("−12", {"base": 30000}), (", −19.36 dBm at 32 Gb/s ([5] p. 1588)", {})],
], size=13, space_after=5)

# Results table (right top)
text(s, 6.65, 1.75, 6.1, 0.4, "Model vs. paper", size=16, bold=True, font=HEAD)
table(s, 6.65, 2.15, 6.1, [
    ["Comb state", "N", "L_TX (dB)", "L_RX (dB)", "Margin (ours)", "Margin [3]"],
    ["100 GHz, 64×16G", "16", "13.72", "3.32", "2.33 dB", "2.32 dB"],
    ["200 GHz, 42×24G", "11", "13.22", "2.82", "4.57 dB", "4.56 dB"],
    ["300 GHz, 32×32G", "8", "12.92", "2.52", "6.92 dB", "6.91 dB"],
], [1.55, 0.35, 0.95, 0.95, 1.3, 1.0], size=13, hl_col=4)
text(s, 6.65, 3.68, 6.1, 0.3, "Agreement within 0.01 dB (rounding of the 6.45 dB penalty).",
     size=12, color=GREY)

# Decomposition chart (right bottom)
cd = CategoryChartData()
cd.categories = ["Stronger comb lines", "Fewer rings on bus", "RX needs more power", "Net gain"]
cd.add_series("dB", (6.00, 1.60, -3.01, 4.59))
gf = s.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(6.65), Inches(4.1), Inches(6.1), Inches(2.75), cd)
ch = gf.chart
ch.has_legend = False
ch.has_title = True
ch.chart_title.text_frame.text = "Where the 300 vs. 100 GHz gain comes from (dB)"
tr = ch.chart_title.text_frame.paragraphs[0].runs[0].font
tr.size, tr.bold, tr.name, tr.color.rgb = Pt(14), True, HEAD, INK
plot = ch.plots[0]
plot.gap_width = 60
plot.has_data_labels = True
dl = plot.data_labels
dl.number_format, dl.number_format_is_linked = '+0.00;−0.00', False
dl.position = XL_LABEL_POSITION.OUTSIDE_END
dl.font.size, dl.font.name, dl.font.color.rgb = Pt(12), BODY, INK
plot.series[0].invert_if_negative = False
for i, col in enumerate([TEAL, TEAL, RED, AMBER]):
    pt = plot.series[0].points[i]
    pt.format.fill.solid()
    pt.format.fill.fore_color.rgb = col
ca = ch.category_axis
ca.reverse_order = True
ca.tick_label_position = XL_TICK_LABEL_POSITION.LOW
ca.tick_labels.font.size, ca.tick_labels.font.name = Pt(12), BODY
ca.tick_labels.font.color.rgb = INK
ca.format.line.color.rgb = GREY
va = ch.value_axis
va.minimum_scale, va.maximum_scale = -4, 8
va.has_major_gridlines = False
va.visible = False

footer(s, "[3] M. Cullen et al., CLEO 2026, STh4A.1, Fig. 2c, p. 2.   "
          "[5] Y. Wang et al., IEEE TCPMT 15, 1581 (2025), Table I, p. 1588.   "
          "Script: link_budget.py")
s.notes_slide.notes_text_frame.text = (
    "Calibration of the physical layer. We rebuild Cullen's link budget from the itemized device losses in "
    "Wang Table I, swapping in Cullen's 1.3 Vpp modulation penalty (6.45 dB) for Wang's 0.8 Vpp value (7.29 dB). "
    "Ring off-resonance loss is 0.10 dB per ring, and a line passes N-1 rings per bus. Receiver sensitivity "
    "scales as 10log10 of bit rate, which reproduces Cullen's -20.61 and -19.36 dBm exactly. "
    "The model matches all three margins to 0.01 dB. The 4.59 dB gain decomposes into +6.00 dB stronger "
    "weakest comb line, +1.60 dB less ring loss, and -3.01 dB higher receiver power needed at 32 Gb/s.")

# ---------------- Slide 2: laser power ----------------
s = prs.slides.add_slide(BLANK)
title(s, "Calibration 2: the margin gain cuts laser power 2.7×",
      "Hand calculation of wall-plug laser power for one >1 Tb/s link; method validated against [5] Table II")

# Process flow: 4 steps
steps = [("1", "Line power", "P_min + 2 dB design margin"),
         ("2", "Comb power", "× number of lines (64 / 42 / 32)"),
         ("3", "Pump power", "÷ conversion efficiency η\n(33.6 / 48.1 / 63.6 %, [3] Fig. 1a)"),
         ("4", "Wall-plug", "÷ pump WPE 35 % ([5] p. 1589)")]
x0, gap = 0.6, 0.233
wbox = (12.15 - 3 * gap) / 4
for i, (n, h, d) in enumerate(steps):
    x = x0 + i * (wbox + gap)
    card(s, x, 1.75, wbox, 1.55)
    c = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x + 0.2), Inches(1.92), Inches(0.5), Inches(0.5))
    c.fill.solid(); c.fill.fore_color.rgb = AMBER; c.line.fill.background(); c.shadow.inherit = False
    ctf = c.text_frame
    ctf.margin_left = ctf.margin_right = ctf.margin_top = ctf.margin_bottom = 0
    cp = ctf.paragraphs[0]; cp.alignment = PP_ALIGN.CENTER
    cr = cp.add_run(); cr.text = n
    cr.font.size, cr.font.bold, cr.font.name, cr.font.color.rgb = Pt(16), True, BODY, INK
    text(s, x + 0.85, 1.97, wbox - 1.0, 0.45, h, size=17, bold=True, font=HEAD, anchor=MSO_ANCHOR.MIDDLE)
    text(s, x + 0.2, 2.55, wbox - 0.4, 0.75, d, size=13, color=GREY)
    if i < 3:
        a = s.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(x + wbox + 0.02), Inches(2.4),
                               Inches(gap - 0.04), Inches(0.25))
        a.fill.solid(); a.fill.fore_color.rgb = GREY; a.line.fill.background(); a.shadow.inherit = False

# Results table (left)
text(s, 0.6, 3.6, 7.4, 0.4, "Minimum laser power for one link", size=16, bold=True, font=HEAD)
table(s, 0.6, 4.0, 7.4, [
    ["Comb state", "Line power", "Comb", "Pump", "Wall-plug", "Energy/bit"],
    ["100 GHz, 64×16G", "0.465 mW", "29.7 mW", "88.5 mW", "253 mW", "0.247 pJ/b"],
    ["200 GHz, 42×24G", "0.553 mW", "23.2 mW", "48.3 mW", "138 mW", "0.137 pJ/b"],
    ["300 GHz, 32×32G", "0.643 mW", "20.6 mW", "32.3 mW", "92 mW", "0.090 pJ/b"],
], [1.8, 1.15, 1.0, 1.05, 1.15, 1.25], size=13, hl_col=4)
text(s, 0.6, 5.55, 7.4, 1.3, [
    [("Lower bound: ", {"bold": True}), ("assumes a flat comb with all power in the used lines. "
      "The real comb is not flat (only 19 of the 300 GHz lines lie within 3 dB, [3] Fig. 1a), so the real pump is higher.", {})],
    [("Assumed: ", {"bold": True}), ("2 dB design margin ([5] uses 0 dB) and 35 % pump WPE.", {})],
], size=13, space_after=5)

# Stat callouts (right)
card(s, 8.4, 3.6, 4.35, 1.55)
text(s, 8.65, 3.68, 3.9, 0.85, "2.7×", size=44, bold=True, color=TEAL, font=HEAD)
text(s, 8.65, 4.5, 3.9, 0.6, "less pump power at 300 GHz than at 100 GHz (4.4 dB, consistent with the 4.59 dB margin gain)",
     size=12, color=INK)
card(s, 8.4, 5.3, 4.35, 1.55)
text(s, 8.65, 5.42, 3.9, 0.75, "148 fJ/b", size=40, bold=True, color=AMBER, font=HEAD)
text(s, 8.65, 6.15, 3.9, 0.6, "Same method on [5]'s inputs (−1.49 dBm/line, 15 % WPE) gives 147.8 fJ/b, matching its Table II",
     size=12, color=INK)

footer(s, "[3] Cullen et al., CLEO 2026, Fig. 1a (p. 1), Fig. 2c (p. 2).   "
          "[5] Wang et al., IEEE TCPMT 2025, Table II (p. 1588), comb WPE (p. 1589).   Script: link_budget.py")
s.notes_slide.notes_text_frame.text = (
    "Laser power hand calculation. Start from the minimum power per line from the calibrated budget, add a 2 dB "
    "design margin, multiply by the number of lines, divide by Cullen's measured conversion efficiency, then by "
    "a 35% pump wall-plug efficiency from Wang. The 300 GHz state needs 2.7x less pump than 100 GHz. "
    "This is a lower bound because the real comb is not flat. As a check, the same method applied to Wang's own "
    "inputs reproduces his 148 fJ/b comb-generation energy. Pump power is not reported in Cullen, so this is "
    "the quantity power steering in design P would reduce.")

# Mac PowerPoint ignores a negative point's fill unless the point itself says invertIfNegative=0
from lxml import etree
from pptx.oxml.ns import qn
for sl in prs.slides:
    for shp in sl.shapes:
        if shp.has_chart:
            for d in shp.chart._chartSpace.iter(qn("c:dPt")):
                if d.find(qn("c:invertIfNegative")) is None:
                    e = etree.SubElement(d, qn("c:invertIfNegative")); e.set("val", "0")
                    d.remove(e); d.find(qn("c:idx")).addnext(e)
prs.save(OUT)
print("saved", OUT)
