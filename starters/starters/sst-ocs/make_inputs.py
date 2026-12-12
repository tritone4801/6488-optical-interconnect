#!/usr/bin/env python3
"""Inputs for the OCS starter: a rotor circuit schedule and the traffic it carries.

schedule.csv  time_ns,matching    One circuit map per slot. A matching lists pairs "a-b;c-d;...".
                                  The N-1 maps of a round-robin rotor connect every pair once per cycle.
traffic.csv   time_ns,src,dst,size_bytes
                                  In each slot, every connected pair exchanges one message in each direction,
                                  sent guard_ns after the slot starts.

The switch forwards each packet to whichever port is connected at that moment, so a flow must be
sent while its circuit is up and must finish before the next slot starts.
"""
import argparse
import os


def rotor_matchings(n):
    """N-1 perfect matchings of n nodes (round-robin tournament); every pair appears exactly once."""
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
p.add_argument("--slot-ns", type=float, default=10000.0, help="time each circuit map is held")
p.add_argument("--guard-ns", type=float, default=1000.0, help="idle time after each switch before sending")
p.add_argument("--cycles", type=int, default=1, help="rotor cycles (each cycle has nodes-1 slots)")
p.add_argument("--message-bytes", type=int, default=65536)
p.add_argument("--link-bw-gbps", type=float, default=100.0, help="only used to warn if a message cannot fit in a slot")
p.add_argument("--out", default=".")
a = p.parse_args()

os.makedirs(a.out, exist_ok=True)
matchings = rotor_matchings(a.nodes)
send_ns = a.message_bytes * 8 / a.link_bw_gbps
if a.guard_ns + send_ns >= a.slot_ns:
    print(f"warning: guard ({a.guard_ns:g} ns) + message time ({send_ns:.0f} ns) does not fit in a {a.slot_ns:g} ns slot")

with open(os.path.join(a.out, "schedule.csv"), "w") as s, open(os.path.join(a.out, "traffic.csv"), "w") as t:
    s.write("time_ns,matching\n")
    t.write("time_ns,src,dst,size_bytes\n")
    for slot in range(a.cycles * (a.nodes - 1)):
        start = slot * a.slot_ns
        pairs = matchings[slot % (a.nodes - 1)]
        s.write(f"{start:.0f},{';'.join(f'{x}-{y}' for x, y in pairs)}\n")
        for x, y in pairs:
            t.write(f"{start + a.guard_ns:.0f},{x},{y},{a.message_bytes}\n")
            t.write(f"{start + a.guard_ns:.0f},{y},{x},{a.message_bytes}\n")
print(f"{a.nodes} nodes, {a.cycles * (a.nodes - 1)} slots of {a.slot_ns:g} ns -> {a.out}/schedule.csv, {a.out}/traffic.csv")
