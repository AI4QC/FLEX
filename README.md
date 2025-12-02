# Electrolyte_ML_Project

基于检索增强生成（RAG）的电解液候选分子挖掘项目。  
当前主要维护的代码集中在 `LLM_RAG_V2/`，用于从期刊文献中系统挖掘含氟电解液分子及其性质；`old_unused/` 只保留早期脚本（SMILES 生成、高斯输入等），不再参与现有流水线。

---

## 仓库结构

```text
Electrolyte_ML_Project/
├── LLM_RAG_V2/            # 新版文献挖掘流水线（当前推荐使用）
│   ├── src/               # 核心库代码（config/publisher_tdm/parsers/...）
│   ├── scripts/           # 运行脚本入口（doi_discovery, run_pipeline）
│   ├── requirements.txt   # 本模块依赖
│   └── README.md          # 模块级详细说明（推荐重点阅读）
├── old_unused/            # 早期分子生成/高斯输入脚本（仅存档）
└── .gitignore             # 常规 Python / IDE 排除配置
```

> 若只想跑通当前版本的文献挖掘，请直接参考 `LLM_RAG_V2/README.md`，下面只给出顶层的最小操作说明。

---

## 依赖与准备

- Python ≥ 3.9，建议使用 Conda 虚拟环境。
- 安装依赖（在仓库根目录）：
  ```bash
  pip install -r LLM_RAG_V2/requirements.txt
  ```
- 在仓库根目录创建本地 `API.txt`（**不要提交到 GitHub**），示例：
  ```text
  elsevier:YOUR_ELSEVIER_KEY
  spring nature:YOUR_SPRINGER_NATURE_KEY
  wiley:YOUR_WILEY_KEY
  siliconflow:YOUR_SILICONFLOW_API_KEY
  ```
- 在 SiliconFlow 控制台选择要使用的 Qwen-VL 模型（如 `Qwen/Qwen-VL-Chat`），并设置环境变量：
  ```bash
  # 以 PowerShell 为例
  $env:QWEN_VL_MODEL = "Qwen/Qwen-VL-Chat"
  ```
- 运行 TDM 相关脚本时，需要在具备三大出版商订阅权限的机构 IP 或 VPN 环境下。

---

## 快速开始（LLM_RAG_V2）

以下命令均在仓库根目录执行：

### 1. 自动发现含氟电解液相关 DOI

```bash
python LLM_RAG_V2/scripts/doi_discovery.py
```

- 使用一组关键词在 Crossref 上检索电解液 / 含氟溶剂文献；  
- 过滤出 2000 年以来、出版商为 Elsevier/Wiley/Springer 的期刊文章；  
- 将结果写入或追加到 `data/doi_list_seed.csv`（自动去重）。

### 2. 小规模流程测试（建议先跑）

```bash
python LLM_RAG_V2/scripts/run_pipeline.py --mode test --cap_size 10
```

- 使用 `src.pipeline_core.TEST_DOIS` 中的少量 DOI（可在对应文件中修改）执行：  
  下载 → 解析 → chunk → Qwen-VL 抽取；  
- 每篇文章最多处理 `--cap_size`（或 `--max_chunks_per_paper`）设定数量的 chunk；  
- 将抽取到的分子与性质写入：`data/literature_testset_molecules_test.jsonl`。

### 3. 全量文献挖掘

```bash
python LLM_RAG_V2/scripts/run_pipeline.py --mode full
```

- 遍历 `data/doi_list_seed.csv` 中的所有 DOI；  
- 调用三大出版商 TDM API 下载全文，并解析为统一 JSON；  
- 对文本 / 表格 / 图注进行切片并调用 Qwen-VL 抽取含氟电解液分子与性质；  
- 聚合后输出：`data/literature_testset_molecules_full.jsonl`。

生成的 JSONL 可以进一步转存为 Parquet/CSV，并结合 RDKit 等工具补充 SMILES/InChI、F/C、F/O 等结构特征，再对接 UNIMOL 或其它建模流程。

---

## 旧脚本说明

`old_unused/` 目录保留了早期的分子生成、高斯任务输入生成、SMILES 批处理等脚本，仅作历史备份和参考。  
这些脚本与 `LLM_RAG_V2` 流水线没有依赖关系，也不是当前推荐的使用入口。

