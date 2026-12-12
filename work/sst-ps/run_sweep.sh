#!/bin/bash
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
OUT="/work/out/sst-power-steering"
mkdir -p "$OUT"

echo "mode,hotspot_ratio,reconfig_ns,completed,mean_fct_ns,p99_fct_ns,max_fct_ns,makespan_ns" > "$OUT/sweep_summary.csv"

for skew in 1 2 4 8; do
  for reconfig in 0 1000 5000; do
    for mode in even steered; do
      D="$OUT/${mode}_skew${skew}_reconfig${reconfig}"
      mkdir -p "$D"
      python3 "$HERE/make_inputs.py" --nodes 8 --slot-ns 60000 --guard-ns $((reconfig + 500)) --base-bytes 16384 --hotspot-ratio "$skew" --out "$D"
      sst "$HERE/ocs_network.py" -- --nodes 8 --mode "$mode" --reconfig-latency-ns "$reconfig" --schedule "$D/schedule.csv" --traffic "$D/traffic.csv" --out "$D" > "$D/sst.log" 2>&1
      
      python3 -c "
import csv
rows = list(csv.DictReader(open('$D/flow_stats.csv')))
done = [r for r in rows if r['complete'] == '1']
fct = sorted(float(r['fct_ns']) for r in done)
p99 = fct[min(len(fct)-1, int(0.99*len(fct)))] if fct else 0
makespan = max(float(r['finish_ns']) for r in done) if done else 0
print(f'$mode,$skew,$reconfig,{len(done)}/{len(rows)},{sum(fct)/len(fct):.1f},{p99:.1f},{fct[-1]:.1f},{makespan:.1f}')
" >> "$OUT/sweep_summary.csv"
    done
  done
done

cat "$OUT/sweep_summary.csv"
