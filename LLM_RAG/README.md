# Upload 目录（发布到 GitHub 用）

本目录整理了项目运行所需的“最小可用代码”，用于快速上传到 GitHub 或其他代码托管平台。包含：

- `LLM/`：本地 LLM 生成相关脚本
  - `generate_ollama.py`：使用 Ollama 调用 Qwen 等本地模型，按约束生成候选分子（严格 JSON），并内置 RDKit 即时校验、分子量限制与 F/C、F/O 比值计算。支持 `--threads` 固定 CPU 线程。
  - `provider_ollama.py`：Ollama HTTP 客户端封装（is_alive、chat、ensure_model）。
  - `llm_generate_stub.py`：占位生成器（无 LLM 也能跑通流程），输出少量示例分子到 `data/raw/candidates_llm.jsonl`。
- `scripts/`：数据抓取与清洗
  - `retrieval_crossref.py`：从 Crossref 抓取“Na 金属电解液/含氟溶剂”相关文献题录与摘要，写入 `data/raw/papers_crossref.jsonl`。
  - `clean_validate.py`：用 RDKit 校验/去重/黑名单过滤并生成 3D 构象（SDF）。对空结果做了健壮处理。
  - `run_pipeline.ps1`：一键串行执行（检索→生成→清洗+3D）。自动探测 Ollama API，优先走本地 LLM，失败则回退到占位脚本。

目录外依赖（上传时一并包含或在 README 顶层说明）：
- 数据输出路径：`data/raw`、`data/clean`（脚本运行自动创建）。
- 本地模型与缓存建议指向 H 盘（Windows）：`TMP/TEMP/HF_HOME/TRANSFORMERS_CACHE/PIP_CACHE_DIR/OLLAMA_MODELS`。

## 快速使用（Windows PowerShell）
1) 启动 Ollama（模型仓库建议在 H:\Ollama\Models）
- `$env:OLLAMA_MODELS='H:\\Ollama\\Models'`
- `Start-Process 'H:\\Scoop\\shims\\ollama.exe' 'serve' -WindowStyle Hidden`
- `(Invoke-WebRequest http://127.0.0.1:11434/api/tags -TimeoutSec 3).StatusCode` 应为 200

2) 仅生成候选（7B，固定 10 线程）
- `& 'H:\\Anaconda\\condabin\\conda.bat' run -n dig python Upload\\LLM\\generate_ollama.py --model qwen2.5:7b-instruct-q4_K_M --n 40 --attempts 6 --threads 10`

3) 清洗与 3D
- `& 'H:\\Anaconda\\condabin\\conda.bat' run -n dig python Upload\\scripts\\clean_validate.py`

4) 一键流水线
- `./Upload/scripts/run_pipeline.ps1`

## 说明
- 生成 JSON 字段：`name, family, subfamily, smiles, fluorine_pattern, rationale, source, mw, fc_ratio, fo_ratio`；
- 规则：SMILES 必须可被 RDKit 解析、为中性闭合分子；禁用 `[CH2]/[O-]/[Na+]` 等括号原子写法；MW ≤ 400；过滤酸氯/过氧/叠氮等高风险片段；
- `--threads` 会映射到 Ollama 的 `num_thread`，默认 10（与你 CPU 物理核匹配）。

---