"""Autonomous cloud runner for GitHub Actions (anti-duplicate, daily limit, channel lock)."""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .audio_gen import generate_narration
from .catalog import download_official_backdrop, fetch_tmdb_backdrops, fetch_tmdb_movie_details, fetch_wikipedia_summary
from .config import (
    ASSETS_DIR,
    CHANNEL_NICHE,
    MEDIA_OUT_DIR,
    TMDB_API_KEY,
    YT_CHANNEL_ID,
    YT_CLIENT_ID,
    YT_CLIENT_SECRET,
    YT_DAILY_LIMIT,
    YT_PRIVACY_STATUS,
    YT_REFRESH_TOKEN,
    ensure_base_dirs,
    get_project_dir,
    slugify,
)
from .orchestrator import DEFAULT_QUEUE_PATH, load_queue, save_queue
from .packager import build_youtube_package
from .renderer import render_project_video
from .script_gen import generate_script
from .state import (
    get_today_publish_count,
    is_already_published,
    is_network_paused,
    log_publish_attempt,
    record_published,
)
from .uploader import ChannelLockError, upload_video
from .visuals import render_youtube_thumbnail


PRODUCTION_FACT_KEYS = (
    "runtime",
    "tagline",
    "budget",
    "revenue",
    "cast",
    "cinematographer",
    "composer",
    "keywords",
    "similar_titles",
)


def _stage_media_for_orphan_branch(slug: str) -> None:
    """Copy lightweight generated visual artifacts to media_out/<slug>/ for the orphan media branch."""
    project_dir = get_project_dir(slug)
    out_dir = MEDIA_OUT_DIR / slug
    out_dir.mkdir(parents=True, exist_ok=True)
    for rel in ("cards/title_card.png", "cards/scorecard.png", "thumbnail.jpg", "youtube_metadata.txt", "subtitles.srt"):
        src = project_dir / rel
        if src.exists():
            shutil.copy2(src, out_dir / src.name)


def run_cloud_publish(
    queue_path: Path | str | None = DEFAULT_QUEUE_PATH,
    dry_run: bool = False,
    only_slug: str | None = None,
) -> dict[str, Any]:
    """Produce and publish at most 1 queued movie per run, enforcing limits and channel lock."""
    ensure_base_dirs()

    paused, pause_reason = is_network_paused("youtube")
    if paused:
        print(f"[PAUSED] YouTube publishing is paused: {pause_reason}")
        return {"status": "paused", "reason": pause_reason}

    today_count = get_today_publish_count("youtube")
    if today_count >= YT_DAILY_LIMIT:
        print(f"[LIMIT] Daily YouTube limit reached ({today_count}/{YT_DAILY_LIMIT}). Skipping.")
        return {"status": "daily_limit_reached", "today_count": today_count, "limit": YT_DAILY_LIMIT}

    items = load_queue(queue_path)
    target_slug = slugify(only_slug) if only_slug else None

    selected: dict[str, Any] | None = None
    for item in items:
        slug = slugify(item.get("slug") or item.get("movie_title", ""))
        if target_slug and slug != target_slug:
            continue
        if not target_slug and not item.get("enabled", True):
            continue
        if is_already_published(slug):
            continue
        if item.get("status") in {"published", "uploaded_unlisted"} and item.get("video_id"):
            continue
        selected = item
        break

    if not selected:
        print("[INFO] No pending unpublished items found in queue.json.")
        return {"status": "nothing_to_publish"}

    slug = slugify(selected.get("slug") or selected["movie_title"])
    selected["slug"] = slug

    if dry_run:
        print(
            f"[DRY RUN] Would publish '{selected['movie_title']}' ({slug}) | "
            f"today={today_count}/{YT_DAILY_LIMIT} | privacy={YT_PRIVACY_STATUS} | "
            f"channel_lock={YT_CHANNEL_ID}"
        )
        return {"status": "dry_run", "slug": slug, "today_count": today_count, "limit": YT_DAILY_LIMIT}

    if not (YT_CLIENT_ID and YT_CLIENT_SECRET and YT_REFRESH_TOKEN):
        msg = "Missing YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN secrets for cloud upload."
        print(f"[WARN] {msg} Skipping upload without marking published.")
        log_publish_attempt("youtube", slug, "skipped_missing_oauth", {"reason": msg})
        return {"status": "missing_oauth", "slug": slug, "reason": msg}

    project_dir = get_project_dir(slug)
    (project_dir / "audio").mkdir(parents=True, exist_ok=True)
    (project_dir / "cards").mkdir(parents=True, exist_ok=True)

    # Optional official TMDb API enrichment + multi-backdrop download
    if TMDB_API_KEY and not (
        selected.get("overview") and selected.get("tmdb_id") and selected.get("runtime")
    ):
        details = fetch_tmdb_movie_details(
            str(selected["movie_title"]), int(selected["year"]), selected.get("tmdb_id")
        )
        if details:
            selected.update(details)

    backdrops_dir = project_dir / "backdrops"
    backdrops_dir.mkdir(parents=True, exist_ok=True)
    local_backdrops_dir = ASSETS_DIR / "backdrops" / slug
    if local_backdrops_dir.exists():
        for idx, src_img in enumerate(sorted(local_backdrops_dir.glob("*")), start=1):
            if src_img.is_file() and src_img.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}:
                dest = backdrops_dir / f"bg_{idx:02d}{src_img.suffix.lower()}"
                if not dest.exists():
                    shutil.copy2(src_img, dest)
    if TMDB_API_KEY and selected.get("tmdb_id"):
        urls = fetch_tmdb_backdrops(int(selected["tmdb_id"]), limit=8)
        for idx, b_url in enumerate(urls, start=1):
            dest = backdrops_dir / f"bg_{idx:02d}.jpg"
            if not dest.exists():
                download_official_backdrop(b_url, dest)

    if selected.get("backdrop_url") and not (project_dir / "backdrop.jpg").exists():
        download_official_backdrop(str(selected["backdrop_url"]), project_dir / "backdrop.jpg")

    brief = {
        "slug": slug,
        "channel_niche": CHANNEL_NICHE,
        "movie_title": selected["movie_title"],
        "year": int(selected["year"]),
        "director": selected["director"],
        "studio": selected["studio"],
        "trailer_url": "",
        "sci_fi_subgenre": selected["sci_fi_subgenre"],
        "why_overlooked": selected["why_overlooked"],
        "my_thesis": selected["my_thesis"],
        "my_notes": list(selected.get("my_notes", [])),
        "overview": selected.get("overview", ""),
        "tmdb_rating": selected.get("tmdb_rating", 0),
        **{k: selected[k] for k in PRODUCTION_FACT_KEYS if selected.get(k)},
        "wikipedia": fetch_wikipedia_summary(str(selected["movie_title"]), int(selected["year"])) or {},
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    (project_dir / "brief.json").write_text(json.dumps(brief, indent=2, ensure_ascii=False), encoding="utf-8")

    stage = "script_gen"
    try:
        generate_script(slug=slug, force=True)

        stage = "narration"
        generate_narration(slug=slug, engine="edge")

        stage = "render"
        render_project_video(slug=slug, cloud_mode=True)
        build_youtube_package(slug=slug, cloud_mode=True)

        script_data = json.loads((project_dir / "script.json").read_text(encoding="utf-8"))
        scorecard = script_data.get("scorecard", {})
        gen_source = str(script_data.get("generation_source", "unknown"))

        thumb_backdrop = next(
            (p for p in sorted((project_dir / "backdrops").glob("bg_*")) if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}),
            None,
        )
        if not thumb_backdrop and (project_dir / "backdrop.jpg").exists():
            thumb_backdrop = project_dir / "backdrop.jpg"
        thumbnail_path = render_youtube_thumbnail(
            brief=brief,
            scorecard=scorecard,
            out_path=project_dir / "thumbnail.jpg",
            backdrop_path=thumb_backdrop,
            thumb_hook=script_data.get("thumb_hook"),
        )

        stage = "upload"
        upload_res = upload_video(
            slug=slug,
            title_index=0,
            privacy_status=YT_PRIVACY_STATUS,
            enforce_channel_lock=True,
            thumbnail_path=thumbnail_path,
        )
    except ChannelLockError as exc:
        # upload_video already paused the network and logged the mismatch.
        return {"status": "paused_channel_mismatch", "slug": slug, "reason": str(exc)}
    except Exception as exc:
        status = f"failed_{stage}"
        reason = f"{type(exc).__name__}: {exc}"[:300]
        print(f"[ERROR] {status} for '{slug}': {reason}")
        log_publish_attempt("youtube", slug, status, {"reason": reason})
        return {"status": status, "slug": slug, "reason": reason}

    record_published(
        slug=slug,
        movie_title=selected["movie_title"],
        year=int(selected["year"]),
        video_id=upload_res["video_id"],
        watch_url=upload_res["watch_url"],
        privacy_status=upload_res["privacy_status"],
        title_used=upload_res.get("title_used", ""),
        scorecard_average=scorecard.get("average"),
        verdict=scorecard.get("verdict", ""),
        generation_source=gen_source,
    )
    log_publish_attempt(
        "youtube",
        slug,
        "published",
        {
            "video_id": upload_res["video_id"],
            "watch_url": upload_res["watch_url"],
            "privacy_status": upload_res["privacy_status"],
            "channel_id": upload_res.get("channel_id", YT_CHANNEL_ID),
        },
    )

    selected["status"] = "published" if upload_res["privacy_status"] == "public" else "uploaded_unlisted"
    selected["video_id"] = upload_res["video_id"]
    selected["watch_url"] = upload_res["watch_url"]
    selected["studio_url"] = upload_res["studio_url"]
    selected["last_error"] = None
    selected["updated_at"] = datetime.now(timezone.utc).isoformat()
    save_queue(queue_path, items)

    _stage_media_for_orphan_branch(slug)
    return {
        "status": "published",
        "slug": slug,
        "video_id": upload_res["video_id"],
        "watch_url": upload_res["watch_url"],
    }
