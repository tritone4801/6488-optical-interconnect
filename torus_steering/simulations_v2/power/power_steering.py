"""Optical power steering (design P) vs. the same comb network without steering (design O).

For one node: one Kerr comb feeds N_ch data lines; the lines leave the node on F fibers and each fiber
passes one OCS connection with its own insertion loss. Line k on fiber j has margin

    margin_kj = P_line,k - [L_TX + L_extra + IL_OCS,j] - L_RX - S(r) - M          (dB)

The comb lines scale together with the pump, so the pump must be turned up (or may be turned down)
until the worst line has zero margin:

    P_pump = P_pump,0 * 10^(-min_k margin_k / 10)
    P_pump,0 = (sum of all comb line powers at the measured pump) / CE           ([3] Fig. 1a, 1b)
    P_laser = P_pump / WPE

  O (no steering): lines go to fibers in wavelength order (the default demux), blind to path loss.
  P (steering):    the strongest lines go to the lossiest fibers (sorted pairing). This minimises the
                   worst-case requirement and therefore the pump (exchange argument; equivalent to the
                   min-max assignment problem when any line can be steered to any fiber).
OCS losses are drawn from the digitized Urata Fig. 9a histogram, Monte Carlo over many node draws.

Run: python3 power_steering.py      (writes ../results/power_*.csv and prints a summary)
"""
import csv, math, os, random, statistics as st

HERE = os.path.dirname(os.path.abspath(__file__))
INP = os.path.join(HERE, "..", "inputs")
RES = os.path.join(HERE, "..", "results")
os.makedirs(RES, exist_ok=True)

# ---- calibrated link budget (see E6488 Link Budget Calibration) ----
L_TX0, L_RX0, OIL, S16 = 12.22, 1.82, 0.10, -22.37
M_DESIGN = 2.0          # dB design margin (our choice)
WPE = 0.35              # pump laser wall-plug efficiency, [4] p. 1589
L_EXTRA = 1.0           # dB, uniform: fan-out/demux + 2 fiber connectors to/from the OCS (placeholder)
F_DEFAULT = 12          # v2: fibers (= OCS ports) per node; v1 used 24 (one per 42.7 Gb/s bandwidth unit)
NODE_IO_GBPS = 1024
# state: (spacing GHz, lines used, Gb/s per line, rings per bus, conversion efficiency [3] Fig. 1a)
STATES = {"100 GHz": (100, 64, 16, 16, 0.336), "200 GHz": (200, 42, 24, 11, 0.481), "300 GHz": (300, 32, 32, 8, 0.636)}

# ---- per-node power terms other than the laser (W) ----
P_ROUTER = 10.0                      # team repo PHYSICAL_PARAMETERS.md, engineering estimate (all designs)
E_SERDES_PJ = 5.3                    # [8] Chen ISSCC 2025, 1127 mW per 212.5 Gb/s lane
E_TXRX_OPT_FJ_V1 = 40.0 + 100.4      # [4] Table II: Tx driver + Rx TIA only (v1 value)
E_OPT_LINK_PJ = 1.0                  # v2: full optical link electronics per bit (driver, TIA, CDR/retiming, SerDes interface);
                                     # sub-pJ/b targets (Columbia co-packaged I/O) to 3.3 pJ/b (ring DWDM link analysis); swept 0.5-3
E_TXRX_OPT_FJ = 1000.0 * E_OPT_LINK_PJ
P_COMB_HEATER, P_RING = 0.100, 0.6e-3  # Rizzo arXiv 2109.10297; rings: modulator + drop filter per line
P_OCS_PORT = 108.0 / 136             # Urata Sec. 4.1: 108 W max for 136 ports


def dbm2mw(x): return 10 ** (x / 10)
def mw2dbm(x): return 10 * math.log10(x)


def load_comb():
    lines = {}
    with open(os.path.join(INP, "comb_lines_cleaned.csv")) as f:
        for r in csv.DictReader(f):
            if int(r["index_from_pump"]) == 0:
                continue                                       # the pump is not a data carrier
            lines.setdefault(int(r["state_GHz"]), []).append((float(r["wavelength_nm"]), float(r["power_dBm"])))
    return lines


def load_ocs():
    xs, ws = [], []
    with open(os.path.join(INP, "Urata Digitized Path Loss Spread.csv")) as f:
        for r in csv.reader(f):
            try:
                xs.append(float(r[0])); ws.append(float(r[1]))
            except (ValueError, IndexError):
                pass
    mean = sum(x * w for x, w in zip(xs, ws)) / sum(ws)
    return xs, ws, mean


COMB = load_comb()
OCS_X, OCS_W, OCS_MEAN = load_ocs()


def draw_ocs(rng, n, spread=1.0):
    """n OCS losses from the Urata histogram; spread scales the deviation above the lowest measured loss.
    v2: anchored at the best fiber, so a wider spread only adds loss (v1 scaled around the mean, which also
    made some fibers better than any measured one and let the steered laser fall as the spread grew)."""
    out = []
    lo = min(OCS_X)
    for x in rng.choices(OCS_X, weights=OCS_W, k=n):
        x += rng.uniform(-0.025, 0.025)                      # spread within the ~0.05 dB bin
        out.append(max(lo, lo + spread * (x - lo)))
    return out


def fiber_slots(n_lines, n_fibers):
    """Contiguous blocks: fiber j carries lines [start_j, end_j) of the wavelength-ordered set."""
    base, extra = divmod(n_lines, n_fibers)
    slots = []
    for j in range(n_fibers):
        slots += [j] * (base + (1 if j < extra else 0))
    return slots


def node_laser(state, rng, spread=1.0, n_fibers=F_DEFAULT, l_extra=L_EXTRA, ocs=None):
    sp, nch, rate, nr, ce = STATES[state]
    allp = COMB[sp]
    used = sorted(sorted(allp, key=lambda t: -t[1])[:nch])   # strongest nch lines, in wavelength order
    p = [pw for _, pw in used]
    p0_pump = sum(dbm2mw(pw) for _, pw in allp) / ce         # pump at which Fig. 1b was measured (mW)
    s = S16 + 10 * math.log10(rate / 16)
    l_tx, l_rx = L_TX0 + OIL * (nr - 1), L_RX0 + OIL * (nr - 1)
    il = ocs if ocs is not None else draw_ocs(rng, n_fibers, spread)
    slot_fiber = fiber_slots(nch, n_fibers)
    req = [s + l_tx + l_extra + il[j] + l_rx + M_DESIGN for j in slot_fiber]   # required dBm per slot
    # O: wavelength order -> fibers in order (blind to loss)
    m_o = min(pk - rk for pk, rk in zip(p, req))
    # P: strongest line to the lossiest slot
    m_p = min(pk - rk for pk, rk in zip(sorted(p, reverse=True), sorted(req, reverse=True)))
    lo = p0_pump * 10 ** (-m_o / 10) / WPE / 1000            # W
    lp = p0_pump * 10 ** (-m_p / 10) / WPE / 1000
    return dict(m_o=m_o, m_p=m_p, laser_o=lo, laser_p=lp, p0_pump_mw=p0_pump, nch=nch)


def flat_bound(state):
    sp, nch, rate, nr, ce = STATES[state]
    s = S16 + 10 * math.log10(rate / 16)
    pmin = L_TX0 + L_RX0 + 2 * OIL * (nr - 1) + s + L_EXTRA + OCS_MEAN + M_DESIGN
    return nch * dbm2mw(pmin) / ce / WPE / 1000


def non_laser(design, state, n_fibers=F_DEFAULT):
    sp, nch, rate, nr, ce = STATES[state]
    if design == "E":
        return {"router": P_ROUTER, "serdes": E_SERDES_PJ * NODE_IO_GBPS / 1000}
    return {"router": P_ROUTER, "tx_rx_electronics": E_TXRX_OPT_FJ * NODE_IO_GBPS / 1e6,
            "thermal": P_COMB_HEATER + P_RING * 2 * nch, "ocs": P_OCS_PORT * n_fibers}


def mc(state, n=4000, seed=1, **kw):
    rng = random.Random(seed)
    rs = [node_laser(state, rng, **kw) for _ in range(n)]
    agg = {k: st.mean(r[k] for r in rs) for k in ("m_o", "m_p", "laser_o", "laser_p")}
    agg["save_pct"] = 100 * (1 - agg["laser_p"] / agg["laser_o"])
    agg["gain_db"] = agg["m_p"] - agg["m_o"]
    agg["p0"] = rs[0]["p0_pump_mw"]
    return agg


if __name__ == "__main__":
    print(f"OCS loss (Urata Fig. 9a, weighted): mean {OCS_MEAN:.3f} dB; extra uniform loss {L_EXTRA} dB; "
          f"{F_DEFAULT} fibers/node; margin target {M_DESIGN} dB; WPE {WPE:.0%}\n")

    # 1. main result per comb state
    rows = []
    print(f"{'state':8} {'pump0 mW':>9} {'min margin O':>12} {'min margin P':>12} {'gain dB':>8} "
          f"{'laser O W':>9} {'laser P W':>9} {'saving':>7} {'flat bound W':>12}")
    for state in STATES:
        a = mc(state)
        fb = flat_bound(state)
        rows.append([state, a["p0"], a["m_o"], a["m_p"], a["gain_db"], a["laser_o"], a["laser_p"], a["save_pct"], fb])
        print(f"{state:8} {a['p0']:9.1f} {a['m_o']:12.2f} {a['m_p']:12.2f} {a['gain_db']:8.2f} "
              f"{a['laser_o']:9.3f} {a['laser_p']:9.3f} {a['save_pct']:6.1f}% {fb:12.3f}")
    with open(os.path.join(RES, "power_steering_main.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["state", "pump_at_measurement_mW", "min_margin_O_dB", "min_margin_P_dB", "steering_gain_dB",
                    "laser_O_W_per_node", "laser_P_W_per_node", "laser_saving_pct", "flat_comb_lower_bound_W"])
        for r in rows:
            w.writerow([r[0]] + [f"{v:.4f}" for v in r[1:]])

    # 2. sensitivity: OCS loss spread (scale of Urata deviations) and fibers per node
    print("\nSensitivity: laser saving (%) vs. OCS loss spread (std, dB) and fibers per node, 300 GHz state")
    sweep = []
    spreads = [0, 0.5, 1, 2, 4, 8, 11]
    fibers = [6, 12, 24, 32]
    std0 = math.sqrt(sum(w * (x - OCS_MEAN) ** 2 for x, w in zip(OCS_X, OCS_W)) / sum(OCS_W))
    print("  std dB  " + " ".join(f"F={F:>3}" for F in fibers))
    for sc in spreads:
        line = []
        for F in fibers:
            for state in STATES:
                a = mc(state, n=1500, spread=sc, n_fibers=F)
                sweep.append([state, F, sc * std0, a["gain_db"], a["save_pct"], a["laser_o"], a["laser_p"]])
                if state == "300 GHz":
                    line.append(a["save_pct"])
        print(f"  {sc*std0:6.2f}  " + " ".join(f"{v:5.1f}" for v in line))
    with open(os.path.join(RES, "power_steering_sweep.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["state", "fibers_per_node", "ocs_std_dB", "steering_gain_dB", "laser_saving_pct",
                    "laser_O_W", "laser_P_W"])
        for r in sweep:
            w.writerow([r[0], r[1]] + [f"{v:.4f}" for v in r[2:]])

    # 3. network power per node and laser share, per design (300 GHz state for O and P)
    print("\nPer-node power (W), 300 GHz state, 24 fibers/node:")
    a = mc("300 GHz")
    nl_e, nl_o = non_laser("E", "300 GHz"), non_laser("O", "300 GHz")
    tot = {"E": sum(nl_e.values()), "O": sum(nl_o.values()) + a["laser_o"], "P": sum(nl_o.values()) + a["laser_p"]}
    with open(os.path.join(RES, "power_per_node.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["term", "E_W", "O_W", "P_W", "source"])
        src = {"router": "team repo estimate (10 W/node)", "serdes": "[8] 5.3 pJ/b x 1.024 Tb/s",
               "tx_rx_electronics": "[4] Table II 140.4 fJ/b x 1.024 Tb/s",
               "thermal": "Rizzo: 100 mW comb + 0.6 mW x 2 rings/line", "ocs": "Urata 108 W/136 ports x 24 ports"}
        for k in ["router", "serdes", "tx_rx_electronics", "thermal", "ocs"]:
            e = nl_e.get(k, 0.0); o = nl_o.get(k, 0.0)
            w.writerow([k, f"{e:.3f}", f"{o:.3f}", f"{o:.3f}", src[k]])
            print(f"  {k:18} E {e:7.3f}   O {o:7.3f}   P {o:7.3f}")
        w.writerow(["laser", "0", f"{a['laser_o']:.3f}", f"{a['laser_p']:.3f}", "this script"])
        w.writerow(["total", f"{tot['E']:.3f}", f"{tot['O']:.3f}", f"{tot['P']:.3f}", ""])
    print(f"  {'laser':18} E {0:7.3f}   O {a['laser_o']:7.3f}   P {a['laser_p']:7.3f}")
    print(f"  {'TOTAL':18} E {tot['E']:7.3f}   O {tot['O']:7.3f}   P {tot['P']:7.3f}")
    link_o = a["laser_o"] + nl_o["tx_rx_electronics"] + nl_o["thermal"]
    print(f"  laser share: of optical link power (laser+electronics+thermal) {100*a['laser_o']/link_o:.0f}%, "
          f"of node power {100*a['laser_o']/tot['O']:.1f}%")
    print(f"  P saves {tot['O']-tot['P']:.3f} W/node = {100*(tot['O']-tot['P'])/tot['O']:.2f}% of O's node power, "
          f"{100*(a['laser_o']-a['laser_p'])/link_o:.0f}% of optical link power")
