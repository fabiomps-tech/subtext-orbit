"""Persistent anti-duplicate, daily limit, and channel-pause state management."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .config import DATA_DIR, ensure_base_dirs

BRT_TZ = timezone(timedelta(hours=-3))
PUBLISHED_PATH = DATA_DIR / "published.json"
SOCIAL_LOG_PATH = DATA_DIR / "social_log.json"


def today_brt() -> str:
    """Return today's date in BRT (UTC-3) as YYYY-MM-DD."""
    return datetime.now(BRT_TZ).strftime("%Y-%m-%d")


def now_iso() -> str:
    """Return current UTC ISO-8601 timestamp."""
    return datetime.now(timezone.utc).isoformat()


def load_published() -> dict[str, Any]:
    """Load data/published.json safely."""
    ensure_base_dirs()
    if not PUBLISHED_PATH.exists():
        return {"items": []}
    data = json.loads(PUBLISHED_PATH.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        return {"items": []}
    return data


def save_published(data: dict[str, Any]) -> Path:
    """Persist data/published.json."""
    ensure_base_dirs()
    PUBLISHED_PATH.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return PUBLISHED_PATH


def is_already_published(slug: str) -> bool:
    """Return True if slug is already recorded in data/published.json."""
    data = load_published()
    return any(item.get("slug") == slug for item in data["items"])


def record_published(
    slug: str,
    movie_title: str,
    year: int,
    video_id: str,
    watch_url: str,
    privacy_status: str,
    title_used: str = "",
    scorecard_average: float | None = None,
    verdict: str = "",
    generation_source: str = "unknown",
) -> Path:
    """Record a successfully uploaded video in data/published.json without duplicates."""
    data = load_published()
    if not any(item.get("slug") == slug for item in data["items"]):
        data["items"].append(
            {
                "slug": slug,
                "movie_title": movie_title,
                "year": year,
                "video_id": video_id,
                "watch_url": watch_url,
                "privacy_status": privacy_status,
                "title_used": title_used,
                "scorecard_average": scorecard_average,
                "verdict": verdict,
                "generation_source": generation_source,
                "published_date_brt": today_brt(),
                "published_at": now_iso(),
            }
        )
    return save_published(data)


def load_social_log() -> dict[str, Any]:
    """Load data/social_log.json safely."""
    ensure_base_dirs()
    if not SOCIAL_LOG_PATH.exists():
        return {"paused_networks": {}, "daily": {}}
    data = json.loads(SOCIAL_LOG_PATH.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return {"paused_networks": {}, "daily": {}}
    data.setdefault("paused_networks", {})
    data.setdefault("daily", {})
    return data


def save_social_log(data: dict[str, Any]) -> Path:
    """Persist data/social_log.json."""
    ensure_base_dirs()
    SOCIAL_LOG_PATH.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return SOCIAL_LOG_PATH


def get_today_publish_count(network: str = "youtube", date_str: str | None = None) -> int:
    """Count successful publications for a network on a given BRT date from social_log.json."""
    day = date_str or today_brt()
    log = load_social_log()
    day_entries = log.get("daily", {}).get(day, [])
    return sum(
        1
        for entry in day_entries
        if entry.get("network") == network and entry.get("status") == "published"
    )


def is_network_paused(network: str = "youtube") -> tuple[bool, str]:
    """Check whether a network is currently paused due to account lock or error."""
    log = load_social_log()
    paused = log.get("paused_networks", {}).get(network)
    if isinstance(paused, dict) and paused.get("paused"):
        return True, str(paused.get("reason", "Paused manually or by channel lock"))
    return False, ""


def pause_network(network: str, reason: str) -> Path:
    """Pause publishing on a network and record reason in social_log.json."""
    log = load_social_log()
    log["paused_networks"][network] = {
        "paused": True,
        "reason": reason,
        "paused_at": now_iso(),
    }
    return save_social_log(log)


def unpause_network(network: str) -> Path:
    """Clear pause flag for a network."""
    log = load_social_log()
    log.get("paused_networks", {}).pop(network, None)
    return save_social_log(log)


def log_publish_attempt(
    network: str,
    slug: str,
    status: str,
    details: dict[str, Any] | None = None,
) -> Path:
    """Append a dated publication/guard event to data/social_log.json."""
    day = today_brt()
    log = load_social_log()
    log["daily"].setdefault(day, [])
    entry: dict[str, Any] = {
        "network": network,
        "slug": slug,
        "status": status,
        "timestamp": now_iso(),
    }
    if details:
        entry.update(details)
    log["daily"][day].append(entry)
    return save_social_log(log)
