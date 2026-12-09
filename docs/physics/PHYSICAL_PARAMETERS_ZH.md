# B0、S0、M16 的统一基线与物理参数

本文记录当前已有仿真结果实际使用的参数。比较范围只保留 B0、S0、M16，统一为 GA1、32,768 tokens、一次完整参数更新。S0 在原始最新结果目录中的编号为 `A1`；这里只将该别名映射为 S0，不改变原始结果。数值对应原生有限缓冲、显式 credit、在线控制仿真，尚未完成实物硬件标定。

机器可读版本见 [parameters_B0_S0_M16.json](parameters_B0_S0_M16.json)，逐来源的 SHA-256 见 [selected_source_manifest.json](selected_source_manifest.json)。下文的 P1–P7 引用在文末列出。

## 1. 比较口径与三个候选

| 项目 | B0 | S0 | M16 |
|---|---|---|---|
| 角色 | 唯一统一 baseline | 固定流量感知布线 | 合并阶段的动态策略 |
| 实际模板数量 | 1 | 1 | 2 |
| 执行次序 | B0 固定 | S0 固定 | `G_C → M16 → G_C` |
| primary 仲裁 | `legacy_partial` | `full_bundle` | `full_bundle` |
| auxiliary 分支 | 无 | 超过 5 lane 的端口使用独立分支 | 超过 5 lane 的端口使用独立分支 |
| auxiliary 应用类别 | 不适用 | `SH_F32_AUX_MODE=all` | `SH_F32_AUX_MODE=all` |
| 在线重配 | 0 次 | 0 次 | 2 次 |
| 同时启用的互易 lane 配对 | 960 | 960 | 960 |
| 本地 TX/RX 终端总数 | 1,920 | 1,920 | 1,920 |
| 已安装可达配对关系池 | 960 | 960 | 1,120 |
| 光学模型状态 | FEASIBLE | FEASIBLE | CONDITIONAL_UNVALIDATED_LOSS |
| hardware_validated | false | false | false |

B0 是均匀分配的**光网络基线**。每个节点的六个方向各配 5 条 32 Gb/s lane。S0 将固定资源优先放在 CP 和梯度同步共同使用的方向；M16 在前后阶段使用 G_C，中间各个 bucket 及其 CP/W 重叠尾部统一使用 M16，减少中间阶段重配。

B0 与 S0/M16 的 primary 仲裁不同，因此相对 B0 的收益同时包含布线与仲裁实现的变化。S0 与 M16 采用同一 `full_bundle`，两者比较更适合衡量动态模板的新增收益。M16 的 1,120 是可选择的端点配对关系总数，其中部分关系共享同一终端，不能将其理解为 1,120 条同时启用的独立收发 lane。只计算 G_C/M16 两张图的配对并集可得 1,024，但当前运行仍使用原 1,120 配对池，没有实现并验证硬件缩减。[P1、P2、P3、P4]

## 2. 一次完整更新的 workload 与计算模型

| 参数 | 当前值 |
|---|---|
| 训练模型 | 2 层 decoder，hidden 4,096，FFN 11,008 |
| Attention | Q heads 32，KV heads 32，head dimension 128 |
| Vocabulary | 8,192 |
| 序列与 mask | 每序列 2,048 tokens；各独立序列内部 causal mask |
| 并行规模 | 64 ranks；TP=4，CP=4，DP=4，PP=1 |
| 梯度累积 | GA=1 |
| 每 DP replica 的 microbatch | 4 sequences |
| 每次完整更新 | 16 sequences，32,768 tokens |
| Sequence parallel | true |
| 参数、activation、传输 KV | BF16 |
| dKV 与权重梯度 | FP32 |
| 权重同步 | 4 个 DP×CP=16-rank ring AllReduce，保留原始 bucket 顺序、异步依赖和双向分块 |
| CP | 16 个 4-rank ring；forward KV、一次 backward KV refetch、dKV reduction |
| TP | 16 个 4-rank ring，沿物理 X 方向 |
| CP 的放置 | 每组 4 hosts，位于相邻两个 Z 平面，每平面 2 hosts；整次更新四个平面均工作 |
| 计算模型 | 未经硬件校准的 ASTRA roofline |
| 峰值算力 / 本地内存带宽 | 700 TFLOP/s / 3,350 GB/s |
| 共享计算策略 / 通信 contexts | `fifo_shared` / 2 |
| Collective | ring；FIFO；active-chunks-per-dimension=1；preferred-dataset-splits=4 |
| 字节缩放 | divisor=1，完整真实字节量 |

每 rank 的三个 AllReduce 原始输入 bucket 依次为 168,837,120、202,407,936、100,696,064 B。一次更新对应 49,536 个 native application messages。该消息数包括 collective 的展开后消息，不能与 bucket 数量等同。[P1、P2]

| 逻辑流量类别 | 一次更新字节数 B |
|---|---:|
| TP | 20,142,882,816 |
| CP forward KV | 3,221,225,472 |
| CP backward KV | 3,221,225,472 |
| CP dKV | 6,442,450,944 |
| Weight synchronization | 56,632,934,400 |
| 总计 | 89,660,719,104 |

该表按 workload 的语义分类。历史 native 接口部分 CP P2P 沿用 TP-compatible 编码，分析时需要使用 CP 图节点身份与 tag，不能仅按运输层字符串误计为 TP。world rank 到物理节点的精确映射见 [rank_map.csv](selected_sources/rank_map.csv)，ring 邻居见 [ring_neighbors.csv](selected_sources/ring_neighbors.csv)。[P1]

## 3. 网络、分包与有限存储

| 参数 | 当前值与解释 |
|---|---|
| 拓扑 | 4×4×4 torus；64 nodes；192 无向邻接边、384 有向边 |
| 物理节点编号 | `node = x + 4y + 16z`，world rank 使用独立显式映射 |
| 节点方向 | ±X、±Y、±Z 六方向 |
| 原始单 lane 速率 | 32 Gb/s |
| 每节点本地终端 | 30 个完整本地 TX/RX 终端 |
| 每节点总原始出带宽 | 30×32 = 960 Gb/s |
| Endpoint injection / ejection | 分别为 320 Gb/s **payload**，各自独立共享；full duplex |
| 每跳物理长度 | 1 m |
| 光纤传播 / fabric pipeline | 5 ns/m / 100 ns |
| Host admission | 每 native message 一次 1,000 ns，64 B 控制消息也计入 |
| 时间离散 | 960 ticks/ns；ASTRA 外层 callback 向上取整到整数 ns |
| 路由 | `XYZ_SIGNED_DATELINE_V3`，最短 signed XYZ |
| VC | 2 data VC + 2 control VC |
| Dateline | wrap 前 VC0，跨 wrap 及其后 VC1；仅进入更晚 XYZ 维度时重置 |
| 仲裁 | eligible data VC 头部间 packet round-robin；VC 内 FIFO |
| 控制优先级 | 最多连续 8 次控制服务；data age priority 500 ns |
| 控制物理通道 | 每方向永久 λ1 anchor，与数据共享该 lane |
| FEC / 误码 | 无 FEC，条件性 error-free 传输 |

外层 `network.json` 中的 Ring 字段属于 ASTRA 接口模板；真正物理拓扑、lane 序列化和 credit 行为由 T1 transport 实现。320 Gb/s 的 endpoint 限制也不表示中间节点的总 transit 带宽只有 320 Gb/s。[P1、P5]

| 分包或缓冲项 | 参数 |
|---|---:|
| 数据 packet payload | 1,024 B |
| Header / CRC / padding | 32 / 4 / 4 B |
| 线路编码 | 64b/66b |
| 满 packet 编码后长度 | 8,778 bits |
| Payload efficiency | 8,192 / 8,778 = 0.9332421964 |
| 最后一包不足 1,024 B | 仍使用完整 slot 的 8,778 wire bits，application 统计保留真实字节量 |
| Lease payload | 16,384 B |
| 普通控制 packet | 64 B payload，858 wire bits，96 B SRAM |
| Credit packet | 8 B decoded，66 wire bits |
| 每邻居输入缓冲 | 65,536 B |
| 两个 data VC | 各 30,720 B |
| 两个 control VC | 各 2,048 B |
| Credit quantum | 32 B |
| 满数据包占用 | 1,056 B SRAM，33 quanta |
| NIC 总缓冲 | 131,072 B，其中 data 129,024 B、control 2,048 B |
| Host staging 总缓冲 | 4,194,304 B，其中 data 4,190,208 B、control 4,096 B |
| Credit 处理延迟 | 20 ns |

Credit 返回等待真实 downstream SRAM 释放，再叠加处理、带内返回传输及排队。配置中的 230 ns 是无排队的名义 turnaround，不是发送后无条件 230 ns 恢复 credit 的定时器。Ejection 在 endpoint 实际完成前继续占用输入 SRAM，不使用无限拷贝缓冲。[P1、P5]

| 某方向物理 lane 宽度 | 每 data VC 的 main / auxiliary credit quanta |
|---|---:|
| 2–5 | 960 / 0 |
| 6 | 800 / 160 |
| 7 | 686 / 274 |

超过 5 lane 的端口以最多 5-lane primary 加独立 auxiliary 分支实现，不应将六、七条 lane 的总带宽直接当成一个整体 packet serializer。所有三个候选的 `tail_policy=off`，均未启用光功率 gating。[P3、P4、P5]

## 4. 模板的实际 lane 分配

下表由四张原始 binding map 与 ring 邻居表直接计算。`32×6` 表示该类 32 条无向物理边，每边配置 6 条互易 lane。`CP/W` 表示同一物理边同时属于两个 ring；`other` 表示不在上述逻辑 ring 中，但仍可由路由使用。TP 外侧指 Z=0、3 平面，TP 中间指 Z=1、2 平面。[P6]

| 物理边角色 | 无向边数 | B0 | S0 | G_C，M16 的首尾模板 | M16，中间合并模板 |
|---|---:|---|---|---|---|
| TP 外侧 | 32 | 32×5 | 32×5 | 32×6 | 32×6 |
| TP 中间 | 32 | 32×5 | 32×5 | 32×6 | 16×5 + 16×4 |
| CP 专用 | 16 | 16×5 | 16×6 | 16×7 | 16×6 |
| W 专用 | 16 | 16×5 | 16×6 | 16×2 | 16×6 |
| CP/W 共享 | 48 | 48×5 | 48×6 | 48×7 | 48×7 |
| 其他 | 48 | 48×5 | 32×4 + 16×2 | 48×2 | 48×2 |
| lane 配对总数 | 192 边 | 960 | 960 | 960 | 960 |

M16 将 W 专用边从 G_C 的 2 lane 提升到 6 lane，同时保留 CP/W 共享边的 7 lane 和 CP 专用边的 6 lane，以承接 bucket 中段以及 CP/W 尾部的共同需求。其代价主要落在部分 TP 中间边，并不是增加节点总 lane 数。每节点仍保持 30 个终端；每个 λ 有 6 个空间副本。一条邻接边超过 5 lane 表示允许同一波长的多个空间副本，并不表示增加到六、七种波长。

已核验四张 map 均有 1,920 个端点绑定行、960 对互易配对，所有配对保持波长一致，每节点恰有 30 个终端。详细宽度分布见 [lane_counts_by_role.csv](lane_counts_by_role.csv)。

## 5. M16 的真实重配过程

`W0` 是各节点最后一个 forward-attention 操作开始的语义事件。`Cend` 是各节点 bucket 2 完成事件。Node 0 协调器必须实际收到全部 64 节点的报告，之后才能发起相应 transaction；63 个远端报告使用真实带内传输。两种模板分别覆盖首尾段和完整的中间 bucket 区域，中间 bucket 的边界不再发起额外重配。[P4、P7]

| 重配参数 | 当前实现 |
|---|---|
| 策略 | `merged_two` |
| 初始 / 目标 / 归位图 | G_C / M16 / G_C |
| Transaction 数 | 2 |
| 每次改变节点 | 32 个，物理节点 16–47 |
| 每次改变端点行 | 224，其中仅 slot 变化 96 |
| 每次实际 remate | 64 对互易端点配对 |
| 控制协议 | `MultitemplateWireV5`；4 轮 request/ACK，64 B payload |
| 每次 transaction 带内帧 | 4×2×63 = 504 |
| 两次 transaction 带内帧 | 1,008，另有 126 个远端语义报告 |
| 固定额外 coordination 等待 | 当前 merged_two 控制器为 0；按实际带内控制传输和排空收费 |
| 光 switch blackout | 25 μs |
| RX recovery | 20 μs |
| Readiness poll | 50 ns |
| Drain | 等待实际旧 epoch 流量和 credit 状态排空 |
| 增量切换能量 | 每 changed node/event 为 1 μJ |
| 增量切换功率波形 | 每 changed node 0.04 W，持续 25 μs |
| 全更新切换能量 | 32×2×1 μJ = 64 μJ |

| Transaction | request 时刻 ms | 旧 epoch drain 时刻 ms | all-open 时刻 ms | request 到 all-open μs |
|---|---:|---:|---:|---:|
| G_C → M16 | 5.326831 | 5.335139 | 5.386736 | 59.905 |
| M16 → G_C | 57.278156 | 57.286465 | 57.338062 | 59.906 |

`controller_parameters` 继承的 `coordination_processing_ns=5000` 是旧控制器字段。最新 `MultitemplateController.h` 收齐语义报告后直接发出 PREPARE，没有独立增加这 5 μs；旧 profile 的 period、dwell 和收益阈值也不是该事件驱动策略的实际触发条件。

两次 request 到 all-open 总时长 119.811 μs，包含真实带内控制和排空过程。它是协议观测时长，不能直接当成 makespan 增量减掉，因为部分过程可与应用计算或其他流量重叠。完成时间按 `max(最后 optimizer 完成, all_open_final, ceil(native_transport_final_tick / 960)) - start` 计，包含归位以及最终运输层 drain。[P4]

## 6. 光器件、链路预算和功率

| 物理项 | 主结果采用的值 | 证据与边界 |
|---|---|---|
| 光架构 | 定制短距光 I/O，固定波长、按 lane 空间选择 | 逐跳电子转发，未使用跨节点光 hop bypass |
| 波段 | O band，约 1,310 nm | 设计选择；精确五个中心波长尚未列出 |
| 载波与间隔 | 每节点 5 个独立 CW/DFB；200 GHz | 设计假设，需要 filter/passband/FSR 验证 |
| 每载波 fanout | 6 | 已安装固定 fanout |
| 单 lane | 32 Gb/s，NRZ 物理假设 | 未完成本 selector fabric 的 32G 实测 |
| RX 门限 | −8 dBm/carrier 平均光功率 | 参考面是 RX filter-bank 入口 |
| 独立 margin | 2 dB | 工程设计余量 |
| 固定路径损耗 | 10 dB | TX coupling 1.5、RX coupling 1.5、调制平均损耗 6、其他 1 dB |
| 分配余损 | 1 dB | 理想 fanout 损耗已由乘 6 计入，不能再重复增加 |
| 额外 selector 路径损耗 | 0 dB | 当前主结果的条件假设 |
| 所需源光功率 | 18.973665961 mW/carrier | 按固定预算计算 |
| 源最大可用输出 | 40 mW/carrier | 定制工程目标，非现成器件实测额定值 |
| Laser WPE | 13% | 全输出区间使用常数的假设 |
| Source bank overhead | 0.2 W/node | 每节点源驱动与监测；无单独 SOA/TEC |
| Modulator + RX filter 热保持 | 6 mW/local TX/RX pair | 不包含额外 selector 保持 |
| EIC 参考项 | 5.14 pJ/bit，即 0.16448 W/local TX/RX pair | 从现有证据中的 `(7.08−1.94)×32G` 推导，含 TX/RX、SerDes 及相关本地接口 |
| EIC 不可缩减比例 β | 0.2 | 工程假设 |
| Common router/endpoint | 10 W/node | 公共支持电路的工程估计 |
| Selector hold / 额外 controller | 0 / 0 W/node | 当前主结果实际 resolved 值 |

每载波光功率按以下式子计算。[P1、P3、P4、P5]

\[
P_{\rm source,mW}=6\times10^{(-8+2+10+1+0)/10}=18.973665961.
\]

每节点五个光源的总光输出为 94.868329805 mW，二极管 DC 输入为 0.729756383 W。RX 门限已经把固定 RX drop/filter、PD/TIA 的综合效果放在接收机性能边界中，不应重复加同一损耗。调制器 driver、TIA、CDR 没有独立逐器件功率值，它们包含在合并的 EIC 系数内，不能再追加一份相同功耗。

| 功率组成 | 每节点 W | 全 64 节点 W |
|---|---:|---:|
| Common router/endpoint | 10.000000 | 640.000000 |
| 固定 EIC | 0.986880 | 63.160320 |
| 30 个 READY EIC variable | 3.947520 | 252.641280 |
| Modulator/RX filter 热保持 | 0.180000 | 11.520000 |
| Laser diode DC | 0.729756 | 46.704409 |
| Source bank overhead | 0.200000 | 12.800000 |
| Selector hold / 额外 controller | 0 | 0 |
| READY 稳态合计 | 16.044156 | 1,026.826009 |

B0、S0 和 M16 当前稳态网络功率相同，READY idle 与 active 功率相同；M16 的两次瞬态脉冲额外累计 64 μJ，峰值为 1,028.106009 W。B0/S0 峰值为 1,026.826009 W。三个候选共用 average 与 peak 上限 1,131.52 W。功耗积分边界是 **network device DC input**，没有把 GPU/HBM 计算能量计入网络节能百分比。[P3、P4、P5]

当前 M16 profile 中实际 `nodes.fixed_component_W` 的 selector/controller 均为 0，实际各光源 budget 的 `combined_selector_dB` 也为 0。继承的 `coefficient_evidence` 仍保留早期其他 pooled 架构的 3 dB、0.48 W、0.1 W 以及 selector radix 示例；这些描述性记录不是本次运行生效值。本次审计按真实 resolved node/source 参数记录，原始 profile 完整保留以便核对。

因此，现有结果支持的是当前条件光损耗、功率和延迟模型下的策略收益。M16 尚未完成具体 selector radix/layout、器件型号、串扰、精确波长/滤波器以及 32 Gb/s 实物 BER 的闭环验证。40 mW source cap 和常数 WPE 也仍是工程假设；这些边界会影响实物结论，不能将仿真 `FEASIBLE` 状态当成实测认证。

## 7. 来源与核验

- **P1** [F32 冻结参数原件](https://drive.google.com/file/d/1pUKBjit3XSDkN-OqjWGM9XAoHczhf9Tt/view)，本地副本 [F32_parameters.json](selected_sources/F32_parameters.json)。本文仅提取 GA1/W1 及三个所选候选使用的共同参数；原件包含历史研究配置，保留原字节和 SHA-256 供溯源。
- **P2** [GA1 B0 原始汇总](https://drive.google.com/file/d/1XPpwrFarkLubmKda9SfdiUQw6G1kxsu3/view)，本地 [GA1_B0.json](selected_sources/GA1_B0.json) 与 [GA1_input.json](selected_sources/GA1_input.json)。
- **P3** 最新 S0/A1 的真实 [profile](selected_sources/S0_profile.json)、[input manifest](selected_sources/S0_input_manifest.json)、[case receipt](selected_sources/S0_case_receipt.json)。
- **P4** 最新 M16 的真实 [profile](selected_sources/M16_profile.json)、[input manifest](selected_sources/M16_input_manifest.json)、[case receipt](selected_sources/M16_case_receipt.json)、[native protocol audit](selected_sources/M16_native_protocol_audit.json)。
- **P5** [基准 physical profile 原件](https://drive.google.com/file/d/1PnDqYrfuj21CMyc2rUVyTSX20RzZbTsE/view)，本地 [physical_profile.json](selected_sources/physical_profile.json)；传输契约见 [transport.json](selected_sources/transport.json)，计算参数见 [system.json](selected_sources/system.json)。
- **P6** 原始配对文件 [B0](selected_sources/balanced_bindings.txt)、[S0](selected_sources/S0.txt)、[G_C](selected_sources/G_C.txt)、[M16](selected_sources/M16.txt) 与 [ring neighbors](selected_sources/ring_neighbors.csv)。每行格式为 `node terminal direction service_slot peer_node peer_terminal`，terminal 的波长由 `terminal % 5 + 1` 给出。
- **P7** 最新实现中的 [MultitemplateController.h](selected_sources/MultitemplateController.h) 与 [event_map.csv](selected_sources/event_map.csv)。本文重配参数还以 P4 原生运行 audit 交叉核验。

本次静态核验通过了四张图的互易、波长保持、每节点终端数量和总配对数量检查；S0、M16 runtime profile 的 SHA-256 均与各自 input manifest 一致。没有在整理阶段重新跑一次完整训练更新，也没有把建议的敏感性参数扫描当成已经完成的结果。
