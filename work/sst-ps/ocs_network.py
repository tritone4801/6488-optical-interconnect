#!/usr/bin/env python3
"""
SST Power-Steered Optical Network Simulation (ELEN E6488).
Compares uniform-power comb links (24 Gb/s all ports) against spectrum-steered
comb links (32 Gb/s high-power comb lines on hotspot nodes; 16 Gb/s outer lines
on low-load nodes) at identical aggregate node bandwidth (24 Gb/s avg).
"""
import argparse
import os
import sys
import sst

p = argparse.ArgumentParser()
p.add_argument("--nodes", type=int, default=8)
p.add_argument("--schedule", required=True)
p.add_argument("--traffic", required=True)
p.add_argument("--out", default=".")
p.add_argument("--mode", choices=("even", "steered"), default="even")
p.add_argument("--link-latency-ns", type=float, default=50.0)
p.add_argument("--reconfig-latency-ns", type=float, default=0.0)
p.add_argument("--buffer", default="8MB")
p.add_argument("--end-time", default="500us")
args = p.parse_args(sys.argv[1:])

n = args.nodes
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

hotspot_nodes = {0, 1, n - 2, n - 1}
host_bw = "10000Gb/s"
latency = f"{args.link_latency_ns:g}ns"

# Switch total capacity matches 24 Gb/s average per port across N/2 active pairs
ocs = sst.Component("ocs", "reconfig.matching_switch")
ocs.addParams({
    "switch_id": 0,
    "state_key": "ocs0",
    "ocs_radix": n // 2,
    "port_count": n,
    "link_bw": "32Gb/s",
    "total_throughput": "128Gb/s",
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
    # Power steering assigns 32 Gb/s high-power comb lines to hotspot nodes
    # and 16 Gb/s outer comb lines to low-traffic nodes (24 Gb/s avg)
    if args.mode == "steered":
        port_gbps = 32.0 if i in hotspot_nodes else 16.0
    else:
        port_gbps = 24.0
    bw = f"{port_gbps:g}Gb/s"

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
