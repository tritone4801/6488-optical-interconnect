# ASTRA-sim: comparing collective communication

## Tool and experiment

ASTRA-sim models computation and communication in distributed AI systems. Given a workload and system models, it can explore how network layouts, communication algorithms, and hardware parameters affect execution time.

This starter asks: **How long does the same all-reduce operation take with
different combinations of network layout and communication algorithm?** It runs a small communication benchmark, not a complete training or inference job.

## Background

- An **NPU** here is a simulated computing device, such as an AI accelerator.
- **All-reduce** combines contributions from every device (for example, summing arrays element by element) and gives the complete result to every device. Training can use this to combine gradients. Here it uses two phases:
  - **Reduce-scatter:** combine contributions from all devices in a distributed manner, leaving each device with a different portion of the combined result
  - **All-gather:** exchange those completed portions so every device has the full result, without combining the values again.
- A [**collective algorithm**](https://astra-sim.github.io/astra-sim-docs/system-layer/collective-implementation.html) specifies how devices exchange and combine data:
  - **Ring:** pass chunks between neighbors around a logical ring, combining and forwarding them along the way.
  - **Halving/doubling:** exchange with a different partner each round, halving the data portion each device handles during reduce-scatter, then doubling the completed data each device holds during all-gather until every device has the full result.
  - **Direct:** send chunks directly to the peers responsible for combining them, then send completed chunks directly to the other devices. This is paired with a fully connected topology in this starter, allowing direct communication between every pair of devices.

The algorithm determines the communication pattern, whereas the topology determines which connections carry it. A ring algorithm and a ring topology are distinct choices.

If you are interested, the [ASTRA-sim introductory tutorial](https://astra-sim.github.io/assets/tutorials/hoti-2024/1_intro_to_distributed_ml.pdf) has diagrams of these communication patterns.

## What is modeled

ASTRA-sim comes with examples of pre-generated workload trace files in **Chakra format**. **Workload traces** describe the operations the simulator should perform and can be recorded from real applications or generated synthetically for specific experiments. [**Chakra**](https://github.com/mlcommons/chakra) is a standard format for representing computation, communication, and dependencies between operations.

In this starter, [run.sh](run.sh) loads synthetic traces from `$ASTRA_SIM/examples/workload/microbenchmarks/all_reduce`, which describe an all-reduce operation with **1 MB of input data per device**.

For optional further reading, explore the [Chakra user guide](https://github.com/mlcommons/chakra/blob/main/USER_GUIDE.md) and [ASTRA-sim workload overview](https://astra-sim.github.io/astra-sim-docs/workload-layer/overview.html).

**YAML** is a human-readable text format for storing settings as `name: value` pairs; square brackets hold lists, and `#` starts a comment. The `.yml` files in this starter's [configs/](configs/) folder describe the **network configuration** that ASTRA-sim uses. Inside the container, they are installed at `/opt/e6488/starters/astra-sim/configs/`.

You can edit these network settings:

- **`topology`:** choose `Ring`, `Switch`, or `FullyConnected`, or combine them across dimensions. For example, `[Ring, Switch]` describes a two-dimensional network with a ring dimension and a switch dimension.
- **`npus_count`:** set the number of devices along each dimension. `[4, 4]` gives 16 devices in total; `[8]` gives eight devices in one dimension.
- **`bandwidth`:** set the bandwidth for each dimension, in GB/s.
- **`latency`:** set the latency for each dimension, in ns.

The lists must have one entry per dimension. Device counts must also match the workload traces, and collective algorithms are selected separately in the `system_*.json` files. The supplied cases are:

| Case | Devices and connections | All-reduce algorithm |
|---|---|---|
| `ring_8npus_ring_allreduce` | 8 devices in a ring | Ring |
| `switch_8npus_halvingDoubling` | 8 devices through a switch | Halving/doubling |
| `fullyconnected_8npus_direct` | 8 fully connected devices | Direct |
| `ring4_switch4_16npus` | 16 devices in four groups of four; ring and switch dimensions | Ring within a group, halving/doubling across groups |

The first three network configurations use 50 GB/s bandwidth and 500 ns latency, which are model inputs. The measured output is collective completion time.
Bandwidth is specified in gigabytes per second (`GB/s`), and latency in
nanoseconds (`ns`).
The hierarchical case uses 200 GB/s and 100 ns for the ring dimension, and 50 GB/s and 1,000 ns for the switch dimension. See the [configuration files](configs/).

The default executable is `AstraSim_Analytical_Congestion_Unaware`: it uses an analytical network model without modeling contention between transfers. There is no ns-3 packet simulation or remote-memory expansion in this experiment. Both topology and algorithm change between the first three cases, the fourth also changes device count.

**Optional exploration:** a network backend determines how ASTRA-sim models communication timing. The [analytical backend](https://astra-sim.github.io/astra-sim-docs/network-backend/analytical-network-backend.html) uses mathematical models for fast estimates. The alternative [ns-3 backend](https://astra-sim.github.io/astra-sim-docs/network-backend/ns3-network-backend.html) simulates individual packets and configured network protocols, offering more detail at typically greater simulation cost. If you are interested in exploring ns-3, follow its documentation. It is not installed in the course image and requires separate setup and network configuration.

## Run inside the container

After following the main README to enter the container, run:

```bash
/opt/e6488/starters/astra-sim/run.sh
```

The script prints a summary and writes four logs to `/work/out/astra-sim`.
Repeated runs overwrite files with the same names. To save a separate run:

```bash
OUT=/work/out/astra-baseline bash /opt/e6488/starters/astra-sim/run.sh
```

## Read the output

A saved run of the supplied starter produced these device-0 completion values:

| Case | Reported cycles |
|---|---:|
| Ring, 8 devices | 64,440 |
| Switch, 8 devices | 59,168 |
| Fully connected, 8 devices | 9,240 |
| Hierarchical, 16 devices | 42,510 |

These are example results, not universal rankings of the network designs.
The configurations differ in connectivity, algorithms, and sometimes resources.

Inspect all device completion lines with:

```bash
grep 'finished,' /work/out/astra-sim/*.log
```

In `sys[0] finished, 64440 cycles`, `sys[0]` identifies device 0 and the number
is simulated completion time in the simulator's reported cycle units. It is
not the number of CPU cycles your laptop spent running the program. To assess
whole-job completion, inspect every device and take the latest completion,
rather than assuming the device-0 summary always represents every device.
Do not convert cycles to seconds using your laptop's clock frequency.

## Files to inspect or edit

- [run.sh](run.sh): workload paths, executable, case names, and output directory.
- [configs/ring_8.yml](configs/ring_8.yml) and the other YAML files: device counts,
  network dimensions, bandwidth, and latency.
- [configs/system_ring.json](configs/system_ring.json) and the other system JSON
  files: collective algorithms and scheduling settings.

The workload traces are installed with ASTRA-sim, not generated by this script.
Changing device counts requires matching traces and compatible algorithms; do
not change the YAML count alone.

## Try one change: double ring bandwidth

Copy the starter once into persistent storage, then establish a baseline:

```bash
cp -r /opt/e6488/starters/astra-sim /work/astra-sim
OUT=/work/out/astra_before bash /work/astra-sim/run.sh
```

In your local repository, open `work/astra-sim/configs/ring_8.yml` (see [Edit files](../../README.md#edit-files)). Change only `bandwidth: [ 50.0 ]` to `bandwidth: [ 100.0 ]`, save your changes, and rerun inside the container:

```bash
OUT=/work/out/astra_after bash /work/astra-sim/run.sh
grep 'sys\[0\] finished' /work/out/astra_before/ring_8npus_ring_allreduce.log /work/out/astra_after/ring_8npus_ring_allreduce.log
```

Predict a reduction in ring completion time, but not necessarily a factor of
two: latency and other modeled delays remain. The other three cases should be
unchanged because they use separate network files. This exercise isolates
bandwidth more cleanly than comparing the original four cases.

## Documentation

- [ASTRA-sim documentation](https://astra-sim.github.io/astra-sim-docs/)
- [Analytical network backend](https://github.com/astra-sim/astra-network-analytical)

