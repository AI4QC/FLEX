# 基于分子空间分析结果的分子生成实施方案

## 1. 当前项目状态

- 文献挖掘模块 `LLM_RAG_V3/` 已完成，得到 `718` 个氟代电解液相关分子。
- 分子空间定义模块 `Molecular_Space_Definition/` 已完成，主分析数据集为 `680` 个中性、单组分、RDKit 可解析分子。
- 当前最重要的空间分析结论已经明确：
  - `SMILES Transformer` 是主空间。
  - `GROVER` 是图空间交叉验证。
  - `ECFP / Morgan` 是保守结构基线。
- 旧的 `Molecular_Space_Expansion/scripts/expansion/` 已不再保留；生成工作已迁移到新的并列模块 `Molecular_Space_Generation/`。

## 2. 生成阶段的总体目标

下一阶段不再做“无差别扩充”，而是做“空间分析驱动生成”。

核心目标：

1. 在生成前先向 LLM 注入电解液样分子的 SMILES 规则与改写规则。
2. 基于空间结果设计三种不同目标函数的生成策略。
3. 通过后过滤、空间回映射和多目标选择，得到去重后 `20000+` 候选分子。
4. 为后续的 DFT、MD 和主动学习阶段提供结构清晰、策略可解释的候选库。

## 3. 生成模块的结构

`Molecular_Space_Generation/` 采用四阶段流程：

1. `context`
   - 读取 `analysis_dataset.csv`
   - 读取聚类摘要、代表分子、方法比较结果
   - 生成机器可读的上下文
2. `generate`
   - 按策略构建提示词
   - 调用 LLM 或本地模板后端产出原始候选
3. `select`
   - 进行 RDKit 过滤、去重、空间回映射和多目标打分
   - 输出最终候选表
4. `report`
   - 输出策略配额、空间覆盖和选择摘要

主入口：

```bash
python Molecular_Space_Generation/run_generation.py --stage all
```

## 4. 规则注入方案

本项目采用“规则手册 + 后过滤”的双层方案。

### 4.1 LLM 前置规则手册

规则手册文件：

- `Molecular_Space_Generation/docs/electrolyte_smiles_rulebook.md`

规则重点不是单纯的 SMILES 语法，而是电解液样分子的写法与修改方式，包括：

- 只允许单分子、闭壳层、中性结构。
- 禁止盐、金属、自由基、多片段、同位素标记和占位符原子。
- 优先围绕已有电解液家族做局部改写，而不是发散式生成。
- 每条输出必须带简短设计理由。
- 输出必须是固定 JSON schema。

### 4.2 后过滤逻辑

后过滤不再依赖简单的固定元素白名单，而以以下约束为主：

- 当前种子空间中真实出现的结构类型
- 中性、单组分、RDKit sanitize 成功
- 策略级描述符包络
- 明显反应性结构剔除
- 去重与原始种子排重

## 5. 三类生成策略

### 5.1 Strategy A：保守强化

- 目标数量：`12000`
- 主簇：`SMILES Transformer 2 / 7 / 9`
- 交叉参考：`GROVER 1 / 4 / 6 / 9`，`ECFP 1 / 3 / 4`
- 设计重点：
  - 局部取代
  - 轻度氟化变化
  - 链长微调
  - 支链切换
  - 环上保守改写

该策略优先追求高质量、高成功率和与已知有效区域的邻近性。

### 5.2 Strategy B：桥接扩充

- 目标数量：`6000`
- 主簇：`SMILES Transformer 4 / 6`
- 交叉参考：`GROVER 5 / 8 / 9`，`ECFP 4`
- 设计重点：
  - ether/ester/carbonate bridge
  - scaffold grafting
  - 双源片段拼接

该策略用于探索簇间过渡带，兼顾合理性与新颖性。

### 5.3 Strategy C：前沿探索

- 目标数量：`2000`
- 主簇：`SMILES Transformer 1 / 3 / 5 / 8`
- 交叉参考：`GROVER 2 / 3 / 7 / 10`
- 默认不把 noise cluster 作为主来源
- 设计重点：
  - specialist additive
  - 高氟区域探索
  - 多杂原子含氟骨架
  - 较大步长结构修改

该策略新颖性最高，但过滤应最严格。

## 6. 空间回映射与选择

每个通过基础过滤的候选都需要重新映射回三种空间，并记录：

- 最近邻 seed
- 最近簇
- 与最近 seed 的相似度
- 是否命中预设目标区域

最终选择器需要综合考虑：

- 结构有效性
- 去重唯一性
- 区域命中度
- novelty
- 跨空间一致性
- cluster coverage 增益
- 描述符包络合理性

输出的最终候选表至少包括：

- `candidate_id`
- `smiles_canonical`
- `target_strategy`
- `source_seed_ids`
- `target_cluster`
- `rule_pass`
- `novelty_score`
- `coverage_score`
- `selector_score`
- `selection_reason`

## 7. LLM4OPT 在本项目中的位置

本项目中的 `LLM4OPT` 不定义为新的分子表示模型，而定义为“优化与决策层”。

在 v1 中：

- 默认后端是 `heuristic`
- 预留 `llm4opt` 接口

其未来职责包括：

- 汇总当前轮的覆盖缺口
- 给下一轮分配策略预算
- 对边界候选排序
- 选择回流 seed

也就是说，`LLM4OPT` 更适合放在“候选选择与轮次调度”阶段，而不是直接替代 LLM 做 SMILES 生成。

## 8. 当前实现说明

`Molecular_Space_Generation/` 已经实现：

- 上下文构建
- 规则手册生成
- 提示词构建
- 原始候选生成
- RDKit 后过滤
- 空间回映射
- 选择与报告输出
- `heuristic` 选择后端
- `llm4opt` 接口占位

目前还提供一个 `template` 生成后端，用于本地 smoke test。

注意：

- `template` 后端只是验证工作流是否能跑通。
- 真正要得到去重后 `20000+` 的研究级候选库，必须使用 `llm` 后端。

## 9. 建议执行顺序

1. 使用 `template` 后端跑通本地测试与小规模流程。
2. 检查 `cluster_rulebook.json` 和 `electrolyte_smiles_rulebook.md` 是否符合导师预期。
3. 使用真实 LLM 后端开展大规模过采样生成。
4. 运行选择器，得到三策略最终库。
5. 抽样人工检查候选分子质量。
6. 将最终库送入后续 DFT / MD / active learning 阶段。

## 10. 参考命令

小规模流程验证：

```bash
python Molecular_Space_Generation/run_generation.py \
  --stage all \
  --space-dir Molecular_Space_Definition/outputs/space_analysis/selected_best_methods \
  --seed-csv Molecular_Space_Definition/outputs/space_analysis/selected_best_methods/data/analysis_dataset.csv \
  --target-unique 100 \
  --generator-backend template \
  --selector-backend heuristic
```

研究级生成：

```bash
python Molecular_Space_Generation/run_generation.py \
  --stage all \
  --space-dir Molecular_Space_Definition/outputs/space_analysis/selected_best_methods \
  --seed-csv Molecular_Space_Definition/outputs/space_analysis/selected_best_methods/data/analysis_dataset.csv \
  --target-unique 20000 \
  --generator-backend llm \
  --selector-backend heuristic
```
