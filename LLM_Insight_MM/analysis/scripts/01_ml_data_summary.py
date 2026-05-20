"""
Extract ML-relevant papers from the raw ML scan export and generate summaries.

Run from project root:
    python analysis/scripts/01_ml_data_summary.py
"""
import json
import re
from pathlib import Path
from collections import Counter
import csv


def load_results(path: Path) -> list:
    """Load results from JSONL or CSV format"""
    # Detect format by reading first line
    with path.open("r", encoding="utf-8") as f:
        first_line = f.readline().strip()

    if first_line.startswith("{"):
        # JSONL format
        print(f"  Format: JSONL")
        return load_jsonl(path)
    else:
        # CSV format
        print(f"  Format: CSV")
        return load_csv(path)


def load_jsonl(path: Path) -> list:
    """Load from JSONL"""
    records = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return records


def load_csv(path: Path) -> list:
    """Load from CSV"""
    import csv as csvmod
    records = []
    with path.open("r", encoding="utf-8") as f:
        reader = csvmod.DictReader(f)
        for row in reader:
            # Convert string booleans
            if "is_ml_relevant" in row:
                row["is_ml_relevant"] = row["is_ml_relevant"].strip().lower() == "true"
            # Parse numeric fields
            for key in ["relevance_score", "R2", "MAE", "RMSE", "AUC"]:
                if key in row and row[key]:
                    try:
                        row[key] = float(row[key])
                    except (ValueError, TypeError):
                        row[key] = None
            if "dataset_size" in row and row["dataset_size"]:
                try:
                    row["dataset_size"] = int(float(row["dataset_size"]))
                except (ValueError, TypeError):
                    row["dataset_size"] = None
            # Parse semicolon-separated lists
            for key in ["featurization", "algorithms", "targets"]:
                if key in row and row[key]:
                    row[key] = [x.strip() for x in row[key].split(";") if x.strip()]
                else:
                    row[key] = []
            # Build metrics dict
            row["metrics"] = {
                "R2": row.pop("R2", None),
                "MAE": row.pop("MAE", None),
                "RMSE": row.pop("RMSE", None),
                "AUC": row.pop("AUC", None),
            }
            records.append(row)
    return records


def extract_year(doc_id: str):
    # Try multiple year patterns in DOI-style doc_ids
    for pattern in [r'\.(\d{4})\.', r'\.(\d{4})', r'(\d{4})\.']:
        match = re.search(pattern, doc_id)
        if match:
            year = int(match.group(1))
            if 1990 <= year <= 2026:
                return year
    return None


def main():
    raw_dir = Path("results/ml/raw")
    processed_dir = Path("results/ml/processed")
    processed_dir.mkdir(parents=True, exist_ok=True)
    raw_path = raw_dir / "ml_scan_records.csv"

    print("=" * 60)
    print("ML Screening Results Analysis")
    print("=" * 60)

    # Load all records
    records = load_results(raw_path)
    print(f"\nTotal records: {len(records)}")

    # Filter
    errors = [r for r in records if r.get("reason", "").startswith("llm_error")]
    successful = [r for r in records if not r.get("reason", "").startswith("llm_error")]
    ml_relevant = [r for r in successful if r.get("is_ml_relevant") is True]
    not_relevant = [r for r in successful if r.get("is_ml_relevant") is False]

    print(f"Successful API calls: {len(successful)}")
    print(f"Errors (API failures): {len(errors)}")
    print(f"ML-relevant: {len(ml_relevant)}")
    print(f"Not ML-relevant: {len(not_relevant)}")

    # Save ML-relevant JSONL
    ml_jsonl = processed_dir / "ml_relevant_papers.jsonl"
    with ml_jsonl.open("w", encoding="utf-8") as f:
        for rec in ml_relevant:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(f"\n[OK] ML-relevant saved: {ml_jsonl} ({len(ml_relevant)} records)")

    # Save ML-relevant CSV
    if ml_relevant:
        ml_csv = processed_dir / "ml_relevant_papers.csv"
        fieldnames = [
            "doc_id", "relevance_score", "confidence", "reason",
            "task_type", "featurization", "algorithms", "targets",
            "R2", "MAE", "RMSE", "AUC", "dataset_size", "source_path",
        ]
        with ml_csv.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for rec in ml_relevant:
                metrics = rec.get("metrics") or {}
                writer.writerow({
                    "doc_id": rec.get("doc_id"),
                    "relevance_score": rec.get("relevance_score"),
                    "confidence": rec.get("confidence"),
                    "reason": rec.get("reason"),
                    "task_type": rec.get("task_type"),
                    "featurization": "; ".join(rec.get("featurization", [])),
                    "algorithms": "; ".join(rec.get("algorithms", [])),
                    "targets": "; ".join(rec.get("targets", [])),
                    "R2": metrics.get("R2"),
                    "MAE": metrics.get("MAE"),
                    "RMSE": metrics.get("RMSE"),
                    "AUC": metrics.get("AUC"),
                    "dataset_size": rec.get("dataset_size"),
                    "source_path": rec.get("source_path"),
                })
        print(f"[OK] ML-relevant CSV: {ml_csv}")

    # Method statistics
    print(f"\n{'='*60}")
    print("Method Statistics")
    print(f"{'='*60}")

    feat_counter = Counter()
    algo_counter = Counter()
    target_counter = Counter()
    task_counter = Counter()
    year_counter = Counter()

    for rec in ml_relevant:
        for f in rec.get("featurization", []):
            feat_counter[f.strip()] += 1
        for a in rec.get("algorithms", []):
            algo_counter[a.strip()] += 1
        for t in rec.get("targets", []):
            target_counter[t.strip()] += 1
        task_counter[rec.get("task_type", "unknown")] += 1
        year = extract_year(rec.get("doc_id", ""))
        if year:
            year_counter[year] += 1

    print(f"\n--- Featurization Methods (top 15) ---")
    for method, count in feat_counter.most_common(15):
        print(f"  {method}: {count}")

    print(f"\n--- ML Algorithms (top 15) ---")
    for algo, count in algo_counter.most_common(15):
        print(f"  {algo}: {count}")

    print(f"\n--- Target Properties (top 15) ---")
    for target, count in target_counter.most_common(15):
        print(f"  {target}: {count}")

    print(f"\n--- Task Types ---")
    for task, count in task_counter.most_common():
        print(f"  {task}: {count}")

    print(f"\n--- Papers by Year ---")
    for year in sorted(year_counter.keys()):
        print(f"  {year}: {year_counter[year]}")

    # Save statistics
    stats = {
        "total_records": len(records),
        "successful": len(successful),
        "errors": len(errors),
        "ml_relevant": len(ml_relevant),
        "featurization": dict(feat_counter.most_common()),
        "algorithms": dict(algo_counter.most_common()),
        "targets": dict(target_counter.most_common()),
        "task_types": dict(task_counter.most_common()),
        "papers_by_year": {str(k): v for k, v in sorted(year_counter.items())},
    }

    stats_path = processed_dir / "ml_summary.json"
    stats_path.write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n[OK] Statistics saved: {stats_path}")

    # Assessment
    print(f"\n{'='*60}")
    print("Benchmark Feasibility Assessment")
    print(f"{'='*60}")
    print(f"  ML-relevant papers found: {len(ml_relevant)}")

    if len(ml_relevant) >= 5:
        print(f"  Unique algorithms: {len(algo_counter)}")
        print(f"  Unique featurizations: {len(feat_counter)}")
        print(f"  Unique targets: {len(target_counter)}")
        print(f"  [OK] Sufficient for benchmark report")
    else:
        print(f"  [Warning] Only {len(ml_relevant)} ML papers found")
        print(f"  Consider: expanding keyword filters or re-running with more papers")


if __name__ == "__main__":
    main()
