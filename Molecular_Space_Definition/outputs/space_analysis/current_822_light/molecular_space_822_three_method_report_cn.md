# 822 分子空间重建说明

## 评分逻辑修正

本次重新检查后，原报告中把 `candidate_score` 表述为 overall representation score 是不严谨的。
`candidate_score` 是 HDBSCAN 参数搜索时使用的聚类候选目标函数，主要用于在同一种表示内部选择较合理的聚类参数；它不应直接作为 ECFP、SMILES Transformer 和 GNN 之间的最终优劣分数。

因此，当前报告将其重命名为 `cluster_candidate_score`，并新增 `chemical_resolution_score`。后者综合考虑聚类覆盖率、化学家族纯度、化学家族 NMI、分离度、簇平衡和簇数量合理性，更适合作为方法间的保守比较指标。

## SMILES Transformer 分数为什么看起来变化

SMILES Transformer 并没有在 822 版本中明显变差。旧版 680 分子空间中，SMILES Transformer 的 `candidate_score` 约为 0.641，family purity 约为 0.534，并且有 84 个噪声点；当前 822 版本中，`cluster_candidate_score` 为 0.673，family purity 为 0.606，噪声点为 0。

差异主要来自三个方面：第一，分子库从 680 变为 822，新增和剔除分子都会改变 UMAP/HDBSCAN 的边界；第二，当前计算使用 CPU 但同一权重 `trfm_12_23000.pkl`，方法本身没有改变；第三，旧报告和新报告混用了不同含义的分数名称，容易造成“分数下降”的误读。

## GNN 分数为什么之前偏高

之前 GNN 行使用的是 `local_mpnn`，不是预训练 GROVER。`local_mpnn` 是 deterministic untrained graph-message-passing 表示，能够产生较强的局部图结构划分，因此在 HDBSCAN 的 `cluster_candidate_score` 上会偏高。但它不是经过大规模分子预训练的 GROVER，不能作为最终 graph representation 结论。

现在已经补齐 `grover_base.pt/json` 和 `huggingmolecules` 源码，并对 822 分子重新运行 `--graph-model grover_base`。当前 `current_822` 中的 GNN 结果已经替换为 GROVER，不再使用 local MPNN。

## 为什么新版空间和旧版明显不同

新版空间不同是合理的，主要原因有三点：

1. 分子库从旧分析集扩展/重整为 822 个中性含氟有机分子，新增了 187 个 LLM-RAG V3 分子，同时排除了 83 个旧库非目标分子。
2. 聚类是对当前输入集合重新执行 UMAP/HDBSCAN；只要输入分布变化，簇边界和簇编号就会变化，不能把旧 cluster label 当作稳定语义 ID。
3. 本轮重新接入了 GROVER，因此当前图空间语义与旧版 GROVER 更可比；但由于分子集合变为 822，cluster label 仍不能和旧版直接一一对应。

## 三种表示的当前结果

| display_name       | backend            | status   |   n_clusters |   n_noise |   family_purity |   family_nmi |   cluster_candidate_score |   chemical_resolution_score |
|:-------------------|:-------------------|:---------|-------------:|----------:|----------------:|-------------:|--------------------------:|----------------------------:|
| ECFP               | ecfp               | primary  |           10 |        47 |           0.59  |     0.283965 |                     0.631 |                    0.698588 |
| SMILES Transformer | smiles_transformer | primary  |           10 |        39 |           0.605 |     0.350762 |                     0.672 |                    0.880654 |
| GROVER             | grover             | primary  |           10 |        45 |           0.484 |     0.197145 |                     0.612 |                    0.520438 |

## 方法间一致性

| left_method   | right_method       |   mean_jaccard_overlap |   median_jaccard_overlap |   adjusted_rand_score |   normalized_mutual_info |
|:--------------|:-------------------|-----------------------:|-------------------------:|----------------------:|-------------------------:|
| ecfp          | gnn                |               0.228093 |                 0.25     |              0.489536 |                 0.490066 |
| ecfp          | smiles_transformer |               0.174492 |                 0.111111 |              0.453816 |                 0.499438 |
| gnn           | smiles_transformer |               0.168926 |                 0.111111 |              0.396166 |                 0.460267 |

当前结果中，GROVER 与 ECFP 的一致性高于 GROVER 与 SMILES Transformer，说明预训练图表示更强调原子-键拓扑和局部子结构，而 SMILES Transformer 给出更细粒度的序列化化学语义划分。三者差异是合理的。

## 化学含义是否变化

化学含义有变化，但不是错误。新版 SMILES Transformer 簇更细，能把 phosphate/phosphite、sulfone/sulfoxide、fluorinated ether/acetal、高氟化大分子等区域分开。ECFP 仍然更偏保守子结构邻域，出现较大的 ether/high-F basin。修正聚类选择逻辑后，GROVER 当前也形成约 10 个较均衡的图结构区，适合作为图表示的交叉验证；下游生成仍以 SMILES Transformer 主空间为核心。

因此后续分子生成应以新版 `current_822` 为准，不要沿用旧 cluster 编号解释。旧 cluster 只能作为历史版本参考。

## 图文件说明

1. `space_01_three_method_projection.*`：三种表示的 UMAP 投影，展示同一 822 分子库在局部指纹、序列模型和图模型视角下的空间划分。
2. `space_02_method_quality.*`：比较 chemical resolution score、family purity 和 cluster resolution。
3. `space_03_cross_space_consistency.*`：用 ARI/NMI 量化不同表示之间的 cluster 一致性。
4. `space_04_cluster_family_heatmap.*`：展示各方法主要 cluster 的化学家族组成，直接用于解释 cluster 的化学含义。
5. `space_05_cluster_balance.*`：展示聚类覆盖率、噪声比例和最大簇占比，判断空间是否被少数大簇主导。

## GROVER 完成情况

已完成 GROVER 822 表征。模型权重来自 `grover_base.pt/json`，源码使用 `huggingmolecules`，运行参数为 `--graph-model grover_base`。当前 GROVER 输出已替换 provisional local MPNN。

## 输出文件夹

- 主仓库运行版：`H:\Work\RA_Work\Electrolyte_ML_Project-feature-chemical-space-expansion\Electrolyte_ML_Project-feature-chemical-space-expansion\Molecular_Space_Definition\outputs\space_analysis\current_822`
- 主仓库轻量版：`H:\Work\RA_Work\Electrolyte_ML_Project-feature-chemical-space-expansion\Electrolyte_ML_Project-feature-chemical-space-expansion\Molecular_Space_Definition\outputs\space_analysis\current_822_light`
- LLM_Small 报告版：`H:\Work\RA_Work\Electrolyte_ML_Project-feature-chemical-space-expansion\LLM_Small\outputs\molecular_space_822_three_methods_report`
