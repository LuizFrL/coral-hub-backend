import httpx

from app.config import settings


async def fetch_video_metadata(youtube_video_id: str) -> dict | None:
    """Fetch video metadata from YouTube Data API v3."""
    if not settings.youtube_api_key:
        return None

    url = "https://www.googleapis.com/youtube/v3/videos"
    params = {
        "part": "snippet,contentDetails,statistics",
        "id": youtube_video_id,
        "key": settings.youtube_api_key,
    }

    async with httpx.AsyncClient() as client:
        response = await client.get(url, params=params)
        if response.status_code != 200:
            return None

        data = response.json()
        items = data.get("items", [])
        if not items:
            return None

        item = items[0]
        snippet = item["snippet"]
        content_details = item.get("contentDetails", {})

        # Parse ISO 8601 duration (PT#M#S)
        duration = content_details.get("duration", "")
        seconds = _parse_duration(duration)

        return {
            "title": snippet.get("title"),
            "description": snippet.get("description"),
            "channel_name": snippet.get("channelTitle"),
            "channel_id": snippet.get("channelId"),
            "thumbnail_url": snippet.get("thumbnails", {}).get("medium", {}).get("url"),
            "duration_seconds": seconds,
            "published_at": snippet.get("publishedAt"),
        }


def _parse_duration(duration: str) -> int:
    """Parse ISO 8601 duration (e.g., PT5M30S) to seconds."""
    import re

    match = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", duration)
    if not match:
        return 0
    hours = int(match.group(1) or 0)
    minutes = int(match.group(2) or 0)
    seconds = int(match.group(3) or 0)
    return hours * 3600 + minutes * 60 + seconds
