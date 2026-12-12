#!/usr/bin/env python3
"""Run one Calculon LLM-training estimate per system variant and print the batch time of each.

The variants change the scale-up tier (networks[0], NVLink-class) and scale-out tier (networks[1]) bandwidth
of Calculon's A100 system file, and show the offload memory (mem2) bandwidth that activation offload needs.
"""
import copy, json, os, subprocess, sys

C = os.environ.get("CALCULON", "/opt/calculon")
OUT = sys.argv[1]
MODEL = f"{C}/models/megatron-1T.json"
EXECUTION = f"{C}/examples/3072_t4_p64_d12_mbs4_full.json"
BASE = json.load(open(f"{C}/systems/a100_80g.json"))

PP32 = [(("pipeline_par",), 32), (("data_par",), 24)]
VARIANTS = {  # name: (edits to the base system, edits to the execution), each edit a (path, value) pair
    "a100_baseline":                ([], []),
    "scaleup_bw_x2":                ([(("networks", 0, "bandwidth"), 600)], []),
    "scaleup_bw_x4":                ([(("networks", 0, "bandwidth"), 1200)], []),
    "scaleout_bw_x4":               ([(("networks", 1, "bandwidth"), 100)], []),
    # Pipeline 32 x data 24: without offload the model state does not fit in the 80 GiB HBM;
    # moving activations to the offload memory (mem2) makes it fit, if mem2 is fast enough.
    "pp32_dp24_no_offload":                  ([], PP32),
    "pp32_dp24_activation_offload_2GBps":    ([(("mem2", "GBps"), 2)], PP32 + [(("activations_offload",), True)]),
    "pp32_dp24_activation_offload_32GBps":   ([], PP32 + [(("activations_offload",), True)]),
}


def edit(system, path, value):
    node = system
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = value


def find_number(stats, *names):
    for name in names:
        if name in stats:
            return stats[name]
    return None


print(f"model {os.path.basename(MODEL)}, execution {os.path.basename(EXECUTION)}")
print(f"{'variant':38s} {'batch time (s)':>15s}")
for name, (system_edits, execution_edits) in VARIANTS.items():
    system = copy.deepcopy(BASE)
    for path, value in system_edits:
        edit(system, path, value)
    execution = json.load(open(EXECUTION))
    for path, value in execution_edits:
        edit(execution, path, value)
    sys_path = os.path.join(OUT, f"system_{name}.json")
    exe_path = os.path.join(OUT, f"execution_{name}.json")
    out_path = os.path.join(OUT, f"result_{name}.json")
    json.dump(system, open(sys_path, "w"), indent=2)
    json.dump(execution, open(exe_path, "w"), indent=2)
    run = subprocess.run(["calculon", "llm", MODEL, exe_path, sys_path, out_path],
                         capture_output=True, text=True)
    if run.returncode != 0:
        lines = (run.stdout + run.stderr).strip().splitlines()
        print(f"{name:38s} {lines[-1] if lines else 'failed'}")
        continue
    stats = json.load(open(out_path))
    stats = stats.get("stats", stats)
    t = find_number(stats, "total_time", "batch_time", "time")
    print(f"{name:38s} {t:>15.3f}" if isinstance(t, (int, float)) else f"{name:38s} see {out_path}")
