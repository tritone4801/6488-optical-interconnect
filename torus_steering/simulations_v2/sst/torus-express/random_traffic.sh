#!/bin/bash
# Check 2 (v2): steady random traffic (every node keeps sending to random destinations), 8x8x8 torus,
# sweep of the express share. Ember TrafficGen motif; first run is a short validation that it terminates.
# Output: /work/out/random-traffic/results.csv  frac,sim_time_us
set -u
OUT=/work/out/random-traffic; mkdir -p $OUT/logs
M=${M:-"TrafficGen messageSize=65536 mean=1000 stddev=100 startDelay=0"}
FRACS=${FRACS:-"0 0.15 0.2 0.25 0.27 0.3 0.35 0.4"}
run() { f=$1; log=$OUT/logs/$f.log
  b=$(awk -v f=$f 'BEGIN{printf "%g", (1-f)*1024/6/16}'); e=$(awk -v f=$f 'BEGIN{printf "%g", f*1024/3/16}')
  if [ "$f" = "0" ]; then cfg="/work/sst-torus/torus.py -- --bw $b,$b,$b"; else cfg="/work/sst-torus/torus_express.py -- --bw $b,$b,$b --ebw $e,$e,$e"; fi
  timeout 1800 sst $cfg --shape 8x8x8 --motif "$M" > $log 2>&1
  t=$(grep -oE 'simulated time: [0-9.]+ [a-zµ]+' $log | awk '{v=$3; u=$4; if(u=="ms")v*=1000; if(u=="s")v*=1e6; if(u=="ns")v/=1000; print v}')
  echo "$f,${t:-NA}"; }
export -f run; export OUT M
echo "frac,sim_time_us" > $OUT/results.csv
echo $FRACS | tr ' ' '\n' | xargs -P ${PAR:-8} -I{} bash -c 'run {}' >> $OUT/results.csv
cat $OUT/results.csv
