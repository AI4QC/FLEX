# Electrolyte_ML_Project

基于检索增强生成（RAG）的含氟电解液分子挖掘项目。  
当前主要代码集中在 `LLM_RAG_V3/`，用于从期刊文献中系统挖掘含氟液态电解液分子及其性质（支持文本 + 图片的联合分析）。

---

## 仓库结构

```text
Electrolyte_ML_Project/
├─ LLM_RAG_V3/             # 含氟电解液 RAG 挖掘流水线（当前推荐）
│  ├─ LLM_RAG_V3/          # 子项目根目录（src / scripts / results / test）
│  └─ old_unused/          # 早期分子生成 / 高斯输入脚本（仅保留参考）
└─ .gitignore              # 常规 Python / IDE 排除配置
```

> 若只想运行当前版本的文献挖掘，请直接参考  
> `LLM_RAG_V3/LLM_RAG_V3/README.md`。下面只给出顶层的最小说明。

---

## 依赖与准备

- Python ≥ 3.9，建议使用 Conda 虚拟环境。  
- 安装依赖（在仓库根目录）：
  ```bash
  pip install -r repo/LLM_RAG_V3/LLM_RAG_V3/requirements.txt
  ```

- 在 `repo/LLM_RAG_V3/LLM_RAG_V3` 目录创建本地 `API.txt`（**不要提交到 Git**），示例：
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

- 运行 TDM 相关脚本时，需要在具有相应出版商订阅权限的机构 IP 或合法 VPN 环境下进行。

---

## 快速开始（LLM_RAG_V3）

以下命令均在仓库根目录执行。

### 1. 自动发现含氟电解液相关 DOI（OpenAlex）

```bash
cd repo/LLM_RAG_V3/LLM_RAG_V3
python scripts/doi_discovery.py
```

- 使用 OpenAlex 对期刊白名单进行检索，结合更适配含氟液态电解液的查询词和内部分类逻辑，过滤掉固态 / 聚合物 / 电催化等非目标领域；  
- 结果写入 `LLM_RAG_V3/data/doi/doi_list_seed.csv`（自动去重）。

### 2. 小规模流程测试（推荐先跑）

```bash
cd repo/LLM_RAG_V3/LLM_RAG_V3
python scripts/run_pipeline.py --mode test --cap_size 10
```

- 使用 `src.pipeline_core.TEST_DOIS` 中的少量 DOI 进行端到端测试：  
  下载 → 解析 → 切分 → Qwen‑VL 抽取（包括在图题预筛选通过后对图像进行多模态识别）；  
- 每篇文献最多处理 `--cap_size`（或 `--max_chunks_per_paper`）个正文 / 表格 chunk，图像 chunk 在图题通过预筛选的前提下不会被随机裁剪；  
- 抽取结果写入 `LLM_RAG_V3/data/llm/` 及 `LLM_RAG_V3/results/llm_rag_outdata/` 等文件。

### 3. 全量文献挖掘

```bash
cd repo/LLM_RAG_V3/LLM_RAG_V3
python scripts/run_pipeline.py --mode full --doi_csv data/doi/doi_list_seed.csv
```

- 遍历 `LLM_RAG_V3/data/doi/doi_list_seed.csv` 中的所有 DOI；  
- 通过出版商 TDM API 和 Crossref/OpenAlex 下载全文（XML/PDF），并解析为统一 JSON；  
- 对正文 / 表格 / 图注进行切片并调用 Qwen‑VL 抽取含氟电解液分子及性质：  
  - 能获取所有相关出版社的 PDF 和论文中图片；  
  - 在图像送入 LLM 之前，通过图题预筛选仅保留大概率含有分子结构 / HOMO‑LUMO / ESP 等信息的图；  
- 聚合后输出到 `LLM_RAG_V3/data/llm/` 和 `LLM_RAG_V3/results/llm_rag_outdata/`。

随后可以使用 `LLM_RAG_V3/results` 中的脚本和数据：
- `results/doi_stats/`：对 DOI 进行图谱分析和统计（含绘图脚本）；  
- `results/clean_data_result/`：使用迭代优化后的数据清洗脚本，得到更准确完整的含氟分子列表及其图谱统计，用于后续 RDKit / UNIMOL 建模与分子设计。

