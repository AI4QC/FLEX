# Electrolyte_ML_Project

基于检索增强生成（RAG）的电解液候选分子挖掘项目。当前线上可运行代码全部集中在 `LLM_RAG/`，其它目录仅保留历史脚本。该模块通过三步流程——文献检索 → LLM 生成 → RDKit 验证/3D 构象——快速筛选含氟溶剂体系，用于钠金属电池等场景的初步探索。

## 仓库结构

```
Electrolyte_ML_Project/
├── LLM_RAG/                # 实际使用的流水线
│   ├── LLM/                # 本地 LLM 请求封装与生成脚本
│   ├── scripts/            # 文献检索、清洗与一键脚本
│   └── README.md           # 模块级使用说明（命令、规则详述）
└── old_unused/             # 早期分子生成/高斯输入脚本（仅存档）
```

> 若只想跑通当前版本，请直接参考 `LLM_RAG/README.md`；本顶层 README 旨在概览项目并提供最小操作步骤。

## 依赖与准备
- Python ≥ 3.9，建议使用 Conda 虚拟环境（示例环境 `dig`）。
- `rdkit`, `pandas`, `pyarrow`, `requests`, `tqdm` 等科学计算依赖（按 `LLM_RAG/README.md` 安装）。
- 本地 LLM 推理服务：Ollama + Qwen2.5 Instruct (7B) 量化模型，或使用 `llm_generate_stub.py` 提供占位输出。
- Windows 环境下建议将模型/缓存定位到 H 盘（`OLLAMA_MODELS`, `HF_HOME`, `TRANSFORMERS_CACHE` 等）。

## 快速开始
1. **拉取文献上下文**  
   ```powershell
   & 'H:\Anaconda\condabin\conda.bat' run -n dig python LLM_RAG\scripts\retrieval_crossref.py
   ```
   输出 `data/raw/papers_crossref.jsonl`，作为 LLM 的检索 Context。

2. **启动 Ollama 并确保模型就绪**  
   ```powershell
   $env:OLLAMA_MODELS='H:\Ollama\Models'
   Start-Process 'H:\Scoop\shims\ollama.exe' 'serve' -WindowStyle Hidden
   ollama pull qwen2.5:7b-instruct-q4_K_M
   ```

3. **运行生成脚本（可选：使用占位脚本）**  
   ```powershell
   & 'H:\Anaconda\condabin\conda.bat' run -n dig `
     python LLM_RAG\LLM\generate_ollama.py --n 40 --attempts 6 --threads 10
   ```
   - 输入：`data/raw/papers_crossref.jsonl`（若不存在会跳过上下文）
   - 输出：`data/raw/candidates_llm.jsonl`，包含 `name/family/subfamily/smiles/...` 等字段并带 RDKit 校验。
   - 无法访问 LLM 时，可改跑 `LLM_RAG\LLM\llm_generate_stub.py` 生成若干示例 JSON。

4. **清洗、去重并生成 3D 构象**  
   ```powershell
   & 'H:\Anaconda\condabin\conda.bat' run -n dig python LLM_RAG\scripts\clean_validate.py
   ```
   - 输出 `data/clean/validated.parquet`（含有效性标签、InChIKey）与 `data/clean/valid_3d.sdf`。

5. **一键串行（可选）**  
   ```powershell
   ./LLM_RAG/scripts/run_pipeline.ps1
   ```
   脚本会按“检索 → 生成 → 清洗”的顺序执行，并自动探测本地 Ollama 服务，失败时回退到占位生成器。

## 数据输出约定
- 所有脚本默认写入仓库根下的 `data/raw/` 与 `data/clean/`，如不存在会自动创建。
- JSON/Parquet/SDF 均为本地临时产物；需要长期保存时请手动同步到对象存储或数据库。
- 生成结果字段包括：`name`, `family`, `subfamily`, `smiles`, `fluorine_pattern`, `rationale`, `source`, `mw`, `fc_ratio`, `fo_ratio`，可在后续可视化或下游建模中使用。

## 旧脚本
`old_unused/` 保留了早期的高斯任务生成脚本、批量 SMILES 处理工具等，仅供历史参考，对当前 RAG 流水线没有依赖。

---

更多模型参数、过滤规则、以及脚本内部细节请查阅 `LLM_RAG/README.md` 与对应源码。
