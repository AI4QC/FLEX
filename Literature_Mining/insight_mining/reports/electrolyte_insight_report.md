# Electrolyte Insight Report

## Summary

本报告总结当前仓库中 `Electrolyte insight 挖掘` 的阶段性结果。

数据来源：

- `results/electrolyte/raw/electrolyte_insight_records_raw.jsonl`
- `results/electrolyte/processed/electrolyte_insight_records_cleaned.jsonl`
- `results/electrolyte/processed/electrolyte_summary.json`

当前采用的口径是：

- 按 `doc_id` 去重
- 每个 `doc_id` 优先保留最后一条非错误记录
- 如果某个 `doc_id` 只有错误记录，则保留最后一条错误记录

## Cleaned statistics

| Item | Count |
| --- | ---: |
| raw records | 16814 |
| unique doc_ids | 6321 |
| cleaned records | 6321 |
| cleaned successful | 6284 |
| cleaned errors | 37 |
| cleaned electrolyte-relevant | 4228 |

## Main findings

### Electrolyte type

高频类型：

- `mixed`
- `solvent`
- `polymer`
- `additive`
- `salt`
- `ionic_liquid`

### Application

高频应用场景：

- `LIB`
- `Li-S`
- `ASSB`
- `SIB`
- `Li-air`

### Performance targets

高频性能目标：

- `ionic conductivity`
- `oxidation stability`
- `electrochemical stability window`
- `Coulombic efficiency`
- `thermal stability`
- `viscosity`
- `cycling stability`
- `SEI stability`

### Computational descriptors

高频描述符：

- `binding_energy`
- `HOMO`
- `LUMO`
- `coordination_number`
- `radial_distribution_function`
- `adsorption_energy`
- `activation_energy`
- `diffusion_coefficient`
- `solvation_structure`
- `solvation_energy`

## Interpretation

当前结果支持以下阶段性判断：

- 电解液设计是一个多目标平衡问题，不只是追求高电导
- 稳定性、界面行为、热安全和传输性质同时重要
- 电子结构与溶剂化/动力学描述符是 insight 抽取中的高频桥梁变量

## Limitations

- 这是去重后的阶段性结果，不是最终人工校验版 benchmark
- raw 结果中存在重复与错误记录，因此不能直接使用 raw 行数做汇报
- 一些 target / descriptor 仍有别名、大小写和粒度不一致问题

## Recommended use

建议把这条结果线作为：

- 后续知识库整理的基础目录
- prompt 与 schema 继续收敛的依据
- 人工精读和抽查文献的候选池
