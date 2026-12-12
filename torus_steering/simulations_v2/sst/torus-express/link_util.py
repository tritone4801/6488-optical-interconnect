#!/usr/bin/env python3
"""Per-port link use from SST router statistics (link_check.sh output).
Utilisation of a port = bits sent / (port bandwidth x run time). Ports 0-5 are ring links, 7-9 express, 6 host."""
import csv, sys, collections, statistics as st
GROUP = {0: "ring", 1: "ring", 2: "ring", 3: "ring", 4: "ring", 5: "ring", 6: "host", 7: "express", 8: "express", 9: "express"}
def main(stats_csv, time_us, ring_gbps, exp_gbps):
    bits = collections.defaultdict(float)
    for r in csv.DictReader(open(stats_csv)):
        if r.get("StatisticName", "").strip() != "send_bit_count":
            continue
        sub = r.get("StatisticSubId", "").strip()
        port = int("".join(ch for ch in sub if ch.isdigit()) or -1)
        key = (r["ComponentName"].strip(), port); bits[key] = max(bits[key], float(r["Sum.u64"] if "Sum.u64" in r else r["Sum"]))  # SST may repeat a row
    bw = {"ring": ring_gbps, "express": exp_gbps}
    for g in ("ring", "express"):
        u = [b / (bw[g] * 1e9 * time_us * 1e-6) for (c, p), b in bits.items() if GROUP.get(p) == g and bw[g] > 0]
        if u:
            print(f"{g:8s} ports {len(u):4d}  mean use {100 * st.mean(u):5.1f}%  max {100 * max(u):5.1f}%  share of ports >80% busy {100 * sum(x > 0.8 for x in u) / len(u):4.1f}%")
if __name__ == "__main__":
    main(sys.argv[1], float(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4]))
