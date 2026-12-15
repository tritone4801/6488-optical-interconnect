# ELEN E6488: Optical Power and Rate Steering — v2 Results

> **Current results:** The December 12, 2026 simulation snapshot in [`torus_steering/simulations_v2/`](torus_steering/simulations_v2/). The tables below use the current rate-steering, phase, and far-traffic result CSVs, with **12 OCS ports per node** and **1 pJ/bit optical link electronics** in the v2 power model.

This study combines **SST communication-workload simulations** with a calibrated **comb-laser link-budget model**. The 64-node study compares electrical links, optical circuit switching (OCS), and optical line/rate steering. The 512-node extension compares plain and express tori under compact, fragmented, and far-traffic placements. All comparisons retain a nominal **1.024 Tb/s total link-bandwidth budget per node**.

Reports: [E6488 Main Results v2.pdf](torus_steering/simulations_v2/E6488%20Main%20Results%20v2.pdf) · [E6488 Simulation Results v2.pdf](torus_steering/simulations_v2/E6488%20Simulation%20Results%20v2.pdf).

README updated on December 15, 2026. Numerical sources are linked beside each table. Times are stored SST simulation times; the bandwidth-scaled model supports relative comparisons, rather than calibrated hardware runtimes.

## Main results

### Far traffic: plain and express tori, with and without steering

The **8×8×8 torus (512 nodes)** has two architectural choices and two allocation policies. Plain-torus steering reallocates bandwidth among X/Y/Z. Express links connect opposite nodes on each dimension's ring, bypassing three intermediate nodes; their bandwidth is taken from the ordinary ring links. The fixed-express design reserves **33.33%** of the node budget for express links across every workload. The steered-express design selects the fastest measured express share for each workload, including 0%.

| Workload / placement | Plain / µs | Plain + direction steering / µs | Fixed express / µs | Express + steering / µs | Selected express share | Time reduction vs. plain |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Compact cubic Halo | 1,270.5 | 1,270.5 | 1,710.3 | 1,270.5 | 0.0% | 0.0% |
| Compact X-heavy Halo | 2,217.5 | 2,020.7 | 3,099.2 | 2,217.5 | 0.0% | 0.0% |
| Fragmented cubic Halo | 2,630.1 | 2,630.1 | 2,969.7 | 2,630.1 | 0.0% | 0.0% |
| Fragmented X-heavy Halo | 4,905.1 | 4,905.1 | 5,777.4 | 4,905.1 | 0.0% | 0.0% |
| Fragmented FFT | 3,225.5 | 3,225.5 | 3,370.5 | 3,225.5 | 0.0% | 0.0% |
| Interleaved Halo (3–4-hop neighbors) | 2,865.8 | 2,865.8 | 1,754.5 | 1,685.9 | 50.0% | 41.2% |
| Tornado Halo (3-hop neighbors) | 2,172.5 | 2,172.5 | 1,854.7 | 1,854.7 | 33.3% | 14.6% |
| Opposite-node pairs | 6,142.8 | 6,142.8 | 1,323.7 | 636.5 | 80.0% | 89.6% |
| Bit-complement pairs | 2,260.2 | 2,260.2 | 1,326.7 | 1,326.7 | 33.3% | 41.3% |

Evidence: [far_2x2.csv](torus_steering/simulations_v2/results/far_2x2.csv), [far_express_curves.csv](torus_steering/simulations_v2/results/far_express_curves.csv), and the underlying [sst_far_sweep.csv](torus_steering/simulations_v2/results/sst_far_sweep.csv), [sst_express_sweep_8.csv](torus_steering/simulations_v2/results/sst_express_sweep_8.csv), and [sst_express_frag_8.csv](torus_steering/simulations_v2/results/sst_express_frag_8.csv).

- Express steering reduces far-traffic runtime by **14.6–89.6%** relative to the uniform plain torus. Opposite-node pairs complete in **636.5 µs**, a **9.65× speedup** over 6,142.8 µs.
- A fixed express share increases compact X-heavy Halo runtime by **39.8%**. Selecting 0% express recovers the uniform plain-torus time for compact and fragmented workloads in this sweep.
- Direction steering remains useful for compact X-heavy Halo: **2,020.7 µs** is faster than the selected express configuration's **2,217.5 µs**. Express-share selection and direction-allocation search are separate experiments.
- The percentages above are **time reductions**, calculated as `100 × (1 − T / T_plain)`. The chosen shares are offline selections from simulated settings; these far-traffic times exclude online selection and reconfiguration overhead.

### Laser power at the same express share

At **1 dB loss per bypassed node**, assigning stronger comb lines to lossier paths reduces the required laser power. Each row holds the express share fixed, so the comparison isolates line assignment within the optical model.

| Far-traffic workload | Selected express share | Laser without line steering / W per node | Laser with line steering / W per node | Laser saving at the same share |
| --- | ---: | ---: | ---: | ---: |
| Interleaved Halo (3–4-hop neighbors) | 50.0% | 1.590 | 0.954 | 40.00% |
| Tornado Halo (3-hop neighbors) | 33.3% | 1.443 | 0.951 | 34.10% |
| Opposite-node pairs | 80.0% | 1.871 | 0.963 | 48.53% |
| Bit-complement pairs | 33.3% | 1.443 | 0.951 | 34.10% |

Evidence: [far_2x2.csv](torus_steering/simulations_v2/results/far_2x2.csv) and [`far_analysis.py`](torus_steering/simulations_v2/power/far_analysis.py). For reference, the uniform plain torus requires **0.996 W/node**, while fixed 33.33% express without line steering requires **1.443 W/node** under this loss assumption. The far-traffic laser model also includes a residual path-loss spread drawn from the centered OCS-loss histogram; these values are a separate optical estimate from the runtime simulations.

### Electrical, OCS, and line/rate-steering comparison

The **4×4×4 torus (64 nodes)** uses the 300 GHz comb's 32 strongest lines. The representative workload is X-heavy Halo. One recorded Halo run contains four communication iterations. Positive reductions indicate an improvement; negative energy reductions indicate increased modeled energy.

| Candidate | Workload time / µs | Time reduction vs. E | Laser / W per node | Network power / W per node | Modeled energy reduction vs. E |
| --- | ---: | ---: | ---: | ---: | ---: |
| E — Electrical fixed torus | 2,182.5 | 0.00% | 0.00000 | 15.427 | 0.00% |
| O-A — Conventional OCS | 2,083.2 | 4.55% | 1.21620 | 21.908 | -35.55% |
| O-B — OCS with adaptive rates | 1,985.0 | 9.05% | 1.21620 | 21.908 | -29.16% |
| P1 — OCS + line/rate steering | 1,985.0 | 9.05% | 1.17060 | 21.862 | -28.89% |
| P2 — Line/rate steering without OCS | 1,985.0 | 9.05% | 0.99625 | 12.159 | 28.32% |

Evidence: [rs_main.csv](torus_steering/simulations_v2/results/rs_main.csv) (`300GHz_32lines`, `halo_elongX`). Relative energy is computed from `P_network × T` at the same workload and node count; the common SST time scale cancels in the ratio. Network power includes the modeled router and interconnect components.

- P2 reduces runtime by **9.05%**, network power by **21.18%**, and modeled network energy by **28.32%** relative to E.
- P1 reduces laser power by **3.75%** relative to O-B at the same runtime, while reducing total modeled network power by only **0.21%**. The 12-port OCS contributes **9.529 W/node**.
- P2's lower network power combines optical-link efficiency and the removal of OCS power. The line-assignment contribution is measured separately by comparisons such as P1 versus O-B and the same-share laser table above.

## Performance by workload

All rows use the same 64-node, 32-line main case. Halo times cover four iterations; FFT times cover two iterations. For **O-B/P1/P2**, the bandwidth search permits settings within **2% of the common reference time** and chooses minimum modeled power, with faster time breaking equal-power ties. O-A uses its fastest permitted whole-fiber split; E applies its timing tolerance to its own fixed-direction reference.

| Workload | E / µs | O-A / µs | O-B / µs | P1 / µs | P2 / µs | P2 time reduction vs. E |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Cubic Halo | 1,238.4 | 1,238.4 | 1,245.1 | 1,245.1 | 1,245.1 | -0.54% |
| X-heavy Halo | 2,182.5 | 2,083.2 | 1,985.0 | 1,985.0 | 1,985.0 | 9.05% |
| Z-heavy Halo | 2,166.8 | 2,069.2 | 1,970.8 | 1,970.8 | 1,970.8 | 9.05% |
| FFT3D | 4,183.7 | 4,183.7 | 4,232.7 | 4,232.7 | 4,232.7 | -1.17% |

Source: [rs_main.csv](torus_steering/simulations_v2/results/rs_main.csv). P2's small cubic-Halo and FFT regressions remain visible in the table. The current 12-port conventional OCS design, O-A, achieves **4.55%** time reduction on X-heavy Halo; the finer line/rate allocation of O-B, P1, and P2 achieves **9.05%**.

## Performance across changing phases

These 64-node experiments alternate between two workloads. Each phase contains four motif runs, and P2-fast pays for two ring retunes per cycle while holding the pump at the level required by the more demanding phase. O0-R is a fixed optical torus with adaptive line rates and no line steering.

| Alternating phases and injection limit | Best reported fixed cycle / µs | Fixed P2 cycle / µs | P2, 1 µs retune / µs | P2, 10 µs retune / µs | 1 µs retune: reduction vs. best reported fixed |
| --- | ---: | ---: | ---: | ---: | ---: |
| X-heavy ↔ Z-heavy Halo; NIC = link budget | 16,873 (O-B) | 16,873 | 15,993 | 16,281 | 5.22% |
| X-heavy Halo ↔ FFT; NIC = link budget | 25,464 (E) | 25,853 | 25,116 | 25,404 | 1.37% |
| X-heavy ↔ Z-heavy Halo; NIC = 0.25 × link budget | 19,466 (O-B) | 19,466 | 18,377 | 18,665 | 5.59% |
| X-heavy Halo ↔ FFT; NIC = 0.25 × link budget | 28,275 (O-B) | 28,275 | 27,708 | 27,996 | 2.01% |

Source: [np_phases.csv](torus_steering/simulations_v2/results/np_phases.csv); construction and time scaling: [`nic_phase.py`](torus_steering/simulations_v2/power/nic_phase.py). The fixed comparator is the fastest of the reported design configurations. Retune assumptions are physical **1 or 10 µs**; the script multiplies them by 16 before adding them to the stored SST-scale cycle times. For X-heavy Halo ↔ FFT with the unconstrained NIC, the best reported fixed comparator is E: the 1 µs-retune gain is **1.37%** against E, or **2.85%** against fixed P2.

## Optimization strategies

| Candidate | Strategy | Role in the comparison |
| --- | --- | --- |
| **E — Electrical fixed torus** | Uniform physical link allocation; electrical SerDes rates adapt within each direction's fixed capacity | Electrical reference, with a 5.3 pJ/bit SerDes model |
| **O-A — Conventional OCS** | Reassign whole fibers among dimensions; operate every selected line at full rate; size the pump for the weakest required line | Conventional optical reference with allocations realizable using 12 ports per node |
| **O-B — OCS with adaptive rates** | Adapt line rates while retaining wavelength-to-port assignment | Controls for rate adaptation without line steering |
| **P1 — OCS + line/rate steering** | Assign strong lines to lossier paths and choose rates to meet directional bandwidth demand | Measures the extra benefit of line assignment with the OCS retained |
| **P2 — Line/rate steering without OCS** | Use tunable filters to assign lines and rates among directions over fixed fibers | Removes OCS power and loss; also supports per-phase allocation in the P2-fast experiment |

The far-traffic comparison adds express paths to the optical torus and evaluates their bandwidth share separately. Source implementations: [`rate_steering.py`](torus_steering/simulations_v2/power/rate_steering.py), [`nic_phase.py`](torus_steering/simulations_v2/power/nic_phase.py), and [`far_analysis.py`](torus_steering/simulations_v2/power/far_analysis.py).

## Power and rate sensitivity

### Using additional comb lines at mixed rates

The X-heavy Halo workload retains the same simulated time while additional lines allow weaker carriers to run at lower rates. The two saving columns use explicit baselines: conventional 32-line O-A for P1, and 32-line P2 for P2.

| Comb configuration | P1/P2 workload time / µs | P1 laser / W per node | P2 laser / W per node | P1 laser saving vs. conventional 32-line O-A | P2 laser saving vs. 32-line P2 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 300 GHz / 32 lines | 1,985.0 | 1.17060 | 0.99625 | 3.75% | 0.00% |
| 300 GHz / all 36 lines | 1,985.0 | 0.83929 | 0.70692 | 30.99% | 29.04% |
| 200 GHz / all 52 lines | 1,985.0 | 0.60731 | 0.50636 | 50.06% | 49.17% |

Source: [rs_main.csv](torus_steering/simulations_v2/results/rs_main.csv). In the main 32-line case, all 32 lines run at 32 Gb/s. The 36- and 52-line extensions depend on the assumed **8 Gb/s** mode. The all-line O-A cases force even the weakest lines to full rate and are not used as the conventional baseline for these savings.

### Laser saving versus path-loss spread

Both designs retain the same OCS, X-heavy Halo workload, and **1,985.0 µs** runtime. The v2 sweep anchors the loss distribution at the best measured path, so increasing its spread adds loss rather than creating artificially better paths.

| Path-loss standard deviation / dB | O-B laser / W per node | P1 laser / W per node | Laser saving vs. O-B |
| ---: | ---: | ---: | ---: |
| 0.000 | 1.1346 | 1.1346 | 0.00% |
| 0.136 | 1.2096 | 1.1695 | 3.32% |
| 0.545 | 1.4718 | 1.2814 | 12.94% |
| 1.090 | 1.9367 | 1.4494 | 25.16% |
| 1.499 | 2.4478 | 1.5913 | 34.99% |

Source: [rs_D345_sweeps.csv](torus_steering/simulations_v2/results/rs_D345_sweeps.csv) (`D3_path_loss_std_dB`). These are the sweep's own Monte Carlo results; the main-case table uses a separate sample. With identical path losses, line reassignment alone yields **zero** laser saving.

## Baseline and shared simulation settings

| Item | Effective setting |
| --- | --- |
| Main comparison | 64 nodes; 4×4×4 torus; one Ember rank per node |
| Far-traffic extension | 512 nodes; 8×8×8 torus; compact, fragmented, interleaved, tornado, opposite-node, and bit-complement placements |
| Nominal node bandwidth | 1.024 Tb/s total across outgoing link directions; ordinary torus budget `2 × (B_x + B_y + B_z)`; express bandwidth consumes part of the same budget |
| SST time scale | Sweep bandwidths are 1/16 of nominal; stored runtimes are used for relative performance comparisons |
| Main workloads | Halo3D: cubic 64×64×64, X-heavy 32×128×128, Z-heavy 128×128×32 per rank; FFT3D: 128³, 8×8 pencils |
| Workload timing | Communication only; Halo compute time is zero; four Halo or two FFT iterations per recorded main run |
| Main allocation objective | O-B/P1/P2 minimize modeled network power within 2% of the common timing reference; O-A selects its fastest whole-fiber split; E uses its own fixed-direction reference; line/rate assignment uses a heuristic |
| Routing and buffers | Dimension-order torus routing with dateline handling; 8 B flits; 64 kB input/output buffers; 20 ns link and router input/output latency settings |
| Main optical sampling | 100 OCS-loss draws in the rate-steering evaluation; 400 draws in the far-traffic laser calculation |
| Phase reconfiguration | 1 or 10 µs ring retuning; two retunes per cycle; pump held fixed across phases |

Sources: [`rate_steering.py`](torus_steering/simulations_v2/power/rate_steering.py), [`sst/torus.py`](torus_steering/simulations_v2/sst/torus.py), [`sst/torus-express/torus_express.py`](torus_steering/simulations_v2/sst/torus-express/torus_express.py), and [`nic_phase.py`](torus_steering/simulations_v2/power/nic_phase.py).

## Network and optical parameters

| Item | Effective setting |
| --- | --- |
| Main comb | 300 GHz spacing; 32 strongest data lines; 32/16/8 Gb/s allowed rates; pump excluded as a data carrier |
| Extended comb cases | All 36 lines at 300 GHz, or all 52 lines at 200 GHz; the latter allows 24/16/8 Gb/s |
| OCS resources | 12 fibers/ports per node for O-A/O-B/P1; P2 uses fixed fibers and tunable line assignment |
| Electrical SerDes | 5.3 pJ/bit; 5.427 W/node at the full nominal bandwidth |
| Optical link electronics | 1.0 pJ/bit for the full link; 1.024 W/node at the full nominal bandwidth |
| Router | 10 W/node engineering estimate |
| OCS power | 108 W / 136 ports = 0.7941 W/port; 9.529 W/node at 12 ports |
| Nominal tuning | 100 mW comb heater + 0.6 mW per ring, with two rings per active line; 0.1384 W/node for 32 active lines |
| Pump model | 35% wall-plug efficiency; 63.6% comb conversion efficiency for the 300 GHz state; line powers scale together with the pump |
| Receiver model | `S(r) = −22.37 + 3.01 × log2(r / 16)` dBm, with `r` in Gb/s; 2 dB design margin |
| Fixed loss terms | 12.22 dB TX and 1.82 dB RX calibration terms; 0.10 dB per additional ring on each bus; 1 dB extra uniform loss |
| Loss variation | Digitized Urata OCS histogram; the v2 spread sweep is anchored at the lowest measured loss |
| Express paths | Opposite-node lightpaths; three bypassed nodes on each 8-node ring; the headline laser table assumes 1 dB per bypassed node |
| Extra steering tuning | Separately estimated at 0.042–1.352 W/node depending on tuning range; not fully included in the main power totals |

Sources: [`power_steering.py`](torus_steering/simulations_v2/power/power_steering.py), [`comb_lines_cleaned.csv`](torus_steering/simulations_v2/inputs/comb_lines_cleaned.csv), [`Urata Digitized Path Loss Spread.csv`](torus_steering/simulations_v2/inputs/Urata%20Digitized%20Path%20Loss%20Spread.csv), [bp_tuning.csv](torus_steering/simulations_v2/results/bp_tuning.csv), and the [link-budget calibration package](torus_steering/link_budget_calibration/).

## Interpretation and limitations

- **Scope and calibration.** Runtime and optical power come from separate simulation/model stages. The results describe communication motifs and architectural estimates. Absolute hardware runtime and end-to-end training energy have not been calibrated.
- **Source consistency.** Current main-case figures come from `rs_main.csv`. Inherited early-run tables elsewhere in the archive use different fiber counts or optical-electronics assumptions; the linked CSV and parameter source beside each table define its comparison.
- **Express selection.** The measured zero-express option provides the uniform-plain fallback in the reported search. This does not establish optimality across all direction splits or include online control costs. The optical model rounds express line counts while SST allocates bandwidth continuously.
- **Photonic implementation.** Arbitrary line-to-path assignment at both endpoints, proportional pump scaling with a fixed comb spectrum, and the assumed low-rate receiver mode require further validation. Higher bypass loss can exceed the measured comb-state pump; the reported laser savings are conditional on the stated loss.
- **Power attribution.** OCS removal and the assumed electrical/optical energy per bit account for much of P2's system-level advantage. Additional ring tuning and implementation overhead can change the net gain.

## Reproduction and verification

The committed CSVs support re-analysis without starting SST. From the repository root:

```bash
cd torus_steering/simulations_v2

# Recompute optical allocation, power, and sensitivity from the stored SST grids.
python3 power/rate_steering.py
python3 power/nic_phase.py
python3 power/bypass.py
python3 power/v2_sensitivity.py

# Reconstruct the far-traffic 2×2 comparison from the stored SST sweeps.
python3 power/far_analysis.py
```

These Python analyses use the standard library and the committed `inputs/` and `results/` files. They write analysis CSVs in `results/`. Report generation is provided by [`report/make_report.py`](torus_steering/simulations_v2/report/make_report.py); its PDF export currently uses a hard-coded macOS Chrome path, which must be adapted for another environment.

Full simulation reproduction requires **SST core and elements, Ember, Merlin, and the custom torus topology libraries**. The archived [main SST scripts](torus_steering/simulations_v2/sst/) and [express sweep scripts](torus_steering/simulations_v2/sst/torus-express/) retain the original `/work/` layout; build and output paths must be configured for the local checkout. In particular, the express Makefile's relative `torus-bw` source path needs to match that layout.

For this README refresh, displayed values, percentage denominators, model settings, and repository links were checked against the committed v2 sources. **No new SST or hardware run was performed.**

## Directory layout

| Path | Contents |
| --- | --- |
| [`torus_steering/simulations_v2/`](torus_steering/simulations_v2/) | Current v2 simulation package and the two PDF reports |
| [`torus_steering/simulations_v2/results/`](torus_steering/simulations_v2/results/) | Main design comparisons, phase/NIC sweeps, far-traffic 2×2 tables, optical-power sensitivity, and underlying SST grids |
| [`torus_steering/simulations_v2/power/`](torus_steering/simulations_v2/power/) | Comb processing, optical link-budget calculations, line/rate allocation, and result aggregation |
| [`torus_steering/simulations_v2/inputs/`](torus_steering/simulations_v2/inputs/) | Digitized comb spectra, cleaned comb lines, and the OCS path-loss histogram |
| [`torus_steering/simulations_v2/sst/`](torus_steering/simulations_v2/sst/) | Per-dimension torus model, configurations, and bandwidth/NIC sweeps |
| [`torus_steering/simulations_v2/sst/torus-express/`](torus_steering/simulations_v2/sst/torus-express/) | Express topology, placement definitions, far-traffic sweeps, and link-use checks |
| [`torus_steering/simulations_v2/report/`](torus_steering/simulations_v2/report/) | Figure and PDF report generator |
| [`torus_steering/link_budget_calibration/`](torus_steering/link_budget_calibration/) | Link-budget calibration PDF, slides, inputs, and scripts |
