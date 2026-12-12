#!/usr/bin/env python3
"""
Generates 4 publication-ready Matplotlib figures for ELEN E6488 Power Steering:
  1. Digitized Cullen et al. comb spectra (100/200/300 GHz) + rate thresholds
  2. Link margin & energy-per-token comparison across comb states
  3. SST packet-level tail FCT & makespan vs. traffic skew and reconfig latency
  4. 64-node 4x4x4 torus speedups: Network-bound vs. Endpoint-capped regimes
"""
import csv
import json
from pathlib import Path
import matplotlib.pyplot as plt
import numpy as np

BASE = Path(__file__).resolve().parent
FIG_DIR = BASE / "out" / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.size": 10,
    "axes.titlesize": 11,
    "axes.labelsize": 10,
    "legend.fontsize": 8.5,
    "figure.dpi": 300,
})

# ------------------------------------------------------------------------------
# FIGURE 1: Digitized Comb Spectra & Mixed-Rate Sensitivity Thresholds
# ------------------------------------------------------------------------------
def plot_comb_spectra():
    fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.0), sharey=True)
    specs = [
        ("100GHz.csv", "100 GHz Comb State (CE = 33.6%)", -3.91, -4.56, -5.32),
        ("200GHz.csv", "200 GHz Comb State (CE = 48.1%)", -3.91, -4.56, -5.32),
        ("300GHz.csv", "300 GHz Comb State (CE = 63.6%)", -3.91, -4.56, -5.32),
    ]
    for ax, (fname, title, r32, r24, r16) in zip(axes, specs):
        p = BASE / fname
        if not p.is_file():
            continue
        wls, pwrs = [], []
        with p.open("r", encoding="utf-8") as f:
            for row in csv.reader(f):
                if len(row) < 2:
                    continue
                try:
                    w, pw = float(row[0]), float(row[1])
                except ValueError:
                    continue
                if 1550.0 <= w <= 1554.5:
                    continue
                wls.append(w)
                pwrs.append(pw)
        order = np.argsort(wls)
        wls, pwrs = np.array(wls)[order], np.array(pwrs)[order]
        ax.bar(wls, pwrs - (-15), bottom=-15, width=1.1, color="#2b5c8f", alpha=0.85, label="Comb lines")
        ax.axhline(r32 + 2.0, color="#d95f02", linestyle="--", lw=1.3, label="32 Gb/s + 2dB (-1.91 dBm)")
        ax.axhline(r24 + 2.0, color="#7570b3", linestyle="-.", lw=1.2, label="24 Gb/s + 2dB (-2.56 dBm)")
        ax.axhline(r16 + 2.0, color="#1b9e77", linestyle=":", lw=1.4, label="16 Gb/s + 2dB (-3.32 dBm)")
        ax.set_title(title)
        ax.set_xlabel("Wavelength (nm)")
        ax.set_ylim(-15, 16)
        ax.grid(axis="y", alpha=0.3)
    axes[0].set_ylabel("Comb Line Power (dBm)")
    axes[2].legend(loc="upper right", framealpha=0.9)
    plt.tight_layout()
    plt.savefig(FIG_DIR / "fig1_comb_spectra_thresholds.png")
    plt.close()

# ------------------------------------------------------------------------------
# FIGURE 2: Worst-Case Link Margin & Energy per Token (64-Node LLM)
# ------------------------------------------------------------------------------
def plot_comb_margin_energy():
    jpath = BASE / "mixed_steering_results.json"
    if not jpath.is_file():
        return
    data = json.loads(jpath.read_text(encoding="utf-8"))
    states = ["100GHz", "200GHz", "300GHz"]
    unsteered = [next(d for d in data if d["candidate"] == f"{s}_uniform_32G_unsteered") for s in states]
    steered = [next(d for d in data if d["candidate"] == f"{s}_mixed_static_steered") for s in states]

    x = np.arange(len(states))
    w = 0.35
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 4.0))

    # Panel A: Worst-case Link Margin
    ax1.bar(x - w/2, [d["worst_margin_dB"] for d in unsteered], w, label="Unsteered Uniform 32G", color="#b2182b", alpha=0.85)
    ax1.bar(x + w/2, [d["worst_margin_dB"] for d in steered], w, label="Mixed-Rate Power Steered", color="#2166ac", alpha=0.9)
    ax1.axhline(2.0, color="black", linestyle="--", lw=1.2, label="2.0 dB Feasibility Target")
    ax1.set_xticks(x)
    ax1.set_xticklabels(states)
    ax1.set_ylabel("Worst-Case Link Margin (dB)")
    ax1.set_title("A. Link Budget Feasibility (2.0 dB Target)")
    ax1.grid(axis="y", alpha=0.3)
    ax1.legend()

    # Panel B: Energy per Token
    ax2.bar(x - w/2, [d["energy_mJ_per_tok"] for d in unsteered], w, label="Unsteered Uniform 32G", color="#878787")
    ax2.bar(x + w/2, [d["energy_mJ_per_tok"] for d in steered], w, label="Mixed-Rate Power Steered", color="#1b7837")
    ax2.set_xticks(x)
    ax2.set_xticklabels(states)
    ax2.set_ylabel("Network Energy per Token (mJ/tok)")
    ax2.set_title("B. 64-Node LLM Update Energy Efficiency")
    ax2.set_ylim(1.4, 2.15)
    ax2.grid(axis="y", alpha=0.3)
    ax2.legend()

    plt.tight_layout()
    plt.savefig(FIG_DIR / "fig2_comb_energy_margin.png")
    plt.close()

# ------------------------------------------------------------------------------
# FIGURE 3: SST Packet-Level Skew & Reconfiguration Latency Sweep
# ------------------------------------------------------------------------------
def plot_sst_sweep():
    cpath = BASE / "out" / "sst-power-steering" / "sweep_summary.csv"
    if not cpath.is_file():
        return
    rows = list(csv.DictReader(cpath.open("r", encoding="utf-8")))
    skews = [1, 2, 4, 8]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 4.0))

    # Panel A: Tail (p99) FCT vs Traffic Skew (at reconfig=0)
    even_p99 = [float(next(r["p99_fct_ns"] for r in rows if r["mode"]=="even" and int(r["hotspot_ratio"])==s and int(r["reconfig_ns"])==0))/1e3 for s in skews]
    steer_p99 = [float(next(r["p99_fct_ns"] for r in rows if r["mode"]=="steered" and int(r["hotspot_ratio"])==s and int(r["reconfig_ns"])==0))/1e3 for s in skews]
    x = np.arange(len(skews))
    w = 0.35
    ax1.bar(x - w/2, even_p99, w, label="Even Power (24 Gb/s all)", color="#7f7f7f")
    ax1.bar(x + w/2, steer_p99, w, label="Power Steered (32G hot / 16G cold)", color="#1f78b4")
    ax1.set_xticks(x)
    ax1.set_xticklabels([f"{s}x" for s in skews])
    ax1.set_xlabel("Hotspot Traffic Skew Ratio")
    ax1.set_ylabel("Tail (p99) Flow Completion Time (µs)")
    ax1.set_title("A. Tail FCT vs. Workload Skew (Break-Even at 2x)")
    ax1.grid(axis="y", alpha=0.3)
    ax1.legend()

    # Panel B: Makespan vs Reconfiguration Latency (at 8x skew)
    reconfigs = [0, 1000, 5000]
    even_ms = [float(next(r["makespan_ns"] for r in rows if r["mode"]=="even" and int(r["hotspot_ratio"])==8 and int(r["reconfig_ns"])==rc))/1e3 for rc in reconfigs]
    steer_ms = [float(next(r["makespan_ns"] for r in rows if r["mode"]=="steered" and int(r["hotspot_ratio"])==8 and int(r["reconfig_ns"])==rc))/1e3 for rc in reconfigs]
    ax2.plot(reconfigs, even_ms, "o--", color="#7f7f7f", lw=2, label="Even Power (24 Gb/s)")
    ax2.plot(reconfigs, steer_ms, "s-", color="#1f78b4", lw=2, label="Power Steered (32G/16G)")
    ax2.set_xlabel("Comb Reconfiguration Latency per Slot (ns)")
    ax2.set_ylabel("Total All-to-All Makespan (µs)")
    ax2.set_title("B. Reconfiguration Penalty at 8x Traffic Skew")
    ax2.set_xticks(reconfigs)
    ax2.grid(True, alpha=0.3)
    ax2.legend()

    plt.tight_layout()
    plt.savefig(FIG_DIR / "fig3_sst_skew_reconfig.png")
    plt.close()

# ------------------------------------------------------------------------------
# FIGURE 4: 64-Node 4x4x4 Torus — Network-Bound vs. Endpoint-Capped Speedups
# ------------------------------------------------------------------------------
def plot_torus_64():
    net_path = BASE / "out" / "sst-torus-64" / "torus_summary.csv"
    ep_path = BASE / "out" / "sst-torus-64" / "torus_summary_endpoint_capped.csv"
    if not net_path.is_file():
        return

    def parse_ms(path):
        out = {}
        for r in csv.DictReader(path.open("r", encoding="utf-8")):
            out[r["workload"]] = float(r["sim_time_raw"].replace("ms", "").strip())
        return out

    net = parse_ms(net_path)
    ep = parse_ms(ep_path) if ep_path.is_file() else {}

    workloads = ["halo_cubic", "halo_elongX", "halo_elongZ", "fft3d"]
    labels = ["Halo3D\n(Cubic)", "Halo3D\n(Elong. X)", "Halo3D\n(Elong. Z)", "FFT3D\n(All-to-All)"]

    net_speedup = [100.0 * (1.0 - net[f"{w}_steered"] / net[f"{w}_960G"]) for w in workloads]
    ep_speedup = [100.0 * (1.0 - ep[f"{w}_steered"] / ep[f"{w}_960G"]) for w in workloads] if ep else [0]*4

    x = np.arange(len(workloads))
    w = 0.35
    fig, ax = plt.subplots(figsize=(8.0, 4.0))
    rects1 = ax.bar(x - w/2, net_speedup, w, label="Network-Bound Regime (1/16 SST Scale)", color="#2b5c8f")
    if ep:
        rects2 = ax.bar(x + w/2, ep_speedup, w, label="Endpoint-Capped Regime (NIC Bottlenecked)", color="#bdbdbd")
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylabel("Runtime Reduction vs. Uniform 960 Gb/s (%)")
    ax.set_title("64-Node 4x4x4 Torus: Power-Steering Speedup by Operating Regime")
    ax.set_ylim(0, 36)
    ax.grid(axis="y", alpha=0.3)
    ax.legend()

    for rect in rects1:
        h = rect.get_height()
        ax.annotate(f"{h:.1f}%", xy=(rect.get_x() + rect.get_width()/2, h),
                    xytext=(0, 3), textcoords="offset points", ha="center", va="bottom", fontsize=9)

    plt.tight_layout()
    plt.savefig(FIG_DIR / "fig4_torus64_speedups.png")
    plt.close()

if __name__ == "__main__":
    plot_comb_spectra()
    plot_comb_margin_energy()
    plot_sst_sweep()
    plot_torus_64()
    print("Generated all figures in:", FIG_DIR)
