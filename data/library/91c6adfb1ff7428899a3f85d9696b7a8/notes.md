<!-- zotero:baa4426eaa7e021385dc-1-6VPIXBD8 -->
## Zotero 文献信息

**标题**：Towards Autonomous Accelerator Design: FPGA Accelerator Generation with SECDA

**来源 / 会议**：MLArchSys 2026（ISCA 2026 workshop）；arXiv 预印本

**URL**：https://arxiv.org/abs/2606.11117

**补充信息**：Known as: SECDA-DSE
arXiv: 2606.11117
Metadata verified: 2026-11-13
arXiv comments: Accepted to the Machine Learning for Architecture and Systems Workshop (MLArchSys), co-located with ISCA 2026

**标签**：LLM-driven FPGA Design；SECDA-DSE

---

### Zotero 阅读笔记 · AH6U3LPZ

# 论文阅读总结

自动预填的客观阅读摘要；未独立复现实验。阅读状态：未读。核实日期：2026-11-13。个人阅读区与重点摘录留空。

## 基本信息

- 标题：Towards Autonomous Accelerator Design: FPGA Accelerator Generation with SECDA

- 简称：SECDA-DSE

- 作者：Sharma, Vinamra; Fu, Xingjian; Haris, Jude; Cano, José

- 年份：2026

- 发表来源：MLArchSys 2026（ISCA 2026 workshop）；arXiv 预印本

- DOI / arXiv：[10.48550/arXiv.2606.11117](https://doi.org/10.48550/arXiv.2606.11117)；[官方论文页面](https://arxiv.org/abs/2606.11117)

- 阅读状态：未读

- PDF：[打开关联 PDF](zotero://open-pdf/library/items/QUHCTECQ)

## 研究问题

降低 FPGA 加速器架构参数、数据流和存储组织探索对人工经验的依赖。

## 核心方法

- 整体流程：结构化 DSE Explorer 生成候选，LLM Stack 结合 RAG 与推理指导配置，通过 SECDA 工具流和 FPGA 执行反馈迭代。

- LLM 的作用：解释设计上下文并引导架构配置探索。

- 工具与反馈机制：SECDA、SystemC、Vivado HLS 2019.2，综合/实现与板上执行形成反馈。

## 实验与结果

- 实验平台：Xilinx Zynq-7000；逐元素向量乘、二维卷积和矩阵转置三个加速器。

- 对比方法：三类生成设计的执行与资源使用对照；不把该可行性研究解释为对所有 DSE 方法的全面胜出。

- 指标：执行验证、延迟、硬件计算周期、资源利用率。

- 主要结果：三类设计均通过 FPGA 执行验证；Table I 分别报告卷积、向量乘、转置延迟为 163、135、238 ms。

## 贡献与局限

- 主要贡献：将 LLM 引导的探索纳入 SECDA 软硬件协同设计，并给出端到端 FPGA 执行证据。

- 局限及适用边界：本篇以三个算例和一类 FPGA 平台展示可行性；跨平台及大规模 DSE 效益仍需更广泛验证。

## 重点摘录

## 我的理解与疑问

## 核实依据与使用说明

来源：所附 PDF 的 Abstract、Evaluation、Table I 与 Conclusion；数值为作者报告。

后续请在 Zotero 阅读器创建原生高亮/批注，再“添加到笔记”以保留原文定位；本次未生成虚构页码或批注。
<!-- /zotero:baa4426eaa7e021385dc-1-6VPIXBD8 -->
