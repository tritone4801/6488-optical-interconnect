# ELEN E6488: B0, S0, and M16 Optical Interconnect Implementations and Complete-Update Results

> **Upload status:** Result CSVs, parameter documentation, trace-validation records, and Python reproduction scripts have been committed. The original C++, ELF binaries, execution traces, and raw output data have been validated and packaged but are still awaiting upload because of Chrome file-access permissions. The complete reproduction commands below require those files.

This repository retains only **B0, S0, and M16** as candidates. The sole performance baseline is **GA1/W1 B0**, and the common workload is one complete parameter update with **32,768 tokens**. S0 was named `A1` in the original archive; the original receipts retain that name, while all comparison tables use S0. M16 is a **two-template** strategy with the sequence `G_C -> M16 -> G_C`; the 16 in its name is not a template count.

Prepared on 2026-12-09 (America/New_York). This snapshot organizes and verifies existing native simulation results. No complete training simulation was rerun during this preparation, and the results are not measurements of physical hardware.

## Main results

| Candidate | Application update T_update / ms | Complete readiness T_ready / ms | Throughput / tokens/s | Time reduction vs. B0 | Throughput gain vs. B0 | Network energy / J | Templates used / transitions |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| B0 | 65.646771 | 65.646771 | 499,156.310 | 0.0000% | 0.0000% | 67.407812 | 1 / 0 |
| S0 | 58.740409 | 58.740409 | 557,844.260 | 10.5205% | 11.7574% | 60.316180 | 1 / 0 |
| M16 | 58.403116 | 58.404692 | 561,050.814 | 11.0319% | 12.3998% | 59.971521 | 2 / 2 |

Evidence: [summary.csv](data/analysis/summary.csv), [per-candidate raw results](data/raw), and [common trace validation](data/analysis/validation_summary.json).

- S0 saves **6.906362 ms** relative to B0; M16 saves **7.242079 ms**.
- M16 saves only another **0.335717 ms** relative to S0: a **0.571526%** time reduction and a **0.574812%** throughput gain.
- M16 completes the application update at 58.403116 ms and fully drains transport at 58.404692 ms. The main result uses the latter; the additional 1,576 ns is included in phase 10.
- B0 uses `legacy_partial` arbitration, whereas S0/M16 use `full_bundle`. Improvements relative to B0 therefore combine wiring and arbitration changes. **M16 versus S0** is the primary comparison for the incremental dynamic-template strategy.
- All three are conditional simulations with `hardware_validated=false`. The main M16 result assumes zero additional selector insertion loss and zero continuous selector/controller power; the hardware-level benefit remains unresolved.

## Performance by phase

Each entry is the duration between that candidate's own semantic event boundaries; the candidates are not sliced at common absolute timestamps. A positive saving means M16 is faster; a negative value indicates a regression. Each duration column sums exactly to complete readiness. B0 and S0 use their respective fixed templates throughout.

| Phase and event window | B0 / ms | S0 / ms | M16 / ms | Time saved by M16 vs. S0 / ms | M16 template |
| --- | ---: | ---: | ---: | ---: | --- |
| 1. Main forward phase; start -> W0 | 6.445379 | 6.046461 | 5.326831 | +0.719630 | G_C |
| 2. Final forward layer through loss; W0 -> loss | 2.585426 | 2.570114 | 2.894557 | -0.324443 | G_C -> M16 |
| 3. Backward work and main bucket 0 synchronization; loss -> J0 | 14.792136 | 13.458470 | 13.101921 | +0.356549 | M16 |
| 4. Bucket 0 tail with overlapping CP and W; J0 -> C1 | 2.111182 | 1.632506 | 1.699234 | -0.066728 | M16 |
| 5. Bucket 0 completion through the final layer 1 dKV addition; C1 -> W1 | 4.376454 | 3.678903 | 3.481461 | +0.197442 | M16 |
| 6. Next-layer backward work and main bucket 1 synchronization; W1 -> J1 | 16.979934 | 14.963339 | 14.866144 | +0.097195 | M16 |
| 7. Bucket 1 tail with overlapping CP and W; J1 -> C2 | 2.695672 | 2.144023 | 3.049462 | -0.905439 | M16 |
| 8. Bucket 1 completion through the final layer 0 dKV addition; C2 -> W2 | 4.318723 | 3.752886 | 3.566147 | +0.186739 | M16 |
| 9. Final dKV addition through bucket 2 completion; W2 -> Cend | 10.275458 | 9.427519 | 9.291000 | +0.136519 | M16 |
| 10. Parameter update, final restoration, and drain; Cend -> T_ready | 1.066407 | 1.066188 | 1.127935 | -0.061747 | M16 -> G_C |
| **Total** | **65.646771** | **58.740409** | **58.404692** | **+0.335717** | Two transitions |

Source: [phases.csv](data/analysis/phases.csv). See [result interpretation](docs/RESULTS.md) for exact boundaries, local regressions, and optimization strategies. Phase labels describe event windows; they do not imply that only one communication class is active in a window.

## Optimization strategies

| Candidate | Strategy | Result and role |
| --- | --- | --- |
| **B0** | Uniform 5-lane allocation per physical neighbor direction; fixed wiring without online reconfiguration; historical `legacy_partial` arbitration | Sole baseline; 65.646771 ms |
| **S0** | Statically transfer lanes from some noncritical edges to CP, weight synchronization, and shared edges; retain 5 lanes on TP edges; use `full_bundle` without switching | 58.740409 ms; static optimization captures most of the total benefit |
| **M16** | Use G_C for forward work, then a merged M16 template that accommodates CP, W, TP, and phases 4/7 throughout the overlap window; finally restore G_C | 58.404692 ms; no transitions within phases 4/7, but phase 7 still regresses. Bandwidth allocation and the backlog on entry require further analysis |

Relative to S0, M16 saves **1.694074 ms** across phases 1/3/5/6/8/9 and costs another **1.358357 ms** across phases 2/4/7/10, leaving a net saving of **0.335717 ms**. Phase 7 alone costs **0.905439 ms**, the largest current loss. Phase durations also depend on the backlog entering the phase; these differences alone cannot establish the isolated causal contribution of one physical edge.

## Baseline and shared simulation settings

| Item | Effective setting |
| --- | --- |
| Comparison unit | GA=1; one complete optimizer update including final transport drain and port reopening; 32,768 tokens |
| Scale and parallelism | 64 ranks; TP=4, CP=4, DP=4, PP=1; 4x4x4 torus |
| Workload | 2-layer decoder; hidden=4096, FFN=11008; 32 Q/KV heads, head dimension=128; vocabulary=8192; sequence length=2048; 4 sequences per microbatch per DP replica, 16 globally |
| Precision | BF16 parameters, activations, and transmitted KV; FP32 separately transmitted dKV and weight gradients |
| Weight synchronization | Four 16-rank DP x CP ring AllReduces; original bucket order, asynchronous dependencies, and bidirectional chunking |
| Bucket input sizes per rank | Bucket 0: 168,837,120 B; bucket 1: 202,407,936 B; bucket 2: 100,696,064 B |
| Compute model | ASTRA roofline: 700 TFLOP/s and 3350 GB/s local bandwidth; FIFO shared compute; 2 communication contexts; no GPU hardware calibration |
| Total application communication | 49,536 native messages; 89,660,719,104 B; byte-scaling divisor=1 |
| Consistency | The same frozen GA1 ET manifest across all candidates; original case-specific executables and configurations retained |

## Network and optical parameters

| Item | Effective setting |
| --- | --- |
| Optical resources | 5 independent CW/DFB carrier sources per node, with 1:6 fanout; 30 local TX/RX terminals per node; 320 sources and 1,920 terminals network-wide |
| Wavelength band and channels | Approximately 1310 nm O-band; 200 GHz spacing; 32 Gb/s NRZ per lane; exact centers of the five wavelengths remain unspecified |
| Active and installed resources | 960 active reciprocal lane pairs in each stable state for all candidates; installed reachable pool: 960 pairs for B0/S0, 1,120 for M16. Pool size is not the number of simultaneously active links |
| Endpoints and encoding | Separate shared TX/RX payload limits of 320 Gb/s; 64b/66b; no FEC; 1024 B payload + 32 B header + 4 B CRC + 4 B padding |
| Payload efficiency | 8778 wire bits per full packet; **8192/8778=93.32421964%** efficiency; approximately **29.863750 Gb/s** effective payload bandwidth per lane; the last packet still occupies a full physical slot |
| Clock and latency | 960 ticks/ns; 1 m links at 5 ns/m; 100 ns fabric pipeline; 1000 ns host admission once per native message |
| Routing and VCs | XYZ signed dateline; 2 data VCs + 2 control VCs; control packets use the permanent wavelength-1 anchor and share physical lanes with data |
| Buffers | 64 KiB per neighbor input: 30 KiB per data VC and 2 KiB per control VC; 128 KiB NIC buffer; 4 MiB host buffer |
| Credits | 32 B per credit; 33 credits per full data packet; return after actual downstream release with causal transmission/queueing. The 230 ns base turnaround is not a fixed release time |
| Optical budget | RX requirement -8 dBm; 2 dB margin; 10 dB fixed path loss; 1 dB distribution excess loss; 18.973666 mW per source, 40 mW limit, 13% wall-plug efficiency |
| Steady network power | 1,026.826008519 W at the network DC input boundary; GPU/HBM energy excluded; gating disabled |
| M16 reconfiguration | 2 transitions; 32 changed nodes and 64 actually remated pairs per transition; 25 us optical blackout + 20 us RX recovery; 50 ns polling; 4 control rounds; 1,008 transaction frames plus 126 remote semantic reports |
| Additional M16 assumptions | 0 dB selector loss and 0 W continuous selector/controller power; 1 uJ per changed-node event, 64 uJ total; peak network power 1,028.106008519 W |

See [baseline and physical parameters](docs/physics/PHYSICAL_PARAMETERS.md) and the [machine-readable parameters](docs/physics/parameters_B0_S0_M16.json) for full configurations, lane allocations by edge role, power breakdowns, effective controller settings, and original sources. The inherited profile's fixed 5 us coordination field does not create a separate wait in the current `merged_two` controller and must not be added to the effective transition model.

## Reproduction and verification

```bash
# Verify SHA-256 hashes of raw data, sources, original ELF binaries, and frozen ET inputs.
python3 scripts/verify_archived_data.py

# Recompute trace, energy, and ten-phase tables without starting a new simulation.
python3 scripts/aggregate_selected_results.py --out analysis/recomputed

# Prepare relocated inputs without starting the simulation.
python3 scripts/run_native.py --case M16 --out runs/M16-prepared

# Execute a complete parameter update in a new empty output directory.
python3 scripts/run_native.py --case M16 --out runs/M16-replay --run
```

The original ELF binaries require Linux x86-64 and compatible runtime libraries. Each candidate retains its correct original executable. The complete upstream ASTRA-SIM base build tree/image is not embedded, so a clean source rebuild still requires the original environment. Direct archived-binary execution does not require Docker. See [implementation and reproduction](implementation/REPRODUCTION.md).

Verification during preparation covered data hashes, completion of all 64 ranks, message and byte conservation, credit/lease drain, the energy endpoint, phase sums, and input preparation for all three candidates. **No new complete simulation rerun is claimed.**

## Directory layout

| Path | Contents |
| --- | --- |
| `data/analysis/` | Common complete-update table, phase table, and trace-reconstruction audit |
| `data/raw/{B0,S0,M16}/` | Original traces, power records, protocol/application audits, and run receipts; large text files stored with lossless gzip compression |
| `data/provenance/` | Source links and original/compressed hashes |
| `configs/` | Effective per-candidate configurations, physical maps, and event-boundary mappings |
| `inputs/W1/` | Common GA1 workload, with 64 rank ETs and dependency/group information |
| `bin/` | Three original Linux x86-64 ELF binaries |
| `implementation/` | Original C++ implementations, patches, build receipts, and dependency notes |
| `scripts/` | Candidate-restricted runner, verification, and reconstruction entry points |
| `docs/physics/` | Detailed physical parameters and required source artifacts |
| `torus_steering/` | Separate torus study: electrical vs. OCS vs. optical power/rate steering (SST + link-budget power model, report PDF, link-budget calibration) |

Shared original source code can contain historical selector branches, and original receipts can refer to historical comparisons; these are retained for implementation provenance. Active candidate entry points, workload inputs, and result directories contain only B0, S0, and M16, with no GA4 result dataset. Third-party source retains its original licenses; this preparation does not assign a new license to the original project.
