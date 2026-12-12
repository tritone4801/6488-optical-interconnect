#!/usr/bin/env python3
"""
64-Node 4x4x4 3D Torus Simulation (ELEN E6488 Proposal Topology).
Runs Ember Halo3D and FFT3D motifs on a 4x4x4 Merlin Torus.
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
p.add_argument("--motif", default="Halo3D iterations=4 pex=4 pey=4 pez=4 nx=64 ny=64 nz=64")
p.add_argument("--link-bw", default="20GB/s", help="Per-direction bandwidth (20GB/s = 160Gb/s -> 960Gb/s total)")
p.add_argument("--link-latency", default="20ns")
p.add_argument("--buf-size", default="64kB")
args = p.parse_args(sys.argv[1:])

PlatformDefinition.setCurrentPlatform("firefly-defaults")

topo = topoTorus()
topo.shape = "4x4x4"
topo.width = "1x1x1"
topo.local_ports = 1
topo.link_latency = args.link_latency

router = hr_router()
router.link_bw = args.link_bw
router.xbar_bw = args.link_bw
router.flit_size = "8B"
router.input_latency = "20ns"
router.output_latency = "20ns"
router.input_buf_size = args.buf_size
router.output_buf_size = args.buf_size
router.num_vns = 1
router.xbar_arb = "merlin.xbar_arb_lru"
topo.router = router

networkif = ReorderLinkControl()
networkif.link_bw = args.link_bw
networkif.input_buf_size = args.buf_size
networkif.output_buf_size = args.buf_size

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
print(f"[torus_64] {nodes} nodes (4x4x4), bw={args.link_bw}, lat={args.link_latency}, buf={args.buf_size}, motif: {args.motif}")
