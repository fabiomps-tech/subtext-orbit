"""Official TMDb catalog enrichment and static GitHub Pages showcase builder."""

from __future__ import annotations

import html
import json
import re
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.error import URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from .config import (
    BASE_DIR,
    BRANDING_DIR,
    CHANNEL_NICHE,
    MIN_PENDING_QUEUE,
    SITE_DIR,
    SITE_URL,
    TMDB_API_KEY,
    YT_CHANNEL_ID,
    ensure_base_dirs,
    slugify,
)
from .state import load_published, load_social_log

DEFAULT_QUEUE_PATH = BASE_DIR / "queue.json"


def _load_queue_items(queue_path: Path | str | None) -> tuple[Path, list[dict[str, Any]]]:
    p = Path(queue_path) if queue_path else DEFAULT_QUEUE_PATH
    if not p.is_absolute():
        p = BASE_DIR / p
    if not p.exists():
        raise FileNotFoundError(f"Queue file not found: {p}")
    return p, json.loads(p.read_text(encoding="utf-8"))

BRT_TZ = timezone(timedelta(hours=-3))
TMDB_API_BASE = "https://api.themoviedb.org/3"
TMDB_IMAGE_BASE = "https://image.tmdb.org/t/p/w1280"


def _tmdb_get(endpoint: str, params: dict[str, Any]) -> dict[str, Any] | None:
    """Query TMDb API v3 using official API key."""
    if not TMDB_API_KEY:
        return None
    query = dict(params)
    query["api_key"] = TMDB_API_KEY
    url = f"{TMDB_API_BASE}{endpoint}?{urlencode(query)}"
    req = Request(url, headers={"Accept": "application/json"}, method="GET")
    try:
        with urlopen(req, timeout=15) as resp:
            if resp.status == 200:
                return json.loads(resp.read().decode("utf-8"))
    except (URLError, OSError, json.JSONDecodeError) as exc:
        print(f"[WARN] TMDb API request failed ({endpoint}): {exc}")
    return None


def _extract_production_facts(detail: dict[str, Any]) -> dict[str, Any]:
    """Map a /movie/{id} payload (credits, keywords, recommendations) to compact brief fields."""
    credits = detail.get("credits") or {}
    crew = credits.get("crew") or []

    def crew_name(*jobs: str) -> str:
        for job in jobs:
            for member in crew:
                if member.get("job") == job and member.get("name"):
                    return str(member["name"]).strip()
        return ""

    cast = sorted(credits.get("cast") or [], key=lambda c: c.get("order", 999))
    recommendations = (detail.get("recommendations") or {}).get("results") or []
    # Stable sort: science-fiction recommendations first, TMDb order otherwise.
    recommendations = sorted(recommendations, key=lambda r: 878 not in (r.get("genre_ids") or []))
    own_title = str(detail.get("title", "")).strip().lower()
    similar: list[str] = []
    for rec in recommendations:
        name = str(rec.get("title") or "").strip()
        if name and name.lower() != own_title and name not in similar:
            similar.append(name)

    return {
        "runtime": int(detail.get("runtime") or 0),
        "tagline": str(detail.get("tagline") or "").strip(),
        "budget": int(detail.get("budget") or 0),
        "revenue": int(detail.get("revenue") or 0),
        "cast": [
            {"name": str(c["name"]).strip(), "character": str(c.get("character") or "").strip()}
            for c in cast
            if c.get("name")
        ][:4],
        "cinematographer": crew_name("Director of Photography", "Cinematography"),
        "composer": crew_name("Original Music Composer", "Music"),
        "keywords": [
            str(k["name"]).strip() for k in ((detail.get("keywords") or {}).get("keywords") or []) if k.get("name")
        ][:6],
        "similar_titles": similar[:3],
    }


def fetch_tmdb_movie_details(title: str, year: int, tmdb_id: int | None = None) -> dict[str, Any] | None:
    """Return official TMDb metadata plus production facts; empty values are omitted."""
    if not TMDB_API_KEY:
        return None
    if not tmdb_id:
        res = _tmdb_get(
            "/search/movie",
            {"query": title, "year": year, "include_adult": "false", "language": "en-US"},
        )
        results = (res or {}).get("results") or []
        if not results:
            return None
        tmdb_id = int(results[0]["id"])

    detail = _tmdb_get(
        f"/movie/{tmdb_id}",
        {"append_to_response": "credits,keywords,recommendations", "language": "en-US"},
    )
    if not detail:
        return None
    backdrop_path = detail.get("backdrop_path") or ""
    poster_path = detail.get("poster_path") or ""
    facts = {
        "tmdb_id": tmdb_id,
        "overview": str(detail.get("overview") or "").strip(),
        "tmdb_rating": round(float(detail.get("vote_average") or 0.0), 1),
        "backdrop_url": f"{TMDB_IMAGE_BASE}{backdrop_path}" if backdrop_path else "",
        "poster_url": f"https://image.tmdb.org/t/p/w500{poster_path}" if poster_path else "",
        **_extract_production_facts(detail),
    }
    return {k: v for k, v in facts.items() if v}


def fetch_wikipedia_summary(title: str, year: int) -> dict[str, str] | None:
    """Return {'extract', 'url'} for the film's English Wikipedia page, or None on any miss."""
    for candidate in (f"{title} ({year} film)", f"{title} (film)", title):
        page = quote(candidate.replace(" ", "_"), safe="")
        req = Request(
            f"https://en.wikipedia.org/api/rest_v1/page/summary/{page}",
            headers={"Accept": "application/json", "User-Agent": "SubtextOrbitPipeline/1.0"},
            method="GET",
        )
        try:
            with urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except (OSError, ValueError):
            continue
        extract = str(data.get("extract") or "").strip()
        # Guard against same-name novels, songs and other films.
        is_film = re.search(rf"\b{year}\b", extract) and re.search(r"\bfilm\b", extract, re.IGNORECASE)
        if data.get("type") == "standard" and is_film:
            url = ((data.get("content_urls") or {}).get("desktop") or {}).get("page", "")
            return {"extract": extract, "url": str(url)}
    return None


def fetch_tmdb_backdrops(tmdb_id: int, limit: int = 8) -> list[str]:
    """Fetch up to `limit` distinct official widescreen backdrop URLs from TMDb API."""
    if not (TMDB_API_KEY and tmdb_id):
        return []
    res = _tmdb_get(f"/movie/{tmdb_id}/images", {"include_image_language": "en,null"})
    backdrops = (res or {}).get("backdrops") or []
    urls: list[str] = []
    seen: set[str] = set()
    for b in backdrops:
        fp = b.get("file_path") or ""
        aspect = float(b.get("aspect_ratio") or 0.0)
        if not fp or fp in seen or (aspect and aspect < 1.5):
            continue
        seen.add(fp)
        urls.append(f"{TMDB_IMAGE_BASE}{fp}")
        if len(urls) >= limit:
            break
    return urls


def download_official_backdrop(backdrop_url: str, out_path: Path) -> Path | None:
    """Download an official TMDb backdrop image to disk."""
    if not backdrop_url:
        return None
    req = Request(backdrop_url, headers={"User-Agent": "SubtextOrbitPipeline/1.0"}, method="GET")
    try:
        with urlopen(req, timeout=20) as resp:
            if resp.status == 200:
                out_path.parent.mkdir(parents=True, exist_ok=True)
                out_path.write_bytes(resp.read())
                return out_path
    except (URLError, OSError) as exc:
        print(f"[WARN] Failed to download backdrop {backdrop_url}: {exc}")
    return None


def _enrich_queue_with_tmdb(items: list[dict[str, Any]]) -> bool:
    """Enrich pending queue items with official TMDb metadata when TMDB_API_KEY is set."""
    if not TMDB_API_KEY:
        return False
    changed = False
    for item in items:
        if item.get("status") in {"published", "uploaded_unlisted"}:
            continue
        if item.get("tmdb_id") and item.get("overview") and item.get("runtime"):
            continue
        details = fetch_tmdb_movie_details(
            str(item.get("movie_title", "")), int(item.get("year", 2010)), item.get("tmdb_id")
        )
        if details:
            if any(item.get(k) != v for k, v in details.items()):
                item.update(details)
                changed = True
    return changed


def _infer_scifi_subgenre(genre_names: list[str]) -> str:
    """Map secondary TMDb genres alongside Science Fiction to a channel-aligned subgenre label."""
    lowered = {g.lower() for g in genre_names}
    if "mystery" in lowered and "thriller" in lowered:
        return "mind-bending sci-fi mystery"
    if "horror" in lowered:
        return "cosmic sci-fi horror"
    if "mystery" in lowered:
        return "speculative mystery thriller"
    if "thriller" in lowered:
        return "high-concept sci-fi thriller"
    if "drama" in lowered:
        return "cerebral sci-fi drama"
    return "underrated sci-fi thriller"


def _factual_notes(detail: dict[str, Any], crew: list[dict[str, Any]], genre_names: list[str]) -> list[str]:
    """Build notes for auto-discovered films from verifiable TMDb credits only."""
    def names(*jobs: str) -> str:
        found = list(dict.fromkeys(str(c["name"]) for c in crew if c.get("job") in jobs and c.get("name")))
        return " and ".join(found[:2])

    notes: list[str] = []
    if writers := names("Screenplay", "Writer"):
        notes.append(f"The screenplay is credited to {writers}.")
    if source := names("Novel", "Short Story", "Book", "Comic Book"):
        notes.append(f"It adapts earlier work by {source}.")
    if editor := names("Editor"):
        notes.append(f"The editing, credited to {editor}, sets how quickly the rules reach the audience.")
    if designer := names("Production Design"):
        notes.append(f"Its physical world was designed by {designer}.")
    others = [g.lower() for g in genre_names if g and g != "Science Fiction"]
    if others:
        notes.append(f"TMDb files it under {' and '.join(others[:2])} as well as science fiction.")
    countries = [str(c.get("name")) for c in (detail.get("production_countries") or []) if c.get("name")]
    if countries:
        notes.append(f"The production is credited to {' and '.join(countries[:2])}.")
    return notes[:4]


def discover_underrated_scifi_tmdb(
    existing_slugs: set[str],
    existing_tmdb_ids: set[int],
    needed: int = 3,
) -> list[dict[str, Any]]:
    """Auto-discover overlooked, high-rated sci-fi films via official TMDb /discover/movie API."""
    if not TMDB_API_KEY or needed <= 0:
        return []

    discovered: list[dict[str, Any]] = []
    for page in range(1, 16):
        if len(discovered) >= needed:
            break
        payload = _tmdb_get(
            "/discover/movie",
            {
                "with_genres": "878",
                "sort_by": "vote_average.desc",
                "vote_count.gte": "150",
                "vote_count.lte": "4500",
                "vote_average.gte": "6.8",
                "with_original_language": "en",
                "primary_release_date.gte": "1975-01-01",
                "primary_release_date.lte": "2024-12-31",
                "include_adult": "false",
                "page": str(page),
            },
        )
        results = (payload or {}).get("results") or []
        if not results:
            break

        for row in results:
            if len(discovered) >= needed:
                break
            tmdb_id = int(row.get("id") or 0)
            if not tmdb_id or tmdb_id in existing_tmdb_ids:
                continue
            backdrop_path = str(row.get("backdrop_path") or "").strip()
            movie_title = str(row.get("title") or "").strip()
            overview = str(row.get("overview") or "").strip()
            release_date = str(row.get("release_date") or "")
            if not backdrop_path or not movie_title or not overview or not release_date[:4].isdigit():
                continue

            year = int(release_date[:4])
            slug = slugify(movie_title)
            if slug in existing_slugs:
                slug = f"{slug}-{year}"
            if not slug or slug in existing_slugs:
                continue

            detail = _tmdb_get(
                f"/movie/{tmdb_id}",
                {"append_to_response": "credits,keywords,recommendations", "language": "en-US"},
            )
            if not detail:
                continue
            facts = _extract_production_facts(detail)
            crew = (detail.get("credits") or {}).get("crew") or []
            director = next(
                (str(c.get("name")).strip() for c in crew if c.get("job") == "Director" and c.get("name")),
                "Independent Filmmaker",
            )
            companies = detail.get("production_companies") or []
            studio = str(companies[0].get("name")).strip() if companies and companies[0].get("name") else "Independent Studio"
            genre_names = [str(g.get("name", "")) for g in (detail.get("genres") or [])]
            subgenre = _infer_scifi_subgenre(genre_names)

            vote_avg = round(float(row.get("vote_average") or 7.0), 1)
            vote_cnt = int(row.get("vote_count") or 0)
            poster_path = str(row.get("poster_path") or "").strip()

            discovered.append(
                {
                    "slug": slug,
                    "movie_title": movie_title,
                    "year": year,
                    "director": director,
                    "studio": studio,
                    "trailer_url": "",
                    "sci_fi_subgenre": subgenre,
                    "why_overlooked": (
                        f"It holds a {vote_avg} out of 10 average on TMDb, but from only {vote_cnt:,} ratings, "
                        f"a small audience next to the genre's best-known titles."
                    ),
                    "my_thesis": (
                        f"{movie_title} is worth judging by how far it follows its own premise, "
                        f"not by how loudly it was sold."
                    ),
                    "my_notes": _factual_notes(detail, crew, genre_names),
                    "enabled": True,
                    "status": "pending",
                    "tmdb_id": tmdb_id,
                    "overview": overview,
                    "tmdb_rating": vote_avg,
                    "backdrop_url": f"{TMDB_IMAGE_BASE}{backdrop_path}",
                    "poster_url": f"https://image.tmdb.org/t/p/w500{poster_path}" if poster_path else "",
                    **{k: v for k, v in facts.items() if v},
                }
            )
            existing_slugs.add(slug)
            existing_tmdb_ids.add(tmdb_id)

    return discovered


def refresh_catalog_and_build_site(queue_path: Path | str | None = DEFAULT_QUEUE_PATH) -> Path:
    """Enrich queue via official TMDb API (if configured) and build static GitHub Pages site in site/."""
    ensure_base_dirs()
    resolved_q, items = _load_queue_items(queue_path)
    queue_changed = _enrich_queue_with_tmdb(items)

    pending_count = sum(
        1
        for item in items
        if item.get("enabled", True) and str(item.get("status", "pending")).lower() == "pending"
    )
    if pending_count < MIN_PENDING_QUEUE and TMDB_API_KEY:
        existing_slugs = {slugify(str(i.get("slug") or i.get("movie_title") or "")) for i in items}
        existing_slugs |= {str(p.get("slug")) for p in load_published().get("items", [])}
        existing_tmdb_ids = {int(i["tmdb_id"]) for i in items if i.get("tmdb_id")}
        added = discover_underrated_scifi_tmdb(
            existing_slugs=existing_slugs,
            existing_tmdb_ids=existing_tmdb_ids,
            needed=max(MIN_PENDING_QUEUE - pending_count, 3),
        )
        if added:
            items.extend(added)
            queue_changed = True
            print(f"[INFO] Auto-discovered {len(added)} underrated sci-fi titles via TMDb.")

    if queue_changed:
        resolved_q.write_text(json.dumps(items, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    published_data = load_published()
    published_items = published_data.get("items", [])
    social_log = load_social_log()

    profile = {}
    profile_path = BRANDING_DIR / "channel_profile.json"
    if profile_path.exists():
        profile = json.loads(profile_path.read_text(encoding="utf-8"))

    channel_name = str(profile.get("channel_name", "Subtext Orbit"))
    handle = str(profile.get("handle", "@subtextorbit"))
    about = str(profile.get("about_description", f"Video essays on {CHANNEL_NICHE}."))
    channel_url = f"https://www.youtube.com/channel/{YT_CHANNEL_ID}" if YT_CHANNEL_ID else "https://www.youtube.com/"

    SITE_DIR.mkdir(parents=True, exist_ok=True)
    site_assets = SITE_DIR / "assets"
    site_assets.mkdir(parents=True, exist_ok=True)
    for asset_name in ("avatar.png", "banner.png", "hero_backdrop.png"):
        src_asset = BRANDING_DIR / asset_name
        if src_asset.exists():
            shutil.copy2(src_asset, site_assets / asset_name)

    favicon_svg = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
  <rect width="64" height="64" rx="14" fill="#0B0F17"/>
  <circle cx="32" cy="32" r="24" fill="none" stroke="#38BDF8" stroke-width="2.5"/>
  <path d="M13 21 A22 22 0 0 1 51 21" fill="none" stroke="#F59E0B" stroke-width="3" stroke-linecap="round"/>
  <text x="32" y="39" text-anchor="middle" font-family="system-ui,sans-serif" font-weight="800" font-size="20" fill="#F1F5F9" letter-spacing="1">SO</text>
</svg>
"""
    (SITE_DIR / "favicon.svg").write_text(favicon_svg, encoding="utf-8")

    updated_brt = datetime.now(BRT_TZ).strftime("%Y-%m-%d %H:%M BRT")

    queue_by_slug = {slugify(i.get("slug") or i.get("movie_title", "")): i for i in items}
    pub_cards_html: list[str] = []
    for p in reversed(published_items):
        pslug = str(p.get("slug", ""))
        qmatch = queue_by_slug.get(pslug, {})
        b_url = str(p.get("backdrop_url") or qmatch.get("backdrop_url") or "").strip()
        thumb_html = (
            f'<div class="card-thumb" style="background-image: linear-gradient(180deg, rgba(11,15,23,0.12) 0%, rgba(17,24,39,0.92) 100%), url(\'{html.escape(b_url)}\');"></div>'
            if b_url
            else ""
        )
        title_esc = html.escape(f"{p.get('movie_title', '')} ({p.get('year', '')})")
        watch_url = html.escape(str(p.get("watch_url", "#")))
        verdict = html.escape(str(p.get("verdict") or "Hidden Gem"))
        avg = p.get("scorecard_average")
        score_val = float(avg) if avg is not None else 8.8
        score_pct = max(0, min(100, int(round(score_val * 10))))
        score_badge = f"{score_val:.1f} / 10"
        pub_cards_html.append(
            f"""
            <article class="card published">
              {thumb_html}
              <div class="badge-row">
                <span class="badge cyan">{verdict}</span>
                <span class="badge amber">{score_badge}</span>
              </div>
              <h3>{title_esc}</h3>
              <div class="meter-track"><div class="meter-fill" style="width:{score_pct}%"></div></div>
              <p class="meta">Published {html.escape(str(p.get('published_date_brt', '')))}</p>
              <a class="btn" href="{watch_url}" target="_blank" rel="noopener">Watch Dossier on YouTube</a>
            </article>
            """
        )

    if not pub_cards_html:
        pub_cards_html.append(
            '<div class="empty"><strong>First Automated Render Imminent.</strong> Once our daily pipeline publishes the opening dossier, it will lock in here with its full Scorecard and direct YouTube link.</div>'
        )

    published_slugs = {p.get("slug") for p in published_items}
    queue_cards_html: list[str] = []
    subgenres_seen: list[str] = []
    upcoming_count = 0
    for item in items:
        slug = slugify(item.get("slug") or item.get("movie_title", ""))
        if slug in published_slugs or not item.get("enabled", True):
            continue
        upcoming_count += 1
        raw_sub = str(item.get("sci_fi_subgenre", "sci-fi thriller")).strip()
        sub_norm = raw_sub.lower()
        if sub_norm not in subgenres_seen:
            subgenres_seen.append(sub_norm)
        subgenre = html.escape(raw_sub.upper())
        mtitle = html.escape(f"{item.get('movie_title', '')} ({item.get('year', '')})")
        director = html.escape(str(item.get("director", "")))
        studio = html.escape(str(item.get("studio", "")))
        thesis = html.escape(str(item.get("my_thesis", "")))
        notes = [str(n).strip() for n in (item.get("my_notes") or []) if str(n).strip()][:2]
        notes_html = "".join(f"<li>{html.escape(n)}</li>" for n in notes)
        b_url = str(item.get("backdrop_url") or "").strip()
        thumb_html = (
            f'<div class="card-thumb" style="background-image: linear-gradient(180deg, rgba(11,15,23,0.18) 0%, rgba(17,24,39,0.92) 100%), url(\'{html.escape(b_url)}\');"></div>'
            if b_url
            else ""
        )
        search_blob = html.escape(f"{item.get('movie_title', '')} {item.get('director', '')} {raw_sub} {item.get('my_thesis', '')}".lower())
        queue_cards_html.append(
            f"""
            <article class="card queue-card" data-subgenre="{html.escape(sub_norm)}" data-search="{search_blob}">
              {thumb_html}
              <div class="badge-row">
                <span class="badge outline">{subgenre}</span>
                <span class="badge muted">{html.escape(str(item.get('status', 'pending')).upper())}</span>
              </div>
              <h3>{mtitle}</h3>
              <p class="meta">Dir. {director}{f" · {studio}" if studio else ""}</p>
              <p class="thesis">{thesis}</p>
              {f'<ul class="notes-list">{notes_html}</ul>' if notes_html else ''}
            </article>
            """
        )

    filter_pills_html = ['<button class="pill active" type="button" data-filter="all">All</button>']
    for sg in subgenres_seen:
        filter_pills_html.append(
            f'<button class="pill" type="button" data-filter="{html.escape(sg)}">{html.escape(sg.title())}</button>'
        )

    paused_map = social_log.get("paused_networks", {})
    yt_paused = isinstance(paused_map.get("youtube"), dict) and paused_map["youtube"].get("paused")
    sys_status = "PAUSED // CHECK REPORT" if yt_paused else "ONLINE // AUTONOMOUS"
    status_cls = "amber" if yt_paused else "cyan"
    og_image_url = html.escape(f"{SITE_URL.rstrip('/')}/assets/banner.png")
    hero_bg_exists = (site_assets / "hero_backdrop.png").exists()
    hero_bg_style = (
        "background-image: linear-gradient(95deg, rgba(11,15,23,0.96) 28%, rgba(11,15,23,0.72) 65%, rgba(11,15,23,0.88) 100%), url('assets/hero_backdrop.png');"
        if hero_bg_exists
        else "background-image: radial-gradient(circle at 78% 35%, rgba(56,189,248,0.16), transparent 46%), radial-gradient(circle at 86% 62%, rgba(245,158,11,0.12), transparent 36%), linear-gradient(135deg, #0B0F17 0%, #111827 100%);"
    )
    meta_desc = html.escape(f"{channel_name} ({handle}) — Spoiler-free analytical video essays on {CHANNEL_NICHE}.")

    index_html = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <meta name="theme-color" content="#0B0F17" />
  <title>{html.escape(channel_name)} — {html.escape(CHANNEL_NICHE)}</title>
  <meta name="description" content="{meta_desc}" />
  <meta property="og:type" content="website" />
  <meta property="og:title" content="{html.escape(channel_name)} — {html.escape(CHANNEL_NICHE)}" />
  <meta property="og:description" content="{meta_desc}" />
  <meta property="og:url" content="{html.escape(SITE_URL)}" />
  <meta property="og:image" content="{og_image_url}" />
  <meta name="twitter:card" content="summary_large_image" />
  <link rel="icon" type="image/svg+xml" href="favicon.svg" />
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@500;700&family=Space+Grotesk:wght@600;700&display=swap" rel="stylesheet" />
  <style>
    :root {{
      --bg: #0B0F17;
      --panel: #111827;
      --panel-elev: #151E2E;
      --grid: #1E293B;
      --cyan: #38BDF8;
      --amber: #F59E0B;
      --text: #F1F5F9;
      --muted: #94A3B8;
    }}
    * {{ box-sizing: border-box; }}
    html {{ scroll-behavior: smooth; }}
    body {{
      margin: 0;
      font-family: "Inter", "Segoe UI", Roboto, sans-serif;
      background:
        linear-gradient(to right, rgba(30,41,59,.30) 1px, transparent 1px) 0 0 / 64px 64px,
        linear-gradient(to bottom, rgba(30,41,59,.30) 1px, transparent 1px) 0 0 / 64px 64px,
        var(--bg);
      color: var(--text);
      line-height: 1.6;
    }}
    .topbar {{
      position: sticky; top: 0; z-index: 40;
      backdrop-filter: blur(12px);
      background: rgba(11, 15, 23, 0.84);
      border-bottom: 1px solid var(--grid);
    }}
    .topbar-inner {{
      max-width: 1160px; margin: 0 auto; padding: 12px 20px;
      display: flex; align-items: center; justify-content: space-between; gap: 16px;
    }}
    .brand-link {{
      display: flex; align-items: center; gap: 10px;
      text-decoration: none; color: var(--text);
      font-family: "Space Grotesk", sans-serif; font-weight: 700; letter-spacing: 0.08em; font-size: 0.95rem;
    }}
    .nav-links {{ display: flex; align-items: center; gap: 20px; flex-wrap: wrap; }}
    .nav-links a {{
      color: var(--muted); text-decoration: none; font-size: 0.85rem; font-weight: 600;
      transition: color .18s ease;
    }}
    .nav-links a:hover {{ color: var(--cyan); }}
    .wrap {{ max-width: 1160px; margin: 0 auto; padding: 28px 20px 72px; }}
    .hero {{
      position: relative;
      background-size: cover; background-position: center;
      border: 1px solid var(--grid);
      border-radius: 12px;
      padding: 44px 36px;
      overflow: hidden;
      box-shadow: 0 24px 60px rgba(0, 0, 0, 0.45);
    }}
    .hero::before, .hero::after {{
      content: ""; position: absolute; width: 28px; height: 28px; pointer-events: none;
    }}
    .hero::before {{ top: 14px; left: 14px; border-top: 2px solid var(--cyan); border-left: 2px solid var(--cyan); }}
    .hero::after {{ bottom: 14px; right: 14px; border-bottom: 2px solid var(--amber); border-right: 2px solid var(--amber); }}
    .hero-inner {{ display: flex; gap: 28px; align-items: center; flex-wrap: wrap; position: relative; z-index: 2; }}
    .avatar {{
      width: 108px; height: 108px; border-radius: 50%;
      border: 2px solid var(--cyan); box-shadow: 0 0 28px rgba(56,189,248,0.28); object-fit: cover;
    }}
    .tagline {{
      display: inline-block;
      font-family: "JetBrains Mono", monospace; font-size: 0.78rem; font-weight: 700;
      letter-spacing: 0.1em; text-transform: uppercase;
      color: var(--amber); margin-bottom: 8px;
    }}
    .hero h1 {{
      margin: 0 0 10px;
      font-family: "Space Grotesk", sans-serif;
      font-size: clamp(2rem, 4vw, 3rem); letter-spacing: 0.02em; line-height: 1.1;
    }}
    .hero-desc {{ margin: 0; max-width: 640px; color: #CBD5E1; font-size: 1rem; }}
    .cta-row {{ display: flex; gap: 12px; flex-wrap: wrap; margin-top: 20px; }}
    .stats-grid {{
      display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 14px;
      margin: 22px 0 42px;
    }}
    .stat-box {{
      background: rgba(17, 24, 39, 0.9); border: 1px solid var(--grid); border-radius: 8px;
      padding: 14px 16px;
    }}
    .stat-label {{
      font-family: "JetBrains Mono", monospace; font-size: 0.72rem; color: var(--muted);
      text-transform: uppercase; letter-spacing: 0.08em;
    }}
    .stat-value {{
      margin-top: 4px; font-family: "Space Grotesk", sans-serif; font-size: 1.15rem; font-weight: 700;
    }}
    .section-head {{
      display: flex; justify-content: space-between; align-items: flex-end; gap: 16px; flex-wrap: wrap;
      border-bottom: 1px solid var(--grid); padding-bottom: 10px; margin: 44px 0 20px;
    }}
    .section-head h2 {{
      margin: 0; font-family: "Space Grotesk", sans-serif;
      font-size: 1.15rem; letter-spacing: 0.09em; text-transform: uppercase; color: var(--cyan);
    }}
    .section-sub {{ font-size: 0.85rem; color: var(--muted); margin: 0; }}
    .controls {{ display: flex; justify-content: space-between; align-items: center; gap: 14px; flex-wrap: wrap; margin-bottom: 18px; }}
    .pills {{ display: flex; gap: 8px; flex-wrap: wrap; }}
    .pill {{
      background: var(--panel); color: var(--muted); border: 1px solid var(--grid);
      padding: 6px 12px; border-radius: 999px; font-size: 0.78rem; font-weight: 600; cursor: pointer;
      transition: all .16s ease;
    }}
    .pill:hover {{ border-color: var(--cyan); color: var(--text); }}
    .pill.active {{ background: var(--cyan); color: var(--bg); border-color: var(--cyan); }}
    .search-box {{
      background: var(--panel); border: 1px solid var(--grid); color: var(--text);
      padding: 8px 14px; border-radius: 6px; min-width: 230px; font-size: 0.85rem;
    }}
    .search-box:focus {{ outline: none; border-color: var(--cyan); }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 18px; }}
    .card {{
      background: linear-gradient(180deg, var(--panel-elev) 0%, var(--panel) 100%);
      border: 1px solid var(--grid); border-radius: 10px;
      padding: 22px; display: flex; flex-direction: column; gap: 10px;
      transition: transform .18s ease, border-color .18s ease;
    }}
    .card:hover {{ transform: translateY(-2px); border-color: rgba(56,189,248,0.55); }}
    .card.published {{ border-top: 3px solid var(--cyan); }}
    .card-thumb {{
      height: 148px; margin: -22px -22px 6px; border-radius: 10px 10px 0 0;
      background-size: cover; background-position: center; border-bottom: 1px solid var(--grid);
    }}
    .card h3 {{ margin: 0; font-family: "Space Grotesk", sans-serif; font-size: 1.2rem; }}
    .meta {{ margin: 0; font-size: 0.82rem; color: var(--muted); font-family: "JetBrains Mono", monospace; }}
    .thesis {{ margin: 0; font-size: 0.93rem; color: #CBD5E1; }}
    .notes-list {{ margin: 4px 0 0; padding-left: 18px; color: var(--muted); font-size: 0.84rem; }}
    .notes-list li + li {{ margin-top: 4px; }}
    .meter-track {{ height: 6px; background: var(--bg); border-radius: 999px; overflow: hidden; border: 1px solid var(--grid); }}
    .meter-fill {{ height: 100%; background: linear-gradient(90deg, var(--cyan), var(--amber)); }}
    .badge-row {{ display: flex; gap: 8px; flex-wrap: wrap; }}
    .badge {{
      font-family: "JetBrains Mono", monospace; font-size: 0.72rem; font-weight: 700;
      padding: 3px 8px; border-radius: 4px; text-transform: uppercase;
    }}
    .badge.cyan {{ background: var(--cyan); color: var(--bg); }}
    .badge.amber {{ background: var(--amber); color: var(--bg); }}
    .badge.outline {{ border: 1px solid var(--cyan); color: var(--cyan); }}
    .badge.muted {{ border: 1px solid var(--grid); color: var(--muted); }}
    .btn {{
      display: inline-flex; align-items: center; gap: 8px; margin-top: auto; align-self: flex-start;
      padding: 9px 16px; border-radius: 6px; text-decoration: none;
      font-weight: 700; font-size: 0.85rem; background: var(--cyan); color: var(--bg);
      transition: filter .15s ease;
    }}
    .btn:hover {{ filter: brightness(1.08); }}
    .btn.secondary {{ background: rgba(11,15,23,0.65); color: var(--cyan); border: 1px solid var(--cyan); }}
    .protocol-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(310px, 1fr)); gap: 18px; }}
    .protocol-card {{
      background: var(--panel); border: 1px solid var(--grid); border-radius: 10px; padding: 22px;
    }}
    .step-list {{ list-style: none; padding: 0; margin: 12px 0 0; display: grid; gap: 10px; }}
    .step-list li {{ display: flex; gap: 10px; align-items: baseline; font-size: 0.9rem; color: #CBD5E1; }}
    .step-num {{ font-family: "JetBrains Mono", monospace; color: var(--amber); font-weight: 700; font-size: 0.8rem; }}
    .score-row {{ margin-top: 12px; }}
    .score-head {{ display: flex; justify-content: space-between; font-size: 0.84rem; margin-bottom: 5px; color: #E2E8F0; }}
    .verdict-tiers {{ display: flex; gap: 10px; flex-wrap: wrap; margin-top: 18px; }}
    .empty {{
      background: var(--panel); border: 1px dashed var(--grid); padding: 24px;
      border-radius: 10px; color: var(--muted);
    }}
    footer {{
      margin-top: 56px; color: var(--muted); font-size: 0.82rem;
      border-top: 1px solid var(--grid); padding-top: 20px;
      display: flex; justify-content: space-between; flex-wrap: wrap; gap: 12px;
    }}
    footer a {{ color: var(--cyan); text-decoration: none; }}
    @media (max-width: 640px) {{
      .hero {{ padding: 28px 20px; }}
      .nav-links {{ gap: 12px; }}
    }}
  </style>
</head>
<body>
  <header class="topbar">
    <div class="topbar-inner">
      <a class="brand-link" href="#">
        <svg width="26" height="26" viewBox="0 0 64 64" aria-hidden="true">
          <circle cx="32" cy="32" r="24" fill="none" stroke="#38BDF8" stroke-width="4"/>
          <path d="M13 21 A22 22 0 0 1 51 21" fill="none" stroke="#F59E0B" stroke-width="5" stroke-linecap="round"/>
          <circle cx="32" cy="32" r="6" fill="#38BDF8"/>
        </svg>
        <span>{html.escape(channel_name.upper())}</span>
      </a>
      <nav class="nav-links">
        <a href="#dossiers">Dossiers</a>
        <a href="#upcoming">Upcoming</a>
        <a href="#protocol">Protocol</a>
        <a class="badge cyan" href="{html.escape(channel_url)}" target="_blank" rel="noopener">YouTube</a>
      </nav>
    </div>
  </header>

  <main class="wrap">
    <section class="hero" style="{hero_bg_style}">
      <div class="hero-inner">
        <img class="avatar" src="assets/avatar.png" alt="{html.escape(channel_name)}" onerror="this.style.display='none'" />
        <div style="flex:1; min-width:260px;">
          <div class="tagline">{html.escape(CHANNEL_NICHE)} // {html.escape(handle)}</div>
          <h1>{html.escape(channel_name)}</h1>
          <p class="hero-desc">{html.escape(about.splitlines()[0])} Spoiler-free premises, speculative worldbuilding breakdowns, and our signature 4-axis Sci-Fi Scorecard.</p>
          <div class="cta-row">
            <a class="btn" href="{html.escape(channel_url)}" target="_blank" rel="noopener">Subscribe on YouTube</a>
            <a class="btn secondary" href="#upcoming">Browse Film Queue</a>
            <a class="btn secondary" href="data.json">JSON Feed</a>
          </div>
        </div>
      </div>
    </section>

    <section class="stats-grid">
      <div class="stat-box">
        <div class="stat-label">Pipeline Status</div>
        <div class="stat-value"><span class="badge {status_cls}">{sys_status}</span></div>
      </div>
      <div class="stat-box">
        <div class="stat-label">Published Dossiers</div>
        <div class="stat-value">{len(published_items)}</div>
      </div>
      <div class="stat-box">
        <div class="stat-label">Queued Underrated Films</div>
        <div class="stat-value">{upcoming_count}</div>
      </div>
      <div class="stat-box">
        <div class="stat-label">Last Sync (BRT)</div>
        <div class="stat-value" style="font-size:0.98rem;">{html.escape(updated_brt)}</div>
      </div>
    </section>

    <div class="section-head" id="dossiers">
      <h2>Published Video Essays</h2>
      <p class="section-sub">Verified releases on {html.escape(handle)}</p>
    </div>
    <section class="grid">
      {''.join(pub_cards_html)}
    </section>

    <div class="section-head" id="upcoming">
      <h2>Upcoming Sci-Fi Dossiers</h2>
      <p class="section-sub">Filter by subgenre or search queued titles</p>
    </div>
    <div class="controls">
      <div class="pills">{''.join(filter_pills_html)}</div>
      <input id="queue-search" class="search-box" type="search" placeholder="Search title, director, thesis..." />
    </div>
    <section class="grid" id="upcoming-grid">
      {''.join(queue_cards_html) or '<div class="empty">Queue empty. Add films to queue.json.</div>'}
    </section>

    <div class="section-head" id="protocol">
      <h2>Editorial Protocol &amp; Sci-Fi Scorecard</h2>
      <p class="section-sub">Every breakdown follows a strict spoiler-conscious structure</p>
    </div>
    <section class="protocol-grid">
      <div class="protocol-card">
        <div class="badge outline">6-Block Essay Architecture</div>
        <ul class="step-list">
          <li><span class="step-num">01</span><span><strong>Hook (0–20s):</strong> Why almost nobody saw it &amp; why it hits harder.</span></li>
          <li><span class="step-num">02</span><span><strong>Premise (No Spoilers):</strong> Setup and stakes without ruining twists.</span></li>
          <li><span class="step-num">03</span><span><strong>Why It Was Overlooked:</strong> Release timing, budget, and marketing context.</span></li>
          <li><span class="step-num">04</span><span><strong>Concept Breakdown:</strong> Core speculative mechanic and worldbuilding rules.</span></li>
          <li><span class="step-num">05</span><span><strong>Craft &amp; Tension:</strong> Direction, pacing, framing, and performances.</span></li>
          <li><span class="step-num">06</span><span><strong>Final Verdict:</strong> Channel Scorecard evaluation and recommendation seal.</span></li>
        </ul>
      </div>
      <div class="protocol-card">
        <div class="badge amber">Signature 4-Axis Scorecard</div>
        <div class="score-row">
          <div class="score-head"><span>Concept &amp; Worldbuilding</span><span class="meta">0–10</span></div>
          <div class="meter-track"><div class="meter-fill" style="width:92%"></div></div>
        </div>
        <div class="score-row">
          <div class="score-head"><span>Mind-Bend Factor</span><span class="meta">0–10</span></div>
          <div class="meter-track"><div class="meter-fill" style="width:94%"></div></div>
        </div>
        <div class="score-row">
          <div class="score-head"><span>Pacing &amp; Tension</span><span class="meta">0–10</span></div>
          <div class="meter-track"><div class="meter-fill" style="width:88%"></div></div>
        </div>
        <div class="score-row">
          <div class="score-head"><span>Rewatch Value</span><span class="meta">0–10</span></div>
          <div class="meter-track"><div class="meter-fill" style="width:90%"></div></div>
        </div>
        <div class="verdict-tiers">
          <span class="badge amber">Hidden Gem</span>
          <span class="badge cyan">Worth Streaming</span>
          <span class="badge muted">Skip</span>
        </div>
      </div>
    </section>

    <footer>
      <span>{html.escape(channel_name)} ({html.escape(handle)}) — {html.escape(CHANNEL_NICHE)}</span>
      <span><a href="{html.escape(channel_url)}" target="_blank" rel="noopener">YouTube Channel</a> · <a href="data.json">data.json</a></span>
    </footer>
  </main>

  <script>
    (function () {{
      var activeFilter = "all";
      var cards = Array.prototype.slice.call(document.querySelectorAll(".queue-card"));
      var pills = Array.prototype.slice.call(document.querySelectorAll(".pill"));
      var searchInput = document.getElementById("queue-search");
      function applyFilters() {{
        var q = (searchInput ? searchInput.value : "").trim().toLowerCase();
        cards.forEach(function (card) {{
          var sub = card.getAttribute("data-subgenre") || "";
          var blob = card.getAttribute("data-search") || "";
          var matchFilter = activeFilter === "all" || sub === activeFilter;
          var matchSearch = !q || blob.indexOf(q) !== -1;
          card.style.display = (matchFilter && matchSearch) ? "flex" : "none";
        }});
      }}
      pills.forEach(function (btn) {{
        btn.addEventListener("click", function () {{
          activeFilter = btn.getAttribute("data-filter") || "all";
          pills.forEach(function (b) {{ b.classList.remove("active"); }});
          btn.classList.add("active");
          applyFilters();
        }});
      }});
      if (searchInput) searchInput.addEventListener("input", applyFilters);
    }})();
  </script>
</body>
</html>
"""

    (SITE_DIR / "index.html").write_text(index_html, encoding="utf-8")
    (SITE_DIR / ".nojekyll").write_text("", encoding="utf-8")

    catalog_json = {
        "channel_name": channel_name,
        "handle": handle,
        "channel_id": YT_CHANNEL_ID,
        "channel_url": channel_url,
        "niche": CHANNEL_NICHE,
        "updated_brt": updated_brt,
        "updated_at_utc": datetime.now(timezone.utc).isoformat(),
        "published_count": len(published_items),
        "published": published_items,
        "upcoming": [
            {
                "slug": slugify(i.get("slug") or i.get("movie_title", "")),
                "movie_title": i.get("movie_title"),
                "year": i.get("year"),
                "director": i.get("director"),
                "sci_fi_subgenre": i.get("sci_fi_subgenre"),
                "status": i.get("status", "pending"),
            }
            for i in items
            if slugify(i.get("slug") or i.get("movie_title", "")) not in published_slugs and i.get("enabled", True)
        ],
    }
    (SITE_DIR / "data.json").write_text(
        json.dumps(catalog_json, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    print(f"Built static showcase in {SITE_DIR} (published={len(published_items)}, updated={updated_brt})")
    return SITE_DIR / "index.html"
