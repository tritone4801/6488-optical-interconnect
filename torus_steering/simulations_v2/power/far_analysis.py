"""v2: the 2x2 for far traffic: plain torus / express torus x no steering / steering (P2 rings), 8x8x8 torus.

Speed (SST, results/sst_far_sweep.csv + the earlier express sweeps):
  plain, no steering      even split over the 6 directions (170.7 Gb/s each), no express links
  plain, steering         rings move bandwidth between X/Y/Z: fastest of the even split and the split grid
                          (192/160/160, 192/192/128, 224/160/128, 256/128/128 Gb/s; all orderings for X-heavy halo)
  express, no steering    express share fixed in hardware: one share f* for every job (the share with the
                          lowest average run time over all workloads below)
  express, steering       rings choose the express share per job: fastest share, 0% included
Laser (link budget, same model as bypass.run_express): f of the 32 lines use express paths that pass
k/2-1 = 3 nodes (L_pass dB each); without steering lines go to paths power-blind, with steering strongest
line to lossiest path. The direction split does not change the laser (every ring path is 1 hop).
Output: results/far_2x2.csv, results/far_express_curves.csv
"""
import csv
import os
import random
import statistics as st
from functools import lru_cache

import power_steering as ps
import rate_steering as rs

RES = rs.RES
PASSES = 3                      # 8x8x8: express link to the opposite node passes 3 nodes
L_PASS = (0.5, 1.0, 2.0, 3.0)
N_MC = 400

WORKLOADS = [  # key, label, source
    ("halo_cubic", "Halo, compact job", "compact"),
    ("halo_elongX", "Halo X-heavy, compact job", "compact"),
    ("halo_cubic_frag", "Halo, fragmented job", "frag"),
    ("halo_elongX_frag", "Halo X-heavy, fragmented job", "frag"),
    ("fft3d_frag", "FFT, fragmented job", "frag"),
    ("halo_interleave", "Halo, interleaved job (neighbours 3-4 hops)", "far"),
    ("halo_tornado", "Halo, tornado (neighbours 3 hops)", "far"),
    ("pair_opposite", "Pairs, opposite node (4 hops per dim)", "far"),
    ("pair_bitcomp", "Pairs, bit-complement", "far"),
]
EVEN = round(1024 / 6, 4)


@lru_cache(maxsize=None)
def laser(f, lp, steer, passes=PASSES):
    p, p0, lfix, _ = rs.comb_case(rs.MAIN)
    need = rs.S(32) + lfix + rs.M
    rng = random.Random(12)
    n_ex = round(f * len(p))
    hops = [1] * (len(p) - n_ex) + [1 + passes] * n_ex
    gs = []
    for _ in range(N_MC):
        var = [x - ps.OCS_MEAN for x in ps.draw_ocs(rng, len(p))]
        loss = [(h - 1) * lp + v for h, v in zip(hops, var)]
        if steer:
            gs.append(max(need + l - pk for pk, l in zip(sorted(p, reverse=True), sorted(loss, reverse=True))))
        else:
            order = loss[:]
            rng.shuffle(order)
            gs.append(max(need + l - pk for pk, l in zip(p, order)))
    return st.mean(rs.laser_w(p0, g) for g in gs)


def load():
    """times[key] = {"express": {f: t}, "grid": {(bx,by,bz): t}} (8x8x8, averaged over seeds)."""
    acc = {}
    def add(key, kind, x, t):
        acc.setdefault(key, {}).setdefault(kind, {}).setdefault(x, []).append(t)
    for r in csv.DictReader(open(os.path.join(RES, "sst_express_sweep_8.csv"))):
        if r["sim_time_us"] not in ("", "NA"):
            add(r["workload"], "express", round(float(r["frac"]), 4), float(r["sim_time_us"]))
    for r in csv.DictReader(open(os.path.join(RES, "sst_express_frag_8.csv"))):
        if r["sim_time_us"] not in ("", "NA"):
            add(r["workload"] + "_frag", "express", round(float(r["frac"]), 4), float(r["sim_time_us"]))
    for r in csv.DictReader(open(os.path.join(RES, "sst_far_sweep.csv"))):
        if r["sim_time_us"] in ("", "NA") or r["shape"] != "8x8x8":
            continue
        b = (round(float(r["bx"]), 4), round(float(r["by"]), 4), round(float(r["bz"]), 4))
        if r["cfg"] == "express" or b == (EVEN, EVEN, EVEN):
            f = round(float(r["ex"]) * 3 / 1024, 4)
            add(r["tag"], "express", f, float(r["sim_time_us"]))
        else:
            add(r["tag"], "grid", b, float(r["sim_time_us"]))
    return {k: {kind: {x: st.mean(v) for x, v in d.items()} for kind, d in kd.items()} for k, kd in acc.items()}


def main():
    T = load()
    keys = [w for w in WORKLOADS if w[0] in T and 0.0 in T[w[0]].get("express", {})]
    # fixed express share for "express, no steering": lowest mean run time relative to the plain torus
    fracs = sorted(set.intersection(*(set(T[k]["express"]) for k, _, _ in keys)) - {0.0})
    rel = {f: st.mean(T[k]["express"][f] / T[k]["express"][0.0] for k, _, _ in keys) for f in fracs}
    f_fix = min(rel, key=rel.get)
    rows, curves = [], []
    for k, lab, src in keys:
        ex = T[k]["express"]
        t0 = ex[0.0]
        grid = dict(T[k].get("grid", {}))
        grid[(EVEN, EVEN, EVEN)] = t0
        b_ps = min(grid, key=grid.get)
        f_st = min(ex, key=ex.get)
        row = dict(workload=k, label=lab, source=src, f_fixed=f_fix, f_steer=f_st,
                   split_plain_steer="/".join(f"{v:.0f}" for v in b_ps), has_grid=int(len(grid) > 1),
                   t_plain_us=round(t0, 1), t_plain_steer_us=round(grid[b_ps], 1),
                   t_express_fixed_us=round(ex[f_fix], 1), t_express_steer_us=round(ex[f_st], 1))
        for d in ("plain_steer", "express_fixed", "express_steer"):
            row[f"speedup_{d}_pct"] = round(100 * (1 - row[f"t_{d}_us"] / t0), 1)
        row["laser_plain_W"] = round(laser(0.0, 1.0, False), 3)
        row["laser_plain_steer_W"] = round(laser(0.0, 1.0, True), 3)
        for lp in L_PASS:
            row[f"laser_express_fixed_{lp:g}dB_W"] = round(laser(f_fix, lp, False), 3)
            row[f"laser_express_steer_{lp:g}dB_W"] = round(laser(f_st, lp, True), 3)
            row[f"laser_express_steer_nosteer_{lp:g}dB_W"] = round(laser(f_st, lp, False), 3)
        rows.append(row)
        for f, t in sorted(ex.items()):
            curves.append(dict(workload=k, frac=f, sim_time_us=round(t, 1), vs_plain_pct=round(100 * (t / t0 - 1), 1)))
    for fn, data in (("far_2x2.csv", rows), ("far_express_curves.csv", curves)):
        with open(os.path.join(RES, fn), "w", newline="") as fh:
            wr = csv.DictWriter(fh, fieldnames=list(data[0]))
            wr.writeheader()
            wr.writerows(data)
    print(f"fixed express share {f_fix} (mean rel. time {rel[f_fix]:.3f})")
    for r in rows:
        print(f"{r['label'][:44]:44s} plain {r['t_plain_us']:9.1f}  plain+steer {r['speedup_plain_steer_pct']:+6.1f}%  "
              f"express fixed {r['speedup_express_fixed_pct']:+6.1f}%  express+steer {r['speedup_express_steer_pct']:+6.1f}% (f={r['f_steer']})  "
              f"laser 1dB: fixed {r['laser_express_fixed_1dB_W']} steer {r['laser_express_steer_1dB_W']} (no-steer same f {r['laser_express_steer_nosteer_1dB_W']})")
    print("written results/far_2x2.csv, results/far_express_curves.csv")


if __name__ == "__main__":
    main()
