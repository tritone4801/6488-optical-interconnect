#!/usr/bin/env python3
"""Summarize flow_stats.csv: completed flows, flow completion times (FCT) and the time the last flow finished."""
import csv
import sys

rows = list(csv.DictReader(open(sys.argv[1])))
done = [r for r in rows if r["complete"] == "1"]
fct = sorted(float(r["fct_ns"]) for r in done)
if not fct:
    raise SystemExit(f"{len(rows)} flows, none completed")
p99 = fct[min(len(fct) - 1, int(0.99 * len(fct)))]
print(f"flows completed: {len(done)}/{len(rows)}")
print(f"FCT mean {sum(fct) / len(fct):.0f} ns, p99 {p99:.0f} ns, max {fct[-1]:.0f} ns")
print(f"last flow finished at {max(float(r['finish_ns']) for r in done):.0f} ns")
