# LiteratureManager v1.0.0

## 1. 项目介绍

LiteratureManager 是面向个人科研阅读的 Windows 本地 Web 应用，用于整理 PDF、多级分类、英文及中文阅读、Markdown 总结与笔记。翻译可选择 PDF2ZH 高保真引擎或 LLM 段落引擎，支持免费在线服务和本地 Ollama。数据保存在本机，默认仅监听回环地址 **[http://127.0.0.1:8000](http://127.0.0.1:8000)**。

项目位置：`D:\我\大学\LiteratureManager`。Phase 1 基础文献管理与 Phase 2 翻译系统已集成，包含 Zotero 只读、复制式迁移。没有 API Key 时，管理、阅读、手写笔记及本地 Ollama 翻译均可使用；本地翻译需要先安装模型。

## 2. 系统界面

以下为当前界面的实际浏览器截图，使用获准公开的 PACT 原文及本机已有 PDF2ZH 译本；列表搜索限定为 PACT。总结依据原文整理，实验图重绘论文数据，不代表本项目复现实验。

三栏工作台：左侧分类、中间文献列表、右侧阅读与笔记，支持调整栏宽和专注阅读。未选择文献时显示“请选择文献”，空文献库显示“导入文献”；底部说明栏已移除。

![三栏文献管理工作台](doc/验收截图/01-三栏主界面.jpg)

PDF.js 连续原文阅读：

![英文 PDF 阅读](doc/验收截图/02-英文PDF阅读.jpg)

中文阅读与双语对照：生成的译文使用页面及段落映射；无可靠映射的异页数附件可独立阅读。

![中文译文与双语对照](doc/验收截图/03-双语对照.jpg)

总结支持表格、公式及可放大的 Mermaid 图，与阅读笔记共用渲染器：

![Markdown 总结与架构图](doc/验收截图/04-Markdown笔记.jpg)

## 3. 主要功能模块

| 模块 | 功能 | 实现与验证状态 |
|---|---|---|
| 文献管理 | 单个、批量、拖拽导入 PDF；提取和编辑元数据；重命名、删除、独立导出 | 已实现；哈希与 DOI 去重已测试 |
| 多级目录管理 | 新建、重命名、移动、删除目录；同篇文献加入多个分类 | 已实现；循环关系拒绝，删除分类保留文献 |
| 搜索与收藏 | 标题、作者、关键词、DOI 搜索；收藏、最近阅读、未分类及排序 | 已实现并测试 |
| PDF 阅读 | 连续多页、附近页面懒渲染、文本选择、全文搜索、适应页面 / 宽度、自定义缩放、全屏；详情滚动、折叠及沉浸阅读 | 已实现；真实 PACT 连续画布、标题滚出、沉浸切换及 800–1440px 栏宽拖动通过浏览器检查 |
| 中文翻译 | PDF2ZH：中文 / 双语 PDF；LLM：全文、指定页或段落，中文 PDF / Markdown / JSON；术语表；已有中文附件 | 双引擎代码已集成；真实验证结果见下方安装与验收说明 |
| 双语对照 | 按原文页分组连续阅读；重排译文一对多页映射；PDF / 段落对照；PDF2ZH 交替双语 PDF | 映射单元测试通过；真实 PACT 双栏画布与当前连续阅读界面已在浏览器检查 |
| 翻译任务管理 | 统一任务、进度、取消与错误；LLM 检查点和有限重试；PDF2ZH 官方事件与缓存 | LLM 支持暂停 / 继续；PDF2ZH 不支持暂停 / 断点恢复，重启后标为失败，须新建任务 |
| 文献总结与阅读笔记 | Markdown 编辑、自动保存；GFM 表格、Mermaid、KaTeX 公式、当前文献本地配图 | 已实现并通过浏览器渲染、安全与编辑检查；六篇现存论文已逐篇整理十二节中文总结，AI 自动总结接口仍未开发 |
| AI 模型配置 | Ollama 模型与连接检测；PDF2ZH 独立解释器；OpenAI-compatible 地址、Key、术语和提示词 | LLM 默认本地 Ollama；PDF2ZH 默认 SiliconFlowFree，须明确允许发送文本；不自动切换付费服务 |
| 数据备份与恢复 | SQLite 一致性快照、文件 ZIP、恢复校验、恢复前备份 | 已实现；迁移附件及无 PDF 条目的恢复已测试 |
| Zotero 文献迁移 | 元数据、分类树、多分类、PDF、标签、笔记、批注归档、额外附件；Dry-run、增量、去重 | 已实现；真实库完成迁移，专项测试覆盖多级目录与增量场景；本库没有 PDF 数据库批注或确认的中文译本 |

原有验收范围见 [V1.0 测试报告](doc/V1.0测试报告.md)。后端测试使用隔离数据库，覆盖迁移、翻译、阅读状态重启与备份恢复。浏览器测试使用已安装的 Edge，逐篇打开真实总结及配图，写入请求被拦截以保护个人阅读位置和总结；协议夹具不代表真实模型译文。

本次检查：后端 **15 passed**（1 个依赖弃用提示）、前端单元测试 **5 passed**、Edge 浏览器测试 **3 passed**，TypeScript 与生产构建通过。当前本机有六篇真实论文、57 页原文；总结含 **18 张 Mermaid 图与 1 张本地 SVG**，分别覆盖架构、方法流程和实验比较。实验数值均引用原文页码/表号，未运行论文复现实验；EventHDR-FPGA 结合分析依据实际源码，明确标记待实现建议。

## 4. 项目目录架构

```text
LiteratureManager/
├── app/
│   ├── backend/
│   │   ├── main.py                 FastAPI 路由、共享导入与分类操作
│   │   ├── core.py                 SQLite、路径、元数据与密钥管理
│   │   ├── pdf_service.py          PDF 解析及中文 PDF 生成
│   │   ├── translation.py          持久化任务、LLM 缓存与检查点
│   │   ├── services/translation/
│   │   │   ├── manager.py          双引擎统一入口
│   │   │   ├── engines/            能力声明、LLM 输出、PDF2ZH 子进程监督
│   │   │   └── providers/          Ollama 原生 API / OpenAI-compatible
│   │   └── backup.py               一致性备份和校验恢复
│   └── frontend/
│       ├── src/App.tsx              三栏界面、设置、笔记和任务操作
│       ├── src/MarkdownPreview.tsx  总结与笔记的安全 Markdown / Mermaid / 数学渲染
│       ├── src/markdownResources.ts 当前文献配图的相对路径校验
│       ├── src/layoutGeometry.ts   三栏宽度边界计算
│       ├── src/PdfViewer.tsx        连续 PDF / 双语阅读、附近画布渲染
│       ├── src/readingState.ts      分文献、分视图阅读状态保存与退出刷新
│       ├── src/readingGeometry.ts   页面映射与滚动位置计算
│       ├── src/TranslationPanel.tsx 双引擎任务窗口与本地模型设置
│       ├── src/api.ts               类型和请求封装
│       ├── src/style.css            界面样式
│       ├── scripts/copy-pdf-assets.mjs  复制离线 PDF.js 资源
│       ├── package.json / package-lock.json
│       ├── tests/reading.test.mjs   页面映射与滚动计算测试
│       ├── tests/markdown-layout.test.mjs  配图路径与栏宽测试
│       ├── tests/browser/          真实 Edge 文献、图表、布局与安全回归
│       ├── playwright.config.ts    本机 Edge 浏览器测试配置
│       └── vite.config.ts          开发代理与生产构建
├── config/
│   ├── translation_prompt.txt      可编辑翻译提示词
│   ├── glossary.json               专业术语表
│   ├── public_library.json         公开文献许可、原文版本与已审核文件哈希
│   └── settings.json               私有设置与 DPAPI 密钥（Git 排除）
├── data/
│   ├── library.db                  本机完整数据库；Git 中为经筛选的公开快照
│   ├── publication.json            公开快照文件清单与 SHA256 校验
│   ├── library/                    按文献 ID 存储文件
│   ├── cache/                      解析、翻译及依赖下载缓存
│   └── backups/                    ZIP 数据备份
├── scripts/
│   ├── install.ps1                 独立环境安装与前端构建
│   ├── install_translation.ps1     Ollama / PDF2ZH 独立安装
│   ├── start_ollama.ps1            本地 Ollama 服务、模型目录与并发限制
│   ├── pdf2zh_worker.py            独立解释器调用官方流式 Python API
│   ├── start.ps1 / stop.ps1        本地启动和受检停止
│   ├── backup.ps1                  在线 / 离线备份及离线恢复
│   ├── migrate_zotero.py           Zotero 预检查、迁移与逐文件校验
│   ├── publish_library.py          公开快照导出、暂存与 Git 内容校验
│   ├── create_acceptance_sample.py 自编验收文档生成
│   └── verify_live.py              原有本地服务验收脚本
├── tests/                          隔离数据的后端与迁移测试
├── doc/
│   ├── 系统架构.md / 开发路线.md / 使用说明.md
│   ├── V1.0测试报告.md
│   ├── 验收截图/                   已有真实界面截图
│   └── 验收样本/                   自编 PDF 与人工中文对照
├── .venv/                          项目独立 Python 环境（不展开）
├── .runtime/                       本地进程记录与日志（Git 排除）
├── requirements.txt
├── requirements-pdf2zh.txt         外部 PDF2ZH 环境版本约束
├── requirements-pdf2zh-win-py313.lock.txt  本机验证的独立环境依赖锁
├── .env.example                    环境变量示例，无真实密钥
├── .gitignore
└── README.md
```

源码、文档及经审核允许再分发的文献、译本、笔记和数据库快照纳入 Git。缓存、备份、虚拟环境、`node_modules`、构建产物、密钥及未获公开授权的文献仍排除；公开数据范围见下节。

## 5. 文献存储架构

`data/library.db` 是查询和关系管理的依据：`papers` 保存基础元数据、原文 SHA256、页码及收藏状态，`folders` 保存分类树，`paper_folders` 保存文献与分类的多对多关系，`jobs` / `chunks` 保存翻译任务与段落检查点。`reading_states` 按文献与视图保存页码、页内相对位置、缩放模式及详情折叠状态；不会把重排译本的页码直接当作原文页码。该表随数据库备份；旧备份恢复时补建空表，原有阅读页码仍保留。迁移增加 `zotero_mappings`，记录源库身份、libraryID、Zotero Key、目标 ID 和增量指纹。

每篇本地文献使用随机生成的 32 位十六进制唯一 ID。分类名和论文标题不参与物理路径，重命名或移动不会改写原文，也不会改变 ID。

```text
data/library/<paper_id>/
├── original.pdf                    原始 PDF；导入后保持字节不变
├── translated.pdf                  兼容旧版 / 手工关联的中文 PDF
├── translated.md / translation.json 旧版生成文件（若存在则继续读取）
├── metadata.json                   当前基础元数据、分类 ID 与阅读状态快照
├── summary.md                      手工文献总结
├── notes.md                        手工笔记及可读的 Zotero 笔记导入块
├── figures/                        可选配图；Mermaid 可表达时不重复生成 SVG
│   └── comparison.svg              按论文表格重绘的实验对比（如 PACT）
├── translations/
│   ├── pdf2zh/
│   │   ├── translated.pdf          保留版式的中文 PDF
│   │   ├── bilingual.pdf           英中交替页双语 PDF
│   │   └── metadata.json           引擎 / 服务 / 版本 / 原文哈希 / 页码范围 / 映射
│   └── llm/
│       ├── translated.pdf          中文重排与原始附页
│       ├── translated.md           逐页中文 Markdown
│       ├── translation.json        双语段落 / 坐标 / 页面映射
│       └── metadata.json           模型、时间、原文哈希、翻译范围及任务 ID
├── zotero/
│   └── <source_id>-<libraryID>-<key>.json  源字段、作者角色、标签、原始 HTML、批注、附件清单
└── attachments/
    └── <SHA256>.<扩展名>             额外版本、未确认译本及其他附件
```

文件按需创建；新任务只替换同一引擎的完整结果，不覆盖原文、另一引擎或旧版中文附件。中文阅读中的译本选择器可切换文件；导出菜单分别列出各引擎输出。所有结果均为独立普通文件，不依赖程序才能打开。

总结与笔记可用 `![说明](./figures/comparison.svg)` 引用本篇配图；后端仅提供本篇 `figures/` 内允许的图像类型，拒绝路径穿越和越界链接。Markdown 不执行原始 HTML，不加载外部图片；Mermaid 使用严格安全模式并以图像展示，公式关闭信任功能。长表格、公式在右栏内部横向滚动，详情共用一个纵向滚动区域。

Zotero 中真实存在但暂无原文的条目只保存元数据、笔记和归档，数据库 `pages=0`，没有伪造的 `original.pdf`；界面显示“暂无 PDF 附件”，禁用原文翻译。源端补齐后再次迁移会补入同一 ID。无父级笔记等不适合挂到论文的源数据，若存在则保留在 `data/library/_zotero/<source_id>/unattached.json`。

逻辑分类与文件存储分离：同篇文献加入多个分类，仅增加 `paper_folders` 关系，不复制原始 PDF。界面修改所属分类集合即可移动；删除分类只移除关系，文献仍可从“全部文献”找到。永久删除文献需要二次确认。

常规 PDF 导入按 SHA256 或规范化 DOI 去重。迁移还使用稳定的 Zotero 映射，并保留额外附件；已有原文不会被另一版本覆盖。哈希、DOI、稳定映射若指向不同本地文献，预检查会报告冲突并停止，避免自动误合并。扩展附件与 Zotero JSON 可直接从目录访问，并进入备份；网页导出菜单提供标准 PDF、Markdown、JSON 文件，不单独列出扩展附件。

### Public 仓库的数据同步

GitHub 仓库保持 **Public**。当前公开快照包含已核实许可的 **3 篇 FPGA 论文**及其已有译本、总结、配图、元数据、笔记和数据库关系。本机有 **6 条论文记录与 6 份原文 PDF**，另外三篇的附件、译文及总结只保留本地。用户此前已移除的验收样本不再列入当前公开快照；脚本只移除旧快照的 Git 索引项，不删除本地文献。公开仓库不能代替完整个人备份。

| 公开文献 | 核查的原文版本 | 许可及使用条件 |
|---|---|---|
| SECDA-DSE | [arXiv:2606.11117v1](https://arxiv.org/abs/2606.11117v1) | [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/)：署名、非商业、衍生内容同许可 |
| LATCH | [arXiv:2610.16625v1](https://arxiv.org/abs/2610.16625v1) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)：署名并标明改动 |
| PACT | [arXiv:2608.23602v2](https://arxiv.org/abs/2608.23602v2) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)：署名并标明改动 |

完整标题、原作者、源链接、许可和原文 SHA256 位于 [公开许可清单](config/public_library.json)。**原始 PDF 未作改动**；真实论文的中文 PDF、双语 PDF、LLM Markdown / JSON 是机器翻译衍生内容，阅读笔记是摘要性整理，均不代表原作者校订或背书。各论文的译文及整理内容随原文许可分发，特别是 SECDA 衍生内容同样适用 CC BY-NC-SA 4.0；这些内容不因存放于源码仓库而改变许可。

以下内容只留在本机，不公开其附件、译文、笔记、数据库全文或任务记录：

- [FPGAgent](https://arxiv.org/abs/2608.23630)、[TimelyHLS](https://arxiv.org/abs/2507.17962)、[LAAFD](https://arxiv.org/abs/2602.06085)：当前 arXiv 页面仅列出[授权 arXiv 分发的非独占许可](https://arxiv.org/licenses/nonexclusive-distrib/1.0/license.html)，没有据此取得向 GitHub 再分发及翻译的授权。
- [Reflex-HLS](https://doi.org/10.1145/3849869)：初次迁移时只有无 PDF 的条目，当前本地已无此记录；本次不重建或下载。

**公开数据库与本机数据库分开生成。** 导出工具通过 SQLite 一致性快照读取已提交 WAL，重新建立仅含获准条目的数据库，过滤关联任务、段落、分类和迁移映射；不复制已删除记录的空闲页。公开 JSON 和任务选项去除本机绝对路径，笔记保留原字节。Git 里的 `data/library.db` 是公开快照，**工作区里的同名文件仍是完整个人数据库**；部分 JSON 也会因公开副本去除了路径而显示差异，这是预期现象，不能用 `git restore data/` 清理。原文与其他本机数据不被覆盖。

首次启用本仓库的提交 / 推送检查：

```powershell
git config --local core.hooksPath .githooks
```

同步时先完成或停止翻译任务、保存笔记并备份。新增论文先核查具体版本及再分发许可；更新笔记后先人工检查敏感内容，再更新 `config/public_library.json` 中对应文件的 SHA256，禁止未经审核自动刷新全部哈希。随后执行：

```powershell
# 先暂存经过审核的源码、文档及许可清单；不要 git add 整个 data
git add README.md config/public_library.json
.\.venv\Scripts\python.exe scripts/publish_library.py --stage
git diff --cached --stat
.\.venv\Scripts\python.exe scripts/publish_library.py --verify-index
git commit -m "chore: track literature library and translation data"
git push origin main
```

`--stage` 只把审核过的文件及过滤数据库写入 Git 暂存区；不替换本机数据库、PDF 或笔记。内容改变但未审核、存在活跃任务、完整数据库被误暂存，或额外数据文件未进入公开清单时会拒绝提交。`.githooks` 检查需按上面的命令在每个克隆中启用，不能替代许可和敏感信息的人工审核。`publication.json` 用于校验公开文件字节，不包含密钥。

更换电脑时可恢复公开子集：

```powershell
git clone https://github.com/shenghong1130/LiteratureManager.git
cd LiteratureManager
python scripts/publish_library.py --verify-head
git config --local core.hooksPath .githooks
powershell -ExecutionPolicy Bypass -File scripts/install.ps1
powershell -ExecutionPolicy Bypass -File scripts/start.ps1
```

附件使用相对 ID 路径，克隆不依赖原来的 D 盘位置；Ollama / PDF2ZH 安装路径和模型需在新电脑重新配置，API Key 也须自行填写。首次运行后 SQLite 和阅读进度会变化，后续同步仍须重新导出公开快照。已有个人库更新前先停止服务、备份，在独立目录克隆并检查变化，**不要直接拉取覆盖正在使用的数据库，也不要合并二进制 SQLite 文件**。本机未公开条目需通过设置中的 ZIP 备份或 `scripts/backup.ps1` 单独迁移；缓存、备份及 API Key 不上传。不启用 Git LFS；GitHub 普通 Git 单文件须小于 100 MiB。

## 6. 系统技术架构

前端使用 React 18、TypeScript、Vite 7、Ant Design 5、PDF.js 5 和 ReactMarkdown；总结与笔记共用 GFM、remark-math、rehype-katex / KaTeX 与按需加载的 Mermaid，字体和脚本随构建本地提供。后端使用 Python、FastAPI、SQLite、PyMuPDF 与 httpx。生产模式由 FastAPI 同时提供静态前端和 `/api`，无需独立数据库服务或 CDN。

```mermaid
flowchart LR
    U[浏览器三栏工作台] --> F[React + TypeScript + Ant Design]
    F --> R[PDF.js 阅读与文本搜索]
    F --> M[Markdown / GFM / Mermaid / KaTeX]
    F -->|本机 HTTP /api| B[FastAPI]
    B --> DB[(SQLite 元数据 / 分类 / 阅读状态)]
    B --> FS[本地 PDF / Markdown / JSON 文件]
    B --> P[PyMuPDF 解析与中文 PDF 生成]
    B --> T[统一翻译任务管理]
    T --> DB
    T --> C[本地翻译缓存]
    T --> LL[LLM 引擎 / PyMuPDF / 检查点]
    LL --> O[本机 Ollama / Qwen3.5]
    LL -->|显式选择| L[OpenAI-compatible API]
    T --> W[独立 Python 子进程 / PDF2ZH 2.10.2]
    W --> BD[BabelDOC 布局分析与 PDF 生成]
    W --> O
    W -->|确认外发| SF[SiliconFlowFree 免费服务]
    Z[Zotero 只读快照] --> S[离线迁移脚本]
    S -->|复用导入与目录逻辑| B
    S --> FS
```

`services/translation/manager.py` 统一创建、查询与控制任务；现有 `translation.py` 保留 LLM 检查点逻辑，`jobs.options` 保存引擎、服务、模型与能力信息，无需改动表结构。Ollama 使用原生 `/api/chat`，显式 `think:false`；OpenAI-compatible 保留 `/chat/completions`。PDF2ZH 通过独立 Python 运行官方 `do_translate_async_stream`，从实际事件保存阶段及百分比。主服务不导入 PDF2ZH 依赖。API Key 使用当前 Windows 用户的 DPAPI 加密。

```mermaid
flowchart TD
    A[原始 PDF + 全文 / 指定页] --> X{选择引擎}
    X -->|PDF2ZH| W[独立 Python + 官方流式接口]
    W --> BD[BabelDOC 版面分析 / 分段 / 公式图表保护]
    BD --> S{选择服务}
    S -->|本地| O[Ollama / 关闭思考输出]
    S -->|确认文本外发| F0[SiliconFlowFree]
    O --> RC[官方缓存 / 译文回填 / 排版]
    F0 --> RC
    RC --> FP[中文 PDF + 双语 PDF + 元数据]
    FP --> N[译本切换 / 同步定位 / 独立导出]
    W --> CT[取消实际子进程 / 不提供暂停续传]
    X -->|LLM| B[PyMuPDF 文本块 / 页码 / 坐标提取]
    B --> C[启发式单双栏排序与章节段落分块]
    C --> D[保存任务配置及段落检查点]
    D --> E{命中内容与配置缓存?}
    E -->|是| H[保存译文及原文映射]
    E -->|否| F[调用用户配置的真实 LLM API]
    F --> G{请求及数字引用检查通过?}
    G -->|是| H
    G -->|否| I[有限重试 / 失败状态 / 保留断点]
    I -->|用户继续| E
    H --> J{还有未完成段落?}
    J -->|是| E
    J -->|否| K[结构化 JSON + Markdown]
    K --> L[嵌入中文字体重排 PDF 并附原始页]
    L --> N
    D --> Q[暂停或取消：保存状态与已完成段落]
    Q -->|暂停后继续或重启恢复| E
```

章节、双栏、数字与引用检查属于辅助规则；图表和公式通过原始页附页完整保留，不保证自动重建可编辑公式或翻译图内文字。详细设计见 [系统架构](doc/系统架构.md)。

## 7. 环境配置与启动

要求 Python 3.11+、Node.js 20.19+ 或 22.12+ 的相应受支持版本，以及 npm、Git。本机已使用 Python 3.13.12、Node.js 24.15.0、npm 11.12.1、Git 2.45.2.windows.1。依赖安装在 D 盘项目 `.venv` 和 `app/frontend/node_modules`，pip / npm 缓存也在项目内，不修改系统 Python 或全局 npm 设置。

在项目根目录打开 PowerShell：

```powershell
powershell -ExecutionPolicy Bypass -File scripts/install.ps1
powershell -ExecutionPolicy Bypass -File scripts/start.ps1
# 浏览器访问 http://127.0.0.1:8000
powershell -ExecutionPolicy Bypass -File scripts/stop.ps1
```

安装脚本创建独立虚拟环境、安装依赖并构建前端；首次安装需要网络。项目 `.npmrc` 使用国内 npm 镜像并限制并发，可按需要修改该文件。安装完成后基础功能可离线使用。8000 端口被其他程序占用时不会自动关闭其他程序；仅支持单个后端进程，不使用多个 Uvicorn worker。

**双引擎独立安装。** PDF2ZH 需要 Python 3.10–3.13；不把其依赖安装到 LiteratureManager 的 `.venv`。程序默认在 `D:\app\Ollama` 和 `D:\app\PDF2ZH\.venv`，模型权重在 `D:\data\Ollama\models`，缓存与资源在 `D:\data\PDF2ZH\cache` / `assets`。先确保当前账户可写这两个程序目录，再运行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/install_translation.ps1
# 后续启动本地模型服务（仅监听 127.0.0.1:11434）
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/start_ollama.ps1
```

安装脚本使用官方 Ollama 独立 ZIP 和独立 Python 环境，固定 PDFMathTranslate-next 2.10.2 / BabelDOC 0.7.1；Python 3.13 使用已验证的 Windows 依赖锁，其他受支持 Python 使用顶层版本约束。首次下载需要网络。可用 `-OllamaDirectory`、`-PDF2ZHDirectory` 更改程序路径，随后在设置中填写 PDF2ZH Python 的实际位置。`start_ollama.ps1` 设置当前用户的 `OLLAMA_MODELS`，限制一个并发请求、一个常驻模型和 4096 上下文；不修改系统 Python、GPU 驱动或全局代理。

本机硬件为 i5-8265U（4 核 8 线程）、19.82 GiB 内存，初检可用约 4.58 GiB，MX250 2 GiB 显存、419.72 驱动，D 盘余量约 277 GiB。依据 [Ollama GPU 要求](https://docs.ollama.com/gpu)，现有驱动不适合当前 GPU 后端，因此选用 CPU 推理及单个 `qwen3.5:2b-q4_K_M`，不同时下载 4B / 9B。模型名称是可编辑的默认配置，实际使用前会检测是否已安装；不会静默下载或替换模型。原生请求及 PDF2ZH 的本机转发层均显式关闭思考输出，使用 4 线程、4096 上下文、32 批处理和内存映射；较小批处理避免本机默认 512 批处理的内存分配失败，关闭重复惩罚以减少译文遗漏。托管 Ollama 服务另将提示缓存限制为 128 MiB、上下文检查点限制为 4，减少 Windows 提交内存占用；依赖安装与本地推理宜顺序执行。

PDF2ZH 与 BabelDOC 当前使用固定的 `Path.home()/.cache/...`：仅对子进程重定向用户目录到 `D:\data\PDF2ZH\cache\home`，其 `.cache/babeldoc` 通过 NTFS Junction 指向 `D:\data\PDF2ZH\assets`。翻译 SQLite 缓存位于 `cache\home\.cache\pdf2zh_next\cache.v1.db`；字体、布局模型和 tiktoken 资源进入 `assets`。不改变真实 Windows 用户目录。设置中的“检测引擎与模型”会显示独立包版本，后端检测结果还提供实际缓存路径。

在“设置与备份 → 本地与双引擎”保存 Ollama 地址、模型与 PDF2ZH Python 路径后，检测模型并测试本地翻译。在论文的“翻译文献”窗口选择引擎、服务和页码；LLM 还可加载并选择段落。PDF2ZH 默认 SiliconFlowFree，点击允许发送文本后才能开始；也可切换 Ollama。LLM 默认 Ollama。免费服务失败不会切换到其他服务；中文阅读上方可选择译本，PDF2ZH 还可直接打开双语 PDF。

如需 OpenAI-compatible，在“模型连接”中填写 API 版本前缀（通常以 `/v1` 结束）、模型 ID 和自己的 API Key，再保存测试。该服务由用户显式选择，可能产生费用。也可复制 `.env.example` 为 `.env`，配置 `LM_API_BASE`、`LM_MODEL`、`LM_API_KEY`；界面保存值优先。Key 不写入源码。

Key 不返回前端、不进入 Git 或备份。DPAPI 密钥不能直接迁移到另一台电脑或另一位 Windows 用户；恢复后应重新填写。任务创建时保存引擎、服务、地址、模型、术语及提示词快照；LLM 续传沿用快照，Key 读取当前配置。LLM 暂停后须等待当前请求返回并保存检查点；取消的任务不能继续，可新建任务利用缓存。PDF2ZH 不原生支持暂停或断点恢复，界面不提供这两个按钮；取消会终止本任务子进程树，重启后未完成任务标为失败，须重新创建。为限制内存，系统同一时间只运行一个翻译任务。

**连续阅读。** 右侧详情与 PDF 共用纵向滚动，标题和作者可向上滚出，选项卡与 PDF 工具栏吸顶。工具栏可选择“适应宽度”“适应页面”或输入 25%–400% 比例；搜索按钮展开全文搜索。选项卡右侧可折叠信息或进入沉浸阅读。滚动时保存当前页及页内相对位置，切换文献、译本或重启后分别恢复。附近页面才创建画布，单个画布限制像素预算；页面尺寸占位用于维持滚动位置。

双语对照将每张原文页与其中文页面组放在同一行，共用滚动位置。LLM 重排译文按 `translated_start` 至 `translated_end` 映射，不将原文附页重复列入中文栏；也可切换段落对照，点击段落定位原文。PDF2ZH 使用单页映射，另提供交替双语 PDF 的连续阅读选项卡。未翻译页明确提示；外部中文 PDF 页数不同且无可靠映射时不强制同步，可在中文翻译中独立阅读。

**真实翻译实测（本机 CPU，2026-12-03）。** 以下保留此前的翻译验收记录；本次仅检查已有译本的阅读显示，没有重新调用模型生成翻译。

| 测试 | 实际结果与耗时 |
|---|---|
| LLM / Ollama，SECDA 六页全文 | 70 段，生成 19 页中文重排及原文附页、Markdown、JSON；约 29.5 分钟墙钟时间，包含人工暂停与前 12 段缓存，不能作为纯推理速度基准 |
| LLM 同配置全文缓存 | 70 段复用，约 80.5 秒生成输出；新增模型请求为 0 |
| LLM 指定段落、暂停继续 | TimelyHLS 标题段约 17.3 秒；HLS 术语表生效；SECDA 页级任务验证真实暂停与断点继续 |
| PDF2ZH / Ollama，SECDA 第 3 页 | 约 390.6 秒；输出六页 mono、十二页 dual，目标页含约 1000 个中文字符；双栏和两幅流程图可读，dual 原文页渲染与原文件一致 |
| PDF2ZH / SiliconFlowFree，同一页 | 初次约 166 秒，出现限流和 HTTP 500/525；已加入最终失败请求检查，避免仅凭 PDF 生成就发布结果。重试约 187.9 秒完成，真实中文已生成；服务稳定性不保证 |

Ollama 原生短句冷启动实测约 33.5 秒、生成约 9.4 token/s；正文通常更慢。采样推理 CPU 约占 8 个逻辑处理器总量的 39%，Ollama 工作集约 2.7 GiB，GPU 未参与推理。PDF2ZH 另有布局分析进程，曾观察到约 0.85 GiB 工作集，以及 Windows 提交内存不足警告。小模型曾错误扩展缩写和误译术语；保留原文、术语表及数字引用校验不能代替人工校订。原始 PDF 与已有笔记均通过备份文件哈希核对。

**许可证。** [PDFMathTranslate-next](https://github.com/PDFMathTranslate/PDFMathTranslate-next/blob/main/LICENSE) 与 [BabelDOC](https://github.com/funstory-ai/BabelDOC/blob/main/LICENSE) 均采用 AGPL-3.0；既有 PyMuPDF 也有其开源许可约束。本仓库通过独立进程调用外部安装，未复制或提交上游实现、模型和二进制。进程分离不等于免除许可证义务：当前仓库尚无整体 LICENSE，不能据此宣称可按 MIT 或闭源方式分发整合版本。若向他人分发或提供网络服务，应先确定整合代码的适用许可证并满足 AGPL 对许可证、对应源码等要求。Ollama 及所选模型的许可分别以上游软件和模型自带许可证为准。

```powershell
# 备份；运行中通过本机 API，停止时离线处理
powershell -ExecutionPolicy Bypass -File scripts/backup.ps1
# 恢复前先停止系统；恢复会替换当前库，并先生成当前库快照
powershell -ExecutionPolicy Bypass -File scripts/backup.ps1 -Restore 'D:\路径\备份.zip'

# 后端与迁移测试：使用 tmp 下独立数据和配置
.\.venv\Scripts\python.exe -m pytest tests -q --basetemp tmp/pytest-run
# 前端检查与生产构建
cd app/frontend
npm.cmd exec tsc -- -b
npm.cmd run build
npm.cmd test
# 需先启动本地服务；使用已安装的 Microsoft Edge
npm.cmd run test:browser
```

设置页也支持在线备份和 ZIP 恢复。备份包含文献、扩展附件、数据库、笔记、两引擎译本及应用 JSON 缓存，不包含依赖、密钥、Ollama 权重或外部 PDF2ZH 缓存。外部缓存丢失可重新生成，已导出的译本不受影响。开发模式可分别启动 `python -m uvicorn app.backend.main:app --host 127.0.0.1 --port 8000 --reload`（使用项目 Python）和前端 `npm.cmd run dev`；Vite 代理 `/api`。API 文档位于 `/docs`。PDF.js 字体、CMap、WASM 在生产构建时复制到本地。

## 8. Zotero 文献迁移

脚本：[`scripts/migrate_zotero.py`](scripts/migrate_zotero.py)。`D:\app\Zotero` 是软件安装目录，源数据在 `D:\data\Zotero`。工具以 SQLite `mode=ro` 打开 `zotero.sqlite`，用 SQLite backup API 取得包含已提交 WAL 内容的一致性内存快照，随后只读查询；不移动、删除、修改 Zotero 文献或数据库，不下载缺失论文。

```powershell
# 默认也是 Dry-run：不写入目标库、分类、文献或笔记
.\.venv\Scripts\python.exe scripts/migrate_zotero.py --source 'D:\data\Zotero' --dry-run

# 正式迁移：先停止服务，脚本自动备份现有 LiteratureManager 数据
powershell -ExecutionPolicy Bypass -File scripts/stop.ps1
.\.venv\Scripts\python.exe scripts/migrate_zotero.py --source 'D:\data\Zotero' --apply
powershell -ExecutionPolicy Bypass -File scripts/start.ps1

# 再次预检查：新增文献、新增分类和待更新条目应为 0
.\.venv\Scripts\python.exe scripts/migrate_zotero.py --dry-run
```

如 Zotero 使用 `attachments:` 相对链接，传入已知的 `--linked-base 'D:\附件基准目录'`。对于本人已经确认的中文附件，可重复指定 `--chinese-attachment 附件KEY`。未明确指定时，仅在附件名称明确标注译文且 PDF 中文文本充分时自动关联；无法确认的附件保存到 `attachments/`，不会擅自标为中文。不可用路径和损坏 PDF 会在预检查中提示；损坏文件仍作为附件保留，不作为可读原文。

| Zotero 数据 | LiteratureManager 对应内容 |
|---|---|
| 有效文献、独立 PDF 条目 | 本地文献 ID；已删除条目不导入，无 PDF 的真实文献保留元数据 |
| 标题、作者、年份、DOI | 本地基础字段；以 Zotero 元数据为准，不用 PDF 解析结果覆盖年份等信息 |
| Collections / Subcollections、多重归属 | 多级 `folders` 与 `paper_folders` 多对多关系 |
| 期刊 / 会议、URL、摘要、extra、作者角色等完整字段 | `zotero/*.json` 原样结构化保留，并在阅读笔记中提供常用字段的可读版本 |
| 标签 | 合并到关键词以便搜索，同时保留原标签和类型 |
| 阅读笔记 | 转为 Markdown 导入块；原始 HTML、Key 和关联关系保存在 JSON |
| PDF 批注 | 原始 PDF 字节保留；数据库批注另存 JSON，并提供文字笔记，不转为可编辑阅读器高亮 |
| 原文与确认的中文 PDF | `original.pdf` / `translated.pdf`；相同内容复用，不覆盖已有原文或译文 |
| 其他版本、未确认译本及其他附件 | 按内容哈希保存到 `attachments/`，清单保留源名称、路径、角色和 SHA256 |

增量迁移使用源库路径身份、libraryID 和 Zotero Key 稳定映射，再结合 SHA256 / DOI 去重；源字段与附件指纹检测变化。重复执行不重复创建文献、分类或笔记块。源端改动仅更新仍由工具管理的值，本地手改标题、分类名和笔记会保留；笔记冲突时，最新源 HTML 仍写入原始 JSON，控制台提示保留本地块。分类关系和标签采用补充合并，源端删除不会自动删除本地内容。更换 Zotero 数据目录会改变源库路径身份，应先 Dry-run 核对映射和去重结果。

正式迁移复制后逐项校验源与目标 SHA256、元数据 / 原始笔记归档、分类关系及笔记块唯一性，并自动再次预检查。中断后可重新执行；不要手动删除 `zotero_mappings` 或源归档。迁移前 ZIP 位于 `data/backups/`，包含数据库和文件，支持恢复映射。

初次迁移验收记录：**7 篇文献、1 个 `LLM-driven FPGA Design` 分类、6 个 PDF、7 篇阅读笔记、14 次标签关联（8 个不同标签）**。Reflex-HLS、SECDA-DSE、LATCH、PACT、FPGAgent、LAAFD、TimelyHLS 均按实际条目迁移；Reflex-HLS 的数据库标题为 *Constraint-aware HLS optimization via LLM-based multi-role agent with iterative reflexion*，没有 PDF 附件记录。已登记附件的缺失文件数为 0，确认的中文译本和 PDF 数据库批注均为 0。6 个 PDF 的源与目标 SHA256 全部一致，源数据库迁移前后哈希未变；再次预检查新增文献、新增分类、待更新条目均为 0。初次验收时的自编文献与真实文献无 DOI / 哈希冲突。重启后的浏览器实际查看了分类、LAAFD 原文、Reflex-HLS 无附件提示及中文笔记预览。当前库以本次扫描的六篇真实 PDF 为准；不恢复用户已移除的条目。

## 9. 当前局限性

- **OpenAI-compatible 真实服务商尚未验证**：用户未配置真实 Key。协议夹具不能视为服务商兼容性或费用验收；本地与免费服务的实际验收情况单独说明。
- **不支持 OCR**：扫描 PDF、图片中的文字和加密内容不能直接作为可翻译正文；提取的标题、作者、DOI 也可能需要人工修正。
- **复杂排版需核对**：LLM 单双栏排序是启发式，输出重排并附原始页；Markdown 不嵌入源图。PDF2ZH 尽量保留双栏、公式及图表，仍可能出现字体替换或局部溢出；为控制本机资源，表内文字翻译与自动术语提取关闭，原图和表格保留。两种输出均需人工校核。
- **外部中文 PDF 按页同步**：没有自动段落映射；页数或排版不同时需要人工定位。LLM 页码和段落映射已实测，但无法据此保证所有论文的语义和排版质量。
- **AI 自动总结、论文问答、多文献分析尚未开发**：目前只有手工总结与笔记，预留接口返回 501。
- **迁移为单向复制**：不是 Zotero 双向同步；没有可编辑 PDF 批注 UI。Markdown 转换不完全还原富文本格式，完整 HTML 和批注保存在 JSON；笔记内嵌图片资源尚未转换为 Markdown 图片。超大文献库性能尚未验收。

## 10. 后续开发路线

| 阶段 | 范围 | 当前状态 |
|---|---|---|
| Phase 1 | 基础文献管理、目录、搜索、阅读、手工总结和笔记 | 已完成，保留现有实现 |
| Phase 2 | 可配置翻译服务、任务恢复、中文输出和双语对照 | 已实现；本地 LLM 已完成真实全文验收，OpenAI-compatible 真实服务商仍待配置验证 |
| Phase 3 | AI 文献总结与论文问答 | 预留接口，未实现 |
| Phase 4 | 多文献分析与研究辅助 | 规划范围，未实现 |

版本安排保持 [开发路线](doc/开发路线.md) 中的 V1.1 阅读与翻译可靠性、V1.2 研究工作流、V2 AI 辅助规划。双引擎属于现有翻译模块的扩展，不包含 AI 自动总结或问答；后续优先推进 OCR、复杂排版专项测试与译文人工校订。
