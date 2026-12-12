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
COL.update({"sym": "#1757ac", "asym": "#84b9f3"})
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
.box {{ background:#f4f6f9; border-radius:8px; padding:8px 12px; margin:8px 0; }}
.pb {{ break-before: page; }}
ul {{ margin: 4px 0 8px; padding-left: 20px; }} li {{ margin: 2px 0; }}
.swatch {{ display:inline-block; width:9px; height:9px; border-radius:2px; margin-right:4px; }}
</style></head><body>

<h1>E6488 Simulation Results: Electrical vs. OCS vs. Power/Rate Steering</h1>
<div class="sub">64-node 4&times;4&times;4 torus, 1.024 Tb/s per node &middot; SST speed model + calibrated link-budget power model &middot; run 2026-12-10/11</div>

<div class="tiles">
<div class="tile"><div class="n">{P2n:.1f} W</div><div class="l">per node for P2 (line + rate steering, no OCS), vs. {e_node:.1f} W electrical and {Pn:.1f} W with an OCS</div></div>
<div class="tile"><div class="n">7.5&ndash;9%</div><div class="l">faster than electrical on elongated halo exchanges; 0% on cubic halo and FFT</div></div>
<div class="tile"><div class="n">&minus;31% / &minus;50%</div><div class="l">laser power when steering uses all 36 (300 GHz) or 52 (200 GHz) comb lines, same speed</div></div>
<div class="tile"><div class="n">&le;0.16 W</div><div class="l">OCS power per port needed for an OCS design to match electrical (Palomar: 0.79 W)</div></div>
</div>

<h2>Summary</h2>
<ul>
<li><b>Speed.</b> Moving bandwidth between dimensions only helps when traffic is uneven. On halo exchanges elongated in X or Z, an OCS that re-splits the fibers is 9.1% faster than the fixed electrical torus; steering comb lines instead of fibers gets 7.5&ndash;9.1% (32 lines cannot be split exactly like 24 fibers). Cubic halo and FFT gain nothing.</li>
<li><b>Power is dominated by fixed costs, not the laser.</b> The router (10 W) and the OCS (19 W per node at Palomar's rating) dwarf the comb laser (~1 W). An OCS design therefore uses about twice the power of the electrical torus. P2, which steers lines with tunable filters instead of an OCS, keeps the speed benefit and uses 27% less power than electrical.</li>
<li><b>Rate steering needs spare lines.</b> With 32 lines and a 2% slowdown limit, every workload needs the full 1.024 Tb/s, so every line must run at 32 Gb/s and rate steering cannot help (P1 saves only 4% from path-loss steering). When all comb lines are used, the weak lines carry slow links and the pump can drop: &minus;31% laser (300 GHz, 36 lines) and &minus;50% (200 GHz, 52 lines).</li>
<li><b>Without steering, extra lines hurt.</b> Fixed-wavelength ports (O-B) end up with weak lines on fast ports, so using more lines raises the laser to 1.3&ndash;5.5 W.</li>
<li><b>Break-even points.</b> An OCS reconfiguration of 10&ndash;20 ms must be held for 200&ndash;490 iterations to pay back in run time; P2 retunes rings in microseconds and pays back within 0.02&ndash;2.5 iterations. Steering's laser saving grows with path-loss spread (4% at Urata's 0.14 dB, 43% at 1.5 dB) and with the receiver penalty per doubling of rate (17/31/45% at 1.5/3/4.5 dB).</li>
</ul>

<h2>1. What was compared</h2>
{table(["Design", "How bandwidth is set", "Line/rate assignment", "OCS?"], [
 [f'<span class="swatch" style="background:{COL["E"]}"></span><b>E</b> electrical', "Fixed: 170.7 Gb/s per direction (uniform)", "PAM4 SerDes, 5.3 pJ/b [8]; may run slower if that suffices", "no"],
 [f'<span class="swatch" style="background:{COL["O-A"]}"></span><b>O-A</b> conventional optical', "OCS re-splits 24 fibers per workload", "every line at full rate; laser sized for the weakest line (= an equalized comb)", "yes"],
 [f'<span class="swatch" style="background:{COL["O-B"]}"></span><b>O-B</b> rates adapt', "OCS, any bandwidth setting", "lines fixed to ports in wavelength order; each port's rate adapts", "yes"],
 [f'<span class="swatch" style="background:{COL["P1"]}"></span><b>P1</b> OCS + steering', "OCS, any bandwidth setting", "any line to any port: strongest lines to the hardest links; rate per line chosen", "yes"],
 [f'<span class="swatch" style="background:{COL["P2"]}"></span><b>P2</b> steering, no OCS', "fixed fibers; bandwidth moved by moving lines", "tunable ring filters put any line on any direction; rate per line chosen", "no"],
 [f'<span class="swatch" style="background:{COL["O0"]}"></span><b>O0</b> plain optical torus', "fixed, uniform", "all 32 lines at 32 Gb/s; reference for P2", "no"],
])}
<p><b>Workloads</b> (Ember motifs, one rank per node, communication only): Halo3D cubic (64&sup3; per rank), Halo3D elongated in X (32&times;128&times;128) and in Z (128&times;128&times;32), each 4 iterations; FFT3D 128&sup3; with 8&times;8 pencils, 2 iterations.</p>
<p><b>Comb cases</b> (Cullen [3] Fig. 1b, digitized):</p>
{table(["Case", "Lines used", "Rates per line", "Max node I/O", "Role"], [
 ["300 GHz, 32 lines", "32 strongest", "32 / 16 / 8 Gb/s", "1024 Gb/s", "main case"],
 ["200 GHz, 42 lines", "42 strongest", "24 / 16 / 8 Gb/s", "1008 Gb/s", "test B (200 GHz)"],
 ["300 GHz, all 36", "all", "32 / 16 / 8 Gb/s", "1152 Gb/s", "extra test C"],
 ["200 GHz, all 52", "all", "24 / 16 / 8 Gb/s", "1248 Gb/s", "extra test C"],
 ["300 GHz, 32 lines, no 8G", "32 strongest", "32 / 16 Gb/s", "1024 Gb/s", "receiver may not support 8 Gb/s"],
])}

<h2>2. Method</h2>
<h3>2.1 Speed (SST)</h3>
<p>A custom SST topology (<code>e6488.torus_bw</code>) gives each torus dimension its own link bandwidth, which Merlin's built-in torus cannot do for nearest-neighbour traffic. Two sweeps were run: (a) every split of 24 fiber units over X, Y and Z (55 splits &times; 4 workloads), used for E and O-A; (b) a grid of per-direction bandwidths B<sub>x</sub>, B<sub>y</sub>, B<sub>z</sub> &isin; {{32, 64, 96, 128, 160, 192, 224, 256, 320, 384}} Gb/s (4000 runs), used for O-B, P1 and P2. Because SST's endpoint model caps a node near 13 GB/s, the network runs at 1/16 of the real bandwidth; times are reported in SST units and should be read as ratios between designs.</p>
<h3>2.2 Picking a bandwidth setting (2% rule)</h3>
<p>For each workload, t<sub>ref</sub> is the fastest time any setting with total node I/O &le; 1.024 Tb/s achieves. Every setting within 2% of t<sub>ref</sub> is allowed. Each design picks the allowed setting that costs it the least power. E is limited to its fixed lanes (&le; 170.7 Gb/s per direction) and must stay within 2% of its own uniform time.</p>
<h3>2.3 Link budget per comb line</h3>
<p>A comb line k can carry rate r on a path with loss L<sub>path</sub> if</p>
<div class="eq">P_line,k + g  &ge;  S(r) + L_TX + L_RX + L_extra + L_path + M

S(r)   = &minus;22.37 dBm + 3.01 dB &middot; log2(r / 16 Gb/s)     receiver sensitivity
L_TX   = 12.22 + 0.10 (N_ring &minus; 1) dB,  L_RX = 1.82 + 0.10 (N_ring &minus; 1) dB   (calibrated; N_ring = 8 at 300 GHz, 11 at 200 GHz)
L_extra = 1 dB (fan-out, connectors),  M = 2 dB margin
L_path = OCS insertion loss, drawn per fiber from Urata Fig. 9a (mean 0.88 dB, std 0.14 dB); 0 for P2/O0</div>
<p>All lines scale together with the pump: g is the pump setting in dB relative to the pump at which Cullen measured the comb. The laser power is</p>
<div class="eq">P_laser = P_pump,0 &middot; 10^(g/10) / WPE,    P_pump,0 = &Sigma; (all line powers) / CE,    WPE = 35%</div>
<p>For each design and bandwidth setting the model finds the smallest g that delivers every direction's bandwidth (binary search), then averages over 100 random draws of the OCS losses (Monte Carlo).</p>
<h3>2.4 Node power</h3>
<div class="eq">E:        P_node = P_router + 5.3 pJ/b &middot; (node bits/s)
optical:  P_node = P_router + 140.4 fJ/b &middot; (bits/s) + P_laser + 0.1 W heater + 0.6 mW &middot; (rings)  [+ 24 &times; 0.79 W OCS]</div>
<p>P_router = 10 W in every design. The OCS term (Palomar: 108 W / 136 ports) applies to O-A, O-B and P1. Energy per iteration = 64 nodes &times; P_node &times; run time / iterations.</p>

<h2>3. Speed: when does moving bandwidth help?</h2>
<figure>{figs["speed"]}<figcaption><b>Figure 1.</b> Run-time reduction relative to the uniform electrical torus (E). O-A re-splits 24 fibers with the OCS. O-B and P1 also use the OCS but choose their bandwidth from the grid within the 2% rule; P2 reaches the same bandwidths by moving comb lines between directions instead of fibers. O-B, P1 and P2 happen to choose the same setting on every workload, so their bars are equal. Negative = slightly slower than E but within the 2% limit. A fixed optical torus (O0) has exactly E's speed (0%).</figcaption></figure>
{table(["Workload", "E time (&mu;s)", "O-A setting (Gb/s x/y/z)", "O-A time", "O-B/P1/P2 setting", "O-B/P1/P2 time"],
       [[a, f"{b:.0f}", c, f"{d:.0f}", e, f"{f:.0f}"] for a, b, c, d, e, f in speed_rows])}
<ul>
<li>Uneven traffic (elongated halo) is where reconfiguration pays: the best split follows roughly the square root of the per-dimension traffic, because Ember's Halo3D exchanges one dimension after another.</li>
<li>For cubic halo and FFT the uniform split is already best, so no design can beat E.</li>
<li>O-B/P1/P2 on cubic halo and FFT choose a slightly slower setting (0.5&ndash;1.8%) that is still within 2%; this is allowed by the rule but costs no power here (see Section 5), so it is a tie-break artefact.</li>
</ul>

<h2>4. Why the comb's line powers matter</h2>
<p>Each comb line must exceed the threshold for the rate it carries. The thresholds below include the mean OCS loss; P2 and O0 have no OCS, so their thresholds are 0.88 dB lower. Raising the pump by g dB lifts every bar by g dB but costs laser power on all lines, including the strongest ones that do not need it.</p>
<figure>{figs["comb300"]}<figcaption><b>Figure 2a.</b> 300 GHz comb at Cullen's measured pump (g = 0). {cnt300["hi"]} of {n300} lines already work at 32 Gb/s, {cnt300["mid"]} only at 16 Gb/s, {cnt300["lo"]} only at 8 Gb/s, {cnt300["none"]} are too weak. Dashed outlines mark lines outside the 32 strongest.</figcaption></figure>
<figure>{figs["comb200"]}<figcaption><b>Figure 2b.</b> 200 GHz comb at the measured pump. More lines, but each is weaker and the top rate is 24 Gb/s (more rings per bus add loss). {cnt200["hi"]} of {n200} lines work at 24 Gb/s at g = 0. Dashed outlines mark lines outside the 42 strongest.</figcaption></figure>
<div class="box"><b>Key idea behind rate steering.</b> A fast link needs about 3 dB more power per doubling of rate. If some links can run slower, the weak lines can serve them and only the strong lines must reach the fast threshold, so the pump does not have to be raised for the weakest line. This only helps when the network can afford slower links, i.e. when there are more lines (or more bandwidth) than the workload strictly needs.</div>

<h2>5. Main case: 300 GHz comb, 32 lines</h2>
<figure>{figs["laser_main"]}<figcaption><b>Figure 3.</b> Laser power per node. Values are identical for every workload, because within 2% every workload needs the full 1.024 Tb/s, so all 32 lines run at 32 Gb/s. P1's 4% saving is steering around OCS loss differences; P2 saves 18% because it has no OCS loss at all (0.88 dB less to cover).</figcaption></figure>
<figure>{figs["node"]}<figcaption><b>Figure 4.</b> Power per node, by component (elongated-X halo; the other workloads are the same to &plusmn;0.01 W). The router and, where present, the OCS dominate. The laser is 3&ndash;9% of an optical node.</figcaption></figure>
<div class="box"><b>Why is the OCS so expensive here?</b> An OCS is cheaper than an electrical switch <i>per bit</i> when each port carries a lot of traffic, because its power per port does not depend on the data rate. Three things make it expensive in this model:
<ul>
<li><b>Each port carries little traffic.</b> Palomar uses 108 W for 136 ports, about 0.79 W per port. In a datacenter each port carries 400&ndash;800 Gb/s, so that is about 1&ndash;2 pJ/b. Here each node has 24 fibers carrying only 42.7 Gb/s each, which is 0.79 W / 42.7 Gb/s &asymp; 18.6 pJ/b, about twice the router (10 W / 1.024 Tb/s &asymp; 9.8 pJ/b).</li>
<li><b>It replaces nothing.</b> In a datacenter an OCS replaces a layer of electrical packet switches. In this torus the nodes are wired directly to their neighbours, so E has no switch at all; the OCS is pure added power.</li>
<li><b>The rating is for a large datacenter switch.</b> 108 W is Palomar's maximum for 136 ports, and it does not shrink with the traffic per port; a small switch built for one torus might use less per port.</li>
</ul>
With fewer, fuller fibers (e.g. 6&ndash;12 ports per node, with many comb lines per fiber), the OCS power would be 5&ndash;10 W per node instead of 19 W. Figure 7 shows how the comparison changes with power per port and port count.</div>
<figure>{figs["energy"]}<figcaption><b>Figure 5.</b> Network energy per iteration (64 nodes &times; power &times; time per iteration). P2 is the lowest on every workload: it combines optical link power with the speed of a reconfigurable network. O-A and P1 are about twice E because of the OCS.</figcaption></figure>
<ul>
<li><b>200 GHz with 42 lines cannot reach 1.024 Tb/s</b> (42 &times; 24 = 1008 Gb/s), so O-B, P1 and P2 are infeasible at 2% for every workload. Only O-A appears in the results, because it is evaluated on the 24-fiber split at full node bandwidth; treat its 200 GHz time as optimistic.</li>
<li><b>Disallowing 8 Gb/s</b> changes nothing in this case: no line ever runs at 8 Gb/s when all 32 must run at 32 Gb/s.</li>
</ul>
<h3>200 GHz, 42 lines, with a looser slowdown limit</h3>
{table(["Slowdown allowed", "Workload", "O-B setting: laser", "P1 setting: laser", "P2 setting: laser"], tol_rows)}
<p>Allowing 5% makes cubic halo and FFT feasible at 960 Gb/s; 10% makes every workload feasible. At 10% the 200 GHz comb with steering needs 0.55 W (P1) vs. 0.62 W without (O-B).</p>

<h2 class="pb">6. Extra tests: using every comb line</h2>
<p>With more lines than the 1.024 Tb/s target needs, some links can run at 16 or 8 Gb/s. Steering puts the weak lines on those links and the strong lines on the fast ones.</p>
<figure>{figs["cases_halo_cubic"]}<figcaption><b>Figure 6a.</b> Laser power, cubic halo. The dashed line is the conventional design (O-A, 32 lines at 32 Gb/s). With all 36 lines, P1 needs {c36:.2f} W ({100 * (1 - c36 / conv):.0f}% less than conventional); with all 52 lines at 200 GHz, {c52:.2f} W ({100 * (1 - c52 / conv):.0f}% less). Run times are unchanged (within 2%).</figcaption></figure>
<figure>{figs["cases_halo_elongX"]}<figcaption><b>Figure 6b.</b> Same for elongated-X halo. Without steering (O-B) the extra lines are harmful: weak lines land on ports that must run fast, forcing the pump up (5.5 W with 36 lines). P1 and P2 are unchanged from cubic halo.</figcaption></figure>
<h3>Which lines and rates do P1 and P2 use?</h3>
{table(["Comb case", "Lines available", "Lines used (rate)", "Unused", "Node I/O", "Laser P1 / P2"], usage_rows)}
<p>The same mix is used on every workload (only which direction each line serves changes). In the 32-line case every line runs at 32 Gb/s, so there is no rate mixing. With all lines, steering runs nearly all lines at full rate and puts the weakest few on 16 and 8 Gb/s links, leaving the very weakest unused. In both all-line cases some lines run at 8 Gb/s, so these savings depend on the 8 Gb/s receiver assumption.</p>
<p>The O-A rows for the all-line cases in the appendix force every line, including the &minus;10 dBm one, to full rate (laser 6.5&ndash;11.2 W). That is not a realistic design and is not used as a baseline; the conventional 32-line design is.</p>

<h2 class="pb">7. Sensitivity and break-even points</h2>
<h3>7.1 How much power may an OCS port use? (D1)</h3>
<figure>{figs["d1"]}<figcaption><b>Figure 7.</b> Node power of P1 vs. OCS power per port (elongated-X halo). P1 matches E's node power at 0.164 W/port with 24 ports per node, or 0.328 W/port if only 12 ports are switched. On energy per iteration (which credits the 7.5% speed-up) the limits are 0.22 / 0.44 W/port for elongated halo. Palomar's rating, 0.79 W/port, is 2&ndash;5&times; too high. O-A and O-B give the same limits within 0.01 W.</figcaption></figure>
<h3>7.2 How long can reconfiguration take? (D2)</h3>
<p>O-A, O-B and P1 change bandwidth by moving fibers in the OCS (MEMS mirrors, 0.1&ndash;20 ms). P2 has no OCS: it changes bandwidth by thermally retuning ring filters so that comb lines drop on different directions, which takes microseconds (1&ndash;100 &mu;s modelled).</p>
<figure>{figs["d2"]}<figcaption><b>Figure 8.</b> Iterations a configuration must be held to repay one reconfiguration, vs. E, on elongated-X halo (log&ndash;log; values below 1 mean it pays back within the first iteration). In run time, O-A saves 49 &mu;s per iteration, so a 10 ms OCS reconfiguration needs 202 iterations and 20 ms needs 405; O-B/P1 save 41 &mu;s (245 / 490 iterations). P2 saves the same 41 &mu;s but retunes in 1&ndash;100 &mu;s, so it pays back after 0.02&ndash;2.5 iterations: it can reconfigure for every communication phase. P2 also uses less power than E, so in energy it pays back almost at once (dashed). Cubic halo and FFT gain no speed, so they never pay back in time.</figcaption></figure>
<p>Caveat: steering between rates can also require a different pump power. The model assumes the pump can be changed as fast as the rings; if the comb needs time to restabilise after a pump change, rate changes would be slower than line moves at a fixed pump.</p>
<h3>7.3 Path-loss spread (D3)</h3>
<figure>{figs["d3"]}<figcaption><b>Figure 9.</b> Laser power vs. spread of the OCS loss (elongated-X halo, main case). Without steering the weakest line must cover the worst fiber, so the laser stays ~1.2 W. Steering pairs strong lines with lossy fibers: saving 4% at Urata's measured 0.14 dB, 17% at 0.55 dB, 31% at 1.1 dB and 43% at 1.5 dB.</figcaption></figure>
<h3>7.4 Receiver penalty per doubling of rate (D4)</h3>
<figure>{figs["d4"]}<figcaption><b>Figure 10.</b> Laser power for the conventional design vs. steering with all 36 lines (300 GHz, cubic halo; elongated halo is identical for P1/P2). The saving of P1 grows with the penalty: {d4_sav[0][1]:.0f}% at 1.5 dB, {d4_sav[1][1]:.0f}% at 3 dB, {d4_sav[2][1]:.0f}% at 4.5 dB per doubling. In the 32-line main case the slope only scales everything (no rate mixing).</figcaption></figure>
<h3>7.5 Allowed slowdown (D5)</h3>
<figure>{figs["d5"]}<figcaption><b>Figure 11.</b> P1 laser power vs. the slowdown allowed relative to the fastest 1.024 Tb/s setting (main case). At 0% only the exact fastest setting is allowed; for cubic halo and FFT that is the uniform 4/4/4 fiber split, which P1 cannot form with 32 equal lines (infeasible). Allowing 5% lets cubic halo and FFT run at 960 Gb/s, and the laser falls from 1.16 to 0.53 W; elongated halo needs 10%. E saves at most 4% node power from the same slack.</figcaption></figure>

<h2>8. Conclusions</h2>
<ul>
<li>Reconfigurable bandwidth gives a real but workload-specific speed-up (~9% on uneven halo exchanges, none on symmetric traffic).</li>
<li>With today's OCS power (0.79 W/port) any OCS-based design costs about twice the node power of electrical. The OCS would need to drop below ~0.16&ndash;0.22 W/port to break even.</li>
<li>Power steering without an OCS (P2) is the strongest design here: it keeps the speed benefit, uses less power than electrical (11.3 vs. 15.4 W/node) and, because rings retune in microseconds instead of milliseconds, it can reconfigure every iteration (or every phase) instead of every few hundred iterations.</li>
<li>Rate steering cuts the laser by 31&ndash;50% when the comb has spare lines; it does nothing when every line must run at full rate. A 200 GHz comb with all 52 lines and steering has the lowest laser power found (0.51 W in P2).</li>
<li>The laser is a small part of the node budget (router 10 W dominates), so laser savings change node power by only a few percent. They matter more if the router estimate falls or link counts grow.</li>
</ul>
<h3>Assumptions and caveats</h3>
<ul>
<li>8 Gb/s receiver operation (&minus;25.4 dBm sensitivity) is assumed; the no-8G run shows the main case does not depend on it.</li>
<li>P2 assumes tunable ring filters at both ends can place any line on any direction's fibers, retuning in 1&ndash;100 &mu;s; idle rings (~0.6 mW each) and the extra heater power for wide tuning ranges are not counted.</li>
<li>The pump is assumed freely adjustable and all lines scale with it (comb shape fixed).</li>
<li>Router power (10 W) is an engineering estimate; the optical Tx/Rx energy (140 fJ/b, driver + TIA from [4]) excludes any DSP/CDR.</li>
<li>SST runs at 1/16 bandwidth; only ratios between designs are meaningful. Communication only (no compute time).</li>
<li>Line-to-link assignment is a greedy heuristic (strongest line to the hardest link), not a proven optimum.</li>
<li>O-A times come from the 24-fiber sweep; O-B/P1/P2 from the 32 Gb/s-step bandwidth grid.</li>
<li>Still to do: rerun with every line at Cullen's nominal +3 dBm to match the table in [3].</li>
</ul>

<h2 class="pb">Appendix: all results</h2>
<p>From <code>results/rs_main.csv</code>. Time in SST &mu;s; laser and node in W per node; energy in mJ per iteration for the whole network. Infeasible = no bandwidth setting within 2% can be delivered.</p>
{table(["Comb case", "Workload", "Design", "B x/y/z (Gb/s)", "Time", "Laser", "Node", "mJ/iter", "Feasible"], full_rows, "small")}
<h3>Files</h3>
{table(["File", "Contents"], [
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
