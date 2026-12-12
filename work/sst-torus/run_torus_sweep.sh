#!/bin/bash
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
OUT="/work/out/sst-torus-64"
mkdir -p "$OUT"

echo "workload,link_bw,link_lat,buf_size,sim_time_raw" > "$OUT/torus_summary.csv"

run_case() {
  local name="$1"
  local motif="$2"
  local bw="$3"
  local lat="$4"
  local buf="$5"
  local log="$OUT/${name}.log"
  sst "$HERE/torus_64.py" -- --motif "$motif" --link-bw "$bw" --link-latency "$lat" --buf-size "$buf" > "$log" 2>&1
  local t=$(grep -m1 -o 'simulated time: .*' "$log" | sed 's/simulated time: //')
  echo "$name,$bw,$lat,$buf,$t" >> "$OUT/torus_summary.csv"
  printf '%-34s %s\n' "$name" "$t"
}

# 1. Proposal 960 Gb/s baseline (20GB/s = 160Gb/s per port) across all 4 workloads
run_case "halo_cubic_960G"   "Halo3D iterations=4 pex=4 pey=4 pez=4 nx=64 ny=64 nz=64"    "1.25GB/s" "20ns" "64kB"
run_case "halo_elongX_960G"  "Halo3D iterations=4 pex=4 pey=4 pez=4 nx=32 ny=128 nz=128"  "1.25GB/s" "20ns" "64kB"
run_case "halo_elongZ_960G"  "Halo3D iterations=4 pex=4 pey=4 pez=4 nx=128 ny=128 nz=32"  "1.25GB/s" "20ns" "64kB"
run_case "fft3d_960G"        "FFT3D iterations=2 nx=128 ny=128 nz=128 npRow=8"            "1.25GB/s" "20ns" "64kB"

# 2. Steered-port bandwidth comparison (32GB/s = 256Gb/s on saturated dimension)
run_case "halo_cubic_steered"  "Halo3D iterations=4 pex=4 pey=4 pez=4 nx=64 ny=64 nz=64"   "2.0GB/s" "20ns" "64kB"
run_case "halo_elongX_steered" "Halo3D iterations=4 pex=4 pey=4 pez=4 nx=32 ny=128 nz=128" "2.0GB/s" "20ns" "64kB"
run_case "halo_elongZ_steered" "Halo3D iterations=4 pex=4 pey=4 pez=4 nx=128 ny=128 nz=32" "2.0GB/s" "20ns" "64kB"
run_case "fft3d_steered"       "FFT3D iterations=2 nx=128 ny=128 nz=128 npRow=8"           "2.0GB/s" "20ns" "64kB"

# 3. Sensitivity sweep: Link Latency (100ns) & Buffer Size (16kB) on Elongated-X Halo
run_case "halo_elongX_lat100ns" "Halo3D iterations=4 pex=4 pey=4 pez=4 nx=32 ny=128 nz=128" "2.0GB/s" "100ns" "64kB"
run_case "halo_elongX_buf16kB"  "Halo3D iterations=4 pex=4 pey=4 pez=4 nx=32 ny=128 nz=128" "2.0GB/s" "20ns"  "16kB"

echo "Saved summary to $OUT/torus_summary.csv"
