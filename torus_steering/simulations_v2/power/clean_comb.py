"""Clean the digitized comb spectra of Cullen [3] Fig. 1b into one table of comb lines.

Fig. 1b draws the 100 GHz (blue), 200 GHz (red) and 300 GHz (green) bars on top of each other, so a
line is hidden whenever a later-drawn state has a line at the same wavelength:
  200 GHz: every 3rd line (index divisible by 3) is hidden behind a 300 GHz bar.
  100 GHz: every line with index divisible by 2 or 3 is hidden behind a 200 or 300 GHz bar.
Each line is indexed by its frequency offset from the pump (1553.76 nm) in units of the spacing.
Visible points are snapped to the nearest index that can be visible (corrects axis drift of the
digitization); hidden lines are interpolated linearly between their visible neighbours and capped
at the height of the bar that hides them.
Output: inputs/comb_lines_cleaned.csv  state_GHz,index,wavelength_nm,power_dBm,source
"""
import csv, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
INP = os.path.join(HERE, "..", "inputs")
C = 299792458.0
F0 = C / 1553.76e-9


def load(name):
    pts = []
    with open(os.path.join(INP, name)) as f:
        for r in csv.reader(f):
            try:
                pts.append((float(r[0]), float(r[1])))
            except (ValueError, IndexError):
                pass
    return pts


def index_of(lam_nm, sp):
    return (C / (lam_nm * 1e-9) - F0) / (sp * 1e9)


def visible(k, sp):
    if sp == 300 or k == 0:
        return True
    if sp == 200:
        return k % 3 != 0
    return k % 2 != 0 and k % 3 != 0


def snap(x, sp):
    cands = [k for k in range(int(x) - 3, int(x) + 4) if visible(k, sp)]
    return min(cands, key=lambda k: abs(k - x))


states = {}
for sp, fn in ((300, "300 GHz.csv"), (200, "200 GHz.csv"), (100, "100 GHz.csv")):
    d = {}
    for lam, p in load(fn):
        k = snap(index_of(lam, sp), sp)
        if k in d:
            sys.exit(f"{fn}: two points snap to index {k}")
        d[k] = p
    states[sp] = d


def cover(sp, k):
    """Height of the later-drawn bar hiding line k of state sp (None if not hidden)."""
    f = k * sp  # GHz offset
    best = None
    for sp2 in (200, 300):
        if sp2 > sp and f % sp2 == 0 and f // sp2 in states[sp2]:
            h = states[sp2][f // sp2]
            best = h if best is None else max(best, h)
    return best


rows = []
for sp in (100, 200, 300):
    d = states[sp]
    lo, hi = min(d), max(d)
    for k in range(hi, lo - 1, -1):
        lam = C / (F0 + k * sp * 1e9) * 1e9
        if k in d:
            src = "pump (not a data carrier)" if k == 0 else "digitized"
            rows.append((sp, k, lam, d[k], src))
            continue
        a = max(j for j in d if j < k); b = min(j for j in d if j > k)
        p = d[a] + (d[b] - d[a]) * (k - a) / (b - a)
        cap = cover(sp, k)
        src = "interpolated (hidden in Fig. 1b)"
        if cap is not None and p > cap:
            p, src = cap, "interpolated, capped at covering bar"
        rows.append((sp, k, lam, p, src))

out = os.path.join(INP, "comb_lines_cleaned.csv")
with open(out, "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["state_GHz", "index_from_pump", "wavelength_nm", "power_dBm", "source"])
    for sp, k, lam, p, src in rows:
        w.writerow([sp, k, f"{lam:.2f}", f"{p:.2f}", src])

# check against [3] Fig. 1a (#lines above -3 dBm and above +5 dBm; pump excluded)
ref = {300: (25, 36), 200: (17, 48), 100: (None, 73)}
for sp in (100, 200, 300):
    ps = [p for s, k, _, p, _ in rows if s == sp and k != 0]
    n_dig = sum(1 for s, k, _, _, src in rows if s == sp and k != 0 and src == "digitized")
    print(f"{sp} GHz: {len(ps)} lines ({n_dig} digitized), >+5 dBm: {sum(p > 5 for p in ps)} "
          f"(paper {ref[sp][0]}), >-3 dBm: {sum(p > -3 for p in ps)} (paper {ref[sp][1]})")
print("->", out)
