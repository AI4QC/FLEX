import json
import time
import urllib.parse
from pathlib import Path
from typing import List

import requests


def crossref_search(query: str, rows: int = 50) -> List[dict]:
    params = {
        "query": query,
        "rows": rows,
        "select": "DOI,title,author,issued,container-title,type,URL,abstract",
        "sort": "relevance",
    }
    url = "https://api.crossref.org/works?" + urllib.parse.urlencode(params)
    r = requests.get(url, timeout=30)
    r.raise_for_status()
    items = r.json().get("message", {}).get("items", [])
    return items


def save_jsonl(items: List[dict], path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for it in items:
            f.write(json.dumps(it, ensure_ascii=False) + "\n")


def main():
    queries = [
        "sodium metal battery electrolyte fluorinated carbonate ether sulfone nitrile",
        "sodium ion battery electrolyte fluorinated solvent",
        "Na metal electrolyte SEI fluorinated carbonate",
    ]
    all_items: List[dict] = []
    for q in queries:
        try:
            items = crossref_search(q, rows=100)
            all_items.extend(items)
            time.sleep(1)
        except Exception as e:
            print(f"[warn] query failed: {q}: {e}")
    # de-duplicate by DOI
    seen = set()
    deduped = []
    for it in all_items:
        doi = (it.get("DOI") or "").lower()
        if doi and doi in seen:
            continue
        seen.add(doi)
        deduped.append(it)
    out_path = Path("data/raw/papers_crossref.jsonl")
    save_jsonl(deduped, out_path)
    print(f"saved {len(deduped)} records to {out_path}")


if __name__ == "__main__":
    main()

