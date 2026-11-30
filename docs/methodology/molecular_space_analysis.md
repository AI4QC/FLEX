# Preliminary plan for molecular-space analysis

This note records the initial design, when the literature set contained 718
molecules. The [space analysis guide](../../Molecular_Space_Definition/README.md)
describes the completed 822-molecule analysis and the published representation
outputs.

## 1. Objective
Before expanding the molecule set, characterise and compare the chemical space of
the electrolyte molecules already collected from the literature: establish their
similarity relationships, cluster structure and space boundaries under different
representations, and use that as the basis for designing the expansion strategy.

This stage is not about generating new molecules. It is about answering:
- Whether the existing molecules form stable structural clusters across different
  representation spaces.
- Whether different representation methods agree on molecular similarity and on
  where cluster boundaries fall.
- Which regions of the existing space are dense and well known, and which may act
  as cross-cluster bridges or as sparse regions worth exploring.

## 2. Data and scope
- Source: `Literature_Mining/molecule_extraction/results/clean_data_result/fluorinated_electrolytes_clean.jsonl`
- Initial size: 718 molecules extracted from the literature.
- Primary subject of the first pass: neutral, single-component organic molecules.
- Note: salts, charged species and a small number of special-role molecules are
  only labelled in the first pass, not included in the main space analysis, to
  avoid significantly disturbing the similarity structure and the clustering.

## 3. Overall approach
Several representations are analysed in parallel. Three chemical spaces are built
over the same set of molecules and compared within one analysis framework:
- A topological space from structural fingerprints.
- A sequence-representation space from a SMILES language model.
- A molecular-graph representation space from a pretrained graph neural network.

Comparing the three shows how differently each representation describes
similarity, local neighbourhoods and cluster boundaries for fluorinated
electrolyte molecules, which in turn marks out the regions the expansion should
target.

## 4. Representation methods

### 4.1 ECFP / Morgan fingerprint space
- Method: Morgan fingerprints via RDKit, suggested parameters `radius=2`,
  `nBits=2048`.
- Similarity: Tanimoto similarity.
- Role:
  - The base representation and reference baseline for structural similarity.
  - Captures how local topology, substituent changes and functional-group
    substitutions affect similarity.
  - Suited to delimiting known structural neighbours and conservative expansion
    regions.
- References:
  - Rogers D, Hahn M. Extended-Connectivity Fingerprints. *Journal of Chemical Information and Modeling*. 2010, 50(5): 742-754. https://doi.org/10.1021/ci100050t
  - Wu Z, Ramsundar B, Feinberg EN, et al. MoleculeNet: a benchmark for molecular machine learning. *Chemical Science*. 2018, 9: 513-530. https://doi.org/10.1039/C7SC02664A

### 4.2 SMILES language-model space
- Method: SMILES embeddings from a pretrained molecular language model, ChemBERTa
  first; SMILES Transformer can be added as a comparison if needed.
- Similarity: cosine similarity.
- Role:
  - Describes molecules through sequence patterns and pretrained semantics.
  - Covers what fingerprints cannot express about global combinatorial patterns.
  - Helps identify potential bridging molecules that are close in semantic
    representation without necessarily being local-topology neighbours.
- References:
  - Honda S, Shi S, Ueda HR. SMILES Transformer: Pre-trained Molecular Fingerprint for Low Data Drug Discovery. *arXiv*. 2019. https://arxiv.org/abs/1911.04738
  - Chithrananda S, Grand G, Ramsundar B. ChemBERTa: Large-Scale Self-Supervised Pretraining for Molecular Property Prediction. *arXiv*. 2020. https://arxiv.org/abs/2010.09885

### 4.3 Pretrained graph-neural-network space
- Method: molecular-graph embeddings from a pretrained GNN or graph transformer,
  GROVER first.
- Similarity: cosine similarity.
- Role:
  - Describes relationships between molecules through the 2D molecular graph and
    message passing.
  - More sensitive to scaffold connectivity, functional-group combinations and
    overall topology.
  - One of the main representations for clustering and for partitioning the space.
- References:
  - Rong Y, Bian Y, Xu T, et al. Self-Supervised Graph Transformer on Large-Scale Molecular Data. *Advances in Neural Information Processing Systems*. 2020, 33. https://papers.nips.cc/paper/2020/hash/94aef38441efa3380a3bed3faf1f9d5d-Abstract.html
  - Wu Z, Ramsundar B, Feinberg EN, et al. MoleculeNet: a benchmark for molecular machine learning. *Chemical Science*. 2018, 9: 513-530. https://doi.org/10.1039/C7SC02664A

### 4.4 Optional extension: 3D representations
- Method: a 3D method such as Uni-Mol, if conformation, polarity or
  solvation-related properties later need to be connected to the space.
- Current standing:
  - Not a core method for the first stage.
  - Considered after the three spaces above have been compared, if the comparison
    calls for it.
- Reference:
  - Zhou F, Li Q, Chen L, et al. Uni-Mol: A Universal 3D Molecular Representation Learning Framework. *ICLR*. 2023. https://openreview.net/forum?id=6K2RM6wVqKu

## 5. Analysis workflow

### 5.1 Preprocessing
- Canonicalise SMILES.
- Deduplicate, and check that RDKit can parse every entry.
- Record basic properties: molecular weight, atom count, fluorine count,
  functional-group class, and the role labels from the literature.
- Restrict the main analysis set to neutral, single-component organic molecules.

### 5.2 Building the spaces
- ECFP / Morgan fingerprint space.
- SMILES language-model embedding space.
- Pretrained GNN embedding space.

### 5.3 The same analysis within each space
- Dimensionality reduction: UMAP or t-SNE for a two-dimensional projection.
- Clustering: HDBSCAN first, with hierarchical clustering as support where needed.
- Neighbourhood analysis: build a kNN graph and check how stable local
  neighbourhoods are.
- Annotation: interpret the clusters against functional-group class, role labels
  and degree of fluorination.

### 5.4 Cross-space comparison
- Whether a molecule keeps the same neighbours across representations.
- How stable the cluster count, the cluster boundaries and the outlier
  distribution are between representations.
- Identify three kinds of region:
  - Dense known regions, for conservative expansion.
  - Inter-cluster bridging regions, for cross-family or transitional expansion.
  - Sparse frontier regions, for exploratory expansion, subject to stricter
    plausibility constraints.

## 6. Expected output
- A standardised molecular-space analysis table.
- A two-dimensional chemical-space map for each of the three representations.
- Clustering and nearest-neighbour results for each of the three
  representations.
- A cross-space comparison summary, explaining how the representations differ in
  how they define the chemical space.
- A region breakdown for the expansion that follows:
  - Conservative expansion region.
  - Bridging expansion region.
  - Exploratory expansion region.

## 7. What this gives the expansion stage
After this stage, expansion no longer relies mainly on random generation or ad-hoc
modification; it works from a known space structure:
- To raise the success rate of generation, expand locally within dense known
  regions.
- To find candidates from other families, look first at the bridging regions.
- To raise novelty, explore the sparse frontier - with stricter chemical
  plausibility filtering on top.
