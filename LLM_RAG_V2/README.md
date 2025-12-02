## Electrolyte_ML_Project / LLM_RAG_V2

基于检索增强生成（RAG）的电解液候选分子挖掘模块。  
本目录对应新版的 **LLM_RAG_V2**，主要负责：

- 从 Elsevier / Springer / Wiley 等出版商的文献中系统挖掘含氟电解液分子；
- 借助 Crossref + 出版商 TDM API 获取全文 XML / PDF；
- 使用 SiliconFlow 的 Qwen-VL 模型，从文本 / 图注中抽取分子和性质；
- 生成可直接用于 UNIMOL 与下游建模的「文献测试集」。

旧版的 SMILES 生成和高斯任务脚本仍保存在仓库的 `old_unused/` 中，不再被当前流水线依赖。  
> 如果只想跑通当前版本，只需要按本 README 的依赖与「快速开始」步骤操作即可。

---

## 模块结构

- `project.md`  
  - 设计与方法论说明：项目目标、数据 Schema、整体流程。

- `src/`（库代码）  
  - `config.py`：读取 `API.txt`、定义统一的 `USER_AGENT` 和 SiliconFlow 相关配置。  
  - `publisher_tdm.py`：`PublisherTDMDownloader`，封装 Elsevier / Springer / Wiley 的 TDM 下载逻辑。  
  - `parsers.py`：将 XML / PDF 解析为统一 JSON 结构（`sections`/`tables`/`figures`）。  
  - `chunking.py`：把解析后的文档切片成 chunk，便于 LLM/RAG 使用。  
  - `llm_siliconflow.py`：创建 SiliconFlow 客户端，封装 Qwen-VL 文本/多模态调用与 JSON 解析。  
  - `extractors.py`：定义含氟电解液抽取的 prompt，并在 chunk 上批量调用 LLM。  
  - `doi_discovery.py`：实现基于 Crossref 的 DOI 自动发现逻辑。  
  - `pipeline_core.py`：实现下载 → 解析 → chunk → 抽取 → 聚合的核心管道函数 `run_pipeline(...)`，供脚本复用。

- `scripts/`（运行脚本）  
  - `doi_discovery.py`：命令行入口，调用 `src.doi_discovery.main()` 更新 `data/doi_list_seed.csv`。  
  - `run_pipeline.py`：统一入口脚本，替代原来的 `pipeline_test.py` 和 `pipeline_full.py`：  
    - `--mode test`：小规模测试，默认使用内置的 3 篇示例 DOI，输出 `data/literature_testset_molecules_test.jsonl`；  
    - `--mode full`：全量挖掘，遍历 `data/doi_list_seed.csv`，输出 `data/literature_testset_molecules_full.jsonl`；  
    - `--doi_csv PATH`：指定 DOI 列表 CSV（仅 full 模式使用）；  
    - `--max_papers N`：可选，限制本次处理的文献数量；  
    - `--max_chunks_per_paper N` / `--cap_size N`：控制每篇文献最多处理多少个 chunk。

- `requirements.txt`  
  - 依赖：`requests`, `beautifulsoup4`, `lxml`, `tqdm`, `PyMuPDF`, `openai`。

---

## 依赖与准备

1. **API.txt（本地，不提交仓库）**  
   在仓库根目录创建 `API.txt`，示例格式：
   ```text
   elsevier:YOUR_ELSEVIER_KEY
   spring nature:YOUR_SPRINGER_NATURE_KEY
   wiley:YOUR_WILEY_KEY
   siliconflow:YOUR_SILICONFLOW_API_KEY
   ```
   线上仓库只保留这一模板，不包含任何真实 key。

2. **安装依赖**
   在仓库根目录执行：
   ```bash
   pip install -r LLM_RAG_V2/requirements.txt
   ```

3. **配置 Qwen-VL 模型（SiliconFlow）**  
   在 SiliconFlow 控制台选择要使用的 Qwen-VL 模型（例如 `Qwen/Qwen-VL-Chat`），然后设置环境变量：
   ```bash
   # 以 PowerShell 为例
   $env:QWEN_VL_MODEL = "Qwen/Qwen-VL-Chat"
   ```

4. **网络与合规**  
   - 运行 TDM 相关脚本时，需要在具备三大出版商订阅权限的机构 IP 或 VPN 环境下；  
   - 所有请求统一使用 `src.config.USER_AGENT`，其中包含联系邮箱 `2019141230195@stu.scu.edu.cn`。

---

## 快速开始

以下命令均在仓库根目录执行。

### 1. 自动发现含氟电解液相关 DOI

```bash
python LLM_RAG_V2/scripts/doi_discovery.py
```

脚本会：
- 使用一组与含氟电解液相关的关键词在 Crossref 上检索；  
- 保留 2000 年之后、出版商为 Elsevier/Wiley/Springer 的期刊论文；  
- 根据期刊与年份设定 `priority`；  
- 将新 DOI 追加写入 `data/doi_list_seed.csv`（自动去重）。

### 2. 小规模测试（建议先跑）

```bash
python LLM_RAG_V2/scripts/run_pipeline.py --mode test --cap_size 10
```

脚本会：
- 使用内置的少量 DOI（可以在 `src.pipeline_core.TEST_DOIS` 中修改）执行下载 → 解析 → chunk → LLM 抽取；  
- 每篇文章最多处理 `--cap_size`（或 `--max_chunks_per_paper`）设定数量的 chunk；  
- 将抽取到的分子与性质写入：`data/literature_testset_molecules_test.jsonl`。

如果输出 JSON 中能看到 FEC/氟化溶剂等信息，并且与原文相符，就可以继续进行大规模挖掘。

### 3. 全量文献挖掘

```bash
python LLM_RAG_V2/scripts/run_pipeline.py --mode full
```

运行前确保：
- `data/doi_list_seed.csv` 中已有足量 DOI（来自 `doi_discovery.py` 或手工补充）；  
- SiliconFlow key 与 `QWEN_VL_MODEL` 已正确配置。

脚本会遍历所有 DOI，执行：
- 调用 TDM API 下载全文；  
- XML/PDF 解析与中间 JSON 存储到 `processed/...`；  
- 文本 / 表格 / 图注切片；  
- 调用 Qwen-VL 抽取含氟电解液分子与性质；  
- 聚合后输出到 `data/literature_testset_molecules_full.jsonl`。

后续我会将该 JSONL 转存为 Parquet/CSV，并结合 RDKit 进一步补充结构（SMILES/InChI、F/C、F/O 等），再接入 UNIMOL 做计算与结构–性质分析。

---

## 注意事项

- **速率与成本**  
  - Crossref 请求在 `src.doi_discovery` 中设置了请求间隔和单次最大条数；  
  - LLM 抽取阶段可以通过 `--max_chunks_per_paper` / `--cap_size` 控制每篇文献的调用次数。

- **接口更新**  
  - `src.publisher_tdm` 中的 API 端点和 Header 可能随出版商更新而变化，需要不定期对照官方文档调整。

- **数据目录**  
  - 默认输出位于仓库下的 `data/`、`raw/`、`processed/`、`processed_test/` 等目录；  
  - 这些产物仅为本地中间数据，如需长期保存建议同步到对象存储或数据库。

