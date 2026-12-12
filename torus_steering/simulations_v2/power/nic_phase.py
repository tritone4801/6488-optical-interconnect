"""NIC-bound (on-ramp) study and phase-changing traffic study.

Part 1 - NIC sweep. Node injection bandwidth (the NIC, "on-ramp") is fixed at r x 1.024 Tb/s; SST gives the run
time for every per-direction link setting (results/sst_nic_grid.csv). When the NIC is the bottleneck, links have
spare capacity and can run at lower rates with no slowdown. We ask how much laser power each design needs.

Part 2 - phase-changing traffic. A job alternates between two communication phases (e.g. X-heavy and Z-heavy
halo). Static designs keep one link setting / line assignment for the whole job. P2-fast re-steers lines at every
phase change (ring retuning, 1 or 10 us) with the pump held FIXED (pump = what the worst phase needs).

Designs (all 300 GHz comb, 32 strongest lines, rates 32/16/8 Gb/s):
  E     electrical, links <= 170.7 Gb/s per direction, SerDes power follows the bits it carries
  O-B   OCS, no steering: lines fixed to ports in wavelength order (block sizes follow the OCS split); rates adapt
  P1    OCS + steering
  O0-R  no OCS, no steering: lines fixed to ports in equal wavelength blocks (6/6/5/5/5/5); rates adapt
  P2    no OCS + steering (tunable rings)
  Conventional references (constant): O-A (OCS, all lines 32G) and O0 (no OCS, all lines 32G).
Each design: T_d = its fastest achievable time; it picks the lowest-power configuration within TOL of T_d.

Run: python3 nic_phase.py   (writes results/np_*.csv)
"""
import csv, math, os, random, statistics as st, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import power_steering as ps
import rate_steering as rs

RES = rs.RES
TOL = rs.TOL
N_MC = 20
SCALE = 16                                   # SST runs at 1/16 bandwidth: real time ~ SST time / 16
PHASE_RUNS = 4                               # one phase = 4 motif runs (~0.5 ms real for elongated halo)
RETUNE_US = (1.0, 10.0)                      # ring retuning time per phase change, real microseconds
O0R_BLOCKS = [6, 6, 5, 5, 5, 5]              # lines per direction (x+, x-, y+, y-, z+, z-) for the fixed design
PAIRS = [("halo_elongX", "halo_elongZ"), ("halo_elongX", "fft3d")]
CASE = rs.MAIN


# ---------------- grids ----------------
def load_grids():
    """regime -> workload -> {(bx,by,bz): time_us}; regime 'net' = original grid (NIC = link total)."""
    grids = {}
    g, fib = rs.load_speed()
    grids["net"] = {w: dict(g[w]) for w in rs.WORKLOADS}
    for w in rs.WORKLOADS:                                    # add the uniform 170.7 point
        grids["net"][w][(1024 / 6,) * 3] = fib[w][(1024 / 6,) * 3]
    path = os.path.join(RES, "sst_nic_grid.csv")
    if os.path.exists(path):
        for r in csv.DictReader(open(path)):
            if r["sim_time_us"] in ("", "NA"):
                continue
            key = (round(float(r["bx"]), 2), round(float(r["by"]), 2), round(float(r["bz"]), 2))
            key = tuple(1024 / 6 if abs(v - 170.67) < 0.01 else v for v in key)
            grids.setdefault(float(r["nic_ratio"]), {w: {} for w in rs.WORKLOADS})[r["workload"]][key] = float(r["sim_time_us"])
    for reg in grids:
        for w in grids[reg]:
            grids[reg][w] = {b: t for b, t in grids[reg][w].items() if 2 * sum(b) <= rs.NODE_FULL + 1e-6}
    return grids


# ---------------- pump for one design at one demand ----------------
def demands(b):
    return [b[0], b[0], b[1], b[1], b[2], b[2]]


def fixed_blocks(p, lfix, rates, dem, slot_loss, slope, cnt):
    blocks, s = [], 0
    for c in cnt:
        blocks.append(range(s, s + c)); s += c

    def feas(g):
        act = bits = 0
        for d, blk in zip(dem, blocks):
            ok, a, b = rs.cover(rs.caps([p[i] for i in blk], g, [slot_loss[i] for i in blk], lfix, rates, slope), [d], rates)
            if not ok:
                return False, 0, 0
            act += a; bits += b
        return True, act, bits
    return rs.min_pump(feas)


class Design:
    def __init__(self, name, draws):
        self.name = name
        self.p, self.p0, self.lfix, self.rates = rs.comb_case(CASE)
        self.n = len(self.p)
        self.draws = draws if name in ("O-B", "P1") else [None]
        self.cache = {}

    def capable(self, b):
        """Can the design deliver setting b at all (enough lines / right blocks)?"""
        r = max(self.rates)
        if self.name == "E":
            return max(b) <= rs.E_MAX_DIR + 1e-6
        if self.name == "O0-R":
            return all(d <= c * r + 1e-6 for d, c in zip(demands(b), O0R_BLOCKS))
        return 2 * sum(b) <= self.n * r + 1e-6

    def pump(self, b):
        """(laser W, node W) averaged over OCS draws; None if infeasible."""
        if b in self.cache:
            return self.cache[b]
        if self.name == "E":
            out = (0.0, rs.node_power("E", bits=2 * sum(b)))
            self.cache[b] = out
            return out
        dem = demands(b)
        res = []
        for il in self.draws:
            slot = rs.fiber_losses(self.n, il) if il is not None else [0.0] * self.n
            if self.name == "O-B":
                g, r = rs.design_OB(self.p, self.lfix, self.rates, dem, slot, None)
            elif self.name == "O0-R":
                g, r = fixed_blocks(self.p, self.lfix, self.rates, dem, slot, None, O0R_BLOCKS)
            else:
                g, r = rs.design_P(self.p, self.lfix, self.rates, dem, slot, None)
            if g is None:
                res = None
                break
            lw = rs.laser_w(self.p0, g)
            res.append((lw, rs.node_power("P2" if self.name in ("P2", "O0-R") else "P1", lw, r[1], r[2])))
        out = None if res is None else (st.mean(x[0] for x in res), st.mean(x[1] for x in res))
        self.cache[b] = out
        return out


def make_designs():
    rng = random.Random(7)
    draws = [ps.draw_ocs(rng, rs.F_FIBERS, 1.0) for _ in range(N_MC)]
    return {d: Design(d, draws) for d in ("E", "O-B", "P1", "O0-R", "P2")}


def best_config(design, times, tol=TOL, t_target=None):
    """times: {setting: time}. Lowest-node-power setting within tol of the design's own fastest time
    (or of t_target, if given: used to compare two designs at the same speed)."""
    cand = {b: t for b, t in times.items() if design.capable(b)}
    if not cand:
        return None
    t_best = t_target if t_target is not None else min(cand.values())
    ok = {b: t for b, t in cand.items() if t <= (1 + tol) * t_best}
    best = None
    for b in rs.pareto_min(ok):
        pw = design.pump(b)
        if pw is None:
            continue
        if best is None or pw[1] < best["node"] - 1e-9 or (abs(pw[1] - best["node"]) < 1e-9 and ok[b] < best["time"]):
            best = dict(setting=b, time=ok[b], laser=pw[0], node=pw[1])
    return best


# ---------------- conventional references (constant laser) ----------------
def conventional():
    p, p0, lfix, rates = rs.comb_case(CASE)
    rng = random.Random(7)
    oa = []
    for _ in range(N_MC):
        slot = rs.fiber_losses(len(p), ps.draw_ocs(rng, rs.F_FIBERS, 1.0))
        g, _ = rs.design_OA(p, lfix, rates, slot, None)
        oa.append(rs.laser_w(p0, g))
    g0, _ = rs.design_OA(p, lfix, rates, [0.0] * len(p), None)
    return st.mean(oa), rs.laser_w(p0, g0)


# ---------------- part 2: phases ----------------
def phase_eval(design, ta, tb, fast_retune_us=None, tol=TOL):
    """Static: one setting for both phases. Fast (P2 only): own setting per phase, pump fixed at the max,
    plus 2 retunes per cycle. Times are per cycle (phase a + phase b), each phase = PHASE_RUNS motif runs."""
    if fast_retune_us is None:
        times = {b: PHASE_RUNS * (ta[b] + tb[b]) for b in ta if b in tb}
        return best_config(design, times, tol)
    over = 2 * fast_retune_us * SCALE                          # retune time in SST units
    ca = {b: PHASE_RUNS * t for b, t in ta.items() if design.capable(b)}
    cb = {b: PHASE_RUNS * t for b, t in tb.items() if design.capable(b)}
    t_best = min(ca.values()) + min(cb.values()) + over
    lim = (1 + tol) * t_best - over
    pa = [b for b in rs.pareto_min({b: t for b, t in ca.items() if t <= lim - min(cb.values())}) if design.pump(b)]
    pb = [b for b in rs.pareto_min({b: t for b, t in cb.items() if t <= lim - min(ca.values())}) if design.pump(b)]
    best = None
    for a in pa:
        for b in pb:
            if ca[a] + cb[b] > lim:
                continue
            la, lb = design.pump(a), design.pump(b)
            laser = max(la[0], lb[0])
            node = max(la[1], lb[1])              # pump fixed at the worst phase; node power conservatively the max
            if best is None or node < best["node"] - 1e-9:
                best = dict(setting=(a, b), time=ca[a] + cb[b] + over, laser=laser, node=node)
    return best


def fmt(b):
    if b is None:
        return "-"
    if isinstance(b[0], tuple):
        return " | ".join(rs.fmt_b(x) for x in b)
    return rs.fmt_b(b)


if __name__ == "__main__":
    grids = load_grids()
    D = make_designs()
    oa, o0 = conventional()
    regs = ["net"] + sorted((r for r in grids if r != "net"), reverse=True)
    print(f"conventional lasers: O-A {oa:.3f} W, O0 {o0:.3f} W")

    rows = []
    print("\n=== Part 1: NIC sweep (single workloads) ===")
    for reg in regs:
        for w in rs.WORKLOADS:
            if not grids[reg].get(w):
                continue
            t_glob = min(grids[reg][w].values())
            done = {}
            for d in ("E", "O-B", "P1", "O0-R", "P2", "P2@O0-R"):
                if d == "P2@O0-R":       # steering alone, without an OCS: P2 held to the speed O0-R reaches
                    c = best_config(D["P2"], grids[reg][w], t_target=done["O0-R"]["time"] / (1 + TOL))
                else:
                    c = best_config(D[d], grids[reg][w])
                if c is None:
                    continue
                done[d] = c
                rows.append([reg, w, d, rs.fmt_b(c["setting"]), c["time"], c["time"] / t_glob, c["laser"], c["node"]])
                print(f"{str(reg):5} {w:12} {d:5} {rs.fmt_b(c['setting']):>16} time {c['time']:8.1f} (x{c['time']/t_glob:.3f}) laser {c['laser']:.3f} node {c['node']:.2f}")
    with open(os.path.join(RES, "np_nic_sweep.csv"), "w", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(["nic", "workload", "design", "bandwidth_xyz_Gbps", "time_us", "time_vs_fastest", "laser_W", "node_W"])
        for r in rows:
            wr.writerow(r[:4] + [f"{v:.5g}" for v in r[4:]])
        wr.writerow(["ref", "all", "O-A_conventional", "-", "", "", f"{oa:.5g}", ""])
        wr.writerow(["ref", "all", "O0_conventional", "-", "", "", f"{o0:.5g}", ""])

    rows = []
    print("\n=== Part 2: phase-changing traffic ===")
    for reg in regs:
        for a, b in PAIRS:
            if not (grids[reg].get(a) and grids[reg].get(b)):
                continue
            variants = [(d, None) for d in ("E", "O-B", "P1", "O0-R", "P2")] + [("P2", us) for us in RETUNE_US]
            for d, us in variants:
                c = phase_eval(D[d], grids[reg][a], grids[reg][b], us)
                name = d if us is None else f"P2-fast {us:g}us"
                if c is None:
                    continue
                rows.append([reg, f"{a}+{b}", name, fmt(c["setting"]), c["time"], c["laser"], c["node"]])
                print(f"{str(reg):5} {a}+{b:12} {name:14} {fmt(c['setting']):>34} time {c['time']:9.1f} laser {c['laser']:.3f} node {c['node']:.2f}")
    with open(os.path.join(RES, "np_phases.csv"), "w", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(["nic", "pair", "design", "bandwidth_xyz_Gbps", "cycle_time_us", "laser_W", "node_W"])
        for r in rows:
            wr.writerow(r[:4] + [f"{v:.5g}" for v in r[4:]])
