#!/usr/bin/env python3
"""E6488 designs E and O: an Ember motif on a 4x4x4 torus with per-dimension link bandwidth.

Each node has F fibers. The fibers are split over the six directions: n_x, n_y, n_z per direction
(2*(n_x+n_y+n_z) = F). The fibers of one direction are bonded into one link of n_d * B_fiber.
  design E: uniform split (n_x=n_y=n_z), fixed for every workload
  design O: the OCS re-splits the fibers per workload (e.g. 8/2/2 instead of 4/4/4)

  sst torus.py -- --fibers 4x4x4 --fiber-bw 5Gb/s --motif "Halo3D iterations=5 ..."
Uses the e6488.torus_bw topology (work/torus-bw), which labels ports x/y/z/host so the router
can set link_bw:x, link_bw:y, link_bw:z separately.
"""
import argparse, sys
import sst
from sst.merlin.base import *
from sst.merlin.endpoint import *
from sst.merlin.interface import *
from sst.merlin.topology import *
from sst.ember import *

p = argparse.ArgumentParser()
p.add_argument("--motif", required=True)
p.add_argument("--shape", default="4x4x4")
p.add_argument("--fibers", default="4x4x4", help="fibers per direction in X, Y, Z")
p.add_argument("--fiber-bw", type=float, default=5.0, help="Gb/s per fiber (scaled, see README)")
p.add_argument("--bw", default="", help="per-direction link bandwidth x,y,z in Gb/s (overrides --fibers)")
p.add_argument("--host-bw", type=float, default=0, help="Gb/s injection; default = total fiber I/O")
p.add_argument("--link-latency", default="20ns")
p.add_argument("--alloc", default="linear", help="rank placement: linear (compact), random (fragmented), or tornado/interleave/opposite/bitcomp/pairadj (placement.py)")
p.add_argument("--seed", type=int, default=1, help="seed for --alloc random")
p.add_argument("--stats", default="", help="write per-port router statistics (bits sent, stalls, idle) to this CSV")
args = p.parse_args(sys.argv[1:])

n = [int(x) for x in args.fibers.split("x")]
bw = [float(v) for v in args.bw.split(",")] if args.bw else [ni * args.fiber_bw for ni in n]
host = args.host_bw or 2 * sum(bw)

class topoTorusBW(topoTorus):
    def _getTopologyName(self):
        return "e6488.torus_bw"

PlatformDefinition.setCurrentPlatform("firefly-defaults")
topo = topoTorusBW()
topo.shape = args.shape
topo.width = "1x1x1"
topo.local_ports = 1
topo.link_latency = args.link_latency

router = hr_router()
router.link_bw = f"{max(bw + [host]):g}Gb/s"
router.xbar_bw = f"{4 * max(bw + [host]):g}Gb/s"
router.flit_size = "8B"
router.input_latency = "20ns"
router.output_latency = "20ns"
router.input_buf_size = "64kB"
router.output_buf_size = "64kB"
router.num_vns = 2
router.xbar_arb = "merlin.xbar_arb_lru"
topo.router = router

nif = ReorderLinkControl()
nif.link_bw = f"{host:g}Gb/s"
nif.input_buf_size = "64kB"
nif.output_buf_size = "64kB"

nodes = topo.getNumNodes()
ep = EmberMPIJob(0, nodes)
ep.network_interface = nif
ep.addMotif("Init")
ep.addMotif(args.motif)
ep.addMotif("Fini")
ep.nic.nic2host_lat = "100ns"

system = System()
system.setTopology(topo)
if args.alloc == "linear":
    system.allocateNodes(ep, "linear")
elif args.alloc == "random":
    system.allocateNodes(ep, "random", args.seed)
else:                                            # far-traffic placements, see placement.py
    sys.path.insert(0, "/work/sst-torus"); import placement
    system.allocateNodes(ep, "indexed", placement.nids(args.alloc, args.shape))
system.build()
if args.stats:                                   # per-port link use, for the express vs. ring load check
    sst.setStatisticLoadLevel(5)
    sst.setStatisticOutput("sst.statOutputCSV", {"filepath": args.stats, "separator": ","})
    sst.enableAllStatisticsForComponentType("merlin.hr_router", {"type": "sst.AccumulatorStatistic", "rate": "0ns"}, True)
# per-dimension bandwidth: pymerlin drops unknown router params, so add them to each router component
kx, ky, kz = (int(v) for v in args.shape.split("x"))
group_bw = {f"link_bw:{g}": f"{b:g}Gb/s" for g, b in zip("xyz", bw)}
group_bw["link_bw:host"] = f"{host:g}Gb/s"
for z in range(kz):
    for y in range(ky):
        for x in range(kx):
            sst.findComponentByName(f"rtr_{x}x{y}x{z}").addParams(group_bw)
print(f"[torus_bw] {nodes} nodes, fibers/dir={args.fibers if not args.bw else '-'}, link bw x/y/z={bw[0]:g}/{bw[1]:g}/{bw[2]:g} Gb/s, "
      f"host={host:g} Gb/s, motif: {args.motif}")
