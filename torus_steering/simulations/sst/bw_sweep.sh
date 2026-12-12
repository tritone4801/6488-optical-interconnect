#!/bin/bash
# Per-direction bandwidth grid for each workload (bandwidths in REAL Gb/s per direction; SST runs at 1/16 scale).
# Output: $OUT/results.csv  workload,bx,by,bz,sim_time_us
set -u
OUT=${OUT:-/work/out/bw-sweep}; mkdir -p $OUT/logs
SCALE=16
G="32 64 96 128 160 192 224 256 320 384"
echo "Halo3D iterations=4 pex=4 pey=4 pez=4 nx=64 ny=64 nz=64 computetime=0 copytime=0" > $OUT/motif_halo_cubic.txt
echo "Halo3D iterations=4 pex=4 pey=4 pez=4 nx=32 ny=128 nz=128 computetime=0 copytime=0" > $OUT/motif_halo_elongX.txt
echo "Halo3D iterations=4 pex=4 pey=4 pez=4 nx=128 ny=128 nz=32 computetime=0 copytime=0" > $OUT/motif_halo_elongZ.txt
echo "FFT3D nx=128 ny=128 nz=128 npRow=8 iterations=2" > $OUT/motif_fft3d.txt
jobs=$OUT/jobs.txt; : > $jobs
for w in halo_cubic halo_elongX halo_elongZ fft3d; do for x in $G; do for y in $G; do for z in $G; do
  echo "$w $x $y $z" >> $jobs; done; done; done; done
run() { w=$1; x=$2; y=$3; z=$4; log=$OUT/logs/${w}_${x}_${y}_${z}.log
  bw=$(awk -v a=$x -v b=$y -v c=$z -v s=$SCALE 'BEGIN{printf "%g,%g,%g", a/s, b/s, c/s}')
  sst /work/sst-torus/torus.py -- --bw $bw --motif "$(cat $OUT/motif_$w.txt)" > $log 2>&1
  t=$(grep -oE 'simulated time: [0-9.]+ [a-zµ]+' $log | awk '{v=$3; u=$4; if(u=="ms")v*=1000; if(u=="s")v*=1e6; if(u=="ns")v/=1000; print v}')
  echo "$w,$x,$y,$z,${t:-NA}"; rm -f $log; }
export -f run; export OUT SCALE
echo "workload,bx,by,bz,sim_time_us" > $OUT/results.csv
cat $jobs | xargs -P ${PAR:-10} -L 1 bash -c 'run $0 $1 $2 $3' >> $OUT/results.csv
echo "done: $(($(wc -l < $OUT/results.csv)-1)) runs"
