#!/usr/bin/env python3
"""
Mixed-Rate Spectrum-Aware Comb Power Steering Model (ELEN E6488).
Assigns high-power comb lines to saturated links at 32 Gb/s, medium-power lines
at 24 Gb/s, and weaker outer comb lines to lightly loaded links at 16 Gb/s
so every active channel maintains >= 2.0 dB link margin.
"""
import csv
import json
from pathlib import Path

NUM_NODES = 64
TOKENS_PER_UPDATE = 32768
TERMINALS_PER_NODE = 30
TARGET_MARGIN_DB = 2.0

TIMINGS_NS = {
    "even_comb_baseline": 65_646_771,      # B0 uniform allocation
    "static_spectrum_steered": 58_740_409, # S0 traffic-aware steering
    "dyn_fsr_steered": 58_404_692,         # M16 dynamic phase steering
}

COMB_STATES = {
    "100GHz": {"csv_file": "100GHz.csv", "comb_ce": 0.336},
    "200GHz": {"csv_file": "200GHz.csv", "comb_ce": 0.481},
    "300GHz": {"csv_file": "300GHz.csv", "comb_ce": 0.636},
}

# Measured link-budget thresholds from Cullen et al. (Fig. 2c)
RATE_THRESHOLDS = {
    32.0: {"link_loss_dB": 15.45, "rx_sens_dBm": -19.36, "min_req_dBm": -3.91},
    24.0: {"link_loss_dB": 16.05, "rx_sens_dBm": -20.61, "min_req_dBm": -4.56},
    16.0: {"link_loss_dB": 17.05, "rx_sens_dBm": -22.37, "min_req_dBm": -5.32},
}

P_ROUTER_W = 10.0
P_EIC_FIXED_W = 0.98688
P_EIC_VAR_PER_TERM_W = 0.131584
DFB_PUMP_WPE = 0.35
COMB_THERMAL_W = 0.100
RING_THERMAL_W = 30 * 2 * 0.0006

def dbm_to_mw(dbm):
    return 10.0 ** (dbm / 10.0)

def load_comb_lines(csv_path, pump_min_nm=1550.0, pump_max_nm=1554.5):
    lines = []
    with csv_path.open("r", encoding="utf-8") as f:
        for row in csv.reader(f):
            if not row or len(row) < 2:
                continue
            try:
                wl = float(row[0].strip())
                pwr = float(row[1].strip())
            except ValueError:
                continue
            if pump_min_nm <= wl <= pump_max_nm:
                continue
            lines.append((wl, pwr))
    lines.sort(key=lambda x: x[0])
    return lines

def assign_rate_by_power(power_dbm, target_margin=TARGET_MARGIN_DB):
    """
    Power-steering rate allocator: assigns the highest data rate (32, 24, or 16 Gb/s)
    whose link budget closes with >= target_margin dB. Returns None if line is too weak.
    """
    for rate in (32.0, 24.0, 16.0):
        margin = power_dbm - RATE_THRESHOLDS[rate]["min_req_dBm"]
        if margin >= target_margin:
            return rate, margin
    return None, power_dbm - RATE_THRESHOLDS[16.0]["min_req_dBm"]

def evaluate_mixed_steering(name, t_ns, state_key, assignments, is_dynamic=False):
    st = COMB_STATES[state_key]
    total_optical_mw = sum(dbm_to_mw(pwr) for _, pwr, _, _ in assignments)
    agg_bw_gbps = sum(rate for _, _, rate, _ in assignments)
    margins = [m for _, _, _, m in assignments]

    counts = {32: 0, 24: 0, 16: 0}
    for _, _, rate, _ in assignments:
        counts[int(rate)] += 1

    pump_optical_mw = total_optical_mw / st["comb_ce"]
    pump_dc_w = (pump_optical_mw / 1000.0) / DFB_PUMP_WPE

    p_eic_w = P_EIC_FIXED_W + len(assignments) * P_EIC_VAR_PER_TERM_W
    p_node_w = P_ROUTER_W + p_eic_w + RING_THERMAL_W + COMB_THERMAL_W + pump_dc_w
    p_network_w = p_node_w * NUM_NODES

    t_sec = t_ns / 1e9
    e_reconfig_j = (32 * 2 * 2.0e-6) if is_dynamic else 0.0
    e_total_j = p_network_w * t_sec + e_reconfig_j

    return {
        "candidate": name,
        "comb_state": state_key,
        "rate_mix_32G_24G_16G": f"{counts[32]} / {counts[24]} / {counts[16]}",
        "agg_node_BW_Gbps": agg_bw_gbps,
        "worst_margin_dB": round(min(margins), 2),
        "feasible_all_gt_2dB": min(margins) >= TARGET_MARGIN_DB,
        "pump_optical_mW_per_node": round(pump_optical_mw, 2),
        "network_power_W": round(p_network_w, 2),
        "T_ready_ms": round(t_ns / 1e6, 3),
        "total_energy_J": round(e_total_j, 3),
        "energy_mJ_per_tok": round((e_total_j * 1000.0) / TOKENS_PER_UPDATE, 4),
    }

def main():
    base_dir = Path(__file__).resolve().parent
    results = []

    for state_key, st in COMB_STATES.items():
        csv_path = base_dir / st["csv_file"]
        if not csv_path.is_file():
            continue

        all_lines = load_comb_lines(csv_path)
        by_power = sorted(all_lines, key=lambda x: x[1], reverse=True)

        # Rate-adaptive assignment across the top 30 usable comb lines
        steered_assignments = []
        for wl, pwr in by_power:
            rate, margin = assign_rate_by_power(pwr)
            if rate is not None and len(steered_assignments) < TERMINALS_PER_NODE:
                steered_assignments.append((wl, pwr, rate, margin))

        # Unsteered uniform baseline (forces uniform rate across 30 lines, showing margin failure)
        unsteered_uniform = [(w, p, 32.0, p - RATE_THRESHOLDS[32.0]["min_req_dBm"]) for w, p in by_power[:TERMINALS_PER_NODE]]

        results.append(evaluate_mixed_steering(f"{state_key}_uniform_32G_unsteered", TIMINGS_NS["even_comb_baseline"], state_key, unsteered_uniform, False))
        if steered_assignments:
            results.append(evaluate_mixed_steering(f"{state_key}_mixed_static_steered", TIMINGS_NS["static_spectrum_steered"], state_key, steered_assignments, False))
            results.append(evaluate_mixed_steering(f"{state_key}_mixed_dyn_steered", TIMINGS_NS["dyn_fsr_steered"], state_key, steered_assignments, True))

    (base_dir / "mixed_steering_results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(results, indent=2))

if __name__ == "__main__":
    main()
