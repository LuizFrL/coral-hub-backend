"""
White Belt Club scraper.

The site is a Next.js App Router SPA. YouTube IDs are NOT present in the
initial server-rendered HTML — they only appear after React hydration renders
the technique detail view. We use Playwright (headless Chromium) to:

  1. Navigate to /technique-library
  2. Intercept network responses that contain YouTube embed URLs
  3. Click each technique row to open the video player
  4. Capture the YouTube ID from the intercepted iframe src

Install once:
    pip install playwright && playwright install chromium

Run:
    docker compose exec api python -m app.harvest scrape --source white_belt_club
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field

from app.harvest.normalizers import (
    detect_attack_defense,
    detect_modality,
    detect_position,
    extract_youtube_id,
)

BASE_URL = "https://www.whitebeltclub.com"
LIBRARY_URL = f"{BASE_URL}/technique-library"

_CATEGORY_MAP = {
    "submission": "submission",
    "sweep": "sweep",
    "takedown": "takedown",
    "passing": "pass",
    "guard": "other",
    "control": "other",
    "escape": "escape",
}


@dataclass
class ScrapedVideo:
    youtube_video_id: str
    title: str
    technique_type: str = "other"
    modality: str = "any"
    position: str | None = None
    attack_defense: str = "attack"
    source: str = "white_belt_club"
    source_url: str = LIBRARY_URL
    tags: list[str] = field(default_factory=list)
    channel_name: str | None = None


async def _scrape_with_playwright() -> list[ScrapedVideo]:
    try:
        from playwright.async_api import TimeoutError as PWTimeout
        from playwright.async_api import async_playwright
    except ImportError:
        raise RuntimeError(
            "Playwright not installed.\n"
            "Run: pip install playwright && playwright install chromium"
        )

    videos: list[ScrapedVideo] = []
    seen_ids: set[str] = set()

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        context = await browser.new_context(
            user_agent="CoralHub/1.0 BJJ technique library (anthropic-ai)"
        )
        page = await context.new_page()

        # Capture YouTube iframe src via response interception
        last_yt: list[str] = []

        async def _on_response(response) -> None:
            yt_id = extract_youtube_id(response.url)
            if yt_id and yt_id not in seen_ids:
                last_yt.clear()
                last_yt.append(yt_id)

        page.on("response", _on_response)

        print(f"[WBC] Loading {LIBRARY_URL} …", flush=True)
        await page.goto(LIBRARY_URL, wait_until="networkidle", timeout=30_000)

        # Detect total pages
        total_pages = 1
        import re as _re
        try:
            page_text = await page.locator("text=/Page \\d+ of \\d+/").text_content(timeout=3000)
            m = _re.search(r"Page \d+ of (\d+)", page_text or "")
            if m:
                total_pages = int(m.group(1))
        except Exception:
            pass
        print(f"[WBC] {total_pages} page(s) detected", flush=True)

        for page_num in range(1, total_pages + 1):
            if page_num > 1:
                try:
                    await page.locator("button", has_text="Next").click()
                    await page.wait_for_load_state("networkidle")
                except Exception:
                    break

            rows = await page.locator("table tbody tr").all()
            print(f"[WBC] Page {page_num}: {len(rows)} rows", flush=True)

            for row in rows:
                try:
                    cells = await row.locator("td").all()
                    if len(cells) < 4:
                        continue

                    title = (await cells[0].text_content() or "").strip()
                    category_raw = (await cells[3].text_content() or "").strip().lower()
                    tags_raw = (await cells[4].text_content() or "").strip() if len(cells) > 4 else ""
                    tags = [t.strip() for t in tags_raw.replace(",", " ").split() if t.strip()]

                    # Instructor names (column 2 — abbreviated codes like JDBF)
                    instructor_text = (await cells[2].text_content() or "").strip()

                    last_yt.clear()
                    await row.click()
                    await asyncio.sleep(2)

                    yt_id = last_yt[0] if last_yt else None

                    if not yt_id:
                        try:
                            src = await page.locator("iframe[src*='youtube']").get_attribute(
                                "src", timeout=3000
                            )
                            yt_id = extract_youtube_id(src)
                        except PWTimeout:
                            pass

                    if not yt_id or yt_id in seen_ids:
                        if not yt_id:
                            print(f"  [WARN] no YouTube ID for: {title!r}", flush=True)
                        continue

                    seen_ids.add(yt_id)
                    slug = title.lower().replace(" ", "-")

                    videos.append(
                        ScrapedVideo(
                            youtube_video_id=yt_id,
                            title=title,
                            technique_type=_CATEGORY_MAP.get(category_raw, "other"),
                            modality=detect_modality(slug, title, tags),
                            position=detect_position(slug, " ".join(tags)),
                            attack_defense=detect_attack_defense(slug, title),
                            tags=tags,
                            channel_name=instructor_text or None,
                        )
                    )
                    print(f"  ✓ {title!r} → {yt_id}", flush=True)

                    await page.keyboard.press("Escape")
                    await asyncio.sleep(0.5)

                except Exception as exc:
                    print(f"  [WARN] row error: {exc}", flush=True)

        await browser.close()

    print(f"\n[WBC] Done — {len(videos)} videos", flush=True)
    return videos


async def run() -> list[ScrapedVideo]:
    return await _scrape_with_playwright()
