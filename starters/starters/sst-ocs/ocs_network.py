#!/usr/bin/env python3
"""SST starter: N servers connected through one optical circuit switch (reconfig.matching_switch).

Each server has a Merlin router with two ports: port 0 goes to the OCS, port 1 to the server's endpoint.
The OCS connects router ports in pairs (a matching); reconfig.matching_schedule_controller changes the
matching at the times listed in the schedule file. Endpoints replay the flows in the traffic file and
write one line per flow (start, finish, flow completion time) to flow_stats.csv.

  sst ocs_network.py -- --nodes 8 --schedule schedule.csv --traffic traffic.csv --out results/
"""
import argparse
import os
import sys

import sst

p = argparse.ArgumentParser()
p.add_argument("--nodes", type=int, required=True)
p.add_argument("--schedule", required=True)
p.add_argument("--traffic", required=True)
p.add_argument("--out", default=".")
p.add_argument("--link-bw-gbps", type=float, default=100.0)
p.add_argument("--link-latency-ns", type=float, default=50.0, help="router-to-OCS link latency")
p.add_argument("--reconfig-latency-ns", type=float, default=0.0,
               help="delay between a schedule entry and the new matching taking effect")
p.add_argument("--buffer", default="8MB")
p.add_argument("--end-time", default="1s", help="upper bound; the run ends when every flow completes")
args = p.parse_args(sys.argv[1:])

n = args.nodes
if n < 2 or n % 2:
    raise SystemExit("--nodes must be even and at least 2")
out = os.path.abspath(args.out)
os.makedirs(out, exist_ok=True)


def first_matching(path, radix):
    for raw in open(path):
        line = raw.split("#", 1)[0].strip()
        if not line or line.lower().startswith("time"):
            continue
        peers = [-1] * radix
        for pair in line.split(",", 1)[1].split(";"):
            x, y = (int(v) for v in pair.split("-"))
            peers[x], peers[y] = y, x
        return peers
    raise SystemExit(f"{path}: empty schedule")


bw = f"{args.link_bw_gbps:g}Gb/s"
host_bw = "10000Gb/s"            # 100x the network links, so the endpoint link never limits the run
latency = f"{args.link_latency_ns:g}ns"

ocs = sst.Component("ocs", "reconfig.matching_switch")
ocs.addParams({
    "switch_id": 0,
    "state_key": "ocs0",
    "ocs_radix": n // 2,
    "port_count": n,
    "link_bw": bw,
    "total_throughput": f"{args.link_bw_gbps * n / 2:g}Gb/s",
    "initial_matching": ",".join(str(x) for x in first_matching(args.schedule, n)),
    "peer_router_ids": ",".join(str(i) for i in range(n)),
    "peer_router_ports": ",".join("0" for _ in range(n)),
})
controller = sst.Component("ocs_controller", "reconfig.matching_schedule_controller")
controller.addParams({
    "state_key": "ocs0",
    "schedule_file": os.path.abspath(args.schedule),
    "ocs_radix": n // 2,
    "port_count": n,
    "reconfiguration_latency_ns": args.reconfig_latency_ns,
})

for i in range(n):
    rtr = sst.Component(f"rtr{i}", "merlin.hr_router")
    rtr.addParams({
        "id": i, "num_ports": 2, "flit_size": "8B", "link_bw": bw, "xbar_bw": bw,
        "input_latency": "0ns", "output_latency": "0ns",
        "input_buf_size": args.buffer, "output_buf_size": args.buffer,
        "num_vns": 1, "xbar_arb": "merlin.xbar_arb_lru",
        "link_bw:switch": bw, "link_bw:host": host_bw,
    })
    topo = rtr.setSubComponent("topology", "reconfig.matching_switch_endpoint")
    topo.addParams({
        "custom.num_ports": 2, "custom.num_endpoints": n, "custom.endpoint_port_start": 1,
        "custom.local_endpoint_id_start": i, "custom.switch_port": 0,
    })
    sst.Link(f"rtr{i}_ocs").connect((rtr, "port0", latency), (ocs, f"p{i}", latency))

    ep = sst.Component(f"server{i}", "reconfig.segmented_trace_endpoint")
    ep.addParams({
        "id": i, "num_peers": n, "trace_file": os.path.abspath(args.traffic),
        "link_bw": host_bw, "buffer_size": args.buffer, "transport_mode": "raw",
        "end_when_all_flows_complete": "true", "end_time": args.end_time,
        "flow_stats": os.path.join(out, "flow_stats.csv"), "flow_stats_writer_id": "0",
    })
    nic = ep.setSubComponent("networkIF", "merlin.linkcontrol")
    nic.addParams({"link_bw": host_bw, "input_buf_size": args.buffer, "output_buf_size": args.buffer,
                   "port_name": "rtr", "vn_remap": 0})
    sst.Link(f"server{i}_rtr{i}").connect((nic, "rtr_port", "0ns"), (rtr, "port1", "0ns"))

sst.setStatisticLoadLevel(7)
sst.setStatisticOutput("sst.statOutputCSV", {"filepath": os.path.join(out, "router_stats.csv"), "separator": ","})
sst.enableStatisticForComponentType("merlin.hr_router", "send_bit_count", {"type": "sst.AccumulatorStatistic", "rate": "0ns"})
print(f"[ocs_network] {n} servers, one OCS, link {bw}, latency {latency}, schedule {args.schedule}")
