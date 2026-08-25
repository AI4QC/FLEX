from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Any, Dict, List

import pandas as pd

from .config import GenerationConfig
from .io_utils import read_jsonl, write_csv
from .space_data import load_seed_dataset_with_smiles_clusters


DEPTH_GENERATION_WEIGHTS = {
    "local": 0.18,
    "boundary": 0.28,
    "frontier": 0.27,
    "open": 0.27,
}

CLUSTER_DEPTHS = ("local", "boundary", "frontier", "open")

DEPTH_PRODUCTIVITY_WEIGHT = {
    "local": 0.92,
    "boundary": 1.08,
    "frontier": 1.16,
    "open": 1.35,
}


def _reason_count(series: pd.Series, reason: str) -> int:
    if series.empty:
        return 0
    return int(series.fillna("").astype(str).str.contains(reason, regex=False).sum())


def _safe_rate(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0
    return float(numerator) / float(denominator)


def build_adaptive_round_metrics(
    round_index: int,
    raw_records: List[Dict[str, Any]],
    filtered_df: pd.DataFrame,
    selected_df: pd.DataFrame,
    config: GenerationConfig,
) -> pd.DataFrame:
    raw_counter: Counter[tuple[str, int]] = Counter()
    for record in raw_records:
        strategy = str(record.get("target_strategy", ""))
        try:
            cluster = int(record.get("target_cluster", -1))
        except Exception:
            cluster = -1
        raw_counter[(strategy, cluster)] += 1

    selected_counter: Counter[tuple[str, int]] = Counter()
    if not selected_df.empty:
        for row in selected_df[["target_strategy", "target_cluster"]].to_dict(orient="records"):
            selected_counter[(str(row["target_strategy"]), int(row["target_cluster"]))] += 1

    rows: List[Dict[str, Any]] = []
    for strategy, spec in config.strategy_templates.items():
        for cluster in [int(value) for value in spec["target_clusters"]]:
            subset = filtered_df[
                (filtered_df["target_strategy"].astype(str) == strategy)
                & (pd.to_numeric(filtered_df["target_cluster"], errors="coerce") == cluster)
            ]
            raw_count = int(raw_counter.get((strategy, cluster), 0))
            local_fail_count = int((~subset["rule_pass"]).sum()) if "rule_pass" in subset else 0
            rule_pass_count = int(subset["rule_pass"].sum()) if "rule_pass" in subset else 0
            pubchem_found_count = int((subset.get("pubchem_status", pd.Series(dtype=str)) == "found").sum())
            selected_count = int(selected_counter.get((strategy, cluster), 0))
            duplicate_count = _reason_count(subset.get("rule_fail_reason", pd.Series(dtype=str)), "duplicate_candidate")
            copied_seed_count = _reason_count(subset.get("rule_fail_reason", pd.Series(dtype=str)), "copied_seed")
            pubchem_not_found_count = _reason_count(subset.get("rule_fail_reason", pd.Series(dtype=str)), "pubchem_not_found")
            pubchem_pending_count = _reason_count(subset.get("rule_fail_reason", pd.Series(dtype=str)), "pubchem_pending")
            rows.append(
                {
                    "round_index": int(round_index),
                    "target_strategy": strategy,
                    "target_cluster": cluster,
                    "raw_count": raw_count,
                    "filtered_count": int(len(subset)),
                    "rule_pass_count": rule_pass_count,
                    "pubchem_found_count": pubchem_found_count,
                    "selected_count": selected_count,
                    "duplicate_count": duplicate_count,
                    "copied_seed_count": copied_seed_count,
                    "pubchem_not_found_count": pubchem_not_found_count,
                    "pubchem_pending_count": pubchem_pending_count,
                    "local_fail_count": local_fail_count,
                    "rule_pass_rate": round(_safe_rate(rule_pass_count, raw_count), 6),
                    "selected_rate": round(_safe_rate(selected_count, raw_count), 6),
                    "duplicate_rate": round(_safe_rate(duplicate_count, raw_count), 6),
                    "copied_seed_rate": round(_safe_rate(copied_seed_count, raw_count), 6),
                    "pubchem_found_rate": round(_safe_rate(pubchem_found_count, raw_count), 6),
                }
            )
    return pd.DataFrame(rows)


def write_adaptive_round_metrics(
    metrics_history: List[pd.DataFrame],
    config: GenerationConfig,
) -> None:
    if not metrics_history:
        return
    full = add_adaptive_delta_metrics(pd.concat(metrics_history, ignore_index=True))
    write_csv(full, config.output_dir / "reports" / "adaptive_round_metrics.csv")


def add_adaptive_delta_metrics(metrics_df: pd.DataFrame) -> pd.DataFrame:
    if metrics_df.empty:
        return metrics_df.copy()
    work = metrics_df.sort_values(["target_strategy", "target_cluster", "round_index"]).copy()
    group_cols = ["target_strategy", "target_cluster"]
    count_cols = [
        "raw_count",
        "rule_pass_count",
        "pubchem_found_count",
        "selected_count",
        "duplicate_count",
        "copied_seed_count",
        "pubchem_not_found_count",
        "pubchem_pending_count",
        "local_fail_count",
    ]
    for col in count_cols:
        if col not in work.columns:
            continue
        delta_col = f"delta_{col}"
        previous = work.groupby(group_cols)[col].shift(1).fillna(0)
        work[delta_col] = (work[col] - previous).clip(lower=0).astype(int)
    delta_raw = work.get("delta_raw_count", pd.Series(0, index=work.index))
    for source, target in [
        ("delta_rule_pass_count", "delta_rule_pass_rate"),
        ("delta_selected_count", "delta_selected_rate"),
        ("delta_duplicate_count", "delta_duplicate_rate"),
        ("delta_copied_seed_count", "delta_copied_seed_rate"),
        ("delta_pubchem_found_count", "delta_pubchem_found_rate"),
    ]:
        values = work.get(source, pd.Series(0, index=work.index))
        work[target] = [
            round(_safe_rate(int(value), int(raw)), 6)
            for value, raw in zip(values.tolist(), delta_raw.tolist())
        ]
    return work.sort_values(["round_index", "target_strategy", "target_cluster"]).reset_index(drop=True)


def latest_incremental_metrics(metrics_history: List[pd.DataFrame]) -> pd.DataFrame:
    if not metrics_history:
        return pd.DataFrame()
    if len(metrics_history) == 1:
        return metrics_history[-1].copy()
    latest = metrics_history[-1].copy()
    previous = metrics_history[-2].copy()
    index_cols = ["target_strategy", "target_cluster"]
    count_cols = [
        "raw_count",
        "rule_pass_count",
        "pubchem_found_count",
        "selected_count",
        "duplicate_count",
        "copied_seed_count",
        "pubchem_not_found_count",
        "pubchem_pending_count",
        "local_fail_count",
    ]
    previous_map = previous.set_index(index_cols)
    for idx, row in latest.iterrows():
        key = (row["target_strategy"], row["target_cluster"])
        if key not in previous_map.index:
            continue
        for col in count_cols:
            if col in latest.columns and col in previous_map.columns:
                latest.at[idx, col] = max(int(row[col]) - int(previous_map.at[key, col]), 0)
    for idx, row in latest.iterrows():
        raw_count = int(row.get("raw_count", 0))
        latest.at[idx, "rule_pass_rate"] = round(_safe_rate(int(row.get("rule_pass_count", 0)), raw_count), 6)
        latest.at[idx, "selected_rate"] = round(_safe_rate(int(row.get("selected_count", 0)), raw_count), 6)
        latest.at[idx, "duplicate_rate"] = round(_safe_rate(int(row.get("duplicate_count", 0)), raw_count), 6)
        latest.at[idx, "copied_seed_rate"] = round(_safe_rate(int(row.get("copied_seed_count", 0)), raw_count), 6)
        latest.at[idx, "pubchem_found_rate"] = round(_safe_rate(int(row.get("pubchem_found_count", 0)), raw_count), 6)
    return latest


def build_adaptive_strategy_targets(
    shortages: Dict[str, int],
    metrics_df: pd.DataFrame,
    config: GenerationConfig,
    llm_yield_metrics: Dict[str, Dict[str, float]] | None = None,
) -> Dict[str, int]:
    raw_targets: Dict[str, int] = {}
    collapse_scores: Dict[str, float] = {}
    productive_rates: Dict[str, float] = {}
    llm_yield_metrics = llm_yield_metrics or {}
    for strategy, shortage in shortages.items():
        shortage = max(int(shortage), 0)
        subset = metrics_df[metrics_df["target_strategy"].astype(str) == strategy]
        raw_count = int(subset["raw_count"].sum()) if not subset.empty else 0
        selected_count = int(subset["selected_count"].sum()) if not subset.empty else 0
        pubchem_found_count = (
            int(subset["pubchem_found_count"].sum())
            if not subset.empty and "pubchem_found_count" in subset.columns
            else selected_count
        )
        duplicate_count = int(subset["duplicate_count"].sum()) if not subset.empty else 0
        copied_seed_count = int(subset["copied_seed_count"].sum()) if not subset.empty else 0
        selected_rate = _safe_rate(max(pubchem_found_count, selected_count), raw_count)
        collapse_rate = _safe_rate(duplicate_count + copied_seed_count, raw_count)
        if shortage <= 0:
            raw_targets[strategy] = 0
            collapse_scores[strategy] = collapse_rate
            productive_rates[strategy] = selected_rate
            continue
        if selected_rate >= 0.10:
            multiplier = 1.25
        elif selected_rate >= 0.05:
            multiplier = 1.6
        elif selected_rate >= 0.02:
            multiplier = 2.1
        else:
            multiplier = 1.2 if collapse_rate >= 0.85 else 2.4
        if collapse_rate >= 0.90 and selected_rate < 0.03:
            multiplier *= 0.45
        elif collapse_rate >= 0.80 and selected_rate < 0.05:
            multiplier *= 0.65
        elif collapse_rate >= 0.65:
            multiplier *= 0.9
        depth = str(config.strategy_templates.get(strategy, {}).get("generation_depth", ""))
        if depth == "frontier" and selected_rate >= 0.02:
            multiplier *= 1.15
        elif depth == "open" and selected_rate >= 0.015:
            multiplier *= 1.08
        target = max(min(shortage, 18), int(round(shortage * multiplier)))
        llm_yield = llm_yield_metrics.get(strategy, {})
        llm_accept_rate = float(llm_yield.get("accept_rate", 1.0))
        llm_batches = int(llm_yield.get("batches", 0))
        min_accept_rate = float(getattr(config, "llm_min_strategy_accept_rate", 0.03))
        low_yield_cap = max(0, int(getattr(config, "llm_low_yield_cap", 12)))
        if llm_batches >= 12 and llm_accept_rate < min_accept_rate:
            target = min(target, low_yield_cap)
        elif llm_batches >= 12 and llm_accept_rate < min_accept_rate * 1.5:
            target = min(target, max(low_yield_cap * 2, int(round(target * 0.45))))
        raw_targets[strategy] = target
        collapse_scores[strategy] = collapse_rate
        productive_rates[strategy] = selected_rate * max(0.25, min(llm_accept_rate / max(min_accept_rate, 1e-6), 1.5))

    adjusted = _rebalance_exploration_budget(raw_targets, shortages, collapse_scores, productive_rates, config, llm_yield_metrics)
    if getattr(config, "strategy_mode", "legacy_abc") == "cluster":
        adjusted = _apply_cluster_coverage_budget(adjusted, shortages, productive_rates, config, llm_yield_metrics)
    if str(getattr(config, "adaptive_budget_mode", "balanced")) == "economical":
        adjusted = _apply_economical_budget_mode(adjusted, shortages, productive_rates, config, llm_yield_metrics)
    return adjusted


def build_refill_strategy_shortages(
    selected_df: pd.DataFrame,
    config: GenerationConfig,
    metrics_history: List[pd.DataFrame] | None = None,
    llm_yield_metrics: Dict[str, Dict[str, float]] | None = None,
) -> Dict[str, int]:
    mode = str(getattr(config, "adaptive_quota_mode", "strategy"))
    if getattr(config, "strategy_mode", "legacy_abc") != "cluster":
        return _strategy_mode_shortages(selected_df, config)
    if mode == "dynamic":
        return build_dynamic_refill_targets(selected_df, config, metrics_history or [], llm_yield_metrics or {})
    if mode == "cluster":
        return _cluster_mode_shortages(selected_df, config)
    return _strategy_mode_shortages(selected_df, config)


def build_dynamic_refill_targets(
    selected_df: pd.DataFrame,
    config: GenerationConfig,
    metrics_history: List[pd.DataFrame],
    llm_yield_metrics: Dict[str, Dict[str, float]] | None = None,
) -> Dict[str, int]:
    strategies = list(config.strategy_templates)
    targets = {strategy: 0 for strategy in strategies}
    remaining_total = max(int(config.target_unique) - int(len(selected_df)), 0)
    if remaining_total <= 0 or not strategies:
        return targets

    cluster_weights = _seed_cluster_weights(config)
    cluster_shortage = _cluster_shortage(selected_df, config, cluster_weights)
    active_clusters = [cluster for cluster, shortage in cluster_shortage.items() if shortage > 0]
    if not active_clusters:
        active_clusters = sorted(cluster_weights)

    llm_yield_metrics = llm_yield_metrics or {}
    latest = latest_incremental_metrics(metrics_history) if metrics_history else pd.DataFrame()
    cumulative = metrics_history[-1].copy() if metrics_history else pd.DataFrame()
    coverage_strategies = [
        strategy
        for strategy in strategies
        if _strategy_cluster(strategy, config) in set(active_clusters)
    ]
    if not coverage_strategies:
        coverage_strategies = strategies

    probe = max(0, int(getattr(config, "dynamic_probe_per_strategy", 2)))
    coverage_fraction = max(0.0, min(float(getattr(config, "coverage_reserve_fraction", 0.20)), 0.60))
    productive_fraction = max(0.10, min(float(getattr(config, "dynamic_productive_budget_fraction", 0.70)), 0.95))
    productive_cluster_slack = max(0.0, min(float(getattr(config, "dynamic_productive_cluster_slack", 0.35)), 1.0))
    refill_budget_basis = _dynamic_refill_budget_basis(remaining_total, config)
    total_budget = _dynamic_total_budget(refill_budget_basis, len(coverage_strategies), config)
    coverage_budget = min(total_budget, int(round(total_budget * coverage_fraction)))
    productive_budget = max(total_budget - coverage_budget, int(round(total_budget * productive_fraction)))
    if coverage_budget + productive_budget > total_budget:
        productive_budget = total_budget - coverage_budget

    states = {
        strategy: _strategy_dynamic_state(strategy, latest, cumulative, metrics_history, llm_yield_metrics, config)
        for strategy in strategies
    }
    _apply_depth_throttle(states, config)
    paused = {strategy for strategy, state in states.items() if bool(state["paused"])}
    probe_candidates = [strategy for strategy in coverage_strategies if strategy not in paused]
    if not probe_candidates:
        probe_candidates = coverage_strategies

    for strategy in _rank_for_coverage(probe_candidates, cluster_shortage, states, config):
        if coverage_budget <= 0 or probe <= 0:
            break
        amount = min(probe, coverage_budget)
        targets[strategy] += amount
        coverage_budget -= amount

    productive_clusters = set(active_clusters)
    if productive_cluster_slack > 0:
        productive_clusters.update(
            _top_productive_clusters(
                states,
                config,
                max(1, int(round(len(active_clusters) * productive_cluster_slack))),
            )
        )
    productive_candidates = [
        strategy
        for strategy in strategies
        if _strategy_cluster(strategy, config) in productive_clusters
        and strategy not in paused
        and states[strategy]["score"] > 0.0
    ]
    if not productive_candidates:
        productive_candidates = [strategy for strategy in coverage_strategies if strategy not in paused] or coverage_strategies

    weights = {strategy: max(float(states[strategy]["score"]), 0.01) for strategy in productive_candidates}
    allocated = _allocate_weighted_budget(productive_budget + coverage_budget, weights)
    for strategy, amount in allocated.items():
        targets[strategy] += amount

    targets = _cap_throttled_depth_budget(targets, states, config)
    max_cluster_fraction = max(0.05, min(float(getattr(config, "dynamic_max_cluster_fraction", 0.30)), 1.0))
    targets = _cap_cluster_budget(targets, total_budget, max_cluster_fraction, states, config)
    if sum(targets.values()) <= 0:
        best = max(coverage_strategies, key=lambda strategy: states[strategy]["score"])
        targets[best] = min(total_budget, max(1, probe))
    return {strategy: max(int(value), 0) for strategy, value in targets.items()}


def _apply_depth_throttle(
    states: Dict[str, Dict[str, float | bool]],
    config: GenerationConfig,
) -> None:
    if not bool(getattr(config, "dynamic_depth_throttle", True)):
        for state in states.values():
            state["depth_multiplier"] = 1.0
        return

    depth_states = _depth_dynamic_state(states, config)
    for strategy, state in states.items():
        depth = _strategy_depth(strategy, config)
        multiplier = _depth_multiplier(depth, state, depth_states, config)
        state["depth_multiplier"] = multiplier
        state["score"] = float(state.get("score", 0.0)) * multiplier


def _depth_dynamic_state(
    states: Dict[str, Dict[str, float | bool]],
    config: GenerationConfig,
) -> Dict[str, Dict[str, float]]:
    totals: Dict[str, Dict[str, float]] = defaultdict(
        lambda: {"raw": 0.0, "selected_or_found": 0.0, "collapse_mass": 0.0, "score": 0.0, "count": 0.0}
    )
    for strategy, state in states.items():
        depth = _strategy_depth(strategy, config)
        raw = float(state.get("cumulative_raw", 0.0))
        rate = float(state.get("cumulative_rate", 0.0))
        collapse = float(state.get("collapse_rate", 0.0))
        totals[depth]["raw"] += raw
        totals[depth]["selected_or_found"] += raw * rate
        totals[depth]["collapse_mass"] += raw * collapse
        totals[depth]["score"] += float(state.get("score", 0.0))
        totals[depth]["count"] += 1.0

    depth_state: Dict[str, Dict[str, float]] = {}
    for depth, values in totals.items():
        raw = float(values["raw"])
        count = max(float(values["count"]), 1.0)
        depth_state[depth] = {
            "rate": _safe_rate(int(round(values["selected_or_found"])), int(round(raw))),
            "collapse": _safe_rate(int(round(values["collapse_mass"])), int(round(raw))),
            "mean_score": float(values["score"]) / count,
        }
    return depth_state


def _depth_multiplier(
    depth: str,
    state: Dict[str, float | bool],
    depth_states: Dict[str, Dict[str, float]],
    config: GenerationConfig,
) -> float:
    if depth == "local":
        return _local_depth_multiplier(state, depth_states.get("local", {}), config)
    if depth == "open":
        return _open_depth_multiplier(state, depth_states, config)
    if depth == "frontier":
        return _frontier_depth_multiplier(state)
    if depth == "boundary":
        return 1.03
    return 1.0


def _local_depth_multiplier(
    state: Dict[str, float | bool],
    local_state: Dict[str, float],
    config: GenerationConfig,
) -> float:
    minimum = max(0.05, min(float(getattr(config, "dynamic_local_throttle_min_multiplier", 0.25)), 1.0))
    yield_threshold = max(0.0, float(getattr(config, "dynamic_local_throttle_yield_threshold", 0.08)))
    collapse_threshold = max(0.0, min(float(getattr(config, "dynamic_local_throttle_collapse_threshold", 0.70)), 1.0))

    cumulative_rate = float(state.get("cumulative_rate", 0.0))
    recent_rate = float(state.get("recent_rate", 0.0))
    llm_accept = float(state.get("llm_accept", 1.0))
    collapse_rate = float(state.get("collapse_rate", 0.0))
    depth_rate = float(local_state.get("rate", cumulative_rate))
    depth_collapse = float(local_state.get("collapse", collapse_rate))

    multiplier = 1.0
    if cumulative_rate < yield_threshold:
        multiplier *= 0.65
    if recent_rate < max(yield_threshold * 0.6, 0.01):
        multiplier *= 0.75
    if collapse_rate >= collapse_threshold or depth_collapse >= collapse_threshold:
        multiplier *= 0.55
    if llm_accept < max(float(getattr(config, "llm_min_strategy_accept_rate", 0.03)) * 2.0, 0.08):
        multiplier *= 0.75
    if depth_rate >= yield_threshold * 1.5 and collapse_rate < collapse_threshold:
        multiplier = max(multiplier, 0.85)
    return max(minimum, min(multiplier, 1.0))


def _open_depth_multiplier(
    state: Dict[str, float | bool],
    depth_states: Dict[str, Dict[str, float]],
    config: GenerationConfig,
) -> float:
    growth = max(0.5, min(float(getattr(config, "dynamic_open_growth_multiplier", 1.25)), 2.0))
    open_rate = float(state.get("cumulative_rate", 0.0))
    open_accept = float(state.get("llm_accept", 1.0))
    local_rate = float(depth_states.get("local", {}).get("rate", 0.0))
    if open_rate >= max(local_rate, 0.05) and open_accept >= 0.05:
        return growth
    if open_rate <= 0.01 and open_accept < 0.03:
        return 0.75
    if open_accept >= 0.10:
        return max(1.0, min(growth * 0.9, 1.5))
    return 1.0


def _frontier_depth_multiplier(state: Dict[str, float | bool]) -> float:
    cumulative_rate = float(state.get("cumulative_rate", 0.0))
    llm_accept = float(state.get("llm_accept", 1.0))
    collapse_rate = float(state.get("collapse_rate", 0.0))
    if cumulative_rate >= 0.05 and llm_accept >= 0.08 and collapse_rate < 0.65:
        return 1.12
    if cumulative_rate <= 0.01 and llm_accept < 0.04:
        return 0.85
    return 1.02


def _cap_throttled_depth_budget(
    targets: Dict[str, int],
    states: Dict[str, Dict[str, float | bool]],
    config: GenerationConfig,
) -> Dict[str, int]:
    if not bool(getattr(config, "dynamic_depth_throttle", True)):
        return targets
    adjusted = dict(targets)
    freed = 0
    for strategy, value in list(adjusted.items()):
        if int(value) <= 0:
            continue
        depth = _strategy_depth(strategy, config)
        if depth != "local":
            continue
        multiplier = float(states.get(strategy, {}).get("depth_multiplier", 1.0))
        if multiplier >= 0.99:
            continue
        probe = max(0, int(getattr(config, "dynamic_probe_per_strategy", 2)))
        capped = max(probe, int(round(int(value) * multiplier)))
        capped = min(int(value), capped)
        freed += int(value) - capped
        adjusted[strategy] = capped
    if freed <= 0:
        return adjusted

    candidates = [
        strategy
        for strategy in adjusted
        if _strategy_depth(strategy, config) in {"boundary", "frontier", "open"}
        and not bool(states.get(strategy, {}).get("paused", False))
        and float(states.get(strategy, {}).get("score", 0.0)) > 0.0
    ]
    if not candidates:
        return adjusted
    refill = _allocate_weighted_budget(
        freed,
        {strategy: max(float(states[strategy].get("score", 0.01)), 0.01) for strategy in candidates},
    )
    for strategy, amount in refill.items():
        adjusted[strategy] = int(adjusted.get(strategy, 0)) + int(amount)
    return adjusted


def _strategy_mode_shortages(selected_df: pd.DataFrame, config: GenerationConfig) -> Dict[str, int]:
    return {
        strategy: max(int(quota) - int((selected_df["target_strategy"] == strategy).sum()), 0)
        for strategy, quota in config.strategy_targets.items()
    }


def _cluster_mode_shortages(selected_df: pd.DataFrame, config: GenerationConfig) -> Dict[str, int]:
    cluster_weights = _seed_cluster_weights(config)
    cluster_shortage = _cluster_shortage(selected_df, config, cluster_weights)
    shortages = {strategy: 0 for strategy in config.strategy_targets}
    for cluster, shortage in cluster_shortage.items():
        if shortage <= 0:
            continue
        strategies = [
            strategy
            for strategy in config.strategy_templates
            if _strategy_cluster(strategy, config) == int(cluster)
        ]
        if not strategies:
            continue
        weights = {
            strategy: DEPTH_GENERATION_WEIGHTS.get(_strategy_depth(strategy, config), 0.33)
            for strategy in strategies
        }
        allocation = _allocate_weighted_budget(int(shortage), weights)
        for strategy, amount in allocation.items():
            shortages[strategy] = shortages.get(strategy, 0) + int(amount)
    return shortages


def _seed_cluster_weights(config: GenerationConfig) -> Dict[int, float]:
    seed_df = load_seed_dataset_with_smiles_clusters(config)
    cluster_col = "smiles_transformer_cluster_label"
    target_clusters = sorted(
        int(cluster)
        for cluster in seed_df[cluster_col].dropna().astype(int).unique().tolist()
        if int(cluster) != -1
    )
    return {
        cluster: float(len(seed_df[seed_df[cluster_col].astype(int) == int(cluster)]))
        for cluster in target_clusters
    }


def _cluster_shortage(
    selected_df: pd.DataFrame,
    config: GenerationConfig,
    cluster_weights: Dict[int, float],
) -> Dict[int, int]:
    cluster_quotas = _allocate_integer_budget(int(config.target_unique), cluster_weights)
    selected_counts = {
        cluster: int((selected_df["target_cluster"].astype(int) == int(cluster)).sum()) if not selected_df.empty else 0
        for cluster in cluster_weights
    }
    return {
        cluster: max(int(cluster_quotas.get(cluster, 0)) - int(selected_counts.get(cluster, 0)), 0)
        for cluster in cluster_weights
    }


def _dynamic_refill_budget_basis(remaining_total: int, config: GenerationConfig) -> int:
    mode = str(getattr(config, "refill_budget_mode", "remaining"))
    multiplier = max(0.0, float(getattr(config, "refill_budget_multiplier", 1.0)))
    explicit_min = max(0, int(getattr(config, "refill_min_budget", 0)))
    if mode == "remaining":
        budget = remaining_total
    elif mode == "fixed":
        budget = max(remaining_total, explicit_min)
    elif mode == "stage_target":
        stage_budget = int(round(max(0, int(config.target_unique)) * multiplier))
        budget = max(remaining_total, stage_budget, explicit_min)
    else:
        budget = remaining_total
    return max(int(budget), int(remaining_total))


def _dynamic_total_budget(budget_basis: int, active_strategy_count: int, config: GenerationConfig) -> int:
    probe_floor = max(1, int(getattr(config, "dynamic_probe_per_strategy", 2))) * max(1, active_strategy_count)
    prompt_grain = max(1, int(getattr(config, "max_candidates_per_prompt", 12)))
    basis = max(1, int(budget_basis))
    return max(prompt_grain, min(max(basis, probe_floor), max(basis * 2, prompt_grain)))


def _strategy_dynamic_state(
    strategy: str,
    latest: pd.DataFrame,
    cumulative: pd.DataFrame,
    metrics_history: List[pd.DataFrame],
    llm_yield_metrics: Dict[str, Dict[str, float]],
    config: GenerationConfig,
) -> Dict[str, float | bool]:
    recent = latest[latest["target_strategy"].astype(str) == strategy] if not latest.empty else pd.DataFrame()
    all_rows = cumulative[cumulative["target_strategy"].astype(str) == strategy] if not cumulative.empty else pd.DataFrame()
    recent_raw = int(recent.get("raw_count", pd.Series(dtype=int)).sum()) if not recent.empty else 0
    recent_selected = int(recent.get("selected_count", pd.Series(dtype=int)).sum()) if not recent.empty else 0
    recent_found = int(recent.get("pubchem_found_count", pd.Series(dtype=int)).sum()) if not recent.empty else 0
    cumulative_raw = int(all_rows.get("raw_count", pd.Series(dtype=int)).sum()) if not all_rows.empty else 0
    cumulative_selected = int(all_rows.get("selected_count", pd.Series(dtype=int)).sum()) if not all_rows.empty else 0
    cumulative_found = int(all_rows.get("pubchem_found_count", pd.Series(dtype=int)).sum()) if not all_rows.empty else 0
    duplicate = int(all_rows.get("duplicate_count", pd.Series(dtype=int)).sum()) if not all_rows.empty else 0
    copied = int(all_rows.get("copied_seed_count", pd.Series(dtype=int)).sum()) if not all_rows.empty else 0

    llm = llm_yield_metrics.get(strategy, {})
    llm_accept = float(llm.get("accept_rate", 1.0))
    llm_batches = int(float(llm.get("batches", 0)))
    recent_rate = _safe_rate(max(recent_selected, recent_found), recent_raw)
    cumulative_rate = _safe_rate(max(cumulative_selected, cumulative_found), cumulative_raw)
    collapse_rate = _safe_rate(duplicate + copied, cumulative_raw)
    depth = _strategy_depth(strategy, config)
    depth_weight = DEPTH_PRODUCTIVITY_WEIGHT.get(depth, 1.0)
    base_rate = (0.65 * recent_rate) + (0.35 * cumulative_rate)
    if cumulative_raw <= 0:
        base_rate = 0.03
    score = max(base_rate, 0.005) * max(llm_accept, 0.05) * depth_weight * max(0.2, 1.0 - collapse_rate)

    patience = max(1, int(getattr(config, "dynamic_pause_patience", 3)))
    min_raw = max(1, int(getattr(config, "dynamic_pause_min_raw", 8)))
    min_accept = float(getattr(config, "strategy_pause_min_accept_rate", 0.03))
    zero_streak = _zero_yield_streak(strategy, metrics_history, min_raw)
    zero_recent = zero_streak >= patience
    weak_llm = llm_batches >= patience * 2 and llm_accept < min_accept
    paused = bool(zero_recent and (weak_llm or collapse_rate >= 0.80 or cumulative_rate < 0.005))
    if depth == "open":
        paused = False
        if llm_accept >= 0.08:
            score *= 1.12
    return {
        "recent_raw": float(recent_raw),
        "recent_selected": float(recent_selected),
        "recent_found": float(recent_found),
        "recent_rate": recent_rate,
        "cumulative_raw": float(cumulative_raw),
        "cumulative_rate": cumulative_rate,
        "collapse_rate": collapse_rate,
        "llm_accept": llm_accept,
        "score": score,
        "zero_yield_streak": float(zero_streak),
        "paused": paused,
    }


def _zero_yield_streak(strategy: str, metrics_history: List[pd.DataFrame], min_raw: int) -> int:
    if not metrics_history:
        return 0
    full = add_adaptive_delta_metrics(pd.concat(metrics_history, ignore_index=True))
    subset = full[full["target_strategy"].astype(str) == strategy].sort_values("round_index", ascending=False)
    streak = 0
    for row in subset.to_dict(orient="records"):
        raw = int(row.get("delta_raw_count", row.get("raw_count", 0)) or 0)
        selected = int(row.get("delta_selected_count", row.get("selected_count", 0)) or 0)
        found = int(row.get("delta_pubchem_found_count", row.get("pubchem_found_count", 0)) or 0)
        if raw >= int(min_raw) and selected <= 0 and found <= 0:
            streak += 1
        else:
            break
    return streak


def _rank_for_coverage(
    strategies: List[str],
    cluster_shortage: Dict[int, int],
    states: Dict[str, Dict[str, float | bool]],
    config: GenerationConfig,
) -> List[str]:
    return sorted(
        strategies,
        key=lambda strategy: (
            cluster_shortage.get(_strategy_cluster(strategy, config), 0),
            DEPTH_GENERATION_WEIGHTS.get(_strategy_depth(strategy, config), 0.33),
            float(states[strategy]["score"]),
        ),
        reverse=True,
    )


def _top_productive_clusters(
    states: Dict[str, Dict[str, float | bool]],
    config: GenerationConfig,
    limit: int,
) -> List[int]:
    by_cluster: Dict[int, float] = defaultdict(float)
    for strategy, state in states.items():
        if bool(state.get("paused", False)):
            continue
        cluster = _strategy_cluster(strategy, config)
        by_cluster[cluster] = max(by_cluster[cluster], float(state.get("score", 0.0)))
    ranked = sorted(by_cluster.items(), key=lambda item: (-item[1], item[0]))
    return [cluster for cluster, score in ranked[: max(0, int(limit))] if score > 0.0]


def _allocate_weighted_budget(total: int, weights: Dict[str | int, float]) -> Dict[str | int, int]:
    keys = list(weights)
    if total <= 0 or not keys:
        return {key: 0 for key in keys}
    cleaned = {key: max(float(weights[key]), 0.0) for key in keys}
    weight_sum = sum(cleaned.values())
    if weight_sum <= 0:
        cleaned = {key: 1.0 for key in keys}
        weight_sum = float(len(keys))
    exact = {key: int(total) * cleaned[key] / weight_sum for key in keys}
    floors = {key: int(exact[key]) for key in keys}
    leftover = int(total) - sum(floors.values())
    ranked = sorted(((exact[key] - floors[key], key) for key in keys), key=lambda item: (-item[0], str(item[1])))
    for _, key in ranked[:leftover]:
        floors[key] += 1
    return floors


def _allocate_integer_budget(total: int, weights: Dict[int, float]) -> Dict[int, int]:
    return {int(key): int(value) for key, value in _allocate_weighted_budget(total, weights).items()}


def _cap_cluster_budget(
    targets: Dict[str, int],
    total_budget: int,
    max_cluster_fraction: float,
    states: Dict[str, Dict[str, float | bool]],
    config: GenerationConfig,
) -> Dict[str, int]:
    cap = max(1, int(round(int(total_budget) * float(max_cluster_fraction))))
    by_cluster: Dict[int, List[str]] = defaultdict(list)
    for strategy, value in targets.items():
        if int(value) > 0:
            by_cluster[_strategy_cluster(strategy, config)].append(strategy)
    adjusted = dict(targets)
    freed = 0
    for _cluster, strategies in by_cluster.items():
        total = sum(int(adjusted[strategy]) for strategy in strategies)
        if total <= cap:
            continue
        keep = _allocate_weighted_budget(
            cap,
            {strategy: max(float(states.get(strategy, {}).get("score", 0.01)), 0.01) for strategy in strategies},
        )
        for strategy in strategies:
            previous = int(adjusted[strategy])
            adjusted[strategy] = int(keep.get(strategy, 0))
            freed += max(previous - adjusted[strategy], 0)
    if freed <= 0:
        return adjusted
    cluster_totals = defaultdict(int)
    for strategy, value in adjusted.items():
        cluster_totals[_strategy_cluster(strategy, config)] += int(value)
    candidates = []
    for strategy in targets:
        if strategy not in states or bool(states[strategy].get("paused", False)):
            continue
        cluster = _strategy_cluster(strategy, config)
        if cluster_totals[cluster] < cap:
            candidates.append(strategy)
    if not candidates:
        return adjusted
    room_weights = {
        strategy: max(float(states[strategy].get("score", 0.01)), 0.01)
        for strategy in candidates
    }
    refill = _allocate_weighted_budget(freed, room_weights)
    for strategy, amount in refill.items():
        cluster = _strategy_cluster(strategy, config)
        room = max(cap - cluster_totals[cluster], 0)
        add = min(int(amount), room)
        adjusted[strategy] = int(adjusted.get(strategy, 0)) + add
        cluster_totals[cluster] += add
    return adjusted


def _apply_cluster_coverage_budget(
    targets: Dict[str, int],
    shortages: Dict[str, int],
    productive_rates: Dict[str, float],
    config: GenerationConfig,
    llm_yield_metrics: Dict[str, Dict[str, float]],
) -> Dict[str, int]:
    total_budget = sum(max(int(value), 0) for value in targets.values())
    if total_budget <= 0:
        return targets

    active_shortages = {
        strategy: max(int(value), 0)
        for strategy, value in shortages.items()
        if max(int(value), 0) > 0 and strategy in config.strategy_templates
    }
    if not active_shortages:
        return targets

    min_accept_rate = float(getattr(config, "llm_min_strategy_accept_rate", 0.03))
    min_floor = max(4, min(10, int(getattr(config, "llm_low_yield_cap", 12))))
    cluster_map: Dict[int, List[str]] = defaultdict(list)
    for strategy in active_shortages:
        cluster_map[_strategy_cluster(strategy, config)].append(strategy)

    adjusted = {strategy: 0 for strategy in targets}
    for cluster, strategies in cluster_map.items():
        del cluster
        for depth in CLUSTER_DEPTHS:
            depth_strategies = [strategy for strategy in strategies if _strategy_depth(strategy, config) == depth]
            if not depth_strategies:
                continue
            strategy = max(
                depth_strategies,
                key=lambda item: (
                    productive_rates.get(item, 0.0),
                    active_shortages.get(item, 0),
                ),
            )
            llm_accept = float(llm_yield_metrics.get(strategy, {}).get("accept_rate", 1.0))
            floor = min(active_shortages[strategy], min_floor)
            if llm_accept < min_accept_rate * 0.5:
                floor = max(2, floor // 2)
            adjusted[strategy] = max(adjusted.get(strategy, 0), floor)

    spent = sum(adjusted.values())
    if spent > total_budget:
        scale = total_budget / float(spent)
        return {
            strategy: max(0, int(round(value * scale)))
            for strategy, value in adjusted.items()
        }

    remaining = total_budget - spent
    if remaining <= 0:
        return adjusted

    weights: Dict[str, float] = {}
    for strategy, shortage in active_shortages.items():
        depth = _strategy_depth(strategy, config)
        depth_weight = DEPTH_PRODUCTIVITY_WEIGHT.get(depth, 1.0)
        llm_accept = float(llm_yield_metrics.get(strategy, {}).get("accept_rate", 1.0))
        rate = max(productive_rates.get(strategy, 0.0), 0.015) * max(llm_accept, 0.05)
        shortage_weight = 1.0 + min(shortage / 120.0, 1.5)
        weights[strategy] = rate * depth_weight * shortage_weight

    weight_sum = sum(weights.values()) or float(len(weights))
    for strategy, weight in weights.items():
        extra = int(round(remaining * weight / weight_sum))
        adjusted[strategy] = min(active_shortages[strategy], adjusted.get(strategy, 0) + extra)

    unused = total_budget - sum(adjusted.values())
    if unused > 0:
        for strategy in sorted(
            active_shortages,
            key=lambda item: (active_shortages[item] - adjusted.get(item, 0), weights.get(item, 0.0)),
            reverse=True,
        ):
            if unused <= 0:
                break
            room = active_shortages[strategy] - adjusted.get(strategy, 0)
            if room <= 0:
                continue
            add = min(room, unused)
            adjusted[strategy] = adjusted.get(strategy, 0) + add
            unused -= add

    return {strategy: max(int(value), 0) for strategy, value in adjusted.items()}


def _rebalance_exploration_budget(
    raw_targets: Dict[str, int],
    shortages: Dict[str, int],
    collapse_scores: Dict[str, float],
    productive_rates: Dict[str, float],
    config: GenerationConfig,
    llm_yield_metrics: Dict[str, Dict[str, float]] | None = None,
) -> Dict[str, int]:
    llm_yield_metrics = llm_yield_metrics or {}
    total = sum(max(int(value), 0) for value in raw_targets.values())
    if total <= 0:
        return raw_targets

    adjusted = dict(raw_targets)
    for strategy in list(adjusted):
        if collapse_scores.get(strategy, 0.0) >= 0.90 and productive_rates.get(strategy, 0.0) < 0.03:
            adjusted[strategy] = max(min(int(shortages.get(strategy, 0)), 12), int(round(adjusted[strategy] * 0.35)))
        elif collapse_scores.get(strategy, 0.0) >= 0.85 and productive_rates.get(strategy, 0.0) < 0.05:
            adjusted[strategy] = max(min(int(shortages.get(strategy, 0)), 18), int(round(adjusted[strategy] * 0.55)))

    freed = total - sum(max(int(value), 0) for value in adjusted.values())
    exploration_fraction = max(0.0, min(float(getattr(config, "adaptive_exploration_fraction", 0.18)), 0.35))
    exploration_budget = int(round(total * exploration_fraction))
    movable_budget = max(freed, exploration_budget)
    if movable_budget <= 0:
        return adjusted

    if getattr(config, "strategy_mode", "legacy_abc") == "cluster":
        candidate_strategies = [
            strategy
            for strategy, spec in config.strategy_templates.items()
            if spec.get("generation_depth") in {"boundary", "frontier", "open"}
            and int(shortages.get(strategy, 0)) > 0
            and productive_rates.get(strategy, 0.0) >= 0.015
            and collapse_scores.get(strategy, 0.0) < 0.92
            and float(llm_yield_metrics.get(strategy, {}).get("accept_rate", 1.0))
            >= float(getattr(config, "llm_min_strategy_accept_rate", 0.03))
        ]
    else:
        candidate_strategies = [
            strategy
            for strategy in ["B", "C"]
            if int(shortages.get(strategy, 0)) > 0 or productive_rates.get(strategy, 0.0) >= 0.06
        ]
    if not candidate_strategies:
        return adjusted

    weights = {
        strategy: max(productive_rates.get(strategy, 0.0), 0.02)
        * (
            1.30
            if config.strategy_templates.get(strategy, {}).get("generation_depth") == "frontier"
            else 1.35
            if config.strategy_templates.get(strategy, {}).get("generation_depth") == "open"
            else 1.0
        )
        for strategy in candidate_strategies
    }
    weight_sum = sum(weights.values()) or float(len(candidate_strategies))
    for strategy in candidate_strategies:
        extra = int(round(movable_budget * weights[strategy] / weight_sum))
        adjusted[strategy] = max(int(adjusted.get(strategy, 0)), int(shortages.get(strategy, 0))) + extra

    return {strategy: max(int(value), 0) for strategy, value in adjusted.items()}


def build_llm_yield_metrics(config: GenerationConfig) -> Dict[str, Dict[str, float]]:
    success_path = config.output_dir / "checkpoints" / "llm_success_batches.jsonl"
    rows = read_jsonl(success_path)
    refill_rows: List[Dict[str, Any]] = []
    max_refill = 0
    for row in rows:
        batch_id = str(row.get("batch_id", ""))
        match = re.match(r"refill(\d+)_", batch_id)
        if not match:
            continue
        refill_idx = int(match.group(1))
        row = dict(row)
        row["_refill_idx"] = refill_idx
        max_refill = max(max_refill, refill_idx)
        refill_rows.append(row)
    if not refill_rows:
        return {}

    window = max(1, int(getattr(config, "llm_yield_window_refills", 3)))
    min_refill = max_refill - window + 1
    totals: Dict[str, Dict[str, float]] = defaultdict(lambda: {"batches": 0.0, "parsed": 0.0, "accepted": 0.0})
    for row in refill_rows:
        if int(row.get("_refill_idx", 0)) < min_refill:
            continue
        strategy = str(row.get("strategy") or "")
        if not strategy:
            continue
        totals[strategy]["batches"] += 1.0
        totals[strategy]["parsed"] += float(row.get("parsed_count") or 0)
        totals[strategy]["accepted"] += float(row.get("accepted_count") or 0)

    metrics: Dict[str, Dict[str, float]] = {}
    for strategy, values in totals.items():
        parsed = float(values.get("parsed", 0.0))
        accepted = float(values.get("accepted", 0.0))
        metrics[strategy] = {
            "batches": float(values.get("batches", 0.0)),
            "parsed": parsed,
            "accepted": accepted,
            "accept_rate": round(_safe_rate(int(accepted), int(parsed)), 6),
        }
    return metrics


def _strategy_cluster(strategy: str, config: GenerationConfig) -> int:
    values = config.strategy_templates.get(strategy, {}).get("target_clusters", [-1])
    try:
        return int(list(values)[0])
    except Exception:
        return -1


def _strategy_depth(strategy: str, config: GenerationConfig) -> str:
    return str(config.strategy_templates.get(strategy, {}).get("generation_depth", ""))


def _apply_economical_budget_mode(
    targets: Dict[str, int],
    shortages: Dict[str, int],
    productive_rates: Dict[str, float],
    config: GenerationConfig,
    llm_yield_metrics: Dict[str, Dict[str, float]],
) -> Dict[str, int]:
    active = {strategy: int(value) for strategy, value in targets.items() if int(value) > 0 and int(shortages.get(strategy, 0)) > 0}
    if not active:
        return targets

    max_active = int(getattr(config, "max_active_strategies_per_refill", 0))
    cluster_count = len({_strategy_cluster(strategy, config) for strategy in active})
    min_cluster_depth_slots = cluster_count * 2 if getattr(config, "strategy_mode", "legacy_abc") == "cluster" else 0
    if max_active > 0 and min_cluster_depth_slots > 0:
        max_active = max(max_active, min_cluster_depth_slots)

    if max_active <= 0 or max_active >= len(active):
        return targets

    pause_min = float(getattr(config, "strategy_pause_min_accept_rate", 0.03))
    pause_patience = max(1, int(getattr(config, "strategy_pause_patience", 2)))
    coverage_fraction = max(0.0, min(float(getattr(config, "coverage_reserve_fraction", 0.20)), 0.50))
    exploration_fraction = max(0.0, min(float(getattr(config, "exploration_reserve_fraction", 0.10)), 0.40))

    scored: List[tuple[float, str]] = []
    paused: set[str] = set()
    for strategy in active:
        llm = llm_yield_metrics.get(strategy, {})
        accept_rate = float(llm.get("accept_rate", 1.0))
        batches = int(llm.get("batches", 0))
        if batches >= pause_patience * 6 and accept_rate < pause_min:
            paused.add(strategy)
            continue
        shortage = max(int(shortages.get(strategy, 0)), 0)
        shortage_weight = 1.0 + min(shortage / 100.0, 2.0)
        depth = _strategy_depth(strategy, config)
        novelty_weight = 1.22 if depth == "open" else 1.20 if depth == "frontier" else 1.08 if depth == "boundary" else 1.0
        cluster = _strategy_cluster(strategy, config)
        coverage_weight = 1.0
        expected_rate = max(productive_rates.get(strategy, 0.0), 0.005) * max(accept_rate, 0.01)
        score = expected_rate * shortage_weight * novelty_weight * coverage_weight
        scored.append((score, strategy))

    scored.sort(reverse=True)
    selected: set[str] = {strategy for _, strategy in scored[: max_active]}

    coverage_slots = max(1, int(round(max_active * coverage_fraction)))
    by_cluster: Dict[int, List[tuple[float, str]]] = defaultdict(list)
    for score, strategy in scored:
        by_cluster[_strategy_cluster(strategy, config)].append((score, strategy))
    for cluster in sorted(by_cluster):
        selected.update(strategy for _, strategy in sorted(by_cluster[cluster], reverse=True)[:1])
        if len(selected) >= max_active:
            break
    if len(selected) < max_active:
        coverage_candidates = sorted(scored, reverse=True)
        selected.update(strategy for _, strategy in coverage_candidates[:coverage_slots])

    exploration_slots = max(1, int(round(max_active * exploration_fraction)))
    exploration_candidates = sorted(
        (item for item in scored if _strategy_depth(item[1], config) in {"frontier", "boundary", "open"}),
        reverse=True,
    )
    selected.update(strategy for _, strategy in exploration_candidates[:exploration_slots])

    if len(selected) > max_active:
        selected_scores = {strategy: score for score, strategy in scored}
        selected = {
            strategy
            for strategy in sorted(selected, key=lambda item: selected_scores.get(item, 0.0), reverse=True)[:max_active]
        }

    adjusted = dict(targets)
    for strategy in active:
        if strategy in paused or strategy not in selected:
            adjusted[strategy] = 0
    return adjusted


def _top_smiles(df: pd.DataFrame, limit: int) -> List[str]:
    if df.empty or "smiles_canonical" not in df.columns:
        return []
    values: List[str] = []
    for value in df["smiles_canonical"].dropna().astype(str).tolist():
        if value and value not in values:
            values.append(value)
        if len(values) >= limit:
            break
    return values


def _target_cluster_hit_mask(df: pd.DataFrame) -> pd.Series:
    if df.empty:
        return pd.Series(dtype=bool)
    if "target_cluster" not in df.columns or "smiles_transformer_cluster" not in df.columns:
        return pd.Series([True] * len(df), index=df.index)
    target = pd.to_numeric(df["target_cluster"], errors="coerce")
    mapped = pd.to_numeric(df["smiles_transformer_cluster"], errors="coerce")
    return target == mapped


def _recent_top_smiles(df: pd.DataFrame, limit: int) -> List[str]:
    if df.empty or "smiles_canonical" not in df.columns:
        return []
    work = df
    if "llm_round_index" in work.columns:
        work = work.copy()
        work["_round_sort"] = pd.to_numeric(work["llm_round_index"], errors="coerce").fillna(-1)
        work = work.sort_values("_round_sort", ascending=False)
    values: List[str] = []
    for value in work["smiles_canonical"].dropna().astype(str).tolist():
        if value and value not in values:
            values.append(value)
        if len(values) >= limit:
            break
    return values


def _choose_prompt_mode(strategy: str, metrics_df: pd.DataFrame) -> str:
    subset = metrics_df[metrics_df["target_strategy"].astype(str) == strategy]
    raw_count = int(subset["raw_count"].sum()) if not subset.empty else 0
    selected_count = int(subset["selected_count"].sum()) if not subset.empty else 0
    duplicate_count = int(subset["duplicate_count"].sum()) if not subset.empty else 0
    copied_seed_count = int(subset["copied_seed_count"].sum()) if not subset.empty else 0
    selected_rate = _safe_rate(selected_count, raw_count)
    collapse_rate = _safe_rate(duplicate_count + copied_seed_count, raw_count)
    if "_open" in strategy:
        return "open_space_probe"
    if "_frontier" in strategy:
        return "blank_region_probe"
    if "_boundary" in strategy:
        return "boundary_bridge" if collapse_rate < 0.85 else "blank_region_probe"
    if "_local" in strategy:
        return "known_analog" if collapse_rate < 0.80 else "boundary_bridge"
    if strategy == "A" and collapse_rate < 0.45:
        return "known_analog"
    if strategy == "C" or selected_rate < 0.03 or collapse_rate >= 0.65:
        return "blank_region_probe"
    return "boundary_bridge"


def build_prompt_feedback(
    strategy: str,
    metrics_df: pd.DataFrame,
    filtered_df: pd.DataFrame,
    selected_df: pd.DataFrame,
    limit: int = 24,
) -> Dict[str, Any]:
    selected_subset = selected_df[selected_df["target_strategy"].astype(str) == strategy] if not selected_df.empty else selected_df
    if "_local" in strategy and not selected_subset.empty:
        selected_subset = selected_subset[_target_cluster_hit_mask(selected_subset)]
    elif "_open" in strategy and not selected_subset.empty:
        rank = pd.to_numeric(
            selected_subset.get("target_cluster_rank_in_smiles_space", pd.Series(dtype=float)),
            errors="coerce",
        )
        sim = pd.to_numeric(
            selected_subset.get("smiles_transformer_similarity", pd.Series(dtype=float)),
            errors="coerce",
        )
        open_mask = rank.between(2, 6, inclusive="both") | sim.between(0.88, 0.975, inclusive="both")
        selected_subset = selected_subset[open_mask]
    failed_subset = filtered_df[filtered_df["target_strategy"].astype(str) == strategy] if not filtered_df.empty else filtered_df
    reason_col = failed_subset.get("rule_fail_reason", pd.Series(dtype=str)).fillna("").astype(str)
    blacklist = failed_subset[
        reason_col.str.contains("duplicate_candidate", regex=False)
        | reason_col.str.contains("copied_seed", regex=False)
        | reason_col.str.contains("pubchem_not_found", regex=False)
    ]
    global_seen = pd.concat(
        [
            filtered_df[["smiles_canonical"]] if "smiles_canonical" in filtered_df.columns else pd.DataFrame(),
            selected_df[["smiles_canonical"]] if "smiles_canonical" in selected_df.columns else pd.DataFrame(),
        ],
        ignore_index=True,
    )
    metric_subset = metrics_df[metrics_df["target_strategy"].astype(str) == strategy] if not metrics_df.empty else pd.DataFrame()
    raw_count = int(metric_subset["raw_count"].sum()) if not metric_subset.empty and "raw_count" in metric_subset.columns else 0
    accepted_count = (
        int(metric_subset["pubchem_found_count"].sum())
        if not metric_subset.empty and "pubchem_found_count" in metric_subset.columns
        else 0
    )
    return {
        "mode": _choose_prompt_mode(strategy, metrics_df),
        "llm_accept_rate": _safe_rate(accepted_count, raw_count),
        "successful_smiles": _recent_top_smiles(selected_subset, limit),
        "avoid_smiles": _recent_top_smiles(blacklist, limit),
        "global_avoid_smiles": _recent_top_smiles(global_seen, max(48, limit * 2)),
        "seed_anchor_smiles": _recent_top_smiles(selected_subset, max(12, limit // 2)),
    }
