"""
Submission Searcher scraper.

Strategy:
  Each paginated listing page (/techniques/page/N/) exposes an
  application/ld+json block with up to 20 VideoObject entries — giving us
  YouTube IDs, titles, durations and channel info for ~20 videos per request.

  ~282 pages × 10 s crawl-delay ≈ 47 min for all 5,627 videos.

  Position / technique_type / modality are classified locally from the URL
  slug + title (zero extra HTTP requests).

  Optional --enrich pass visits individual technique pages to get belt_level
  and full taxonomy from the HTML (run overnight, ~15 h).
"""

from __future__ import annotations

import asyncio
import html
import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import httpx
from bs4 import BeautifulSoup

from app.harvest.normalizers import (
    detect_attack_defense,
    detect_modality,
    detect_position,
    detect_technique_type,
    extract_youtube_id,
    normalize_belt_level,
    parse_duration,
)

BASE_URL = "https://submissionsearcher.com"
CRAWL_DELAY = 10.0  # seconds — required by robots.txt Crawl-delay: 10

HEADERS = {
    "User-Agent": "CoralHub/1.0 BJJ technique library (contact: admin@coralhub.app)",
    "Accept": "text/html,application/xhtml+xml",
}

# Checkpoint lives next to the seeds dir, inside the container
_CHECKPOINT = Path(__file__).resolve().parent.parent.parent.parent / "seeds" / ".checkpoint_ss.json"


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

@dataclass
class ScrapedVideo:
    youtube_video_id: str
    title: str
    description: str | None = None
    thumbnail_url: str | None = None
    channel_name: str | None = None
    duration_seconds: int | None = None
    position: str | None = None
    technique_type: str = "other"
    modality: str = "any"
    belt_level: str = "any"
    attack_defense: str = "attack"
    source: str = "submission_searcher"
    source_url: str | None = None
    tags: list[str] = field(default_factory=list)
    published_at: datetime | None = None


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------

async def _get(client: httpx.AsyncClient, url: str, retries: int = 3) -> str | None:
    for attempt in range(1, retries + 1):
        try:
            r = await client.get(url, headers=HEADERS, timeout=30, follow_redirects=True)
            r.raise_for_status()
            return r.text
        except Exception as exc:
            wait = attempt * 15
            if attempt < retries:
                print(f"  [RETRY {attempt}/{retries}] {exc!r} — waiting {wait}s", flush=True)
                await asyncio.sleep(wait)
            else:
                print(f"  [WARN] failed after {retries} attempts: {exc!r}", flush=True)
    return None


# ---------------------------------------------------------------------------
# JSON-LD parser
# ---------------------------------------------------------------------------

def _parse_jsonld_videos(page_html: str) -> list[ScrapedVideo]:
    soup = BeautifulSoup(page_html, "lxml")
    videos: list[ScrapedVideo] = []

    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or "")
        except (json.JSONDecodeError, TypeError):
            continue

        # SS wraps entries in @graph on listing pages
        if isinstance(data, dict) and "@graph" in data:
            items = data["@graph"]
        elif isinstance(data, list):
            items = data
        else:
            items = [data]

        for item in items:
            if not isinstance(item, dict) or item.get("@type") != "VideoObject":
                continue

            embed_url = item.get("embedUrl") or item.get("contentUrl", "")
            yt_id = extract_youtube_id(embed_url)
            if not yt_id:
                continue

            title = html.unescape(item.get("name", "").strip())

            # Canonical URL → slug (used for classification)
            canonical = item.get("mainEntityOfPage", {})
            if isinstance(canonical, dict):
                canonical = canonical.get("@id", "")
            elif not isinstance(canonical, str):
                canonical = ""
            slug = canonical.rstrip("/").split("/")[-1] if canonical else ""
            if not slug:
                slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")

            published_at = None
            raw_date = item.get("uploadDate")
            if raw_date:
                try:
                    published_at = datetime.fromisoformat(raw_date)
                except ValueError:
                    pass

            publisher = item.get("publisher") or {}
            channel_name = publisher.get("name") if isinstance(publisher, dict) else None

            thumbnail = item.get("thumbnailUrl") or ""
            if isinstance(thumbnail, dict):
                thumbnail = thumbnail.get("url", "")

            video = ScrapedVideo(
                youtube_video_id=yt_id,
                title=title,
                description=item.get("description"),
                thumbnail_url=thumbnail or None,
                channel_name=channel_name,
                duration_seconds=parse_duration(item.get("duration")),
                source_url=canonical or None,
                published_at=published_at,
            )

            # Classify from slug + title — zero extra HTTP requests
            video.position = detect_position(slug, title)
            video.technique_type = detect_technique_type(slug, title)
            video.modality = detect_modality(slug, title)
            video.attack_defense = detect_attack_defense(slug, title)
            # Store slug tokens as tags for full-text search
            video.tags = [t for t in slug.split("-") if len(t) > 2][:10]

            videos.append(video)

    return videos


# ---------------------------------------------------------------------------
# Listing page scraper  (~282 pages, 47 min)
# ---------------------------------------------------------------------------

async def scrape_listing_pages(
    client: httpx.AsyncClient,
    max_pages: int | None = None,
    start_page: int = 1,
) -> list[ScrapedVideo]:
    all_videos: list[ScrapedVideo] = []
    seen: set[str] = set()
    page = start_page
    consecutive_failures = 0
    MAX_FAILS = 5

    print(
        f"\n[SS] Starting from page {page}"
        + (f", max {max_pages} pages" if max_pages else ", all pages"),
        flush=True,
    )

    while True:
        if max_pages and (page - start_page) >= max_pages:
            print(f"[SS] max_pages limit ({max_pages}) reached")
            break

        url = f"{BASE_URL}/techniques/" + (f"page/{page}/" if page > 1 else "")
        print(f"[SS] page {page:>4} — {url}", end=" ... ", flush=True)

        html = await _get(client, url)

        if not html:
            consecutive_failures += 1
            print(
                f"FAILED (skip — {consecutive_failures}/{MAX_FAILS} consecutive)",
                flush=True,
            )
            _save_checkpoint(page)
            if consecutive_failures >= MAX_FAILS:
                print(f"[SS] {MAX_FAILS} consecutive failures — stopping.")
                break
            page += 1
            await asyncio.sleep(CRAWL_DELAY)
            continue

        consecutive_failures = 0
        videos = _parse_jsonld_videos(html)

        if not videos:
            print("no videos → end of listing", flush=True)
            break

        new = {v.youtube_video_id for v in videos} - seen
        if not new:
            print("all duplicates → end of pagination", flush=True)
            break

        for v in videos:
            if v.youtube_video_id not in seen:
                seen.add(v.youtube_video_id)
                all_videos.append(v)

        print(f"+{len(new)} new  (total {len(all_videos)})", flush=True)
        _save_checkpoint(page)
        page += 1
        await asyncio.sleep(CRAWL_DELAY)

    print(f"\n[SS] Done — {len(all_videos)} unique videos", flush=True)
    return all_videos


# ---------------------------------------------------------------------------
# Individual page enricher (belt_level + full taxonomy) — optional overnight
# ---------------------------------------------------------------------------

def _parse_technique_page_meta(page_html: str) -> dict:
    soup = BeautifulSoup(page_html, "lxml")
    result: dict = {
        "belt_level": "any",
        "technique_type_slugs": [],
        "position_slugs": [],
    }
    for a in soup.find_all("a", href=True):
        href: str = a["href"]
        if "/belt_level/" in href or "/belt-level/" in href:
            result["belt_level"] = normalize_belt_level(href.rstrip("/").split("/")[-1])
        elif "/technique-type/" in href:
            result["technique_type_slugs"].append(href.rstrip("/").split("/")[-1])
        elif "/position/" in href:
            result["position_slugs"].append(href.rstrip("/").split("/")[-1])
    return result


async def enrich_belt_levels(
    client: httpx.AsyncClient,
    videos: list[ScrapedVideo],
    max_requests: int | None = None,
) -> None:
    targets = [v for v in videos if v.source_url and v.belt_level == "any"]
    if max_requests:
        targets = targets[:max_requests]
    print(f"\n[SS:enrich] Enriching {len(targets)} videos with belt level…", flush=True)

    for i, video in enumerate(targets, 1):
        print(f"[SS:enrich] {i}/{len(targets)} {video.source_url}", end=" … ", flush=True)
        html = await _get(client, video.source_url)
        if html:
            meta = _parse_technique_page_meta(html)
            video.belt_level = meta["belt_level"]
            if meta["technique_type_slugs"]:
                reclassified = detect_technique_type(
                    " ".join(meta["technique_type_slugs"]), video.title
                )
                if reclassified != "other":
                    video.technique_type = reclassified
            if meta["position_slugs"]:
                reclassified = detect_position(
                    " ".join(meta["position_slugs"]), video.title
                )
                if reclassified:
                    video.position = reclassified
            print(f"belt={video.belt_level}", flush=True)
        else:
            print("FAILED", flush=True)
        await asyncio.sleep(CRAWL_DELAY)


# ---------------------------------------------------------------------------
# Checkpoint helpers
# ---------------------------------------------------------------------------

def _save_checkpoint(page: int) -> None:
    _CHECKPOINT.parent.mkdir(parents=True, exist_ok=True)
    _CHECKPOINT.write_text(json.dumps({"last_page": page}))


def load_checkpoint() -> int:
    if _CHECKPOINT.exists():
        page = json.loads(_CHECKPOINT.read_text()).get("last_page", 1)
        print(f"[SS] Resuming from page {page}", flush=True)
        return page
    return 1


def clear_checkpoint() -> None:
    if _CHECKPOINT.exists():
        _CHECKPOINT.unlink()


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

async def run(
    max_pages: int | None = None,
    enrich: bool = False,
    resume: bool = False,
) -> list[ScrapedVideo]:
    start_page = load_checkpoint() if resume else 1
    async with httpx.AsyncClient() as client:
        videos = await scrape_listing_pages(client, max_pages, start_page)
        if enrich and videos:
            await enrich_belt_levels(client, videos)
    clear_checkpoint()
    return videos
