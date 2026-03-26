"""
harvest CLI — two subcommands:

  scrape   Run scrapers → save seed file → optionally import to DB
  seed     Import from an existing seed file (no scraping)

Usage (inside container or with DB reachable):

  # Test: first 10 pages ≈ 200 videos, ~100 s, no DB write
  python -m app.harvest scrape --source submission_searcher --max-pages 10 --dry-run

  # Full run → saves seeds/submission_searcher.jsonl → imports to DB
  python -m app.harvest scrape --source submission_searcher

  # Resume an interrupted run
  python -m app.harvest scrape --source submission_searcher --resume

  # Scrape only, skip DB (generate seed file to review first)
  python -m app.harvest scrape --source submission_searcher --no-db

  # Full run + belt level enrichment (overnight, ~15 h)
  python -m app.harvest scrape --source submission_searcher --enrich

  # White Belt Club (needs: pip install playwright && playwright install chromium)
  python -m app.harvest scrape --source white_belt_club

  # Both sources
  python -m app.harvest scrape --source all

  # Import from saved seed files (DB must be running)
  python -m app.harvest seed
  python -m app.harvest seed --file seeds/submission_searcher.jsonl
  python -m app.harvest seed --dry-run
"""

from __future__ import annotations

import argparse
import asyncio
import json
from collections import Counter
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

SEEDS_DIR = Path(__file__).resolve().parent.parent.parent.parent / "seeds"
SEEDS_DIR.mkdir(parents=True, exist_ok=True)

SEED_FILES = {
    "submission_searcher": SEEDS_DIR / "submission_searcher.jsonl",
    "white_belt_club":     SEEDS_DIR / "white_belt_club.jsonl",
}


# ---------------------------------------------------------------------------
# Serialisation helpers
# ---------------------------------------------------------------------------

def _to_dict(v) -> dict:
    if isinstance(v, dict):
        d = v.copy()
    elif hasattr(v, "__dataclass_fields__"):
        d = asdict(v)
    else:
        d = vars(v)
    for k, val in list(d.items()):
        if isinstance(val, datetime):
            d[k] = val.isoformat()
    return d


def save_seed(videos: list, source: str) -> Path:
    path = SEED_FILES[source]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for v in videos:
            f.write(json.dumps(_to_dict(v), ensure_ascii=False) + "\n")
    print(f"[harvest:seed] Saved {len(videos)} videos → {path}")
    return path


def load_seed(path: Path) -> list[dict]:
    if not path.exists():
        print(f"[harvest:seed] File not found: {path}")
        return []
    rows: list[dict] = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    print(f"[harvest:seed] Loaded {len(rows)} videos ← {path}")
    return rows


# ---------------------------------------------------------------------------
# Stats
# ---------------------------------------------------------------------------

def print_stats(rows: list[dict]) -> None:
    if not rows:
        return
    n = len(rows)
    has_pos  = sum(1 for r in rows if r.get("position"))
    has_type = sum(1 for r in rows if r.get("technique_type") not in (None, "other"))
    has_mod  = sum(1 for r in rows if r.get("modality") not in (None, "any"))
    has_belt = sum(1 for r in rows if r.get("belt_level") not in (None, "any"))

    pos_dist  = Counter(r.get("position")       for r in rows if r.get("position"))
    type_dist = Counter(r.get("technique_type")  for r in rows if r.get("technique_type"))
    mod_dist  = Counter(r.get("modality")        for r in rows if r.get("modality"))

    bar = "─" * 62
    print(f"\n{bar}")
    print(f"  Total videos     : {n}")
    print(f"  Position tagged  : {has_pos}/{n}  ({100 * has_pos // n}%)")
    print(f"  Type tagged      : {has_type}/{n}  ({100 * has_type // n}%)")
    print(f"  Modality tagged  : {has_mod}/{n}  ({100 * has_mod // n}%)")
    print(f"  Belt level tagged: {has_belt}/{n}  ({100 * has_belt // n}%)")
    print(f"\n  Positions   : {dict(pos_dist.most_common(7))}")
    print(f"  Types       : {dict(type_dist.most_common(7))}")
    print(f"  Modalities  : {dict(mod_dist.most_common())}")
    print(f"{bar}\n")


# ---------------------------------------------------------------------------
# Subcommands
# ---------------------------------------------------------------------------

async def cmd_scrape(args: argparse.Namespace) -> None:
    from app.harvest import importer
    all_rows: list[dict] = []

    if args.source in ("submission_searcher", "all"):
        from app.harvest.scrapers.submission_searcher import run as ss_run
        print("\n════ Submission Searcher ════")
        videos = await ss_run(
            max_pages=args.max_pages,
            enrich=args.enrich,
            resume=args.resume,
        )
        rows = [_to_dict(v) for v in videos]
        for r in rows:
            r.setdefault("source", "submission_searcher")
        save_seed(rows, "submission_searcher")
        all_rows.extend(rows)

    if args.source in ("white_belt_club", "all"):
        from app.harvest.scrapers.white_belt_club import run as wbc_run
        print("\n════ White Belt Club ════")
        videos = await wbc_run()
        rows = [_to_dict(v) for v in videos]
        for r in rows:
            r.setdefault("source", "white_belt_club")
        save_seed(rows, "white_belt_club")
        all_rows.extend(rows)

    print_stats(all_rows)

    if args.no_db:
        print("[harvest] --no-db: seed files saved, DB import skipped.")
    else:
        await importer.upsert(all_rows, dry_run=args.dry_run)


async def cmd_seed(args: argparse.Namespace) -> None:
    from app.harvest import importer

    if args.file:
        paths = [Path(args.file)]
    else:
        paths = [p for p in SEED_FILES.values() if p.exists()]
        if not paths:
            print("[harvest] No seed files found in seeds/. Run 'scrape' first.")
            return

    all_rows: list[dict] = []
    for path in paths:
        all_rows.extend(load_seed(path))

    print_stats(all_rows)
    await importer.upsert(all_rows, dry_run=args.dry_run)


# ---------------------------------------------------------------------------
# Argument parser
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.harvest",
        description="Coral Hub — harvest BJJ technique videos from external sources",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # ── scrape ──────────────────────────────────────────────
    sp = sub.add_parser("scrape", help="Run scrapers → seed file → DB import")
    sp.add_argument(
        "--source",
        choices=["submission_searcher", "white_belt_club", "all"],
        default="submission_searcher",
    )
    sp.add_argument(
        "--max-pages", type=int, default=None, metavar="N",
        help="Limit listing pages scraped (each ≈ 20 videos). Default: all ~282.",
    )
    sp.add_argument(
        "--enrich", action="store_true",
        help="Run belt-level enrichment pass (visits individual pages, slow).",
    )
    sp.add_argument(
        "--resume", action="store_true", default=False,
        help="Resume from checkpoint if a previous run was interrupted.",
    )
    sp.add_argument(
        "--no-db", action="store_true",
        help="Save seed file only; skip DB import.",
    )
    sp.add_argument(
        "--dry-run", action="store_true",
        help="Print what would be imported without writing to DB.",
    )

    # ── seed ────────────────────────────────────────────────
    sd = sub.add_parser("seed", help="Import from existing seed files — no scraping")
    sd.add_argument(
        "--file", default=None, metavar="PATH",
        help="Path to a specific .jsonl file. Omit to import all files in seeds/.",
    )
    sd.add_argument(
        "--dry-run", action="store_true",
        help="Print what would be imported without writing to DB.",
    )

    return parser


# ---------------------------------------------------------------------------
# Entry point (used by __main__.py)
# ---------------------------------------------------------------------------

def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    if args.command == "scrape":
        asyncio.run(cmd_scrape(args))
    elif args.command == "seed":
        asyncio.run(cmd_seed(args))
