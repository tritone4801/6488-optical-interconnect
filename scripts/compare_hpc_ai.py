"""Rebuild the comparison tables from archived data. No simulator is required."""

import argparse
import csv
import io
import math
from collections import Counter
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data" / "analysis"
OUT = DATA / "hpc_ai"
GA1 = DATA / "comb_ga1"
WPE = 0.35
CONVERSION = 0.636
THRESHOLD = -19.36 + 16.44 + 2.0  # dBm at the direct 32 Gb/s source
SPLIT_LOSS = 10 * math.log10(2) + 0.5  # dB


def read(path):
    with path.open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def require(ok, message):
    if not ok:
        raise ValueError(message)


def change(old, new):
    return 100 * (new / old - 1)


def splitting(lines, pump):
    """Six pairs of spatially separated branches and N - 12 direct lanes."""
    for n in (30, 32):
        direct = lines[n - 1]
        last_direct = lines[(n - 6) - 1]  # One-based rank N - 6
        split = min(last_direct, lines[5] - SPLIT_LOSS)
        before = pump * 10 ** ((THRESHOLD - direct) / 10)
        after = pump * 10 ** ((THRESHOLD - split) / 10)
        yield dict(lanes=n, distinct_lines_after=n - 6, direct_min_dBm=direct,
                   split_direct_min_dBm=last_direct, split_pair_min_dBm=lines[5] - SPLIT_LOSS,
                   effective_min_dBm=split, margin_gain_dB=split - direct,
                   direct_pump_mW_node=before, split_pump_mW_node=after,
                   direct_laser_DC_W_node=before / (1000 * WPE),
                   split_laser_DC_W_node=after / (1000 * WPE),
                   laser_saving_pct=-change(before, after), evidence="analytical")


def matching(lines, pump):
    """Exact uniform-permutation expectation for Fig. 14 without random loss jitter."""
    powers = lines[:32]
    passes = [4] * 3 + [3] * 8 + [2] * 10 + [1] * 8 + [0] * 3
    for loss in (0, 0.25, 0.5, 1, 2, 3, 4, 5):
        targets = [THRESHOLD + loss * n for n in passes]
        best = max(t - p for t, p in zip(targets, powers))
        # The maximum deficit must equal one of these differences.
        thresholds = sorted({round(t - p, 10) for t in targets for p in powers})
        previous = expected = 0.0
        for g in thresholds:
            probability = 1.0
            for i, target in enumerate(targets):
                eligible = sum(p + g >= target - 1e-9 for p in powers)
                # Each earlier slot took one of these lines, since it was harder.
                probability *= max(eligible - i, 0) / (32 - i)
            expected += (probability - previous) * 10 ** (g / 10)
            previous = probability
        require(abs(previous - 1) < 1e-9, "Incomplete assignment distribution")
        scale = pump / (1000 * WPE)
        mean = scale * expected
        ranked = scale * 10 ** (best / 10)
        yield dict(pass_loss_dB=loss, random_mean_laser_DC_W_node=mean,
                   sorted_laser_DC_W_node=ranked, sorted_pump_offset_dB=best,
                   laser_saving_pct=0.0 if loss == 0 else 100 * (1 - ranked / mean),
                   evidence="analytical_no_jitter")


def ranking(runs):
    controls = read(GA1 / "optics.csv")
    index = {(r["job"], r["optics"]): r for r in controls}
    require(len(controls) == len(index) == 90, "Expected five optical controls per job")
    for job, run in runs.items():
        a, b = (index[job, name] for name in ("PS6", "PS6opt"))
        require(a["T_ms"] == b["T_ms"] == run["T_ready_ms"], f"Timing mismatch in {job}")
        delta = change(float(a["avg_mW"]), float(b["avg_mW"]))
        yield dict(job=job, map=run["map_id"], lane_mix_Gbps=run["lane_mix_Gbps"],
                   fixed_avg_mW_node=a["avg_mW"], ranked_avg_mW_node=b["avg_mW"],
                   fixed_max_mW_node=a["max_mW"], ranked_max_mW_node=b["max_mW"],
                   laser_DC_change_pct=delta,
                   network_change_pct=change(float(a["GA1_W"]), float(b["GA1_W"])),
                   ranked_mean="lower" if delta < 0 else "higher" if delta > 0 else "equal")


def fixed_pump(runs):
    grid = read(GA1 / "energy_grid.csv")
    require(Counter(r["accounting"] for r in grid) == {
        "NATIVE_LEDGER_CONDITIONAL": 18, "SAME_SERVICE_CONDITIONAL": 1740,
        "NO_METRICS": 762}, "The pump grid changed")
    rows = [r for r in grid if r["policy"] == "fixed" and r["network_map"] == "S0"]
    jobs = {job for job, run in runs.items() if run["map_id"] == "S0"}
    for level in range(40, 251, 10):
        for name in ("DirectFixed", "Dopt", "PS6weak", "PS6", "PS6opt"):
            group = [r for r in rows if int(r["level_mW"]) == level and r["optics"] == name]
            require(len(group) == len(jobs) and {r["job"] for r in group} == jobs,
                    f"Incomplete S0 sweep for {level} mW and {name}")
            valid = [r for r in group if r["status"] == "CONDITIONAL" and r["T_ms"]]
            valid.sort(key=lambda r: (float(r["T_ms"]), -int(r["node_Gbps"]), r["job"]))
            best = valid[0] if valid else {}
            ties = [r["job"] for r in valid if r["T_ms"] == best["T_ms"]]
            yield dict(pump_mW_node=level, optics=name, feasible_mixes=len(valid),
                       fastest_jobs="|".join(ties), largest_tied_Gbps=best.get("node_Gbps", ""),
                       ready_ms=best.get("T_ms", ""), network_W=best.get("GA1_W", ""),
                       network_J_update=best.get("GA1_J", ""),
                       evidence="conditional" if valid else "no_feasible_mix")


def time_savings(runs):
    old = {int(r["phase"]): r for r in read(DATA / "phases.csv")}
    new = read(GA1 / "phases.csv")
    ns = {}
    for job, label in (("A01", "B0"), ("B01", "S0")):
        phases = [r for r in new if r["job"] == job]
        require(len(phases) == 10, f"Incomplete intervals in {job}")
        for row in phases:
            i = int(row["phase"])
            ns[job, i] = int(row["end_ns"]) - int(row["start_ns"])
            require(ns[job, i] == int(old[i][label + "_duration_ns"]), f"Mismatch in {job}/{i}")
        total = sum(ns[job, i] for i in range(1, 11))
        require(total == round(1e6 * float(runs[job]["T_ready_ms"])), f"Bad sum in {job}")
    groups = [("Forward through loss", [1, 2]), ("Backward and gradient buckets", list(range(3, 10))),
              ("Optimizer and drain", [10]), ("Complete update", list(range(1, 11))),
              ("Subset of backward intervals", [3, 6, 9])]
    net = sum(ns["A01", i] - ns["B01", i] for i in range(1, 11))
    for name, indices in groups:
        before, after = (sum(ns[job, i] for i in indices) for job in ("A01", "B01"))
        yield dict(interval_group=name, phases="|".join(map(str, indices)), B0_ms=before / 1e6,
                   S0_ms=after / 1e6, saved_ms=(before - after) / 1e6,
                   share_of_net_saving_pct=100 * (before - after) / net)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Compare against saved CSVs without writing")
    args = parser.parse_args()
    lines = sorted((float(r["approx_power_dBm"]) for r in read(OUT / "comb_spectrum.csv")), reverse=True)
    require(len(lines) == 36, "Expected the 36 non-pump bars of Figure 3")
    pump = sum(10 ** (p / 10) for p in lines) / CONVERSION
    runs = {r["job"]: r for r in read(GA1 / "runs.csv")}
    require(len(runs) == 18, "Expected 18 GA1 jobs")
    for r in read(OUT / "hpc_controls.csv"):
        require(2 * sum(int(r[f"OB_P1_P2_{axis}_Gbps_per_direction"]) for axis in "XYZ") == 1024,
                "Inconsistent HPC rate")
        delta = change(float(r["E_or_O0_sst_us"]), float(r["OB_P1_P2_sst_us"]))
        print(f"{r['workload']} time change {delta:+.2f}%")
    outputs = {"line_splitting": list(splitting(lines, pump)), "line_matching": list(matching(lines, pump)),
               "ga1_ranking": list(ranking(runs)), "ga1_fixed_pump": list(fixed_pump(runs)),
               "ga1_time": list(time_savings(runs))}
    print(f"Reference optical pump {pump:.3f} mW")
    print("Ranked means", dict(Counter(r["ranked_mean"] for r in outputs["ga1_ranking"])))
    for name, rows in outputs.items():
        path = OUT / (name + ".csv")
        buffer = io.StringIO()
        writer = csv.writer(buffer, lineterminator="\n")
        writer.writerow(rows[0].keys())
        for row in rows:
            writer.writerow(f"{v:.8f}" if isinstance(v, float) else v for v in row.values())
        if args.check:
            require(buffer.getvalue() == path.read_text(encoding="utf-8"), f"Stale output {path}")
        else:
            path.write_bytes(buffer.getvalue().encode("utf-8"))
        print("Checked" if args.check else "Wrote", path.name, len(rows), "rows")


if __name__ == "__main__":
    main()
