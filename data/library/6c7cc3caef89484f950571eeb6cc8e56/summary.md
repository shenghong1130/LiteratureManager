# LATCH：以确定性执行边界约束 LLM 的 FPGA 布线后优化

> 依据本地英文原文 `original.pdf`（arXiv:2610.16625v1）第 1–14 页；第 4、6、9–12 页的方法、验证定义、图表和限制为重点。数值均为作者报告，未在本机复现。架构/流程为简化重绘，研究建议不代表已实现功能。原文和本整理按 CC BY 4.0 署名并标明改动。

## 1. 基本信息

| 项目 | 内容 |
|---|---|
| 英文标题 | LATCH: LLM-Assisted Timing Closure Harness for Post-Route FPGA Optimisation |
| 中文标题 / 简称 | 用于 FPGA 布线后优化的 LLM 辅助时序收敛框架；LATCH |
| 作者 | Shu Gu、Matthew Youngman、Yuqin Zhao、Cristian Sestito、Ali Siddique、Ramesh Krishnamurthy、Danial Chitnis、Themis Prodromakis |
| 年份 / 来源 | 2026，arXiv 预印本；本地版本没有据以确认正式期刊卷期的信息 |
| DOI / 代码 | [10.48550/arXiv.2610.16625](https://doi.org/10.48550/arXiv.2610.16625)；[作者给出的 LATCH 仓库](https://github.com/aprilaihub/LATCH)（第 2 页） |
| 研究方向 | 布线后 DCP 优化、Agent 控制粒度、分支搜索、经验知识库、验证边界 |
| 主要工具 | Vivado 2025.1、RapidWright 2025.2.1-beta、MCP、九种专家 recipe、DCP、目标时钟 timing 与仿真 |

## 2. 研究背景与研究问题

后端 timing closure 的决策依赖具体的逻辑深度、扇出、放置距离、布线绕行和硬块位置。全流程换 seed/directive 的搜索昂贵，直接让 LLM 操纵底层工具又可能落入 syntax trap：脚本语法合理，却物理无效、验证失败，甚至拿不可用的 DCP 宣称时序改善。

本文不是主要研究 RTL 生成，而是在**已经完成放置布线的设计状态**上研究两件事：一轮尝试中应该给 Agent 多大操作自由；固定可靠的动作层之后，如何组织有限次数的搜索。把这两个实验拆开很关键：动作可靠性、搜索收益和模型能力不能混在一起归因（第 2–3 页）。

## 3. 核心创新点

1. **LLM 编排与确定性后端解耦。** 模型读证据、请求只读探针、给行动排序；工具层拥有执行、DCP 生成、测量和验证权，通过 MCP 通信（第 2–3 页）。
2. **共同工具底座上的三层控制粒度实验。** recipe 选择、直接 EDA 操作、构造过程最终使用同一固定命令集合；因此可比较“选择固定程序”与“自己构造工具过程”的可靠性代价（第 3、7 页）。
3. **受预算约束的 checkpoint 分支搜索。** 多轮阶段固定九个 expert recipes，仅改变顺序推理、分支和 KB，避免把收益错误归因于新增工具（第 9–10 页）。
4. **基于物理机制分析 action 的收益与风险。** 九个 recipe、2421 次尝试的统计揭示工具边界的重要性；RapidWright 改网表再交回 Vivado 的步骤比 Vivado 内部优化更易验证失败（第 11 页 Fig.9）。

## 4. 系统架构

```mermaid
flowchart TD
    A("输入 post-route DCP 与原时钟约束") --> B("确定性分析：时序、路径、扇出、物理距离")
    B --> C("MCP / LLM 编排与优先级排序")
    K("recipe 目录、搜索历史、可选 KB") --> C
    C -."只读 Deep Analysis".-> B
    C --> D("受控 executor：Vivado / RapidWright")
    D --> E("候选 DCP、路由状态与重测 timing")
    E --> G{"结构合法且相对父状态改善？"}
    G -->|是| F("保留 checkpoint 与分支 frontier")
    G -->|否| R("拒绝候选，记录原因，回到父状态")
    F --> B
    R --> C
    F --> O("最终候选的仿真功能检查")
```

图 1：按第 3 页 Fig.1、第 4 页 Fig.2、第 6 页验证定义重绘。结构/物理验证每个候选都做；多轮实验的功能仿真保留给最终发布结果，不能把它画成每个中间节点都经过完整仿真。

九种 recipe（第 4 页 Table II）分别针对 fanout、auto_pblock、net_swap、phys_opt、lut_cone、retime、memory_path_opt、hardblock_relocate、congestion_spread。fanout 与 lut_cone 额外使用 RapidWright；其余在 Vivado 内部操作。BRAM/DSP 的硬块列不能任意挪动，hardblock_relocate 主要改善周围软逻辑的相对局部性（第 5 页）。

## 5. 核心算法与实现方法

```mermaid
flowchart TD
    A("从 retained frontier 选择父 DCP") --> B("读取固定诊断；必要时只读探针")
    B --> C("Agent 返回动作优先级、置信度、风险与依据")
    C --> D("过滤重复序列和上次动作，确定性破同分")
    D --> E("隔离执行 recipe，生成并布线候选")
    E --> F{"重开、路由和目标时钟测量有效？"}
    F -->|否| R("保留失败日志，恢复父 checkpoint")
    F -->|是| G{"Fmax 相对父状态改善？"}
    G -->|否| R
    G -->|是| H("加入 retained set，更新跨分支队列")
    R --> I{"12 DCP 预算及扩展规则允许继续？"}
    H --> I
    I -->|是| A
    I -->|否| J("选择发布结果，执行功能测试并归档")
```

图 2：依据第 3–6 页和第 9 页多轮协议。一次执行不可行会自动重试一次；非法或退化结果不继续扩展，父状态保留。达到 WNS≥0 **不自动停止**，仍可在预算内改善频率（第 5 页）。

诊断包含 WNS、TNS、失败端点数、critical paths、扇出、placement spread 与 routing detour。高 spread 提示局部性问题，高绕行提示连接修复；这些是动作证据而非普遍因果定律。recipe 选择按优先级、置信度、低风险及固定顺序破同分；历史排除同一状态上的重复序列。

Deep Analysis 只在多轮实验使用。根节点最多六条命令，其他节点四条；十类探针按上下文开放，读取缓存或补跑分析，不改变设计。超出界限仍未给出模型排序时有固定中性排序 fallback；作者另提高预算复查，替代率低于 1% 且没有提高频率（第 6 页）。因此不能把所有行动都归因于模型自主决策。

频率估计采用原时钟 $T_{\mathrm{clk}}$ 与该目标时钟下的 WNS：

$$
F_{\max}=\frac{1000}{T_{\mathrm{clk}}-\mathrm{WNS}}\;\mathrm{MHz},\qquad
g=100\frac{F_{\max}^{\mathrm{candidate}}-F_{\max}^{\mathrm{root}}}{F_{\max}^{\mathrm{root}}}\%.
$$

此式的时间单位是 ns，来自报告估计，不能当作实际扫频板测。每步相对父 checkpoint 做接受判断，图表总增益则相对 root，二者口径不同。

## 6. 实验平台与评价指标

| 项目 | 配置及解释 |
|---|---|
| 数据 | 16 个 post-route DCP；15 个来自 FPL 2026 AMD Competition、1 个来自 RapidWright（第 6 页） |
| 跨设计划分 | 多轮：8 known、5 同家族重实现、3 新家族；KB 与 fitted heuristic 从 known 设计构建 |
| 单轮模型 | Claude Sonnet 5、DeepSeek v4 Flash/Pro、Gemini 3.6 Flash、GPT-5.6 Luna/Sol/Terra；按原文名称记录，不据此推荐当前服务 |
| 单轮样本 | 每控制层 16×7=112 个，三层合计 336；无 KB，最多提交一份最终候选 |
| 多轮模型/预算 | Sonnet 5、Gemini 3.6 Flash、GPT-5.6 Luna；每 run 最多 12 DCP；图中涉及 best-of 的重复选择 |
| 结构验证 | 每候选重开成功、路由完成/无错、按目标时钟重新 timing，非 all-clock 汇总 |
| 功能验证 | 最终候选：precheck + 五次确定性仿真，每次 200 输入向量；相同字节 checkpoint 继承证书 |
| 指标 | functional-pass rate、root-relative Fmax 增益、recipe 验证率、模型花费、phase time、wall time |

功能测试说明的是**所用测试上行为一致**，并非形式等价。单轮 functional-pass 的分母为全部分配的 112 次，超时不从分母删除；时序分布只统计通过功能检查的结果，包含零和负增益（第 7 页）。

## 7. 实验结果与分析

**第 7 页 Fig.5，单轮控制粒度：**

| 控制层 | functional pass | 通过样本中的 Fmax 中位增益 | 全部 112 次中改善的次数 |
|---|---:|---:|---:|
| Expert recipes | 98.2%（110/112） | +3.2% | 91 |
| Direct operations | 71.4%（80/112） | +3.4% | 67 |
| Constructed procedures | 17.9%（20/112） | 0% | 2 |

```mermaid
xychart-beta
    title "单轮控制粒度与端到端功能通过率"
    x-axis ["Recipe", "Direct", "Procedure"]
    y-axis "功能通过率 / %，各分母112" 0 --> 100
    bar [98.2, 71.4, 17.9]
```

图 3：第 7 页 Fig.5 数值重绘。Direct 的 +3.4% 是条件于通过的中位数，不应忽略较多失败，直接称它全面优于 recipe。Fig.6 又增加“实际执行所要求能力”的筛选条件，所以其通过次数与 Fig.5 不完全相同。

**第 9–10 页 Fig.8 及 III-C，多轮策略：**

| 机制 | 全库平均 Fmax 增益 | known / held-out 平均增益 | 正增益设计数 |
|---|---:|---:|---:|
| Fitted heuristic | 19.9% | 30.1% / 9.7% | held-out 中 5/8 无增益 |
| Sequential reasoning | 10.5% | 12.7% / 8.4% | 14/16 |
| Branching exploration | 16.0% | 20.9% / 11.1% | 16/16 |
| KB-guided branching | 20.3% | 28.6% / 11.9% | 15/16 |

```mermaid
xychart-beta
    title "12 DCP 预算下的报告平均频率增益"
    x-axis ["Heuristic", "Sequential", "Branching", "KB-guided"]
    y-axis "相对原始DCP的 Fmax 增益 / %" 0 --> 25
    bar [19.9, 10.5, 16.0, 20.3]
```

图 4：原文第 10 页汇总数据重绘。原文图使用 best-of 选择及不同模型重复设置，不能将该均值当作任意一次运行的期望值；这些是算术汇总口径，也不能和 PACT 的几何平均直接等同。

分支主要带来根节点广度：作者称约 68% 的最好收益可以一次干预取得，三个 opening 比单条轨迹更不易锁死；后续候选边际收益减小。KB 改善高收益动作选择，但其数据来自 known 集，提升并不完全跨设计。heuristic 在已知集更强、held-out 频繁无改善，说明固定线性评分可能失配；反过来 KB 也不是所有设计都最优，branching 实际覆盖正增益设计更多。

第 11 页 Fig.9 的 recipe 平均**相对起始 DCP**收益 / 验证率：hardblock_relocate 41.4 MHz / 95.1%，memory_path_opt 36.5 / 96.9%，auto_pblock 34.8 / 81.0%，fanout 14.3 / 38.2%，lut_cone 6.5 / 76.4%。这是被选择尝试的统计，不能当作对任意状态执行一次的无偏期望；后两项的验证风险来自跨工具网表修改，必须额外把关。

原文案例甚至出现“只部分放置、看似提高 105 MHz 且 slack 为正”的 auto_pblock 输出，被结构 gate 拒绝（第 11 页）。这说明指标好看不能替代产物有效性。Fig.10 图示模型费用中位数约 Luna \$0.09、Gemini \$0.53、Sonnet \$1.89；这些是实验时的运行花费，不是当前报价。模型分析占 phase time 4.6–6.7%，执行和诊断占 91–92%；优化工具调用质量比只追求便宜模型更关键。

## 8. 局限性与不足

**作者讨论（第 12 页 IV）**：局限于一个器件家族/工具版本；KB 由八个 known 设计提炼；recipe 偏重放置布线，逻辑重构能力有限；更大胆的网表重写需要形式或更广泛等价检查；每跨工具边界都应重新实施“只提交改善”的判断。

**总结者分析**：单轮存在 PicoBlazeArray 的工程延续、上下文和 provider 例外，不能当成完全冻结的独立重复；多轮 best-of 数据并不充分代表一次运行方差。最终输出的抽样仿真无法覆盖所有输入、状态和 CDC 行为。功耗、面积优化只是可扩展方向，不是已证实成果。recipe 名字带“retime”不意味着对任何设计都可无条件安全移动寄存器。

## 9. 可复现性分析

第 2 页提供作者仓库，第 4–7 页给出动作、预算与验证策略。完整复现仍需输入 DCP、Vivado/RapidWright 精确版本、模型端点、原时钟和原始日志；只拿到开源脚本不代表有 benchmark 和商业许可证。本次没有下载代码运行，也没有重新验证仓库当前可用性。

建议先用一个已签核小 DCP 实现确定性分析、无修改 round-trip 和路由/时序 gate；随后接一项 Vivado 内部 recipe，再测试 RapidWright 往返；接入 MCP 后固定动作和预算比较 heuristic、sequential、branching、KB。复查每个发布结果的独立仿真与失败日志，明确区分原文 recipe 复现和另写的替代实现。

## 10. 对毕业设计的启发

这篇与“LLM + MCP + Vivado”的关联最直接：**模型的权限边界和确定性验收是架构的一部分**。可借鉴 typed action、只读 probes、checkpoint 派生证据、父状态回退与完整 run history。MCP 的工具调用不等同于任意 Tcl；对象范围、允许命令和产物身份应由工具层约束。

研究可比较什么时候停留在 expert recipe、什么时候提升到受控 direct 操作，以及如何根据证据不确定性分配分支预算。创新点应是可检验的新决策/验证机制，而不是重复论文已做的 MCP、分支或 KB。指标需同时报告成功率、有效候选数、Fmax、预算与费用，避免只展示幸存候选最佳结果。

## 11. 与 EventHDR-FPGA 的结合点

已核查现有 `q12_weight.sv`、`quant_core.sv`、`axi_master_mux_multi.sv` 和 `scripts/run_impl.tcl`。后者实际先打开工程、启动 impl 到 bitstream，再输出 utilization、timing、RAM 报告；它是全实现流程，不是现成的 LATCH checkpoint action 服务。EventHDR 当前也没有据此确认的 MCP recipe 接口。

项目中 K_Q 权重和三拍量化已存在，应先从布线后报告定位实际瓶颈：如果是量化宽乘到控制路径，可能需要检查 DSP 周围放置及有效信号；若是 AXI/MIG 等待主导，则 Fmax 调优未必改善每窗时间。上述只是待验证诊断，不宣称当前已定位到这些关键路径。

| 接入点 | 可做的适配 | 必须保持 |
|---|---|---|
| `run_impl.tcl` 产物 | 另行导出带约束哈希的 post-route DCP，封装受控 report/优化工具 | 原器件、时钟/XDC，不通过放宽周期制造改进 |
| `quant_core`、权重路径 | 在可用 DCP 上试受限 phys_opt、局部性修复 | 定点数值、舍入、三拍 valid、复位和状态语义 |
| AXI / scratch / MIG | 用已有 TB 加强 backs-pressure 与队列验证 | RMW 原子序、写响应归属、4KB 边界、ping-pong |
| 端到端预处理 | 比较基线与 gated 候选的输出、每窗周期和资源 | 原 Python / TB / golden 不被 Agent 修改；IP 封装及 PS/PL 接口一致 |

如果需要改流水级数，就已超出纯 post-route 物理调优，应进入前端 RTL 功能验证再重新实现，不能沿用旧证书。PS/PL、AXI DMA/DDR、板级运行还需独立验证，不能用 post-route Fmax 改善替代完整系统验收。

## 12. 阅读重点与关键术语

顺序：第 3–4 页总图与 recipe 表 → 第 6 页验证频率/功能检查 → 第 7 页通过率 → 第 9–10 页多轮对照与泛化 → 第 11 页风险/成本 → 第 12 页限制。重点理解 STA、DCP、物理网表、路由合法性和抽样仿真的边界。

| 英文术语 | 中文名称 | 基本含义 | 本文作用 |
|---|---|---|---|
| DCP | 设计检查点 | 保存实现网表、放置和路由 | 搜索状态与回退单位 |
| Harness | 执行编排框架 | 管理接口、证据、动作和验收 | 约束模型决策的工程边界 |
| Recipe | 专家操作配方 | 固定且可复用的优化过程 | 可靠动作层 |
| Frontier | 搜索前沿 | 可继续扩展的保留状态集合 | 分支与全局行动排序 |
| Routing detour | 布线绕行 | 路径比直接物理距离更长 | 指导局部连接修复 |
| Structural / functional validation | 结构 / 功能检查 | 物理可用与测试行为一致 | 不同频率、不同成本的两类关卡 |
| Phase / wall time | 阶段累计 / 墙钟时间 | 任务耗时总和与实际经过时间 | 分辨并发收益与工具成本 |
