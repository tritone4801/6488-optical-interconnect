# SST and Ember: communication on a Dragonfly network

## Tool and experiment

SST simulates computing systems by connecting models of components such as processors, memory, and networks. Its **SST Elements** libraries supply these models. This starter uses three of them:

- **Ember** generates communication patterns representative of parallel applications.
- **Firefly** models the communication stack, including network interfaces.
- **Merlin** models the routers and network connections carrying the traffic.

This experiment asks: **How does routing affect all-reduce completion time on a Dragonfly network?** It also runs a halo-exchange workload to demonstrate a different application communication pattern.

## Background

- A **rank** is a participant in a parallel application. Here, each simulated host runs one rank, giving 32 ranks in total.
- A **motif** is a small model of an application's communication pattern. Ember generates operations from the motif's settings.
- **All-reduce** combines contributions from every rank and gives the complete result to every rank.
- **Halo exchange** transfers boundary data between neighboring regions of a partitioned problem. For example, each rank in a 3D heat simulation needs boundary values from the regions next to it before updating its own region.
- **Minimal routing** takes a shortest route. **UGAL** chooses between minimal and nonminimal routes using congestion information. A longer route can avoid busy links, but adds hops.

## What is modeled

SST uses a **Python configuration script** to create component models, set their parameters, and connect them with simulated links. This starter's configuration is [dragonfly.py](dragonfly.py), installed at `/opt/e6488/starters/sst-ember/dragonfly.py` inside the container.

It builds a Dragonfly network with **4 groups, 4 routers per group, and 2 hosts per router**, for 32 hosts in total. The defaults include 25 GB/s link bandwidth, 20 ns link latency, and 32 kB router input and output buffers. Router processing and network-interface delays are also modeled.

[run.sh](run.sh) runs these three cases:

| Log file | Routing | Workload |
|---|---|---|
| `allreduce_minimal.log` | Minimal | 10 all-reduce iterations; 8,192 doubles per rank |
| `allreduce_ugal.log` | UGAL | The same all-reduce workload |
| `halo3d_ugal.log` | UGAL | 10 Halo3D iterations; a `4 × 4 × 2` rank grid, with a `64 × 64 × 64` region per rank |

Each double is an eight-byte value, so the all-reduce input is **65,536 bytes per rank**. The total traffic depends on how the collective exchanges those inputs. For Halo3D, `pex`, `pey`, and `pez` specify the rank grid; `nx`, `ny`, and `nz` specify the dimensions of each rank's local region.

The configuration accepts command-line settings, including:

- **`--routing`:** `minimal`, `valiant`, `ugal`, or `adaptive-local`.
- **`--motif`:** the communication pattern and its parameters, such as `"Allreduce iterations=10 count=8192"`.
- **`--link-bw` and `--link-latency`:** values with units, such as `25GB/s` and `20ns`.
- **`--hosts-per-router`, `--routers-per-group`, `--groups`, and `--global-links`:** Dragonfly size and connectivity. For Halo3D, keep `pex × pey × pez` equal to the total number of hosts.

## Run inside the container

After following the main README to enter the container, run:

```bash
/opt/e6488/starters/sst-ember/run.sh
```

The script prints a completion summary for each case and saves the three logs
in `/work/out/sst-ember`. To keep another run separate:

```bash
OUT=/work/out/ember-baseline bash /opt/e6488/starters/sst-ember/run.sh
```

`OUT=...` selects the output folder for that command. Reusing a folder overwrites
logs with the same names.

## Read the output

Extract the timing lines from all three logs:

```bash
grep -E 'Allreduce:|simulated time:' /work/out/sst-ember/*.log
```

`grep` prints matching lines and labels them with their log filenames. A saved
minimal-routing run contains:

```text
Allreduce: ranks 32, loop 10, 8192 double(s), latency 142.811 us
Simulation is complete, simulated time: 1.4993 ms
```

- **`ranks 32`, `loop 10`, `8192 double(s)`:** the participants, iteration count, and input size per rank.
- **`latency 142.811 us`:** the average time per all-reduce iteration, in microseconds, for this workload.
- **`simulated time: 1.4993 ms`:** the duration of the entire simulated run, including all iterations and initialization/finalization events.

Saved results for the supplied cases are:

| Case | All-reduce latency | Total simulated time |
|---|---:|---:|
| All-reduce, minimal | 142.811 µs | 1.4993 ms |
| All-reduce, UGAL | 143.495 µs | 1.50511 ms |
| Halo3D, UGAL | Not reported | 7.7164 ms |

Compare the two all-reduce cases to examine routing: UGAL is slightly slower for this workload and configuration. Halo3D prints per-rank progress messages and the total simulated time. Its workload differs, so comparing its time with all-reduce does not establish which routing method is better.

## Files to inspect or edit

- [run.sh](run.sh): the three cases, motif parameters, routing choices, and log names.
- [dragonfly.py](dragonfly.py): network settings, router buffers and delays, and the code connecting Ember, Firefly, and Merlin.

To list the configuration script’s available options, run: 
`sst /opt/e6488/starters/sst-ember/dragonfly.py -- --help`.

## Try one change: double network bandwidth

Copy the starter into `/work` so your files persist outside the container:

```bash
cp -r /opt/e6488/starters/sst-ember /work/sst-ember
mkdir -p /work/out/ember-bandwidth
```

Run the same all-reduce workload at 25 GB/s and 50 GB/s, keeping routing and
message size unchanged:

```bash
sst /work/sst-ember/dragonfly.py -- --routing minimal --link-bw 25GB/s --motif "Allreduce iterations=10 count=8192" > /work/out/ember-bandwidth/before.log 2>&1
sst /work/sst-ember/dragonfly.py -- --routing minimal --link-bw 50GB/s --motif "Allreduce iterations=10 count=8192" > /work/out/ember-bandwidth/after.log 2>&1
grep -E 'Allreduce:|simulated time:' /work/out/ember-bandwidth/*.log
```

The `--` separates SST's options from the configuration script's options. Quotes keep the motif name and settings together. `> ... 2>&1` saves output and errors to the named log; the final command displays the timing lines from both logs.

Does doubling bandwidth halve the all-reduce latency? Transfers can become faster, but link latency and other modeled delays remain. In this script, `--link-bw` sets link, router-crossbar, and network-interface bandwidth together.

## Documentation

For optional further reading:

- [SST getting started](https://sst-simulator.org/sst-docs/docs/guides/start)
- [How SST configurations work](https://sst-simulator.org/sst-docs/docs/guides/configuration/configTutorial)
- [Ember motifs](https://sst-simulator.org/sst-docs/docs/elements/ember/intro),
  [Firefly](https://sst-simulator.org/sst-docs/docs/elements/firefly/intro), and
  [Merlin](https://sst-simulator.org/sst-docs/docs/elements/merlin/intro)
