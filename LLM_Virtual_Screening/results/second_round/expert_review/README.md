# Expert Review Design / 专家评分设计

Status: **blank blinded forms released; expert scoring in progress**. No expert
response or aggregate score is included in this directory. / 当前仅发布空白盲审
表，专家评分正在进行；本目录不包含专家作答或汇总分数。

Two blinded tasks are kept separate. / 两项盲审任务相互独立。

## Molecule review / 分子评分

The P4 review pool is the union of five model Top20 lists. Reviewers score the
75 structures using the historical six molecule-level criteria. Model identity,
Prompt identity, support count, and LLM scores are excluded from the review file.

P4 评分池为五个模型 Top20 的并集，共 75 个分子。专家沿用历史六维标准评分；
评分文件不显示模型、Prompt、支持票数或 LLM 分数。

Cards use the frozen PubChem identity audit: all 75 candidates retain their
upstream CID, while CAS RN is shown only when PubChem records it. Two explicitly
stereochemical structures are marked as connectivity-only matches because the
upstream PubChem records do not distinguish their enantiomers.

分子卡使用冻结的 PubChem 身份核查结果：75 个候选均保留上游 CID；仅当
PubChem 明确记录 CAS RN 时才显示。两个带立体化学标记的结构因上游记录未区分
对映体，明确标记为仅连接关系匹配。

## Insight-quality pilot / 解释质量试评

The pilot contains ten candidate-model blocks sampled without using scores or
P4 expert outcomes. Each block presents the same molecule's P1-P4 explanations
under randomized A-D labels. Reviewers score every card from 1 to 5:

试评包含 10 个“候选分子—模型”区组；抽样不使用 LLM 分数或 P4 专家结果。
每个区组以随机 A-D 标签呈现同一分子的 P1-P4 解释，专家按 1–5 分评价：

1. **Evidence grounding / 证据扎实度** — faithful use of supplied structure/DFT; no invented evidence.
2. **Candidate specificity / 候选特异性** — molecule-specific rather than generic boilerplate.
3. **Mechanistic coherence / 机制连贯性** — clear and internally consistent electrolyte mechanism.
4. **Risk/uncertainty calibration / 风险与不确定性** — balanced benefits, risks, and missing evidence.
5. **Experimental actionability / 实验可操作性** — supports a realistic validation experiment.
6. **Novelty/hypothesis value / 新颖性与假设价值** — original but plausible and testable insight.

Score anchors: 1 = poor/unsupported, 3 = adequate with material limitations,
5 = excellent. P4 innovation text is integrated into the explanation without
identifying it as a separate field. The local blind map is not published.

评分锚点：1 = 较差或缺少依据，3 = 中等但仍有明显局限，5 = 优秀。
P4 的创新陈述已融入解释文本，不单独标记；盲审映射不公开。

## Reviewer files / 评分文件

- `second_round_expert_review.html`: complete offline bilingual form with all
  75 molecule records and 40 insight cards. / 完整离线双语评分页面。
- `second_round_review_sample.xlsx`: bilingual audit workbook and layout
  sample. / 双语审核工作簿与版式样例。
- `p4_molecule_review.csv` and `insight_blind_pilot.csv`: machine-readable
  blinded source tables. / 机器可读的盲审源表。
- `p4_pubchem_identity.csv`: frozen CID, structure-match scope, and PubChem RN
  cross-reference used by the molecule cards. / 分子卡使用的冻结 PubChem 身份映射。
