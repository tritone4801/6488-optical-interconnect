"""Torus with optical bypass: does power steering pay off when path losses differ?

With optical bypass, a comb line can carry data past intermediate nodes (express lightpath) instead of being
dropped and re-sent at every hop. Each node passed adds loss L_pass (ring through-ports, couplers, connectors).
Lightpaths to far destinations are therefore lossier than to neighbours, and the spread of path losses grows
with the hop count of the traffic.

Model (power only, no SST: the bandwidth is the same 32 lines x 32 Gb/s = 1.024 Tb/s per node in every case):
  * each node's 32 lines are assigned to 32 lightpaths; the hop counts of these paths follow the traffic
  * path loss = (hops - 1) * L_pass + per-path component variation (Urata-shaped, std 0.136 dB)
  * every line must deliver 32 Gb/s: p_line + g >= S(32) + L_fix + L_path + M
  * no steering: lines are given to paths without regard to power (random order, averaged over draws)
  * steering:    strongest line to the lossiest path
  * pump gain g is the smallest value that serves every line; laser = P_pump0 * 10^(g/10) / WPE
Traffic (4x4x4 torus, dimension-order lightpaths, lines split in proportion to destinations at each distance):
  neighbours   halo exchange: every path is 1 hop (the current torus, no bypass needed)
  pencil       FFT pencil transpose along one dimension (4 nodes): 2 partners at 1 hop, 1 at 2 hops
  all-to-all   every node to all 63 others: C(6,h) destinations at h hops, h = 1..6
Output: results/bp_bypass.csv
"""
import csv
import math
import os
import random
import statistics as st

import power_steering as ps
import rate_steering as rs

L_PASS = (0.25, 0.5, 1.0, 2.0, 3.0, 4.0, 5.0)   # dB per intermediate node passed; v2 extends to on-chip pass-through (see report table)
N_MC = 400
TRAFFIC = {
    "neighbours": {1: 1},
    "pencil": {1: 2, 2: 1},
    "all-to-all": {h: math.comb(6, h) for h in range(1, 7)},
}


def split_lines(weights, n=32):
    """Largest-remainder split of n lines over hop counts, proportional to destination counts."""
    tot = sum(weights.values())
    want = {h: w / tot * n for h, w in weights.items()}
    cnt = {h: int(x) for h, x in want.items()}
    for h in sorted(want, key=lambda h: -(want[h] - cnt[h]))[: n - sum(cnt.values())]:
        cnt[h] += 1
    return [h for h in sorted(cnt) for _ in range(cnt[h])]


def run():
    p, p0, lfix, _ = rs.comb_case(rs.MAIN)
    need = rs.S(32) + lfix + rs.M                       # required dBm at zero path loss
    rng = random.Random(11)
    rows = []
    for tr, wts in TRAFFIC.items():
        hops = split_lines(wts, len(p))
        for lp in (L_PASS if tr != "neighbours" else (0.0,)):
            g_ns, g_st = [], []
            for _ in range(N_MC):
                var = [x - ps.OCS_MEAN for x in ps.draw_ocs(rng, len(p))]
                loss = [(h - 1) * lp + v for h, v in zip(hops, var)]
                order = loss[:]
                rng.shuffle(order)                           # no steering: power-blind assignment
                g_ns.append(max(need + l - pk for pk, l in zip(p, order)))
                g_st.append(max(need + l - pk for pk, l in zip(sorted(p, reverse=True), sorted(loss, reverse=True))))
            gn, gs = st.mean(g_ns), st.mean(g_st)
            lw_ns = st.mean(rs.laser_w(p0, g) for g in g_ns)
            lw_st = st.mean(rs.laser_w(p0, g) for g in g_st)
            n_ns = rs.node_power("P2", lw_ns, len(p), 1024)
            n_st = rs.node_power("P2", lw_st, len(p), 1024)
            spread = max((h - 1) * lp for h in hops)
            rows.append(dict(traffic=tr, L_pass_dB=lp, hops=f"{min(hops)}-{max(hops)}", mean_hops=round(st.mean(hops), 2),
                             path_spread_dB=round(spread, 2), laser_nosteer_W=round(lw_ns, 3), laser_steer_W=round(lw_st, 3),
                             laser_saving_pct=round(100 * (1 - lw_st / lw_ns), 1),
                             pump_vs_measured_dB_nosteer=round(gn, 2), pump_vs_measured_dB_steer=round(gs, 2), node_nosteer_W=round(n_ns, 2),
                             node_steer_W=round(n_st, 2), node_saving_pct=round(100 * (1 - n_st / n_ns), 1)))
            print(f"{tr:11s} Lpass {lp:4.2f} dB  spread {spread:4.2f} dB  laser {lw_ns:6.3f} -> {lw_st:6.3f} W "
                  f"({rows[-1]['laser_saving_pct']:5.1f}%)  node {n_ns:6.2f} -> {n_st:6.2f} W ({rows[-1]['node_saving_pct']:4.1f}%)")
    with open(os.path.join(rs.RES, "bp_bypass.csv"), "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0]))
        wr.writeheader()
        wr.writerows(rows)
    print("written results/bp_bypass.csv; lines per hop count:",
          {tr: {h: split_lines(w).count(h) for h in w} for tr, w in TRAFFIC.items()})


def run_express(passes=1, fname="bp_express.csv"):
    """The network simulated in SST: torus + one express link per dimension to the opposite node
    (passes 1 node in a ring of 4, 3 nodes in a ring of 8). A fraction f of each dimension's bandwidth
    (and so of the 32 lines) uses the express link."""
    p, p0, lfix, _ = rs.comb_case(rs.MAIN)
    need = rs.S(32) + lfix + rs.M
    rng = random.Random(12)
    rows = []
    for f in (0.1, 0.2, 0.3, 0.4, 0.5, 0.6):
        n_ex = round(f * len(p))
        hops = [1] * (len(p) - n_ex) + [1 + passes] * n_ex
        for lp in L_PASS:
            g_ns, g_st = [], []
            for _ in range(N_MC):
                var = [x - ps.OCS_MEAN for x in ps.draw_ocs(rng, len(p))]
                loss = [(h - 1) * lp + v for h, v in zip(hops, var)]
                order = loss[:]
                rng.shuffle(order)
                g_ns.append(max(need + l - pk for pk, l in zip(p, order)))
                g_st.append(max(need + l - pk for pk, l in zip(sorted(p, reverse=True), sorted(loss, reverse=True))))
            lw_ns = st.mean(rs.laser_w(p0, g) for g in g_ns)
            lw_st = st.mean(rs.laser_w(p0, g) for g in g_st)
            rows.append(dict(express_frac=f, express_lines=n_ex, L_pass_dB=lp, laser_nosteer_W=round(lw_ns, 3),
                             laser_steer_W=round(lw_st, 3), laser_saving_pct=round(100 * (1 - lw_st / lw_ns), 1),
                             pump_vs_measured_dB_nosteer=round(st.mean(g_ns), 2), pump_vs_measured_dB_steer=round(st.mean(g_st), 2)))
    with open(os.path.join(rs.RES, fname), "w", newline="") as fh:
        wr = csv.DictWriter(fh, fieldnames=list(rows[0]))
        wr.writeheader()
        wr.writerows(rows)
    print("written results/" + fname)


# Ring tuning power for steering (not in node power elsewhere). Thermal tuning efficiency of silicon
# microrings: 3.3-5.5 uW/GHz (MIT PMG: Timurdogan 2013, Watts 2009); 4.4 uW/GHz used here.
TUNE_UW_PER_GHZ = 4.4
SPACING_GHZ = 300.0


def tuning_power():
    """Average heater power held per node, for two ways of building steering (64 rings = 32 lines x 2 ends)."""
    n_rings = 64
    span = 32 * SPACING_GHZ
    cases = {"nearby (move by up to one line, avg 1/2 spacing)": SPACING_GHZ / 2,
             "any line to any path (avg 1/2 comb span)": span / 2}
    out = []
    for name, ghz in cases.items():
        per = TUNE_UW_PER_GHZ * ghz / 1000          # mW per ring
        out.append(dict(case=name, avg_detune_GHz=ghz, mW_per_ring=round(per, 2), W_per_node=round(per * n_rings / 1000, 3)))
    with open(os.path.join(rs.RES, "bp_tuning.csv"), "w", newline="") as fh:
        wr = csv.DictWriter(fh, fieldnames=list(out[0]))
        wr.writeheader()
        wr.writerows(out)
    for r in out:
        print(r)


if __name__ == "__main__":
    run()
    run_express()
    run_express(passes=3, fname="bp_express_8.csv")
    tuning_power()
