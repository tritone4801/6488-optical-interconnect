# Torus study: electrical vs. OCS vs. optical power/rate steering

64-node 4x4x4 torus, 1.024 Tb/s per node. Compares an electrical PAM4 torus (E), optical designs with an
optical circuit switch (O-A conventional, O-B rates adapt, P1 OCS + line/rate steering) and line/rate
steering without an OCS (P2).

| Path | Contents |
| --- | --- |
| `simulations/E6488 Simulation Results.pdf` | **Main report**: figures and explanations of all results |
| `simulations/README.md` | Run 1 (optical baseline: E vs. O speed, O vs. P path-loss steering) and run 2 (rate + line steering) results and assumptions |
| `simulations/sst/` | Custom SST topology `e6488.torus_bw` (per-dimension bandwidth) and sweep scripts |
| `simulations/power/` | Comb cleaning, link-budget/power model (`power_steering.py`, `rate_steering.py`) |
| `simulations/results/` | All result CSVs (SST sweeps, power, sensitivity sweeps) |
| `simulations/inputs/` | Digitized Cullen comb spectra (100/200/300 GHz) and Urata OCS loss histogram |
| `simulations/report/make_report.py` | Rebuilds the PDF from the CSVs |
| `link_budget_calibration/` | Calibrated link budget (Cullen), write-up PDF, slides and script |
