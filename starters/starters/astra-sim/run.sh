#!/bin/bash
# ASTRA-sim starter: a 1 MB all-reduce on three 8-NPU networks (ring, switch, fully connected)
# and on a 16-NPU two-level network (rings joined by a switch), with the analytical backend.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
OUT=${OUT:-/work/out/astra-sim}
mkdir -p "$OUT"
EX=$ASTRA_SIM/examples/workload/microbenchmarks/all_reduce
MEM=$ASTRA_SIM/examples/remote_memory/analytical/no_memory_expansion.json
BIN=${BIN:-AstraSim_Analytical_Congestion_Unaware}

run() {  # name workload system network
    "$BIN" --workload-configuration="$2" --system-configuration="$3" \
           --remote-memory-configuration="$MEM" --network-configuration="$4" > "$OUT/$1.log" 2>&1
    printf '%-34s %s\n' "$1" "$(grep -m1 -o 'sys\[0\] finished, [0-9]* cycles' "$OUT/$1.log" || echo 'see log')"
}

run ring_8npus_ring_allreduce             "$EX/8npus_1MB/all_reduce"  "$HERE/configs/system_ring.json"            "$HERE/configs/ring_8.yml"
run switch_8npus_halvingDoubling          "$EX/8npus_1MB/all_reduce"  "$HERE/configs/system_halvingDoubling.json" "$HERE/configs/switch_8.yml"
run fullyconnected_8npus_direct           "$EX/8npus_1MB/all_reduce"  "$HERE/configs/system_direct.json"          "$HERE/configs/fullyconnected_8.yml"
run ring4_switch4_16npus                  "$EX/16npus_1MB/all_reduce" "$HERE/configs/system_ring_halvingDoubling.json" "$HERE/configs/ring4_switch4_16.yml"
echo "Logs: $OUT"
