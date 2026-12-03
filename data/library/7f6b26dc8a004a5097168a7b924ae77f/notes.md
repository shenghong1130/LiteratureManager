<!-- zotero:baa4426eaa7e021385dc-1-EKGDWEPD -->
## Zotero 文献信息

**标题**：PACT: Post-route Agentic Checkpoint Tuning for FPGA Timing Closure

**来源 / 会议**：FPT 2026（已接收；附件为 arXiv 预印本）

**URL**：https://arxiv.org/abs/2608.23602

**补充信息**：Known as: PACT
arXiv: 2608.23602
Metadata verified: 2026-11-13
arXiv comments: Accepted to the 2026 International Conference on Field-Programmable Technology (FPT 2026)

**标签**：LLM-driven FPGA Design；PACT

---

### Zotero 阅读笔记 · SVSCC7RH

# 论文阅读总结

自动预填的客观阅读摘要；未独立复现实验。阅读状态：未读。核实日期：2026-11-13。个人阅读区与重点摘录留空。

## 基本信息

- 标题：PACT: Post-route Agentic Checkpoint Tuning for FPGA Timing Closure

- 简称：PACT

- 作者：Lin, Huan; Li, Kunlong; Wang, Lingli; Wang, Zhiang

- 年份：2026

- 发表来源：FPT 2026（已接收；附件为 arXiv 预印本）

- DOI / arXiv：[10.48550/arXiv.2608.23602](https://doi.org/10.48550/arXiv.2608.23602)；[官方论文页面](https://arxiv.org/abs/2608.23602)

- 阅读状态：未读

- PDF：[打开关联 PDF](zotero://open-pdf/library/items/8GHN7LIT)

## 研究问题

自动执行 post-route ECO 优化，避免改善时序的局部改动破坏路由、hold/pulse-width 安全或检查点可重放性。

## 核心方法

- 整体流程：从 DCP 提取证据，profile-driven recipe planner 选择结构化 Vivado/RapidWright 动作；隔离工作区中试探，验证通过且改善时序才晋升候选，否则回退，并记录案例。

- LLM 的作用：基于检查点证据辅助局部动作选择；受类型化技能及验证门约束。

- 工具与反馈机制：Vivado 2025.1、RapidWright 2025.1；时序、路由合法性和检查点可用性反馈。

## 实验与结果

- 实验平台：35 个 UltraScale+ xcvu3p-ffvc1517-2-e post-route 检查点；Ubuntu 22.04，8 核/32 GB 限额。

- 对比方法：DATuner、自由形式 Codex Agent；另有 Scripted 和 phys_opt sweep 消融。

- 指标：validation-clean Fmax、运行时间、token 成本；开发/留出设计拆分。

- 主要结果：作者报告几何平均 Fmax 改善 22.30%，DATuner 为 15.14%，Codex Agent 为 9.78%。留出集 PACT 与 Scripted 分别为 5.70% 和 5.54%。

## 贡献与局限

- 主要贡献：将后布线优化定义为有验证门的检查点状态转移，结合局部动作、回退和尝试记录。

- 局限及适用边界：动作和器件覆盖有限；论文把功能等价视为动作构造保持的性质，验证门本身并非独立形式等价检查。留出集增益主要由结构化动作与执行约束支撑。

## 重点摘录

## 我的理解与疑问

## 核实依据与使用说明

来源：所附 PDF 的实验设置、主结果、Table IV 与方法中的验证策略；为作者报告。

后续请在 Zotero 阅读器创建原生高亮/批注，再“添加到笔记”以保留原文定位；本次未生成虚构页码或批注。
<!-- /zotero:baa4426eaa7e021385dc-1-EKGDWEPD -->
