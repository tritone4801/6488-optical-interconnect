"""Physical-layer calibration against Cullen et al., CLEO 2026, Fig. 2c (p. 2) and Fig. 1a (p. 1).

Model:  margin = P_line_min_available - (L_tx + L_rx) - S(rate)
  L_tx = L_tx0 + oil * (N-1),  L_rx = L_rx0 + oil * (N-1)
  (N = rings per de-interleaved bus, Fig. 2a caption of [3]; each line passes the N-1 *other* rings
   off resonance. Per-ring OIL and the N-1 multiplier are from Wang et al. [4], Table I, p. 1588.)
  S(rate) = S_16G + 10*log10(rate/16)               (constant energy per bit at the receiver)
"""
import math

# (state, channels, Gb/s, N rings/bus, comb line threshold dBm [Fig. 2c], conv. eff. [Fig. 1a])
STATES = [("100 GHz", 64, 16, 16, -3.0, 0.336),
          ("200 GHz", 42, 24, 11,  0.0, 0.481),
          ("300 GHz", 32, 32,  8,  3.0, 0.636)]
# Fig. 2c, reported values, to check against
PAPER = {"100 GHz": (13.73, 3.32, -22.37, 2.32),
         "200 GHz": (13.23, 2.82, -20.61, 4.56),
         "300 GHz": (12.93, 2.52, -19.36, 6.91)}

OIL = 0.10  # dB per off-resonance ring, modulator and filter: [4] Table I ("0.10 dB x15" for N=16)
# Fixed TX loss, [4] Table I with the 1.3 Vpp modulation penalty of [3] (6.45 dB) replacing 7.29 dB @0.8 Vpp:
#   comb-to-fiber 2.20 + edge coupler in 0.92 + de-interleavers 2x0.35 + mod. penalty 6.45
#   + interleavers 2x0.35 + propagation 0.33 + edge coupler out 0.92            = 12.22 dB
L_TX0 = 2.20 + 0.92 + 2 * 0.35 + 6.45 + 2 * 0.35 + 0.33 + 0.92
# Fixed RX loss, [4] Table I: edge coupler in 0.92 + de-interleavers 2x0.35 + filter drop 0.20 = 1.82 dB
L_RX0 = 0.92 + 2 * 0.35 + 0.20
S16 = -22.37               # dBm receiver sensitivity at 16 Gb/s

def dbm_to_mw(x): return 10 ** (x / 10)

print(f"{'state':8} {'L_tx':>6} {'L_rx':>6} {'S':>7} {'Pmin':>6} {'margin':>7} {'paper':>6}")
res = {}
for name, nch, rate, n, pline, eta in STATES:
    ltx, lrx = L_TX0 + OIL * (n - 1), L_RX0 + OIL * (n - 1)
    s = S16 + 10 * math.log10(rate / 16)
    pmin = ltx + lrx + s
    margin = pline - pmin
    res[name] = (ltx + lrx, s, pline, pmin, nch, eta)
    print(f"{name:8} {ltx:6.2f} {lrx:6.2f} {s:7.2f} {pmin:6.2f} {margin:7.2f} {PAPER[name][3]:6.2f}")

# Decompose the 300 vs 100 GHz margin gain
a, b = res["100 GHz"], res["300 GHz"]
print("\n300 vs 100 GHz margin gain decomposition (dB):")
print(f"  stronger comb lines   {b[2]-a[2]:+.2f}")
print(f"  less loss (fewer rings) {a[0]-b[0]:+.2f}")
print(f"  higher RX sensitivity {a[1]-b[1]:+.2f}")
print(f"  total                 {(b[2]-a[2])+(a[0]-b[0])+(a[1]-b[1]):+.2f}  (paper: >4.5)")

# Hand calculation: minimum pump for one >1 Tb/s link (lower bound: ideally flat comb,
# all comb power in the used lines). Pump WPE 35% from [4] p. 1589 (citing its ref [68]);
# conversion efficiency per state from [3] Fig. 1a. The 2 dB design margin is our assumption ([4] uses 0 dB).
WPE, DESIGN_MARGIN_DB = 0.35, 2.0
print(f"\nMinimum pump, one link (flat-comb lower bound; WPE={WPE:.0%}, +{DESIGN_MARGIN_DB} dB design margin):")
for name, (loss, s, pline, pmin, nch, eta) in res.items():
    p_line = dbm_to_mw(pmin + DESIGN_MARGIN_DB)
    p_comb = nch * p_line
    p_pump = p_comb / eta
    p_wall = p_pump / WPE
    gbps = nch * {64: 16, 42: 24, 32: 32}[nch]
    print(f"  {name}: {nch} lines x {p_line:.3f} mW = {p_comb:5.1f} mW comb -> pump {p_pump:6.1f} mW "
          f"-> wall-plug {p_wall:6.0f} mW ({p_wall/gbps:.3f} pJ/bit)")
