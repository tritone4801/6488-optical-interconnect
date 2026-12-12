#!/bin/bash
# Check 1 (v2): how loaded are the ring links vs. the express links? One fragmented halo (random placement,
# seed 1) and one compact FFT on the 8x8x8 torus, with no bypass and with ~27% of the bandwidth on express
# links (the split a simple throughput estimate says is best for uniform random traffic).
# Output: /work/out/link-check/<case>.csv (SST per-port statistics) + times.csv; analyse with link_util.py.
set -u
OUT=/work/out/link-check; mkdir -p $OUT
H="Halo3D iterations=4 pex=8 pey=8 pez=8 nx=64 ny=64 nz=64 computetime=0 copytime=0"
F="FFT3D nx=256 ny=256 nz=256 npRow=16 iterations=1"
echo "case,sim_time_us" > $OUT/times.csv
run() { name=$1; alloc=$2; f=$3; motif=$4
  b=$(awk -v f=$f 'BEGIN{printf "%g", (1-f)*1024/6/16}'); e=$(awk -v f=$f 'BEGIN{printf "%g", f*1024/3/16}')
  if [ "$f" = "0" ]; then cfg="/work/sst-torus/torus.py -- --bw $b,$b,$b"; else cfg="/work/sst-torus/torus_express.py -- --bw $b,$b,$b --ebw $e,$e,$e"; fi
  t=$(sst $cfg --shape 8x8x8 --alloc $alloc --seed 1 --stats $OUT/$name.csv --motif "$motif" 2>&1 | grep -oE 'simulated time: [0-9.]+ [a-zµ]+' | awk '{v=$3; u=$4; if(u=="ms")v*=1000; if(u=="ns")v/=1000; print v}')
  echo "$name,$t" >> $OUT/times.csv; }
run halo_frag_nobypass random 0 "$H" &
run halo_frag_express27 random 0.27 "$H" &
run tornado_nobypass tornado 0 "$H" &
run tornado_express27 tornado 0.27 "$H" &
wait; cat $OUT/times.csv
