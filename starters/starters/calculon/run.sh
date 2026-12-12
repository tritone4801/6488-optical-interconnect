#!/bin/bash
# Calculon starter: LLM training time per batch for Megatron-1T on 3072 A100 GPUs,
# repeated for system variants (scale-up bandwidth, scale-out bandwidth, offload-memory bandwidth).
# With --search, it also runs Calculon's search for the best parallelization (about a minute or more).
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
OUT=${OUT:-/work/out/calculon}
mkdir -p "$OUT"
python3 "$HERE/whatif.py" "$OUT"
if [[ "${1:-}" == "--search" ]]; then
    C=$CALCULON
    calculon llm-optimal-execution "$C/models/turing-530B.json" 5128 2520 float16 \
        "$C/systems/a100_80g.json" "$OUT/turing530B_5128gpus_best.json" -m
    echo "Best execution: $OUT/turing530B_5128gpus_best.json"
fi
echo "Outputs: $OUT"
