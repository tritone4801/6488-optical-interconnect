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
         ("laser", "Comb pump laser", COL["O-A"]), ("ring", "Rings + comb heater", COL["O-B"]), ("ocs", "OCS ports (24 x 0.79 W)", COL["O0"])]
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
figs["d1"] = line_chart([("P1, 24 ports/node", COL["P1"], [(x, base + 24 * x) for x in xs], "line"),
                         ("P1, 12 ports/node", COL["P1"], [(x, base + 12 * x) for x in xs], "dash")],
                        "OCS power per port (W)", "Power per node (W)", xr=(0, 1.0), yr=(0, 40),
                        hlines=[(e_node, f"E: {e_node:.1f} W", COL["E"]), (F(MC, "halo_elongX", "P2", "node_W"), "P2: 11.3 W (no OCS)", COL["P2"])],
                        vlines=[(0.164, "0.16"), (0.328, "0.33"), (ps.P_OCS_PORT, "Palomar 0.79")], h=300)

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
figs["steer"] = grouped_bars(st_groups, ["nost", "st"], st_vals, "Laser power (W per node)", dec=2, h=310, ymax=1.4,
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
PDES = ["E", "O0-R", "P2", "P2-fast 10us"]
PCOL = {"E": "E", "O0-R": "nost", "P2": "P2", "P2-fast 10us": "P2f"}
def ph_fig(pair, key):
    if key == "time":
        vals = [[100 * (phv(g, pair, d, "cycle_time_us") / min(phv(g, pair, x, "cycle_time_us") for x in PDES + ["O-B", "P1", "P2-fast 1us"]
                                                                     if not math.isnan(phv(g, pair, x, "cycle_time_us"))) - 1) for d in PDES] for g in regs]
        return grouped_bars([REG_LAB[g] for g in regs], [PCOL[d] for d in PDES], vals, "Slower than P2 steering every phase, 1 μs (%)", w=720, h=300, dec=1, ymax=16,
                            legend_items=[("E: electrical", COL["E"], "box"), ("O0-R: fixed optical torus", COL["nost"], "box"),
                                          ("P2: steer once per job", COL["P2"], "box"), ("P2: steer every phase, 10 μs", COL["P2f"], "box")])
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
    return grouped_bars([f"{lp:g} dB" for lp in BP_LP], ["nost", "st"],
        [[bpv(tr, lp, "laser_nosteer_W"), bpv(tr, lp, "laser_steer_W")] for lp in BP_LP],
        f"{title}: laser (W per node)", w=360, h=290, dec=2, ymax=3.6, refs=[(bp_nb, "")],
        legend_items=[("No steering", COL["nost"], "box"), ("Steering", COL["st"], "box"), ("Torus, no bypass", "#555", "dash")])
figs["bp_pencil"] = bp_panel("pencil", "FFT pencil")
figs["bp_a2a"] = bp_panel("all-to-all", "All-to-all")
bp_rows = [[{"neighbours": "Neighbours only (no bypass)", "pencil": "FFT pencil transpose", "all-to-all": "All-to-all"}[r["traffic"]],
            r["hops"], f'{float(r["L_pass_dB"]):g}', f'{float(r["path_spread_dB"]):g}',
            f'{float(r["laser_nosteer_W"]):.2f} &rarr; {float(r["laser_steer_W"]):.2f} W ({float(r["laser_saving_pct"]):.0f}%)',
            f'{float(r["node_nosteer_W"]):.2f} &rarr; {float(r["node_steer_W"]):.2f} W ({float(r["node_saving_pct"]):.1f}%)'] for r in bp]
bp_max = bpv("all-to-all", 2.0, "laser_saving_pct")
bp_mid = bpv("all-to-all", 1.0, "laser_saving_pct")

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
ul {{ margin: 4px 0 8px; padding-left: 20px; }} li {{ margin: 2px 0; }}
.swatch {{ display:inline-block; width:9px; height:9px; border-radius:2px; margin-right:4px; }}
</style></head><body>

<h1>E6488 Simulation Results: What Does Optical Power Steering Buy?</h1>
<div class="sub">64-node 4&times;4&times;4 torus, 1.024 Tb/s per node &middot; SST speed model + calibrated link-budget power model &middot; 300 GHz comb, 32 lines &middot; run 2026-12-10/11</div>

<div class="tiles">
<div class="tile"><div class="n">+{ab["P2"]["speed"]:.1f}%</div><div class="l">speed from steering in a network without an OCS (P2 vs. fixed optical torus), at the same power</div></div>
<div class="tile"><div class="n">&minus;{st_sav[0]:.0f}% &rarr; &minus;{st_sav[3]:.0f}%</div><div class="l">laser saved by steering strong lines onto lossy paths: measured 0.14 dB loss spread &rarr; 1.5 dB</div></div>
<div class="tile"><div class="n">&minus;{st_sav[4]:.0f}%</div><div class="l">laser saved by steering when links can run at mixed rates (5% slowdown allowed)</div></div>
<div class="tile"><div class="n">&mu;s vs. ms</div><div class="l">steering retunes rings in 1&ndash;100 &mu;s; an OCS takes 10&ndash;20 ms</div></div>
</div>

<h2>Summary</h2>
<p><b>Power steering</b> means choosing which comb line goes to which link (and at what rate), so that strong lines serve the links that need the most power. To see what steering itself does, each design is compared with the <i>same</i> design without steering:</p>
<ul>
<li><b>Without an OCS, steering is what makes bandwidth reconfigurable.</b> A fixed optical torus (O0) cannot move bandwidth between directions. Steering lines between directions (P2) gives the same speed-up an OCS gives (+{ab["P2"]["speed"]:.1f}% on elongated-X halo, +9.1% on elongated-Z) with no extra power, and retunes in microseconds instead of milliseconds.</li>
<li><b>With an OCS, steering only trims the laser.</b> The OCS already moves bandwidth, so steering (P1 vs. O-B) does not change speed. It lowers the laser by pairing strong lines with lossy fibers: {st_sav[0]:.0f}% at Urata's measured 0.14 dB loss spread, rising to {st_sav[3]:.0f}% at 1.5 dB. When links can run at mixed rates (here: 5% slowdown allowed), steering puts the weak lines on the slow links and saves {st_sav[4]:.0f}%.</li>
<li><b>Most of the node-power differences are not caused by steering.</b> P2 uses 11.3 W per node vs. 30.5 W for the OCS designs because it has no OCS (19 W), not because of its laser: its laser is the same as the fixed optical torus. Steering is what lets it drop the OCS without losing speed.</li>
<li><b>Steering saves the most power when path losses differ.</b> In a torus with optical bypass (express lightpaths past intermediate nodes), steering strong lines onto the long paths saves 14&ndash;70% of the laser for all-to-all traffic, depending on the loss per bypassed node (Section 8.3). This benefit comes from the comb itself, not from removing a switch.</li>
<li><b>Traffic that changes during the job favours microsecond steering.</b> Retuning at every phase is 1&ndash;6% faster than any fixed setting; an OCS is too slow to do this. A slower NIC did not create room to save laser power (Section 8).</li>
<li><b>The laser is a small part of the node.</b> It is ~1 W out of 11&ndash;31 W (the router is 10 W), so laser savings change node power by only a few percent. Steering's main value is functional: fast, OCS-free bandwidth reconfiguration.</li>
<li><b>Speed gains need uneven traffic.</b> Elongated halos gain 9.1%; cubic halo and FFT gain nothing in any design.</li>
</ul>

<h2>1. What was compared</h2>
<p>The designs form a 2&times;2 comparison (OCS or not, steering or not), plus the electrical torus and a conventional OCS design:</p>
{table(["", "No steering", "With steering"], [
 ["<b>No OCS</b>", f'<span class="swatch" style="background:{COL["O0"]}"></span><b>O0</b> fixed optical torus', f'<span class="swatch" style="background:{COL["P2"]}"></span><b>P2</b> lines steered between directions by tunable rings'],
 ["<b>With OCS</b>", f'<span class="swatch" style="background:{COL["O-B"]}"></span><b>O-B</b> OCS moves fibers; lines fixed to ports, rates adapt', f'<span class="swatch" style="background:{COL["P1"]}"></span><b>P1</b> OCS moves fibers; lines steered to ports, rates chosen'],
])}
{table(["Design", "How bandwidth is set", "Line/rate assignment", "OCS?"], [
 [f'<span class="swatch" style="background:{COL["E"]}"></span><b>E</b> electrical', "Fixed: 170.7 Gb/s per direction (uniform)", "PAM4 SerDes, 5.3 pJ/b [8]", "no"],
 [f'<span class="swatch" style="background:{COL["O-A"]}"></span><b>O-A</b> conventional optical', "OCS re-splits 24 fibers per workload", "no steering: lines in wavelength order, all at full rate; laser sized for the weakest line", "yes"],
 [f'<span class="swatch" style="background:{COL["O-B"]}"></span><b>O-B</b> rates adapt', "OCS, any bandwidth setting", "no steering: lines fixed to ports in wavelength order; each port's rate adapts", "yes"],
 [f'<span class="swatch" style="background:{COL["P1"]}"></span><b>P1</b> OCS + steering', "OCS, any bandwidth setting", "steering: strongest lines to the hardest links; rate per line chosen", "yes"],
 [f'<span class="swatch" style="background:{COL["P2"]}"></span><b>P2</b> steering, no OCS', "fixed fibers; bandwidth moved by moving lines", "steering: tunable rings put any line on any direction; rate per line chosen", "no"],
 [f'<span class="swatch" style="background:{COL["O0"]}"></span><b>O0</b> fixed optical torus', "fixed, uniform", "no steering: all 32 lines at 32 Gb/s", "no"],
])}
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
optical:  P_node = P_router + 140.4 fJ/b &middot; (bits/s) + P_laser + 0.1 W heater + 0.6 mW &middot; (rings)  [+ 24 &times; 0.79 W OCS]</div>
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
<div class="box"><b>Reading this correctly.</b> P2's node power (11.3 W) is far below the OCS designs (30.5 W) because it has no OCS, not because steering saves laser power: P2 and O0 have identical lasers. What steering contributes is the ability to reconfigure bandwidth <i>without</i> an OCS. Without steering, getting the speed-up would require an OCS and its 19 W per node.</div>

<h2>4. Speed: when does moving bandwidth help?</h2>
<figure>{figs["speed"]}<figcaption><b>Figure 2.</b> Run-time reduction relative to the uniform electrical torus (E); O0 is identical to E (0%). O-A re-splits 24 fibers with the OCS. O-B and P1 also use the OCS but choose their bandwidth from the grid within the 2% rule; P2 reaches the same bandwidths by moving comb lines between directions instead of fibers. O-B, P1 and P2 choose the same setting on every workload, so their bars are equal. Negative = slightly slower than E but within the 2% limit.</figcaption></figure>
{table(["Workload", "E time (&mu;s)", "O-A setting (Gb/s x/y/z)", "O-A time", "O-B/P1/P2 setting", "O-B/P1/P2 time"],
       [[a, f"{b:.0f}", c, f"{d:.0f}", e, f"{f:.0f}"] for a, b, c, d, e, f in speed_rows])}
<ul>
<li>Uneven traffic (elongated halo) is where reconfiguration pays: the best split follows roughly the square root of the per-dimension traffic, because Ember's Halo3D exchanges one dimension after another.</li>
<li>For cubic halo and FFT the uniform split is already best, so no design can beat E.</li>
<li>O-B, P1 and P2 reach the same settings as O-A on the elongated halos (256/128/128 and 128/128/256 Gb/s), so all reconfigurable designs gain the same 9.1%.</li>
</ul>

<h2>5. Steering and laser power</h2>
<p>Each comb line must exceed the threshold for the rate it carries on its path. Raising the pump by g dB lifts every line by g dB but costs laser power on all lines, including strong ones that do not need it. The pump is therefore set by the <i>worst-matched</i> pair of line and link. Steering improves that worst pair; it can only help when links differ, either in path loss or in the rate they need.</p>
<figure>{figs["comb300"]}<figcaption><b>Figure 3.</b> 300 GHz comb at Cullen's measured pump (g = 0), with the power each rate needs (including mean OCS loss; P2 and O0 need 0.88 dB less). {cnt300["hi"]} of {n300} lines already work at 32 Gb/s, {cnt300["mid"]} only at 16 Gb/s, {cnt300["lo"]} only at 8 Gb/s, {cnt300["none"]} are too weak. Dashed outlines mark the 4 lines outside the 32 strongest.</figcaption></figure>
<figure>{figs["laser_main"]}<figcaption><b>Figure 4.</b> Laser power per node, main case (all workloads). Every line must run at 32 Gb/s here, so steering can only exploit path-loss differences: P1 saves 4% over O-A/O-B. P2's lower value is not steering: it has no OCS loss (0.88 dB less to cover), and the fixed optical torus O0 has the same {O0_laser:.3f} W.</figcaption></figure>
<figure>{figs["steer"]}<figcaption><b>Figure 5.</b> Laser power with and without steering, same OCS and same bandwidth setting. The first four pairs vary the spread of the OCS insertion loss (elongated-X halo): steering saves {st_sav[0]:.0f}% at Urata's measured 0.14 dB, {st_sav[1]:.0f}% at 0.55 dB, {st_sav[2]:.0f}% at 1.1 dB and {st_sav[3]:.0f}% at 1.5 dB, because without steering the weakest line must be able to cover the worst fiber. The last pair allows 5% slowdown (cubic halo), so the network runs at 960 Gb/s and links need mixed rates; steering puts the weak lines on the slow links and saves {st_sav[4]:.0f}%.</figcaption></figure>
<div class="box"><b>When does steering pay?</b> Only when links differ. With Urata's measured OCS (very uniform) and every line at full rate, the gain is small (4%). It grows with (1) larger path-loss differences, e.g. different fiber lengths, connectors or a less uniform switch, and (2) rate mixing, which happens when the network has more capacity than the workload needs: extra lines, or a small slowdown allowance. Appendix A shows the rate-mixing case with every comb line in use (&minus;31% to &minus;50% laser).</div>

<h2>6. Whole-node power and energy</h2>
<figure>{figs["node"]}<figcaption><b>Figure 6.</b> Power per node, by component (elongated-X halo; the other workloads are the same to &plusmn;0.01 W). The router and, where present, the OCS dominate; the laser is 3&ndash;9% of an optical node. The difference between P1 and P2 is the OCS, not the laser.</figcaption></figure>
<div class="box"><b>Why is the OCS so expensive here?</b> An OCS is cheaper than an electrical switch <i>per bit</i> when each port carries a lot of traffic, because its power per port does not depend on the data rate. Three things make it expensive in this model:
<ul>
<li><b>Each port carries little traffic.</b> Palomar uses 108 W for 136 ports, about 0.79 W per port. In a datacenter each port carries 400&ndash;800 Gb/s, so that is about 1&ndash;2 pJ/b. Here each node has 24 fibers carrying only 42.7 Gb/s each, which is 0.79 W / 42.7 Gb/s &asymp; 18.6 pJ/b, about twice the router (10 W / 1.024 Tb/s &asymp; 9.8 pJ/b).</li>
<li><b>It replaces nothing.</b> In a datacenter an OCS replaces a layer of electrical packet switches. In this torus the nodes are wired directly to their neighbours, so E has no switch at all; the OCS is pure added power.</li>
<li><b>The rating is for a large datacenter switch.</b> 108 W is Palomar's maximum for 136 ports, and it does not shrink with the traffic per port; a small switch built for one torus might use less per port.</li>
</ul>
With fewer, fuller fibers (e.g. 6&ndash;12 ports per node, with many comb lines per fiber), the OCS power would be 5&ndash;10 W per node instead of 19 W. Figure 9 shows how the comparison changes with power per port and port count.</div>
<figure>{figs["energy"]}<figcaption><b>Figure 7.</b> Network energy per iteration (64 nodes &times; power &times; time per iteration). P2 is the lowest on every workload: it combines optical-link power with reconfigurable speed. Compared with O0 (same power, no steering), P2 saves energy only where it is faster (elongated halos).</figcaption></figure>
<p><b>Caution on P2 vs. E:</b> E is charged a full SerDes (5.3 pJ/b) while the optical links are charged only driver + receiver amplifier (0.14 pJ/b, no clock recovery or serialization). Much of P2's 27% lead over E comes from this accounting and should be checked with realistic optical-link electronics.</p>

<h2>7. Reconfiguration and OCS power</h2>
<h3>7.1 How long can reconfiguration take?</h3>
<p>O-A, O-B and P1 change bandwidth by moving fibers in the OCS (MEMS mirrors, 0.1&ndash;20 ms). P2 has no OCS: it changes bandwidth by thermally retuning ring filters so that comb lines drop on different directions, which takes microseconds (1&ndash;100 &mu;s modelled).</p>
<figure>{figs["d2"]}<figcaption><b>Figure 8.</b> Iterations a configuration must be held to repay one reconfiguration, vs. E, on elongated-X halo (log&ndash;log; values below 1 mean it pays back within the first iteration). In run time, O-A saves 49 &mu;s per iteration, so a 10 ms OCS reconfiguration needs 202 iterations and 20 ms needs 405 (the same for O-B and P1). P2 saves the same 49 &mu;s but retunes in 1&ndash;100 &mu;s, so it pays back after 0.02&ndash;2 iterations: it can reconfigure for every communication phase. Cubic halo and FFT gain no speed, so they never pay back in time.</figcaption></figure>
<p>Caveat: steering between rates can also require a different pump power. The model assumes the pump can be changed as fast as the rings; if the comb needs time to restabilise after a pump change, rate changes would be slower than line moves at a fixed pump.</p>
<h3>7.2 How much power may an OCS port use?</h3>
<figure>{figs["d1"]}<figcaption><b>Figure 9.</b> Node power of P1 vs. OCS power per port (elongated-X halo). P1 matches E's node power at 0.164 W/port with 24 ports per node, or 0.328 W/port if only 12 ports are switched. On energy per iteration (which credits the speed-up) the limits are 0.23 / 0.46 W/port. Palomar's rating, 0.79 W/port, is 2&ndash;5&times; too high. O-A and O-B give the same limits within 0.01 W.</figcaption></figure>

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
<figure>{figs["ph_time"]}<figcaption><b>Figure 12.</b> X-heavy &harr; Z-heavy halo: how much slower each design is than P2 steering every phase with 1 &mu;s retuning. Steering every phase is {ph_gain("net", "halo_elongX+halo_elongZ", "P2"):.1f}% faster than steering once per job, {ph_gain("net", "halo_elongX+halo_elongZ", "O0-R"):.1f}% faster than the fixed optical torus and {ph_gain("net", "halo_elongX+halo_elongZ", "E"):.1f}% faster than E (full NIC; {ph_gain("0.25", "halo_elongX+halo_elongZ", "P2"):.1f}% / {ph_gain("0.25", "halo_elongX+halo_elongZ", "O0-R"):.1f}% / {ph_gain("0.25", "halo_elongX+halo_elongZ", "E"):.1f}% at 0.25&times;). With 10 &mu;s retunes it keeps most of this lead. The OCS designs (O-B, P1) match &ldquo;steer once per job&rdquo;, at 19 W more node power.</figcaption></figure>
<figure>{figs["ph_time_fft"]}<figcaption><b>Figure 13.</b> X-heavy halo &harr; FFT. Steering every phase is {ph_gain("net", "halo_elongX+fft3d", "P2"):.1f}% faster than steering once per job and {ph_gain("net", "halo_elongX+fft3d", "E"):.1f}% faster than E. A single setting cannot suit both phases, so with a full NIC the once-per-job optical designs are no faster than E; only steering every phase beats it.</figcaption></figure>
<div class="box"><b>Result: this is where microsecond steering clearly wins.</b> An OCS needs 10&ndash;20 ms to move fibers, far longer than one phase (~8&ndash;13 ms of SST time, ~0.5&ndash;0.8 ms real), so it cannot follow phase changes. Ring steering can, and gains 1&ndash;6% over the best single setting (any design) at the same laser power and without an OCS. The gain comes from speed, not from lower power.</div>

<h3>8.3 Torus with optical bypass: where steering's power saving is large</h3>
<p><b>Idea.</b> In the plain torus every link is one short hop, so all paths lose about the same and it barely matters which comb line goes where (4&ndash;5% saving). With <b>optical bypass</b>, a comb line can carry data straight past intermediate nodes to a farther destination (an &ldquo;express&rdquo; lightpath) instead of being received and re-sent by every router on the way. Each node passed costs extra loss (ring through-ports, couplers, connectors), so far destinations get lossy paths and near ones get easy paths. The path losses now differ a lot, which is exactly the case steering is built for.</p>
<p><b>Model</b> (power only; every case still delivers 32 lines &times; 32 Gb/s per node, so no new SST runs are needed). Each node's 32 lines are split over lightpaths in proportion to how many destinations the traffic has at each distance, using dimension-order routes on the 4&times;4&times;4 torus:</p>
<ul>
<li><b>FFT pencil transpose</b> (4 nodes along one dimension): 2 partners at 1 hop, 1 at 2 hops &rarr; 21 lines at 1 hop, 11 at 2 hops.</li>
<li><b>All-to-all</b> (every node to all 63 others): 6/15/20/15/6/1 destinations at 1&ndash;6 hops &rarr; 3/8/10/8/3/0 lines at 1&ndash;5 hops.</li>
</ul>
<p>Path loss = (hops &minus; 1) &times; pass-through loss + small component variation (Urata-shaped, 0.14 dB std). The pass-through loss is not known, so it is swept from 0.25 to 2 dB per node. <b>No steering:</b> lines are given to paths without regard to their power (averaged over 400 random assignments). <b>Steering:</b> the strongest line goes to the lossiest path.</p>
<figure><div style="display:flex; gap:4px;"><div style="flex:1">{figs["bp_pencil"]}</div><div style="flex:1">{figs["bp_a2a"]}</div></div><figcaption><b>Figure 14.</b> Laser power per node vs. loss per bypassed node. Dashed: plain torus without bypass ({bp_nb:.2f} W). Without steering the laser grows quickly with path spread (to {bpv("all-to-all", 2.0, "laser_nosteer_W"):.1f} W for all-to-all at 2 dB per node). With steering it stays at {bpv("all-to-all", 2.0, "laser_steer_W"):.2f} W, close to the plain torus (0.95 W with steering), at every loss tested.</figcaption></figure>
{table(["Traffic", "Hops", "Loss per node passed (dB)", "Path spread (dB)", "Laser: no steering &rarr; steering", "Node: no steering &rarr; steering"], bp_rows, "small")}
<div class="box"><b>Result: this is the clearest benefit of power steering itself.</b> Steering saves {bpv("pencil", 0.25, "laser_saving_pct"):.0f}&ndash;{bpv("pencil", 2.0, "laser_saving_pct"):.0f}% of the laser for the FFT pencil and {bpv("all-to-all", 0.25, "laser_saving_pct"):.0f}&ndash;{bp_max:.0f}% for all-to-all ({bp_mid:.0f}% at 1 dB per node). <b>Why it works:</b> the comb's lines differ by 16.6 dB (15.9 to &minus;0.7 dBm), and the weakest line sets the pump. Steering gives the long, lossy paths to the strong lines, which have power to spare, and keeps the weakest lines on 1-hop paths, so the pump does not have to rise. Without steering, a weak line sooner or later lands on a long path and the whole pump must go up to serve it. This benefit comes from the comb's uneven line powers, not from removing a switch. At 2 dB per node it also saves {bpv("all-to-all", 2.0, "node_nosteer_W") - bpv("all-to-all", 2.0, "node_steer_W"):.1f} W of node power ({bpv("all-to-all", 2.0, "node_saving_pct"):.0f}%).</div>
<p><b>Limits of this test.</b> The pass-through loss per node is an assumption (hence the sweep); 0.25&ndash;0.5 dB is plausible for light that stays in fiber/waveguide through a few rings, 1&ndash;2 dB if it couples on and off a chip at each node. Only the laser is modelled: the speed benefit of bypass (skipping routers) and the extra rings needed to add/drop and pass lines are not. Steering assumes tunable rings can put any line on any lightpath, as in P2.</p>

<h2>9. Conclusions</h2>
<ul>
<li><b>Steering's main benefit is functional.</b> Without an OCS, steering comb lines between directions is what makes the torus reconfigurable: +9.1% on uneven traffic at no extra power, retuning in microseconds. This lets a design drop the OCS (19 W per node at Palomar's rating) without losing the speed-up.</li>
<li><b>Steering's direct laser saving is small at today's numbers</b> (4% with Urata's very uniform OCS and every line at full rate). It grows with path-loss differences (up to 43% at 1.5 dB spread) and with rate mixing (12% at 5% slowdown; 31&ndash;50% with every comb line in use, Appendix A).</li>
<li><b>Steering pays off most when path losses differ</b> (Section 8.3): with optical bypass, all-to-all traffic needs 1&ndash;5-hop lightpaths, and steering saves 14&ndash;70% of the laser (up to 17% of node power) by giving the long paths to the strong comb lines. This is the strongest case for power steering itself.</li>
<li><b>A slow NIC did not create a power saving</b> (Section 8.1): bursty halo traffic keeps the active links busy. Held to the same speed as a fixed optical torus, steering cuts its laser by up to 75% on uneven traffic.</li>
<li><b>Laser savings barely move node power</b>, because the laser is ~1 W of an 11&ndash;31 W node. They would matter more if router or link electronics shrink.</li>
<li><b>OCS-based designs</b> cost about twice the node power of electrical at Palomar's per-port rating; the OCS would need ~0.16&ndash;0.23 W/port to break even, and its 10&ndash;20 ms reconfiguration needs 200&ndash;490 iterations to pay back.</li>
<li><b>Speed gains need uneven traffic</b>; symmetric workloads (cubic halo, FFT) gain nothing in any design. When the pattern changes during a job, steering every phase (1&ndash;10 &mu;s retunes) is 1&ndash;6% faster than any single setting, which an OCS cannot match (Section 8.2).</li>
</ul>
<h3>Assumptions and caveats</h3>
<ul>
<li>8 Gb/s receiver operation (&minus;25.4 dBm sensitivity) is assumed; the main case never uses it, the mixed-rate cases do.</li>
<li>P2 assumes tunable ring filters at both ends can place any line on any direction's fibers, retuning in 1&ndash;100 &mu;s; idle rings and the extra heater power for wide tuning ranges are not counted. P2's paths are assumed loss-uniform, so its steering gain on laser power is zero by construction; real path differences would give it some gain (Figure 5).</li>
<li>The pump is assumed freely adjustable and all lines scale with it (comb shape fixed).</li>
<li>Router power (10 W) is an engineering estimate; the optical Tx/Rx energy (140 fJ/b, driver + TIA from [4]) excludes any DSP/CDR.</li>
<li>SST runs at 1/16 bandwidth; only ratios between designs are meaningful. Communication only (no compute time).</li>
<li>Line-to-link assignment is a greedy heuristic (strongest line to the hardest link), not a proven optimum.</li>
<li>O-A times come from the 24-fiber sweep; O-B/P1/P2 from the 32 Gb/s-step bandwidth grid.</li>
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
<h3>Files</h3>
{table(["File", "Contents"], [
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
pdf = os.path.join(ROOT, "E6488 Simulation Results.pdf")
subprocess.run(["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "--headless", "--disable-gpu",
                "--no-pdf-header-footer", f"--user-data-dir={os.path.join(HERE, '.chrome')}",
                f"--print-to-pdf={pdf}", "file://" + out_html], check=True, capture_output=True)
print("wrote", pdf)
