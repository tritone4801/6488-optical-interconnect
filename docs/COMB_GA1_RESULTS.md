# Comb lasers and power steering for a complete training update

[Repository overview](../README.md) · [18 independent simulations](../data/analysis/comb_ga1/runs.csv) · [Ten intervals per simulation](../data/analysis/comb_ga1/phases.csv) · [Optical controls](../data/analysis/comb_ga1/optics.csv) · [Pump sweep](../data/analysis/comb_ga1/energy_grid.csv)

**Keep five lanes per X direction when the pump supports full rate.** Moving 160 terminals within Y and Z shortened the update from 65.646771 to 58.740409 ms relative to uniform wiring at the same modeled power. The 944 Gb/s version tied that result. Giving one X lane per direction to Y/Z helped at 768 and 576 Gb/s. At full rate it cost 2.110068 ms.

## All 18 complete updates

Each row is one independent, deterministic ASTRA-SIM update. All rows use a 300 GHz comb, six lines split before modulation, 18 direct lines and a static power-aware wavelength assignment. Network power and energy are conditional model outputs. Times include the optimizer and network drain. Throughput counts 32,768 tokens per update.

The table gives **lanes × Gb/s per lane** and the raw transmit bandwidth per node. X lane counts apply to **each** of the two X directions. The reference for **Δ time** is the full-rate five-X-lane design with traffic-aware Y/Z allocation (58.740409 ms). A negative number means faster completion. The rightmost column links each row to its run identifier in the CSV files.

| Static allocation | Lane mix | Gb/s | Ready ms | Tokens/s | W | J/update | Δ time | Run |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Uniform five-lane torus | 30×32 | 960 | 65.646771 | 499,156 | 986.182 | 64.7396 | +11.76% | A01 |
| Traffic-aware Y/Z, five X lanes | 30×32 | 960 | 58.740409 | 557,844 | 986.182 | 57.9287 | 0.00% | B01 |
| Partial Y/Z redistribution, five X lanes | 30×32 | 960 | 62.384047 | 525,262 | 986.182 | 61.5220 | +6.20% | C01 |
| Full Y/Z redistribution, four X lanes | 30×32 | 960 | 60.850477 | 538,500 | 986.182 | 60.0096 | +3.59% | C02 |
| Partial Y/Z redistribution, four X lanes | 30×32 | 960 | 63.337333 | 517,357 | 986.182 | 62.4621 | +7.83% | C03 |
| Uniform Y/Z base, four X lanes | 30×32 | 960 | 64.269203 | 509,855 | 986.182 | 63.3811 | +9.41% | C04 |
| Traffic-aware Y/Z, five X lanes | 29×32 + 1×16 | 944 | 58.740409 | 557,844 | 986.182 | 57.9287 | 0.00% | D01 |
| Full Y/Z redistribution, four X lanes | 29×32 + 1×16 | 944 | 60.850477 | 538,500 | 986.182 | 60.0096 | +3.59% | E01 |
| Traffic-aware Y/Z, five X lanes | 24×32 + 6×24 | 912 | 60.944402 | 537,670 | 985.376 | 60.0532 | +3.75% | D02 |
| Full Y/Z redistribution, four X lanes | 24×32 + 6×24 | 912 | 64.662249 | 506,756 | 986.182 | 63.7687 | +10.08% | E02 |
| Traffic-aware Y/Z, five X lanes | 27×32 + 3×16 | 912 | 61.184701 | 535,559 | 986.182 | 60.3392 | +4.16% | D03 |
| Full Y/Z redistribution, four X lanes | 27×32 + 3×16 | 912 | 65.655075 | 499,093 | 986.182 | 64.7478 | +11.77% | E03 |
| Traffic-aware Y/Z, five X lanes | 28×32 + 2×8 | 912 | 61.698860 | 531,096 | 986.182 | 60.8463 | +5.04% | D04 |
| Full Y/Z redistribution, four X lanes | 28×32 + 2×8 | 912 | 63.940662 | 512,475 | 986.182 | 63.0571 | +8.85% | E04 |
| Traffic-aware Y/Z, five X lanes | 6×32 + 24×24 | 768 | 70.326363 | 465,942 | 982.397 | 69.0884 | +19.72% | D05 |
| Full Y/Z redistribution, four X lanes | 6×32 + 24×24 | 768 | 69.460093 | 471,753 | 982.397 | 68.2374 | +18.25% | E05 |
| Traffic-aware Y/Z, five X lanes | 6×32 + 24×16 | 576 | 93.894808 | 348,986 | 978.611 | 91.8865 | +59.85% | D06 |
| Full Y/Z redistribution, four X lanes | 6×32 + 24×16 | 576 | 90.893637 | 360,509 | 978.611 | 88.9495 | +54.74% | E06 |

**Reading the ties.** At 944 Gb/s each node slowed one unused Y/Z lane from 32 to 16 Gb/s. All 64 slowed terminals per map remained installed and ready. None saw a transmit or receive reservation. Each 944 Gb/s run has the same event trace and terminal evidence hashes as its own 960 Gb/s counterpart. The two 576 Gb/s runs also tie for minimum network power at 978.611 W. The four-X-lane version finishes sooner and uses 88.9495 J, still 53.55% above the best full-rate result.

## How the static maps differ

Every node has 30 terminals and six torus neighbors. Counts in columns 2 through 7 are the numbers of directed ports with that many lanes. Each row covers 384 ports and 1,920 local terminals. Moves count reassigned local terminals relative to uniform wiring. The topology and lane assignment stay fixed during the update.

| How lanes move relative to uniform allocation | Moves | 2 | 3 | 4 | 5 | 6 | 7 | Map |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Uniform torus, five lanes per direction | 0 | 0 | 0 | 0 | 384 | 0 | 0 | B0 |
| Redistribute Y/Z lanes by traffic, keep five lanes per X direction | 160 | 32 | 0 | 64 | 128 | 160 | 0 | S0 |
| Keep 128 of the 160 Y/Z moves, keep five lanes per X direction | 128 | 0 | 32 | 64 | 160 | 128 | 0 | J08 |
| Keep all 160 Y/Z moves and give one lane from each X direction to Y/Z | 288 | 32 | 0 | 192 | 0 | 32 | 128 | J16 |
| Keep 128 Y/Z moves and give one lane from each X direction to Y/Z | 256 | 0 | 32 | 192 | 32 | 0 | 128 | J21 |
| Start with uniform Y/Z and give one lane from each X direction to Y/Z | 128 | 0 | 0 | 128 | 128 | 128 | 0 | J31 |

The original Y/Z allocation transfers capacity from lightly used directions to links carrying context-parallel traffic, weight synchronization or both. The partial version restores 32 of those terminals to their uniform positions. In all designs that give up an X lane, the 128 transferred terminals supply 48 Y and 80 Z lanes. The mixed-rate pairs use the full 160 Y/Z moves throughout.

Uniform wiring uses partial primary grants (`legacy_partial`). All other maps use full primary grants (`full_bundle`) and permit auxiliary service. The uniform-to-optimized difference includes the arbitration change. Within each mixed-rate pair the arbitration policy stays fixed.

## When does transferring X capacity help?

The next table reports **four X lanes minus five X lanes** with the same per-node lane mix. Both designs retain the full Y/Z redistribution. Negative times are savings from the extra transfer.

| Gb/s per node | Lane mix | Start through loss Δms | After loss Δms | Total Δms | Total Δtime |
| ---: | --- | ---: | ---: | ---: | ---: |
| 960 | 30×32 | +1.176588 | +0.933480 | +2.110068 | +3.59% |
| 944 | 29×32 + 1×16 | +1.176588 | +0.933480 | +2.110068 | +3.59% |
| 912 | 24×32 + 6×24 | +1.596846 | +2.121001 | +3.717847 | +6.10% |
| 912 | 27×32 + 3×16 | +1.806284 | +2.664090 | +4.470374 | +7.31% |
| 912 | 28×32 + 2×8 | +1.697569 | +0.544233 | +2.241802 | +3.63% |
| 768 | 6×32 + 24×24 | +1.383538 | -2.249808 | -0.866270 | -1.23% |
| 576 | 6×32 + 24×16 | +1.653645 | -4.654816 | -3.001171 | -3.20% |

All tensor-parallel application bytes travel on X. Context-parallel and weight traffic use Y and Z. At full rate, the transfer lowers X capacity from 160 to 128 Gb/s per direction. The mean time per rank summed over forward AllGather and ReduceScatter operations rises from 5.269 to 6.552 ms. These operations can overlap, so this sum is a diagnostic. The directly observed time from start to loss grows by 1.176588 ms, accounting for 55.76% of the full-update regression.

At 768 and 576 Gb/s, the post-loss savings outweigh the early penalty. At 912 Gb/s the five-X-lane design favors six 24 Gb/s lanes, while the four-X-lane design favors two 8 Gb/s lanes. Placement also varies. For six 24 Gb/s lanes the search ranks groups by their most heavily loaded endpoint. The three 16 Gb/s and two 8 Gb/s cases use aggregate demand. Low-demand groups slow first. Every direction keeps its control lane at 32 Gb/s. The 768 and 576 Gb/s cases slow all 24 non-control lanes per node. Only the selected X-transfer map was tested at mixed rates.

### Full-rate timing by phase

Values are milliseconds between each run's own event boundaries. The last column subtracts the Y/Z-only run from the Y/Z plus X-transfer run. The boundaries follow [the original phase definitions](RESULTS.md#exact-event-definitions).

| Semantic interval | Uniform | Y/Z only | Y/Z + X transfer | Transfer Δms |
| --- | ---: | ---: | ---: | ---: |
| 1. Forward pass to final attention start (start → W0) | 6.445379 | 6.046461 | 6.679094 | +0.632633 |
| 2. Final forward layer through loss (W0 → loss) | 2.585426 | 2.570114 | 3.114069 | +0.543955 |
| 3. Backward work and first gradient bucket (loss → J0) | 14.792136 | 13.458470 | 13.459174 | +0.000704 |
| 4. First bucket tail (J0 → C1) | 2.111182 | 1.632506 | 1.494692 | -0.137814 |
| 5. Remaining upper-layer attention gradients (C1 → W1) | 4.376454 | 3.678903 | 3.467234 | -0.211669 |
| 6. Backward work and second gradient bucket (W1 → J1) | 16.979934 | 14.963339 | 15.375231 | +0.411892 |
| 7. Second bucket tail (J1 → C2) | 2.695672 | 2.144023 | 2.336820 | +0.192797 |
| 8. Remaining lower-layer attention gradients (C2 → W2) | 4.318723 | 3.752886 | 3.653927 | -0.098959 |
| 9. Last gradient bucket to completion (W2 → Cend) | 10.275458 | 9.427519 | 10.203413 | +0.775894 |
| 10. Optimizer and final drain (Cend → T_ready) | 1.066407 | 1.066188 | 1.066823 | +0.000635 |
| **Complete readiness** | 65.646771 | 58.740409 | 60.850477 | +2.110068 |

Intervals 4 and 7 contribute only +0.054983 ms together. The other intervals contribute +2.055085 ms. The first two intervals and the last gradient bucket therefore deserve attention when choosing how much X bandwidth to move.

## Optical controls

The five comparisons below use the same 58.740409 ms full-rate Y/Z-only service. Only the last row uses the original native power ledger. The other four recompute power at that timing under an unchanged-service assumption. Laser DC and network power cover all 64 nodes.

| Optical strategy on the full-rate, five-X-lane map | Pump mW/node | Laser DC (W) | Network W | J/update | Label |
| --- | ---: | ---: | ---: | ---: | --- |
| 30 direct lines in wavelength order | 164.8165 | 30.1379 | 1001.1779 | 58.8096 | DirectFixed |
| 30 direct lines ranked by required power, then traffic | 164.8165 | 30.1379 | 1001.1779 | 58.8096 | Dopt |
| Split six weaker lines before modulation | 166.0457 | 30.3626 | 1001.4026 | 58.8228 | PS6weak |
| Split the six strongest lines with a fixed mapping | 82.8063 | 15.1417 | 986.1817 | 57.9287 | PS6 |
| Rank six split groups and 18 direct groups by power demand, then traffic | 82.8063 | 15.1417 | 986.1817 | 57.9287 | PS6opt |

At equal rates and path losses, a wavelength permutation leaves the limiting optical requirement unchanged. Using strong lines for the splits cuts modeled laser DC by 49.76% and total network power by 1.50%. Choosing weak lines for the same splits increases network power by 0.225 W relative to fixed direct lines. The final traffic-aware reordering adds no nominal full-rate savings over fixed strong-line splitting.

Starting with the uniform torus and fixed direct lines, the update consumes 65.7241 J. Keeping the direct source and redistributing Y/Z lanes reduces that figure to 58.8096 J. Adding strong-line splits brings it to 57.9287 J, a **combined reduction of 11.86%**. The [earlier CW/DFB study](RESULTS.md) used a different power ledger and included dynamic switching. The static X-transfer map J16 and the earlier dynamic design M16 are distinct.

### Pump sweep

Five optical mappings and 28 pump settings per service give **2,520 modeled points**. The settings include 22 equal per-node values from 40 through 250 mW in 10 mW increments, individual node minima, a common minimum, and minimum stable pump levels of 75, 100, 125 and 165 mW. The model admits 1,758 points and flags 762 with insufficient receiver margin. Rejected points have blank timing and energy columns.

| Common pump per node | Fastest supported strategy at the sampled settings | Ready (ms) |
| --- | --- | ---: |
| 40 mW | No tested configuration meets the receive margin | — |
| 50 or 60 mW | Four X lanes, full Y/Z redistribution, 6×32 + 24×16 | 90.893637 |
| 70 or 80 mW | Four X lanes, full Y/Z redistribution, 6×32 + 24×24 | 69.460093 |
| 90 to 250 mW | Five X lanes, full Y/Z redistribution, 30×32 or 29×32 + 1×16 | 58.740409 |

The three corresponding minimum common pump levels are 41.41, 62.11 and 82.81 mW per node. The model assumes 24 Gb/s operation at 300 GHz and support for 8 Gb/s receivers. Those capabilities require hardware validation.

## Measurement and model boundaries

- The BB placement uses 64 ranks on a 4 × 4 × 4 torus with TP 4, CP 4, DP 4, PP 1 and GA 1. Each two-layer training update carries 49,536 application messages, 89,660,719,104 payload bytes and 87,575,040 packet hops. Injection and ejection each have a 320 Gb/s payload limit per node.
- Endpoint and packet rules are common across the 18 runs. A granted branch serializes a frame in `ceil(960 × wire bits / sum of granted Gb/s)` ticks, with 960 ticks per ns. The data, control and credit frame sizes are 8,778, 858 and 66 bits.
- The optical model uses 36 comb lines for spectral normalization, 63.6% conversion efficiency, 35% wall-plug efficiency, 16.44 dB base loss, a 2 dB margin, and 3.0103 dB ideal plus 0.5 dB excess loss on split paths. Sensitivity in dBm is `−22.37 + 3.01 log2(rate / 16 Gb/s)`. The pump scales the whole spectrum. The most demanding branch sets each node's minimum.
- Network power includes 971.04 W of fixed components across all nodes plus laser DC. All terminals stay ready. Energy equals network power times complete readiness in seconds. GPU and HBM energy are excluded. The alternative source-document model uses 140.4 fJ per configured bit plus router, tuning and source costs. Under that model 944 Gb/s narrowly wins at 39.492830 J versus 39.501275 J at full rate.
- Optical comparisons assume unchanged timing, error-free transport and no additional tuning delay. The nominal advantage of splitting vanishes at about 2.99 dB of added path loss or 234 mW of added electrical load per node, varying one factor at a time. There are no repeated-run confidence intervals or hardware measurements.

## Published data

| File | Coverage |
| --- | --- |
| [runs.csv](../data/analysis/comb_ga1/runs.csv) | 18 strategy descriptions, rate mixes, throughput, power, energy, timing, X-port capacities and service diagnostics |
| [phases.csv](../data/analysis/comb_ga1/phases.csv) | 180 semantic intervals with timestamps, durations and differences in microseconds |
| [optics.csv](../data/analysis/comb_ga1/optics.csv) | 90 combinations at each node's minimum pump, including the five optical strategies in words |
| [energy_grid.csv](../data/analysis/comb_ga1/energy_grid.csv) | All 2,520 settings, margins, power, energy, acceptance and accounting type |
| [audit.csv](../data/analysis/comb_ga1/audit.csv) | 18 audit summaries and SHA-256 digests for the binary, compressed traces and terminal evidence |

The run identifiers are archive keys. In the CSV files, `A01` is the uniform full-rate reference and `B01` is the traffic-aware Y/Z full-rate reference. `native_W` and `native_J` come from the simulator ledger. `pdf_W`, `pdf_J` and `alternate_pdf_J` refer to the alternate power model. Pump values are optical mW per node. The grid distinguishes the 18 native ledger points, 1,740 conditional comparisons at unchanged service and 762 rejected settings. Each run passed message, byte, credit, terminal and energy checks. The archived binary, detailed traces and simulator inputs remain outside these result tables.
