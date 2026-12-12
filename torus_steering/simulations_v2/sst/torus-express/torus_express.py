#!/usr/bin/env python3
"""E6488 v2: an Ember motif on a 4x4x4 torus with optical-bypass (express) links.

Each router has the six torus links plus one express link per dimension to the router two hops away
(a lightpath passing one intermediate node). Bandwidths are per link, per group:
  --bw x,y,z      torus links (each of the two directions of a dimension gets this)
  --ebw ex,ey,ez  express links (one per dimension)
A node's total link bandwidth is 2*(x+y+z) + (ex+ey+ez); sweeps keep it fixed so express bandwidth is
taken from the torus links. --ebw 0,0,0 is not allowed (use torus.py for the plain torus).

  sst torus_express.py -- --bw 5,5,5 --ebw 1.6,1.6,1.6 --motif "FFT3D nx=128 ny=128 nz=128 npRow=8 iterations=2"
Uses the e6488.torus_express topology (work/torus-express).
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
p.add_argument("--ebw", required=True, help="express link bandwidth ex,ey,ez in Gb/s")
p.add_argument("--host-bw", type=float, default=0, help="Gb/s injection; default = total fiber I/O")
p.add_argument("--link-latency", default="20ns")
p.add_argument("--alloc", default="linear", help="rank placement: linear (compact), random (fragmented), or tornado/interleave/opposite/bitcomp/pairadj (placement.py)")
p.add_argument("--seed", type=int, default=1, help="seed for --alloc random")
p.add_argument("--stats", default="", help="write per-port router statistics (bits sent, stalls, idle) to this CSV")
args = p.parse_args(sys.argv[1:])

n = [int(x) for x in args.fibers.split("x")]
bw = [float(v) for v in args.bw.split(",")] if args.bw else [ni * args.fiber_bw for ni in n]
ebw = [float(v) for v in args.ebw.split(",")]
assert min(ebw) > 0, "express bandwidth must be > 0 (use torus.py for the plain torus)"
host = args.host_bw or 2 * sum(bw) + sum(ebw)

class topoTorusExpress(topoTorus):
    """topoTorus plus one express link per dimension (ports 7, 8, 9; host stays on port 6)."""
    def _getTopologyName(self):
        return "e6488.torus_express"

    def _build_impl(self, endpoint):
        if self.host_link_latency is None:
            self.host_link_latency = self.link_latency
        k = self._dim_size
        links = {}
        def link(name):
            if name not in links:
                links[name] = sst.Link(name)
            return links[name]
        for i in range(k[0] * k[1] * k[2]):
            me = self._idToLoc(i)
            loc = self._formatShape(me)
            rtr = self._instanceRouter(10, i)
            topology = rtr.setSubComponent(self.router.getTopologySlotName(), self._getTopologyName())
            self._applyStatisticsSettings(topology)
            topology.addParams(self._getGroupParams("main"))
            for dim in range(3):
                nb = me[:]; nb[dim] = (me[dim] + 1) % k[dim]
                rtr.addLink(link("link_%s_%s_0" % (loc, self._formatShape(nb))), "port%d" % (2 * dim), self.link_latency)
                nb = me[:]; nb[dim] = (me[dim] - 1) % k[dim]
                rtr.addLink(link("link_%s_%s_0" % (self._formatShape(nb), loc)), "port%d" % (2 * dim + 1), self.link_latency)
                far = me[:]; far[dim] = (me[dim] + k[dim] // 2) % k[dim]
                a, b = sorted([loc, self._formatShape(far)])
                rtr.addLink(link("express_%d_%s_%s" % (dim, a, b)), "port%d" % (7 + dim), self.link_latency)
            (ep, port_name) = endpoint.build(i, {})
            if ep:
                nic = sst.Link("nic_%d_0" % i)
                nic.connect((ep, port_name, self.host_link_latency), (rtr, "port6", self.host_link_latency))

PlatformDefinition.setCurrentPlatform("firefly-defaults")
topo = topoTorusExpress()
topo.shape = args.shape
topo.width = "1x1x1"
topo.local_ports = 1
topo.link_latency = args.link_latency

router = hr_router()
router.link_bw = f"{max(bw + ebw + [host]):g}Gb/s"
router.xbar_bw = f"{4 * max(bw + ebw + [host]):g}Gb/s"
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
group_bw.update({f"link_bw:e{g}": f"{b:g}Gb/s" for g, b in zip("xyz", ebw)})
group_bw["link_bw:host"] = f"{host:g}Gb/s"
for z in range(kz):
    for y in range(ky):
        for x in range(kx):
            sst.findComponentByName(f"rtr_{x}x{y}x{z}").addParams(group_bw)
print(f"[torus_express] {nodes} nodes, link bw x/y/z={bw[0]:g}/{bw[1]:g}/{bw[2]:g}, express={ebw[0]:g}/{ebw[1]:g}/{ebw[2]:g} Gb/s, "
      f"host={host:g} Gb/s, motif: {args.motif}")
