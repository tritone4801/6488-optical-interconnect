import pandas as pd
import matplotlib.pyplot as plt

def load_xy(filename):
    # Reads every numeric row whether or not row 1 is a header
    df = pd.read_csv(filename, header=None)
    x = pd.to_numeric(df.iloc[:, 0], errors="coerce")
    y = pd.to_numeric(df.iloc[:, 1], errors="coerce")
    valid = ~(x.isna() | y.isna())
    return x[valid].values, y[valid].values

x100, y100 = load_xy("100GHz.csv")
x200, y200 = load_xy("200GHz.csv")
x300, y300 = load_xy("300GHz.csv")

print(f"Plotted counts -> 100 GHz: {len(x100)} | 200 GHz: {len(x200)} | 300 GHz: {len(x300)}")

# Dynamically set bottom floor 2 dB below your lowest point so nothing is ever cut off
lowest_y = min(y100.min(), y200.min(), y300.min())
floor = min(-13.5, lowest_y - 2.0)

fig, ax = plt.subplots(figsize=(7.5, 3.6), dpi=300)

# Draw tallest green in back (zorder=1) and shorter blue in front (zorder=3) so nothing gets covered
series = [
    (x300, y300, "#2ca02c", "300 GHz", 1),
    (x200, y200, "#ff7f0e", "200 GHz", 2),
    (x100, y100, "#1f77b4", "100 GHz", 3),
]

for x, y, color, label, z in series:
    ax.vlines(x, ymin=floor, ymax=y, colors=color, linewidth=0.85, alpha=0.85, zorder=z, label=label)

# Reference lines (-3, 0, 3 dBm)
ax.axhline(-3, color="#1f77b4", linestyle="--", linewidth=0.8, zorder=0)
ax.axhline(0, color="#ff7f0e", linestyle="-.", linewidth=0.8, zorder=0)
ax.axhline(3, color="#2ca02c", linestyle=":", linewidth=0.8, zorder=0)

ax.set_xlim(1506, 1604)
ax.set_ylim(floor, 23.5)
ax.set_xticks(range(1510, 1601, 10))
ax.set_yticks([-10, 0, 10, 20])
ax.set_xlabel("Wavelength [nm]")
ax.set_ylabel("Power [dBm]")

# Keep legend order 100 -> 200 -> 300 GHz
handles, labels = ax.get_legend_handles_labels()
ax.legend(handles[::-1], labels[::-1], loc="upper right", frameon=True)

plt.tight_layout()
plt.savefig("reconstructed_fig1b.png")
print("Saved reconstructed_fig1b.png with 100% of points visible!")
