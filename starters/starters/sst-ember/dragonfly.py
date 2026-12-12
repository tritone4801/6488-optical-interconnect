#!/usr/bin/env python3
"""SST starter: an Ember MPI motif on a Merlin Dragonfly network.

  sst dragonfly.py -- --routing ugal --motif "Allreduce iterations=10 count=8192"
"""
import argparse
import sys

import sst
from sst.merlin.base import *
from sst.merlin.endpoint import *
from sst.merlin.interface import *
from sst.merlin.topology import *
from sst.ember import *

p = argparse.ArgumentParser()
p.add_argument("--motif", default="Allreduce iterations=10 count=8192",
               help='Ember motif and its arguments, e.g. "Halo3D iterations=10 pex=4 pey=4 pez=2 nx=64 ny=64 nz=64"')
p.add_argument("--routing", default="ugal", help="minimal, valiant, ugal or adaptive-local")
p.add_argument("--hosts-per-router", type=int, default=2)
p.add_argument("--routers-per-group", type=int, default=4)
p.add_argument("--global-links", type=int, default=2, help="global links per router")
p.add_argument("--groups", type=int, default=4)
p.add_argument("--link-bw", default="25GB/s")
p.add_argument("--link-latency", default="20ns")
args = p.parse_args(sys.argv[1:])

PlatformDefinition.setCurrentPlatform("firefly-defaults")

topo = topoDragonFly()
topo.hosts_per_router = args.hosts_per_router
topo.routers_per_group = args.routers_per_group
topo.intergroup_links = args.global_links
topo.num_groups = args.groups
topo.algorithm = args.routing
topo.link_latency = args.link_latency

router = hr_router()
router.link_bw = args.link_bw
router.xbar_bw = args.link_bw
router.flit_size = "8B"
router.input_latency = "20ns"
router.output_latency = "20ns"
router.input_buf_size = "32kB"
router.output_buf_size = "32kB"
router.num_vns = 1
router.xbar_arb = "merlin.xbar_arb_lru"
topo.router = router

networkif = ReorderLinkControl()
networkif.link_bw = args.link_bw
networkif.input_buf_size = "32kB"
networkif.output_buf_size = "32kB"

nodes = topo.getNumNodes()
ep = EmberMPIJob(0, nodes)
ep.network_interface = networkif
ep.addMotif("Init")
ep.addMotif(args.motif)
ep.addMotif("Fini")
ep.nic.nic2host_lat = "100ns"

system = System()
system.setTopology(topo)
system.allocateNodes(ep, "linear")
system.build()
print(f"[dragonfly] {nodes} nodes, routing={args.routing}, motif: {args.motif}")
