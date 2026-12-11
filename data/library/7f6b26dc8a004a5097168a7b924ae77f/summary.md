# PACT：把 FPGA 布线后调优建模为带验证门控的检查点状态转移

> 阅读依据：本地 `original.pdf`，arXiv:2608.23602v2，PDF 第 1–9 页。页码按阅读器计。方法图为简化重绘，实验图仅重绘原表数据。结果由作者报告，未运行论文工具或复现板级实验；研究建议另作标识。原文及衍生整理依 CC BY 4.0 分发。

## 1. 基本信息

| 项目 | 内容 |
|---|---|
| 英文标题 | PACT: Post-route Agentic Checkpoint Tuning for FPGA Timing Closure |
| 中文标题 / 简称 | 面向 FPGA 时序收敛的布线后智能体检查点调优；PACT |
| 作者 | Huan Lin、Kunlong Li、Lingli Wang、Zhiang Wang；前两位同等贡献 |
| 年份 / 来源 | 2026；本地 v2 预印本，arXiv 元信息标注 FPT 2026 接收 |
| DOI / arXiv | [10.48550/arXiv.2608.23602](https://doi.org/10.48550/arXiv.2608.23602)；2608.23602v2 |
| 代码 | [原文第 9 页参考文献 37 的匿名仓库](https://anonymous.4open.science/r/PACT-552C)；正文称接收后开源，未在本次实际下载/验证完整性 |
| 研究方向 | post-route ECO、DCP 状态管理、Agent 工具调用、验证门控、预算受限优化 |
| 技术 / 工具 | Vivado 2025.1、RapidWright 2025.1、typed skills、MCP 工具服务、GPT-5.5、原约束下 STA |

## 2. 研究背景与研究问题

到后端阶段，设计已有合法放置布线状态；重新从 RTL 跑全流程可能丢掉已有的优良局部结构。ECO 允许对关键网、单元或区域做小改动，但局部改善 setup 也可能破坏路由、hold、pulse width，甚至写出不能重新打开的 DCP。传统 flow tuner 主要搜索全局 directive/seed，不直接利用具体路径、对象和物理证据。

PACT 的核心问题不是“模型能否写 Tcl”，而是“如何把可解释的工具动作绑定到正确的 accepted state，隔离试验并验收，然后确保失败不污染后续状态”。因此其关键贡献包含动作表示、产物身份和回退纪律；不能单独把平均收益归功于底层 LLM。

## 3. 核心创新点

1. **Validation-gated 状态转移。** 候选只从当前 accepted DCP 复制派生，合法且改善才提升；拒绝结果不累积修改，保留可追溯试验记录（第 3–5 页）。
2. **Profile-driven recipe planner。** 从原 DCP 重生成 timing、critical path、routing、fanout 等 profile，将“高扇出+线延迟主导”映射到复制/局部重布线等候选，再由 Agent 排序，而非自由生成任意后端脚本（第 3–4 页）。
3. **Typed skill 与无 shell 的 executor。** 类型、目标、参数、前提、检查及成本先通过 admissibility；受控 Vivado/RapidWright 调用返回固定产物集合，Agent 不直接改 DCP（第 4–5 页）。
4. **预算和经验内聚于一次 run。** case record 记录已试动作与失败，抑制相同状态重复尝试；不把它夸大成跨设计训练记忆。消融显示未见设计的收益很大程度来自动作与门控，而非 LLM 的额外优势（第 8 页）。

## 4. 系统架构

```mermaid
flowchart TD
    A("accepted DCP、原时钟与验证策略") --> B("报告 bundle 与 timing profile")
    B --> C("Agent + recipe planner")
    M("预算、候选队列、run 内 case record") --> C
    C --> D("类型、对象、前提和成本检查")
    D --> E("隔离目录中的 Vivado / RapidWright skill")
    E --> F("候选 DCP、timing、route、日志与耗时")
    F --> G{"验证有效且 setup 改善？"}
    G -->|是| H("提升为 accepted state")
    G -->|否| R("拒绝；accepted state 保留")
    H --> B
    R --> M
```

图 1：按第 4 页 Fig.1、第 5 页 Algorithm 1 重绘。Vivado 负责打开/写 DCP、实现、报告与 signoff；RapidWright 提供低层对象访问和支持的修改。诊断不改变 accepted state，候选执行则只能在副本上进行。

## 5. 核心算法与实现方法

```mermaid
flowchart TD
    A("验证输入 DCP") --> B{"输入可用？"}
    B -->|否| X("返回输入验证失败")
    B -->|是| C("构建当前状态并生成候选队列")
    C --> D{"仍有预算和候选？"}
    D -->|否| O("返回最佳已验证 DCP 与报告")
    D -->|是| E("弹出最高优先级行动")
    E --> F{"类型、对象、前提、成本、重复检查通过？"}
    F -->|否| S("记录 skip")
    S --> D
    F -->|是| G("从 accepted DCP 隔离执行")
    G --> H("重开与路由、hold、pulse-width 等 gate")
    H --> I{"原约束下 WNS 改善超过阈值？"}
    I -->|是| J("提升候选，更新 accepted state")
    I -->|否| R("丢弃候选并记录拒绝原因")
    J --> C
    R --> C
```

图 2：依据第 5 页 Algorithm 1 / III-E。执行失败也保持 accepted state。这里的“丢弃”针对隔离试验产物，不是删掉原始输入或覆盖受保护设计。

动作空间（第 4 页 Table II）有五类局部 ECO：fanout replication、local rerouting、local re-placement、logic restructuring、floorplanning；三类 global fallback：directive sweep、re-place/route、clock retargeting；一类 non-mutating diagnostics。暂时收紧时钟是施加优化压力，最终测量仍必须回到**原时钟与 timing exceptions**，不能通过放宽约束制造改善。

接受条件是验证集 $C$ 通过且

$$
s(D')>s(D_{\mathrm{best}})+\epsilon,\qquad\epsilon=0.5\,\mathrm{ps}=0.0005\,\mathrm{ns}.
$$

注意原文使用严格大于；阈值很小，复现必须保持工具测量精度。验证包含重开、完整路由、无路由错误、hold/pulse-width/minimum-period/设计一致性与 I/O/clock 定义。原文明确：**功能等价由动作按构造保持，不属于这里独立执行的 C 检查**；没有给出每次 ECO 都跑独立形式等价的实验，不能过度解读“validation-clean”。终止由时间、token、trial 预算或无 admissible candidate 触发，不保证全局最优。

## 6. 实验平台与评价指标

| 项目 | 原文设置 |
|---|---|
| 数据与器件 | 35 个 post-route DCP；`xcvu3p-ffvc1517-2-e`，AMD UltraScale+（第 5–6 页） |
| 划分 | 27 development + 8 held-out；经典/HLS、计算数据通路、大系统、生成压力设计 |
| 后端 | Vivado 2025.1、RapidWright 2025.1 |
| 主机资源 | Ubuntu 22.04；i7-12700；每次 8 核、32 GB RAM |
| Agent 模型 | GPT-5.5；PACT 与自由 Codex Agent 使用同模型、知识和 MCP 工具 |
| 时间预算 | 两种 Agent 每设计 1 小时；DATuner 无此上限，按自身搜索预算结束 |
| DATuner 搜索空间 | 47250 个 directive、fanout limit、临时 clock factor 等组合 |
| 主指标 | 同一原约束与验证策略下最佳 validation-clean Fmax；总耗时、token 费用和动作次数 |

频率估计为 $F_{\max}=1000/(T-\mathrm{WNS})\;\mathrm{MHz}$，T/WNS 单位 ns；这是 STA 派生指标。跨设计汇总先取频率比值，再求几何均值：

$$
G=\left[\prod_{i=1}^{N}\frac{F_i^{\mathrm{method}}}{F_i^{\mathrm{original}}}\right]^{1/N}-1.
$$

因此不能把“每设计百分点差的算术平均”当成 Table IV 的 G，也不能把 setup 变好当作 hold 一定安全。

## 7. 实验结果与分析

**第 6–8 页 IV-E、Fig.2/3 和 Table IV：**

| 方法 | Dev 27：Fmax 几何均值增益 | Test 8 | All 35 | 平均墙钟耗时 | 平均 token cost / DCP |
|---|---:|---:|---:|---:|---:|
| PACT | 27.70% | 5.70% | 22.30% | 2140 s，约 36 min | \$0.16 |
| Scripted，同动作/gate/预算，无 LLM | 16.78% | 5.54% | 14.11% | 原表未给 | 无 LLM |
| phys_opt sweep | 3.53% | 1.12% | 2.98% | 原表未给 | 无 LLM |
| DATuner，无一小时上限 | 18.39% | 4.80% | 15.14% | 16070 s，约 4.5 h | 无 LLM |
| Free-form Codex Agent | 12.70% | 0.47% | 9.78% | 1524 s，约 25 min | \$3.81 |

![PACT：开发集、留出集与全库频率增益对照](./figures/comparison.svg)

图 3：根据第 8 页 Table IV 自行绘制的分组柱状图。单位为相对原始 DCP 的 Fmax 增益百分比，统计为各划分内的几何均值；不是原文截图，也不是本人的复现结果。图中不同数据集的差距用于观察泛化，不可将其当作同一设计上的消融曲线。

PACT 在 35 例中 27 例取得最好或并列最好；平均每 DCP 2.6 次修改性 backend action，DATuner 约 12 次完整 P&R，Codex 约 60 次 tool call（第 6–7 页）。这些计数粒度不同，不能当成“每次工具调用效率提升了固定倍数”。

代表性原始→优化 Fmax：BOOM SoC 48.2→91.9 MHz、TCAM 561.8→831.9 MHz；拥塞受限设计可能只有很小空间，保留原 DCP 比强行产生改动更合理（第 7 页）。DATuner 在 30/35 设计更慢，逐设计时间比几何平均为 6.4×；这不等于平均耗时 16070/2140 的比值。费用 24.5× 也是逐设计口径，不能要求它等于表中四舍五入后 \$3.81/\$0.16（第 7–8 页）。

最重要的限制来自消融：Test 上 PACT 5.70% 与 Scripted 5.54% 很接近，LLM 的额外优势主要在开发集；因此泛化收益更应归因于结构化动作和安全执行，而非“LLM 学会了任意后端”。五个跨设计 evidence transfer 实验也没有明显差异，case record 的实际作用主要是 run 内去重和可审计性（第 8 页 IV-F）。

## 8. 局限性与不足

**作者指出**：跨设计证据的增益有限；未来扩展 multi-clock、cross-die、power-aware 优化（第 8 页）。**总结者分析**：单一器件及工具版本、压力设计与真实项目分布不同；受限动作保功能是设计假设，需要具体变换证明或独立验证支撑；没有进行所有输入的形式等价论证；小幅 WNS 门槛涉及测量精度。开发/留出落差较大，不能用总体 22.30% 预测 EventHDR。没有完整功耗测量，频率改善不能推出能耗改善。

与 LATCH 相比，二者都强调确定性 backend，但实验设计、动作、验证和均值口径不同，不是同平台同预算的直接竞赛。不能因为两个数字相近就比较优劣。

## 9. 可复现性分析

原文给出匿名仓库地址、动作表、算法、器件、模型、时间与资源配置；完整复现仍依赖 35 个 DCP、原约束、模型端点、商业 Vivado、RapidWright 和脚本。不能把第 9 页开源 benchmark 链接视为已交付作者采用的全部实现后检查点。本次未下载缺失论文、未运行其工具或验证匿名仓库当前状态。

建议先验证一个自己的 DCP 重开/原约束测量，再封装无修改 round-trip 和一项局部优化；做拒绝路径、无产物、路由失败、hold 退化与预算耗尽测试。最后比较 Scripted、自由 Agent 与受控 Agent，固定同模型、知识、工具和验证口径。保留每个 trial 的父状态哈希、目标对象、候选哈希、完整报告与接受理由。

## 10. 对毕业设计的启发

最适合作为 MCP–Vivado 后端闭环的参考：工具参数定义可验证的 action schema，执行在独立工作区，模型没有直接写入 accepted DCP 的权力，报告必须与候选同源。可把 RTL 生成和后端 ECO 分为不同阶段与权限域：RTL 改功能结构必须重新仿真/综合；后端 action 保持接口和原约束，并重新 signoff。

潜在研究点是更细的时序证据解析、不确定动作的验证升级、RTL 与 DCP 两级预算分配，以及“提升很小/风险高时拒绝”的策略。需要与强 Scripted 基准比较，因为原文已经表明大部分未见设计收益不一定需要 LLM。typed action、回滚、MCP 和 case record 是已有贡献，不能直接复用为个人创新声明。

## 11. 与 EventHDR-FPGA 的结合点

已核查实际 `run_impl.tcl`、`q12_weight.sv`、`quant_core.sv`、`axi_master_mux_multi.sv`、Python 参考及接口文档。项目目标 AXU15EG / XCZU15EG，与 PACT 的 xcvu3p 不同；现有 Tcl 跑完整 impl 到 bitstream，并非 PACT executor。

可新增**研究性、受控**的 DCP 导出与 report 工具，建立输入 DCP → 原时钟 STA → 合法动作 → isolated candidate → route/hold/setup gate 的链路。候选目标应由真实 timing report 选出，不预设量化模块或 AXI 一定是关键路径。现有 quant_core 已有三拍宽乘/校正，q12_weight 已用倒数乘法；不能再把这些既有优化当作新贡献。

| 可能对象 | 可借鉴动作/方法 | 需要额外检查 |
|---|---|---|
| 算术流水与高扇出 valid/control | 受限 phys_opt、复制、局部性修复 | 三拍对齐、复位、舍入、Q12 守恒与数值 golden |
| AXI mux、scratch、MIG | 先分清物理延迟和等待周期，再决定 ECO 或 RTL 改造 | RMW 原子顺序、B 响应归属、4KB 边界、背压与多在飞队列 |
| PS/PL 与 IP 封装 | accepted 产物携带约束、接口及资源证据 | AXI-Lite 寄存器、DataMover/DDR 路径、时钟/CDC、上板软件 |

系统对比应同时报告 Fmax/WNS/TNS、资源、每事件/每窗周期、DDR 带宽和三路输出校验；单独加速 post-route 时钟并不保证内存受限通路提速。若涉及改数据位宽、量化或流水级数，已是前端功能变换，必须重跑 Python/RTL/系统验证，不可沿用“由构造等价”的旧假设。本文总结不声称完成这些实验。

## 12. 阅读重点与关键术语

顺序：第 4 页 Fig.1、Table II → 第 5 页 Algorithm 1 和 gate → 第 6 页配置与公平性 → 第 8 页 Table IV → 第 7 页耗时/费用 → 第 8 页泛化限制。前置知识是 DCP、ECO、STA、hold 与 setup、Vivado Tcl、RapidWright 和回退式搜索。

| 英文术语 | 中文名称 | 基本含义 | 本文作用 |
|---|---|---|---|
| ECO | 工程变更 | 对已实现设计做局部修改 | 避免从零全流程搜索 |
| Accepted / candidate state | 已接受 / 候选状态 | 可继承的基线与待验收副本 | 控制失败污染 |
| Typed skill | 有类型工具能力 | 有操作、对象、参数及前提的调用 | 限制自由脚本风险 |
| Validation-clean | 满足指定验证策略 | 路由、时序等条件通过 | 必须明确不等于独立形式等价 |
| Clock retargeting | 时钟目标重设 | 临时收紧以施加优化压力 | 最终必须按原约束评分 |
| Case record | 运行内案例记录 | 动作、状态、结果与拒绝理由 | 去重、抑制重复失败 |
