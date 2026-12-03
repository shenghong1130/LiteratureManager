# LiteratureManager v1.0.0

## 1. 项目介绍

LiteratureManager 是面向个人科研阅读的 Windows 本地 Web 应用，用于整理 PDF、多级分类、英文及中文阅读、Markdown 总结与笔记，并通过用户配置的 LLM API 翻译文献。数据保存在本机，默认仅监听回环地址 **[http://127.0.0.1:8000](http://127.0.0.1:8000)**。

项目位置：`D:\我\大学\LiteratureManager`。Phase 1 基础文献管理与 Phase 2 翻译系统已实现并集成；真实服务商翻译质量尚未验收。现已提供 Zotero 只读、复制式迁移工具，支持预检查和增量导入。没有配置 API Key 时，管理、阅读与手写笔记可正常使用。

## 2. 系统界面

以下为 v1.0.0 精简界面的真实运行截图，原路径文件已替换。截图使用自编验收文献，中文 PDF 为人工编写的对照样本，**不代表真实 API 翻译结果**。

三栏工作台：左侧分类、中间文献列表、右侧阅读与笔记，支持调整栏宽和专注阅读。未选择文献时显示“请选择文献”，空文献库显示“导入文献”；底部说明栏已移除。

![三栏文献管理工作台](doc/验收截图/01-三栏主界面.jpg)

PDF.js 原文阅读：翻页、缩放、全文搜索与页码保存。

![英文 PDF 阅读](doc/验收截图/02-英文PDF阅读.jpg)

中文阅读与双语对照：人工导入的中文 PDF 按页同步；生成的译文使用页面及段落映射。

![中文译文与双语对照](doc/验收截图/03-双语对照.jpg)

## 3. 主要功能模块

| 模块 | 功能 | 实现与验证状态 |
|---|---|---|
| 文献管理 | 单个、批量、拖拽导入 PDF；提取和编辑元数据；重命名、删除、独立导出 | 已实现；哈希与 DOI 去重已测试 |
| 多级目录管理 | 新建、重命名、移动、删除目录；同篇文献加入多个分类 | 已实现；循环关系拒绝，删除分类保留文献 |
| 搜索与收藏 | 标题、作者、关键词、DOI 搜索；收藏、最近阅读、未分类及排序 | 已实现并测试 |
| PDF 阅读 | 翻页、缩放、文本选择、全文搜索、全屏、阅读进度保存 | 已实现；生产浏览器实际验证 |
| 中文翻译 | 全文或指定页；术语表；Markdown / JSON / 中文 PDF；外部中文 PDF 关联 | 已实现；协议夹具与中文字体生成已验证，真实 API 翻译尚未验证 |
| 双语对照 | 英文 PDF 与中文并排；页面 / 段落定位；外部译本按页同步 | 已实现；人工样本 UI 和生成映射测试通过，真实论文译文对齐尚未验证 |
| 翻译任务管理 | 进度、暂停、继续、取消、失败重试、缓存、重启恢复 | 已实现；明确标注的本机协议夹具测试通过 |
| 文献总结与阅读笔记 | 手工 Markdown 编辑、预览、自动保存；九项总结模板 | 已实现；AI 自动总结尚未开发 |
| AI 模型配置 | OpenAI-compatible 地址、模型 ID、API Key、连接测试、提示词 | 已实现；DPAPI 和协议测试通过，真实服务商连接待用户配置 |
| 数据备份与恢复 | SQLite 一致性快照、文件 ZIP、恢复校验、恢复前备份 | 已实现；迁移附件及无 PDF 条目的恢复已测试 |
| Zotero 文献迁移 | 元数据、分类树、多分类、PDF、标签、笔记、批注归档、额外附件；Dry-run、增量、去重 | 已实现；真实库完成迁移，专项测试覆盖多级目录与增量场景；本库没有 PDF 数据库批注或确认的中文译本 |

原有验收范围和截图说明见 [V1.0 测试报告](doc/V1.0测试报告.md)。迁移专项测试位于 `tests/test_zotero.py`，测试数据与正式库隔离。本次完整后端测试 **7 passed**（1 个依赖弃用提示），TypeScript 检查及生产构建通过。

## 4. 项目目录架构

```text
LiteratureManager/
├── app/
│   ├── backend/
│   │   ├── main.py                 FastAPI 路由、共享导入与分类操作
│   │   ├── core.py                 SQLite、路径、元数据与密钥管理
│   │   ├── pdf_service.py          PDF 解析及中文 PDF 生成
│   │   ├── translation.py          API 适配、任务、缓存与检查点
│   │   └── backup.py               一致性备份和校验恢复
│   └── frontend/
│       ├── src/App.tsx              三栏界面、设置、笔记和任务操作
│       ├── src/PdfViewer.tsx        PDF.js 阅读器
│       ├── src/api.ts               类型和请求封装
│       ├── src/style.css            界面样式
│       ├── scripts/copy-pdf-assets.mjs  复制离线 PDF.js 资源
│       ├── package.json / package-lock.json
│       └── vite.config.ts          开发代理与生产构建
├── config/
│   ├── translation_prompt.txt      可编辑翻译提示词
│   ├── glossary.json               专业术语表
│   └── settings.json               私有设置与 DPAPI 密钥（Git 排除）
├── data/
│   ├── library.db                  SQLite 文献数据库
│   ├── library/                    按文献 ID 存储文件
│   ├── cache/                      解析、翻译及依赖下载缓存
│   └── backups/                    ZIP 数据备份
├── scripts/
│   ├── install.ps1                 独立环境安装与前端构建
│   ├── start.ps1 / stop.ps1        本地启动和受检停止
│   ├── backup.ps1                  在线 / 离线备份及离线恢复
│   ├── migrate_zotero.py           Zotero 预检查、迁移与逐文件校验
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
├── .env.example                    环境变量示例，无真实密钥
├── .gitignore
└── README.md
```

`node_modules`、构建产物、虚拟环境、私人文献、数据库、笔记、缓存、备份和密钥均不纳入 Git。

## 5. 文献存储架构

`data/library.db` 是查询和关系管理的依据：`papers` 保存基础元数据、原文 SHA256、页码及收藏状态，`folders` 保存分类树，`paper_folders` 保存文献与分类的多对多关系，`jobs` / `chunks` 保存翻译任务与段落检查点。迁移增加 `zotero_mappings`，记录源库身份、libraryID、Zotero Key、目标 ID 和增量指纹。

每篇本地文献使用随机生成的 32 位十六进制唯一 ID。分类名和论文标题不参与物理路径，重命名或移动不会改写原文，也不会改变 ID。

```text
data/library/<paper_id>/
├── original.pdf                    原始 PDF；导入后保持字节不变
├── translated.pdf                  自动生成或关联的中文 PDF
├── translated.md                   自动生成的中文 Markdown
├── translation.json                原文 / 译文段落、页码、bbox 及 PDF 映射
├── metadata.json                   当前基础元数据、分类 ID 与阅读状态快照
├── summary.md                      手工文献总结
├── notes.md                        手工笔记及可读的 Zotero 笔记导入块
├── zotero/
│   └── <source_id>-<libraryID>-<key>.json  源字段、作者角色、标签、原始 HTML、批注、附件清单
└── attachments/
    └── <SHA256>.<扩展名>             额外版本、未确认译本及其他附件
```

文件按需创建。Zotero 中真实存在但暂无原文的条目只保存元数据、笔记和归档，数据库 `pages=0`，没有伪造的 `original.pdf`；界面显示“暂无 PDF 附件”，禁用原文翻译。源端补齐后再次迁移会补入同一 ID。无父级笔记等不适合挂到论文的源数据，若存在则保留在 `data/library/_zotero/<source_id>/unattached.json`。

逻辑分类与文件存储分离：同篇文献加入多个分类，仅增加 `paper_folders` 关系，不复制原始 PDF。界面修改所属分类集合即可移动；删除分类只移除关系，文献仍可从“全部文献”找到。永久删除文献需要二次确认。

常规 PDF 导入按 SHA256 或规范化 DOI 去重。迁移还使用稳定的 Zotero 映射，并保留额外附件；已有原文不会被另一版本覆盖。哈希、DOI、稳定映射若指向不同本地文献，预检查会报告冲突并停止，避免自动误合并。扩展附件与 Zotero JSON 可直接从目录访问，并进入备份；网页导出菜单提供标准 PDF、Markdown、JSON 文件，不单独列出扩展附件。

## 6. 系统技术架构

前端使用 React 18、TypeScript、Vite 7、Ant Design 5、PDF.js 5 和 ReactMarkdown。后端使用 Python、FastAPI、SQLite、PyMuPDF 与 httpx。生产模式由 FastAPI 同时提供静态前端和 `/api`，无需独立数据库服务或 CDN。

```mermaid
flowchart LR
    U[浏览器三栏工作台] --> F[React + TypeScript + Ant Design]
    F --> R[PDF.js 阅读与文本搜索]
    F --> M[Markdown 编辑与预览]
    F -->|本机 HTTP /api| B[FastAPI]
    B --> DB[(SQLite 元数据 / 分类 / 阅读状态)]
    B --> FS[本地 PDF / Markdown / JSON 文件]
    B --> P[PyMuPDF 解析与中文 PDF 生成]
    B --> T[后台翻译线程与检查点]
    T --> DB
    T --> C[本地翻译缓存]
    T -->|配置的地址与模型| L[OpenAI-compatible LLM API]
    Z[Zotero 只读快照] --> S[离线迁移脚本]
    S -->|复用导入与目录逻辑| B
    S --> FS
```

`translation.py` 提供 API 适配入口，当前使用 OpenAI-compatible `/chat/completions`，可扩展其他服务。任务和段落持久化到 SQLite，解析与翻译内容缓存到本地文件。API Key 通过当前 Windows 用户的 DPAPI 加密。

```mermaid
flowchart TD
    A[原始 PDF + 全文或指定页] --> B[PyMuPDF 文本块 / 页码 / 坐标提取]
    B --> C[启发式单双栏排序与章节段落分块]
    C --> D[保存任务配置及段落检查点]
    D --> E{命中内容与配置缓存?}
    E -->|是| H[保存译文及原文映射]
    E -->|否| F[调用用户配置的真实 LLM API]
    F --> G{请求及内容检查通过?}
    G -->|是| H
    G -->|否| I[有限重试 / 失败状态 / 保留断点]
    I -->|用户继续| E
    H --> J{还有未完成段落?}
    J -->|是| E
    J -->|否| K[结构化 JSON + Markdown]
    K --> L[嵌入中文字体重排 PDF 并附原始页]
    L --> N[中文阅读 / 双语定位 / 导出]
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

在“设置与备份”中填写 API 版本前缀（通常以 `/v1` 结束）、服务商提供的模型 ID 和自己的 API Key，再保存并测试连接。连接测试会发起真实请求，可能产生费用。也可复制 `.env.example` 为 `.env`，配置 `LM_API_BASE`、`LM_MODEL`、`LM_API_KEY`；界面保存的设置优先。模型名与密钥没有硬编码。

Key 不返回前端、不进入 Git 或备份。DPAPI 密钥不能直接迁移到另一台电脑或另一位 Windows 用户；恢复后应重新填写。API 客户端直接连接配置地址，不继承系统代理变量。任务创建时保存地址、模型、术语及提示词快照；续传沿用快照，Key 读取当前配置。暂停后须等待当前请求返回并保存检查点；取消的任务不能继续，可新建任务利用缓存。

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
```

设置页也支持在线备份和 ZIP 恢复。备份包含文献、扩展附件、数据库、笔记、译文及应用 JSON 缓存，不包含依赖或密钥。开发模式可分别启动 `python -m uvicorn app.backend.main:app --host 127.0.0.1 --port 8000 --reload`（使用项目 Python）和前端 `npm.cmd run dev`；Vite 代理 `/api`。API 文档位于 `/docs`。PDF.js 字体、CMap、WASM 在生产构建时复制到本地。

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

本机实际迁移 **7 篇文献、1 个 `LLM-driven FPGA Design` 分类、6 个 PDF、7 篇阅读笔记、14 次标签关联（8 个不同标签）**。Reflex-HLS、SECDA-DSE、LATCH、PACT、FPGAgent、LAAFD、TimelyHLS 均按实际条目迁移；Reflex-HLS 的数据库标题为 *Constraint-aware HLS optimization via LLM-based multi-role agent with iterative reflexion*，没有 PDF 附件记录。已登记附件的缺失文件数为 0，确认的中文译本和 PDF 数据库批注均为 0。6 个 PDF 的源与目标 SHA256 全部一致，源数据库迁移前后哈希未变；再次预检查新增文献、新增分类、待更新条目均为 0。原有自编验收文献及两级目录保留，与真实文献无 DOI / 哈希冲突。重启后的浏览器实际查看了分类、LAAFD 原文、Reflex-HLS 无附件提示及中文笔记预览。

## 9. 当前局限性

- **真实 API 翻译尚未验证**：用户未配置真实 Key。任务、重试、缓存和中文 PDF 测试使用明确标注的本机协议夹具，不能视为服务商兼容性、专业翻译质量或费用验收。
- **不支持 OCR**：扫描 PDF、图片中的文字和加密内容不能直接作为可翻译正文；提取的标题、作者、DOI 也可能需要人工修正。
- **复杂排版需核对**：单双栏排序是启发式，跨栏标题、脚注、表格结构和跨页段落可能不准确。译文重排并附原始页，Markdown 不嵌入源图，不复刻原文版式。
- **外部中文 PDF 按页同步**：没有自动段落映射；页数或排版不同时需要人工定位。真实模型输出的完整映射和质量仍需实际验收。
- **AI 自动总结、论文问答、多文献分析尚未开发**：目前只有手工总结与笔记，预留接口返回 501。
- **迁移为单向复制**：不是 Zotero 双向同步；没有可编辑 PDF 批注 UI。Markdown 转换不完全还原富文本格式，完整 HTML 和批注保存在 JSON；笔记内嵌图片资源尚未转换为 Markdown 图片。超大文献库性能尚未验收。

## 10. 后续开发路线

| 阶段 | 范围 | 当前状态 |
|---|---|---|
| Phase 1 | 基础文献管理、目录、搜索、阅读、手工总结和笔记 | 已完成，保留现有实现 |
| Phase 2 | 可配置翻译服务、任务恢复、中文输出和双语对照 | 已实现并完成协议验收；真实 API 验收待完成 |
| Phase 3 | AI 文献总结与论文问答 | 预留接口，未实现 |
| Phase 4 | 多文献分析与研究辅助 | 规划范围，未实现 |

版本安排保持 [开发路线](doc/开发路线.md) 中的 V1.1 阅读与翻译可靠性、V1.2 研究工作流、V2 AI 辅助规划。本次仅完善说明和迁移，不调整原有版本规划。优先完成用户自配 API 的授权短文验收，再推进 OCR、复杂排版专项测试与译文人工校订。
