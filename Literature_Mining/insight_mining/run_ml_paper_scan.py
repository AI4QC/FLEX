from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from Literature_Mining.insight_mining.src.llm_client import LLMConfig  # noqa: E402
from Literature_Mining.insight_mining.src.pipeline import ScanConfig, run_scan  # noqa: E402


def setup_logging(output_dir: Path) -> None:
    """Configure logging to both file and console."""
    output_dir.mkdir(parents=True, exist_ok=True)
    log_path = output_dir / "run.log"

    root = logging.getLogger()
    root.setLevel(logging.INFO)

    # File handler.
    fh = logging.FileHandler(str(log_path), encoding="utf-8", mode="w")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    root.addHandler(fh)

    # Console handler. Show WARNING and above to avoid interfering with progress output.
    sh = logging.StreamHandler(sys.stderr)
    sh.setLevel(logging.WARNING)
    sh.setFormatter(logging.Formatter("[%(levelname)s] %(message)s"))
    root.addHandler(sh)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Scan mined papers and extract ML-method relevance for Phase2.")
    p.add_argument("--config", required=True, help="Path to JSON config file.")
    p.add_argument("--dry-run", action="store_true", help="Only run keyword prefilter; skip LLM calls.")
    return p.parse_args()


def load_config(path: Path) -> ScanConfig:
    cfg = json.loads(path.read_text(encoding="utf-8-sig"))
    llm_cfg = LLMConfig(
        base_url=cfg["llm"]["base_url"],
        model=cfg["llm"]["model"],
        api_key_env=cfg["llm"].get("api_key_env", "OPENAI_API_KEY"),
        temperature=float(cfg["llm"].get("temperature", 0.0)),
        max_tokens=int(cfg["llm"].get("max_tokens", 1200)),
        timeout_sec=int(cfg["llm"].get("timeout_sec", 120)),
        enable_thinking=bool(cfg["llm"].get("enable_thinking", False)),
    )
    return ScanConfig(
        input_dir=Path(cfg["input_dir"]),
        output_dir=Path(cfg["output_dir"]),
        file_patterns=list(cfg.get("file_patterns", ["*.xml", "*.pdf"])),
        recursive=bool(cfg.get("recursive", True)),
        max_chars_for_llm=int(cfg.get("max_chars_for_llm", 22000)),
        min_text_chars=int(cfg.get("min_text_chars", 800)),
        prefilter_keywords=list(cfg.get("prefilter_keywords", [])),
        llm=llm_cfg,
        max_workers=int(cfg.get("max_workers", 5)),
    )


def main() -> None:
    args = parse_args()
    config = load_config(Path(args.config))

    # Initialize logging.
    setup_logging(config.output_dir)
    logger = logging.getLogger(__name__)
    logger.info("Starting scan, config=%s, dry_run=%s", args.config, args.dry_run)

    summary = run_scan(config, dry_run=args.dry_run)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
