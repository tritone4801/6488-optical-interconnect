"""Rate + line steering (design P) vs. electrical (E) and conventional optical (O) designs.

Speed comes from SST: results/sst_bw_grid.csv gives the run time of each workload for every per-direction
bandwidth (B_x, B_y, B_z), in real Gb/s per direction (both + and - directions of a dimension carry B_d).
For each workload we keep the bandwidth settings that are within TOL (default 2%) of the fastest time a
1.024 Tb/s node can reach; each design then picks the setting that costs it the least power.

Physics per comb line k (dBm), as in power_steering.py:
    line k works at rate r on a path with loss L  if  P_line,k + g >= S(r) + L_fixed + L + M
    S(r) = S16 + SLOPE * log2(r / 16)          (SLOPE = 3.01 dB per doubling by default)
    g = pump setting relative to the pump at which Cullen Fig. 1b was measured (dB)
    P_laser = P_pump,0 * 10^(g/10) / WPE,  P_pump,0 = sum(all line powers) / CE
The pump is the lowest g for which the design can deliver every direction's bandwidth.

Designs
  E    electrical torus; each direction's SerDes runs at the rate it needs (<= its fixed 170.7 Gb/s);
       5.3 pJ/b ([8]); no laser.
  O-A  conventional optical: OCS moves fibers to the best split, every line runs at full rate, laser sized
       so the weakest line works on its path (= an equalized comb with the pump raised for the weakest line).
  O-B  OCS moves fibers; each port's rate adapts, but lines stay on their fixed ports (no steering).
  P1   OCS + steering: any line to any port, strongest lines to the lossiest paths, rate per line chosen.
  P2   no OCS: fixed fibers, lines steered to any direction by tunable ring filters, rate per line chosen.
       No OCS insertion loss and no OCS power.

Run: python3 rate_steering.py   (needs results/sst_bw_grid.csv; writes results/rs_*.csv)
"""
import csv, math, os, random, statistics as st, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import power_steering as ps   # comb table, OCS histogram, link-budget constants

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "..", "results")

# ---------------- parameters ----------------
TOL = 0.02
SLOPE = 3.01
M = ps.M_DESIGN
L_EXTRA = ps.L_EXTRA
F_FIBERS = ps.F_DEFAULT          # v2: 12 fibers / OCS ports per node (v1: 24)
P_OCS_PORT = ps.P_OCS_PORT
N_MC = 100
RECONFIG_MS_OCS = (0.1, 1, 10, 20)     # OCS (MEMS) reconfiguration: O-A, O-B, P1 move fibers
RECONFIG_MS_RING = (0.001, 0.01, 0.1)  # P2 retunes rings thermally: 1, 10, 100 us
E_MAX_DIR = 1024 / 6                # Gb/s per direction for the electrical torus (fixed lanes)
NODE_FULL = 1024                    # Gb/s, full optical node I/O (32 x 32 Gb/s)
WORKLOADS = ["halo_cubic", "halo_elongX", "halo_elongZ", "fft3d"]
ITERS = {"halo_cubic": 4, "halo_elongX": 4, "halo_elongZ": 4, "fft3d": 2}

# comb cases: spacing, number of lines (None = all lines), allowed rates, rings per bus, CE
CASES = {
    "300GHz_32lines": (300, 32, (32, 16, 8), 8, 0.636),
    "200GHz_42lines": (200, 42, (24, 16, 8), 11, 0.481),
    "300GHz_all36":   (300, None, (32, 16, 8), 8, 0.636),
    "200GHz_all52":   (200, None, (24, 16, 8), 11, 0.481),
    "300GHz_32lines_no8G": (300, 32, (32, 16), 8, 0.636),
}
MAIN = "300GHz_32lines"


def S(r, slope=None):
    return ps.S16 + (SLOPE if slope is None else slope) * math.log2(r / 16)


def comb_case(case):
    sp, n, rates, nr, ce = CASES[case]
    allp = ps.COMB[sp]
    used = sorted(sorted(allp, key=lambda t: -t[1])[: (n or len(allp))])   # wavelength order
    p = [pw for _, pw in used]
    p0 = sum(ps.dbm2mw(pw) for _, pw in allp) / ce
    lfix = ps.L_TX0 + ps.L_RX0 + 2 * ps.OIL * (nr - 1) + L_EXTRA
    return p, p0, lfix, rates


# ---------------- SST speed tables ----------------
def load_speed():
    grid = {w: {} for w in WORKLOADS}
    with open(os.path.join(RES, "sst_bw_grid.csv")) as f:
        for r in csv.DictReader(f):
            if r["sim_time_us"] in ("", "NA"):
                continue
            grid[r["workload"]][(float(r["bx"]), float(r["by"]), float(r["bz"]))] = float(r["sim_time_us"])
    fib = {w: {} for w in WORKLOADS}
    with open(os.path.join(RES, "sst_fiber_split_sweep.csv")) as f:
        for r in csv.DictReader(f):
            n = [int(v) for v in r["split"].split("x")]
            if any((v * F_FIBERS) % 24 for v in n):       # v2: with 12 fibers only even 24-unit splits exist
                continue
            fib[r["workload"]][tuple(NODE_FULL / 24 * v for v in n)] = float(r["sim_time_us"])
    return grid, fib


def pareto_min(points):
    """Keep bandwidth settings that no other setting beats in every dimension."""
    pts = sorted(set(points))
    return [a for a in pts if not any(b != a and all(bi <= ai for bi, ai in zip(b, a)) for b in pts)]


def allowed_settings(w, grid, fib, tol):
    t_ref = min([t for b, t in grid[w].items() if 2 * sum(b) <= NODE_FULL + 1e-6] + list(fib[w].values()))
    ok = {b: t for b, t in grid[w].items() if t <= (1 + tol) * t_ref}
    ok.update({b: t for b, t in fib[w].items() if t <= (1 + tol) * t_ref})
    return t_ref, {b: ok[b] for b in pareto_min(ok)}


def e_choice(w, grid, fib, tol):
    t_e = fib[w][(NODE_FULL / 6,) * 3]                       # uniform electrical torus at full rate
    cand = {b: t for b, t in grid[w].items() if max(b) <= E_MAX_DIR + 1e-6 and t <= (1 + tol) * t_e}
    cand[(NODE_FULL / 6,) * 3] = t_e
    b = min(cand, key=lambda k: (2 * sum(k), cand[k]))
    return b, cand[b]


# ---------------- optical feasibility ----------------
def caps(p, g, losses, lfix, rates, slope):
    out = []
    for pk, lk in zip(p, losses):
        c = 0
        for r in sorted(rates, reverse=True):
            if pk + g >= S(r, slope) + lfix + lk + M:
                c = r
                break
        out.append(c)
    return out


def cover(cap_list, demands, rates):
    """Greedy: largest-capacity line to the direction with the most bandwidth still missing.
    Returns (feasible, active_lines, delivered_bits)."""
    rem = list(demands)
    active, bits = 0, 0
    for c in sorted(cap_list, reverse=True):
        if c == 0 or max(rem) <= 0:
            break
        j = max(range(len(rem)), key=lambda i: rem[i])
        if rem[j] >= c:
            r = c
        else:
            r = min(x for x in rates if x <= c and x >= rem[j]) if any(x <= c and x >= rem[j] for x in rates) else c
        rem[j] -= r
        active += 1
        bits += r
    return max(rem) <= 1e-9, active, bits


def cover_detail(cap_list, demands, rates):
    """Same greedy as cover(), but returns the rate each line runs at (0 = unused), in cap_list order."""
    rem = list(demands)
    order = sorted(range(len(cap_list)), key=lambda i: -cap_list[i])
    out = [0] * len(cap_list)
    for i in order:
        c = cap_list[i]
        if c == 0 or max(rem) <= 0:
            break
        j = max(range(len(rem)), key=lambda k: rem[k])
        if rem[j] >= c:
            r = c
        else:
            fit = [x for x in rates if x <= c and x >= rem[j]]
            r = min(fit) if fit else c
        rem[j] -= r
        out[i] = r
    return out


def line_usage(case, w, design, grid, fib, tol=TOL, seed=7):
    """Lines and rates used by P1 or P2 at its chosen setting (one OCS-loss draw for P1).
    Returns (setting, laser_W, {rate: n_lines}, n_lines_available)."""
    p, p0, lfix, rates = comb_case(case)
    _, allowed = allowed_settings(w, grid, fib, tol)
    il = ps.draw_ocs(random.Random(seed), F_FIBERS, 1.0)
    slot = fiber_losses(len(p), il) if design == "P1" else [0.0] * len(p)
    best = None
    for bw, t in allowed.items():
        dem = [bw[0], bw[0], bw[1], bw[1], bw[2], bw[2]]
        if sum(dem) > len(p) * max(rates):
            continue
        g, res = design_P(p, lfix, rates, dem, slot, None)
        if g is None:
            continue
        npw = node_power(design, laser_w(p0, g), res[1], res[2])
        if best is None or npw < best[0]:
            best = (npw, bw, g, dem)
    if best is None:
        return None, float("nan"), {}, len(p)
    _, bw, g, dem = best
    ps_sorted, ls_sorted = sorted(p, reverse=True), sorted(slot, reverse=True)
    used = cover_detail(caps(ps_sorted, g, ls_sorted, lfix, rates, None), dem, rates)
    cnt = {r: used.count(r) for r in sorted(set(rates) | {0}, reverse=True)}
    return bw, laser_w(p0, g), cnt, len(p)


def min_pump(feasible, lo=-40.0, hi=40.0):
    if not feasible(hi)[0]:
        return None, None
    for _ in range(40):
        mid = (lo + hi) / 2
        if feasible(mid)[0]:
            hi = mid
        else:
            lo = mid
    return hi, feasible(hi)


def fiber_losses(n_lines, il):
    return [il[j] for j in ps.fiber_slots(n_lines, len(il))]


def design_P(p, lfix, rates, demands, slot_loss, slope):
    """Steering: strongest lines to the lossiest slots; any line to any direction."""
    ps_sorted = sorted(p, reverse=True)
    ls_sorted = sorted(slot_loss, reverse=True)
    return min_pump(lambda g: cover(caps(ps_sorted, g, ls_sorted, lfix, rates, slope), demands, rates))


def design_OB(p, lfix, rates, demands, slot_loss, slope):
    """No steering: lines in wavelength order, split into contiguous blocks per direction
    (block sizes follow the OCS fiber split, i.e. proportional to demand); rates adapt per line."""
    n = len(p)
    tot = sum(demands)
    want = [d / tot * n for d in demands]
    cnt = [max(1, int(x)) for x in want]
    while sum(cnt) < n:
        j = max(range(6), key=lambda i: want[i] - cnt[i]); cnt[j] += 1
    while sum(cnt) > n:
        j = max(range(6), key=lambda i: cnt[i] - want[i]); cnt[j] -= 1
    blocks, s = [], 0
    for c in cnt:
        blocks.append(range(s, s + c)); s += c

    def feas(g):
        act = bits = 0
        for d, blk in zip(demands, blocks):
            ok, a, b = cover(caps([p[i] for i in blk], g, [slot_loss[i] for i in blk], lfix, rates, slope), [d], rates)
            if not ok:
                return False, 0, 0
            act += a; bits += b
        return True, act, bits
    return min_pump(feas)


def design_OA(p, lfix, rates, slot_loss, slope):
    r = max(rates)
    g = max(S(r, slope) + lfix + l + M - pk for pk, l in zip(p, slot_loss))
    return g, (True, len(p), len(p) * r)


# ---------------- node power ----------------
def node_power(design, laser_w=0.0, active=0, bits=0.0, ocs_port=P_OCS_PORT, fibers=F_FIBERS):
    if design == "E":
        return ps.P_ROUTER + ps.E_SERDES_PJ * bits / 1000
    pw = ps.P_ROUTER + ps.E_TXRX_OPT_FJ * bits / 1e6 + ps.P_COMB_HEATER + ps.P_RING * 2 * active + laser_w
    if design in ("O-A", "O-B", "P1"):
        pw += ocs_port * fibers
    return pw


def laser_w(p0, g):
    return p0 * 10 ** (g / 10) / ps.WPE / 1000


# ---------------- one full evaluation ----------------
def evaluate(case, w, grid, fib, tol=TOL, slope=None, spread=1.0, n_mc=N_MC, seed=7):
    p, p0, lfix, rates = comb_case(case)
    t_ref, allowed = allowed_settings(w, grid, fib, tol)
    o_best = min(fib[w], key=fib[w].get)
    rng = random.Random(seed)
    draws = [ps.draw_ocs(rng, F_FIBERS, spread) for _ in range(n_mc)]
    out = {}
    eb, et = e_choice(w, grid, fib, tol)
    out["E"] = dict(setting=eb, time=et, laser=0.0, node=node_power("E", bits=2 * sum(eb)), feasible=1.0)
    acc = {d: [] for d in ("O-A", "O-B", "P1", "P2")}
    for il in draws:
        slot = fiber_losses(len(p), il)
        g, (ok, a, b) = design_OA(p, lfix, rates, slot, slope)
        acc["O-A"].append((o_best, fib[w][o_best], laser_w(p0, g), node_power("O-A", laser_w(p0, g), a, b)))
        for d, fn, sl in (("O-B", design_OB, slot), ("P1", design_P, slot), ("P2", design_P, [0.0] * len(p))):
            best = None
            for bw, t in allowed.items():
                dem = [bw[0], bw[0], bw[1], bw[1], bw[2], bw[2]]
                if sum(dem) > len(p) * max(rates):
                    continue
                g, res = fn(p, lfix, rates, dem, sl, slope)
                if g is None:
                    continue
                lw = laser_w(p0, g)
                npw = node_power(d, lw, res[1], res[2])
                if best is None or npw < best[3] - 1e-9 or (abs(npw - best[3]) <= 1e-9 and t < best[1]):
                    best = (bw, t, lw, npw)          # equal power -> prefer the faster setting
            acc[d].append(best)
    for d, lst in acc.items():
        good = [x for x in lst if x is not None]
        if not good:
            out[d] = dict(setting=None, time=float("nan"), laser=float("nan"), node=float("nan"), feasible=0.0)
            continue
        common = max(set(x[0] for x in good), key=lambda b: sum(1 for x in good if x[0] == b))
        out[d] = dict(setting=common, time=st.mean(x[1] for x in good), laser=st.mean(x[2] for x in good),
                      node=st.mean(x[3] for x in good), feasible=len(good) / len(lst))
    for d in out:
        o = out[d]
        o["energy_J_per_iter"] = o["node"] * 64 * o["time"] * 1e-6 / ITERS[w]
    return t_ref, out


def fmt_b(b):
    return "-" if b is None else "/".join(f"{v:.0f}" for v in b)


if __name__ == "__main__":
    grid, fib = load_speed()
    designs = ["E", "O-A", "O-B", "P1", "P2"]

    # B (main) + C (extra comb cases)
    rows = []
    for case in CASES:
        print(f"\n=== {case} ===")
        print(f"{'workload':12} {'design':5} {'B x/y/z (Gb/s)':>16} {'time us':>8} {'laser W':>8} {'node W':>8} {'mJ/iter':>8}")
        for w in WORKLOADS:
            t_ref, out = evaluate(case, w, grid, fib)
            for d in designs:
                o = out[d]
                rows.append([case, w, d, fmt_b(o["setting"]), o["time"], o["laser"], o["node"],
                             o["energy_J_per_iter"], o["feasible"]])
                print(f"{w:12} {d:5} {fmt_b(o['setting']):>16} {o['time']:8.1f} {o['laser']:8.3f} {o['node']:8.2f} "
                      f"{1000*o['energy_J_per_iter']:8.1f}" + ("" if o["feasible"] == 1 else f"  feasible {o['feasible']:.0%}"))
    with open(os.path.join(RES, "rs_main.csv"), "w", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(["comb_case", "workload", "design", "bandwidth_xyz_Gbps", "time_us", "laser_W", "node_W",
                     "energy_J_per_iter", "feasible_fraction"])
        for r in rows:
            wr.writerow(r[:4] + [f"{v:.5g}" for v in r[4:]])

    # ---------------- D: sensitivity sweeps (main comb case) ----------------
    main = {w: evaluate(MAIN, w, grid, fib)[1] for w in WORKLOADS}

    # D1: OCS power per port and ports per node -> where do O-A, O-B, P1 match E (node power, energy/iter)?
    d1 = []
    for w in WORKLOADS:
        e = main[w]["E"]
        for d in ("O-A", "O-B", "P1"):
            o = main[w][d]
            base = o["node"] - P_OCS_PORT * F_FIBERS
            for ports in (6, 12, 24):
                x_pow = (e["node"] - base) / ports
                x_en = (e["energy_J_per_iter"] / (64 * o["time"] * 1e-6 / ITERS[w]) - base) / ports
                d1.append([w, d, ports, x_pow, x_en])
    with open(os.path.join(RES, "rs_D1_ocs_power_crossover.csv"), "w", newline="") as f:
        wr = csv.writer(f); wr.writerow(["workload", "design", "ocs_ports_per_node",
                                         "max_W_per_port_for_equal_node_power", "max_W_per_port_for_equal_energy_per_iter"])
        for r in d1: wr.writerow(r[:3] + [f"{v:.4f}" for v in r[3:]])
    print("\nD1  OCS power per port at which a design matches E (W/port; negative = never):")
    for r in d1:
        print(f"  {r[0]:12} {r[1]:4} {r[2]:2d} ports: equal power {r[3]:6.3f}  equal energy/iter {r[4]:6.3f}")

    # D2: reconfiguration time -> iterations a configuration must last to pay off (vs. E, and vs. O-A)
    d2 = []
    for w in WORKLOADS:
        for ref in ("E", "O-A"):
            r0 = main[w][ref]
            for d in ("O-A", "O-B", "P1", "P2"):
                if d == ref:
                    continue
                o = main[w][d]
                dt = (r0["time"] - o["time"]) / ITERS[w]                                 # us saved per iteration
                de = (r0["energy_J_per_iter"] - o["energy_J_per_iter"]) / 64              # J saved per node-iteration
                for tr_ms in (RECONFIG_MS_RING if d == "P2" else RECONFIG_MS_OCS):
                    n_t = tr_ms * 1000 / dt if dt > 1e-9 else float("inf")
                    n_e = o["node"] * tr_ms * 1e-3 / de if de > 1e-12 else float("inf")
                    d2.append([w, d, ref, tr_ms, dt, n_t, n_e])
    with open(os.path.join(RES, "rs_D2_reconfig_time.csv"), "w", newline="") as f:
        wr = csv.writer(f); wr.writerow(["workload", "design", "vs", "reconfig_ms", "time_saved_us_per_iter",
                                         "iters_to_break_even_time", "iters_to_break_even_energy"])
        for r in d2: wr.writerow(r[:4] + [f"{v:.4g}" for v in r[4:]])

    # D3: path-loss spread (P1 vs O-B and O-A), D4: sensitivity slope, D5: slowdown tolerance
    std0 = math.sqrt(sum(wt * (x - ps.OCS_MEAN) ** 2 for x, wt in zip(ps.OCS_X, ps.OCS_W)) / sum(ps.OCS_W))
    d345 = []
    for w in ("halo_elongX", "halo_cubic"):
        for sc in (0, 1, 4, 8, 11):
            out = evaluate(MAIN, w, grid, fib, spread=sc, n_mc=40)[1]
            for d in ("O-A", "O-B", "P1"):
                d345.append(["D3_path_loss_std_dB", sc * std0, w, d, out[d]["laser"], out[d]["node"], out[d]["time"]])
        for sl in (1.5, 3.01, 4.5):
            out = evaluate(MAIN, w, grid, fib, slope=sl, n_mc=40)[1]
            for d in ("O-A", "O-B", "P1", "P2"):
                d345.append(["D4_sensitivity_dB_per_doubling", sl, w, d, out[d]["laser"], out[d]["node"], out[d]["time"]])
    for w in WORKLOADS:
        for tol in (0.0, 0.02, 0.05, 0.10):
            out = evaluate(MAIN, w, grid, fib, tol=tol, n_mc=40)[1]
            for d in ("E", "O-B", "P1", "P2"):
                d345.append(["D5_slowdown_tolerance", tol, w, d, out[d]["laser"], out[d]["node"], out[d]["time"]])
    with open(os.path.join(RES, "rs_D345_sweeps.csv"), "w", newline="") as f:
        wr = csv.writer(f); wr.writerow(["sweep", "value", "workload", "design", "laser_W", "node_W", "time_us"])
        for r in d345: wr.writerow(r[:4] + [f"{v:.5g}" for v in r[4:]])
    print("\nD3-D5 written to results/rs_D345_sweeps.csv")
