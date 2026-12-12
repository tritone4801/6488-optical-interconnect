#!/bin/bash
# v2: torus with optical-bypass (express) links. Each dimension's share of the node bandwidth (1024/3 Gb/s
# real) is split between the two torus links and one express link: express gets fraction F, each torus
# link (1-F)/2. F=0 is the plain torus (run with torus.py, same model as all earlier sweeps).
# Bandwidths in REAL Gb/s; SST runs at 1/16 scale. Output: $OUT/results.csv  workload,frac,bx,ex,sim_time_us
set -u
SHAPE=${SHAPE:-4x4x4}; K=${SHAPE%%x*}
OUT=${OUT:-/work/out/express-sweep}; [ "$SHAPE" != "4x4x4" ] && OUT=${OUT}-$SHAPE; mkdir -p $OUT/logs
SCALE=16
FRACS=${FRACS:-"0 0.1 0.2 0.3 0.4 0.5 0.6"}
echo "Halo3D iterations=4 pex=$K pey=$K pez=$K nx=64 ny=64 nz=64 computetime=0 copytime=0" > $OUT/motif_halo_cubic.txt
echo "Halo3D iterations=4 pex=$K pey=$K pez=$K nx=32 ny=128 nz=128 computetime=0 copytime=0" > $OUT/motif_halo_elongX.txt
if [ "$K" = 4 ]; then
  echo "FFT3D nx=128 ny=128 nz=128 npRow=8 iterations=2" > $OUT/motif_fft3d.txt
  echo "Alltoall iterations=4 bytes=65536 compute=0" > $OUT/motif_alltoall.txt
else                                    # 512 ranks: same data per rank for FFT, smaller messages for all-to-all
  echo "FFT3D nx=256 ny=256 nz=256 npRow=16 iterations=1" > $OUT/motif_fft3d.txt
  echo "Alltoall iterations=2 bytes=8192 compute=0" > $OUT/motif_alltoall.txt
fi
jobs=$OUT/jobs.txt; : > $jobs
for w in halo_cubic halo_elongX fft3d alltoall; do for f in $FRACS; do echo "$w $f" >> $jobs; done; done
run() { w=$1; f=$2; log=$OUT/logs/${w}_${f}.log
  b=$(awk -v f=$f 'BEGIN{printf "%g", (1-f)*1024/6}')           # each torus link, real Gb/s
  e=$(awk -v f=$f 'BEGIN{printf "%g", f*1024/3}')               # express link, real Gb/s
  bs=$(awk -v v=$b -v s=$SCALE 'BEGIN{printf "%g", v/s}'); es=$(awk -v v=$e -v s=$SCALE 'BEGIN{printf "%g", v/s}')
  if [ "$f" = "0" ]; then
    sst /work/sst-torus/torus.py -- --shape $SHAPE --bw $bs,$bs,$bs --motif "$(cat $OUT/motif_$w.txt)" > $log 2>&1
  else
    sst /work/sst-torus/torus_express.py -- --shape $SHAPE --bw $bs,$bs,$bs --ebw $es,$es,$es --motif "$(cat $OUT/motif_$w.txt)" > $log 2>&1
  fi
  t=$(grep -oE 'simulated time: [0-9.]+ [a-zµ]+' $log | awk '{v=$3; u=$4; if(u=="ms")v*=1000; if(u=="s")v*=1e6; if(u=="ns")v/=1000; print v}')
  echo "$w,$f,$b,$e,${t:-NA}"; [ -n "$t" ] && rm -f $log; }
export -f run; export OUT SCALE SHAPE
echo "workload,frac,bx,ex,sim_time_us" > $OUT/results.csv
cat $jobs | xargs -P ${PAR:-11} -L 1 bash -c 'run $0 $1' >> $OUT/results.csv
echo "done: $(($(wc -l < $OUT/results.csv)-1)) runs"
