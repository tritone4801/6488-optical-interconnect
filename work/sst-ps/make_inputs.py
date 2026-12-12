#!/usr/bin/env python3
"""
Power-Steered SST Traffic & Schedule Generator (ELEN E6488).
Generates rotor matchings and skewed workloads where bottlenecked hotspot pairs
carry heavier traffic (modeling CP/W & TP rings) than lightly loaded pairs.
"""
import argparse
import os

def rotor_matchings(n):
    if n < 2 or n % 2:
        raise SystemExit("--nodes must be even and at least 2")
    others = list(range(n - 1))
    rounds = []
    for r in range(n - 1):
        pairs = [(n - 1, others[r])]
        for k in range(1, n // 2):
            pairs.append((others[(r + k) % (n - 1)], others[(r - k) % (n - 1)]))
        rounds.append(pairs)
    return rounds

p = argparse.ArgumentParser()
p.add_argument("--nodes", type=int, default=8)
p.add_argument("--slot-ns", type=float, default=15000.0)
p.add_argument("--guard-ns", type=float, default=500.0)
p.add_argument("--cycles", type=int, default=1)
p.add_argument("--base-bytes", type=int, default=16384, help="message size for non-hotspot pairs")
p.add_argument("--hotspot-ratio", type=float, default=4.0, help="traffic multiplier on saturated pairs (nodes 0,1,6,7)")
p.add_argument("--out", default=".")
a = p.parse_args()

os.makedirs(a.out, exist_ok=True)
matchings = rotor_matchings(a.nodes)
hotspot_nodes = {0, 1, a.nodes - 2, a.nodes - 1}

with open(os.path.join(a.out, "schedule.csv"), "w") as s, open(os.path.join(a.out, "traffic.csv"), "w") as t:
    s.write("time_ns,matching\n")
    t.write("time_ns,src,dst,size_bytes\n")
    for slot in range(a.cycles * (a.nodes - 1)):
        start = slot * a.slot_ns
        pairs = matchings[slot % (a.nodes - 1)]
        s.write(f"{start:.0f},{';'.join(f'{x}-{y}' for x, y in pairs)}\n")
        for x, y in pairs:
            is_hot = (x in hotspot_nodes) and (y in hotspot_nodes)
            msg_bytes = int(a.base_bytes * (a.hotspot_ratio if is_hot else 1.0))
            t.write(f"{start + a.guard_ns:.0f},{x},{y},{msg_bytes}\n")
            t.write(f"{start + a.guard_ns:.0f},{y},{x},{msg_bytes}\n")
