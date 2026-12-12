"""Builds 'E6488 Simulation Results.pdf': charts (inline SVG) + explanations, from results/*.csv.
Run: python3 report/make_report.py   (then Chrome headless prints report.html to PDF; see bottom)."""
import csv, math, os, sys, html, subprocess
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
RES = os.path.join(ROOT, "results")
sys.path.insert(0, os.path.join(ROOT, "power"))
import power_steering as ps
import rate_steering as rs

# ---------------- colours (reference categorical palette, fixed order; colour follows the design) ----------------
COL = {"E": "#257de0", "O-A": "#f47230", "O-B": "#00b894", "P1": "#f2a600", "P2": "#ee7fac", "O0": "#6a4ce2"}
COL.update({"sym": "#1757ac", "asym": "#84b9f3", "nost": "#9a9a9a", "st": "#d6336c", "O0-R": "#ec4647", "P2f": "#8a1c46"})
INK, INK2, GRID, SURF = "#191919", "#666666", "#e6e6e6", "#ffffff"
RAMP = {"hi": "#1757ac", "mid": "#338ced", "lo": "#84b9f3", "none": "#c8c8c8"}
DNAME = {"E": "E: electrical", "O-A": "O-A: OCS, conventional", "O-B": "O-B: OCS, rates adapt",
         "P1": "P1: OCS + steering", "P2": "P2: steering, no OCS", "O0": "O0: optical, no OCS, no steering"}
WL = {"halo_cubic": "Halo cubic", "halo_elongX": "Halo elong. X", "halo_elongZ": "Halo elong. Z", "fft3d": "FFT3D"}


def esc(s): return html.escape(str(s))


def nice_ticks(lo, hi, n=5):
    span = hi - lo
    step = 10 ** math.floor(math.log10(span / n))
    for m in (1, 2, 2.5, 5, 10):
        if span / (step * m) <= n:
            step *= m
            break
    t = math.floor(lo / step) * step
    out = []
    while True:
        out.append(round(t, 10))
        if t >= hi - 1e-9:
            break
        t += step
    return out


def fmt(v, d=2):
    return f"{v:.{d}f}"


def bar_path(x, y0, w, y1, r=3):
    """Vertical bar from baseline y0 up to y1, top corners rounded."""
    h = y0 - y1
    r = min(r, w / 2, abs(h))
    if h <= 0:
        return ""
    return (f"M{x:.1f},{y0:.1f} L{x:.1f},{y1 + r:.1f} Q{x:.1f},{y1:.1f} {x + r:.1f},{y1:.1f} "
            f"L{x + w - r:.1f},{y1:.1f} Q{x + w:.1f},{y1:.1f} {x + w:.1f},{y1 + r:.1f} L{x + w:.1f},{y0:.1f} Z")


def legend(items, x, y, maxw=680):
    out, cx, cy = [], x, y
    for name, col, kind in items:
        wtxt = 7 * len(name) + 26
        if cx + wtxt > x + maxw:
            cx, cy = x, cy + 18
        if kind == "line":
            out.append(f'<line x1="{cx}" y1="{cy - 4}" x2="{cx + 16}" y2="{cy - 4}" stroke="{col}" stroke-width="2.5"/>')
        elif kind == "dash":
            out.append(f'<line x1="{cx}" y1="{cy - 4}" x2="{cx + 16}" y2="{cy - 4}" stroke="{col}" stroke-width="2" stroke-dasharray="5 3"/>')
        else:
            out.append(f'<rect x="{cx + 3}" y="{cy - 10}" width="11" height="11" rx="2" fill="{col}"/>')
        out.append(f'<text x="{cx + 21}" y="{cy}" class="lg">{esc(name)}</text>')
        cx += wtxt
    return "".join(out), cy


def svg_open(w, h):
    return (f'<svg viewBox="0 0 {w} {h}" width="100%" xmlns="http://www.w3.org/2000/svg" '
            f'font-family="Helvetica, Arial, sans-serif">'
            '<style>.tk{font-size:11px;fill:#666}.lg{font-size:11.5px;fill:#191919}.vl{font-size:10px;fill:#191919;paint-order:stroke;stroke:#fff;stroke-width:3px;stroke-linejoin:round}'
            '.ax{font-size:11.5px;fill:#191919}.gl{font-size:12px;fill:#191919;font-weight:600}</style>')


def grouped_bars(groups, series, vals, ylab, w=720, h=330, dec=2, ymax=None, refs=(), legend_items=None, note_missing="n/a", ymin=0.0):
    """groups: list of labels; series: list of keys (colour from COL); vals[g][s] (None = missing)."""
    L, R, T, B = 62, 14, 40, 46
    pw, ph = w - L - R, h - T - B
    allv = [v for g in vals for v in g if v is not None and not math.isnan(v)]
    top = ymax or max(allv + [r[0] for r in refs]) * 1.12
    ticks = nice_ticks(ymin, top)
    top = ticks[-1]
    bot = ticks[0]
    ys = lambda v: T + ph - (v - bot) / (top - bot) * ph
    o = [svg_open(w, h)]
    for t in ticks:
        o.append(f'<line x1="{L}" x2="{L + pw}" y1="{ys(t):.1f}" y2="{ys(t):.1f}" stroke="{GRID}"/>'
                 f'<text x="{L - 6}" y="{ys(t) + 4:.1f}" text-anchor="end" class="tk">{t:g}</text>')
    o.append(f'<text transform="translate(14,{T + ph / 2}) rotate(-90)" text-anchor="middle" class="ax">{esc(ylab)}</text>')
    gw = pw / len(groups)
    bw = min(34, (gw - 18) / len(series) - 2)
    for gi, g in enumerate(groups):
        gx = L + gi * gw + (gw - len(series) * (bw + 2)) / 2
        for si, s in enumerate(series):
            v = vals[gi][si]
            x = gx + si * (bw + 2)
            if v is None or (isinstance(v, float) and math.isnan(v)):
                o.append(f'<text x="{x + bw / 2:.1f}" y="{T + ph - 4}" text-anchor="middle" class="vl" fill="#666">{note_missing}</text>')
                continue
            if v >= 0:
                o.append(f'<path d="{bar_path(x, ys(0), bw, ys(min(v, top)))}" fill="{COL[s]}"/>')
                o.append(f'<text x="{x + bw / 2:.1f}" y="{ys(min(v, top)) - 4:.1f}" text-anchor="middle" class="vl">{v:.{dec}f}</text>')
            else:
                o.append(f'<rect x="{x:.1f}" y="{ys(0):.1f}" width="{bw:.1f}" height="{ys(v) - ys(0):.1f}" rx="2" fill="{COL[s]}"/>')
                o.append(f'<text x="{x + bw / 2:.1f}" y="{ys(v) + 12:.1f}" text-anchor="middle" class="vl">{v:.{dec}f}</text>')
        o.append(f'<text x="{L + gi * gw + gw / 2:.1f}" y="{T + ph + 18}" text-anchor="middle" class="gl">{esc(g)}</text>')
    for val, lab in refs:
        o.append(f'<line x1="{L}" x2="{L + pw}" y1="{ys(val):.1f}" y2="{ys(val):.1f}" stroke="{INK}" stroke-width="1.2" stroke-dasharray="5 3"/>'
                 '')
    o.append(f'<line x1="{L}" x2="{L + pw}" y1="{ys(0):.1f}" y2="{ys(0):.1f}" stroke="{INK2}"/>')
    if legend_items != "none":
        lg, _ = legend(legend_items or [(DNAME[s], COL[s], "box") for s in series], L, 16)
        o.append(lg)
    o.append("</svg>")
    return "".join(o)


def line_chart(series, xlab, ylab, w=720, h=320, logx=False, logy=False, xr=None, yr=None, hlines=(), vlines=(),
               end_labels=True, legend_items=None, xticks=None, yticks=None, xfmt="{:g}", yfmt="{:g}"):
    """series: list of (name, colour, [(x,y)], style) style in {'line','dash'}."""
    L, R, T, B = 62, 150 if end_labels else 18, 40, 46
    pw, ph = w - L - R, h - T - B
    xs = [p[0] for s in series for p in s[2]]
    yv = [p[1] for s in series for p in s[2]] + [hl[0] for hl in hlines]
    x0, x1 = xr or (min(xs), max(xs))
    y0, y1 = yr or (0, max(yv) * 1.1)
    tx = (lambda v: math.log10(v)) if logx else (lambda v: v)
    ty = (lambda v: math.log10(v)) if logy else (lambda v: v)
    X = lambda v: L + (tx(v) - tx(x0)) / (tx(x1) - tx(x0)) * pw
    Y = lambda v: T + ph - (ty(v) - ty(y0)) / (ty(y1) - ty(y0)) * ph
    o = [svg_open(w, h)]
    yt = yticks or ([10 ** k for k in range(math.ceil(math.log10(y0)), math.floor(math.log10(y1)) + 1)] if logy else nice_ticks(y0, y1))
    xt = xticks or ([10 ** k for k in range(math.ceil(math.log10(x0)), math.floor(math.log10(x1)) + 1)] if logx else nice_ticks(x0, x1))
    for t in yt:
        if y0 <= t <= y1:
            o.append(f'<line x1="{L}" x2="{L + pw}" y1="{Y(t):.1f}" y2="{Y(t):.1f}" stroke="{GRID}"/>'
                     f'<text x="{L - 6}" y="{Y(t) + 4:.1f}" text-anchor="end" class="tk">{yfmt.format(t)}</text>')
    for t in xt:
        if x0 <= t <= x1:
            o.append(f'<text x="{X(t):.1f}" y="{T + ph + 16}" text-anchor="middle" class="tk">{xfmt.format(t)}</text>'
                     f'<line x1="{X(t):.1f}" x2="{X(t):.1f}" y1="{T + ph}" y2="{T + ph + 4}" stroke="{INK2}"/>')
    o.append(f'<line x1="{L}" x2="{L + pw}" y1="{T + ph}" y2="{T + ph}" stroke="{INK2}"/>')
    o.append(f'<text x="{L + pw / 2}" y="{h - 8}" text-anchor="middle" class="ax">{esc(xlab)}</text>')
    o.append(f'<text transform="translate(14,{T + ph / 2}) rotate(-90)" text-anchor="middle" class="ax">{esc(ylab)}</text>')
    for val, lab, col in hlines:
        o.append(f'<line x1="{L}" x2="{L + pw}" y1="{Y(val):.1f}" y2="{Y(val):.1f}" stroke="{col}" stroke-width="2" stroke-dasharray="6 3"/>')
        if end_labels:
            o.append(f'<text x="{L + pw + 6}" y="{Y(val) + 4:.1f}" class="lg">{esc(lab)}</text>')
    for val, lab in vlines:
        o.append(f'<line x1="{X(val):.1f}" x2="{X(val):.1f}" y1="{T}" y2="{T + ph}" stroke="{INK2}" stroke-width="1" stroke-dasharray="3 3"/>'
                 f'<text x="{X(val) + 4:.1f}" y="{T + 11}" class="vl">{esc(lab)}</text>')
    series = [(n, c, [(x, y) for x, y in pts if not math.isnan(y)], st) for n, c, pts, st in series]
    labs = sorted(((Y(pts[-1][1]) + 4, name) for name, col, pts, style in series), key=lambda t: t[0])
    placed, last = {}, -1e9
    for yy, name in labs:
        yy = max(yy, last + 13); placed[name] = yy; last = yy
    for name, col, pts, style in series:
        d = " ".join(f"{'M' if i == 0 else 'L'}{X(x):.1f},{Y(y):.1f}" for i, (x, y) in enumerate(pts))
        dash = ' stroke-dasharray="6 3"' if style == "dash" else ""
        o.append(f'<path d="{d}" fill="none" stroke="{col}" stroke-width="2.2"{dash}/>')
        if len(pts) <= 12:
            for x, y in pts:
                o.append(f'<circle cx="{X(x):.1f}" cy="{Y(y):.1f}" r="4" fill="{col}" stroke="{SURF}" stroke-width="1.5"/>')
        if end_labels:
            yy = placed[name]
            o.append(f'<text x="{L + pw + 6}" y="{yy:.1f}" class="lg">{esc(name)}</text>')
    if legend_items:
        lg, _ = legend(legend_items, L, 16)
        o.append(lg)
    o.append("</svg>")
    return "".join(o)


def stacked_h(rows, comps, xlab, w=720, h=300):
    """rows: list of (label, {comp: value}); comps: list of (key, name, colour)."""
    L, R, T, B = 150, 60, 44, 40
    pw = w - L - R
    tot = max(sum(r[1].values()) for r in rows)
    top = nice_ticks(0, tot * 1.05)[-1]
    X = lambda v: L + v / top * pw
    rh = (h - T - B) / len(rows)
    o = [svg_open(w, h)]
    for t in nice_ticks(0, top):
        o.append(f'<line x1="{X(t):.1f}" x2="{X(t):.1f}" y1="{T}" y2="{h - B}" stroke="{GRID}"/>'
                 f'<text x="{X(t):.1f}" y="{h - B + 15}" text-anchor="middle" class="tk">{t:g}</text>')
    o.append(f'<text x="{L + pw / 2}" y="{h - 6}" text-anchor="middle" class="ax">{esc(xlab)}</text>')
    for i, (lab, parts) in enumerate(rows):
        y = T + i * rh + rh * 0.18
        bh = rh * 0.64
        x = L
        o.append(f'<text x="{L - 8}" y="{y + bh / 2 + 4:.1f}" text-anchor="end" class="gl">{esc(lab)}</text>')
        for k, name, col in comps:
            v = parts.get(k, 0)
            if v <= 0:
                continue
            wv = X(v) - L
            o.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{max(wv - 2, 0.8):.1f}" height="{bh:.1f}" rx="2" fill="{col}"/>')
            if wv > 34:
                tc = "#ffffff" if col in ("#1757ac", "#666666", "#6a4ce2", "#257de0") else INK
                o.append(f'<text x="{x + wv / 2 - 1:.1f}" y="{y + bh / 2 + 4:.1f}" text-anchor="middle" font-size="10" fill="{tc}">{v:.1f}</text>')
            x += wv
        o.append(f'<text x="{x + 6:.1f}" y="{y + bh / 2 + 4:.1f}" class="gl">{sum(parts.values()):.1f} W</text>')
    lg, _ = legend([(n, c, "box") for _, n, c in comps], L, 18, maxw=w - L - 10)
    o.append(lg + "</svg>")
    return "".join(o)


def comb_chart(spacing, n_used, rates, nr, w=720, h=300):
    rows = [r for r in csv.DictReader(open(os.path.join(ROOT, "inputs", "comb_lines_cleaned.csv"))) if int(r["state_GHz"]) == spacing]
    pump = [(float(r["wavelength_nm"]), float(r["power_dBm"])) for r in rows if int(r["index_from_pump"]) == 0][0]
    pts = sorted((float(r["wavelength_nm"]), float(r["power_dBm"])) for r in rows if int(r["index_from_pump"]) != 0)
    lfix = ps.L_TX0 + ps.L_RX0 + 2 * ps.OIL * (nr - 1) + ps.L_EXTRA
    need = {r: rs.S(r) + lfix + ps.OCS_MEAN + ps.M_DESIGN for r in rates}
    used = set(sorted(pts, key=lambda t: -t[1])[:n_used])
    L, R, T, B = 56, 150, 40, 44
    pw, ph = w - L - R, h - T - B
    x0, x1 = pts[0][0] - 3, pts[-1][0] + 3
    y0, y1 = -14, 20
    X = lambda v: L + (v - x0) / (x1 - x0) * pw
    Y = lambda v: T + ph - (v - y0) / (y1 - y0) * ph
    o = [svg_open(w, h)]
    for t in range(-12, 21, 4):
        o.append(f'<line x1="{L}" x2="{L + pw}" y1="{Y(t):.1f}" y2="{Y(t):.1f}" stroke="{GRID}"/>'
                 f'<text x="{L - 6}" y="{Y(t) + 4:.1f}" text-anchor="end" class="tk">{t}</text>')
    for t in range(int(x0 // 10 * 10) + 10, int(x1) + 1, 10):
        o.append(f'<text x="{X(t):.1f}" y="{T + ph + 16}" text-anchor="middle" class="tk">{t}</text>')
    bw = max(2.5, pw / len(pts) * 0.6)
    hi, mid, lo = sorted(rates, reverse=True)
    for wl, p in pts:
        cls = "hi" if p >= need[hi] else "mid" if p >= need[mid] else "lo" if p >= need[lo] else "none"
        col = RAMP[cls]
        yb, yt = Y(y0), Y(p)
        o.append(f'<rect x="{X(wl) - bw / 2:.1f}" y="{yt:.1f}" width="{bw:.1f}" height="{yb - yt:.1f}" rx="1.5" fill="{col}"'
                 + ('' if (wl, p) in used else ' stroke="#191919" stroke-width="1" stroke-dasharray="2 1.5"') + '/>')
    o.append(f'<rect x="{X(pump[0]) - bw / 2:.1f}" y="{Y(pump[1]):.1f}" width="{bw:.1f}" height="{Y(y0) - Y(pump[1]):.1f}" rx="1.5" fill="none" stroke="#666" stroke-width="1.2"/>'
             f'<text x="{X(pump[0]) + bw:.1f}" y="{Y(pump[1]) + 10:.1f}" class="vl">pump (not a data line)</text>')
    for r in rates:
        o.append(f'<line x1="{L}" x2="{L + pw}" y1="{Y(need[r]):.1f}" y2="{Y(need[r]):.1f}" stroke="{INK}" stroke-width="1" stroke-dasharray="5 3"/>')
        o.append(f'<text x="{L + pw + 6}" y="{Y(need[r]) + 4:.1f}" class="lg">{r} Gb/s needs {round(need[r], 1) + 0:+.1f} dBm</text>')
    o.append(f'<line x1="{L}" x2="{L + pw}" y1="{T + ph}" y2="{T + ph}" stroke="{INK2}"/>')
    o.append(f'<text x="{L + pw / 2}" y="{h - 6}" text-anchor="middle" class="ax">Wavelength (nm)</text>')
    o.append(f'<text transform="translate(14,{T + ph / 2}) rotate(-90)" text-anchor="middle" class="ax">Line power (dBm)</text>')
    lg, _ = legend([(f"works at {hi} Gb/s", RAMP["hi"], "box"), (f"{mid} Gb/s only", RAMP["mid"], "box"),
                    (f"{lo} Gb/s only", RAMP["lo"], "box"), ("too weak", RAMP["none"], "box")], L, 16)
    o.append(lg + "</svg>")
    cnt = {c: 0 for c in ("hi", "mid", "lo", "none")}
    for wl, p in pts:
        cnt["hi" if p >= need[hi] else "mid" if p >= need[mid] else "lo" if p >= need[lo] else "none"] += 1
    return "".join(o), need, cnt, len(pts)


# ---------------- data ----------------
main = {}
for r in csv.DictReader(open(os.path.join(RES, "rs_main.csv"))):
    main[(r["comb_case"], r["workload"], r["design"])] = r
F = lambda c, w, d, k: float(main[(c, w, d)][k])
WLS = rs.WORKLOADS
D5 = ["E", "O-A", "O-B", "P1", "P2"]
MC = rs.MAIN

grid, fib = rs.load_speed()
# O0: optical torus, no OCS, no steering, all 32 lines at 32G (uniform 4x4x4 split)
p, p0, lfix, rates = rs.comb_case(MC)
g0, (ok0, a0, b0) = rs.design_OA(p, lfix, rates, [0.0] * len(p), None)
O0_laser = rs.laser_w(p0, g0)
O0_node = rs.node_power("P2", O0_laser, a0, b0)
O0_time = {w: fib[w][(1024 / 6,) * 3] for w in WLS}

figs = {}
# Fig 1: speed relative to E
vals = []
for w in WLS:
    te = F(MC, w, "E", "time_us")
    vals.append([100 * (1 - F(MC, w, d, "time_us") / te) for d in ("O-A", "O-B", "P1", "P2")])
figs["speed"] = grouped_bars([WL[w] for w in WLS], ["O-A", "O-B", "P1", "P2"], vals, "Run-time reduction vs. E (%)",
                             dec=1, ymax=10, ymin=-2.5, h=300)
speed_rows = [(WL[w], F(MC, w, "E", "time_us"), main[(MC, w, "O-A")]["bandwidth_xyz_Gbps"], F(MC, w, "O-A", "time_us"),
               main[(MC, w, "P1")]["bandwidth_xyz_Gbps"], F(MC, w, "P1", "time_us")) for w in WLS]

# Fig 2: comb charts
figs["comb300"], need300, cnt300, n300 = comb_chart(300, 32, (32, 16, 8), 8)
figs["comb200"], need200, cnt200, n200 = comb_chart(200, 42, (24, 16, 8), 11)

# Fig 3: laser per design, main case
figs["laser_main"] = grouped_bars(["300 GHz, 32 lines (all workloads)"], ["O-A", "O-B", "P1", "P2"],
                                  [[F(MC, "halo_elongX", d, "laser_W") for d in ("O-A", "O-B", "P1", "P2")]],
                                  "Laser wall-plug power (W per node)", w=720, h=270, dec=3, ymax=1.4)

# Fig 4: node power breakdown, main case (identical for all workloads at 2%)
OCS_W = ps.P_OCS_PORT * rs.F_FIBERS
def parts(d):
    if d == "E":
        return {"router": ps.P_ROUTER, "link": ps.E_SERDES_PJ * 1024 / 1000}
    if d == "O0":
        las, node, ocs = O0_laser, O0_node, 0
    else:
        las, node = F(MC, "halo_elongX", d, "laser_W"), F(MC, "halo_elongX", d, "node_W")
        ocs = OCS_W if d in ("O-A", "O-B", "P1") else 0
    ring = ps.P_COMB_HEATER + ps.P_RING * 2 * 32
    return {"router": ps.P_ROUTER, "link": node - ps.P_ROUTER - las - ring - ocs, "laser": las, "ring": ring, "ocs": ocs}
comps = [("router", "Router (10 W)", "#666666"), ("link", "SerDes (E) / optical Tx+Rx", COL["E"]),
         ("laser", "Comb pump laser", COL["O-A"]), ("ring", "Rings + comb heater", COL["O-B"]), ("ocs", f"OCS ports ({rs.F_FIBERS} x 0.79 W)", COL["O0"])]
figs["node"] = stacked_h([(d, parts(d)) for d in ("E", "O-A", "O-B", "P1", "P2", "O0")], comps, "Power per node (W)", h=330)

# Fig 5: energy per iteration
figs["energy"] = grouped_bars([WL[w] for w in WLS], ["E", "O-A", "P1", "P2", "O0"],
                              [[1000 * F(MC, w, d, "energy_J_per_iter") for d in ("E", "O-A", "P1")] +
                               [1000 * F(MC, w, "P2", "energy_J_per_iter"), 1000 * O0_node * 64 * O0_time[w] * 1e-6 / rs.ITERS[w]]
                               for w in WLS], "Network energy per iteration (mJ)", dec=0, h=340)

# Fig 6: extra comb cases
conv = F(MC, "halo_cubic", "O-A", "laser_W")
cases = [("300GHz_32lines", "300 GHz, 32 lines"), ("300GHz_all36", "300 GHz, all 36"), ("200GHz_all52", "200 GHz, all 52")]
for w in ("halo_cubic", "halo_elongX"):
    figs["cases_" + w] = grouped_bars([lab for _, lab in cases], ["O-B", "P1", "P2"],
                                      [[F(c, w, d, "laser_W") for d in ("O-B", "P1", "P2")] for c, _ in cases],
                                      "Laser power (W per node)", dec=2, h=300, ymax=6 if w == "halo_elongX" else 2.4,
                                      refs=[(conv, "")],
                                      legend_items=[(DNAME[d], COL[d], "box") for d in ("O-B", "P1", "P2")] +
                                                   [(f"conventional (O-A, 32 lines at 32G): {conv:.2f} W", INK, "dash")])

# Fig 7: D1 OCS power per port
base = F(MC, "halo_elongX", "P1", "node_W") - OCS_W
xs = [i / 100 for i in range(0, 101, 5)]
e_node = F(MC, "halo_elongX", "E", "node_W")
X24, X12 = (e_node - base) / 24, (e_node - base) / 12
D1 = {(r["design"], int(r["ocs_ports_per_node"])): r for r in csv.DictReader(open(os.path.join(RES, "rs_D1_ocs_power_crossover.csv"))) if r["workload"] == "halo_elongX"}
D1E = {k: float(D1[("P1", k)]["max_W_per_port_for_equal_energy_per_iter"]) for k in (12, 24)}
figs["d1"] = line_chart([("P1, 24 ports/node", COL["P1"], [(x, base + 24 * x) for x in xs], "line"),
                         ("P1, 12 ports/node", COL["P1"], [(x, base + 12 * x) for x in xs], "dash")],
                        "OCS power per port (W)", "Power per node (W)", xr=(0, 1.0), yr=(0, 40),
                        hlines=[(e_node, f"E: {e_node:.1f} W", COL["E"]), (F(MC, "halo_elongX", "P2", "node_W"), f"P2: {F(MC, 'halo_elongX', 'P2', 'node_W'):.1f} W (no OCS)", COL["P2"])],
                        vlines=[(X24, f"{X24:.2f}"), (X12, f"{X12:.2f}"), (ps.P_OCS_PORT, "Palomar 0.79")], h=300)

# Fig 8: D2 reconfiguration
d2 = list(csv.DictReader(open(os.path.join(RES, "rs_D2_reconfig_time.csv"))))
def d2line(w, d, key):
    pts = []
    for r in d2:
        if r["workload"] == w and r["design"] == d and r["vs"] == "E" and r[key] != "inf":
            pts.append((float(r["reconfig_ms"]), float(r[key])))
    return sorted(pts)
figs["d2"] = line_chart([("O-A time (OCS)", COL["O-A"], d2line("halo_elongX", "O-A", "iters_to_break_even_time"), "line"),
                         ("O-B / P1 time (OCS)", COL["P1"], d2line("halo_elongX", "P1", "iters_to_break_even_time"), "line"),
                         ("P2 time (rings)", COL["P2"], d2line("halo_elongX", "P2", "iters_to_break_even_time"), "line"),
                         ("P2 energy (rings)", COL["P2"], d2line("halo_elongX", "P2", "iters_to_break_even_energy"), "dash")],
                        "Reconfiguration time (ms), log scale", "Iterations to break even (elong. X halo)", logx=True, logy=True,
                        xr=(0.001, 20), yr=(0.001, 1000), h=330, xticks=[0.001, 0.01, 0.1, 1, 10, 20],
                        yticks=[0.001, 0.01, 0.1, 1, 10, 100, 1000], vlines=[(0.001, "rings: 1-100 us"), (0.1, "OCS: 0.1-20 ms")])

# Fig 9: D3 path-loss spread
d345 = list(csv.DictReader(open(os.path.join(RES, "rs_D345_sweeps.csv"))))
def sweep(name, w, d, key="laser_W"):
    return sorted((float(r["value"]), float(r[key])) for r in d345 if r["sweep"] == name and r["workload"] == w and r["design"] == d)
figs["d3"] = line_chart([("O-A / O-B (no steering)", COL["O-B"], sweep("D3_path_loss_std_dB", "halo_elongX", "O-B"), "line"),
                         ("P1 (steering)", COL["P1"], sweep("D3_path_loss_std_dB", "halo_elongX", "P1"), "line")],
                        "Std of OCS insertion loss across fibers (dB)", "Laser power (W per node)", xr=(0, 1.6), yr=(0, 1.4),
                        vlines=[(0.136, "Urata 0.14 dB")], h=290)

# Fig 10: D4 slope
d4 = list(csv.DictReader(open(os.path.join(RES, "rs_D4b_slope_all36.csv"))))
d4 = [r for r in d4 if r["workload"] == "halo_cubic"]
figs["d4"] = grouped_bars([f'{float(r["dB_per_doubling"]):g} dB per doubling' for r in d4], ["O-A", "P1", "P2"],
                          [[float(r["laser_conventional_32x32G_W"]), float(r["laser_P1_36lines_W"]), float(r["laser_P2_36lines_W"])] for r in d4],
                          "Laser power (W per node)", dec=2, h=290,
                          legend_items=[("Conventional (O-A, 32 lines at 32G)", COL["O-A"], "box"),
                                        ("P1, all 36 lines", COL["P1"], "box"), ("P2, all 36 lines", COL["P2"], "box")])
d4_sav = [(float(r["dB_per_doubling"]), 100 * (1 - float(r["laser_P1_36lines_W"]) / float(r["laser_conventional_32x32G_W"]))) for r in d4]

# Fig 11: D5 tolerance
_d5 = {w: dict(sweep("D5_slowdown_tolerance", w, "P1")) for w in WLS}
figs["d5"] = grouped_bars([f"{t:.0%} slower allowed" for t in (0, 0.02, 0.05, 0.10)], ["sym", "asym"],
                          [[_d5["halo_cubic"][t], _d5["halo_elongX"][t]] for t in (0, 0.02, 0.05, 0.10)],
                          "P1 laser power (W per node)", dec=2, h=290, ymax=1.4, note_missing="infeasible",
                          legend_items=[("Halo cubic and FFT3D (identical)", COL["sym"], "box"),
                                        ("Halo elong. X and Z (identical)", COL["asym"], "box")])

# 200 GHz 42-line tolerance check (computed here)
tol200 = {}
for tol in (0.05, 0.10):
    for w in WLS:
        _, out = rs.evaluate("200GHz_42lines", w, grid, fib, tol=tol, n_mc=20)
        tol200[(tol, w)] = out

# ---------------- steering ablation (same architecture, with vs. without steering) ----------------
W_AB = "halo_elongX"
O0_energy = 1000 * O0_node * 64 * O0_time[W_AB] * 1e-6 / rs.ITERS[W_AB]
ab = {"O0": dict(speed=0.0, laser=O0_laser, node=O0_node, energy=O0_energy)}
for d in ("P2", "O-B", "P1"):
    ab[d] = dict(speed=100 * (1 - F(MC, W_AB, d, "time_us") / F(MC, W_AB, "E", "time_us")),
                 laser=F(MC, W_AB, d, "laser_W"), node=F(MC, W_AB, d, "node_W"),
                 energy=1000 * F(MC, W_AB, d, "energy_J_per_iter"))
def ab_panel(key, ylab, dec, ymax):
    return grouped_bars(["No OCS", "With OCS"], ["nost", "st"],
                        [[ab["O0"][key], ab["P2"][key]], [ab["O-B"][key], ab["P1"][key]]],
                        ylab, w=300, h=250, dec=dec, ymax=ymax, legend_items="none")
figs["ab_speed"] = ab_panel("speed", "Run-time reduction vs. E (%)", 1, 10)
figs["ab_laser"] = ab_panel("laser", "Laser power (W per node)", 3, 1.5)
figs["ab_energy"] = ab_panel("energy", "Energy per iteration (mJ)", 0, 1200)

_d3 = {d: dict(sweep("D3_path_loss_std_dB", "halo_elongX", d)) for d in ("O-B", "P1")}
_spreads = sorted(_d3["P1"])[1:]
_d5ob = dict(sweep("D5_slowdown_tolerance", "halo_cubic", "O-B"))[0.05]
_d5p1 = dict(sweep("D5_slowdown_tolerance", "halo_cubic", "P1"))[0.05]
st_groups = [f"{x:.2f} dB spread" + (" (Urata)" if x < 0.2 else "") for x in _spreads] + ["5% slowdown, mixed rates"]
st_vals = [[_d3["O-B"][x], _d3["P1"][x]] for x in _spreads] + [[_d5ob, _d5p1]]
figs["steer"] = grouped_bars(st_groups, ["nost", "st"], st_vals, "Laser power (W per node)", dec=2, h=310, ymax=None,
                             legend_items=[("O-B: same OCS and bandwidth, no steering", COL["nost"], "box"),
                                           ("P1: same OCS and bandwidth, with steering", COL["st"], "box")])
st_sav = [100 * (1 - b / a) for a, b in st_vals]

# ---------------- NIC-bound study and phase-changing traffic (results/np_*.csv) ----------------
REG_ORDER = ["net", "0.75", "0.5", "0.25"]
REG_LAB = {"net": "NIC = links", "0.75": "NIC 0.75x", "0.5": "NIC 0.5x", "0.25": "NIC 0.25x"}
npn = [r for r in csv.DictReader(open(os.path.join(RES, "np_nic_sweep.csv"))) if r["nic"] != "ref"]
regs = [g for g in REG_ORDER if any(r["nic"] in (g, str(float(g)) if g != "net" else "net") for r in npn)]
def nkey(g): return "net" if g == "net" else str(float(g))
NP = {(r["nic"], r["workload"], r["design"]): r for r in npn}
def npv(g, w, d, k): return float(NP[(nkey(g), w, d)][k])
# speed-up of P2 over E per regime (elongated halos)
figs["nic_speed"] = grouped_bars([REG_LAB[g] for g in regs], ["sym", "asym"],
    [[100 * (1 - npv(g, w, "P2", "time_us") / npv(g, w, "E", "time_us")) for w in ("halo_elongX", "halo_elongZ")] for g in regs],
    "P2 run-time reduction vs. E (%)", dec=1, h=280, ymax=18,
    legend_items=[("Halo elong. X", COL["sym"], "box"), ("Halo elong. Z", COL["asym"], "box")])
def mean_laser(g, d): return st_mean([npv(g, w, d, "laser_W") for w in rs.WORKLOADS])
def st_mean(x): return sum(x) / len(x)
figs["nic_noocs"] = grouped_bars([f"{WL[w]}, {REG_LAB[g]}" for w in ("halo_elongZ", "fft3d") for g in ("net", "0.25")], ["nost", "st"],
    [[npv(g, w, "O0-R", "laser_W"), npv(g, w, "P2@O0-R", "laser_W")] for w in ("halo_elongZ", "fft3d") for g in ("net", "0.25")], "Laser power (W per node)", w=720, h=280, dec=2, ymax=1.2,
    legend_items=[("O0-R: no steering", COL["nost"], "box"), ("P2: steering, same speed", COL["st"], "box")])
figs["nic_ocs"] = grouped_bars([REG_LAB[g] for g in regs], ["nost", "st"],
    [[mean_laser(g, "O-B"), mean_laser(g, "P1")] for g in regs], "Laser power (W per node)", w=360, h=270, dec=2, ymax=1.4,
    legend_items=[("O-B: no steering", COL["nost"], "box"), ("P1: steering", COL["st"], "box")])
nic_sav = {g: (100 * (1 - mean_laser(g, "P2@O0-R") / mean_laser(g, "O0-R")), 100 * (1 - mean_laser(g, "P1") / mean_laser(g, "O-B"))) for g in regs}
nic_rows = []
for g in regs:
    for w in rs.WORKLOADS:
        o, q, b_, p1 = (npv(g, w, d, "laser_W") for d in ("O0-R", "P2@O0-R", "O-B", "P1"))
        nic_rows.append([REG_LAB[g], WL[w], f"{100 * (npv(g, w, 'P2', 'time_vs_fastest') - 1):.1f}% / {100 * (npv(g, w, 'O0-R', 'time_vs_fastest') - 1):.1f}% / {100 * (npv(g, w, 'E', 'time_vs_fastest') - 1):.1f}%",
                         f"{o:.2f} &rarr; {q:.2f} W ({100 * (1 - q / o):.0f}%)", f"{b_:.2f} &rarr; {p1:.2f} W ({100 * (1 - p1 / b_):.0f}%)",
                         f"{npv(g, w, 'E', 'node_W'):.1f} / {npv(g, w, 'P2', 'node_W'):.1f}"])

nph = list(csv.DictReader(open(os.path.join(RES, "np_phases.csv"))))
PH = {(r["nic"], r["pair"], r["design"]): r for r in nph}
def phv(g, pair, d, k):
    r = PH.get((nkey(g), pair, d))
    return float("nan") if r is None else float(r[k])
PAIR_LAB = {"halo_elongX+halo_elongZ": "X-heavy &harr; Z-heavy halo", "halo_elongX+fft3d": "X-heavy halo &harr; FFT"}
PDES = ["E", "O0-R", "P1", "P2", "P2-fast 10us"]
PCOL = {"E": "E", "O0-R": "nost", "P1": "P1", "P2": "P2", "P2-fast 10us": "P2f"}
def ph_fig(pair, key):
    if key == "time":
        vals = [[100 * (phv(g, pair, d, "cycle_time_us") / min(phv(g, pair, x, "cycle_time_us") for x in PDES + ["O-B", "P1", "P2-fast 1us"]
                                                                     if not math.isnan(phv(g, pair, x, "cycle_time_us"))) - 1) for d in PDES] for g in regs]
        return grouped_bars([REG_LAB[g] for g in regs], [PCOL[d] for d in PDES], vals, "Slower than P2 steering every phase, 1 μs (%)", w=720, h=300, dec=1, ymax=16,
                            legend_items=[("E: electrical", COL["E"], "box"), ("O0-R: fixed optical torus", COL["nost"], "box"),
                                          ("P1: OCS + steering, set once per job", COL["P1"], "box"), ("P2: steer once per job", COL["P2"], "box"), ("P2: steer every phase, 10 μs", COL["P2f"], "box")])
    vals = [[phv(g, pair, d, "laser_W") for d in PDES[1:]] for g in regs]
    return grouped_bars([REG_LAB[g] for g in regs], [PCOL[d] for d in PDES[1:]], vals, "Laser power (W per node)", w=360, h=280, dec=2, ymax=1.4,
                        legend_items="none")
figs["ph_time"] = ph_fig("halo_elongX+halo_elongZ", "time")
figs["ph_time_fft"] = ph_fig("halo_elongX+fft3d", "time")
def ph_gain(g, pair, d, ref="P2-fast 1us"): return 100 * (1 - phv(g, pair, ref, "cycle_time_us") / phv(g, pair, d, "cycle_time_us"))
ph_rows = []
for pair in PAIR_LAB:
    for g in regs:
        best = min(phv(g, pair, x, "cycle_time_us") for x in ["E", "O-B", "P1", "O0-R", "P2", "P2-fast 1us", "P2-fast 10us"] if not math.isnan(phv(g, pair, x, "cycle_time_us")))
        for d in ["E", "O-B", "P1", "O0-R", "P2", "P2-fast 1us", "P2-fast 10us"]:
            r = PH.get((nkey(g), pair, d))
            if r is None:
                continue
            ph_rows.append([PAIR_LAB[pair], REG_LAB[g], {"P2": "P2 (steer once per job)"}.get(d, d.replace("P2-fast", "P2 steer every phase,").replace("us", " &mu;s")),
                            r["bandwidth_xyz_Gbps"], f"{100 * (float(r['cycle_time_us']) / best - 1):.1f}%", f"{float(r['laser_W']):.3f}", f"{float(r['node_W']):.2f}"])

# ---------------- torus with optical bypass (results/bp_bypass.csv) ----------------
bp = list(csv.DictReader(open(os.path.join(RES, "bp_bypass.csv"))))
BP = {(r["traffic"], float(r["L_pass_dB"])): r for r in bp}
BP_LP = sorted({float(r["L_pass_dB"]) for r in bp if r["traffic"] != "neighbours"})
bp_nb = float(BP[("neighbours", 0.0)]["laser_nosteer_W"])
def bpv(tr, lp, k): return float(BP[(tr, lp)][k])
def bp_panel(tr, title):
    lps = [lp for lp in BP_LP if 0.5 <= lp <= 3.0]
    return grouped_bars([f"{lp:g} dB" for lp in lps], ["nost", "st"],
        [[bpv(tr, lp, "laser_nosteer_W"), bpv(tr, lp, "laser_steer_W")] for lp in lps],
        f"{title}: laser (W per node)", w=360, h=290, dec=2, ymax=None, refs=[(bp_nb, "")],
        legend_items=[("No steering", COL["nost"], "box"), ("Steering", COL["st"], "box"), ("Torus, no bypass", "#555", "dash")])
figs["bp_pencil"] = bp_panel("pencil", "FFT pencil")
figs["bp_a2a"] = bp_panel("all-to-all", "All-to-all")
# sourced loss budget per bypassed node
LOSS_SRC = [
 ["Ring filter, light passing (off resonance)", "0.02&ndash;0.1 dB per ring measured; 0.08&ndash;0.25 dB modelled", "[L1] Columbia racetrack rings (&le;0.02 vs 0.09 dB); [L2] 0.1 dB; [L3] TFLN 0.08&ndash;0.25 dB. Our link budget uses 0.1 dB/ring."],
 ["Fiber-to-chip coupler", "0.7 dB best; &gt;1 dB per facet in scalable assembly; 1&ndash;3 dB typical", "[L4] 0.69 dB grating; [L5] REPETE review; [L6] edge couplers 1.1&ndash;3 dB/facet"],
 ["Fiber connector (mated pair)", "0.15&ndash;0.3 dB low-loss; 0.75 dB TIA-568 maximum", "[L7] Fluke; L-com; Corning"],
 ["OCS port (passive fiber hop)", "0.88 dB mean, measured", "Urata (already in our model)"],
 ["Closest analogue: optical cross-connect hop in a full-mesh MCM", "~3 dB per hop", "[L8] Politecnico di Torino, Opt. Express 21(26)"],
]
bp_rows = [[{"neighbours": "Neighbours only (no bypass)", "pencil": "FFT pencil transpose", "all-to-all": "All-to-all"}[r["traffic"]],
            r["hops"], f'{float(r["L_pass_dB"]):g}', f'{float(r["path_spread_dB"]):g}',
            f'{float(r["laser_nosteer_W"]):.2f} &rarr; {float(r["laser_steer_W"]):.2f} W ({float(r["laser_saving_pct"]):.0f}%)',
            f'{float(r["node_nosteer_W"]):.2f} &rarr; {float(r["node_steer_W"]):.2f} W ({float(r["node_saving_pct"]):.1f}%)'] for r in bp]
BP_HI = max(BP_LP)
BP_OK = max(lp for lp in BP_LP if float(BP[("all-to-all", lp)]["pump_vs_measured_dB_steer"]) <= 0.0)
bp_max = bpv("all-to-all", BP_OK, "laser_saving_pct")
bp_node_ok = bpv("all-to-all", BP_OK, "node_saving_pct")
bp_mid = bpv("all-to-all", 1.0, "laser_saving_pct")
bp_lo = bpv("all-to-all", min(BP_LP), "laser_saving_pct")
bp_top = max(bpv("all-to-all", lp, "laser_nosteer_W") for lp in BP_LP)
# v2 accounting numbers (elongated-X halo, main comb case)
N_E, N_P1, N_P2 = (F(MC, "halo_elongX", d, "node_W") for d in ("E", "P1", "P2"))
OCS_PJ = ps.P_OCS_PORT / (rs.NODE_FULL / rs.F_FIBERS) * 1000
P2_LEAD = 100 * (1 - N_P2 / N_E)
# v2 sensitivity: OCS ports and optical-link electronics
sens = list(csv.DictReader(open(os.path.join(RES, "v2_sensitivity.csv"))))
SV = {(r["design"], int(r["ocs_ports"]), float(r["e_opt_pJ"])): float(r["node_W"]) for r in sens if r["workload"] == "halo_elongX"}
sens_rows = [[f"{e:g} pJ/b", f'{SV[("E", 12, e)]:.1f}', f'{SV[("P2", 12, e)]:.1f}'] + [f'{SV[("P1", k, e)]:.1f}' for k in (6, 12, 24)]
             for e in (0.5, 1.0, 2.0, 3.0)]

# ---------------- v2: SST express-link sweep, matched power, pump headroom, ring tuning ----------------
EX = {}
for r in csv.DictReader(open(os.path.join(RES, "sst_express_sweep.csv"))):
    EX.setdefault(r["workload"], {})[float(r["frac"])] = float(r["sim_time_us"])
EX_W = [("halo_cubic", "Halo cubic", COL["sym"]), ("halo_elongX", "Halo elong. X", COL["asym"]), ("fft3d", "FFT3D", COL["P1"]), ("alltoall", "All-to-all", COL["st"])]
figs["ex_speed"] = line_chart([(lab, col, [(f * 100, 100 * (EX[w][f] / EX[w][0.0] - 1)) for f in sorted(EX[w]) if f >= 0.1 or f == 0], "line")
                               for w, lab, col in EX_W], "Share of each dimension's bandwidth on the express link (%)",
                              "Extra run time vs. no bypass (%), higher = slower", h=300, xr=(0, 60), yr=(-10, 170), hlines=[(0, "no bypass", "#555")])
def ex_best(w):
    f = min(EX[w], key=EX[w].get); return f, 100 * (EX[w][f] / EX[w][0.0] - 1)
A2A_F, A2A_GAIN = ex_best("alltoall")
FFT_F, FFT_LOSS = min(((f, 100 * (t / EX["fft3d"][0.0] - 1)) for f, t in EX["fft3d"].items() if f > 0), key=lambda x: x[1])
EX8 = {}
for r in csv.DictReader(open(os.path.join(RES, "sst_express_sweep_8.csv"))):
    if r["sim_time_us"] not in ("", "NA"):
        EX8.setdefault(r["workload"], {})[float(r["frac"])] = float(r["sim_time_us"])
figs["ex_speed8"] = line_chart([(lab, col, [(f * 100, 100 * (EX8[w][f] / EX8[w][0.0] - 1)) for f in sorted(EX8[w]) if f >= 0.1 or f == 0], "line")
                                for w, lab, col in EX_W], "Share of each dimension's bandwidth on the express link (%)",
                               "Extra run time vs. no bypass (%), higher = slower", h=300, xr=(0, 60), yr=(-10, 170), hlines=[(0, "no bypass", "#555")])
def ex8_best(w):
    f = min((x for x in EX8[w] if x > 0), key=EX8[w].get); return f, 100 * (EX8[w][f] / EX8[w][0.0] - 1)
FFT8_F, FFT8_G = ex8_best("fft3d")
A2A8_F, A2A8_G = ex8_best("alltoall")
bpe8 = {(float(r["express_frac"]), float(r["L_pass_dB"])): r for r in csv.DictReader(open(os.path.join(RES, "bp_express_8.csv")))}
fm8 = min({k[0] for k in bpe8}, key=lambda f: abs(f - FFT8_F))
bpe8_rows = [[f"{lp:g} dB", f'{float(bpe8[(fm8, lp)]["laser_nosteer_W"]):.2f} W', f'{float(bpe8[(fm8, lp)]["laser_steer_W"]):.2f} W',
              f'{float(bpe8[(fm8, lp)]["laser_saving_pct"]):.0f}%', f'{float(bpe8[(fm8, lp)]["pump_vs_measured_dB_steer"]):+.1f} dB'] for lp in BP_LP]
bpe = {(float(r["express_frac"]), float(r["L_pass_dB"])): r for r in csv.DictReader(open(os.path.join(RES, "bp_express.csv")))}
fm = min({k[0] for k in bpe}, key=lambda f: abs(f - A2A_F))
bpe_rows = [[f"{lp:g} dB", f'{float(bpe[(fm, lp)]["laser_nosteer_W"]):.2f} W', f'{float(bpe[(fm, lp)]["laser_steer_W"]):.2f} W',
             f'{float(bpe[(fm, lp)]["laser_saving_pct"]):.0f}%'] for lp in BP_LP]
pump_rows = [[f"{lp:g} dB", f'{float(BP[("all-to-all", lp)]["pump_vs_measured_dB_nosteer"]):+.1f} dB', f'{float(BP[("all-to-all", lp)]["pump_vs_measured_dB_steer"]):+.1f} dB']
             for lp in BP_LP]
TUNE = list(csv.DictReader(open(os.path.join(RES, "bp_tuning.csv"))))
T_NEAR, T_ANY = float(TUNE[0]["W_per_node"]), float(TUNE[1]["W_per_node"])

# ---------------- fragmented jobs (random placement) on the express torus ----------------
def load_frag(fn):
    acc = {}
    for r in csv.DictReader(open(os.path.join(RES, fn))):
        if r["sim_time_us"] in ("", "NA"):
            continue
        acc.setdefault(r["workload"], {}).setdefault(float(r["frac"]), []).append(float(r["sim_time_us"]))
    return {w: {f: sum(v) / len(v) for f, v in d.items()} for w, d in acc.items()}
FR4, FR8 = load_frag("sst_express_frag_4.csv"), load_frag("sst_express_frag_8.csv")
FR_W = [w for w in EX_W if w[0] != "alltoall"]
def frag_fig(FR, title):
    return line_chart([(lab, col, [(f * 100, 100 * (FR[w][f] / FR[w][0.0] - 1)) for f in sorted(FR[w])], "line") for w, lab, col in FR_W],
                      f"{title}: share of bandwidth on the express link (%)", "Extra run time vs. no bypass (%), higher = slower",
                      w=360, h=290, xr=(0, 60), yr=None, hlines=[(0, "no bypass", "#555")], end_labels=False,
                      legend_items=[(lab, col, "line") for w, lab, col in FR_W])
figs["frag4"], figs["frag8"] = frag_fig(FR4, "4x4x4"), frag_fig(FR8, "8x8x8")
def frag_best(FR, w):
    f = min((x for x in FR[w] if x > 0), key=FR[w].get); return f, 100 * (FR[w][f] / FR[w][0.0] - 1)
def frag_pen(FR, EXL, w): return 100 * (FR[w][0.0] / EXL[w][0.0] - 1)
frag_rows = []
for lab_net, FR, EXL in (("4&times;4&times;4", FR4, EX), ("8&times;8&times;8", FR8, EX8)):
    for w, lab, col in FR_W:
        f, g = frag_best(FR, w)
        frag_rows.append([lab_net, lab, f"+{frag_pen(FR, EXL, w):.0f}%", f"{f * 100:.0f}%", f"{g:+.1f}%"])

# ---------------- far traffic: 2x2 plain/express x no steering/steering ----------------
F2 = list(csv.DictReader(open(os.path.join(RES, "far_2x2.csv"))))
F2_SHORT = {"halo_cubic": "Halo", "halo_elongX": "Halo X", "halo_cubic_frag": "Halo fr.",
            "halo_elongX_frag": "Halo X fr.", "fft3d_frag": "FFT fr.", "halo_interleave": "Interleav.",
            "halo_tornado": "Tornado", "pair_opposite": "Opposite", "pair_bitcomp": "Bit-comp."}
F2_LONG = {"halo_cubic": "Halo, compact", "halo_elongX": "Halo X-heavy, compact", "halo_cubic_frag": "Halo, fragmented",
           "halo_elongX_frag": "Halo X-heavy, fragmented", "fft3d_frag": "FFT, fragmented", "halo_interleave": "Halo, interleaved jobs",
           "halo_tornado": "Halo, tornado", "pair_opposite": "Pairs, opposite node", "pair_bitcomp": "Pairs, bit-complement"}
COL.update({"f2_ps": "#f4b6cf", "f2_ef": "#00b894", "f2_es": "#8a1c4a"})
F2_FIX = float(F2[0]["f_fixed"])
F2_SER = [("f2_ps", "speedup_plain_steer_pct", "Plain torus + steering (rings move bandwidth between X/Y/Z)"),
          ("f2_ef", "speedup_express_fixed_pct", f"Express torus, share fixed at {F2_FIX * 100:.0f}% (no steering)"),
          ("f2_es", "speedup_express_steer_pct", "Express torus + steering (rings pick the express share per job)")]
f2_groups = [F2_SHORT[r["workload"]] for r in F2]
f2_vals = {F2_SHORT[r["workload"]]: {k: round(float(r[c])) + 0.0 for k, c, _ in F2_SER} for r in F2}
figs["far2x2"] = grouped_bars(f2_groups, [k for k, _, _ in F2_SER], [[f2_vals[g][k] for k, _, _ in F2_SER] for g in f2_groups], "Faster than plain torus (%), higher = faster",
                              w=720, h=340, dec=0, ymin=-45, ymax=95, refs=[(0, "plain torus, no steering")],
                              legend_items=[(lab, COL[k], "box") for k, _, lab in F2_SER])
def f2(w, k): return float(next(r for r in F2 if r["workload"] == w)[k])
F2_FAR = [r for r in F2 if r["workload"] in ("halo_interleave", "halo_tornado", "pair_opposite", "pair_bitcomp")]
F2_NEAR = [r for r in F2 if r not in F2_FAR]
F2_GAIN_LO = min(float(r["speedup_express_steer_pct"]) for r in F2_FAR)
F2_GAIN_HI = max(float(r["speedup_express_steer_pct"]) for r in F2_FAR)
F2_X_HI = f2("pair_opposite", "t_plain_us") / f2("pair_opposite", "t_express_steer_us")
F2_FIX_LOSS = min(float(r["speedup_express_fixed_pct"]) for r in F2_NEAR)
f2_laser_rows = []
for lp in ("1", "2", "3"):
    es = [float(r[f"laser_express_steer_{lp}dB_W"]) for r in F2_FAR]
    en = [float(r[f"laser_express_steer_nosteer_{lp}dB_W"]) for r in F2_FAR]
    f2_laser_rows.append([f"{lp} dB", f'{f2("halo_cubic", "laser_plain_W"):.2f} W', f'{f2("halo_cubic", "laser_plain_steer_W"):.2f} W',
                          f'{f2("halo_cubic", f"laser_express_fixed_{lp}dB_W"):.2f} W',
                          f"{min(en):.2f}&ndash;{max(en):.2f} W", f"{min(es):.2f}&ndash;{max(es):.2f} W"])
f2_time_rows = [[F2_LONG[r["workload"]], f'{float(r["t_plain_us"]):,.0f}', f'{float(r["t_plain_steer_us"]):,.0f} ({r["split_plain_steer"]})',
                 f'{float(r["t_express_fixed_us"]):,.0f}', f'{float(r["t_express_steer_us"]):,.0f} ({float(r["f_steer"]) * 100:.0f}%)'] for r in F2]
F2_LP = (0.5, 1.0, 2.0, 3.0)
def f2_curve(w, col): return [(lp, f2(w, f"{col}_{lp:g}dB_W")) for lp in F2_LP]
figs["far_laser"] = line_chart([
    (f"Express {F2_FIX * 100:.0f}%, no steering", "#00b894", f2_curve("halo_tornado", "laser_express_steer_nosteer"), "dash"),
    ("Express 80%, no steering", "#8a1c4a", f2_curve("pair_opposite", "laser_express_steer_nosteer"), "dash"),
    ("Express 80% + steering", "#8a1c4a", f2_curve("pair_opposite", "laser_express_steer"), "line"),
    (f"{F2_FIX * 100:.0f}% + steering = plain torus", "#00b894", f2_curve("halo_tornado", "laser_express_steer"), "line"),
    ("plain torus (1.00 W)", "#999", [(lp, f2("halo_cubic", "laser_plain_W")) for lp in F2_LP], "dash")],
    "Extra loss per node the express lightpath passes (dB; each express path passes 3 nodes)", "Laser power per node (W)",
    w=720, h=330, xr=(0.5, 3), yr=(0, 8), xticks=[0.5, 1, 1.5, 2, 2.5, 3],
    vlines=[(1.5, "fiber-level parts: up to ~1.5 dB")])
LC = {r["case"]: float(r["sim_time_us"]) for r in csv.DictReader(open(os.path.join(RES, "link_check_times.csv")))}

# ---------------- network diagrams ----------------
RING_C, EXP_C = "#1757ac", "#d6336c"
def ring_panel(n, express, x0, y0, r, title, note):
    """One ring of n nodes on a circle; ring links blue, express links (to the opposite node) pink dashed."""
    o = [f'<text x="{x0}" y="{y0 - r - 30}" text-anchor="middle" class="gl">{title}</text>']
    pts = [(x0 + r * math.sin(2 * math.pi * i / n), y0 - r * math.cos(2 * math.pi * i / n)) for i in range(n)]
    for i in range(n):
        (xa, ya), (xb, yb) = pts[i], pts[(i + 1) % n]
        o.append(f'<line x1="{xa:.1f}" y1="{ya:.1f}" x2="{xb:.1f}" y2="{yb:.1f}" stroke="{RING_C}" stroke-width="3"/>')
    if express:
        for i in range(n // 2):
            (xa, ya), (xb, yb) = pts[i], pts[i + n // 2]
            o.append(f'<line x1="{xa:.1f}" y1="{ya:.1f}" x2="{xb:.1f}" y2="{yb:.1f}" stroke="{EXP_C}" stroke-width="2.5" stroke-dasharray="7 4"/>')
    for i, (x, y) in enumerate(pts):
        o.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="13" fill="#fff" stroke="{INK}" stroke-width="1.5"/>'
                 f'<text x="{x:.1f}" y="{y + 4:.1f}" text-anchor="middle" class="tk" style="fill:{INK}">{i}</text>')
    for k, line in enumerate(note):
        o.append(f'<text x="{x0}" y="{y0 + r + 34 + 14 * k}" text-anchor="middle" class="tk">{line}</text>')
    return "".join(o)

def torus_2d(x0, y0, step, k=4):
    """4x4 slice of the torus with wrap-around links (curved)."""
    o = ['<text x="%d" y="%d" text-anchor="middle" class="gl">4&#215;4 slice of the 4&#215;4&#215;4 torus</text>' % (x0 + 1.5 * step, y0 - 34)]
    for i in range(k):
        for j in range(k):
            x, y = x0 + j * step, y0 + i * step
            if j < k - 1: o.append(f'<line x1="{x}" y1="{y}" x2="{x + step}" y2="{y}" stroke="{RING_C}" stroke-width="2.5"/>')
            if i < k - 1: o.append(f'<line x1="{x}" y1="{y}" x2="{x}" y2="{y + step}" stroke="{RING_C}" stroke-width="2.5"/>')
    for i in range(k):   # wrap-around links: dashed stubs leaving the edge nodes (they connect to the opposite edge)
        y = y0 + i * step; xl, xr = x0, x0 + (k - 1) * step
        o.append(f'<line x1="{xl}" y1="{y}" x2="{xl - 26}" y2="{y}" stroke="{RING_C}" stroke-width="2" stroke-dasharray="4 3"/>'
                 f'<line x1="{xr}" y1="{y}" x2="{xr + 26}" y2="{y}" stroke="{RING_C}" stroke-width="2" stroke-dasharray="4 3"/>')
        x = x0 + i * step; yt, yb = y0, y0 + (k - 1) * step
        o.append(f'<line x1="{x}" y1="{yt}" x2="{x}" y2="{yt - 26}" stroke="{RING_C}" stroke-width="2" stroke-dasharray="4 3"/>'
                 f'<line x1="{x}" y1="{yb}" x2="{x}" y2="{yb + 26}" stroke="{RING_C}" stroke-width="2" stroke-dasharray="4 3"/>')
    for i in range(k):
        for j in range(k):
            o.append(f'<circle cx="{x0 + j * step}" cy="{y0 + i * step}" r="9" fill="#fff" stroke="{INK}" stroke-width="1.5"/>')
    o.append(f'<text x="{x0 + 1.5 * step}" y="{y0 + (k - 1) * step + 44}" text-anchor="middle" class="tk">dashed: wrap-around links back to the other side</text>')
    return "".join(o)

figs["net_torus"] = (svg_open(720, 270) + torus_2d(90, 62, 50) +
    ring_panel(4, False, 520, 130, 62, "One ring (one dimension)", ["each node: 2 links per dimension, 6 in total", "all links 1 hop: path losses nearly equal"]) + "</svg>")
legend_net = (f'<line x1="150" y1="18" x2="180" y2="18" stroke="{RING_C}" stroke-width="3"/><text x="186" y="22" class="lg">torus (ring) link: 1 hop</text>'
              f'<line x1="380" y1="18" x2="410" y2="18" stroke="{EXP_C}" stroke-width="2.5" stroke-dasharray="7 4"/><text x="416" y="22" class="lg">express lightpath to the opposite node</text>')
figs["net_bypass"] = (svg_open(720, 300) + legend_net +
    ring_panel(4, True, 190, 150, 62, "Ring of 4 + express links", ["express path passes 1 node: +1 &#215; L_pass", "(4&#215;4&#215;4 torus, Fig. 15)"]) +
    ring_panel(8, True, 530, 150, 74, "Ring of 8 + express links", ["express path passes 3 nodes: +3 &#215; L_pass", "(8&#215;8&#215;8 torus, Fig. 16)"]) + "</svg>")

# ---------------- tables ----------------
usage_rows = []
_u = list(csv.DictReader(open(os.path.join(RES, "rs_line_usage.csv"))))
for case, lab in (("300GHz_32lines", "300 GHz, 32 lines"), ("300GHz_all36", "300 GHz, all 36"), ("200GHz_all52", "200 GHz, all 52")):
    r1 = [r for r in _u if r["comb_case"] == case and r["workload"] == "halo_elongX" and r["design"] == "P1"][0]
    r2 = [r for r in _u if r["comb_case"] == case and r["workload"] == "halo_elongX" and r["design"] == "P2"][0]
    mix = ", ".join(f'{r1["lines_" + k + "G"]} &times; {k} Gb/s' for k in ("32", "24", "16", "8") if int(r1["lines_" + k + "G"]))
    io = sum(int(r1["lines_" + k + "G"]) * int(k) for k in ("32", "24", "16", "8"))
    usage_rows.append([lab, r1["lines_available"], mix, r1["lines_unused"], f"{io} Gb/s",
                       f'{float(r1["laser_W"]):.2f} / {float(r2["laser_W"]):.2f} W'])

def table(head, rows, cls=""):
    h = "".join(f"<th>{x}</th>" for x in head)
    b = "".join("<tr>" + "".join(f"<td>{x}</td>" for x in r) + "</tr>" for r in rows)
    return f'<table class="{cls}"><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table>'

def nz(v, d=2):
    v = float(v)
    return "&ndash;" if math.isnan(v) else f"{v:.{d}f}"

full_rows = []
for c in rs.CASES:
    for w in WLS:
        for d in D5:
            r = main[(c, w, d)]
            full_rows.append([c.replace("_", " "), WL[w], d, r["bandwidth_xyz_Gbps"], nz(r["time_us"], 0), nz(r["laser_W"], 3),
                              nz(r["node_W"], 2), nz(1000 * float(r["energy_J_per_iter"]), 0),
                              "yes" if float(r["feasible_fraction"]) == 1 else "no"])

tol_rows = []
for tol in (0.05, 0.10):
    for w in WLS:
        out = tol200[(tol, w)]
        tol_rows.append([f"{tol:.0%}", WL[w]] + [("&ndash;" if out[d]["setting"] is None else
                         f'{rs.fmt_b(out[d]["setting"])}: {out[d]["laser"]:.2f} W') for d in ("O-B", "P1", "P2")])

# ---------------- HTML ----------------
P2n = F(MC, "halo_elongX", "P2", "node_W")
Pn = F(MC, "halo_elongX", "P1", "node_W")
c36 = F("300GHz_all36", "halo_cubic", "P1", "laser_W")
c52 = F("200GHz_all52", "halo_cubic", "P1", "laser_W")

doc = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>E6488 Simulation Results</title>
<style>
@page {{ size: letter; margin: 0.7in 0.75in; }}
body {{ font-family: Helvetica, Arial, sans-serif; color:{INK}; font-size: 10.5pt; line-height: 1.42; }}
h1 {{ font-size: 21pt; margin: 0 0 4px; }}
h2 {{ font-size: 14.5pt; margin: 22px 0 6px; break-after: avoid; }}
h3 {{ font-size: 11.5pt; margin: 14px 0 4px; break-after: avoid; }}
p {{ margin: 5px 0 7px; }}
.sub {{ color:{INK2}; margin-bottom: 14px; }}
.tiles {{ display:flex; gap:10px; margin: 12px 0 10px; }}
.tile {{ flex:1; background:#f4f6f9; border-radius:8px; padding:9px 11px; }}
.tile .n {{ font-size: 19pt; font-weight: 700; }}
.tile .l {{ font-size: 9pt; color:{INK2}; }}
figure {{ margin: 10px 0 12px; break-inside: avoid; }}
figcaption {{ font-size: 9.3pt; color:#333; margin-top: 2px; }}
figcaption b {{ color:{INK}; }}
table {{ border-collapse: collapse; width: 100%; font-size: 9.2pt; margin: 6px 0 10px; break-inside: auto; }}
thead {{ display: table-header-group; }}
tr {{ break-inside: avoid; }}
th, td {{ border-bottom: 1px solid #e2e2e2; padding: 3.5px 6px; text-align: left; vertical-align: top; }}
th {{ background:#f4f6f9; font-weight: 600; }}
table.small {{ font-size: 8.3pt; }} table.small td, table.small th {{ padding: 2px 5px; }}
.eq {{ font-family: "Courier New", monospace; background:#f4f6f9; padding: 6px 10px; border-radius:6px; margin:6px 0; font-size:9.6pt; white-space: pre; }}
.box {{ background:#f4f6f9; border-radius:8px; padding:8px 12px; margin:8px 0; break-inside: avoid; }}
.pb {{ break-before: page; }}
.bangs {{ display:flex; gap:10px; margin: 4px 0 10px; }}
.bang {{ flex:1; background:#fdf0f4; border:1.5px solid #d6336c; border-radius:8px; padding:7px 11px; font-size:9pt; break-inside: avoid; }}
.bang.b2 {{ background:#eef4fb; border-color:#1757ac; }}
.bang h4 {{ margin: 0 0 4px; font-size: 10.5pt; }}
.bang ul {{ margin: 2px 0 0; padding-left: 15px; }} .bang li {{ margin: 1.5px 0; }}
ul {{ margin: 4px 0 8px; padding-left: 20px; }} li {{ margin: 2px 0; }}
.swatch {{ display:inline-block; width:9px; height:9px; border-radius:2px; margin-right:4px; }}
</style></head><body>

<h1>E6488 Simulation Results: What Does Optical Power Steering Buy?</h1>
<div class="sub">64-node 4&times;4&times;4 torus, 1.024 Tb/s per node &middot; SST speed model + calibrated link-budget power model &middot; 300 GHz comb, 32 lines &middot; v2 (2026-12-12): 12 OCS ports per node, 1 pJ/b optical link electronics, bypass sweep to 5 dB</div>

<div class="tiles">
<div class="tile"><div class="n">&minus;{bp_lo:.0f}% &rarr; &minus;{bp_max:.0f}%</div><div class="l">laser saved by power steering in a torus with optical bypass (all-to-all traffic, {min(BP_LP):g}&ndash;{BP_OK:g} dB per bypassed node)</div></div>
<div class="tile"><div class="n">&minus;{st_sav[0]:.0f}%</div><div class="l">laser saved by power steering in the plain torus, where all paths lose about the same (0.14 dB spread)</div></div>
<div class="tile"><div class="n">+{ab["P2"]["speed"]:.1f}%</div><div class="l">speed from moving lines between directions with rings, no OCS (uneven halo)</div></div>
<div class="tile"><div class="n">&mu;s vs. ms</div><div class="l">rings retune in 1&ndash;100 &mu;s; an OCS takes 10&ndash;20 ms</div></div>
</div>

<div class="bangs">
<div class="bang"><h4>Main results</h4><ul>
<li><b>Bypass torus, Fig. 14:</b> bypass paths add loss, so without steering the laser climbs. Steering gives the lossy paths to the strong comb lines and saves {bp_lo:.0f}&ndash;{bp_max:.0f}% of the laser compared with the same bypass network without steering (all-to-all, {min(BP_LP):g}&ndash;{BP_OK:g} dB per bypassed node), keeping it at the plain-torus level. Steering makes bypass free in laser power; it does not make bypass save power or time.</li>
<li><b>Far traffic, Fig. 18:</b> when most traffic goes far (interleaved jobs, tornado, opposite-node and bit-complement patterns), express links with ring steering make jobs {F2_GAIN_LO:.0f}&ndash;{F2_GAIN_HI:.0f}% faster (opposite-node pairs {F2_X_HI:.1f}&times;) at the plain-torus laser, and never slower on near traffic (steering picks 0% express). A fixed express share without steering slows halos up to {-F2_FIX_LOSS:.0f}% and needs {100 * (f2("halo_cubic", "laser_express_fixed_1dB_W") / f2("halo_cubic", "laser_plain_W") - 1):.0f}% more laser at 1 dB per node.</li>
<li><b>Larger torus, Fig. 16 + table:</b> with 8 nodes per ring each express path passes 3 nodes, so steering saves more ({float(bpe8[(fm8, 1.0)]["laser_saving_pct"]):.0f}% at 1 dB, {float(bpe8[(fm8, 2.0)]["laser_saving_pct"]):.0f}% at 2 dB). For compact and fragmented jobs bypass does not make them faster: with the node's bandwidth fixed, moving bandwidth to express links slows neighbour traffic (best case {-FFT8_G:.0f}% for FFT).</li>
<li><b>Plain torus, Fig. 5:</b> paths differ little, so steering saves {st_sav[0]:.0f}% at the measured OCS spread, rising to {st_sav[3]:.0f}% at 1.5 dB.</li>
<li><b>Same speed, less laser, Fig. 11:</b> matching a fixed optical torus's speed, steering needs up to 75% less laser on uneven traffic.</li>
<li><b>Fast retuning, Fig. 12:</b> retuning rings every traffic phase is {ph_gain("net", "halo_elongX+halo_elongZ", "P2"):.1f}% faster than any fixed setting; an OCS (10&ndash;20 ms) cannot do this.</li>
</ul></div>
<div class="bang b2"><h4>What was tested</h4><ul>
<li><b>Designs:</b> E electrical; O-A/O-B with an OCS, no steering; <b>P1</b> OCS + steering; <b>P2</b> steering with tunable rings, no OCS; O0/O0-R fixed optical torus (no steering).</li>
<li><b>Networks:</b> 4&times;4&times;4 torus (64 nodes); the same with express <i>bypass</i> links to the opposite node of each ring; 8&times;8&times;8 bypass torus (512 nodes).</li>
<li><b>Traffic:</b> halo exchange (even and uneven), 3D FFT, all-to-all; jobs that switch between two patterns; compact, fragmented (random placement) and far-traffic jobs (interleaved, tornado, opposite-node, bit-complement).</li>
<li><b>Method:</b> SST simulates run time for each bandwidth split; a calibrated link budget finds the smallest pump that lets every comb line reach its receiver, with and without steering.</li>
<li><b>Sweeps:</b> path-loss spread, loss per bypassed node (0.25&ndash;5 dB, sourced), NIC speed, retune time, OCS ports and link electronics.</li>
</ul></div>
</div>

<h2>Summary</h2>
<p><b>Power steering</b> means choosing which comb line goes to which link (and at what rate), so that strong lines serve the links that need the most power. The results separate into three kinds of benefit, and only the first is unique to a comb:</p>
<p><b>A. Unique to power steering: the comb's lines are unequal (16.6 dB from strongest to weakest), so where each line goes matters.</b></p>
<ul>
<li><b>Large saving when paths differ.</b> In a torus with optical bypass (lightpaths that pass through intermediate nodes), far destinations get lossy paths. Giving those paths to the strong lines keeps the pump low: steering saves {bp_lo:.0f}&ndash;{bp_max:.0f}% of the laser for all-to-all traffic at {min(BP_LP):g}&ndash;{BP_OK:g} dB per bypassed node (Section 8.3). Above {BP_OK:g} dB even the steered design needs more pump than the comb was measured at. Bypass also speeds things up when most traffic goes far: with steering choosing the express share per job, interleaved, tornado, opposite-node and bit-complement traffic run {F2_GAIN_LO:.0f}&ndash;{F2_GAIN_HI:.0f}% faster, and near-neighbour jobs lose nothing (Section 8.5); for compact and fragmented jobs it does not help (Section 8.4). One caveat: the ring tuning that steering needs costs 0.04&ndash;1.4 W per node depending on how far rings must tune (Section 8.6).</li>
<li><b>Small saving in the plain torus.</b> All links are one short hop with nearly equal loss, so steering saves only {st_sav[0]:.0f}% (Urata's 0.14 dB spread); {st_sav[4]:.0f}% if links may run at mixed rates.</li>
</ul>
<p><b>B. Shared with other fast photonic switches: rings can move bandwidth.</b></p>
<ul>
<li>Moving comb lines between directions (P2) makes the torus reconfigurable without an OCS: +{ab["P2"]["speed"]:.1f}% on uneven halos at the same power, and retuning in microseconds lets it follow traffic that changes during a job (1&ndash;6% faster than any fixed setting, Section 8.2). Any switch this fast and this cheap would do the same.</li>
</ul>
<p><b>C. Not caused by steering: node-power differences.</b></p>
<ul>
<li>P2 uses {N_P2:.1f} W per node vs. {N_P1:.1f} W for P1 because it has no OCS ({OCS_W:.1f} W with {rs.F_FIBERS} ports), and vs. {N_E:.1f} W for E because optical links cost less per bit than electrical SerDes (1 vs. 5.3 pJ/b). The laser is ~1 W of the node, so laser savings move node power only where they are large (bypass: up to {bp_node_ok:.0f}% at {BP_OK:g} dB).</li>
</ul>

<h2>1. What was compared</h2>
<p>The designs form a 2&times;2 comparison (OCS or not, steering or not), plus the electrical torus and a conventional OCS design:</p>
{table(["", "No steering", "With steering"], [
 ["<b>No OCS</b>", f'<span class="swatch" style="background:{COL["O0"]}"></span><b>O0</b> fixed optical torus', f'<span class="swatch" style="background:{COL["P2"]}"></span><b>P2</b> lines steered between directions by tunable rings'],
 ["<b>With OCS</b>", f'<span class="swatch" style="background:{COL["O-B"]}"></span><b>O-B</b> OCS moves fibers; lines fixed to ports, rates adapt', f'<span class="swatch" style="background:{COL["P1"]}"></span><b>P1</b> OCS moves fibers; lines steered to ports, rates chosen'],
])}
{table(["Design", "How bandwidth is set", "Line/rate assignment", "OCS?"], [
 [f'<span class="swatch" style="background:{COL["E"]}"></span><b>E</b> electrical', "Fixed: 170.7 Gb/s per direction (uniform)", "PAM4 SerDes, 5.3 pJ/b [8]", "no"],
 [f'<span class="swatch" style="background:{COL["O-A"]}"></span><b>O-A</b> conventional optical', f"OCS re-splits {rs.F_FIBERS} fibers per workload", "no steering: lines in wavelength order, all at full rate; laser sized for the weakest line", "yes"],
 [f'<span class="swatch" style="background:{COL["O-B"]}"></span><b>O-B</b> rates adapt', "OCS, any bandwidth setting", "no steering: lines fixed to ports in wavelength order; each port's rate adapts", "yes"],
 [f'<span class="swatch" style="background:{COL["P1"]}"></span><b>P1</b> OCS + steering', "OCS, any bandwidth setting", "steering: strongest lines to the hardest links; rate per line chosen", "yes"],
 [f'<span class="swatch" style="background:{COL["P2"]}"></span><b>P2</b> steering, no OCS', "fixed fibers; bandwidth moved by moving lines", "steering: tunable rings put any line on any direction; rate per line chosen", "no"],
 [f'<span class="swatch" style="background:{COL["O0"]}"></span><b>O0</b> fixed optical torus', "fixed, uniform", "no steering: all 32 lines at 32 Gb/s", "no"],
])}
<figure>{figs["net_torus"]}<figcaption><b>Network.</b> A 4&times;4&times;4 torus: 64 nodes, each linked to its two neighbours in x, y and z (6 links), with the ends of every row joined back to the start. Every link is one short hop, so all paths lose about the same amount of light. Each node's 1.024 Tb/s is split over these 6 links; the designs differ in how that split can change.</figcaption></figure>
<p><b>Workloads</b> (Ember motifs, one rank per node, communication only): Halo3D cubic (64&sup3; per rank), Halo3D elongated in X (32&times;128&times;128) and in Z (128&times;128&times;32), each 4 iterations; FFT3D 128&sup3; with 8&times;8 pencils, 2 iterations.</p>
<p><b>Comb:</b> the 32 strongest lines of the 300 GHz state of Cullen [3] Fig. 1b, rates 32/16/8 Gb/s per line (1.024 Tb/s per node). Other comb cases (200 GHz, using every line) are in Appendix A and B.</p>

<h2>2. Method</h2>
<h3>2.1 Speed (SST)</h3>
<p>A custom SST topology (<code>e6488.torus_bw</code>) gives each torus dimension its own link bandwidth, which Merlin's built-in torus cannot do for nearest-neighbour traffic. Two sweeps were run: (a) every split of 24 fiber units over X, Y and Z (55 splits &times; 4 workloads), used for E and O-A; (b) a grid of per-direction bandwidths B<sub>x</sub>, B<sub>y</sub>, B<sub>z</sub> &isin; {{32, 64, 96, 128, 160, 192, 224, 256, 320, 384}} Gb/s (4000 runs), used for O-B, P1 and P2. Because SST's endpoint model caps a node near 13 GB/s, the network runs at 1/16 of the real bandwidth; times are reported in SST units and should be read as ratios between designs.</p>
<h3>2.2 Picking a bandwidth setting (2% rule)</h3>
<p>For each workload, t<sub>ref</sub> is the fastest time any setting with total node I/O &le; 1.024 Tb/s achieves. Every setting within 2% of t<sub>ref</sub> is allowed. Each design picks the allowed setting that costs it the least power. E and O0 have fixed uniform bandwidth.</p>
<h3>2.3 Link budget per comb line</h3>
<p>A comb line k can carry rate r on a path with loss L<sub>path</sub> if</p>
<div class="eq">P_line,k + g  &ge;  S(r) + L_TX + L_RX + L_extra + L_path + M

S(r)   = &minus;22.37 dBm + 3.01 dB &middot; log2(r / 16 Gb/s)     receiver sensitivity
L_TX   = 12.22 + 0.10 (N_ring &minus; 1) dB,  L_RX = 1.82 + 0.10 (N_ring &minus; 1) dB   (calibrated; N_ring = 8 at 300 GHz)
L_extra = 1 dB (fan-out, connectors),  M = 2 dB margin
L_path = OCS insertion loss, drawn per fiber from Urata Fig. 9a (mean 0.88 dB, std 0.14 dB); 0 for P2/O0</div>
<p>All lines scale together with the pump: g is the pump setting in dB relative to the pump at which Cullen measured the comb. The laser power is</p>
<div class="eq">P_laser = P_pump,0 &middot; 10^(g/10) / WPE,    P_pump,0 = &Sigma; (all line powers) / CE,    WPE = 35%</div>
<p>For each design and bandwidth setting the model finds the smallest g that delivers every direction's bandwidth (binary search), then averages over 100 random draws of the OCS losses (Monte Carlo). Steering is modelled as: sort lines by power and links by requirement, give the strongest line to the hardest link, and choose each line's rate.</p>
<h3>2.4 Node power</h3>
<div class="eq">E:        P_node = P_router + 5.3 pJ/b &middot; (node bits/s)
optical:  P_node = P_router + {ps.E_OPT_LINK_PJ:g} pJ/b &middot; (bits/s) + P_laser + 0.1 W heater + 0.6 mW &middot; (rings)  [+ {rs.F_FIBERS} &times; 0.79 W OCS]</div>
<p>P_router = 10 W in every design. The OCS term (Palomar: 108 W / 136 ports) applies to O-A, O-B and P1. Energy per iteration = 64 nodes &times; P_node &times; run time / iterations.</p>

<h2 class="pb">3. What steering does, isolated</h2>
<p>Each pair of bars below is the same architecture with and without steering (elongated-X halo, the workload where moving bandwidth helps). Grey = no steering, red = with steering.</p>
<div style="display:flex; gap:6px; align-items:center; margin:4px 0 0 4px; font-size:9.5pt;"><span class="swatch" style="background:{COL["nost"]}"></span>no steering (O0 / O-B) &nbsp;&nbsp; <span class="swatch" style="background:{COL["st"]}"></span>with steering (P2 / P1)</div>
<figure><div style="display:flex; gap:4px;"><div style="flex:1">{figs["ab_speed"]}</div><div style="flex:1">{figs["ab_laser"]}</div><div style="flex:1">{figs["ab_energy"]}</div></div>
<figcaption><b>Figure 1.</b> Effect of steering alone. <b>Left, speed:</b> without an OCS, steering is the only way to move bandwidth, so it turns a fixed torus (0%) into a reconfigurable one (+{ab["P2"]["speed"]:.1f}%); with an OCS, the switch already provides the speed-up, so steering adds none. <b>Middle, laser:</b> without an OCS all paths have the same loss and every line runs at 32 Gb/s, so steering cannot lower the pump; with an OCS it saves {100 * (1 - ab["P1"]["laser"] / ab["O-B"]["laser"]):.0f}% by pairing strong lines with lossy fibers. <b>Right, network energy per iteration:</b> steering saves {100 * (1 - ab["P2"]["energy"] / ab["O0"]["energy"]):.1f}% without an OCS (faster at equal power) and {100 * (1 - ab["P1"]["energy"] / ab["O-B"]["energy"]):.1f}% with one.</figcaption></figure>
{table(["Design", "OCS", "Steering", "Run-time reduction vs. E", "Laser (W)", "Node (W)", "Energy/iter (mJ)"], [
 ["O0", "no", "no", f'{ab["O0"]["speed"]:.1f}%', f'{ab["O0"]["laser"]:.3f}', f'{ab["O0"]["node"]:.2f}', f'{ab["O0"]["energy"]:.0f}'],
 ["P2", "no", "yes", f'{ab["P2"]["speed"]:.1f}%', f'{ab["P2"]["laser"]:.3f}', f'{ab["P2"]["node"]:.2f}', f'{ab["P2"]["energy"]:.0f}'],
 ["O-B", "yes", "no", f'{ab["O-B"]["speed"]:.1f}%', f'{ab["O-B"]["laser"]:.3f}', f'{ab["O-B"]["node"]:.2f}', f'{ab["O-B"]["energy"]:.0f}'],
 ["P1", "yes", "yes", f'{ab["P1"]["speed"]:.1f}%', f'{ab["P1"]["laser"]:.3f}', f'{ab["P1"]["node"]:.2f}', f'{ab["P1"]["energy"]:.0f}'],
])}
<div class="box"><b>Reading this correctly.</b> P2's node power ({N_P2:.1f} W) is far below the OCS designs ({N_P1:.1f} W) because it has no OCS, not because steering saves laser power: P2 and O0 have identical lasers. What steering contributes is the ability to reconfigure bandwidth <i>without</i> an OCS. Without steering, getting the speed-up would require an OCS and its {OCS_W:.1f} W per node.</div>

<h2>4. Speed: when does moving bandwidth help?</h2>
<figure>{figs["speed"]}<figcaption><b>Figure 2.</b> Run-time reduction relative to the uniform electrical torus (E); O0 is identical to E (0%). O-A re-splits {rs.F_FIBERS} fibers with the OCS (v2), so its bandwidth comes in coarser steps. O-B and P1 also use the OCS but choose their bandwidth from the grid within the 2% rule; P2 reaches the same bandwidths by moving comb lines between directions instead of fibers. O-B, P1 and P2 choose the same setting on every workload, so their bars are equal. Negative = slightly slower than E but within the 2% limit.</figcaption></figure>
{table(["Workload", "E time (&mu;s)", "O-A setting (Gb/s x/y/z)", "O-A time", "O-B/P1/P2 setting", "O-B/P1/P2 time"],
       [[a, f"{b:.0f}", c, f"{d:.0f}", e, f"{f:.0f}"] for a, b, c, d, e, f in speed_rows])}
<ul>
<li>Uneven traffic (elongated halo) is where reconfiguration pays: the best split follows roughly the square root of the per-dimension traffic, because Ember's Halo3D exchanges one dimension after another.</li>
<li>For cubic halo and FFT the uniform split is already best, so no design can beat E.</li>
<li>O-B, P1 and P2 reach 256/128/128 (and 128/128/256) Gb/s on the elongated halos and gain 9.1%. With only {rs.F_FIBERS} fibers, O-A can split bandwidth only in {rs.NODE_FULL // rs.F_FIBERS:.0f} Gb/s steps (256/171/85), so it gains {100 * (1 - F(MC, 'halo_elongX', 'O-A', 'time_us') / F(MC, 'halo_elongX', 'E', 'time_us')):.1f}%.</li>
</ul>

<h2>5. Steering and laser power</h2>
<p>Each comb line must exceed the threshold for the rate it carries on its path. Raising the pump by g dB lifts every line by g dB but costs laser power on all lines, including strong ones that do not need it. The pump is therefore set by the <i>worst-matched</i> pair of line and link. Steering improves that worst pair; it can only help when links differ, either in path loss or in the rate they need.</p>
<figure>{figs["comb300"]}<figcaption><b>Figure 3.</b> 300 GHz comb at Cullen's measured pump (g = 0), with the power each rate needs (including mean OCS loss; P2 and O0 need 0.88 dB less). {cnt300["hi"]} of {n300} lines already work at 32 Gb/s, {cnt300["mid"]} only at 16 Gb/s, {cnt300["lo"]} only at 8 Gb/s, {cnt300["none"]} are too weak. Dashed outlines mark the 4 lines outside the 32 strongest.</figcaption></figure>
<figure>{figs["laser_main"]}<figcaption><b>Figure 4.</b> Laser power per node, main case (all workloads). Every line must run at 32 Gb/s here, so steering can only exploit path-loss differences: P1 saves 4% over O-A/O-B. P2's lower value is not steering: it has no OCS loss (0.88 dB less to cover), and the fixed optical torus O0 has the same {O0_laser:.3f} W.</figcaption></figure>
<figure>{figs["steer"]}<figcaption><b>Figure 5.</b> Laser power with and without steering, same OCS and same bandwidth setting. The first four pairs vary the spread of the OCS insertion loss (elongated-X halo): steering saves {st_sav[0]:.0f}% at Urata's measured 0.14 dB, {st_sav[1]:.0f}% at 0.55 dB, {st_sav[2]:.0f}% at 1.1 dB and {st_sav[3]:.0f}% at 1.5 dB. Both rise with the spread, because a wider spread adds loss to the fibers (measured up from the best fiber Urata reports). Without steering the pump must rise until the weakest line can cover whatever fiber it lands on; with steering the weakest lines get the best fibers, so the pump rises much less. The last pair allows 5% slowdown (cubic halo), so the network runs at 960 Gb/s and links need mixed rates; steering puts the weak lines on the slow links and saves {st_sav[4]:.0f}%.</figcaption></figure>
<div class="box"><b>When does steering pay?</b> Only when links differ. With Urata's measured OCS (very uniform) and every line at full rate, the gain is small ({st_sav[0]:.0f}%). It grows with (1) larger path-loss differences, e.g. different fiber lengths, connectors or a less uniform switch, and (2) rate mixing, which happens when the network has more capacity than the workload needs: extra lines, or a small slowdown allowance. Appendix A shows the rate-mixing case with every comb line in use (&minus;31% to &minus;50% laser).</div>

<h2>6. Whole-node power and energy</h2>
<figure>{figs["node"]}<figcaption><b>Figure 6.</b> Power per node, by component (elongated-X halo; the other workloads are the same to &plusmn;0.01 W). The router and, where present, the OCS dominate; the laser is 3&ndash;9% of an optical node. The difference between P1 and P2 is the OCS, not the laser.</figcaption></figure>
<div class="box"><b>Why is the OCS so expensive here?</b> An OCS is cheaper than an electrical switch <i>per bit</i> when each port carries a lot of traffic, because its power per port does not depend on the data rate. Three things make it expensive in this model:
<ul>
<li><b>Each port carries little traffic.</b> Palomar uses 108 W for 136 ports, about 0.79 W per port. In a datacenter each port carries 400&ndash;800 Gb/s, so that is about 1&ndash;2 pJ/b. v1 gave each node 24 fibers of only 42.7 Gb/s each, i.e. 0.79 W / 42.7 Gb/s &asymp; 18.6 pJ/b, about twice the router (10 W / 1.024 Tb/s &asymp; 9.8 pJ/b). v2 uses {rs.F_FIBERS} fuller fibers ({rs.NODE_FULL / rs.F_FIBERS:.0f} Gb/s each, several comb lines per fiber): {OCS_PJ:.1f} pJ/b, {OCS_W:.1f} W per node.</li>
<li><b>It replaces nothing.</b> In a datacenter an OCS replaces a layer of electrical packet switches. In this torus the nodes are wired directly to their neighbours, so E has no switch at all; the OCS is pure added power.</li>
<li><b>The rating is for a large datacenter switch.</b> 108 W is Palomar's maximum for 136 ports, and it does not shrink with the traffic per port; a small switch built for one torus might use less per port.</li>
</ul>
The table below shows how node power depends on the port count and on the optical link electronics; Figure 9 shows the dependence on power per port.</div>
<figure>{figs["energy"]}<figcaption><b>Figure 7.</b> Network energy per iteration (64 nodes &times; power &times; time per iteration). P2 and O0 (both optical, no OCS) are the lowest on every workload. P2 beats O0 only where it is faster (elongated halos); on cubic halo and FFT they are within 1%.</figcaption></figure>
<p><b>Optical link electronics (v2).</b> v1 charged the optical links only a driver and receiver amplifier (0.14 pJ/b), against a full electrical SerDes (5.3 pJ/b), which flattered optics. v2 charges {ps.E_OPT_LINK_PJ:g} pJ/b for the complete optical link electronics (driver, TIA, clock recovery/retiming, SerDes interface): reported silicon-photonic links range from sub-pJ/b [E1] to 3.3 pJ/b [E2] (sources in Appendix D). With this, P2 is {P2_LEAD:.0f}% below E. Node power (W, elongated-X halo) for other choices:</p>
{table(["Optical link electronics", "E", "P2 (no OCS)", "P1, 6 OCS ports", "P1, 12 ports", "P1, 24 ports"], sens_rows, "small")}
<p>P2 stays below E for any optical link electronics below ~{(N_E - (N_P2 - ps.E_OPT_LINK_PJ * 1.024)) / 1.024:.1f} pJ/b; the OCS designs stay above E at Palomar's per-port rating for every port count shown.</p>

<h2>7. Reconfiguration and OCS power</h2>
<h3>7.1 How long can reconfiguration take?</h3>
<p>O-A, O-B and P1 change bandwidth by moving fibers in the OCS (MEMS mirrors, 0.1&ndash;20 ms). P2 has no OCS: it changes bandwidth by thermally retuning ring filters so that comb lines drop on different directions, which takes microseconds (1&ndash;100 &mu;s modelled).</p>
<figure>{figs["d2"]}<figcaption><b>Figure 8.</b> Iterations a configuration must be held to repay one reconfiguration, vs. E, on elongated-X halo (log&ndash;log; values below 1 mean it pays back within the first iteration). In run time, O-A saves 49 &mu;s per iteration, so a 10 ms OCS reconfiguration needs 202 iterations and 20 ms needs 405 (the same for O-B and P1). P2 saves the same 49 &mu;s but retunes in 1&ndash;100 &mu;s, so it pays back after 0.02&ndash;2 iterations: it can reconfigure for every communication phase. Cubic halo and FFT gain no speed, so they never pay back in time.</figcaption></figure>
<p>Caveat: steering between rates can also require a different pump power. The model assumes the pump can be changed as fast as the rings; if the comb needs time to restabilise after a pump change, rate changes would be slower than line moves at a fixed pump.</p>
<h3>7.2 How much power may an OCS port use?</h3>
<figure>{figs["d1"]}<figcaption><b>Figure 9.</b> Node power of P1 vs. OCS power per port (elongated-X halo). P1 matches E's node power at {X24:.2f} W/port with 24 ports per node, or {X12:.2f} W/port with 12 ports (v2 default). On energy per iteration (which credits the speed-up) the limits are {D1E[24]:.2f} / {D1E[12]:.2f} W/port. Palomar's rating, 0.79 W/port, is {ps.P_OCS_PORT / D1E[12]:.1f}&ndash;{ps.P_OCS_PORT / X24:.1f}&times; too high. O-A and O-B give the same limits within 0.01 W.</figcaption></figure>

<h2>8. Two follow-up tests</h2>
<p>Both tests use a fixed optical torus with adaptive rates, <b>O0-R</b>, as the &ldquo;no steering&rdquo; reference: each direction keeps its own fixed block of comb lines (6/6/5/5/5/5) but links may lower their rate. It is the fairest version of O0, because it is allowed every power saving except moving lines between directions.</p>
<h3>8.1 Does a narrow NIC leave room to save power?</h3>
<p><b>Idea.</b> If the NIC (the &ldquo;on-ramp&rdquo;) is slower than the links, the links sit partly idle, so steering could run them at lower rates and lower laser power without slowing the job. <b>Test.</b> The full SST bandwidth grid was rerun with the NIC limited to 0.75, 0.5 and 0.25 of the node's total link bandwidth (11,760 runs).</p>
<figure>{figs["nic_speed"]}<figcaption><b>Figure 10.</b> P2's run-time reduction vs. E as the NIC narrows. Halving the NIC changes nothing: Ember's halo sends along one dimension at a time, so the NIC only feeds two of the six links at once. At 0.25&times; every design slows by 6&ndash;20%, but steering still pays: P2 gains {100 * (1 - npv("0.25", "halo_elongX", "P2", "time_us") / npv("0.25", "halo_elongX", "E", "time_us")):.0f}% / {100 * (1 - npv("0.25", "halo_elongZ", "P2", "time_us") / npv("0.25", "halo_elongZ", "E", "time_us")):.0f}% on the elongated halos.</figcaption></figure>
<div class="box"><b>Result: the expected power saving did not appear.</b> Even at 0.25&times;, the fastest setting is still the full-power one for every design (P2 stays at 0.996 W laser, O-B/P1 at 1.21/1.16 W). The traffic is bursty: while one dimension is active its links are still the bottleneck, even though the NIC is slow on average. A narrow NIC therefore slows the job without creating idle link capacity that steering could turn into power savings. Workloads that keep all six directions busy at once would be needed to test the idea properly.</div>
<p><b>What does show a power saving: steering held to the same speed.</b> If P2 only has to match the run time of the fixed torus (O0-R) instead of beating it, it can reach that speed with much weaker lines, because it moves lines to the direction that needs them:</p>
<figure>{figs["nic_noocs"]}<figcaption><b>Figure 11.</b> Laser power at equal run time (within 2%): O0-R (no steering) vs. P2 held to O0-R's speed. On elongated-Z halo steering cuts the laser by {100 * (1 - npv("net", "halo_elongZ", "P2@O0-R", "laser_W") / npv("net", "halo_elongZ", "O0-R", "laser_W")):.0f}% with a full NIC and {100 * (1 - npv("0.25", "halo_elongZ", "P2@O0-R", "laser_W") / npv("0.25", "halo_elongZ", "O0-R", "laser_W")):.0f}% at 0.25&times;; on FFT by {100 * (1 - npv("net", "fft3d", "P2@O0-R", "laser_W") / npv("net", "fft3d", "O0-R", "laser_W")):.0f}%. With a full NIC on elongated-X halo, O0-R's six-line blocks already favour X, so there steering buys speed (5%) rather than power; at 0.25&times; it cuts the laser by 75% (table). Node power falls by at most 0.8 W (7%).</figcaption></figure>
{table(["NIC", "Workload", "Slower than fastest: P2 / O0-R / E", "Laser, no OCS: O0-R &rarr; P2 at same speed", "Laser, with OCS: O-B &rarr; P1", "Node W: E / P2"], nic_rows, "small")}
<h3>8.2 Traffic that changes during the job</h3>
<p><b>Test.</b> A job alternates between two communication phases (4 runs each): X-heavy halo &harr; Z-heavy halo, and X-heavy halo &harr; FFT. Designs that reconfigure in milliseconds (OCS) or not at all must pick one setting for the whole job. P2 can either do the same (&ldquo;steer once per job&rdquo;) or retune its rings at every phase change, paying 1 or 10 &mu;s per retune. The pump is held at the highest level either phase needs, so the laser power does not change.</p>
<figure>{figs["ph_time"]}<figcaption><b>Figure 12.</b> X-heavy &harr; Z-heavy halo: how much slower each design is than P2 steering every phase with 1 &mu;s retuning. Steering every phase is {ph_gain("net", "halo_elongX+halo_elongZ", "P2"):.1f}% faster than steering once per job, {ph_gain("net", "halo_elongX+halo_elongZ", "O0-R"):.1f}% faster than the fixed optical torus and {ph_gain("net", "halo_elongX+halo_elongZ", "E"):.1f}% faster than E (full NIC; {ph_gain("0.25", "halo_elongX+halo_elongZ", "P2"):.1f}% / {ph_gain("0.25", "halo_elongX+halo_elongZ", "O0-R"):.1f}% / {ph_gain("0.25", "halo_elongX+halo_elongZ", "E"):.1f}% at 0.25&times;). With 10 &mu;s retunes it keeps most of this lead. The OCS design with steering (P1, yellow) can only be set once per job: it reaches the same speed as P2 set once per job, at {OCS_W:.1f} W more node power. Reconfiguring the OCS at every phase change would cost 2 &times; 10&ndash;20 ms per cycle, while a whole cycle takes only ~1 ms of real time, so it would be ~{2 * 10000 * 16 / phv("net", "halo_elongX+halo_elongZ", "P1", "cycle_time_us") + 1:.0f}&ndash;{2 * 20000 * 16 / phv("net", "halo_elongX+halo_elongZ", "P1", "cycle_time_us") + 1:.0f}&times; slower (off the chart).</figcaption></figure>
<figure>{figs["ph_time_fft"]}<figcaption><b>Figure 13.</b> X-heavy halo &harr; FFT. Steering every phase is {ph_gain("net", "halo_elongX+fft3d", "P2"):.1f}% faster than steering once per job and {ph_gain("net", "halo_elongX+fft3d", "E"):.1f}% faster than E. <b>Why is E faster than the once-per-job optical designs here?</b> The FFT phase wants bandwidth split evenly over the six directions: 1.024 Tb/s / 6 = 170.7 Gb/s each, which E has. The optical designs move bandwidth in whole comb lines of 32 Gb/s, and 32 lines cannot be split evenly six ways (5.33 lines each), so the closest they get is 192/160/160 Gb/s. That small imbalance costs about 1.5%. Steering every phase recovers it: P2 uses an X-heavy split for the halo phase and 160/192/160 for the FFT phase, and ends up {ph_gain("net", "halo_elongX+fft3d", "E"):.1f}% faster than E. More, narrower lines (e.g. 48 &times; 21 Gb/s) would remove this granularity penalty.</figcaption></figure>
<div class="box"><b>Result: this is where microsecond steering clearly wins.</b> An OCS needs 10&ndash;20 ms to move fibers, far longer than one phase (~8&ndash;13 ms of SST time, ~0.5&ndash;0.8 ms real), so it cannot follow phase changes. Ring steering can, and gains 1&ndash;6% over the best single setting (any design) at the same laser power and without an OCS. The gain comes from speed, not from lower power.</div>

<h3>8.3 Torus with optical bypass (P2-style steering): where the power saving is large</h3>
<p><b>Idea.</b> In the plain torus every link is one short hop, so all paths lose about the same and it barely matters which comb line goes where (4&ndash;5% saving). With <b>optical bypass</b>, a comb line can carry data straight past intermediate nodes to a farther destination (an &ldquo;express&rdquo; lightpath) instead of being received and re-sent by every router on the way. Each node passed costs extra loss (ring through-ports, couplers, connectors), so far destinations get lossy paths and near ones get easy paths. The path losses now differ a lot, which is exactly the case steering is built for.</p>
<figure>{figs["net_bypass"]}<figcaption><b>Torus with optical bypass.</b> Each ring keeps its normal links (blue) and adds an express lightpath to the opposite node (pink). The light passes through the nodes in between without being received, so it saves router hops but picks up extra loss (L_pass) at every node it passes. Far destinations therefore get lossier paths than near ones, which is where steering helps. Line assignment uses tunable rings, as in P2 (no OCS).</figcaption></figure>
<p><b>Model</b> (power only; every case still delivers 32 lines &times; 32 Gb/s per node, so no new SST runs are needed). Each node's 32 lines are split over lightpaths in proportion to how many destinations the traffic has at each distance, using dimension-order routes on the 4&times;4&times;4 torus:</p>
<ul>
<li><b>FFT pencil transpose</b> (4 nodes along one dimension): 2 partners at 1 hop, 1 at 2 hops &rarr; 21 lines at 1 hop, 11 at 2 hops.</li>
<li><b>All-to-all</b> (every node to all 63 others): 6/15/20/15/6/1 destinations at 1&ndash;6 hops &rarr; 3/8/10/8/3/0 lines at 1&ndash;5 hops.</li>
</ul>
<p>Path loss = (hops &minus; 1) &times; pass-through loss + small component variation (Urata-shaped, 0.14 dB std). The pass-through loss is swept from {min(BP_LP):g} to {BP_HI:g} dB per node, the range the literature supports (below). <b>No steering:</b> lines are given to paths without regard to their power (averaged over 400 random assignments). <b>Steering:</b> the strongest line goes to the lossiest path.</p>
<figure><div style="display:flex; gap:4px;"><div style="flex:1">{figs["bp_pencil"]}</div><div style="flex:1">{figs["bp_a2a"]}</div></div><figcaption><b>Figure 14.</b> Laser power per node vs. loss per bypassed node. Dashed: plain torus without bypass ({bp_nb:.2f} W). Shown up to 3 dB, the range where the steered design stays within the measured comb state (4&ndash;5 dB are in the table). Without steering the laser grows quickly with path spread (to {bpv("all-to-all", 3.0, "laser_nosteer_W"):.1f} W for all-to-all at 3 dB per node). With steering it stays at {bpv("all-to-all", 3.0, "laser_steer_W"):.2f} W, close to the plain torus (0.95 W with steering). <b>Why the steered bars stay flat:</b> the pump is set by the weakest comb line (&minus;0.7 dBm). Steering keeps the weakest lines on 1-hop paths and gives the lossy paths to strong lines, which have several dB of power to spare, so the extra loss is absorbed by that spare power and the pump does not move. It rises only once the extra loss on some path exceeds the spare power of the line serving it: for all-to-all this happens at 4 dB per node (0.97 &rarr; 2.37 W, table). The 0.95&ndash;0.97 W differences come from the small per-path variation.</figure>
<p><b>How much loss per bypassed node? (sourced)</b> No paper gives a per-hop loss for exactly this network, so it is built from the parts light crosses at each node:</p>
{table(["Part", "Loss", "Source"], LOSS_SRC, "small")}
<ul>
<li><b>Light stays in fiber</b> (a fiber add-drop filter or splice at each node): ~2 connectors + filter &asymp; <b>0.3&ndash;1.5 dB</b>. Urata's OCS port (0.88 dB) is a measured example of a passive fiber hop.</li>
<li><b>Light goes onto the chip and back out</b> (through the node's 8 rings): 2 couplers (0.7&ndash;3 dB) + 2 connectors (0.15&ndash;0.75 dB) + 8 rings (0.02&ndash;0.1 dB) &asymp; <b>1.9 dB at best, 4&ndash;5 dB typical, up to 8 dB</b>.</li>
</ul>
{table(["Traffic", "Hops", "Loss per node passed (dB)", "Path spread (dB)", "Laser: no steering &rarr; steering", "Node: no steering &rarr; steering"], bp_rows, "small")}
<div class="box"><b>Result: this is the clearest benefit of power steering itself.</b> Steering saves {bpv("pencil", 0.25, "laser_saving_pct"):.0f}&ndash;{bpv("pencil", BP_HI, "laser_saving_pct"):.0f}% of the laser for the FFT pencil and {bp_lo:.0f}&ndash;{bp_max:.0f}% for all-to-all ({bp_mid:.0f}% at 1 dB per node, the fiber-level case; {bp_max:.0f}% at {BP_OK:g} dB). At 4 dB, typical for on-chip pass-through, the saving is still {bpv("all-to-all", 4.0, "laser_saving_pct"):.0f}%, but even the steered design then needs more pump than the comb was measured at. <b>Why it works:</b> the comb's lines differ by 16.6 dB (15.9 to &minus;0.7 dBm), and the weakest line sets the pump. Steering gives the long, lossy paths to the strong lines, which have power to spare, and keeps the weakest lines on 1-hop paths, so the pump does not have to rise. Without steering, a weak line sooner or later lands on a long path and the whole pump must go up to serve it. This benefit comes from the comb's uneven line powers, not from removing a switch. At {BP_OK:g} dB per node it also saves {bpv("all-to-all", BP_OK, "node_nosteer_W") - bpv("all-to-all", BP_OK, "node_steer_W"):.1f} W of node power ({bp_node_ok:.0f}%). The 4&ndash;5 dB rows need pump far beyond the measured comb state even with steering (Section 8.6), so treat them as out of range.</div>
<p><b>Limits of this test.</b> The pass-through loss depends on how bypass is built (fiber-level vs. on-chip, above), so results are given over the whole range. Only the laser is modelled: the speed benefit of bypass (skipping routers) and the extra rings needed to add/drop and pass lines are not. Steering assumes tunable rings can put any line on any lightpath, as in P2.</p>

<h3>8.4 SST check: does bypass make the torus faster?</h3>
<p><b>Test.</b> The power result above assumes the network uses bypass paths. To see whether bypass also pays off in speed, SST simulated the torus with one <b>express link</b> per dimension, joining each node to the node two hops away (a lightpath that passes one node). The node's total bandwidth is kept the same: whatever goes to the express link is taken from the normal torus links. 0% is the plain torus (it reproduces the earlier results exactly).</p>
<figure>{figs["ex_speed"]}<figcaption><b>Figure 15.</b> Run time with express links, relative to the plain torus (below 0 = faster). Only all-to-all gains, and only a little: {-A2A_GAIN:.1f}% at {A2A_F * 100:.0f}% express. FFT is at best {FFT_LOSS:.0f}% slower; halos get slower steadily, because they only talk to direct neighbours and never use the express links. The spike at 10%: all traffic to the node two hops away is routed over the express link, so a thin express link becomes a bottleneck.</figcaption></figure>
<div class="box"><b>Result, in plain words: in this small torus, bypass hardly helps speed.</b> In a ring of 4 nodes the farthest node is only 2 hops away, so an express link saves at most one hop. It helps only when traffic to all distances is sent at the same time (all-to-all). When traffic goes to one distance at a time (FFT, step-by-step exchanges), the plain torus can already split far traffic over both directions of the ring, so taking bandwidth away from the ring links costs more than the express link gives back.</div>
<p><b>Power of the 4&times;4&times;4 express network SST simulated</b> ({fm * 100:.0f}% of lines on express links, i.e. lightpaths that pass one node), with and without steering:</p>
{table(["Loss per node passed", "Laser, no steering", "Laser, steering", "Saving"], bpe_rows, "small")}
<p>So for the all-to-all case the bypass torus is {-A2A_GAIN:.1f}% faster and, with steering, keeps the laser at the plain-torus level; without steering it would pay the extra laser shown above.</p>
<p><b>Larger torus: 8 nodes per ring (8&times;8&times;8, 512 nodes).</b> With 8 nodes per ring the farthest node is 4 hops away, so the express link (to the opposite node, passing 3 nodes) can save up to 3 hops. Traffic to nodes 3&ndash;4 hops away takes the express link; nearer traffic stays on the ring. Same bandwidth budget, same sweep:</p>
<figure>{figs["ex_speed8"]}<figcaption><b>Figure 16.</b> Same as Figure 15 for the 8&times;8&times;8 torus. How to read it: the x-axis is how much of each dimension's bandwidth is moved onto the express link (0% = no bypass); the y-axis is how much longer the job takes than with no bypass (dashed line at 0). Points above the line are slower, points below are faster. FFT now gains a little: {-FFT8_G:.1f}% at {FFT8_F * 100:.0f}% express. All-to-all is now at best {A2A8_G:.0f}% slower, and halos again only get slower.</figcaption></figure>
<div class="box"><b>Result: a bigger torus does not change the picture much.</b> Express links save hops, but they do not add bandwidth: every Gb/s on an express link is taken from the ring links. That only pays off when a large share of the traffic goes far at the same time. In our workloads it rarely does: halos talk to neighbours, and the FFT and all-to-all send to one distance at a time, so the ring links (now thinner) become the bottleneck. The best case is a {max(-FFT8_G, -A2A_GAIN):.0f}% speed-up. <b>So bypass should be justified by power or latency, not by bandwidth:</b> it skips routers (less router energy and delay per message, not modelled here), and with steering its extra optical loss costs no extra laser.</div>
<p><b>Power of the 8&times;8&times;8 express network</b> ({fm8 * 100:.0f}% of lines on express links; each express lightpath passes 3 nodes, so its extra loss is 3&times; the loss per node):</p>
{table(["Loss per node passed", "Laser, no steering", "Laser, steering", "Saving", "Steered pump vs. measured point"], bpe8_rows, "small")}
<p>Because each express path passes 3 nodes, the loss differences are larger than in the 4&times;4&times;4 torus, and so is steering's saving: {float(bpe8[(fm8, 1.0)]["laser_saving_pct"]):.0f}% at 1 dB per node and {float(bpe8[(fm8, 2.0)]["laser_saving_pct"]):.0f}% at 2 dB, with the steered pump still below the measured comb point up to 3 dB per node.</p>


<p><b>Fragmented jobs: traffic between distant nodes.</b> On a busy machine a job rarely gets a compact block of nodes; the scheduler scatters its ranks, so ranks that talk to each other (halo neighbours, FFT partners) can sit far apart. This is the traffic bypass is meant for. SST reran the express-link sweep with each rank placed on a random node (3 random placements, averaged):</p>
<figure><div style="display:flex; gap:4px;"><div style="flex:1">{figs["frag4"]}</div><div style="flex:1">{figs["frag8"]}</div></div><figcaption><b>Figure 17.</b> Fragmented jobs: extra run time with express links vs. the same fragmented job without bypass (below 0 = bypass is faster).</figcaption></figure>
{table(["Torus", "Workload", "Fragmentation penalty (no bypass, vs. compact job)", "Best express share", "Run time at best share vs. no bypass"], frag_rows, "small")}
<div class="box"><b>Result: scattering a job's ranks makes it slower (+{min(frag_pen(FR8, EX8, w) for w, _, _ in FR_W):.0f}&ndash;{max(frag_pen(FR8, EX8, w) for w, _, _ in FR_W):.0f}% on 8&times;8&times;8), but express links do not win that back:</b> with random placement each rank's partners land at all distances, near and far, so the traffic is spread over both link kinds and taking bandwidth from the rings still hurts. Express links pay off when most of the traffic goes far, which is tested next.</div>

<h3>8.5 Traffic that goes far: plain vs. express torus, with and without steering</h3>
<p><b>Test.</b> Four designs on the 8&times;8&times;8 torus, all with the same 1.024 Tb/s per node:</p>
{table(["", "No steering", "With steering (P2 tunable rings)"], [
  ["<b>Plain torus</b>", "even split, 170.7 Gb/s per direction", "rings move bandwidth between X/Y/Z per job (best of 5&ndash;16 splits)"],
  ["<b>Express torus</b>", f"express share fixed in hardware at {F2_FIX * 100:.0f}% for every job (the share with the best average)", "rings pick the express share per job (0&ndash;80%; 0% = plain torus)"]], "small")}
<p>Workloads: the compact and fragmented jobs from above, plus four patterns where most traffic goes far, the classic worst cases for a torus:</p>
<ul>
<li><b>Interleaved halo:</b> two jobs alternate around each ring, so each rank's halo neighbours sit 3&ndash;4 hops away.</li>
<li><b>Tornado halo:</b> every neighbour is exactly 3 hops away (k/2&minus;1 on a ring of 8), in both directions.</li>
<li><b>Opposite-node pairs:</b> every node exchanges data with the node on the far side of every ring (4 hops in each dimension).</li>
<li><b>Bit-complement pairs:</b> node (x,y,z) exchanges with (7&minus;x, 7&minus;y, 7&minus;z): 1 or 3 hops per dimension.</li>
</ul>
<figure>{figs["far2x2"]}<figcaption><b>Figure 18.</b> How much faster each design is than the plain torus without steering (dashed line at 0; above = faster). Left: compact jobs (Halo, Halo X = X-heavy); middle: fragmented jobs (fr., random placement); right: far-traffic patterns. Steering on the plain torus only helps when one dimension carries more traffic (compact X-heavy halo, +{f2("halo_elongX", "speedup_plain_steer_pct"):.0f}%); far traffic loads X, Y and Z equally, so there is nothing to rebalance. A fixed express share wins on far traffic but costs {-F2_FIX_LOSS:.0f}% on compact halos. Express + steering picks 0% for near traffic (no loss) and a large share for far traffic ({F2_GAIN_LO:.0f}&ndash;{F2_GAIN_HI:.0f}% faster; opposite-node pairs {F2_X_HI:.1f}&times; faster). Express + steering was simulated with an even X/Y/Z split; letting it also rebalance X/Y/Z would add the plain-torus steering gain (X-heavy halo: {f2("halo_elongX", "t_plain_steer_us"):,.0f} &mu;s).</figcaption></figure>
{table(["Workload", "Plain (&mu;s)", "Plain + steering (&mu;s, split X/Y/Z)", f"Express fixed {F2_FIX * 100:.0f}% (&mu;s)", "Express + steering (&mu;s, share)"], f2_time_rows, "small")}
<p><b>Laser power for the same four designs</b> (link budget; every express lightpath passes 3 nodes; the laser depends only on how many lines use express paths and on the loss per node passed). For express + steering the range covers the four far-traffic workloads at the share each chose; the &ldquo;same share, no steering&rdquo; column shows what that share would cost without steering:</p>
<figure>{figs["far_laser"]}<figcaption><b>Figure 19.</b> Laser power of the express torus as the loss per bypassed node grows. Dashed = lines given to paths without regard to power; solid = steering (strongest line to the lossiest path). Colour = express share: green {F2_FIX * 100:.0f}% (tornado and bit-complement chose this; it is also the fixed share), dark red 80% (opposite-node pairs). Without steering the laser climbs quickly, and faster the more lines use express paths ({f2("pair_opposite", "laser_express_steer_nosteer_1dB_W"):.2f} W at 1 dB and {f2("pair_opposite", "laser_express_steer_nosteer_3dB_W"):.1f} W at 3 dB for 80%). With steering it stays on the plain-torus line (grey): the weakest lines keep the 1-hop ring paths, and the strong lines absorb the express loss. Only at 80% express and 2&ndash;3 dB per node do some express paths need more than a strong line has to spare, and the steered laser starts to rise ({f2("pair_opposite", "laser_express_steer_3dB_W"):.2f} W at 3 dB). The gap between each dashed line and its solid partner is the laser steering saves.</figcaption></figure>
{table(["Loss per node passed", "Plain", "Plain + steering", f"Express fixed {F2_FIX * 100:.0f}%", "Express, chosen share, no steering", "Express + steering"], f2_laser_rows, "small")}
<div class="box"><b>Result: express links plus steering give the best of both.</b> Express links shorten far paths, which makes far traffic {F2_GAIN_LO:.0f}&ndash;{F2_GAIN_HI:.0f}% faster, but on their own they cost twice: a fixed express share slows near-neighbour jobs (up to {-F2_FIX_LOSS:.0f}%), and the extra optical loss raises the laser ({f2("halo_cubic", "laser_express_fixed_1dB_W"):.2f} W instead of {f2("halo_cubic", "laser_plain_W"):.2f} W at 1 dB per node, {f2("halo_cubic", "laser_express_fixed_2dB_W"):.2f} W at 2 dB). Tunable-ring steering removes both costs: it chooses the express share per job (0% for halos, so never slower than the plain torus) and puts the strong comb lines on the lossy express paths, so the laser stays at the plain-torus level ({f2("pair_opposite", "laser_express_steer_1dB_W"):.2f} W even with 80% of lines on express paths at 1 dB per node). Steering on the plain torus alone cannot do this: it can only rebalance X/Y/Z, which far traffic does not need.</div>
<p><b>Why bypass lost before (link-use check).</b> SST recorded the bits sent on every router port for two runs with 27% of the bandwidth on express links. Averaged over the run, links are busy only 5&ndash;20% of the time and none is busy more than 54%: these jobs send in bursts, and each exchange waits for its slowest message. In the fragmented halo the express and ring links carry about the same share (13% vs. 13% busy), so cutting the rings' bandwidth slows the ring-bound part of each burst ({LC["halo_frag_express27"]:,.0f} vs. {LC["halo_frag_nobypass"]:,.0f} &mu;s). In the tornado halo the express links carry most of the data (15% busy vs. 5% for the rings), which is why it gains once the express share is large enough (33%).</p>

<h3>8.6 Two practical checks on steering</h3>
<p><b>1. Can the comb supply the extra pump?</b> The model assumes every comb line gets stronger in proportion when the pump is raised. That was measured only around one operating point, and a comb can change state at higher pump. The table shows how far above that measured point the pump must go (all-to-all bypass):</p>
{table(["Loss per node passed", "Pump vs. measured point, no steering", "Pump vs. measured point, steering"], pump_rows, "small")}
<p>With steering the pump stays at or below the measured point up to 3 dB per node. Without steering it must rise by several dB beyond 1&ndash;2 dB per node; if the comb cannot stay in the same state there, the no-steering design simply does not work. Either way, this strengthens the case for steering.</p>
<p><b>2. What does it cost to tune the rings?</b> Steering moves a ring from one comb line to another by heating it, and the heat must be held. Silicon ring heaters need about 3.3&ndash;5.5 &mu;W per GHz of shift [T1, T2]; at 4.4 &mu;W/GHz and 64 rings per node (32 lines &times; 2 ends):</p>
{table(["How steering is built", "Average shift", "Per ring", "Per node"], [[r["case"], f'{float(r["avg_detune_GHz"]):g} GHz', f'{float(r["mW_per_ring"]):.2f} mW', f'{float(r["W_per_node"]):.2f} W'] for r in TUNE], "small")}
<p><b>What this means:</b> if each ring only has to move to a neighbouring line, tuning costs {T_NEAR:.2f} W per node, which is about what steering saves in the plain torus (0.05 W), so there it is a wash. If any line must reach any path, tuning costs {T_ANY:.1f} W, more than the plain-torus saving but less than the bypass saving at 2 dB or more ({bpv("all-to-all", 2.0, "laser_nosteer_W") - bpv("all-to-all", 2.0, "laser_steer_W"):.1f} W). A practical design should limit how far each ring has to tune, for example by giving each ring a small group of nearby lines to choose from.</p>

<h2>9. Conclusions</h2>
<ul>
<li><b>Steering's main benefit is functional.</b> Without an OCS, steering comb lines between directions is what makes the torus reconfigurable: +9.1% on uneven traffic at no extra power, retuning in microseconds. This lets a design drop the OCS ({OCS_W:.1f} W per node at Palomar's rating with {rs.F_FIBERS} ports) without losing the speed-up.</li>
<li><b>Steering's direct laser saving is small at today's numbers</b> ({st_sav[0]:.0f}% with Urata's very uniform OCS and every line at full rate). It grows with path-loss differences (up to {st_sav[3]:.0f}% at 1.5 dB spread) and with rate mixing ({st_sav[4]:.0f}% at 5% slowdown; 31&ndash;50% with every comb line in use, Appendix A).</li>
<li><b>Steering pays off most when path losses differ</b> (Sections 8.3&ndash;8.5): with optical bypass, all-to-all traffic needs 1&ndash;5-hop lightpaths, and steering saves {bp_lo:.0f}&ndash;{bp_max:.0f}% of the laser (up to {bp_node_ok:.0f}% of node power) at {min(BP_LP):g}&ndash;{BP_OK:g} dB per bypassed node by giving the long paths to the strong comb lines. This is the strongest case for power steering itself. Bypass itself has to be justified by power or latency rather than bandwidth: SST shows at most a {-A2A_GAIN:.1f}% speed gain in the 4&times;4&times;4 torus and {-FFT8_G:.1f}% in an 8&times;8&times;8 torus. Ring tuning (0.04&ndash;1.4 W per node) must be kept small for the saving to survive.</li>
<li><b>Express links + steering win on far traffic</b> (Section 8.5): for interleaved, tornado, opposite-node and bit-complement traffic the express torus with steering is {F2_GAIN_LO:.0f}&ndash;{F2_GAIN_HI:.0f}% faster than the plain torus (up to {F2_X_HI:.1f}&times;), never slower on near traffic, and keeps the plain-torus laser. Without steering, express links either slow near-neighbour jobs (fixed share) or raise the laser; steering on the plain torus alone does not help far traffic.</li>
<li><b>A slow NIC did not create a power saving</b> (Section 8.1): bursty halo traffic keeps the active links busy. Held to the same speed as a fixed optical torus, steering cuts its laser by up to 75% on uneven traffic.</li>
<li><b>Laser savings barely move node power</b>, because the laser is ~1 W of a 12&ndash;22 W node. They would matter more if router or link electronics shrink.</li>
<li><b>OCS-based designs</b> cost {N_P1 / N_E:.1f}&times; the node power of electrical at Palomar's per-port rating with {rs.F_FIBERS} ports; the OCS would need ~{X12:.2f} W/port to break even, and its 10&ndash;20 ms reconfiguration needs 200&ndash;490 iterations to pay back.</li>
<li><b>Speed gains need uneven traffic</b>; symmetric workloads (cubic halo, FFT) gain nothing in any design. When the pattern changes during a job, steering every phase (1&ndash;10 &mu;s retunes) is 1&ndash;6% faster than any single setting, which an OCS cannot match (Section 8.2).</li>
</ul>
<h3>Assumptions and caveats</h3>
<ul>
<li>8 Gb/s receiver operation (&minus;25.4 dBm sensitivity) is assumed; the main case never uses it, the mixed-rate cases do.</li>
<li>P2 assumes tunable ring filters at both ends can place any line on any direction's fibers, retuning in 1&ndash;100 &mu;s; ring tuning power is not in the node totals but is estimated separately (0.04&ndash;1.4 W per node, Section 8.6). P2's paths are assumed loss-uniform, so its steering gain on laser power is zero by construction; real path differences would give it some gain (Figure 5).</li>
<li>The pump is assumed freely adjustable and all lines scale with it (comb shape fixed).</li>
<li>Router power (10 W) is an engineering estimate; optical link electronics are taken as {ps.E_OPT_LINK_PJ:g} pJ/b (range 0.5&ndash;3 pJ/b in the sensitivity table).</li>
<li>SST runs at 1/16 bandwidth; only ratios between designs are meaningful. Communication only (no compute time).</li>
<li>Line-to-link assignment is a greedy heuristic (strongest line to the hardest link), not a proven optimum.</li>
<li>O-A times come from the fiber-split sweep, restricted to splits possible with 12 fibers; O-B/P1/P2 from the 32 Gb/s-step bandwidth grid.</li>
<li>Still to do: rerun with every line at Cullen's nominal +3 dBm to match the table in [3].</li>
</ul>

<h2 class="pb">Appendix A: using every comb line (rate mixing)</h2>
<p>With more lines than the 1.024 Tb/s target needs, some links can run at 16 or 8 Gb/s. Steering puts the weak lines on those links and the strong lines on the fast ones. The fair baseline is the conventional 32-line design (dashed line, 1.21 W); O-B with every line lit shows what happens without steering, which no designer would choose.</p>
<figure>{figs["cases_halo_cubic"]}<figcaption><b>Figure A1.</b> Laser power, cubic halo. With all 36 lines, P1 needs {c36:.2f} W ({100 * (1 - c36 / conv):.0f}% less than conventional); with all 52 lines at 200 GHz, {c52:.2f} W ({100 * (1 - c52 / conv):.0f}% less). Run times are unchanged (within 2%). In node power these savings are 1&ndash;4%.</figcaption></figure>
<figure>{figs["cases_halo_elongX"]}<figcaption><b>Figure A2.</b> Same for elongated-X halo. Without steering (O-B) the extra lines are harmful: weak lines land on ports that must run fast, forcing the pump up (5.5 W with 36 lines).</figcaption></figure>
<h3>Which lines and rates do P1 and P2 use?</h3>
{table(["Comb case", "Lines available", "Lines used (rate)", "Unused", "Node I/O", "Laser P1 / P2"], usage_rows)}
<p>The same mix is used on every workload. Both all-line cases use 8 Gb/s lines, so these savings depend on the 8 Gb/s receiver assumption. The O-A rows for the all-line cases in Appendix C force every line, including the &minus;10 dBm one, to full rate (6.5&ndash;11.2 W) and are not a meaningful baseline.</p>
<figure>{figs["d4"]}<figcaption><b>Figure A3.</b> Effect of the receiver penalty per doubling of rate, 36-line case (cubic halo). The saving of P1 over the conventional design grows with the penalty: {d4_sav[0][1]:.0f}% at 1.5 dB, {d4_sav[1][1]:.0f}% at 3 dB, {d4_sav[2][1]:.0f}% at 4.5 dB per doubling.</figcaption></figure>
<figure>{figs["comb200"]}<figcaption><b>Figure A4.</b> 200 GHz comb at the measured pump. More lines, but each is weaker and the top rate is 24 Gb/s (more rings per bus add loss). {cnt200["hi"]} of {n200} lines work at 24 Gb/s at g = 0.</figcaption></figure>

<h2 class="pb">Appendix B: 200 GHz with 42 lines, and allowed slowdown</h2>
<p>42 lines &times; 24 Gb/s = 1008 Gb/s, just short of 1.024 Tb/s, so O-B, P1 and P2 are infeasible at the 2% limit for every workload (O-A appears in Appendix C only because it is evaluated on the 24-fiber split at full bandwidth; treat its 200 GHz time as optimistic).</p>
{table(["Slowdown allowed", "Workload", "O-B setting: laser", "P1 setting: laser", "P2 setting: laser"], tol_rows)}
<figure>{figs["d5"]}<figcaption><b>Figure B1.</b> P1 laser power vs. allowed slowdown (300 GHz, 32 lines). At 0% only the exact fastest setting is allowed; for cubic halo and FFT that is the uniform 4/4/4 fiber split, which P1 cannot form with 32 equal lines (infeasible). Allowing 5% lets cubic halo and FFT run at 960 Gb/s, and the laser falls from 1.16 to 0.53 W; elongated halo needs 10%.</figcaption></figure>

<h2 class="pb">Appendix C: all results</h2>
<p>From <code>results/rs_main.csv</code>. Time in SST &mu;s; laser and node in W per node; energy in mJ per iteration for the whole network. Infeasible = no bandwidth setting within 2% can be delivered.</p>
{table(["Comb case", "Workload", "Design", "B x/y/z (Gb/s)", "Time", "Laser", "Node", "mJ/iter", "Feasible"], full_rows, "small")}
<h2>Appendix D: sources added in v2</h2>
<ul class="small">
<li>[L1] Novick et al., compact racetrack ring filters, Columbia Lightwave Lab (2022): lightwave.ee.columbia.edu/sites/default/files/content/publications/2022/2c07099a-e7c7-4046-8a47312a6bfdde3d_so3822932.pdf</li>
<li>[L2] University College Cork thesis, ring-based switches (0.1 dB per off-resonance ring): cora.ucc.ie/bitstreams/54aafced-81cf-4721-a6a5-e772d1aa1e0c/download</li>
<li>[L3] Cascaded TFLN microring resonators, arXiv:2603.12934</li>
<li>[L4] Three-wave interaction grating coupler, sub-dB insertion loss, arXiv:2506.19242</li>
<li>[L5] REPETE workgroup, socket-level photonic I/O, arXiv:2110.11759</li>
<li>[L6] 3D photonics for chip data links, arXiv:2310.01615</li>
<li>[L7] Fluke Networks (TIA-568 0.75 dB maximum); L-com and Corning connector loss specifications</li>
<li>[L8] Full-mesh silicon photonic MCM, Opt. Express 21(26), 32655 (Politecnico di Torino)</li>
<li>[T1] Timurdogan et al., MIT, lateral-resistance-modulated ring filter, 3.3 &mu;W/GHz, 1.6 &mu;s: pmg.mit.edu/documents/2013Timurdogan-3.pdf</li>
<li>[T2] Watts et al., MIT, adiabatic ring with integrated heater, 4.4 &mu;W/GHz, 1 &mu;s: pmg.mit.edu/documents/2009Watts-2.pdf</li>
<li>[E1] Co-designed silicon photonics chip I/O for energy-efficient petascale connectivity, Columbia Lightwave Lab (2024)</li>
<li>[E2] Energy efficiency analysis of comb-source carrier-injection ring-based silicon photonic link, Columbia Lightwave Lab (2019)</li>
</ul>
<h3>Files</h3>
{table(["File", "Contents"], [
 ["results/v2_sensitivity.csv", "v2: node power vs. OCS ports (6/12/24) and optical link electronics (0.5&ndash;3 pJ/b)"],
 ["results/sst_express_sweep.csv", "v2 SST: torus + express links, 11 bandwidth splits &times; 4 workloads (sst/torus-express)"],
 ["results/sst_express_sweep_8.csv, results/bp_express_8.csv", "v2: same for an 8&times;8&times;8 torus (SST) and its laser"],
 ["results/bp_express.csv, results/bp_tuning.csv", "v2: laser for the SST express network; ring tuning power"],
 ["results/bp_bypass.csv", "Torus with optical bypass: laser with/without steering vs. pass-through loss (power/bypass.py)"],
 ["results/sst_nic_grid.csv", "SST: bandwidth grid &times; 4 workloads at NIC 0.25/0.5/0.75&times; link total (11,760 runs; sst/nic_sweep.sh)"],
 ["results/np_nic_sweep.csv, results/np_phases.csv", "Designs per NIC ratio; two-phase jobs (power/nic_phase.py)"],
 ["results/sst_fiber_split_sweep.csv", "SST: 55 fiber splits &times; 4 workloads"],
 ["results/sst_bw_grid.csv", "SST: 1000 bandwidth settings &times; 4 workloads"],
 ["results/rs_main.csv", "All designs &times; comb cases &times; workloads (appendix table)"],
 ["results/rs_D1_ocs_power_crossover.csv", "OCS W/port at which each design matches E"],
 ["results/rs_D2_reconfig_time.csv", "Break-even iterations vs. reconfiguration time"],
 ["results/rs_D345_sweeps.csv", "Path-loss spread, sensitivity slope, slowdown tolerance"],
 ["results/rs_D4b_slope_all36.csv", "Sensitivity slope with all 36 lines"],
 ["power/rate_steering.py, power/power_steering.py", "Power model"],
 ["report/make_report.py", "Builds this PDF"],
], "small")}
</body></html>"""

out_html = os.path.join(HERE, "report.html")
open(out_html, "w").write(doc)
pdf = os.path.join(ROOT, "E6488 Simulation Results v2.pdf")
subprocess.run(["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "--headless", "--disable-gpu",
                "--no-pdf-header-footer", f"--user-data-dir={os.path.join(HERE, '.chrome')}",
                f"--print-to-pdf={pdf}", "file://" + out_html], check=True, capture_output=True)
print("wrote", pdf)


# ---------------- short "main results" document (selected figures, same numbering as the full report) ----------------
import re as _re
_figs = {int(m.group(1)): f for f in _re.findall(r"<figure>.*?</figure>", doc, _re.S) for m in [_re.search(r"<b>Figure (\d+)\.</b>", f)] if m}
_head = doc[:doc.find("<body>") + len("<body>")]
_spread_rows = [[g, f"{a:.2f} W", f"{b:.2f} W", f"{100 * (1 - b / a):.0f}%"] for g, (a, b) in zip(st_groups, st_vals)]
_design_2x2 = table(["", "No steering", "With steering (P2 tunable rings)"], [
    ["<b>Plain torus</b>", "even split, 170.7 Gb/s per direction", "rings move bandwidth between X/Y/Z per job"],
    ["<b>Express torus</b>", f"express share fixed in hardware at {F2_FIX * 100:.0f}% for every job",
     "rings pick the express share per job (0&ndash;80%; 0% = plain torus)"]], "small")
main_doc = _head + f"""
<h1>E6488: Main Results of Optical Power Steering (v2)</h1>
<p class="sub">Selected results from &ldquo;E6488 Simulation Results v2&rdquo;. Figure numbers match the full report, which has the method, sources and all other results. Speed from SST (8&times;8&times;8 or 4&times;4&times;4 torus, 1.024 Tb/s per node); power from the calibrated link budget (300 GHz comb, 32 lines).</p>

<h2>1. Far traffic: plain vs. express torus, with and without steering</h2>
<p>Four designs on the 8&times;8&times;8 torus with the same 1.024 Tb/s per node. Express links go to the opposite node of each ring (passing 3 nodes). Whatever bandwidth is put on the express link is taken from that dimension's two ring links for the whole job, whether or not the express link is busy; steering lets each job choose that share (0% = all bandwidth on the ring links).</p>
{_design_2x2}
{_figs[18]}
{table(["Workload", "Plain (&mu;s)", "Plain + steering (&mu;s, split X/Y/Z)", f"Express fixed {F2_FIX * 100:.0f}% (&mu;s)", "Express + steering (&mu;s, share)"], f2_time_rows, "small")}
{_figs[19]}
{table(["Loss per node passed", "Plain", "Plain + steering", f"Express fixed {F2_FIX * 100:.0f}%", "Express, chosen share, no steering", "Express + steering"], f2_laser_rows, "small")}
<div class="box"><b>Result:</b> express links with steering make far traffic {F2_GAIN_LO:.0f}&ndash;{F2_GAIN_HI:.0f}% faster (opposite-node pairs {F2_X_HI:.1f}&times;), are never slower on near traffic (steering picks 0% express), and keep the laser at the plain-torus level. Without steering a fixed express share slows halos up to {-F2_FIX_LOSS:.0f}% and raises the laser ({f2("halo_cubic", "laser_express_fixed_1dB_W"):.2f} W vs. {f2("halo_cubic", "laser_plain_W"):.2f} W at 1 dB per node). Steering on the plain torus alone cannot help far traffic.</div>

<h2>2. Laser saving grows with path-loss differences</h2>
<p><b>Torus with optical bypass</b> (4&times;4&times;4, lightpaths pass intermediate nodes; same bandwidth, steering vs. no steering):</p>
{_figs[14]}
<p><b>Plain torus with an OCS</b>: the saving from steering vs. the spread of the OCS insertion loss (same OCS, same bandwidth):</p>
{_figs[5]}
{table(["Case", "No steering (O-B)", "Steering (P1)", "Saving"], _spread_rows, "small")}
{_figs[4]}

<h2>3. Speed and power from moving bandwidth (no OCS)</h2>
{_figs[11]}
{_figs[12]}
{_figs[13]}
</body></html>"""
main_html = os.path.join(HERE, "main_results.html")
open(main_html, "w").write(main_doc)
main_pdf = os.path.join(ROOT, "E6488 Main Results v2.pdf")
subprocess.run(["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "--headless", "--disable-gpu", "--no-pdf-header-footer", f"--user-data-dir={os.path.join(HERE, '.chrome')}",
                f"--print-to-pdf={main_pdf}", "file://" + main_html], check=True, capture_output=True)
print("wrote", main_pdf)
