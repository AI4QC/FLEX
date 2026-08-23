# 分子空间分析初步计划

## 1. 研究目标
在开展分子扩充之前，先对现有文献电解液分子进行系统的化学空间表征与比较分析，明确其在不同表征体系下的相似性关系、聚类结构与空间边界，以此作为后续分子扩充策略设计的依据。

本阶段的重点不在于直接生成新分子，而在于回答以下问题：
- 现有分子在不同表征空间中是否呈现稳定的结构簇。
- 不同表征方法对分子相似性与聚类边界的刻画是否一致。
- 现有分子空间中哪些区域属于高密度已知区域，哪些区域可能构成跨簇桥接区域或稀疏探索区域。

## 2. 数据对象与分析范围
- 数据来源：`Literature_Mining/molecule_extraction/results/clean_data_result/fluorinated_electrolytes_clean.jsonl`
- 当前数据规模：718 个文献提取分子。
- 第一版主分析对象：中性、单组分有机分子。
- 说明：盐类、带电物种及少量特殊角色分子在第一版中仅做标记，不纳入主空间分析，以避免其对相似性结构与聚类结果造成显著扰动。

## 3. 总体方案
本计划采用多表征并行分析的思路，对同一批分子分别构建以下三类化学空间，并在统一分析框架下进行比较：
- 基于结构指纹的拓扑空间。
- 基于 SMILES 语言模型的序列表征空间。
- 基于预训练图神经网络的分子图表征空间。

通过对三类空间的对照分析，比较不同表征方式对氟代电解液分子相似性、局部邻域关系与聚类边界的刻画差异，并据此为后续分子扩充划定更明确的研究区域。

## 4. 拟采用的分子表征方法

### 4.1 ECFP / Morgan 指纹空间
- 方法：基于 RDKit 生成 Morgan fingerprint，建议参数为 `radius=2`、`nBits=2048`。
- 相似性度量：Tanimoto similarity。
- 作用：
  - 作为结构相似性分析的基础表征与对照基线。
  - 重点反映局部拓扑邻域、取代基变化及官能团替换对相似性的影响。
  - 适合用于界定已知结构近邻及保守扩充区域。
- 参考文献：
  - Rogers D, Hahn M. Extended-Connectivity Fingerprints. *Journal of Chemical Information and Modeling*. 2010, 50(5): 742-754. https://doi.org/10.1021/ci100050t
  - Wu Z, Ramsundar B, Feinberg EN, et al. MoleculeNet: a benchmark for molecular machine learning. *Chemical Science*. 2018, 9: 513-530. https://doi.org/10.1039/C7SC02664A

### 4.2 SMILES 语言模型表征空间
- 方法：采用预训练分子语言模型提取 SMILES embedding，优先考虑 ChemBERTa；如有必要，可补充 SMILES Transformer 作为对照。
- 相似性度量：cosine similarity。
- 作用：
  - 从序列模式与预训练语义角度刻画分子表示。
  - 补充传统指纹在全局组合模式表达上的局限。
  - 有助于识别在语义表示上相近、但在局部拓扑上未必完全相邻的潜在桥接分子。
- 参考文献：
  - Honda S, Shi S, Ueda HR. SMILES Transformer: Pre-trained Molecular Fingerprint for Low Data Drug Discovery. *arXiv*. 2019. https://arxiv.org/abs/1911.04738
  - Chithrananda S, Grand G, Ramsundar B. ChemBERTa: Large-Scale Self-Supervised Pretraining for Molecular Property Prediction. *arXiv*. 2020. https://arxiv.org/abs/2010.09885

### 4.3 预训练图神经网络表征空间
- 方法：采用预训练 GNN 或 Graph Transformer 提取分子图 embedding，优先考虑 GROVER。
- 相似性度量：cosine similarity。
- 作用：
  - 从 2D 分子图结构与消息传递角度刻画分子间关系。
  - 对骨架连接方式、官能团组合及整体拓扑结构更为敏感。
  - 可作为聚类分析与空间划分的重要表征之一。
- 参考文献：
  - Rong Y, Bian Y, Xu T, et al. Self-Supervised Graph Transformer on Large-Scale Molecular Data. *Advances in Neural Information Processing Systems*. 2020, 33. https://papers.nips.cc/paper/2020/hash/94aef38441efa3380a3bed3faf1f9d5d-Abstract.html
  - Wu Z, Ramsundar B, Feinberg EN, et al. MoleculeNet: a benchmark for molecular machine learning. *Chemical Science*. 2018, 9: 513-530. https://doi.org/10.1039/C7SC02664A

### 4.4 可选增强：3D 分子表征
- 方法：在后续需要进一步联系构象、极性或溶剂化相关性质时，可引入 Uni-Mol 等 3D 表征方法。
- 当前定位：
  - 不作为第一阶段核心方法。
  - 在前述三类空间完成初步比较后，根据需要进一步扩展。
- 参考文献：
  - Zhou F, Li Q, Chen L, et al. Uni-Mol: A Universal 3D Molecular Representation Learning Framework. *ICLR*. 2023. https://openreview.net/forum?id=6K2RM6wVqKu

## 5. 分析流程

### 5.1 数据预处理
- 统一 canonical SMILES。
- 去重并检查 RDKit 可解析性。
- 记录基本属性信息，包括分子量、原子数、含氟数、官能团类别及文献角色标签等。
- 将主分析数据集限定为中性、单组分有机分子。

### 5.2 多空间建模
- 构建 ECFP / Morgan 指纹空间。
- 构建 SMILES 语言模型 embedding 空间。
- 构建预训练 GNN embedding 空间。

### 5.3 各空间内的统一分析
- 降维可视化：采用 UMAP 或 t-SNE 进行二维投影展示。
- 聚类分析：优先采用 HDBSCAN，必要时辅以层次聚类。
- 邻域分析：构建 kNN 图，考察局部近邻关系的稳定性。
- 结果标注：结合官能团类别、角色标签、含氟程度等信息解释聚类结果。

### 5.4 跨空间比较
- 比较同一分子在不同表征空间中的近邻是否一致。
- 比较不同表征下聚类数量、聚类边界及离群点分布的稳定性。
- 识别以下三类区域：
  - 已知高密度区域，用于保守扩充。
  - 簇间桥接区域，用于跨家族或过渡型扩充。
  - 稀疏前沿区域，用于探索性扩充，但需叠加更严格的合理性约束。

## 6. 预期产出
- 一份标准化的分子空间分析数据表。
- 三种表征方式对应的二维化学空间图。
- 三种表征方式对应的聚类与近邻分析结果。
- 一份跨空间对比总结，用于说明不同表征方式对化学空间定义的差异。
- 一份面向后续分子扩充的区域划分建议，包括：
  - 保守扩充区。
  - 桥接扩充区。
  - 探索扩充区。

## 7. 对后续分子扩充的支撑方式
本阶段完成后，后续分子扩充将不再以随机生成或经验式修改为主，而是在明确空间结构的基础上开展：
- 若目标是提高生成成功率，可优先在已知高密度区域内进行局部扩充。
- 若目标是寻找跨家族的新候选分子，可优先关注桥接区域。
- 若目标是提高新颖性，可在稀疏前沿区域进行探索，但需叠加更严格的化学合理性筛选。

