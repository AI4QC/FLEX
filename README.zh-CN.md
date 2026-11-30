<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo/flex-lockup-dark.svg">
    <img src="assets/logo/flex-lockup.svg" alt="FLEX" width="296">
  </picture>
</h1>

<p align="center">
  <a href="https://flex.qcatlab.com/"><strong>flex.qcatlab.com</strong></a>
  &nbsp;·&nbsp; 已上线，无需账号即可阅读
</p>

<p align="center">
  <a href="README.md">English</a> &nbsp;·&nbsp; <strong>中文</strong>
</p>

FLEX 将文献约束的多模型分子筛选、专家评审与电化学实验连成闭环，用于发现氟代电解液添加剂。

## 网页服务

<p align="center">
  <img src="assets/demo/flex-walkthrough.gif" alt="FLEX walkthrough" width="780">
</p>

八十七秒的带字幕界面走查，或者
[同一段的全分辨率版本](assets/demo/flex-walkthrough.mp4)。一句话：
**阅读公开，写入需要账号。**

分子空间、DFT 标签和文献知识层都可以一路浏览到单个分子，完全不需要账号 —— 结构、
来源和描述符都在。知识图谱做的不止是共现统计：它的边带方向，也带支撑它的论文，
所以一条边断言的是"氟化*降低*可燃性"，而不是"两个词一起出现过"。

登录会多出第五个标签页。评审人对盲化候选打分 —— 只看结构和 DFT，看不到身份 ——
覆盖六个维度，结果出现在公开页面上，任何人不登录也能读。轮次处于盲化状态时，同一
分子获得至少两位不同评审人的评分后，即公开该分子的各项均值和决定票数，评分仍开放
时也适用。个人评分及盲审编号与分子的对应关系仍受访问限制。

演示录像使用本地合成评分。读者无需登录即可在 [FLEX 网站](https://flex.qcatlab.com/) 浏览分子空间、文献知识，以及先导评审和反馈评审的专家汇总分数。补充数据和图源数据随论文提供，原始电化学文件可向通讯作者合理申请。

### 如何获得账号

阅读不需要账号，写入需要 —— 给候选打分，以及作为管理员裁定谁能进来。账号只能被
授予，不能自取；注册需经管理员批准。

两条途径，都记录在 `Webapp/README.md`：

- **从终端**，用于第一个管理员和你能直接联系到的人：
  `ingest.py --create-admin <handle>` 或 `--create-reviewer <handle>`。密码是交互
  输入的，绝不作为参数传递 —— 那会落进 shell 历史。
- **通过界面**，用于其他所有人。设置 `FLEX_INVITE_CODE`，登录表单旁边就会出现
  *Request an account* 链接。注册记录的是一个**申请**：它以 pending 状态到达，在
  管理员于 Accounts 标签页批准之前无法登录。不设这个变量，端点就是关闭的，链接也
  不会出现。

账号状态为 `pending`、`active`、`rejected` 或 `disabled`。拒绝是持久的 —— 用同一
handle 重新注册不会清除它 —— 而 `disabled` 单独保留，用于已批准且已挂有评分的账号。

管理员可以在同一标签页把一个 active 评审人提升为管理员，所以第二、第三位维护者不
需要服务器上的 shell。任何人都不能操作自己的账号，这同时也保证了服务不会失去最后
一个管理员。

### 如何部署

[flex.qcatlab.com](https://flex.qcatlab.com/) 以**单个进程**运行：一条 Cloudflare
Named Tunnel 终结 HTTPS 并转发到实验室主机，那里一个后端同时从同一 origin 提供
编译好的前端和 `/api/*`。没有公网 IP，不用开端口，也没有 CORS 问题 —— 因为只有一个
origin。

把两半拆开 —— 静态前端放 Pages、API 放能跑进程的主机 —— 同样受支持，那时有两个设置
必须对得上：构建时写入的 `VITE_API_BASE`，以及在 `FLEX_CORS_ORIGINS` 里逐字写明
Pages 的 origin。`docs/deployment.md` 两种都覆盖了。

## 工作流

```text
文献分子 → 化学空间定义与扩展 → DFT 描述符
  → Pilot prompt：五模型筛选 → 先导评审 → 先导实验
  → Feedback prompt：实验结果与人工洞见 → 五模型筛选
  → 反馈评审 → 多终点评估
               ├─ 领先电解液 → 界面表征与软包测试
               └─ 模型盲测 → 实验与计算证据审阅 → 设计路线与机理引导重筛
```

知识图谱和评审界面是同一批证据之上的两个界面，不是额外的筛选阶段：`Webapp/` 从
一个数据库里提供分子空间、图谱、分子记录和评审轮次。

正式名称与原始文件编号的对应关系见 [naming_map.csv](data/naming_map.csv)。

## 仓库结构

每个模块遵循同一约定：`src/` 是可导入的库代码，`scripts/` 是命令行入口，`tests/`
是离线单元测试，`examples/` 是可运行的演示，模块根目录下的 `run_*.py` 是该模块的
主入口。`docs/repository_conventions.md` 是规范性文件。

```text
FLEX/
|-- Literature_Mining/
|   |-- rag_records/             # 结构化的 DOI/分子/性质 RAG 交接
|   |-- molecule_extraction/     # 文献分子与清洗后的种子库
|   |   |-- src/                 # DOI 发现、TDM 下载、解析、抽取
|   |   |-- scripts/             # CLI: doi_discovery, run_pipeline, ...
|   |   |-- examples/            # 端到端演示（会产生真实计费调用）
|   |   `-- results/
|   `-- insight_mining/          # 电解液与 ML 方法洞见抽取
|       |-- src/
|       |-- run_ml_paper_scan.py
|       |-- run_electrolyte_insight.py
|       `-- results/
|-- Molecular_Space_Definition/
|   |-- src/                     # analysis/（空间分析）与 common/（化学工具）
|   |-- scripts/                 # CLI: 模型资产、质量评估、发布
|   |-- run_space_analysis.py
|   `-- outputs/                 # 整理后的空间、投影、聚类、报告
|-- Molecular_Space_Generation/
|   |-- src/                     # 流水线、生成器、过滤器、选择器、空间映射
|   |-- tests/
|   |-- configs/
|   |-- run_generation.py
|   `-- outputs/                 # 分阶段生成运行与 manifest
|-- LLM_Virtual_Screening/
|   |-- scripts/                 # CLI: 卡片构建、payload、sweep、校验
|   |-- tests/
|   |-- prompts/                 # 筛选提示与消融版本
|   |-- schemas/                 # 严格的输出契约
|   |-- configs/                 # 供应商与模型注册表
|   |-- data/dft_labels/processed/ # 面向 Webapp 的 DFT 标签导出
|   `-- results/
|-- Knowledge_Graph/
|   |-- src/                     # 概念词表、带方向的概念-性质边
|   |-- scripts/build_graph.py   # CLI: 写出图谱产物
|   |-- tests/
|   `-- outputs/                 # 派生物，在使用处构建，不入库
|-- Webapp/                      # FastAPI/SQLite API 与 React 前端
|   |-- backend/                 # 15 张表，空间/洞见/图谱/DFT 的导入
|   `-- frontend/                # 空间浏览器、知识图谱、专家评审
|-- assets/logo/                 # 标识、图标、组合标与生成器
|-- docs/
`-- README.md
```

AutoDFT 与 AutoMD 的实现单独维护。本仓库只在筛选流程需要时，把它们导出的性质表作为
外部的、可哈希溯源的输入记录下来。

已有中文补充报告集中索引于 [`docs/zh-CN/`](docs/zh-CN/README.md)。主要文档及生成器
输出以英文为准。

## 如何运行

先以可编辑模式安装本仓库一次：

```bash
pip install -e .
```

这会把模块名（`Knowledge_Graph`、`Webapp` 等）注册给解释器，于是跨模块导入无论从
哪里执行命令都能解析。不装的话，每个入口都会以 `ModuleNotFoundError` 失败。

下面的命令都从仓库根目录书写，因为其中的数据路径是相对它的。各模块自己的配置记录
在各自的 README 里。

安装共享的化学栈，它的依赖链覆盖文献挖掘和两个分子空间模块：

```bash
pip install -r Molecular_Space_Generation/requirements.txt
```

`rdkit` 用 conda 装最省事。`LLM_Virtual_Screening` 没有自己的 requirements 文件；
它的脚本用到 `requests`、`pandas`、`numpy`、`matplotlib`、`rdkit` 和 `Pillow`。
上面那条命令提供了除 `Pillow` 之外的全部，而 `Pillow` 只有绘图脚本需要：

```bash
pip install Pillow
```

## 维护中的产物

- 文献挖掘：清洗后的 822 分子氟代电解液种子库与洞见摘要。
- 分子空间定义：整理后的表示、投影、聚类和评审报告。
- 分子空间生成：23,505 个生成分子及其分阶段溯源，与 822 分子种子库合并为 24,327 行
  的最终空间。
- 知识图谱：在挖掘出的结构-性质陈述之上构建的有向概念-性质图 —— 89 个概念、86 个
  性质，其中 65 个承载着 854 条边中的某一条。每条边都带论文数以及
  raises/lowers/unclear 的方向。性质按短语匹配，所以 `ionic conductivity` 是一个
  节点，而不是一个取不到的目标。它是派生物，在使用处构建而不入库。
- 虚拟筛选：五个模型筛选了具备完整 SP/ESP 标签的 21,131 个生成分子。Feedback prompt 及其消融版本使用先导实验的证据。

## 当前状态

先导评审覆盖 75 个候选，反馈评审覆盖 74 个候选。[论文复现指南](docs/paper_reproduction.md) 列出了两次评审、多终点实验、机理分析和重筛使用的数据。

运行时 payload、原始响应、重试日志、API 凭据、本地模型资产以及大型外部计算表格，都
有意排除在常规 Git 之外。

## 验证

每一次 push 和 pull request 都会跑全部内容：`.github/workflows/tests.yml` 覆盖四个
套件、manifest 校验和，以及一项"知识图谱能逐字节重建"的检查。这个 workflow 存在
之前，测试就在这里但没人跑它，回归和 `main` 之间唯一的屏障是谁还记得。

每个套件都是离线的、不调用任何供应商，所以随时可以安全运行。

流水线模块使用 `unittest`：

```bash
python -m unittest Molecular_Space_Generation.tests.test_generation_pipeline
```

```bash
python -m unittest discover -s LLM_Virtual_Screening/tests -p "test_*.py"
```

筛选套件包含 manifest 完整性检查，它重新哈希每个被声明的 manifest 所指向的文件，
一旦某个记录的校验和不再描述该文件就失败。当工作区与仓库的差异仅来自平台行尾转换
时，受控文件会按 Git 的规范字节来比对。要看仓库中全部 48 个 manifest 的完整报告：

```bash
python LLM_Virtual_Screening/scripts/verify_manifests.py --all
```

前端使用 `vitest`，覆盖那些出 bug 也不会报错的纯逻辑 —— 散点图的算术、节点云的力
布局，以及 API 在哪里：

```bash
cd Webapp/frontend && npm test
```

预期：`25 passed`。这不是覆盖率目标。这些正是实际出过缺陷的函数 —— 一个把邻居一起
吞掉的命中半径、一个被拖进自己人群中心的枢纽节点、一个因为两者同名而被甩飞的节点
—— 而且下一个缺陷会看起来像渲染问题，而不是算错了数。

网页服务和知识图谱使用 `pytest`，一起运行：

```bash
python -m pytest Webapp/backend/tests Knowledge_Graph/tests \
  Literature_Mining/molecule_extraction/tests -q
```

预期：`118 passed`（71 个后端、29 个知识图谱、18 个语料切片）。`pytest.ini` 设置了
importlib 导入模式，因为这两个模块都把测试目录命名为 `tests`；在默认模式下只有第
一个能导入、收集就失败，而单独运行任一套件都能通过。

在全新克隆上的预期：筛选套件报告 `Ran 97 tests ... OK`，生成套件报告
`Ran 57 tests ... OK (skipped=3)`。那三个被跳过的测试通过循环真实的种子特征矩阵来
嵌入候选 —— 那是一份保留在 Git 之外的大型可复现性资产 —— 所以它们自行跳过，并把下载
方式写在原因里。缺资产不等于套件坏了，也不应该被读成那样。取回它就能运行：

```bash
python Molecular_Space_Definition/scripts/download_model_assets.py --assets smiles_transformer
```

`tests/` 下没有任何东西花钱或访问网络。`examples/` 正相反：
`Literature_Mining/molecule_extraction/examples/run_pipeline_example.py` 会执行真实
的出版商下载和计费的 LLM 调用。付费的筛选运行另外还受
`LLM_Virtual_Screening/README.md` 中的检查清单约束。

## 许可

MIT，见 [`LICENSE`](LICENSE)。它覆盖本仓库中的代码。
[`CITATION.cff`](CITATION.cff) 承载引用元数据；GitHub 会读它来提供
*Cite this repository* 按钮。

`results/` 和 `outputs/` 下的数据随之发布，但那些目录里有两样东西不是我们能转授权
的：抽取出的文献记录带着被挖掘出版商自己的条款，`Molecular_Space_Definition/` 下
vendored 的第三方模型源码保留各自的许可。再分发某个产物之前，先读它旁边的 manifest。

---

本文件是 [`README.md`](README.md) 的中文翻译。英文版是权威版本；两者应当同时更新。

## 论文数据与复现

图与数据的对应关系见 [paper_reproduction.md](docs/paper_reproduction.md)，
各图工作表与源数据见 [Source Data 索引](docs/source_data.md)。
