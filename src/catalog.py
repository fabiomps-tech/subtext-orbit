"""Official TMDb catalog enrichment and static GitHub Pages showcase builder."""

from __future__ import annotations

import html
import json
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .config import (
    BASE_DIR,
    BRANDING_DIR,
    CHANNEL_NICHE,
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


def fetch_tmdb_movie_details(title: str, year: int) -> dict[str, Any] | None:
    """Fetch official movie overview, rating, and backdrop path from TMDb API."""
    if not TMDB_API_KEY:
        return None
    res = _tmdb_get(
        "/search/movie",
        {"query": title, "year": year, "include_adult": "false", "language": "en-US"},
    )
    results = (res or {}).get("results") or []
    if not results:
        return None
    best = results[0]
    backdrop_path = best.get("backdrop_path") or ""
    poster_path = best.get("poster_path") or ""
    return {
        "tmdb_id": best.get("id"),
        "overview": str(best.get("overview", "")).strip(),
        "tmdb_rating": round(float(best.get("vote_average", 0.0) or 0.0), 1),
        "backdrop_url": f"{TMDB_IMAGE_BASE}{backdrop_path}" if backdrop_path else "",
        "poster_url": f"https://image.tmdb.org/t/p/w500{poster_path}" if poster_path else "",
    }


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
        if item.get("tmdb_id") and item.get("overview"):
            continue
        details = fetch_tmdb_movie_details(str(item.get("movie_title", "")), int(item.get("year", 2010)))
        if details:
            item.update({k: v for k, v in details.items() if v})
            changed = True
    return changed


def refresh_catalog_and_build_site(queue_path: Path | str | None = DEFAULT_QUEUE_PATH) -> Path:
    """Enrich queue via official TMDb API (if configured) and build static GitHub Pages site in site/."""
    ensure_base_dirs()
    resolved_q, items = _load_queue_items(queue_path)
    if _enrich_queue_with_tmdb(items):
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
    for asset_name in ("avatar.png", "banner.png"):
        src_asset = BRANDING_DIR / asset_name
        if src_asset.exists():
            shutil.copy2(src_asset, site_assets / asset_name)

    updated_brt = datetime.now(BRT_TZ).strftime("%Y-%m-%d %H:%M BRT")

    pub_cards_html: list[str] = []
    for p in reversed(published_items):
        title_esc = html.escape(f"{p.get('movie_title', '')} ({p.get('year', '')})")
        watch_url = html.escape(str(p.get("watch_url", "#")))
        verdict = html.escape(str(p.get("verdict") or "Hidden Gem"))
        avg = p.get("scorecard_average")
        score_badge = f"{avg}/10" if avg is not None else "Scored"
        pub_cards_html.append(
            f"""
            <article class="card published">
              <div class="badge-row">
                <span class="badge cyan">{verdict}</span>
                <span class="badge amber">{score_badge}</span>
              </div>
              <h3>{title_esc}</h3>
              <p class="meta">Published {html.escape(str(p.get('published_date_brt', '')))}</p>
              <a class="btn" href="{watch_url}" target="_blank" rel="noopener">Watch on YouTube</a>
            </article>
            """
        )

    if not pub_cards_html:
        pub_cards_html.append(
            '<div class="empty">First dossier queued for automated render. Watch this space.</div>'
        )

    published_slugs = {p.get("slug") for p in published_items}
    queue_cards_html: list[str] = []
    for item in items:
        slug = slugify(item.get("slug") or item.get("movie_title", ""))
        if slug in published_slugs or not item.get("enabled", True):
            continue
        subgenre = html.escape(str(item.get("sci_fi_subgenre", "sci-fi thriller")).upper())
        mtitle = html.escape(f"{item.get('movie_title', '')} ({item.get('year', '')})")
        director = html.escape(str(item.get("director", "")))
        thesis = html.escape(str(item.get("my_thesis", "")))
        queue_cards_html.append(
            f"""
            <article class="card">
              <div class="badge-row">
                <span class="badge outline">{subgenre}</span>
                <span class="badge muted">{html.escape(str(item.get('status', 'pending')).upper())}</span>
              </div>
              <h3>{mtitle}</h3>
              <p class="meta">Directed by {director}</p>
              <p class="thesis">{thesis}</p>
            </article>
            """
        )

    paused_map = social_log.get("paused_networks", {})
    yt_paused = isinstance(paused_map.get("youtube"), dict) and paused_map["youtube"].get("paused")
    sys_status = "PAUSED (CHECK REPORT)" if yt_paused else "ONLINE // AUTONOMOUS"
    status_cls = "amber" if yt_paused else "cyan"

    index_html = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{html.escape(channel_name)} — {html.escape(CHANNEL_NICHE)}</title>
  <style>
    :root {{
      --bg: #0B0F17;
      --panel: #111827;
      --grid: #1E293B;
      --cyan: #38BDF8;
      --amber: #F59E0B;
      --text: #F1F5F9;
      --muted: #94A3B8;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: Inter, "Segoe UI", Roboto, sans-serif;
      background:
        linear-gradient(to right, rgba(30,41,59,.35) 1px, transparent 1px) 0 0 / 64px 64px,
        linear-gradient(to bottom, rgba(30,41,59,.35) 1px, transparent 1px) 0 0 / 64px 64px,
        var(--bg);
      color: var(--text);
      line-height: 1.6;
    }}
    .wrap {{ max-width: 1120px; margin: 0 auto; padding: 32px 20px 64px; }}
    .hero {{
      background: var(--panel);
      border: 1px solid var(--grid);
      border-left: 6px solid var(--cyan);
      padding: 28px;
      border-radius: 8px;
      display: flex;
      gap: 24px;
      align-items: center;
      flex-wrap: wrap;
    }}
    .avatar {{ width: 96px; height: 96px; border-radius: 50%; border: 2px solid var(--cyan); object-fit: cover; }}
    .hero h1 {{ margin: 0 0 6px; font-size: 2rem; letter-spacing: 0.03em; }}
    .tagline {{ color: var(--amber); font-weight: 700; font-size: 0.85rem; letter-spacing: 0.08em; text-transform: uppercase; }}
    .status-bar {{
      display: flex; justify-content: space-between; flex-wrap: wrap; gap: 12px;
      margin: 20px 0 36px; padding: 12px 16px;
      background: rgba(17,24,39,.85); border: 1px solid var(--grid); border-radius: 6px;
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 0.85rem; color: var(--muted);
    }}
    h2 {{
      font-size: 1.1rem; letter-spacing: 0.08em; text-transform: uppercase;
      color: var(--cyan); border-bottom: 1px solid var(--grid); padding-bottom: 8px; margin: 36px 0 18px;
    }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(290px, 1fr)); gap: 18px; }}
    .card {{
      background: var(--panel); border: 1px solid var(--grid); border-radius: 8px;
      padding: 20px; display: flex; flex-direction: column; gap: 10px;
    }}
    .card.published {{ border-top: 3px solid var(--cyan); }}
    .card h3 {{ margin: 0; font-size: 1.15rem; }}
    .meta {{ margin: 0; font-size: 0.85rem; color: var(--muted); }}
    .thesis {{ margin: 0; font-size: 0.94rem; color: #CBD5E1; }}
    .badge-row {{ display: flex; gap: 8px; flex-wrap: wrap; }}
    .badge {{
      font-family: ui-monospace, monospace; font-size: 0.72rem; font-weight: 700;
      padding: 3px 8px; border-radius: 4px; text-transform: uppercase;
    }}
    .badge.cyan {{ background: var(--cyan); color: var(--bg); }}
    .badge.amber {{ background: var(--amber); color: var(--bg); }}
    .badge.outline {{ border: 1px solid var(--cyan); color: var(--cyan); }}
    .badge.muted {{ border: 1px solid var(--grid); color: var(--muted); }}
    .btn {{
      display: inline-block; margin-top: auto; align-self: flex-start;
      padding: 8px 14px; border-radius: 4px; text-decoration: none;
      font-weight: 700; font-size: 0.85rem; background: var(--cyan); color: var(--bg);
    }}
    .btn.secondary {{ background: transparent; color: var(--cyan); border: 1px solid var(--cyan); }}
    .empty {{
      background: var(--panel); border: 1px dashed var(--grid); padding: 24px;
      border-radius: 8px; color: var(--muted);
    }}
    footer {{ margin-top: 48px; color: var(--muted); font-size: 0.82rem; border-top: 1px solid var(--grid); padding-top: 18px; }}
  </style>
</head>
<body>
  <main class="wrap">
    <section class="hero">
      <img class="avatar" src="assets/avatar.png" alt="{html.escape(channel_name)}" onerror="this.style.display='none'" />
      <div style="flex:1; min-width:260px;">
        <div class="tagline">{html.escape(CHANNEL_NICHE)} // {html.escape(handle)}</div>
        <h1>{html.escape(channel_name)}</h1>
        <p class="thesis">{html.escape(about.splitlines()[0])}</p>
        <div style="margin-top:12px;">
          <a class="btn" href="{html.escape(channel_url)}" target="_blank" rel="noopener">Open YouTube Channel</a>
          <a class="btn secondary" href="data.json" style="margin-left:8px;">Catalog JSON</a>
        </div>
      </div>
    </section>

    <div class="status-bar">
      <span>PIPELINE STATUS: <strong class="badge {status_cls}">{sys_status}</strong></span>
      <span>PUBLISHED DOSSIERS: <strong>{len(published_items)}</strong></span>
      <span>LAST UPDATED: <strong>{html.escape(updated_brt)}</strong></span>
    </div>

    <h2>Published Video Essays</h2>
    <section class="grid">
      {''.join(pub_cards_html)}
    </section>

    <h2>Upcoming Sci-Fi Dossiers</h2>
    <section class="grid">
      {''.join(queue_cards_html) or '<div class="empty">Queue empty. Add films to queue.json.</div>'}
    </section>

    <footer>
      {html.escape(channel_name)} ({html.escape(handle)}) — Automated Static Dossier Showcase · {html.escape(SITE_URL)}
    </footer>
  </main>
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
