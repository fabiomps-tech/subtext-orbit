"""Resumable, idempotent batch orchestrator for queue.json movie pipelines."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .audio_gen import generate_narration
from .config import BASE_DIR, PROJECTS_DIR, ensure_base_dirs, get_project_dir, slugify
from .ingest import init_project
from .packager import build_youtube_package
from .renderer import render_project_video
from .script_gen import generate_script
from .uploader import upload_unlisted

DEFAULT_QUEUE_PATH = BASE_DIR / "queue.json"
STAGE_ORDER = ["init", "script", "render", "upload-unlisted"]


def _resolve_queue_path(queue_path: Path | str | None) -> Path:
    """Resolve queue file path relative to project root when needed."""
    if queue_path is None:
        return DEFAULT_QUEUE_PATH
    p = Path(queue_path)
    return p if p.is_absolute() else (BASE_DIR / p)


def load_queue(queue_path: Path | str | None = None) -> list[dict[str, Any]]:
    """Load and validate a queue JSON list."""
    path = _resolve_queue_path(queue_path)
    if not path.exists():
        raise FileNotFoundError(
            f"Queue file not found: {path}. Copy queue.example.json to queue.json first."
        )
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError(f"Queue file must contain a JSON array of movie items: {path}")
    return data


def save_queue(queue_path: Path | str | None, items: list[dict[str, Any]]) -> Path:
    """Persist queue JSON cleanly with UTF-8 encoding."""
    path = _resolve_queue_path(queue_path)
    path.write_text(json.dumps(items, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def _disk_readiness(slug: str) -> str:
    """Summarize existing project artifacts on disk as B/T/S/V flags."""
    pdir = get_project_dir(slug)
    flags = [
        "B" if (pdir / "brief.json").exists() else "-",
        "T" if (pdir / "trailer.mp4").exists() else "-",
        "S" if (pdir / "script.json").exists() else "-",
        "V" if ((pdir / "final_video.mp4").exists() and (pdir / "metadata.json").exists()) else "-",
    ]
    return "".join(flags)


def list_queue(queue_path: Path | str | None = None) -> None:
    """Print formatted queue status table with on-disk readiness flags."""
    path = _resolve_queue_path(queue_path)
    items = load_queue(path)
    print(f"\n=== BATCH QUEUE ({path}) ===")
    print("Disk flags: B=brief.json, T=trailer.mp4, S=script.json, V=final_video.mp4+metadata.json\n")
    header = f"{'#':<3} {'Slug':<22} {'Movie Title':<24} {'Year':<6} {'Enabled':<8} {'Status':<18} {'Disk':<6}"
    print(header)
    print("-" * len(header))
    for idx, item in enumerate(items, start=1):
        title = str(item.get("movie_title", "Untitled"))
        slug = slugify(item.get("slug") or title)
        year = str(item.get("year", ""))
        enabled = "yes" if item.get("enabled", True) else "no"
        status = str(item.get("status", "pending"))
        disk = _disk_readiness(slug)
        print(f"{idx:<3} {slug[:21]:<22} {title[:23]:<24} {year:<6} {enabled:<8} {status:<18} {disk:<6}")
    print()


def reset_queue_item(queue_path: Path | str | None, slug: str) -> bool:
    """Reset a queue item's status to 'pending' and clear last_error."""
    path = _resolve_queue_path(queue_path)
    items = load_queue(path)
    target_slug = slugify(slug)
    for item in items:
        item_slug = slugify(item.get("slug") or item.get("movie_title", ""))
        if item_slug == target_slug:
            item["slug"] = item_slug
            item["status"] = "pending"
            item["last_error"] = None
            item["updated_at"] = datetime.now(timezone.utc).isoformat()
            save_queue(path, items)
            print(f"Reset queue item '{item_slug}' to status='pending' in {path}")
            return True
    raise ValueError(f"Slug '{target_slug}' not found in {path}")


def _stage_is_complete(stage: str, slug: str, item: dict[str, Any]) -> bool:
    """Check whether a stage has already produced its outputs."""
    pdir = get_project_dir(slug)
    if stage == "init":
        return (pdir / "brief.json").exists() and (pdir / "trailer.mp4").exists()
    if stage == "script":
        return (pdir / "script.json").exists()
    if stage == "render":
        return (pdir / "final_video.mp4").exists() and (pdir / "metadata.json").exists()
    if stage == "upload-unlisted":
        return item.get("status") == "uploaded_unlisted" and bool(item.get("video_id"))
    return False


def _execute_stage(
    stage: str,
    slug: str,
    item: dict[str, Any],
    *,
    tts_engine: str,
    music_path: str | None,
    model: str | None,
    title_index: int,
    client_secrets: str | None,
    force: bool,
    auto_search_trailer: bool,
) -> dict[str, Any] | None:
    """Run a single pipeline stage for a queue item."""
    if stage == "init":
        init_project(
            slug=slug,
            movie_title=item["movie_title"],
            year=int(item["year"]),
            director=item["director"],
            studio=item["studio"],
            trailer_url=str(item.get("trailer_url", "") or ""),
            sci_fi_subgenre=item["sci_fi_subgenre"],
            why_overlooked=item["why_overlooked"],
            my_thesis=item["my_thesis"],
            my_notes=list(item.get("my_notes", [])),
            skip_download=False,
            auto_search_trailer=auto_search_trailer,
        )
        return None

    if stage == "script":
        generate_script(slug=slug, model=model, force=force)
        return None

    if stage == "render":
        generate_narration(slug=slug, engine=tts_engine)
        render_project_video(slug=slug, music_path=music_path, skip_cards=False)
        build_youtube_package(slug=slug)
        return None

    if stage == "upload-unlisted":
        return upload_unlisted(
            slug=slug,
            title_index=title_index,
            client_secrets=client_secrets,
        )

    raise ValueError(f"Unknown stage: {stage}")


def run_batch(
    queue_path: Path | str | None = DEFAULT_QUEUE_PATH,
    until: str = "render",
    limit: int | None = None,
    only_slug: str | None = None,
    tts_engine: str = "auto",
    music_path: str | None = None,
    model: str | None = None,
    title_index: int = 0,
    client_secrets: str | None = None,
    dry_run: bool = False,
    force: bool = False,
    continue_on_error: bool = True,
    auto_search_trailer: bool = True,
) -> dict[str, Any]:
    """Execute the automated dark-channel pipeline across queued movies."""
    if until not in STAGE_ORDER:
        raise ValueError(f"Invalid --until stage '{until}'. Must be one of: {', '.join(STAGE_ORDER)}")

    ensure_base_dirs()
    resolved_queue = _resolve_queue_path(queue_path)
    items = load_queue(resolved_queue)
    target_stages = STAGE_ORDER[: STAGE_ORDER.index(until) + 1]
    target_slug = slugify(only_slug) if only_slug else None

    eligible: list[dict[str, Any]] = []
    for item in items:
        item_slug = slugify(item.get("slug") or item.get("movie_title", ""))
        if target_slug and item_slug != target_slug:
            continue
        if not target_slug and not item.get("enabled", True):
            continue
        eligible.append(item)
        if limit is not None and len(eligible) >= limit:
            break

    if target_slug and not eligible:
        raise ValueError(f"Slug '{target_slug}' not found in {resolved_queue}")

    stage_status_map = {
        "init": "initialized",
        "script": "script_ready",
        "render": "rendered",
        "upload-unlisted": "uploaded_unlisted",
    }

    report_items: list[dict[str, Any]] = []
    print(
        f"\n=== BATCH PIPELINE ({'DRY RUN' if dry_run else 'EXECUTION'}) | "
        f"until={until} | items={len(eligible)} ==="
    )

    for item in eligible:
        slug = slugify(item.get("slug") or item["movie_title"])
        item["slug"] = slug

        planned_stages: list[str] = []
        skipped_stages: list[str] = []
        for st in target_stages:
            if not force and _stage_is_complete(st, slug, item):
                skipped_stages.append(st)
            else:
                planned_stages.append(st)

        print(f"\n[{slug}] {item['movie_title']} ({item['year']})")
        print(f"  Skip: {skipped_stages or 'none'} | Run: {planned_stages or 'none (already complete)'}")

        if dry_run:
            report_items.append(
                {
                    "slug": slug,
                    "title": item["movie_title"],
                    "skipped_stages": skipped_stages,
                    "planned_stages": planned_stages,
                    "outcome": "dry_run",
                }
            )
            continue

        ran_stages: list[str] = []
        outcome = "skipped_all" if not planned_stages else "completed"
        error_msg: str | None = None

        try:
            for st in planned_stages:
                print(f"  -> Running stage '{st}' for {slug}...")
                result = _execute_stage(
                    st,
                    slug,
                    item,
                    tts_engine=tts_engine,
                    music_path=music_path,
                    model=model,
                    title_index=title_index,
                    client_secrets=client_secrets,
                    force=force,
                    auto_search_trailer=auto_search_trailer,
                )
                ran_stages.append(st)
                item["status"] = stage_status_map[st]
                item["last_error"] = None
                item["updated_at"] = datetime.now(timezone.utc).isoformat()
                if st == "upload-unlisted" and isinstance(result, dict):
                    item["video_id"] = result.get("video_id")
                    item["watch_url"] = result.get("watch_url")
                    item["studio_url"] = result.get("studio_url")
                save_queue(resolved_queue, items)
        except Exception as exc:
            outcome = "failed"
            error_msg = str(exc)
            item["status"] = "failed"
            item["last_error"] = error_msg
            item["updated_at"] = datetime.now(timezone.utc).isoformat()
            save_queue(resolved_queue, items)
            print(f"  [ERROR] Stage failed for {slug}: {error_msg}")
            if not continue_on_error:
                report_items.append(
                    {
                        "slug": slug,
                        "title": item["movie_title"],
                        "skipped_stages": skipped_stages,
                        "ran_stages": ran_stages,
                        "outcome": outcome,
                        "error": error_msg,
                    }
                )
                raise

        report_items.append(
            {
                "slug": slug,
                "title": item["movie_title"],
                "skipped_stages": skipped_stages,
                "ran_stages": ran_stages,
                "outcome": outcome,
                "status": item.get("status"),
                "error": error_msg,
            }
        )

    summary = {
        "queue_file": str(resolved_queue),
        "until": until,
        "dry_run": dry_run,
        "processed_count": len(report_items),
        "completed_count": sum(1 for r in report_items if r["outcome"] in {"completed", "skipped_all"}),
        "failed_count": sum(1 for r in report_items if r["outcome"] == "failed"),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "items": report_items,
    }

    if not dry_run:
        report_path = PROJECTS_DIR / "batch_report.json"
        report_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"\nSaved batch report: {report_path}")

    print("\n=== BATCH SUMMARY ===")
    for r in report_items:
        print(f"  - {r['slug']}: outcome={r['outcome']} | ran={r.get('ran_stages', r.get('planned_stages', []))} | skipped={r['skipped_stages']}")

    return summary
