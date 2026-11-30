"""Tables underlying the current Figure 3 and Supplementary Figure 9."""
from __future__ import annotations

import json

import numpy as np
import pandas as pd


def prepare_figure3(fig, manuscript, panel, section, read, naming, export):
    proposal = fig / 'work/F3/proposal_20261128'
    published_figure = manuscript / 'figures/main/Figure3.pdf'
    nominations_path = proposal / 'nominations_overlap.json'
    rounds = json.loads(nominations_path.read_text(encoding='utf-8'))['rounds']
    stage_ids = {
        'Pilot': ('pilot_v006', 'v006', 'first-round-p0'),
        'Feedback': ('feedback_v007_p4', 'P4', 'second-round-p4'),
    }

    def named_candidates(data, key, display='candidate'):
        data = data.copy()
        original = data[key]
        published = original.map(lambda value: naming('candidate', value))
        if display in data.columns:
            if key != display and not published.equals(data[display]):
                raise ValueError('Figure 3 plotted candidate names disagree with naming_map.csv')
            data = data.drop(columns=display)
        data = data.drop(columns=key)
        data.insert(0, 'original_id', original)
        data.insert(0, display, published)
        return data

    review_path = proposal / 'review_pool_points.csv'
    review_data = read(review_path)
    if review_data.groupby('stage').size().to_dict() != {'Pilot': 75, 'Feedback': 74}:
        raise ValueError('Figure 3 requires 75 Pilot and 74 Feedback review records')
    pilot_ids = set(review_data.loc[review_data.stage == 'Pilot', 'candidate_id'])
    feedback_ids = set(review_data.loc[review_data.stage == 'Feedback', 'candidate_id'])
    if len(pilot_ids & feedback_ids) != 24 or len(pilot_ids | feedback_ids) != 125:
        raise ValueError('Figure 3 review-pool identity intersection differs from the manuscript')

    stage_rows = []
    for stage, (round_key, prompt, review_id) in stage_ids.items():
        counts = rounds[round_key]
        if counts['unique_candidates'] != (review_data.stage == stage).sum():
            raise ValueError(f'Figure 3a and review data disagree for {stage}')
        stage_rows.append({
            'prompt': naming('prompt', prompt),
            'original_prompt': prompt,
            'review': naming('review', review_id),
            'original_review': review_id,
            'formal_library_molecules': 21131,
            'nominating_models': counts['nominating_models'],
            'nominations_per_model': counts['candidates_per_model'],
            'total_nominations': counts['total_nomination_entries'],
            'unique_candidates': counts['unique_candidates'],
            'reviewer_count': 5,
            'additives_tested_as_pilot_feedback': 3 if stage == 'Pilot' else 0,
        })
    # Title of the retained Figure 3 proposal notes.
    proposal_notes = proposal / "\u65b9\u6848\u8bf4\u660e.md"
    pilot_cases = named_candidates(pd.DataFrame({
        'additive_id': ['B031', 'B016', 'B034'],
        'feedback_example': ['Positive', 'Negative', 'Mixed'],
    }), 'additive_id', 'additive')
    panel(3, 'a', 'Pilot and feedback screening', [
        section('F3_a_screening', pd.DataFrame(stage_rows), [published_figure, nominations_path],
                'Five models each nominated 20 molecules. Five experts reviewed the deduplicated pools.'),
        section('F3_a_pilot_feedback', pilot_cases, [published_figure, proposal_notes],
                'Pilot test outcomes incorporated into the Feedback prompt.'),
    ])

    ce_path = proposal / 'pilot_ce.csv'
    ce = named_candidates(read(ce_path), 'source_id')
    if len(ce) != 9 or not np.allclose(ce.absolute_ce_pct - ce.BE_ce_pct, ce.delta_ce_pp, rtol=0, atol=1e-12):
        raise ValueError('Figure 3b CE changes disagree with absolute and reference values')
    panel(3, 'b', 'Pilot Coulombic efficiency', [
        section('F3_b_CE', ce, [ce_path, published_figure],
                'CE relative to 85.16% for BE is in percentage points. The plotted labels report absolute CE.'),
    ])

    retention_path = proposal / 'pilot_retention.csv'
    retention = named_candidates(read(retention_path), 'source_id').drop(columns='source_sheet')
    if len(retention) != 12 or not np.allclose(
        100 * retention.Q_mAh_g / retention.Q3_mAh_g, retention.retention_pct, rtol=0, atol=1e-12
    ):
        raise ValueError('Figure 3c retention does not agree with the cycle-3 reference')
    panel(3, 'c', 'Pilot full-cell capacity retention', [
        section('F3_c_retention', retention, [retention_path, published_figure],
                'Retention at cycles 10, 25 and 50 relative to cycle 3. Cells cycled at 4.7 V, 1C and 28 °C.'),
    ])

    frozen_review = fig / 'source/data/tables/scores.csv'
    frozen_pool = read(frozen_review).rename(columns={'smiles': 'SMILES'})
    review = named_candidates(review_data, 'blind_id').merge(
        frozen_pool[['candidate_id', 'blind_id', 'SMILES', 'rank', 'x', 'y', 'practical_score', 'mean_overall_priority']],
        left_on=['candidate_id', 'original_id'], right_on=['candidate_id', 'blind_id'],
        validate='one_to_one', suffixes=('', '_frozen'),
    ).drop(columns='blind_id')
    compared = ['rank', 'x', 'y', 'practical_score', 'mean_overall_priority']
    if len(review) != len(review_data) or not np.allclose(
        review[compared], review[[f'{col}_frozen' for col in compared]], rtol=0, atol=1e-12
    ):
        raise ValueError('Figure 3 point export differs from the frozen review values')
    if not review.candidate.equals(review.candidate_id.map(lambda value: naming('candidate', value))):
        raise ValueError('Figure 3 blind labels and structure identifiers map to different names')
    review = review.drop(columns=[f'{col}_frozen' for col in compared])
    review.insert(0, 'review', review.stage.map(lambda stage: naming('review', stage_ids[stage][2])))
    review.insert(1, 'original_review', review.stage.map(lambda stage: stage_ids[stage][2]))
    points = review[['review', 'original_review', 'candidate', 'original_id', 'candidate_id', 'mean_overall_priority']]
    means = points.groupby(['review', 'original_review'], sort=False, as_index=False).agg(
        candidates=('candidate_id', 'size'),
        group_mean_overall_priority=('mean_overall_priority', 'mean'),
    )
    if means.group_mean_overall_priority.round(2).tolist() != [2.98, 3.12]:
        raise ValueError('Figure 3d group means differ from the manuscript')
    panel(3, 'd', 'Expert testing priority', [
        section('F3_d_priority', points, [review_path, frozen_review, published_figure],
                'Each point is the mean overall priority of five experts on the 1–5 scale.'),
        section('F3_d_group_means', means, [review_path, published_figure],
                'Each group mean weights the candidates in that review equally.'),
    ])

    space_path = fig / 'source/data/tables/space.csv'
    space = read(space_path).rename(columns={'x': 'UMAP_1', 'y': 'UMAP_2'})
    joined = review.merge(space, on='candidate_id', validate='many_to_one')
    if len(space) != 24327 or len(joined) != 149 or not np.allclose(
        joined[['x', 'y']], joined[['UMAP_1', 'UMAP_2']], rtol=0, atol=1e-12
    ):
        raise ValueError('Figure 3 review coordinates differ from the expanded molecular space')
    for letter, stage in [('e', 'Pilot'), ('f', 'Feedback')]:
        pool = joined.loc[joined.stage == stage, [
            'candidate', 'original_id', 'candidate_id', 'SMILES', 'UMAP_1', 'UMAP_2',
            'rank', 'practical_score', 'top20',
        ]].rename(columns={'top20': 'top20_by_practical_score'})
        top20 = pool.top20_by_practical_score
        if top20.sum() != 20 or not top20.equals(pool['rank'] <= 20):
            raise ValueError(f'Figure 3 {stage} pool top-20 flags disagree with rank')
        panel(3, letter, f'{stage} review pool', [
            section(f'F3_{letter}_review_pool', pool, [review_path, frozen_review, space_path, published_figure]),
            section(f'F3_{letter}_density_reference', space, [space_path],
                    'Shared reference space underlying the six contour bands.'),
        ])

    ratings_path = fig / 'source/data/ratings/summary.csv'
    ratings = read(ratings_path)
    ratings = ratings.loc[(ratings.reviewer_type == 'Combined') & (ratings.subset == 'matched'),
                          ['condition', 'dimension', 'mean', 'n_blocks']].rename(columns={'condition': 'original_id'})
    ratings.insert(0, 'prompt', ratings.original_id.map(lambda value: naming('prompt', value)))
    ratings['expert_count'] = 2
    if len(ratings) != 24 or not ratings.n_blocks.eq(5).all():
        raise ValueError('Supplementary Figure 9 requires 24 means from five matched blocks')
    export(ratings, 'supplementary/S09_explanation_ratings.csv', [ratings_path],
           'Equal weighting of two expert scores within each candidate–model set and five matched sets across the plot.')
