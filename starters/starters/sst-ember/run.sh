#!/bin/bash
# SST starter: Ember motifs on a 32-node Dragonfly (2 hosts/router, 4 routers/group, 4 groups).
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
OUT=${OUT:-/work/out/sst-ember}
mkdir -p "$OUT"
run() {  # name routing motif
    sst "$HERE/dragonfly.py" -- --routing "$2" --motif "$3" > "$OUT/$1.log" 2>&1
    printf '%-26s %s\n' "$1" "$(grep -m1 -o 'simulated time: .*' "$OUT/$1.log" || echo 'see log')"
}
run allreduce_minimal minimal "Allreduce iterations=10 count=8192"
run allreduce_ugal    ugal    "Allreduce iterations=10 count=8192"
run halo3d_ugal       ugal    "Halo3D iterations=10 pex=4 pey=4 pez=2 nx=64 ny=64 nz=64"
echo "Logs: $OUT"
