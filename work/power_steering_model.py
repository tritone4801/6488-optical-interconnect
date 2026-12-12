#!/usr/bin/env python3
"""
Calibrated Comb-Laser Baseline & Power-Steering Model (ELEN E6488).
Uses literature values: -19 dBm @ 16G (+3 dB/doubling), 13 dB path loss,
2 dB OCS/filter loss, 41% comb CE, 35% DFB WPE, 100 mW comb thermal tuning.
"""
import json
import math

NUM_NODES = 64
TERMINALS_PER_NODE = 30
LANE_RATE_GBPS = 32.0
TOKENS_PER_UPDATE = 32768

TIMINGS_NS = {
    "B0_even_comb_baseline": 65_646_771,   # Step 1: All-even power comb baseline
    "S0_static_power_steered": 58_740_409, # Step 2a: Static power-steered comb
    "M16_dyn_power_steered": 58_404_692,   # Step 2b: Dynamic phase-steered comb
}

# Non-optical node power (W per node) from parameters_B0_S0_M16.json
P_ROUTER_W = 10.0
P_EIC_FIXED_W = 0.98688
P_EIC_VAR_PER_TERM_W = 0.131584

# Literature-calibrated Comb & Optical Parameters (from your reference table)
LIT_CONFIG = {
    "num_comb_lines": 5,                 # 5 O-band wavelengths (6 spatial lanes/line = 30 terminals)
    "dfb_wpe": 0.35,                     # 35% DFB pump laser WPE
    "comb_ce": 0.41,                     # 41% Kerr comb conversion efficiency
    "comb_thermal_W_per_node": 0.100,    # 100 mW thermal tuning of Kerr comb
    "resonator_thermal_mW": 0.6,         # 0.6 mW per microring resonator (TX + RX = 2 rings/terminal)
    "rx_sens_16G_dBm": -19.0,            # -19 dBm at 16 Gb/s (Cullen et al.)
    "link_margin_dB": 2.0,               # Engineering margin
    "fixed_path_loss_dB": 13.0,          # 13 dB fixed path loss
    "ocs_or_filter_loss_dB": 2.0,        # 2 dB OCS / gain-filter insertion loss
    "steering_extra_loss_dB": 0.5,       # Extra filter loss when steering unequal power
    "max_comb_pump_optical_mW": 250.0,   # Max DFB pump optical power per node (mW)
    "filter_reconfig_energy_uJ": 2.0,    # Dynamic tuning energy per changed node (uJ)
    "reconfig_events": 2,
}

def rx_sensitivity_dBm(rate_gbps, sens_16g_dbm):
    """Scales receiver sensitivity by +3 dB per doubling of bit rate."""
    return sens_16g_dbm + 3.0 * math.log2(rate_gbps / 16.0)

def dbm_to_mw(dbm):
    return 10.0 ** (dbm / 10.0)

def evaluate_design(name, t_ns, rate_gbps, is_steered, is_dynamic, cfg):
    rx_sens = rx_sensitivity_dBm(rate_gbps, cfg["rx_sens_16G_dBm"])
    extra_loss = cfg["steering_extra_loss_dB"] if is_steered else 0.0
    total_loss_dB = cfg["link_margin_dB"] + cfg["fixed_path_loss_dB"] + cfg["ocs_or_filter_loss_dB"] + extra_loss

    # Required optical power per active lane (mW) and across all 30 active lanes
    p_lane_req_mw = dbm_to_mw(rx_sens + total_loss_dB)
    p_comb_lines_total_mw = TERMINALS_PER_NODE * p_lane_req_mw
    p_per_comb_line_mw = p_comb_lines_total_mw / cfg["num_comb_lines"]

    # Required DFB pump optical power before 41% comb conversion efficiency
    p_pump_optical_mw = p_comb_lines_total_mw / cfg["comb_ce"]
    feasible = p_pump_optical_mw <= cfg["max_comb_pump_optical_mW"]

    # Electrical DC power of DFB pump (after 35% DFB WPE) + thermal tuning
    p_pump_dc_w = (p_pump_optical_mw / 1000.0) / cfg["dfb_wpe"]
    p_ring_thermal_w = TERMINALS_PER_NODE * 2 * (cfg["resonator_thermal_mW"] / 1000.0)
    p_eic_total_w = P_EIC_FIXED_W + TERMINALS_PER_NODE * P_EIC_VAR_PER_TERM_W

    p_node_w = (
        P_ROUTER_W
        + p_eic_total_w
        + p_ring_thermal_w
        + cfg["comb_thermal_W_per_node"]
        + p_pump_dc_w
    )
    p_network_w = p_node_w * NUM_NODES
    t_sec = t_ns / 1e9
    e_reconfig_j = (32 * cfg["reconfig_events"] * cfg["filter_reconfig_energy_uJ"] * 1e-6) if is_dynamic else 0.0
    e_total_j = (p_network_w * t_sec) + e_reconfig_j

    return {
        "candidate": name,
        "feasible": feasible,
        "rx_sens_dBm": round(rx_sens, 2),
        "total_loss_dB": round(total_loss_dB, 2),
        "per_comb_line_mW": round(p_per_comb_line_mw, 3),
        "pump_optical_mW_per_node": round(p_pump_optical_mw, 2),
        "pump_dc_W_per_node": round(p_pump_dc_w, 3),
        "network_power_W": round(p_network_w, 2),
        "T_ready_ms": round(t_ns / 1e6, 3),
        "throughput_tok_s": round(TOKENS_PER_UPDATE / t_sec, 1),
        "total_energy_J": round(e_total_j, 3),
        "energy_mJ_per_tok": round((e_total_j * 1000.0) / TOKENS_PER_UPDATE, 4),
    }

if __name__ == "__main__":
    results = [
        evaluate_design("B0_even_comb_baseline", TIMINGS_NS["B0_even_comb_baseline"], LANE_RATE_GBPS, False, False, LIT_CONFIG),
        evaluate_design("S0_static_power_steered", TIMINGS_NS["S0_static_power_steered"], LANE_RATE_GBPS, True, False, LIT_CONFIG),
        evaluate_design("M16_dyn_power_steered", TIMINGS_NS["M16_dyn_power_steered"], LANE_RATE_GBPS, True, True, LIT_CONFIG),
    ]
    print(json.dumps(results, indent=2))
