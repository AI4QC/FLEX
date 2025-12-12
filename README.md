# Electrolyte_ML_Project

基于检索增强生成（RAG）的含氟电解液分子挖掘项目。  
当前主要代码集中在 `LLM_RAG_V2/`，用于从期刊文献中系统挖掘含氟液态电解液分子及其性质。

---

## 仓库结构

```text
Electrolyte_ML_Project/
├─ LLM_RAG_V2/            # 含氟电解液 RAG 挖掘流水线（当前推荐）
│  ├─ src/                # 核心库代码（config / publisher_tdm / parsers / ...）
│  ├─ scripts/            # 运行脚本入口（doi_discovery, run_pipeline 等）
│  ├─ results/            # DOI 发现阶段的结果（白名单 + DOI 列表 + 简单统计）
│  ├─ requirements.txt    # 子模块依赖
│  └─ README.md           # 子模块说明
├── old_unused/            # 早期分子生成/高斯输入脚本（仅存档）
└── .gitignore             # 常规 Python / IDE 排除配置
```

> 若只想运行当前版本的文献挖掘，请直接参考 `LLM_RAG_V2/README.md`。下面只给出顶层的最小说明。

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

- 在 SiliconFlow 控制台选择要使用的 Qwen‑VL 模型（如 `Qwen/Qwen-VL-Chat`），并设置环境变量，例如：

  ```bash
  # 以 PowerShell 为例
  $env:QWEN_VL_MODEL = "Qwen/Qwen-VL-Chat"
  ```

- 运行 TDM 相关脚本时，需要在具有相应出版社订阅权限的机构 IP 或合法 VPN 环境下进行。

---

## 快速开始（LLM_RAG_V2）

以下命令均在仓库根目录执行：

### 1. 自动发现含氟电解液相关 DOI（OpenAlex）

```bash
python LLM_RAG_V2/scripts/doi_discovery.py
```

- 使用 OpenAlex 对白名单期刊进行检索，过滤出液态电解液/含氟电解液相关 DOI；  
- 结果写入 `LLM_RAG_V2/data/doi_list_seed.csv`（自动去重）。

### 2. 小规模流程测试（建议先跑）

```bash
python LLM_RAG_V2/scripts/run_pipeline.py --mode test --cap_size 10
```

- 使用 `src.pipeline_core.TEST_DOIS` 中的少量 DOI 进行端到端测试：  
  下载 → 解析 → chunk → Qwen‑VL 抽取；  
- 每篇文献最多处理 `--cap_size`（或 `--max_chunks_per_paper`）个 chunk；  
- 抽取结果写入：`LLM_RAG_V2/data/literature_testset_molecules_test.jsonl` 等文件。

### 3. 全量文献挖掘

```bash
python LLM_RAG_V2/scripts/run_pipeline.py --mode full
```

- 遍历 `LLM_RAG_V2/data/doi_list_seed.csv` 中的所有 DOI；  
- 通过出版社 TDM API 下载全文，并解析为统一 JSON；  
- 对文本 / 表格 / 图注进行切片并调用 Qwen‑VL 抽取含氟电解液分子及性质；  
- 聚合后输出：`LLM_RAG_V2/data/literature_testset_molecules_full.jsonl` 等文件。  

生成的 JSONL 可以进一步转存为 Parquet/CSV，并结合 RDKit 计算结构特征，再接入 UNIMOL 或其他建模流程。
