"""YouTube metadata packager: 3 CTR titles, chapters, credits, and tags."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .config import (
    BLOCK_TITLES,
    BRANDING_DIR,
    CHANNEL_NICHE,
    SCORECARD_METRICS,
    SITE_URL,
    get_project_dir,
)


def _format_chapter_ts(seconds: float) -> str:
    """Format seconds as MM:SS (or H:MM:SS) for YouTube chapter timestamps."""
    total = max(0, int(seconds))
    hours, rem = divmod(total, 3600)
    mins, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


def build_youtube_package(slug: str, cloud_mode: bool | None = None) -> Path:
    """Generate youtube_metadata.txt and metadata.json from brief, script, and audio manifest."""
    project_dir = get_project_dir(slug)
    brief = json.loads((project_dir / "brief.json").read_text(encoding="utf-8"))
    script = json.loads((project_dir / "script.json").read_text(encoding="utf-8"))
    manifest = json.loads((project_dir / "audio" / "manifest.json").read_text(encoding="utf-8"))

    channel_name = "Sci-Fi Dossier"
    profile_path = BRANDING_DIR / "channel_profile.json"
    if profile_path.exists():
        profile = json.loads(profile_path.read_text(encoding="utf-8"))
        channel_name = profile.get("channel_name", channel_name)

    # Automatic chapter timestamps from first segment of each block
    chapters: list[tuple[str, str]] = []
    seen_blocks: set[str] = set()
    for seg in manifest.get("segments", []):
        block = seg["block"]
        if block in seen_blocks:
            continue
        seen_blocks.add(block)
        ts = "00:00" if not chapters else _format_chapter_ts(float(seg["start_sec"]))
        seg_script = next((s for s in script.get("segments", []) if s.get("id") == seg.get("id")), {})
        title = seg_script.get("block_title") or seg.get("block_title") or BLOCK_TITLES.get(block, block)
        chapters.append((ts, title))

    title_options: list[str] = script.get("title_options", [])[:3]
    movie_title = brief["movie_title"]
    year = brief["year"]
    director = brief["director"]
    studio = brief["studio"]
    subgenre = brief["sci_fi_subgenre"]
    scorecard = script.get("scorecard", {})
    scores = scorecard.get("scores", {})

    chapters_text = "\n".join(f"{ts} - {label}" for ts, label in chapters)
    score_lines = "\n".join(
        f"- {m}: {float(scores.get(m, 0)):.1f}/10" for m in SCORECARD_METRICS
    )

    is_cloud = cloud_mode if cloud_mode is not None else (not (project_dir / "trailer.mp4").exists())
    visual_notice = (
        f"This video is an original analytical essay in the '{CHANNEL_NICHE}' series, "
        f"combining original commentary, custom HUD graphics, and official TMDb reference stills."
        if is_cloud
        else f"This video is an original analytical essay in the '{CHANNEL_NICHE}' series. "
        f"Brief muted trailer excerpts are used solely as visual reference under fair use commentary."
    )
    sources = "Film data: TMDb. This product uses the TMDB API but is not endorsed or certified by TMDB."
    wiki_url = (brief.get("wikipedia") or {}).get("url", "")
    if wiki_url:
        sources += f"\nBackground reference: Wikipedia (CC BY-SA 4.0), {wiki_url}"
    catalog_line = f"\nExplore our full sci-fi dossier catalog: {SITE_URL}\n" if SITE_URL else ""

    custom_desc = str(script.get("custom_description") or "").strip()
    if custom_desc:
        description = (
            custom_desc.replace("{chapters}", chapters_text).replace("{scorecard}", score_lines)
        )
    else:
        description = (
            f"{movie_title} ({year}) is one of the most overlooked {subgenre} films in modern sci-fi — "
            f"and its central concept deserves a closer look.\n\n"
            f"In this spoiler-conscious breakdown on {channel_name}, we examine why {movie_title} slipped "
            f"under the radar on release, dissect its speculative mechanics, and evaluate how director "
            f"{director}'s craft holds up today.{catalog_line}\n"
            f"CHAPTERS\n{chapters_text}\n\n"
            f"SCI-FI SCORECARD ({movie_title})\n"
            f"{score_lines}\n"
            f"Final Verdict: {scorecard.get('verdict', 'Hidden Gem')} "
            f"(Overall {scorecard.get('average', 8.0)}/10)\n\n"
            f"FILM CREDITS\n"
            f"Title: {movie_title} ({year})\n"
            f"Director: {director}\n"
            f"Studio / Distributor: {studio}\n\n"
            f"TRANSFORMATIVE COMMENTARY NOTICE\n"
            f"{visual_notice}\n\n"
            f"SOURCES\n{sources}\n\n"
            f"#SciFiMovies #UnderratedSciFi #MindBendingMovies #{slug.replace('-', '')}"
        )

    custom_tags = script.get("custom_tags")
    if isinstance(custom_tags, list) and custom_tags:
        tags = [str(t).strip() for t in custom_tags if str(t).strip()]
    else:
        tags = [
            movie_title,
            f"{movie_title} {year}",
            f"{movie_title} explained",
            f"{movie_title} review",
            f"{movie_title} analysis",
            "underrated sci-fi movies",
            "mind-bending sci-fi thrillers",
            "overlooked sci-fi",
            subgenre,
            f"{director} movies",
            "sci-fi video essay",
            "hidden gem sci-fi",
        ]

    txt_content = (
        "=== 3 HIGH-CTR ENGLISH TITLE OPTIONS ===\n"
        + "\n".join(f"{i}. {t}" for i, t in enumerate(title_options, start=1))
        + "\n\n=== YOUTUBE DESCRIPTION ===\n"
        + description
        + "\n\n=== TAGS ===\n"
        + ", ".join(tags)
        + "\n"
    )

    txt_path = project_dir / "youtube_metadata.txt"
    txt_path.write_text(txt_content, encoding="utf-8")

    metadata_json: dict[str, Any] = {
        "slug": slug,
        "title_options": title_options,
        "description": description,
        "tags": tags,
        "category_id": "1",  # Film & Animation
        "default_language": "en",
        "chapters": [{"timestamp": ts, "title": lbl} for ts, lbl in chapters],
    }
    (project_dir / "metadata.json").write_text(
        json.dumps(metadata_json, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print(f"Generated YouTube metadata package: {txt_path}")
    return txt_path
