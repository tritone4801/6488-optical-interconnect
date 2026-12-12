# SST and OCS: traffic through scheduled optical connections

## Tool and experiment

SST simulates computing systems by connecting component models, such as
processors, memory, and networks. This starter combines SST's Merlin routers
with our group's custom `reconfig` library, which supplies an optical circuit
switch (OCS), a schedule controller, and traffic-generating endpoints.

This experiment asks: **How does slot duration affect the time needed for eight
servers to exchange data with every other server?** It compares two connection
schedules with traffic timed to use each schedule. It models network transfers,
not a complete AI workload.

## Background

- A **matching** is a set of server pairs that can communicate at the same
  time. Each server has one partner in a matching.
- A **slot** is the interval for which one matching is held. Traffic starts
  after a **guard time** at the beginning of each slot.
- **All-to-all** means every server sends data to every other server. Here,
  this happens over several slots as the switch changes partners.
- A **flow** is one message from a source server to a destination server.
  **Flow completion time (FCT)** is the time from its scheduled start until
  the whole message arrives.

## What is modeled

SST reads a Python configuration script to create the simulated components and
connect them. Here, [ocs_network.py](ocs_network.py) creates eight servers, each
connected through a Merlin router to one OCS. The starter files are installed
at `/opt/e6488/starters/sst-ocs/` inside the container.

[make_inputs.py](make_inputs.py) generates **synthetic traffic** designed to
follow the connection schedule, rather than replaying a real application.
It writes two **CSV** files: text tables with comma-separated columns.

- **`schedule.csv`** specifies when each matching takes effect. For example,
  `0,7-0;1-6;2-5;3-4` connects four pairs at time 0 ns: servers 7 and 0,
  1 and 6, 2 and 5, and 3 and 4.
- **`traffic.csv`** specifies each message's start time, source, destination,
  and size. For example, `1000,7,0,32768` schedules 32,768 bytes from server 7
  to server 0 at 1,000 ns.

The generator produces seven matchings, covering every pair of servers once.
In each slot, connected pairs exchange one message in each direction. That
produces **56 flows**: each of eight servers sends to seven peers.

[run.sh](run.sh) uses these settings:

| Setting | Supplied values |
|---|---|
| Slot duration | 10,000 ns and 5,000 ns, in separate runs |
| Guard time | 1,000 ns before messages start in each slot |
| Message size | 32,768 bytes per flow |
| Router-to-OCS links | 100 Gb/s bandwidth, 50 ns link latency |
| Router buffers | 8 MB |
| Reconfiguration latency | 0 ns; matching changes take effect at the scheduled time |

The guard time delays traffic, it does not itself model an optical switching
outage. Endpoint-facing links use 10,000 Gb/s so the network links govern
transfer time. Traffic uses **raw mode**, without TCP handshakes,
acknowledgments, or congestion control.

The OCS forwards packets through the currently active connection. It does not
hold them until the requested destination becomes connected, so traffic must
fit within its connection window.

You can change the arguments in `run.sh`:

- Arguments to **`make_inputs.py`** control slot duration, guard time, message
  size, cycle count, and server count.
- Arguments to **`ocs_network.py`** control link bandwidth, link latency,
  reconfiguration latency, buffers, and server count.

Server counts must match in both commands and be even. Times are in nanoseconds;
link bandwidth is in gigabits per second (`Gb/s`). If you are interested, the
[SST configuration tutorial](https://sst-simulator.org/sst-docs/docs/guides/configuration/configTutorial)
explains how Python scripts assemble component models.

## Run inside the container

After following the main README to enter the container, run:

```bash
bash /opt/e6488/starters/sst-ocs/run.sh
```

The script generates inputs, runs SST, and prints a summary for each slot
duration. Results go to `/work/out/sst-ocs/slot_10000ns` and
`/work/out/sst-ocs/slot_5000ns`. Repeated runs overwrite files with the same
names. To save a separate run:

```bash
OUT=/work/out/ocs-baseline bash /opt/e6488/starters/sst-ocs/run.sh
```

`OUT=...` selects the output folder for this command only.

## Read the output

Saved runs of the supplied starter produced these summaries:

| Slot duration | Completed flows | Mean FCT | Last flow finished at |
|---|---:|---:|---:|
| 10,000 ns | 56/56 | 2,869 ns | 63,869 ns |
| 5,000 ns | 56/56 | 2,869 ns | 33,869 ns |

**FCT measures an individual transfer. The last finish time measures completion of the whole exchange from simulation time 0.** FCT excludes waiting before a flow's scheduled start. Shorter slots let later pairs start earlier, so the whole exchange finishes sooner even though individual transfers take about the same time. Both the connection schedule and traffic start times change.

Each slot folder contains:

| File | Contents |
|---|---|
| `schedule.csv` | Generated connection schedule |
| `traffic.csv` | Generated messages and start times |
| `flow_stats.csv` | One result row per flow |
| `router_stats.csv` | Router send-bit counters |
| `sst.log` | Network configuration and simulator messages |

For example, `flow_stats.csv` in the 5,000 ns case contains:

```text
flow_id,src,dst,size_bytes,start_ns,finish_ns,fct_ns,received_packets,expected_packets,complete
0,7,0,32768,1000,3868.81,2868.81,24,24,1
```

Flow 0 sends 32,768 bytes from server 7 to server 0. It starts at 1,000 ns and finishes at 3,868.81 ns, so `fct_ns = finish_ns - start_ns = 2868.81`. All 24 expected packets arrive, giving `complete=1`.

Always check the completion count first. If `complete=0`, the flow did not finish.
[summarize.py](summarize.py) calculates FCT statistics only for completed flows. It reports the mean, maximum, and **p99** (an upper-tail value below which about 99% of flows finish). With 56 flows, its p99 is the maximum.

## Files to inspect or edit

- [run.sh](run.sh): experiment cases and arguments passed to each script.
- [make_inputs.py](make_inputs.py): matching and traffic generation; available input options.
- [ocs_network.py](ocs_network.py): components, connections, and network options.
- [summarize.py](summarize.py): calculations behind the printed summary.
- [../../ocs-element/](../../ocs-element/): source code for our group's custom components. To change and rebuild them, see [New SST components](../../README.md#new-sst-components).

## Try one change: halve message size

If you have not already copied the starter to your persistent `/work` folder, run:

```bash
cp -r /opt/e6488/starters/sst-ocs /work/sst-ocs
```

Save a baseline:

```bash
OUT=/work/out/ocs-before bash /work/sst-ocs/run.sh
```

In your local repository, open `work/sst-ocs/run.sh` (see [Edit files](../../README.md#edit-files)). Change only `--message-bytes 32768` to `--message-bytes 16384`. Save your changes, then rerun inside the container in a separate output folder:

```bash
OUT=/work/out/ocs-after bash /work/sst-ocs/run.sh
```

Compare the summaries for the **same slot duration** before and after the edit. The number of flows and scheduled start times should stay the same. FCT should fall because each flow sends fewer bytes. It need not halve because link delays and other overheads remain. Inspect `traffic.csv` to confirm that only the message sizes changed.

## Documentation

For optional further reading:

- [SST getting started](https://sst-simulator.org/sst-docs/docs/guides/start): overview and tutorials.
- [SST configuration tutorial](https://sst-simulator.org/sst-docs/docs/guides/configuration/configTutorial): creating and connecting models.
- [Merlin network models](https://sst-simulator.org/sst-docs/docs/elements/merlin/intro): the standard SST routers used here.
- [Custom OCS source](../../ocs-element/): this repository's switch, controller, and endpoints.
