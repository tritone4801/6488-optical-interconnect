# Complete-update results and phase boundaries for the three candidates

This earlier study uses CW/DFB light sources. See [the 18 static comb-laser runs](COMB_GA1_RESULTS.md) for the subsequent bandwidth and pump sweeps. The two studies use different network power models.

## Measurement convention

The sole baseline is GA1 B0. Each update processes 32,768 tokens. The complete readiness time is:

`T_ready = max(last optimizer completion, final all-open, ceil(native transport final_tick / 960))`.

Throughput is `32768 × 1e9 / T_ready_ns`. Time reduction is `1 - T_candidate/T_reference`, and throughput gain is `T_reference/T_candidate - 1`. Energy is integrated to the same `T_ready`; both M16 switching pulses are included. These are archived simulation results, not new repeated experiments, so no unsupported confidence intervals from repeated runs are reported.

| Candidate | Application update T_update / ms | Complete readiness T_ready / ms | Throughput / tokens/s | Time reduction vs. B0 | Throughput gain vs. B0 | Network energy / J | Distinct templates / transitions |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| B0 | 65.646771 | 65.646771 | 499,156.310 | 0.0000% | 0.0000% | 67.407812 | 1 / 0 |
| S0 | 58.740409 | 58.740409 | 557,844.260 | 10.5205% | 11.7574% | 60.316180 | 1 / 0 |
| M16 | 58.403116 | 58.404692 | 561,050.814 | 11.0319% | 12.3998% | 59.971521 | 2 / 2 |

## Ten-phase comparison

| Phase and event window | B0 / ms | S0 / ms | M16 / ms | Time saved by M16 vs. S0 / ms | M16 template |
| --- | ---: | ---: | ---: | ---: | --- |
| 1. Main forward window; start → W0 | 6.445379 | 6.046461 | 5.326831 | +0.719630 | G_C |
| 2. Final-layer forward to loss; W0 → loss | 2.585426 | 2.570114 | 2.894557 | -0.324443 | G_C → M16 |
| 3. Main backward and bucket 0 synchronization window; loss → J0 | 14.792136 | 13.458470 | 13.101921 | +0.356549 | M16 |
| 4. Bucket 0 tail with CP + W overlap; J0 → C1 | 2.111182 | 1.632506 | 1.699234 | -0.066728 | M16 |
| 5. Bucket 0 completion to final L1 dKV add; C1 → W1 | 4.376454 | 3.678903 | 3.481461 | +0.197442 | M16 |
| 6. Main next-layer backward and bucket 1 synchronization window; W1 → J1 | 16.979934 | 14.963339 | 14.866144 | +0.097195 | M16 |
| 7. Bucket 1 tail with CP + W overlap; J1 → C2 | 2.695672 | 2.144023 | 3.049462 | -0.905439 | M16 |
| 8. Bucket 1 completion to final L0 dKV add; C2 → W2 | 4.318723 | 3.752886 | 3.566147 | +0.186739 | M16 |
| 9. Final dKV to bucket 2 completion; W2 → Cend | 10.275458 | 9.427519 | 9.291000 | +0.136519 | M16 |
| 10. Parameter update, final restoration, and drain; Cend → T_ready | 1.066407 | 1.066188 | 1.127935 | -0.061747 | M16 → G_C |
| **Total** | **65.646771** | **58.740409** | **58.404692** | **+0.335717** | 2 transitions |

## Exact event definitions

| Boundary | Trace definition |
| --- | --- |
| start | 0 ns |
| W0 | Maximum start time of the final-layer forward attention across all 64 nodes; not the start of the first weight bucket |
| loss | Maximum completion time of `cross_entropy_finalize` across all 64 nodes |
| J0 / J1 | Find each node's 112th distinct message arrival for bucket 0/1, out of 120 per node per bucket, then take the earliest of these times across all 64 nodes |
| C1 / C2 | Latest completion of the bucket 0/1 collective across all 64 nodes |
| W1 / W2 | Latest completion of the final layer1/layer0 dKV add across all 64 nodes |
| Cend | Latest completion of the bucket 2 collective across all 64 nodes |
| T_ready | Maximum of application completion, final port restoration, and transport drain completion |

J0/J1 do not require all nodes to have completed 112/120 message arrivals. The term “tail” names the common research boundary; it does not mean that only 6.67% of the system's communication remains. Phase durations also reflect backlog inherited from the previous phase.

The 10 B0 phases were reconstructed in this audit from the archived F32 anchor native trace. S0/M16 were also extracted again using the same `recover` semantics. Sources and validation are recorded in [validation_summary.json](../data/analysis/validation_summary.json); the input event mapping is [event_map.csv](../configs/event_map.csv).

## Actual M16 template activation

M16 uses 2 templates in the sequence G_C → M16 → G_C. Phase 2 includes the first reconfiguration, and phase 10 includes restoration. Phases 3–9 use M16 throughout; neither phase 4 nor phase 7 overlaps a reconfiguration.

| Transaction | Request / ms | Old epoch drained / ms | All nodes open / ms | Transaction ACK completion / ms |
| --- | ---: | ---: | ---: | ---: |
| G_C → M16 | 5.326831 | 5.335139 | 5.386736 | 5.388448 |
| M16 → G_C | 57.278156 | 57.286465 | 57.338062 | 57.339813 |

The Cend application boundary is 57.276757 ms. After collecting all in-band semantic reports, the controller requests restoration at 57.278156 ms. The propagation and report-collection delay between these times must not be omitted, and the control request time must not be substituted for the application event boundary.

## Interpretation of the optimization results

B0 is the fixed baseline with 5 lanes per direction. S0 statically reallocates resources from noncritical edges to CP, W, and shared edges, avoiding online control costs. M16 uses G_C, with wider TP/CP edges, during the forward window. It then enters a merged template for the overlap window: CP-only and W-only edges receive 6 lanes each, CP/W shared edges receive 7 lanes, and some TP edges are reduced to 4 or 5 lanes to reserve resources for both tail phases.

Relative to S0, M16 saves a total of 1.694074 ms in phases 1/3/5/6/8/9 and incurs a total of 1.358357 ms in phases 2/4/7/10, leaving a net gain of 0.335717 ms. Phase 4 takes 1.699234 ms, which is 19.5127% shorter than B0 but 4.0875% longer than S0. Phase 7 takes 3.049462 ms, which is 13.1244% longer than B0 and 42.2308% longer than S0.

The evidence therefore supports the conclusion that the merged template avoids switching within phases 4 and 7. It does not establish that both tail phases are free of performance regressions. Among the three candidates, S0 captures most of the total improvement. M16 is slightly faster under the conditional model, but tail-phase regression remains a major issue; attributing it to specific bandwidth contention requires further validation.

## Physical-model and experimental limits

B0 uses `legacy_partial` arbitration, whereas S0/M16 use `full_bundle`. The total improvement over B0 cannot be attributed entirely to the template strategy. All three use the same token count, input graph, endpoint constraints, and active resources. M16 has a larger installed reachable-pair pool (1120 pairs vs. 960 pairs), while the active-pair count remains 960.

The main result assumes 0 dB of additional selector insertion loss and 0 W of always-on selector/controller power. M16 consumes 0.344658947 J less network energy than S0. If runtime remains unchanged, an additional always-on load of approximately 5.901220 W across the network, or 92.2066 mW per node on average, would consume this energy advantage. This threshold is derived from existing results; no new physical-parameter sweep was performed. Network energy covers network DC input only and excludes GPU/HBM energy.

Detailed physical parameters, assumptions, and original evidence are provided in [PHYSICAL_PARAMETERS.md](physics/PHYSICAL_PARAMETERS.md).
