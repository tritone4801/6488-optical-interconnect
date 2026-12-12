#!/bin/bash
# v2: far-traffic test of the 2x2 (plain/express torus x no steering/steering).
# Jobs (one per line in jobs.txt):  tag shape cfg alloc seed b_x b_y b_z e motif-key
#   cfg plain   = torus.py, per-direction bandwidths b_x,b_y,b_z (real Gb/s per direction)
#   cfg express = torus_express.py, ring links b (all equal) + express link e (real Gb/s)
# Workloads: halo (Halo3D cubic / elongated-X) and pair (BiPingPong: rank i <-> i+N/2) with the placements in
# placement.py (tornado, interleave, opposite, bitcomp), plus compact (linear) and fragmented (random) halos/FFT.
# Output: $OUT/results.csv  tag,shape,cfg,alloc,seed,bx,by,bz,ex,motif,sim_time_us ; also link-check stats.
set -u
OUT=${OUT:-/work/out/far-sweep}; mkdir -p $OUT/logs $OUT/stats; SCALE=16
python3 - > $OUT/jobs.txt <<'PY'
from itertools import permutations
E = 1024 / 6                                   # even split, real Gb/s per direction
SPLITS = [(192, 160, 160), (192, 192, 128), (224, 160, 128), (256, 128, 128)]   # sum 512 = 1.024 Tb/s per node
FR = [0, 0.1, 0.2, 0.25, 0.3, 0.3333, 0.4, 0.5, 0.6, 0.7, 0.8]
jobs = []
def express(tag, shape, alloc, seed, motif, fracs=FR):
    for f in fracs:
        b = (1 - f) * 1024 / 6
        jobs.append((tag, shape, "plain" if f == 0 else "express", alloc, seed, b, b, b, f * 1024 / 3, motif))
def grid(tag, shape, alloc, seed, motif, all_perms=False):
    for s in SPLITS:
        for p in (sorted(set(permutations(s))) if all_perms else [s]):
            jobs.append((tag, shape, "plain", alloc, seed, *p, 0, motif))
# new far-traffic workloads: express sweep + direction-split grid (symmetric traffic: one ordering per split)
for tag, alloc, motif in (("halo_tornado", "tornado", "halo_cubic"), ("halo_interleave", "interleave", "halo_cubic"),
                          ("pair_opposite", "opposite", "pair"), ("pair_bitcomp", "bitcomp", "pair")):
    express(tag, "8x8x8", alloc, 1, motif); grid(tag, "8x8x8", alloc, 1, motif)
for tag, alloc, motif in (("halo_interleave", "interleave", "halo_cubic"), ("pair_opposite", "opposite", "pair")):
    express(tag, "4x4x4", alloc, 1, motif)
# direction-split grid for workloads whose express sweeps already exist (sst_express_sweep_8 / sst_express_frag_8)
grid("halo_cubic", "8x8x8", "linear", 1, "halo_cubic")
grid("halo_elongX", "8x8x8", "linear", 1, "halo_elongX", all_perms=True)
for sd in (1, 2, 3):
    for tag in ("halo_cubic", "halo_elongX", "fft3d"):
        grid(tag + "_frag", "8x8x8", "random", sd, tag)
for j in jobs:
    print(" ".join(f"{x:.4f}" if isinstance(x, float) else str(x) for x in j))
PY
motif() { k=${2%%x*}; case $1 in
  halo_cubic)  echo "Halo3D iterations=4 pex=$k pey=$k pez=$k nx=64 ny=64 nz=64 computetime=0 copytime=0";;
  halo_elongX) echo "Halo3D iterations=4 pex=$k pey=$k pez=$k nx=32 ny=128 nz=128 computetime=0 copytime=0";;
  fft3d)       echo "FFT3D nx=256 ny=256 nz=256 npRow=16 iterations=1";;
  pair)        echo "BiPingPong messageSize=262144 iterations=4";; esac; }
run() { tag=$1 shape=$2 cfg=$3 alloc=$4 sd=$5 bx=$6 by=$7 bz=$8 e=$9 m=${10}
  s() { awk -v v=$1 -v s=$SCALE 'BEGIN{printf "%g", v/s}'; }
  log=$OUT/logs/${tag}_${shape}_${cfg}_${alloc}_${sd}_${bx}_${by}_${bz}_${e}.log
  if [ "$cfg" = plain ]; then c="torus.py -- --bw $(s $bx),$(s $by),$(s $bz)"; else c="torus_express.py -- --bw $(s $bx),$(s $bx),$(s $bx) --ebw $(s $e),$(s $e),$(s $e)"; fi
  timeout 5400 sst /work/sst-torus/$c --shape $shape --alloc $alloc --seed $sd ${STATS:-} --motif "$(motif $m $shape)" > $log 2>&1
  t=$(grep -oE 'simulated time: [0-9.]+ [a-zµ]+' $log | awk '{v=$3; u=$4; if(u=="ms")v*=1000; if(u=="s")v*=1e6; if(u=="ns")v/=1000; print v}')
  echo "$tag,$shape,$cfg,$alloc,$sd,$bx,$by,$bz,$e,$m,${t:-NA}"; [ -n "$t" ] && rm -f $log; }
export -f run motif; export OUT SCALE
echo "tag,shape,cfg,alloc,seed,bx,by,bz,ex,motif,sim_time_us" > $OUT/results.csv
# slowest first: 8x8x8 before 4x4x4
sort -k2,2r $OUT/jobs.txt | xargs -P ${PAR:-11} -L 1 bash -c 'run "$@"' _ >> $OUT/results.csv
echo "done: $(($(wc -l < $OUT/results.csv)-1)) of $(wc -l < $OUT/jobs.txt) runs"
