#!/bin/bash
# SST OCS starter: an all-to-all exchange among 8 servers through one optical circuit switch that
# cycles through 7 circuit maps (a rotor). Run twice: 10 us slots with 1 us guard, and 5 us slots.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
OUT=${OUT:-/work/out/sst-ocs}
for slot in 10000 5000; do
    D="$OUT/slot_${slot}ns"
    mkdir -p "$D"
    python3 "$HERE/make_inputs.py" --nodes 8 --slot-ns "$slot" --guard-ns 1000 --message-bytes 32768 --out "$D"
    sst "$HERE/ocs_network.py" -- --nodes 8 --schedule "$D/schedule.csv" --traffic "$D/traffic.csv" --out "$D" > "$D/sst.log" 2>&1
    echo "== slot ${slot} ns"
    python3 "$HERE/summarize.py" "$D/flow_stats.csv"
done
echo "Outputs: $OUT"
