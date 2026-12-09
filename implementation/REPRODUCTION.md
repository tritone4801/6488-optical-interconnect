# Native implementation and reproduction

This snapshot contains three selected GA1 cases, each measuring one complete optimizer update: **B0, S0, M16**. S0 was named `A1` in its original run. Archived receipts retain that historical name and their original bytes. The new runner exposes only the three selected names.

## Replay with the archived executables

Requirements: Python 3.8 or newer, Linux x86-64, a runtime compatible with the Ubuntu 22.04 / GCC 11.4 build. The ELF dynamic dependencies are `libz.so.1`, `libstdc++.so.6`, `libm.so.6`, `libgcc_s.so.1`, and `libc.so.6`. No Docker service is required for direct binary execution.

From the repository root:

```bash
python3 scripts/verify_archived_data.py
python3 scripts/run_native.py --case B0 --out runs/B0-prepared
python3 scripts/run_native.py --case S0 --out runs/S0-prepared
python3 scripts/run_native.py --case M16 --out runs/M16-prepared
```

Preparation validates the executable, workload and applicable map/profile hashes, copies the frozen inputs into an isolated output directory, relocates every archived input/output path, and writes `prepared_run.json`. It does not execute the simulation. Use a **new empty directory** for each invocation.

To execute a complete update, use `--run`:

```bash
python3 scripts/run_native.py --case B0 --out runs/B0-replay --run
python3 scripts/run_native.py --case S0 --out runs/S0-replay --run
python3 scripts/run_native.py --case M16 --out runs/M16-replay --run
```

The runner keeps the original case-specific executable and effective `SH_*` controls. S0 retains the historical `EE6488_MT_A1` native run identifier but is labeled S0 in the new prepared manifest and receipt. The runner clears inherited `SH_*` overrides before execution and saves stdout, stderr and all native traces. It checks 64 finished ranks, full delivery of 89,660,719,104 application bytes, retired leases and drained credit buffers. For M16 it also checks the two committed transitions, final G_C state, 1,008 accepted control frames and all 64 nodes open. `T_ready` includes transport drain and final template reopening. It does not replace the detailed archived audit scripts or hardware validation.

## Source mapping

| Case | Native executable | Source snapshot | Original build recipe |
| --- | --- | --- | --- |
| B0 | `bin/B0` | `native/B0`, including its exact F32 `generated` overlay | `build/B0/original_scripts/build.py` |
| S0 | `bin/S0` | `native/S0` | `build/S0/original_scripts/mt_build.py` |
| M16 | `bin/M16` | `native/M16` | `build/M16/original_scripts/mt_merged_build.py` |

Paths in this table after the executable column are relative to `implementation/`. The executable hashes are frozen by `configs/cases/*/input_manifest.json`. Original source hashes, compiler version and image ID are preserved under `implementation/build/*`. `verify_archived_data.py` checks each included source against those manifests.

Original build scripts preserve their historical package layout and are reference recipes. A full source rebuild requires the configured ASTRA-SIM tree at `/opt/astra-sim`, including its CMake cache, from the original image:

`sha256:e5b47c632529ba88322ae193cbd3e5a18ddd03c6c8a5f559f4ab08507b84fef1`

The compiler was GCC 11.4.0. That complete base image and upstream ASTRA-SIM source tree are **not** embedded here. The included `vendor_sources.zip` holds the original analytical-backend/yaml-cpp subset and their license files; it is not a complete ASTRA-SIM distribution. Consequently direct archived-binary replay is self-contained apart from system runtime libraries; a clean source rebuild requires those external base dependencies. The scripts were not modified to imply otherwise.

The shared native controller source and original build receipts can mention historical selectors such as D1. These branches are part of the original executable/source provenance; the selected runner and raw candidate directories contain only B0, S0 and M16. `G_CW.txt` is retained because the M16 native configuration initializes that map as a parser dependency. Its retained map does not add a third active M16 state: M16 executes `G_C -> M16 -> G_C`.

## Archived data integrity

`data/raw` contains the selected original results. Large text files are stored as gzip. `data/provenance/raw_file_manifest.json` records both compressed and original SHA-256 hashes and lengths; decompression recovers the original bytes. The B0 trace is the historical F32 anchor; B0 phase boundaries were subsequently reconstructed with the common event definitions. Its reconstruction files are labeled separately from original native results. Some immutable per-case audit receipts compare their candidate against earlier study references; those references are not additional retained candidate datasets.

`inputs/W1` contains exactly the common GA1 workload: 64 execution traces plus group, readiness, encoding and manifest files. It contains no GA4 workload. Archive source URLs and download provenance are recorded under `data/provenance`. Packaging validation verifies archival integrity and successful preparation; it does not claim a newly rerun full native update.
