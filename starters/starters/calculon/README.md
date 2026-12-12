# Calculon: hardware choices and LLM training time

## Tool and experiment

Calculon uses mathematical models to estimate LLM performance and memory use from a model description, hardware specifications, and a strategy for dividing work among GPUs. It can evaluate a chosen configuration or search for a suitable execution strategy.

This starter estimates training batch time for a one-trillion-parameter model on 3,072 A100 GPUs. It explores two questions: **How much does increasing interconnect bandwidth improve performance?** And **can activation offloading accommodate a configuration that exceeds GPU memory capacity, and at what performance cost?**

## Background

- A **batch** is a group of training examples processed before updating the model's parameters.
- **Parallelism** determines how training work is divided among devices:
  - **Tensor parallelism:** split operations within a model layer across GPUs.
  - **Pipeline parallelism:** assign successive groups of layers to different groups of GPUs, passing intermediate results between stages.
  - **Data parallelism:** run copies of the model on different training examples, then combine their gradient updates.
- **Activations** are intermediate values produced as data passes through the model. Training needs these values to calculate gradients. **Activation offloading** moves them out of GPU memory to a second memory tier, such as CPU DRAM, freeing GPU memory but adding transfer latency.

## What is modeled

Calculon reads three **JSON configuration files**. Each file describes a different part of the experiment:

| Configuration | What it describes | File used by this starter, relative to `/opt/calculon/` |
|---|---|---|
| Model | Model architecture and dimensions | `models/megatron-1T.json` |
| System | GPU compute, memory, and network specifications | `systems/a100_80g.json` |
| Execution | How training is distributed across GPUs | `examples/3072_t4_p64_d12_mbs4_full.json` |

In this starter, [whatif.py](whatif.py) loads these files and makes modified copies for seven experiments. The baseline has 80 GiB of GPU memory per device and uses tensor parallelism 4, pipeline parallelism 64, and data parallelism 12: `4 x 64 x 12 = 3072` GPUs.

The experiments make two kinds of comparisons:

- **Network bandwidth:** keep the baseline execution strategy and increase scale-up bandwidth (within a server) or scale-out bandwidth (between servers).
- **Activation offloading:** change pipeline parallelism to 32 and data parallelism to 24, keeping the same total GPU count. First test whether this configuration fits in GPU memory without offloading, then enable offloading with two different memory bandwidths.

The starter is installed at `/opt/e6488/starters/calculon/`. In `whatif.py`, you can change:

- **Network bandwidth:** `networks[0]` is the scale-up tier; `networks[1]` is the scale-out tier. Their `bandwidth` values use GB/s.
- **Offload-memory bandwidth:** `mem2.GBps` sets the second memory tier's bandwidth in GB/s.
- **Execution strategy:** `tensor_par`, `pipeline_par`, `data_par`, and `activations_offload`. The three parallelism factors must multiply to the GPU count and divide the model and batch appropriately.
- **Model:** `MODEL` selects the model configuration file.

If you are interested, the [Calculon example configurations](https://github.com/calculon-ai/calculon/tree/main/examples) and [system configurations](https://github.com/calculon-ai/calculon/tree/main/systems) show other available settings.

## Run inside the container

After following the main README to enter the container, run:

```bash
/opt/e6488/starters/calculon/run.sh
```

The script prints a summary and saves files in `/work/out/calculon`. To keep a separate set of results:

```bash
OUT=/work/out/calculon-baseline bash /opt/e6488/starters/calculon/run.sh
```

`OUT=...` selects the output folder for this command only.

## Read the output

The terminal lists each experiment and its predicted **batch time in seconds**.

Saved results from the supplied starter are:

| Variant | Change from baseline | Batch time (s), rounded |
|---|---|---:|
| `a100_baseline` | None | 131.901 |
| `scaleup_bw_x2` | Scale-up bandwidth: 300 to 600 GB/s | 128.213 |
| `scaleup_bw_x4` | Scale-up bandwidth: 300 to 1,200 GB/s | 126.369 |
| `scaleout_bw_x4` | Scale-out bandwidth: 25 to 100 GB/s | 130.489 |
| `pp32_dp24_no_offload` | Pipeline 32, data 24; offloading disabled | Does not fit in GPU memory |
| `pp32_dp24_activation_offload_2GBps` | Pipeline 32, data 24; offloading at 2 GB/s | 156.009 |
| `pp32_dp24_activation_offload_32GBps` | Pipeline 32, data 24; offloading at 32 GB/s | 130.977 |

The results can be interpreted as two comparisons:

- **Network experiments versus baseline:** faster links reduce batch time, but computation and memory access still take time. Four times the link bandwidth therefore gives less than a fourfold speedup.
- **The two offload experiments versus each other:** these use the same execution strategy and differ only in offload-memory bandwidth. Comparing them shows the cost of slower offload transfers. Comparing either with the baseline also changes the parallelism settings, so that comparison includes more than the effect of offloading.

The no-offload case reports a memory error because reducing the number of pipeline stages puts more layers on each stage. That configuration exceeds the modeled GPU memory capacity. This is an expected result, and the script continues to the offload experiments.

Each experiment saves its generated inputs and, if successful, its simulated prediction:

| File | Contents |
|---|---|
| `system_<variant>.json` | Hardware settings used for this experiment |
| `execution_<variant>.json` | Training execution settings used for this experiment |
| `result_<variant>.json` | Predicted performance and memory statistics; `total_time` is batch time in seconds |

For example, open `result_a100_baseline.json` to find the baseline's detailed results. A failed experiment prints a diagnostic message instead of a batch time and does not produce a new result file.

## Files to inspect or edit

- [run.sh](run.sh): runs the experiments and selects the output folder.
- [whatif.py](whatif.py): selects the input configurations and defines each experiment in `VARIANTS`.

## Try one change: double scale-out bandwidth

Copy the starter into `/work` so your edits persist, then run the original experiments:

```bash
cp -r /opt/e6488/starters/calculon /work/calculon
OUT=/work/out/calculon-before bash /work/calculon/run.sh
```

In your local repository, open `work/calculon/whatif.py` (see [Edit files](../../README.md#edit-files)). Inside `VARIANTS`, add this entry alongside the existing ones:

```python
"scaleout_bw_x2": ([(("networks", 1, "bandwidth"), 50)], []),
```

This creates another experiment with scale-out bandwidth of 50 GB/s, twice the baseline's 25 GB/s. It leaves the execution settings unchanged. Save your changes, then rerun inside the container:

```bash
OUT=/work/out/calculon-after bash /work/calculon/run.sh
```

Compare the printed times for `a100_baseline`, `scaleout_bw_x2`, and `scaleout_bw_x4`. Does doubling scale-out bandwidth halve batch time? Use the saved `system_*.json` files to check the bandwidth used in each experiment. The separate `before` and `after` folders keep both runs' inputs and results.

## Optional exploration: search for an execution strategy

Calculon can also search parallelization choices rather than evaluate only the ones listed above:

```bash
OUT=/work/out/calculon-search bash /opt/e6488/starters/calculon/run.sh --search
```

This runs the seven experiments, then searches for an execution strategy for a **different workload**: Turing-530B on 5,128 GPUs, with batch size 2,520 and `float16` precision. It saves the selected strategy to `turing530B_5128gpus_best.json` and can take longer than the basic estimates.

## Documentation

These resources are optional if you would like to explore further.

- [Calculon project and usage](https://github.com/calculon-ai/calculon)
- [Calculon framework paper](https://ieeexplore.ieee.org/document/10485139)
- Inside the container, run `calculon llm --help` for estimate options or `calculon llm-optimal-execution --help` for search options.

