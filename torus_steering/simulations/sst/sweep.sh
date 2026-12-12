#!/bin/bash
# Sweep every split of 24 fibers (n_x+n_y+n_z = 12 per direction, each >= 1) for each workload.
# Output: /work/out/torus-sweep/results.csv  (workload,split,sim_time_us)
set -u
OUT=${OUT:-/work/out/torus-sweep}; mkdir -p $OUT/logs
FB=${FB:-2.667}
declare -A W
W[halo_cubic]="Halo3D iterations=4 pex=4 pey=4 pez=4 nx=64 ny=64 nz=64 computetime=0 copytime=0"
W[halo_elongX]="Halo3D iterations=4 pex=4 pey=4 pez=4 nx=32 ny=128 nz=128 computetime=0 copytime=0"
W[halo_elongZ]="Halo3D iterations=4 pex=4 pey=4 pez=4 nx=128 ny=128 nz=32 computetime=0 copytime=0"
W[fft3d]="FFT3D nx=128 ny=128 nz=128 npRow=8 iterations=2"
jobs=$OUT/jobs.txt; : > $jobs
for w in "${!W[@]}"; do
  for a in $(seq 1 10); do for b in $(seq 1 10); do c=$((12-a-b)); [ $c -ge 1 ] || continue
    echo "$w ${a}x${b}x${c}" >> $jobs; done; done
done
run1() { w=$1; s=$2; log=$OUT/logs/${w}_${s}.log
  sst /work/sst-torus/torus.py -- --fibers $s --fiber-bw $FB --motif "${W[$w]}" > $log 2>&1
  t=$(grep -oE 'simulated time: [0-9.]+ [a-z]+' $log | awk '{v=$3; u=$4; if(u=="ms")v*=1000; if(u=="s")v*=1e6; if(u=="ns")v/=1000; print v}')
  echo "$w,$s,${t:-NA}"; }
export -f run1; export OUT FB; export W_halo_cubic="${W[halo_cubic]}"
# bash can't export assoc arrays: pass motif via a lookup file
for w in "${!W[@]}"; do echo "${W[$w]}" > $OUT/motif_$w.txt; done
run2() { w=$1; s=$2; log=$OUT/logs/${w}_${s}.log
  sst /work/sst-torus/torus.py -- --fibers $s --fiber-bw $FB --motif "$(cat $OUT/motif_$w.txt)" > $log 2>&1
  t=$(grep -oE 'simulated time: [0-9.]+ [a-zµ]+' $log | awk '{v=$3; u=$4; if(u=="ms")v*=1000; if(u=="s")v*=1e6; if(u=="ns")v/=1000; print v}')
  echo "$w,$s,${t:-NA}"; }
export -f run2
echo "workload,split,sim_time_us" > $OUT/results.csv
cat $jobs | xargs -P ${PAR:-6} -L 1 bash -c 'run2 $0 $1' >> $OUT/results.csv
echo "done: $(($(wc -l < $OUT/results.csv)-1)) runs -> $OUT/results.csv"
