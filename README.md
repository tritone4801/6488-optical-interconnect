# ELEN E6488：B0、S0、M16 光互连实现与完整更新结果

> **上传状态**：结果 CSV、参数文档、轨迹复核和 Python 复现脚本已提交。原始 C++、ELF、ET 与 raw 数据已校验打包，因 Chrome 文件访问权限尚待上传；下述完整复现命令需配齐这些文件后运行。

本仓库仅保留 **B0、S0、M16** 三个候选。唯一性能 baseline 是 **GA1/W1 的 B0**；统一工作量为一次完整参数更新、**32,768 tokens**。S0 在原始归档中名为 `A1`，原始回执不改写；对外汇总统一称 S0。M16 是 `G_C → M16 → G_C` 的**两模板**策略，名称中的 16 不表示模板数量。

整理日期：2026-12-09（America/New_York）。这些是已有原生仿真结果的整理与复核；本次没有重新运行完整训练仿真，也不代表真实器件测量。

## 主要结果

| 候选 | 应用参数更新 T_update / ms | 完整就绪 T_ready / ms | 吞吐 / tokens/s | 时间较 B0 减少 | 吞吐较 B0 提升 | 网络能量 / J | 活动模板数 / 切换次数 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| B0 | 65.646771 | 65.646771 | 499,156.310 | 0.0000% | 0.0000% | 67.407812 | 1 / 0 |
| S0 | 58.740409 | 58.740409 | 557,844.260 | 10.5205% | 11.7574% | 60.316180 | 1 / 0 |
| M16 | 58.403116 | 58.404692 | 561,050.814 | 11.0319% | 12.3998% | 59.971521 | 2 / 2 |

数据：[summary.csv](data/analysis/summary.csv)、[逐案原始结果](data/raw)、[统一轨迹复核](data/analysis/validation_summary.json)。

- S0 比 B0 节省 **6.906362 ms**；M16 比 B0 节省 **7.242079 ms**。
- M16 比 S0 只再节省 **0.335717 ms**，时间减少 **0.571526%**，吞吐提升 **0.574812%**。
- M16 的应用更新在 58.403116 ms 完成，传输完全排空在 58.404692 ms 完成；主结果采用后者，多计的 1,576 ns 已包括在第 10 阶段。
- B0 使用 `legacy_partial`，S0/M16 使用 `full_bundle` 仲裁。相对 B0 的改进同时包含布线与仲裁变化；**M16 对 S0** 是当前评估新增动态模板策略的主要对照。
- 三者均为条件化仿真：`hardware_validated=false`。M16 的 selector 额外插损及常开 controller/selector 功率在主结果中设为 0，真实硬件收益尚未收敛。

## 逐阶段性能

表内均为**该候选自身事件边界之间的持续时间**，不是把三个候选切到相同绝对时刻。正的“节省”表示 M16 更快，负值表示退化；三列各自精确加和为完整就绪时间。B0 和 S0 全程分别使用固定 B0、S0 模板。

| 阶段及事件窗口 | B0 / ms | S0 / ms | M16 / ms | M16 比 S0 节省 / ms | M16 模板 |
| --- | ---: | ---: | ---: | ---: | --- |
| 1. 前向主体；start → W0 | 6.445379 | 6.046461 | 5.326831 | +0.719630 | G_C |
| 2. 末层前向至 loss；W0 → loss | 2.585426 | 2.570114 | 2.894557 | -0.324443 | G_C → M16 |
| 3. 反向与桶 0 同步主体；loss → J0 | 14.792136 | 13.458470 | 13.101921 | +0.356549 | M16 |
| 4. 桶 0 尾部，CP＋W 重叠；J0 → C1 | 2.111182 | 1.632506 | 1.699234 | -0.066728 | M16 |
| 5. 桶 0 完成至末次 L1 dKV 加法；C1 → W1 | 4.376454 | 3.678903 | 3.481461 | +0.197442 | M16 |
| 6. 下一层反向与桶 1 同步主体；W1 → J1 | 16.979934 | 14.963339 | 14.866144 | +0.097195 | M16 |
| 7. 桶 1 尾部，CP＋W 重叠；J1 → C2 | 2.695672 | 2.144023 | 3.049462 | -0.905439 | M16 |
| 8. 桶 1 完成至末次 L0 dKV 加法；C2 → W2 | 4.318723 | 3.752886 | 3.566147 | +0.186739 | M16 |
| 9. 末次 dKV 后至桶 2 完成；W2 → Cend | 10.275458 | 9.427519 | 9.291000 | +0.136519 | M16 |
| 10. 参数更新、最终恢复与排空；Cend → T_ready | 1.066407 | 1.066188 | 1.127935 | -0.061747 | M16 → G_C |
| **合计** | **65.646771** | **58.740409** | **58.404692** | **+0.335717** | 两次重配 |

来源：[phases.csv](data/analysis/phases.csv)。详细边界、局部退化与优化策略见 [结果解读](docs/RESULTS_ZH.md)。阶段标签描述事件窗口，不表示窗口内只存在一种通信。

## 三个候选的优化策略

| 候选 | 策略 | 结果与定位 |
| --- | --- | --- |
| **B0** | 每个物理邻居方向均匀 5 lane；固定布线、无在线重配；保留历史 `legacy_partial` 仲裁 | 唯一 baseline；65.646771 ms |
| **S0** | 将部分非关键边的 lane 静态重分配到 CP、权重同步及共享边，TP 边保留 5 lane；采用 `full_bundle`，不切换 | 58.740409 ms；静态优化已取得大部分收益 |
| **M16** | 前向用 G_C；重叠大窗口用兼顾 CP、W 和 TP 的 M16 合并模板，把阶段 4、7 纳入该模板；最后恢复 G_C | 58.404692 ms；阶段 4、7 内不切换，但阶段 7 仍有性能退化；带宽分配与进入阶段时的积压仍需进一步分析 |

M16 的阶段 1、3、5、6、8、9 合计较 S0 节省 **1.694074 ms**，阶段 2、4、7、10 合计多用 **1.358357 ms**，净收益 **0.335717 ms**。其中阶段 7 单独多用 **0.905439 ms**，是当前最明显的损失。阶段持续时间差会受进入阶段时的积压状态影响，不能仅用该差值证明某条物理边的单独因果贡献。

## Baseline 与公共仿真设置

| 项目 | 当前实际设置 |
| --- | --- |
| 比较单位 | GA=1；一次完整 optimizer update，包含最终传输排空与端口恢复；32,768 tokens |
| 规模与并行 | 64 ranks；TP=4、CP=4、DP=4、PP=1；4×4×4 torus |
| 工作负载 | 2 层 decoder；hidden=4096、FFN=11008；32 Q/KV heads，head dim=128；vocab=8192；sequence=2048；每 DP replica 每 microbatch 4 条序列，全局 16 条 |
| 精度 | 参数、activation、传输 KV 为 BF16；单独传输 dKV 和 weight gradients 为 FP32 |
| 权重同步 | 4 个 16-rank（DP×CP）ring AllReduce；保留原桶序、异步依赖及双向分块 |
| 桶大小 / 每 rank | bucket 0：168,837,120 B；bucket 1：202,407,936 B；bucket 2：100,696,064 B |
| 计算模型 | ASTRA roofline：700 TFLOP/s、3350 GB/s 本地带宽；FIFO shared compute；2 个通信上下文；未做 GPU 端硬件标定 |
| 应用通信总量 | 49,536 条原生消息；89,660,719,104 B；byte scaling divisor=1 |
| 一致性 | 三候选使用同一冻结 GA1 ET manifest；各自保留原可执行文件和原始配置 |

## 网络与光学参数

| 项目 | 当前实际设置 |
| --- | --- |
| 光资源 | 每节点 5 个独立 CW/DFB 载波源，1:6 fanout；30 个本地 TX/RX 终端；全网 320 个源、1,920 个终端 |
| 波段与信道 | 约 1310 nm O-band；200 GHz 间隔；32 Gb/s NRZ/lane；精确五个波长中心尚未选定 |
| 活动与安装资源 | 三者每个稳定状态均 960 对活动互易 lane；B0/S0 安装可达池 960 对；M16 池 1,120 对；池大小不是同时活动链路数 |
| 端点与编码 | TX/RX 分别共享 320 Gb/s payload；64b/66b；无 FEC；1024 B payload＋32 B header＋4 B CRC＋4 B padding |
| 载荷效率 | 每满包 8778 wire bits，效率 **8192/8778=93.32421964%**；单 lane 有效约 **29.863750 Gb/s**；末包仍填满物理 slot |
| 时钟与延迟 | 960 ticks/ns；1 m 链路、5 ns/m；fabric pipeline 100 ns；每原生消息 host admission 1000 ns |
| 路由/VC | XYZ signed dateline；2 data VC＋2 control VC；控制包使用永久 λ1 anchor，与数据共享物理 lane |
| 缓冲 | 每邻居输入 64 KiB：两 data VC 各30 KiB，两 control VC 各2 KiB；NIC128 KiB；host4 MiB |
| Credit | 32 B/credit；完整数据包33 credits；下游实际释放后返回，含因果传输/排队；230 ns 是基本回转参数，不是固定释放时间 |
| 光预算 | RX −8 dBm、margin 2 dB、固定 path loss 10 dB、distribution excess 1 dB；每源18.973666 mW，40 mW上限，WPE=13% |
| 网络稳态功率 | 1,026.826008519 W；网络 DC 输入边界，GPU/HBM 能耗不在统计内；不启用 gating |
| M16 重配 | 2 次；每次32节点、64对实际 remate；25 μs optical blackout＋20 μs RX recovery，50 ns poll；4轮带内控制，共1,008事务帧，另126远端语义报告 |
| M16 额外假设 | selector插损0 dB，selector/controller常开功率0 W；每 changed-node-event 1 μJ，两次共64 μJ；峰值1,028.106008519 W |

完整配置、每类边 lane 分配、逐项功率、控制器实际生效参数及原始来源见 [物理与baseline参数](docs/physics/PHYSICAL_PARAMETERS_ZH.md) 和 [机器可读参数](docs/physics/parameters_B0_S0_M16.json)。继承 profile 中的固定 5 μs coordination 字段在当前 `merged_two` 控制器中没有独立等待，不应加到实际重配模型。

## 复现与校验

```bash
# 检查 raw、源码、原 ELF 及冻结 ET 输入的 SHA-256
python3 scripts/verify_archived_data.py

# 只重算原始轨迹、功耗和十阶段表，不启动新仿真
python3 scripts/aggregate_selected_results.py --out analysis/recomputed

# 生成可迁移配置，不启动仿真
python3 scripts/run_native.py --case M16 --out runs/M16-prepared

# 真正运行一个完整参数更新；使用新的空输出目录
python3 scripts/run_native.py --case M16 --out runs/M16-replay --run
```

原生 ELF 需要 Linux x86-64 和兼容的系统动态库。三候选各保留正确原 ELF。完整上游 ASTRA-SIM 基础构建树/镜像未嵌入，源码从零编译仍需原环境；直接运行归档 ELF 不依赖 Docker。详见 [实现及复现说明](implementation/REPRODUCTION.md)。

本次校验覆盖三组数据哈希、64-rank 完成、消息与字节守恒、credit/lease 排空、能量终点、阶段加和，以及三个候选的配置准备。**没有声称进行新的完整仿真重跑。**

## 目录

| 路径 | 内容 |
| --- | --- |
| `data/analysis/` | 三候选统一主表、逐阶段表、轨迹重算审计 |
| `data/raw/{B0,S0,M16}/` | 原始轨迹、功率、协议/应用审计、运行回执；大文本无损gzip |
| `data/provenance/` | 源文件链接与原始/压缩哈希 |
| `configs/` | 各候选实际配置、物理 map、事件边界映射 |
| `inputs/W1/` | 同一GA1工作负载，64份rank ET及依赖/分组信息 |
| `bin/` | 三份原始Linux x86-64 ELF |
| `implementation/` | 原始C++实现、patch、build回执和依赖说明 |
| `scripts/` | 三候选限定runner、校验与重算入口 |
| `docs/physics/` | 详细物理参数与必要原件 |

共享的原始源码可能包含历史selector分支，原始回执可能引用研究历史对照；这些仅用于保持实现溯源。仓库的活动候选入口、输入工作量和结果目录只包含 B0、S0、M16；不包含 GA4 结果集。第三方源码保留其原许可；本次整理不为原项目另行指定许可。
