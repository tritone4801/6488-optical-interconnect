import cv2
import numpy as np
import pandas as pd
from scipy.signal import find_peaks

# 1. Load image and crop Figure 1b inner frame
img = cv2.imread("figure1_raw.png")
gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
H, W = gray.shape

roi = gray[int(H*0.25):int(H*0.92), int(W*0.04):int(W*0.58)]
non_white = (roi < 240).astype(np.uint8)

horiz_lines = np.where(np.sum(non_white, axis=1) > roi.shape[1] * 0.65)[0]
y_top_border = horiz_lines[0] + int(H*0.25)
y_bot_border = horiz_lines[-1] + int(H*0.25)

vert_lines = np.where(np.sum(non_white, axis=0) > roi.shape[0] * 0.65)[0]
x_left_border = vert_lines[0] + int(W*0.04)
x_right_border = vert_lines[-1] + int(W*0.04)

crop = img[y_top_border+2 : y_bot_border-1, x_left_border+2 : x_right_border-1]
ch, cw, _ = crop.shape

# 2. Exact Y-axis calibration from the +3, 0, -3 dBm horizontal reference lines
b, g, r = cv2.split(crop)
b_i, g_i, r_i = b.astype(int), g.astype(int), r.astype(int)

y_3dbm  = np.argmax(np.sum((g_i - r_i > 20) & (g_i - b_i > 25), axis=1))
y_0dbm  = np.argmax(np.sum((r_i - g_i > 25) & (g_i - b_i > 15), axis=1))
y_m3dbm = np.argmax(np.sum((b_i - r_i > 40) & (b_i > 110), axis=1))

slope, intercept = np.polyfit([y_3dbm, y_0dbm, y_m3dbm], [3.0, 0.0, -3.0], 1)

# 3. Mask out top legend boxes and erase the 3 horizontal reference lines
crop[0:int(ch*0.33), 0:int(cw*0.27)] = 255
crop[0:int(ch*0.33), int(cw*0.75):cw] = 255

ref_rows = set()
for yr in [y_3dbm, y_0dbm, y_m3dbm]:
    ref_rows.update([yr - 1, yr, yr + 1])

# 4. Mutually exclusive RGB masks (zero cross-bleed between Green, Orange, and Blue)
b, g, r = cv2.split(crop)
b_i, g_i, r_i = b.astype(int), g.astype(int), r.astype(int)

masks = {
    "100GHz_blue":   (b_i - r_i > 18) & (b_i > g_i + 5),
    "200GHz_orange": (r_i - g_i > 25) & (g_i - b_i > 10),
    "300GHz_green":  (g_i - r_i > 15) & (g_i - b_i > 18),
}

x_min, x_max = 1510.0, 1600.0

for name, mask in masks.items():
    clean = mask.copy()
    for yr in ref_rows:
        if 0 <= yr < ch:
            clean[yr, :] = False

    col_profile = np.sum(clean, axis=0)
    # Detect each comb line across the ~37 wavelength steps (height=3 catches short blue lines near -10 dBm)
    cols, _ = find_peaks(col_profile, height=3, distance=11)

    peaks = []
    for c in cols:
        # Snap to the exact column in [c-1, c, c+1] with the strongest vertical line core
        window = range(max(0, c-1), min(cw, c+2))
        best_c = max(window, key=lambda col_idx: np.sum(clean[:, col_idx]))
        y_indices = np.where(clean[:, best_c])[0]

        if len(y_indices) >= 3:
            y_top = np.min(y_indices)
            wl = x_min + (best_c / cw) * (x_max - x_min)
            pwr = slope * y_top + intercept
            peaks.append((round(wl, 2), round(pwr, 2)))

    df = pd.DataFrame(peaks, columns=["Wavelength_nm", "Power_dBm"])
    df.to_csv(f"{name}.csv", index=False)
    print(f"{name}: {len(df)} plotted lines | Ch > 5 dBm: {(df['Power_dBm'] > 5).sum()} | Ch > -3 dBm: {(df['Power_dBm'] > -3).sum()}")
