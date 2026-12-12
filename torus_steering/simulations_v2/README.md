# E6488 simulations: designs E, O and P (first full run, 2026-12-10)

> **v2 (2026-12-12).** A copy of the v1 folder (`../E6488 Simulations`, kept unchanged) with these changes:
> 1. OCS: 12 fibers / ports per node instead of 24 (`power_steering.F_DEFAULT`); O-A uses only fiber splits possible with 12 fibers.
> 2. Optical link electronics: 1 pJ/b for the full link (`power_steering.E_OPT_LINK_PJ`) instead of 0.14 pJ/b (driver + TIA only).
> 3. Report reframed: (A) benefits unique to comb power steering, (B) shared with any fast photonic switch, (C) not from steering.
> 4. Bypass sweep extended to 0.25-5 dB per bypassed node, with a sourced loss-budget table (report Section 8.3, Appendix D).
> 5. New: `power/v2_sensitivity.py` (node power vs. OCS ports and optical link pJ/b).
> 6. New SST model: torus with express (2-hop bypass) links, `sst/torus-express/` (element, config, sweep) -> `results/sst_express_sweep.csv`.
> 7. New checks in `power/bypass.py`: laser for the SST express network (`bp_express.csv`), pump above the measured comb state, ring tuning power (`bp_tuning.csv`).
>
> v2 results: P2 12.2 W/node, P1 21.9 W, E 15.4 W (elong. X halo). Bypass + steering saves 13-86% laser (all-to-all, 0.25-3 dB per bypassed
> node; above 3 dB even the steered design exceeds the measured pump). SST: express links speed up all-to-all by only 2.7% (at 1/3 of the
> bandwidth on express links) and slow FFT (>= 11%) and halos; bypass needs larger rings to pay off in speed. Ring tuning 0.04-1.4 W/node.
> Output PDF: `E6488 Simulation Results v2.pdf`. Run order: `power/rate_steering.py`, `power/nic_phase.py`, `power/bypass.py`,
> `power/v2_sensitivity.py`, then `report/make_report.py`.


Two halves, as in the project plan: SST measures speed (E vs. O), a separate script does the physics and
power (O vs. P, plus the network power of all three).

## Folder

| Path | What |
|---|---|
| `inputs/` | Digitized Cullen [3] Fig. 1b (100/200/300 GHz), Urata Fig. 9a, and `comb_lines_cleaned.csv` |
| `power/clean_comb.py` | Builds `comb_lines_cleaned.csv` (snaps axis drift, fills lines hidden behind other bars) |
| `power/power_steering.py` | Link budget per line and fiber, O vs. P pump/laser, sweeps, per-node power |
| `sst/torus_bw.cc`, `sst/Makefile` | New SST topology `e6488.torus_bw`: 3D torus with a separate bandwidth per dimension |
| `sst/torus.py`, `sst/sweep.sh` | SST config (Ember motif on the 4x4x4 torus) and the fiber-split sweep |
| `results/` | All outputs (CSV) |

The SST files also live in `~/e6488-sim/work/` (`sst-torus/`, `torus-bw/`); the built library is in
`~/e6488-sim/work/sst-lib/`, which the container loads automatically.
To rerun: `docker run --rm --platform linux/amd64 -v "$PWD/work:/work" e6488-sim bash -lc /work/sst-torus/sweep.sh`
from `~/e6488-sim`, and `python3 power/clean_comb.py && python3 power/power_steering.py` here.

## SST model (E vs. O)

- 64 nodes, 4x4x4 torus, one Ember rank per node, dimension-order routing (2 VCs, dateline).
- Each node has 24 equal fiber units. E splits them evenly (4 per direction: `4x4x4`). O lets the OCS
  re-split them per workload (any `n_x x n_y x n_z` with n_x+n_y+n_z = 12); the fibers of one direction
  are bonded into one link. Total node I/O is identical in E and O.
- Why a new topology: Merlin's built-in torus sends all traffic to a given neighbour over one of its
  parallel links (`torus.width`), so extra fibers in a direction do nothing for nearest-neighbour traffic.
  `e6488.torus_bw` labels ports x/y/z/host so the router can set `link_bw:x`, `link_bw:y`, `link_bw:z`.
  Check: a 1 MB ping-pong on X gives 2.19 / 3.90 / 1.17 GB/s for X links of 2.5 / 5 / 1.25 GB/s.
- **Scaled bandwidth.** SST's default endpoint (Firefly NIC) caps a node near 13 GB/s, far below a real
  1 Tb/s node. So the network is run at 2.667 Gb/s per fiber unit (64 Gb/s per node) with message sizes
  chosen so the network, not the endpoint, sets the time (about 80% network-limited). Read the results as
  ratios between designs, not as absolute times for a 1 Tb/s node.
- Communication only: `computetime=0` for Halo3D (compute is identical in every design).
- Workloads: Halo3D cubic (64x64x64 per rank), Halo3D elongated in X (32x128x128) and in Z (128x128x32),
  FFT3D (128^3, 8x8 pencils). 55 splits x 4 workloads = 220 runs (`results/sst_fiber_split_sweep.csv`).

### Results (`results/sst_summary.csv`)

| Workload | E (4x4x4) | O best split | O time | O faster by |
|---|---|---|---|---|
| Halo cubic | 1238 us | 4x4x4 | 1238 us | 0% |
| Halo elongated X | 2183 us | 6x3x3 | 1985 us | 9.1% |
| Halo elongated Z | 2167 us | 3x3x6 | 1971 us | 9.1% |
| FFT3D | 4184 us | 4x4x4 | 4184 us | 0% |

- The best fixed split for E over this mix is the uniform 4x4x4, so "best E" = uniform here.
- Ember's Halo3D exchanges one dimension after another, so the best split follows the square root of the
  traffic per dimension (traffic 4:1:1 -> fibers 2:1:1 = 6x3x3), not the traffic itself (8x2x2 gives no gain).
- O only helps when traffic is uneven across dimensions; for symmetric traffic E and O are the same network.
- **Crossover (reconfiguration time):** O saves 49 us per elongated-halo iteration, so a 10-20 ms OCS
  reconfiguration pays off only if a configuration is held for at least 200-400 iterations.

## Power model (O vs. P, and all three designs)

- Calibrated link budget (see `E6488 Link Budget Calibration`), plus 1 dB uniform extra loss (fan-out and
  connectors; placeholder) and a per-fiber OCS loss drawn from Urata Fig. 9a (mean 0.88 dB, std 0.14 dB).
- The comb lines scale with the pump. The pump at which Fig. 1b was measured is the sum of all line powers
  divided by CE (366 mW at 300 GHz). The pump is then scaled until the worst line has 2 dB margin.
- O: lines go to fibers in wavelength order. P: strongest line to lossiest fiber (optimal for the worst case).
- The strongest N_ch lines are used in both O and P, so the only difference is the assignment.

### Results (`results/power_steering_main.csv`, 24 fibers/node, 4000 Monte Carlo nodes)

| State | Laser O (W/node) | Laser P (W/node) | Steering gain | Laser saving | Flat-comb bound |
|---|---|---|---|---|---|
| 100 GHz | 1.457 | 1.388 | 0.21 dB | 4.7% | 0.390 |
| 200 GHz | 0.871 | 0.819 | 0.26 dB | 5.9% | 0.213 |
| 300 GHz | 1.221 | 1.164 | 0.21 dB | 4.7% | 0.142 |

- Steering only gains from **path-loss differences**. With equal path losses the gain is exactly zero,
  however uneven the comb lines are (the weakest used line is binding wherever it goes).
- With Urata's measured OCS spread (0.14 dB std) the gain is about 0.2 dB, a ~5% laser saving.
- The real (uneven) comb needs 4-9x more laser power than the flat-comb lower bound: the pump must be
  raised until the weakest used line is good enough, while most power sits in lines near the pump.

### Sensitivity: laser saving vs. path-loss spread (`results/power_steering_sweep.csv`, 300 GHz)

| Path-loss std (dB) | 6 fibers | 12 fibers | 24 fibers | 32 fibers |
|---|---|---|---|---|
| 0 | 0% | 0% | 0% | 0% |
| 0.14 (Urata) | 3.4% | 4.1% | 4.8% | 4.9% |
| 0.55 | 13.5% | 16.0% | 18.3% | 19.0% |
| 1.09 | 26.6% | 30.8% | 34.7% | 37.5% |
| 1.50 | 36.5% | 41.6% | 46.5% | 50.6% |

### Per-node power (`results/power_per_node.csv`, 300 GHz state)

| Term | E | O | P | Source |
|---|---|---|---|---|
| Router | 10.000 | 10.000 | 10.000 | team repo estimate |
| SerDes | 5.427 | - | - | [8] 5.3 pJ/b x 1.024 Tb/s |
| Optical TX/RX electronics | - | 0.144 | 0.144 | [4] Table II, 140.4 fJ/b |
| Thermal tuning | - | 0.138 | 0.138 | Rizzo: 100 mW + 0.6 mW x 64 rings |
| OCS | - | 19.059 | 19.059 | Urata 108 W / 136 ports x 24 ports |
| Laser | - | 1.221 | 1.164 | this model |
| **Total** | **15.43** | **30.56** | **30.51** | |

- The laser is 81% of the optical link power but only 4% of O's node power, so P's 4.7% laser saving is
  0.19% of node power. The OCS term dominates.
- **Crossover (OCS power):** O's node power equals E's when the OCS costs <= 163 mW per port (assumed
  794 mW); O's energy per elongated-halo iteration equals E's at <= 227 mW per port.

## Biggest assumptions to revisit

1. OCS power per port (0.79 W, from the maximum power of Palomar) and 24 OCS ports per node.
2. 10 W/node router (team estimate) and the 1 dB fan-out/connector placeholder.
3. Scaled SST bandwidth; communication-only Halo3D; static (per-job) OCS configuration.
4. The pump can be turned down freely (minimum pump that keeps the comb state is unpublished).
5. 16 of the 52 lines at 200 GHz and 71 of the 108 lines at 100 GHz are interpolated (hidden in Fig. 1b).

---

# Run 2: rate + line steering (2026-12-10, evening)

New files: `sst/bw_sweep.sh` (SST grid: per-direction bandwidth 32-384 Gb/s in each of X, Y, Z, 4 workloads,
4000 runs, `results/sst_bw_grid.csv`), `power/rate_steering.py` (model), `results/rs_*.csv` (all outputs),
`results/rs_console.txt` (full printout).

Method: for each workload, keep every bandwidth setting within 2% of the fastest time a 1.024 Tb/s node can
reach. Each design picks the setting that costs it the least power. A comb line works at rate r if its power
(scaled by the pump) covers S(r) + path loss + 2 dB, with S(r) rising 3.01 dB per doubling. Rates:
32/16/8 Gb/s at 300 GHz, 24/16/8 at 200 GHz (8 Gb/s is an assumption).

Designs: E (electrical, SerDes rate per direction), O-A (OCS moves fibers; all lines at full rate; laser
sized for the weakest line = equalized-comb baseline), O-B (OCS; rates adapt, lines fixed to ports),
P1 (OCS + steering of lines and rates), P2 (no OCS; fixed fibers; lines and rates steered by tunable
filters), O0 (optical torus, no OCS, no steering; computed separately).

## Main case: 300 GHz, 32 strongest lines (laser W/node; node W/node)

| Workload | E node | O-A laser/node | O-B laser/node | P1 laser/node | P2 laser/node | O0 node |
|---|---|---|---|---|---|---|
| Halo cubic | 15.43 | 1.21 / 30.55 | 1.21 / 30.55 | 1.16 / 30.50 | 1.00 / 11.28 | 11.28 |
| Halo elong X | 15.43 | 1.21 / 30.55 | 1.21 / 30.55 | 1.16 / 30.50 | 1.00 / 11.28 | 11.28 |
| FFT | 15.43 | 1.21 / 30.55 | 1.21 / 30.55 | 1.16 / 30.50 | 1.00 / 11.28 | 11.28 |

- Rate steering adds nothing here: within 2% every workload needs the full 1.024 Tb/s, so all 32 lines
  must run at 32 Gb/s. The 4% laser saving of P1 is the path-loss steering of run 1.
- Speed: on elongated halo, O-A, O-B, P1 and P2 are all 9.1% faster than E (256/128/128). An earlier
  version reported 7.5% for O-B/P1/P2; that came from a tie-break bug (equal-power settings were not
  resolved toward the faster one), fixed in Run 3. Cubic halo and FFT: no gain.
- P2 (no switch) reaches the same speed as P1 by moving lines instead of fibers, and avoids the switch's
  19 W/node: 11.3 W/node vs. E 15.4 and O 30.6. Its power advantage over E comes from optical links
  (O0 has the same power); its speed advantage over O0 comes from line steering.
- 200 GHz with 42 lines cannot reach 1.024 Tb/s (max 42 x 24 = 1008 Gb/s) and is infeasible at 2%
  for every workload. At 5% it works for cubic halo and FFT; at 10% for all (laser 0.55 W with P1).

## Extra tests: use every line (C)

| Case | Conventional (32 lines @ 32G) | O-B (lines fixed) | P1 | P2 |
|---|---|---|---|---|
| 300 GHz, all 36 lines | 1.21 W | 1.95-5.47 W | **0.84 W (-31%)** | 0.71 W |
| 200 GHz, all 52 lines | (1.21 W at 300 GHz) | 1.30-1.37 W | **0.61 W (-50%)** | 0.51 W |

- With more lines than needed, steering lets the weak lines carry traffic at low rates while the strong
  lines carry the fast links, so the pump drops 31-50% at unchanged speed.
- Without steering (O-B) the extra weak lines make things worse: they land on ports that need them fast.
- The O-A rows in rs_main.csv for these cases force every line (even the -10 dBm one) to full rate and
  are not a meaningful baseline; compare with the conventional 32-line design instead.
- Disallowing 8 Gb/s changes nothing in the main case (no line ever drops to 8G).

## Sensitivity (D)

- D1 OCS power per port (rs_D1): O-A/O-B/P1 match E's node power at <= 0.16 W/port (24 ports/node) or
  <= 0.33 W/port (12 ports); energy per iteration on elongated halo at <= 0.23 / 0.46 W/port.
  Palomar's rating (0.79 W/port) is ~5x too high.
- D2 reconfiguration time (rs_D2): vs. E on elongated halo, 41-49 us saved per iteration, so a
  10 / 20 ms OCS reconfiguration (O-A, O-B, P1) needs >= 200-250 / 400-490 iterations. P2 has no OCS and
  retunes rings thermally in 1-100 us, so it pays back after 0.02-2.5 iterations (and at once in energy).
- D3 path-loss spread (rs_D345): P1 laser saving vs. O-B grows from 4% (Urata, 0.14 dB) to 17%
  (0.55 dB), 31% (1.1 dB) and 43% (1.5 dB).
- D4 receiver slope (rs_D4b, 36-line case): P1 saving vs. the conventional design is 17% / 31% / 45%
  at 1.5 / 3.0 / 4.5 dB per doubling.
- D5 slowdown tolerance (rs_D345): at 5% slower, cubic halo and FFT can drop to 960 Gb/s; then the
  laser falls from 1.21 to 0.53 W with P1 (0.61 W with O-B). Elongated halo needs 10%.

## Caveats specific to run 2
- Line allocation is greedy (strongest line to the lossiest path, then largest line to the direction
  missing the most bandwidth); it is a good heuristic, not a proven optimum.
- P2 assumes tunable ring filters can put any line on any direction's fibers, at both ends.
- O-A's time comes from the 24-fiber sweep; O-B/P use the bandwidth grid (32-Gb/s steps).
- Rings counted for thermal tuning are active lines only; idle tunable rings would add ~0.6 mW each.

Report: `E6488 Simulation Results.pdf` (11 pages, figures + explanations), rebuilt from the CSVs by
`python3 report/make_report.py` (writes `report/report.html`, prints it with headless Chrome).

Line usage (`results/rs_line_usage.csv`): P1/P2 run all 32 lines at 32G in the main case; with all lines,
31x32G + 1x16G + 2x8G (300 GHz, 2 unused) and 39x24G + 3x16G + 5x8G (200 GHz, 5 unused). Both all-line
cases use 8 Gb/s lines, so their savings depend on the 8G assumption.

## Run 3 (2026-12-12): NIC bottleneck and phase-changing traffic
- Tie-break fix in `power/rate_steering.py` (equal power -> faster setting): P1/P2 now match O-A's 9.1% on elongated halos; OCS payback 202/405 iterations at 10/20 ms; P2 0.02-2 iterations.
- `sst/nic_sweep.sh`: full bandwidth grid at NIC = 0.75/0.5/0.25 x link total (11,760 SST runs) -> `results/sst_nic_grid.csv`.
- `power/nic_phase.py` -> `results/np_nic_sweep.csv`, `results/np_phases.csv`, `results/np_console.txt`.
- NIC result: 0.5x changes nothing (halo uses one dimension at a time); 0.25x slows everything 6-20% but the best setting stays full power, so no power saving appears. At equal speed to a fixed optical torus with adaptive rates (O0-R), P2 cuts the laser 9-75%.
- Phase result: alternating X<->Z halo, steering every phase (1 us retune) is 5.2% faster than any single setting (5.6% at NIC 0.25x); X<->FFT 1.4-2.9%. 10 us retunes keep most of the gain.
- Optical bypass (`power/bypass.py` -> `results/bp_bypass.csv`): express lightpaths past intermediate nodes; loss per node passed swept 0.25-2 dB. Steering saves 7-22% of the laser (FFT pencil) and 14-70% (all-to-all); without steering the laser rises to 3.3 W, with steering it stays at 0.97 W.

### v2 update (2026-12-12): far traffic, 2x2 plain/express x no steering/steering (Section 8.5, Figure 18)
- SST: `sst/torus-express/far_sweep.sh` (137 runs, 8x8x8 + 4x4x4), placements in `placement.py`
  (tornado, interleave for Halo3D; opposite, bitcomp for BiPingPong pairs) -> `results/sst_far_sweep.csv`.
  Fragmented jobs (random placement, 3 seeds) -> `results/sst_express_frag_{4,8}.csv`.
- Link-use check (router port statistics, `link_check.sh` + `link_util.py`) -> `results/link_check_{times,use}.csv`.
- Analysis: `power/far_analysis.py` -> `results/far_2x2.csv`, `results/far_express_curves.csv`.
- Result: express + steering 15-90% faster on far traffic (opposite-node pairs 9.7x), never slower on near traffic,
  laser at plain-torus level; a fixed 33% express share slows compact halos up to 40% and needs +45% laser at 1 dB/node.
- Ember TrafficGen needs exactly 2 ranks, so steady random traffic was not simulated. One redundant run
  (opposite pairs, plain torus 256/128/128) was stopped after 38 min; less even splits were already slower.
