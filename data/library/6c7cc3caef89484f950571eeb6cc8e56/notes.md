<!-- zotero:baa4426eaa7e021385dc-1-YUNTZIAS -->
## Zotero 文献信息

**标题**：LATCH: LLM-Assisted Timing Closure Harness for Post-Route FPGA Optimisation

**来源 / 会议**：arXiv

**URL**：https://arxiv.org/abs/2610.16625

**补充信息**：Known as: LATCH
arXiv: 2610.16625
Metadata verified: 2026-11-13
arXiv comments: 14 pages, 11 figures, 4 tables. Code: this https URL

**标签**：LATCH；LLM-driven FPGA Design

---

### Zotero 阅读笔记 · WJPJBP4Q

# 论文阅读总结

自动预填的客观阅读摘要；未独立复现实验。阅读状态：未读。核实日期：2026-11-13。个人阅读区与重点摘录留空。

## 基本信息

- 标题：LATCH: LLM-Assisted Timing Closure Harness for Post-Route FPGA Optimisation

- 简称：LATCH

- 作者：Gu, Shu; Youngman, Matthew; Zhao, Yuqin; Sestito, Cristian; Siddique, Ali; Krishnamurthy, Ramesh; Chitnis, Danial; Prodromakis, Themis

- 年份：2026

- 发表来源：arXiv

- DOI / arXiv：[10.48550/arXiv.2610.16625](https://doi.org/10.48550/arXiv.2610.16625)；[官方论文页面](https://arxiv.org/abs/2610.16625)

- 阅读状态：未读

- PDF：[打开关联 PDF](zotero://open-pdf/library/items/Z9DK5IFW)

## 研究问题

在已有布线结果上自动改善 FPGA 时序，同时控制代理操作的不可靠性和实现成本。

## 核心方法

- 整体流程：LLM 编排层读取检查点证据并选择动作；确定性后端执行专家配方、验证候选，仅保留频率改善的结果；比较顺序、分支和知识库引导搜索。

- LLM 的作用：解释时序证据、选择优化配方并组织搜索；与物理执行分离。

- 工具与反馈机制：Vivado 2025.1、RapidWright 2025.2.1-beta；检查点、时序、结构及确定性仿真验证反馈。

## 实验与结果

- 实验平台：16 个 FPGA 设计、7 个 LLM；单轮控制粒度实验及多轮搜索实验。

- 对比方法：专家配方、直接 EDA 操作、模型构造过程；拟合启发式、顺序、分支与知识库引导搜索。

- 指标：功能验证通过率、Fmax 改善、尝试次数与开销。

- 主要结果：摘要报告配方/直接操作/构造过程通过率为 98.2%/71.4%/17.9%；多轮顺序、分支、知识库策略平均改善为 10.5%/16.0%/20.3%。

## 贡献与局限

- 主要贡献：系统研究代理控制粒度的可靠性与时序收益，并提供确定性执行后端和专家配方体系。

- 局限及适用边界：功能验证基于有限输入的仿真，不构成一般形式等价证明；结论受动作库、设计分布及工具版本影响。

## 重点摘录

## 我的理解与疑问

## 核实依据与使用说明

来源：所附 PDF 的 Abstract、工具流程与验证方法、实验与结论；未独立复现实验。

后续请在 Zotero 阅读器创建原生高亮/批注，再“添加到笔记”以保留原文定位；本次未生成虚构页码或批注。
<!-- /zotero:baa4426eaa7e021385dc-1-YUNTZIAS -->
