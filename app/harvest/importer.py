"""
DB importer — upserts scraped video dicts into PostgreSQL.
Conflict resolution: update all metadata fields on youtube_video_id clash.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.models.video import Video

BATCH_SIZE = 100

# Columns that can be updated on conflict (excludes id, created_at)
_UPDATE_COLS = [
    "title", "description", "thumbnail_url", "channel_name",
    "duration_seconds", "modality", "position", "technique_type",
    "belt_level", "tags", "source", "source_url", "attack_defense",
    "credit_text", "published_at",
]

# All valid Video column keys (built once at import time)
_VALID_COLS: set[str] = {c.key for c in Video.__table__.columns}


def _prepare_row(raw: dict) -> dict:
    """Filter and coerce a raw dict into a DB-ready row."""
    row = {k: v for k, v in raw.items() if k in _VALID_COLS}
    row.setdefault("modality", "any")
    row.setdefault("category", "technique")
    row.setdefault("belt_level", "any")
    row.setdefault("language", "en")
    row.setdefault("is_active", True)
    row.setdefault("view_count", 0)
    row.setdefault("tags", [])
    row.setdefault("technique_type", "other")
    # credit_text mirrors channel_name for attribution
    if not row.get("credit_text") and row.get("channel_name"):
        row["credit_text"] = row["channel_name"]
    # Parse ISO datetime strings
    for col in ("published_at", "created_at", "updated_at"):
        val = row.get(col)
        if isinstance(val, str):
            try:
                row[col] = datetime.fromisoformat(val)
            except ValueError:
                row[col] = None
    return row


async def upsert(rows: list[dict], dry_run: bool = False) -> int:
    """
    Upsert a list of video dicts. Returns count of rows processed.
    On dry_run=True, prints a sample and returns early.
    """
    if not rows:
        print("[harvest:db] Nothing to upsert.")
        return 0

    if dry_run:
        print(f"[harvest:db] DRY RUN — {len(rows)} videos. Sample (first 5):")
        for r in rows[:5]:
            print(
                f"  {r.get('youtube_video_id')} | {r.get('title', '')[:50]:50s} "
                f"| pos={r.get('position') or '-':10s} "
                f"| type={r.get('technique_type') or '-':12s} "
                f"| mod={r.get('modality') or '-'}"
            )
        if len(rows) > 5:
            print(f"  … and {len(rows) - 5} more")
        return len(rows)

    engine = create_async_engine(settings.database_url, echo=False)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    total = 0

    try:
        async with async_session() as session:
            for i in range(0, len(rows), BATCH_SIZE):
                batch = [_prepare_row(r) for r in rows[i: i + BATCH_SIZE]]
                stmt = pg_insert(Video).values(batch)
                stmt = stmt.on_conflict_do_update(
                    index_elements=["youtube_video_id"],
                    set_={col: getattr(stmt.excluded, col) for col in _UPDATE_COLS},
                )
                await session.execute(stmt)
                await session.commit()
                total += len(batch)
                print(f"[harvest:db] batch {i // BATCH_SIZE + 1}: {len(batch)} rows  (total {total})")
    except Exception as exc:
        if "UndefinedTableError" in type(exc).__name__ or "videos" in str(exc):
            print("\n[harvest:db] ✗ Table 'videos' does not exist.")
            print("[harvest:db]   Run migrations first, then re-run this command:\n")
            print("    docker compose exec api alembic upgrade head\n")
            raise SystemExit(1)
        raise
    finally:
        await engine.dispose()

    return total
