"""Project initialization and official trailer ingestion via yt-dlp."""

from __future__ import annotations

import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import (
    CHANNEL_NICHE,
    ensure_base_dirs,
    find_yt_dlp,
    get_project_dir,
    probe_media_duration,
    slugify,
)


def _prompt_non_empty(label: str, default: str = "") -> str:
    """Prompt interactively until a non-empty value (or default) is entered."""
    while True:
        suffix = f" [{default}]" if default else ""
        val = input(f"{label}{suffix}: ").strip()
        if val:
            return val
        if default:
            return default
        print("This field is required.")


def _prompt_notes(existing: list[str] | None = None) -> list[str]:
    """Prompt interactively for 3 to 5 personal analytical notes."""
    if existing:
        return existing[:5]
    print("Enter 3 to 5 personal observations/notes about the movie (press Enter on empty line after 3+):")
    notes: list[str] = []
    while len(notes) < 5:
        item = input(f"  Note {len(notes) + 1}: ").strip()
        if not item:
            if len(notes) >= 3:
                break
            print(f"Please provide at least 3 notes (currently {len(notes)}).")
            continue
        notes.append(item)
    return notes


def download_trailer(
    trailer_url: str,
    output_path: Path,
    search_query: str | None = None,
) -> Path:
    """Download the official movie trailer in MP4 (<=1080p) using yt-dlp."""
    yt_dlp_cmd = find_yt_dlp()
    if not yt_dlp_cmd:
        raise RuntimeError(
            "yt-dlp is not installed or not available in the active Python environment. "
            "Run `pip install -r requirements.txt`."
        )

    target = trailer_url.strip()
    is_search = False
    if not target:
        if not search_query:
            raise ValueError("Neither trailer_url nor search_query was provided.")
        target = f"ytsearch1:{search_query.strip()}"
        is_search = True

    output_path.parent.mkdir(parents=True, exist_ok=True)
    if output_path.exists():
        output_path.unlink()

    format_selector = (
        "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/"
        "best[height<=1080][ext=mp4]/best[height<=1080]/best"
    )
    cmd = [
        *yt_dlp_cmd,
        "--no-playlist",
        "-f",
        format_selector,
        "--merge-output-format",
        "mp4",
    ]
    if is_search:
        cmd.extend(["--match-filter", "duration < 240"])
    cmd.extend(["-o", str(output_path), target])

    print(f"Downloading trailer via yt-dlp ({'auto-search' if is_search else 'URL'}) -> {output_path}")
    proc = subprocess.run(cmd, check=False)
    if proc.returncode != 0 or not output_path.exists():
        raise RuntimeError(f"yt-dlp failed to download trailer from {target} (exit code {proc.returncode}).")

    duration = probe_media_duration(output_path)
    print(f"Trailer downloaded successfully ({duration:.1f}s): {output_path}")
    return output_path


def init_project(
    slug: str | None = None,
    movie_title: str | None = None,
    year: int | None = None,
    director: str | None = None,
    studio: str | None = None,
    trailer_url: str | None = None,
    sci_fi_subgenre: str | None = None,
    why_overlooked: str | None = None,
    my_thesis: str | None = None,
    my_notes: list[str] | None = None,
    skip_download: bool = False,
    auto_search_trailer: bool = False,
) -> Path:
    """Create projects/<slug>/brief.json and optionally download trailer.mp4."""
    ensure_base_dirs()

    movie_title = movie_title or _prompt_non_empty("Movie title (English)")
    resolved_slug = slugify(slug or movie_title)
    if year is None:
        year = int(_prompt_non_empty("Release year (e.g. 2013)"))
    director = director or _prompt_non_empty("Director")
    studio = studio or _prompt_non_empty("Studio / Distributor")
    trailer_url = trailer_url if trailer_url is not None else input("Official trailer URL (YouTube): ").strip()
    sci_fi_subgenre = sci_fi_subgenre or _prompt_non_empty(
        "Sci-fi subgenre (e.g. time loop, AI thriller, dystopia, space isolation)"
    )
    why_overlooked = why_overlooked or _prompt_non_empty("Why was it overlooked at release?")
    my_thesis = my_thesis or _prompt_non_empty("Your central thesis on why it works")
    notes_list = _prompt_notes(my_notes)

    project_dir = get_project_dir(resolved_slug)
    (project_dir / "audio").mkdir(parents=True, exist_ok=True)
    (project_dir / "cards").mkdir(parents=True, exist_ok=True)

    brief: dict[str, Any] = {
        "slug": resolved_slug,
        "channel_niche": CHANNEL_NICHE,
        "movie_title": movie_title,
        "year": year,
        "director": director,
        "studio": studio,
        "trailer_url": trailer_url,
        "sci_fi_subgenre": sci_fi_subgenre,
        "why_overlooked": why_overlooked,
        "my_thesis": my_thesis,
        "my_notes": notes_list,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }

    brief_path = project_dir / "brief.json"
    brief_path.write_text(json.dumps(brief, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Created project brief: {brief_path}")

    trailer_path = project_dir / "trailer.mp4"
    if not skip_download:
        if trailer_url:
            download_trailer(trailer_url, trailer_path)
        elif auto_search_trailer:
            search_q = f"{movie_title} {year} official trailer"
            download_trailer("", trailer_path, search_query=search_q)
        else:
            print("[INFO] No trailer_url provided. Place trailer.mp4 manually before rendering.")
    else:
        print("[INFO] Skipped trailer download (--skip-download).")

    return brief_path
