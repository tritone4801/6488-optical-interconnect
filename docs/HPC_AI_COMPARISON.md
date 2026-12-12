# What optical power steering buys in HPC and AI training

[Overview](../README.md) · [All 18 GA1 runs](COMB_GA1_RESULTS.md) · [Comparison data](../data/analysis/hpc_ai) · [Calculation script](../scripts/compare_hpc_ai.py)

**Both studies can shorten a job by putting bandwidth where the job waits. They reduce laser power in different ways.** The HPC bypass study assigns strong comb lines to paths that lose more light. The full-rate AI study splits six strong lines before modulation so it can leave the weakest lines unused. Sorting the resulting branches by power demand adds no saving at full rate.

The distinction matters when interpreting a percentage. The X-heavy halo finished **9.03% sooner** with unchanged laser power. The full-rate AI optical control used **49.76% less laser DC** with unchanged timing. A third comparison holds the pump fixed and asks which lane rates can operate.

| Design decision | What changes physically | Comparison that tests it |
| --- | --- | --- |
| [Allocate bandwidth](#where-bandwidth-saves-time) | Number or rate of lanes serving a neighbor | Uniform vs. workload-specific directions in HPC, partial vs. full Y/Z redistribution in AI |
| [Match lines to paths](#what-sets-the-laser-power) | Which wavelength supplies each required rate and path loss | Same switch and rates with different line assignments, or fixed vs. ranked groups with the same splits |
| [Split strong lines](#ga1-gains-at-full-rate-come-from-splitting-strong-lines) | One carrier feeds two spatial branches before independent modulation | Direct vs. split lines at the same map, workload and service |
| [Switch during a job](#does-changing-the-allocation-during-a-job-pay) | Which allocation is active at each point in time | Per-job vs. per-phase HPC settings, or the separate AI dynamic-template experiment |

For design decisions, see the [fixed-pump results](#when-the-pump-changes-completion-time), [combined energy savings](#separating-combined-savings-from-individual-effects) and [engineering limits](#engineering-limits-and-next-tests).

## What each experiment runs

| Setting | HPC report, version 2 | AI training, W1 / GA1 |
| --- | --- | --- |
| Network | 64 nodes on a 4 × 4 × 4 torus, one rank per node. Bypass tests also use 8 × 8 × 8. | 64 ranks on the 4 × 4 × 4 torus, BB placement. All 18 comb runs keep their map fixed. |
| Raw transmit budget per node | 32 × 32 Gb/s = 1,024 Gb/s in the main case. The ideal uniform split gives 170.67 Gb/s in each of six directions. | 30 × 32 Gb/s = 960 Gb/s at full rate. Five lanes per direction give 160 Gb/s. Injection and ejection each share a separate 320 Gb/s payload limit. |
| Rates and connectivity | 8, 16 or 32 Gb/s per line at 300 GHz. Separate tests use 36 lines, a 200 GHz comb or express links. | 8, 16, 24 or 32 Gb/s. The six neighbors stay fixed. No optical circuit switch (OCS) or express path. |
| Workload | Ember Halo3D, FFT3D, all-to-all and alternating motifs. Communication only. | A modeled two-layer decoder update with forward, backward, gradient synchronization, optimizer and final drain. |
| Time | SST with a custom torus. Network bandwidth scaled to 1/16 because of endpoint limits. Compare ratios within SST. | ASTRA-SIM with packet transport, finite buffers and explicit credits. Compare time until all ranks and the network are ready. |
| Power and energy | Per-node network power and network mJ per iteration. V2 uses a 10 W router, 5.3 pJ/bit electrical or 1 pJ/bit optical electronics, plus applicable optical loads. | Network DC input over 64 nodes and J per update. The comb ledger keeps all terminals ready and assigns 971.04 W to non-laser loads. GPU and HBM energy are excluded. |

The two studies use different work units and timing models. Dividing an SST time in microseconds by a training time in milliseconds would have no useful interpretation. The AI archive's alternate `pdf_J` model uses 0.1404 pJ/bit for electronics. It differs from the v2 report's 1 pJ/bit assumption.

### HPC workloads and controls

Each halo runs four iterations. The cubic domain is 64³ per rank. The X-heavy and Z-heavy domains are 32 × 128 × 128 and 128 × 128 × 32. FFT3D uses a 128³ problem, an 8 × 8 pencil decomposition and two iterations. All-to-all stresses distant destinations. Alternating jobs test whether changing the allocation during execution repays the retuning time.

The report evaluates 55 coarse bandwidth splits per workload and a finer grid of 4,000 workload-setting combinations. Among settings within 2% of the fastest feasible time at the node budget, it chooses the lowest-power setting. A slower result within that window is possible.

| Design | What it controls |
| --- | --- |
| Electrical torus (E) and fixed optical torus (O0) | Uniform timing reference with different power models |
| Fixed optical blocks with rate adaptation (O0-R) | Each direction keeps its own lines, distributed 6/6/5/5/5/5. Rates may fall. |
| Conventional OCS (O-A) | Redistributes 12 fibers in coarse steps, with fixed line order and full rates |
| Rate-adaptive OCS (O-B) | Moves bandwidth and adjusts rates while retaining the line order |
| OCS with steering (P1) | Adds line-to-path matching to O-B |
| Tunable rings without an OCS (P2) | Moves lines among directions on fixed fibers and chooses rates |

### AI traffic and placement

The model uses a hidden size of 4,096, FFN size of 11,008, 32 attention heads and 2,048 tokens per sequence. Four sequences per data-parallel replica and one microbatch per update give 16 sequences, or **32,768 tokens**. Tensor, context and data parallelism each have degree four. Pipeline parallelism has degree one. These are generated training dependencies with modeled compute times.

| Communication | Placement and operation | Application bytes | Share |
| --- | --- | ---: | ---: |
| Tensor parallelism (TP) | Sixteen four-rank rings on X, including AllGather and ReduceScatter | 20,142,882,816 | 22.47% |
| Context parallelism (CP) | Sixteen four-rank rings using Y/Z. Exchange KV, refetch KV during backward work and reduce dKV. | 12,884,901,888 | 14.37% |
| Weight gradients (W) | Four 16-rank DP × CP AllReduce rings on Y/Z with asynchronous buckets | 56,632,934,400 | 63.16% |
| **Total** | **49,536 application messages** | **89,660,719,104** | **100%** |

The uniform optical torus (B0) gives each of 192 undirected edges five reciprocal lanes. The traffic-aware map (S0) keeps all 64 TP edges at five. It raises 16 CP-only, 16 W-only and 48 shared CP/W edges to six. Of the other 48 edges, 32 fall to four lanes and 16 fall to two. These edges can still carry transit traffic. Moving 80 reciprocal lane pairs changes 160 local terminals and preserves all 1,920 terminals.

See the [physical parameters and maps](physics/PHYSICAL_PARAMETERS.md) and [audit records](../data/analysis/comb_ga1/audit.csv).

## Where bandwidth saves time

### A halo exposes a directional imbalance

A short X dimension creates a **large face perpendicular to X**. The X-heavy rank sends faces of area 16,384 along X and 4,096 along each of Y and Z. Ember exchanges these dimensions sequentially. If serialization dominates, time scales as the sum of the three terms $D_i/B_i$, where $D_i$ is traffic and $B_i$ is bandwidth. With a fixed bandwidth sum, minimizing that time gives $B_i$ proportional to $\sqrt{D_i}$.

The traffic ratio of 4:1:1 therefore suggests a bandwidth ratio of 2:1:1. Giving each signed direction 256, 128 or 128 Gb/s uses the full 1,024 Gb/s. This simple model predicts an 11.11% time reduction. The reported SST reduction is 9.03%.

| HPC workload | Uniform E or O0 (SST µs) | Coarse OCS (SST µs) | O-B, P1 and P2 per direction X/Y/Z (Gb/s) | O-B, P1 and P2 (SST µs) | Time vs. uniform |
| --- | ---: | ---: | --- | ---: | ---: |
| Cubic halo | 1,238 | 1,238 | 192/160/160 | 1,245 | +0.57% |
| X-heavy halo | 2,182 | 2,083 | 256/128/128 | 1,985 | −9.03% |
| Z-heavy halo | 2,167 | 2,069 | 128/128/256 | 1,971 | −9.04% |
| FFT3D | 4,184 | 4,184 | 160/192/160 | 4,233 | +1.17% |

[Reported HPC controls](../data/analysis/hpc_ai/hpc_controls.csv) show that O-B, P1 and P2 reach the same timing. The OCS already provides the bandwidth flexibility in O-B. P2 provides it through rings. On the X-heavy halo, O0 and P2 each draw 0.996 W of laser DC per node. Network energy per iteration falls from 425 to 386 mJ because the work finishes sooner.

### A training update exposes dependencies

**77.53% of the payload uses Y/Z.** That makes Y/Z a good place to look for bottlenecks. Whether to take a lane from X depends on when the application needs the next TP result.

| Full-rate comparison | Before (ms) | After (ms) | Time change | What changes |
| --- | ---: | ---: | ---: | --- |
| Uniform B0 → traffic-aware S0 (A01 → B01) | 65.646771 | 58.740409 | −10.52% | Y/Z allocation, primary grants and auxiliary service |
| Partial → full Y/Z redistribution (C01 → B01) | 62.384047 | 58.740409 | −5.84% | 128 → 160 terminal moves under the same arbitration policy |
| S0 → transfer one more lane from each X direction (B01 → C02) | 58.740409 | 60.850477 | +3.59% | Four X lanes instead of five, with the released lanes assigned to Y/Z |

B0 uses partial primary grants (`legacy_partial`). The other maps use `full_bundle` and allow auxiliary service on wider ports. C01 → B01 isolates an incremental wiring change. Its percentage applies only to those last 32 terminal moves.

Of the **6.906362 ms** saved from B0 to S0, 0.414230 ms comes before or at the loss event, **6.491913 ms (94.00%)** falls in backward work and gradient buckets, and 0.000219 ms comes from optimizer and drain. Intervals 3, 6 and 9 account for 4.198200 ms, or 60.79% of the total. Those intervals include overlapping communication and computation. The timing locates the gain but cannot assign all of it to one collective.

| Extra X transfer relative to S0 | Through loss (ms) | After loss (ms) | Full update (ms) | Time change |
| --- | ---: | ---: | ---: | ---: |
| 960 Gb/s, 30 × 32 | +1.176588 | +0.933480 | +2.110068 | +3.59% |
| 768 Gb/s, 6 × 32 + 24 × 24 | +1.383538 | −2.249808 | −0.866270 | −1.23% |
| 576 Gb/s, 6 × 32 + 24 × 16 | +1.653645 | −4.654816 | −3.001171 | −3.20% |

At full rate, reducing X from 160 to 128 Gb/s per direction delays the forward pass and the later work also takes longer. At lower rates the later savings outweigh the early penalty. **A byte count identifies heavily used links. The change in completion time tells us which links can spare capacity.**

[Grouped timing](../data/analysis/hpc_ai/ga1_time.csv) · [All seven rate pairs](COMB_GA1_RESULTS.md#when-does-transferring-x-capacity-help) · [Ten intervals per run](../data/analysis/comb_ga1/phases.csv)

## What sets the laser power

Both optical calculations use a 300 GHz comb and 36 non-pump lines for normalization. The shared model uses 63.6% comb conversion, 35% pump wall-plug efficiency and a 2 dB receiver margin. At 32 Gb/s, a direct branch needs −19.36 dBm at the receiver. Adding 16.44 dB of base loss and the margin gives **−0.92 dBm at the source**. Switch, bypass and splitter losses raise this requirement where applicable.

For branch $i$, let $Q_i$ be its required source power in dBm and $P_{\pi(i)}$ the assigned line power at the reference pump. The common pump offset in dB must cover the largest deficit.

$$
g_{\min}=\max_i\left(Q_i-P_{\pi(i)}\right)
$$

Here the sensitivity component of $Q_i$ is $-22.37+3.01\log_2(r_i/16)$ dBm for a lane rate $r_i$ in Gb/s. The optical pump scales by $10^{g_{\min}/10}$. Dividing optical pump power by 0.35 gives electrical laser DC input.

With equal rates and losses, every assignment uses the same weakest line. Permuting those lines cannot lower the pump. Unequal path losses or rates give the strongest line a more demanding job. Splitting changes which lines the design needs in the first place.

### HPC matching works best when paths differ

| Reported comparison | Condition | Electrical laser DC per node | Reduction |
| --- | --- | ---: | ---: |
| Fixed optical O0 → ring steering P2 | Main plain torus, 32 full-rate lines | 0.996 → 0.996 W | 0% |
| Rate-adaptive OCS O-B → matched OCS P1 | Same service and OCS, 0.14 dB loss standard deviation | 1.216 → 1.171 W | 3.70% |
| Fixed blocks O0-R → P2 at comparable time | Z-heavy halo, full NIC, within 2% of O0-R time | 1.00 → 0.25 W | 75% |
| Fixed blocks O0-R → P2 at comparable time | X-heavy halo, full NIC | 1.00 → 1.00 W | 0% |

O0-R already gives X the two six-line blocks. For Z-heavy traffic, reallocating lines can meet the slower reference time at lower rates. The **75%** result includes allocation and rate freedom under a time constraint. The same-OCS comparison isolates matching more closely. The report also finds about 35% savings at 1.5 dB OCS spread and 12% with a 5% slowdown allowance and mixed rates on the cubic halo.

**Bypass creates a wider range of losses.** Each intermediate node that light passes without reception adds insertion loss. The report uses three distinct models. Every percentage below compares assignments on the same bypass network.

| Bypass model | Intermediate nodes passed | Laser saving at 1 dB/pass | At 2 dB/pass | At 3 dB/pass | Laser DC at 3 dB/pass, W/node |
| --- | --- | ---: | ---: | ---: | ---: |
| Idealized all-to-all, Fig. 14 | 0–4 across the assigned paths | 42% | 70% | 86% | 6.78 → 0.97 |
| 64-node express torus, Fig. 15 and table | 1 on an express path | 11% | 21% | 31% | 1.37 → 0.95 |
| 512-node express torus, Fig. 16 and table | 3 on an express path | 30% | 63% | 81% | 5.04 → 0.95 |

- **Idealized all-to-all** assigns 3, 8, 10, 8 and 3 lines to paths of one through five hops. Rounding leaves zero lines for the six-hop destination. The report adds 0.14 dB component variation and averages 400 random assignments for the reference. At 3 dB/pass that reference needs a pump 7.7 dB above the measured operating point. The 86% result is a power projection with substantial extrapolation risk.
- **Express links** connect opposite nodes on each ring. They use capacity taken from nearest-neighbor links. The optical tables use about 30% of lines for express traffic. In separate SST sweeps around 33%, 64-node all-to-all time fell 2.7% and 512-node FFT time fell 2.0%. In the respective sweeps, 64-node FFT was at least 11% slower with bypass and 512-node all-to-all at least 15% slower. A shorter path can still take longer when the remaining links lose too much bandwidth.

The [independent matching calculation](../data/analysis/hpc_ai/line_matching.csv) removes component variation. For each possible pump offset, it considers the hardest slot first and multiplies the conditional probabilities that an unused line meets each successive demand. Integrating over these discrete outcomes gives the mean electrical power for a uniform random permutation. At 3 dB/pass it gives 7.257 → 0.997 W/node, or **86.27%** lower power with sorting. This checks the mechanism under simpler assumptions. A static assignment could realize the same matching if the loss order never changes.

### GA1 gains at full rate come from splitting strong lines

The full-rate Y/Z map (S0, B01) has 30 lanes at 32 Gb/s. Split six of the strongest carriers into two branches each **before modulation**, then use 18 additional lines directly. The result is 30 independently modulated lanes from 24 distinct carriers. Equal-wavelength copies need separate spatial paths. The design still needs 30 transmit and receive terminals per node.

| Optical control at 58.740409 ms | Pump, optical mW/node | Laser DC, 64 nodes (W) | Network (W) | Network J/update |
| --- | ---: | ---: | ---: | ---: |
| Direct lines in wavelength order (DirectFixed) | 164.8165 | 30.1379 | 1,001.178 | 58.8096 |
| Direct lines ranked by demand (Dopt) | 164.8165 | 30.1379 | 1,001.178 | 58.8096 |
| Split six weaker lines (PS6weak) | 166.0457 | 30.3626 | 1,001.403 | 58.8228 |
| Split six strongest lines, fixed assignment (PS6) | 82.8063 | 15.1417 | 986.182 | 57.9287 |
| Same splits, rank groups by demand then traffic (PS6opt) | 82.8063 | 15.1417 | 986.182 | 57.9287 |

Only the last row comes from the native B01 power ledger. The other four [optical controls](../data/analysis/comb_ga1/optics.csv) reuse the same transport service subject to the receiver margin. The full-rate direct-to-strong-split change saves **49.76% of laser DC**. The same 14.996 W saving is **1.50% of network DC** because the other 971.04 W stay on. Ranking after strong-line splitting adds **0%** at full rate. Splitting weak lines slightly increases the pump.

### A check using the HPC spectrum

Order the spectrum by decreasing power, with $P_1$ the strongest line. For $N$ full-rate lanes, the direct design is limited by $P_N$. With six strong lines split, the weakest of the remaining direct branches uses $P_{N-6}$. Each split branch loses 3.0103 dB from halving the power plus 0.5 dB excess loss. The weakest effective branch is

$$
P_{\mathrm{eff}}=\min\left(P_{N-6},\ P_6-3.5103\right).
$$

The [36 approximate bar readings](../data/analysis/hpc_ai/comb_spectrum.csv) give a reference optical pump of 366.284 mW after summing the line powers in mW and dividing by 0.636. The sixth strongest line supplies 9.048 dBm before splitting and 5.538 dBm afterward.

| Analytical case | Direct floor | Weakest unsplit line after splitting | New effective floor | Optical pump, mW/node | Laser DC reduction |
| --- | ---: | ---: | ---: | ---: | ---: |
| 30 AI lanes, six split + 18 direct | 2.549 dBm | 6.027 dBm | 5.538 dBm | 164.779 → 82.804 | 49.75% |
| 32 HPC lanes, six split + 20 direct | −0.708 dBm | 4.831 dBm | 4.831 dBm | 348.842 → 97.440 | 72.07% |

The 30-lane estimate agrees with the archived 49.76% within about 0.01 percentage point. This is a consistency check using a shared spectral model. At 32 lanes the direct design reaches farther into the weak end of the spectrum, so avoiding those lines has more value. **The 32-lane result is an analytical projection only.** The predicted electrical laser change of 0.997 → 0.278 W/node has no matching SST run, timing estimate or device validation. See the [calculation output](../data/analysis/hpc_ai/line_splitting.csv).

### Ranking matters again when rates differ

At reduced rates, some receivers tolerate weaker light. The fixed and ranked strategies below use identical split groups and transport service within each row. Each node runs at its own minimum feasible pump. The ranking rule first considers power demand, then traffic.

| Map and lane mix | Fixed → ranked mean pump (mW/node) | Laser DC change | Network DC change |
| --- | ---: | ---: | ---: |
| S0, 960 or 944 Gb/s | 82.806 → 82.806 | 0% | 0% |
| S0, 768 Gb/s (6 × 32 + 24 × 24) | 67.341 → 62.107 | −7.77% | −0.097% |
| S0, 576 Gb/s (6 × 32 + 24 × 16) | 67.341 → 41.406 | −38.51% | −0.482% |
| Four X lanes, J16, 912 Gb/s (24 × 32 + 6 × 24), E02 | 78.400 → 82.806 | +5.62% | +0.082% |

Across [all 18 pairs](../data/analysis/hpc_ai/ga1_ranking.csv), the mean pump fell in four, tied in thirteen and rose in one. In E02 the peak remains 82.806 mW/node. A rule that preserves the peak can still increase the average. The label `PS6opt` identifies the tested heuristic and carries no guarantee of optimality.

## When the pump changes completion time

The previous comparison sizes the pump for a given service. **Fixing the optical pump per node reverses the question.** Which of the seven sampled S0 lane mixes can meet the margin, and which of those finishes first?

| Fixed pump per node | Direct in wavelength order | Direct ranked | Strong splits, fixed | Strong splits, ranked |
| --- | --- | --- | --- | --- |
| 50 mW | — | — | — | 576 / 93.895 |
| 70 mW | — | — | 768 / 70.326 | 768 / 70.326 |
| 90 mW | 576 / 93.895 | 576 / 93.895 | 960 / 58.740 | 960 / 58.740 |
| 120 mW | 576 / 93.895 | 912 / 61.185 | 960 / 58.740 | 960 / 58.740 |
| 160 mW | 768 / 70.326 | 944 / 58.740 | 960 / 58.740 | 960 / 58.740 |
| 170 mW | 960 / 58.740 | 960 / 58.740 | 960 / 58.740 | 960 / 58.740 |

Cells show raw Gb/s per node followed by milliseconds per update. A dash means no tested S0 mix meets the receive margin. Ties show the highest rate. The [full sweep](../data/analysis/hpc_ai/ga1_fixed_pump.csv) retains tied job IDs, all five assignments and 22 fixed settings from 40 to 250 mW.

At **90 mW**, both designs consume 987.497 W across the network. Strong-line splitting makes the full-rate service feasible. Time falls from 93.894808 to 58.740409 ms and energy from 92.7209 to 58.0060 J, both **−37.44%**. The faster service explains the time difference. A source change on an unchanged feasible service leaves timing intact.

At **160 mW**, ranked direct lines already match the best split time. In the 944 Gb/s run each node slows one Y/Z terminal that has no transmit or receive reservations. At **170 mW**, both designs support 960 Gb/s on this sampled grid. The 37.44% gain therefore depends on the pump limit, map and available rate choices.

## Separating combined savings from individual effects

| GA1 comparison | Time change | Network power change | Network J/update | Interpretation |
| --- | ---: | ---: | ---: | --- |
| Uniform → traffic-aware Y/Z, same full-rate split comb | −10.52% | 0% | 64.7396 → 57.9287 | Allocation and arbitration improve throughput by 11.76%. |
| Direct → strong split comb, S0 unchanged | 0% | −1.50% | 58.8096 → 57.9287 | Same comb assumptions, per-node minimum pumps |
| Uniform direct comb → traffic-aware split comb | −10.52% | −1.50% | 65.7241 → 57.9287 | 11.86% less energy within the comb model |
| Earlier continuous-wave DFB lasers → split comb, S0 unchanged | 0% | −3.96% | 60.3162 → 57.9287 | Complete physical models differ. |
| Earlier uniform DFB → traffic-aware split comb | −10.52% | −3.96% | 67.4078 → 57.9287 | 14.06% less energy, 16.36% more tokens/J and 23.10% lower energy-delay product |

The older model uses a −8 dBm receiver threshold, 13% wall-plug efficiency and different distribution and heating costs. The full design comparison lowers network power from 1,026.826 to 986.182 W. Its 3.96% saving includes all those changes. The ten interval durations match exactly across the two source models on each of B0 and S0. See the [power breakdown](COMB_GA1_RESULTS.md#network-power-by-component) and [paired data](../data/analysis/comb_ga1/comparisons.csv).

## Does changing the allocation during a job pay?

| Experiment | What the controller does | Incremental result |
| --- | --- | --- |
| HPC, X-heavy ↔ Z-heavy halo | Alternate four runs of each motif. Compare per-phase tuning with one P2 setting per job at full NIC speed. | With 1 µs retunes the fixed setting takes 5.2% longer than per-phase P2, using the figure's time denominator. |
| HPC, X-heavy halo ↔ FFT | Same comparison. The pump stays at the higher phase requirement. | The fixed setting takes 2.9% longer with the 1 µs reference. |
| AI, earlier CW/DFB study | Start on the context-heavy map, switch to the merged intermediate map and restore the first map (G_C → M16 → G_C). | Static S0 at 58.740409 ms → dynamic M16 at 58.404692 ms, a 0.57% reduction including restoration. |
| AI, current comb study | Keep a single allocation for the entire update. Static J16 transfers capacity out of X. | All 18 runs are static. The effect of combining M16 with the comb remains untested. |

The HPC motif can swap the busiest dimension at a clear boundary. In GA1, tensor operations, KV movement and gradient buckets can overlap. The [earlier dynamic run](RESULTS.md) gained 1.694074 ms in six intervals and lost 1.358357 ms in four. The net gain was 0.335717 ms. Interval 7 alone lost 0.905439 ms. These are observed interval differences. They include changes in service and backlog as well as switching.

## Engineering limits and next tests

1. **Compare with the best fixed assignment.** A permanent loss pattern can be wired once. Test runtime matching against that baseline with the same arbitration, thermal costs and receiver targets. Measure how often the hardest path actually changes.
2. **Charge the implementation costs.** The HPC OCS estimate adds 12 × 0.79 ≈ 9.5 W per node. Removing that load is an architectural saving. The v2 totals exclude additional tuning estimates of 0.04–1.35 W/node. At 12.16 W/node, the X-heavy time advantage allows about 1.21 W/node of additional P2 power before its energy equals O0. The upper tuning estimate exceeds that allowance.
3. **Test the split paths.** At 30 lanes, about 2.99 dB of additional loss on the limiting split branch or 234 mW of additional electrical load per node would individually erase the modeled advantage over direct lines. Verify spatial isolation, independent modulation, component loss, receiver performance and pump stability before claiming hardware savings.
4. **Test both constraints on identical maps.** At equal service, report the minimum laser DC and network joules. At equal pump, report the fastest feasible complete update. Run any dynamic comb design with actual switching, drain and restoration costs. Static and dynamic percentages cannot simply be added.

## Sources and reproducibility

- **HPC source** — *E6488 Simulation Results: What Does Optical Power Steering Buy?*, v2, 12 December 2026. Pages 2–5 and Appendix C cover the setup and main controls. Figures 5 and 11–16 cover loss spread, equal-time operation, switching and bypass. Page 15 covers tuning and pump limits. The [control table](../data/analysis/hpc_ai/hpc_controls.csv) transcribes the 300 GHz, 32-line case. The report is identified by SHA-256 `5b3504c7f27701e537e193a1c4573c9ef407930a172149d1c6a6ed2f3412c040`.
- **Spectrum** — The v2 report attributes its 300 GHz state to [Cullen et al., Fig. 1b](https://lightwave.ee.columbia.edu/sites/lightwave.ee.columbia.edu/files/content/docs/Papers/2026/CLEO_2026_Comb_Modulation_Erratum_v11.pdf). The [spectrum CSV](../data/analysis/hpc_ai/comb_spectrum.csv) was digitized from the report's Fig. 3, page 5. For a bar top at vertical position $y$ in PDF points, the estimate is $20(374.626-y)/(374.626-287.208)$ dBm. Extra digits preserve the calculation, with accuracy limited by the plotted bars.
- **AI source** — [GA1 archive at the comparison baseline](https://github.com/tritone4801/6488-optical-interconnect/tree/dbeb5c69b71a6c4e66bcd58a77c421ef52ecfc3f/data/analysis/comb_ga1). The [2,520 optical cases](../data/analysis/comb_ga1/energy_grid.csv) consist of 18 native simulation ledgers, 1,740 conditional evaluations reusing service and 762 receiver-margin failures. Only 18 independent transport simulations underlie that grid. The [earlier CW/DFB archive](../data/analysis/summary.csv) supplies the separate dynamic result.

Run the [Python script](../scripts/compare_hpc_ai.py) from the repository root with the standard library. The first command checks the five saved outputs without changing them. The second regenerates the tables.

```sh
python3 scripts/compare_hpc_ai.py --check
python3 scripts/compare_hpc_ai.py
```

The script checks the HPC bandwidth sums, compares 20 phase durations across the two AI source models, groups the GA1 savings, pairs all 18 fixed and ranked assignments, selects feasible S0 mixes and computes the two spectral checks. It uses archived data throughout. No new SST or ASTRA-SIM jobs were run for this comparison. All power and energy conclusions depend on the stated models.
