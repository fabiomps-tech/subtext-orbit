"""Channel naming, live YouTube @handle verification, and sci-fi branding generation."""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from PIL import Image, ImageDraw

from .config import (
    ACCENT_AMBER,
    ACCENT_CYAN,
    BG_DARK,
    BRANDING_DIR,
    CHANNEL_NICHE,
    GRID_LINE,
    PALETTE,
    PANEL_BG,
    TEXT_MUTED,
    TEXT_PRIMARY,
    ensure_base_dirs,
    load_font,
)

# 10 short, punchy English sci-fi channel concepts (no generic "AI" or standalone "Reviews")
CHANNEL_CANDIDATES: list[dict[str, str]] = [
    {
        "name": "Parallax Cut",
        "handle": "parallaxcut",
        "monogram": "PC",
        "angle": "Sharp visual essays dissecting overlooked sci-fi cinema from a deeper angle.",
    },
    {
        "name": "Subtext Orbit",
        "handle": "subtextorbit",
        "monogram": "SO",
        "angle": "Uncovering the hidden philosophical and structural subtext of forgotten sci-fi.",
    },
    {
        "name": "Fracture Reel",
        "handle": "fracturereel",
        "monogram": "FR",
        "angle": "Deep-cut breakdowns of fractured timelines, mind-bending thrillers, and hidden gems.",
    },
    {
        "name": "Quiet Dystopia",
        "handle": "quietdystopia",
        "monogram": "QD",
        "angle": "Exploring atmospheric, slow-burn dystopian and speculative thrillers you missed.",
    },
    {
        "name": "Null Aperture",
        "handle": "nullaperture",
        "monogram": "NA",
        "angle": "Analyzing high-concept sci-fi mysteries, isolation thrillers, and hard speculative ideas.",
    },
    {
        "name": "Signal Meridian",
        "handle": "signalmeridian",
        "monogram": "SM",
        "angle": "Tracking underrated futuristic thrillers and dissecting why their concepts endure.",
    },
    {
        "name": "Darklight Archive",
        "handle": "darklightarchive",
        "monogram": "DA",
        "angle": "A curated video archive of buried, cerebral, and mind-bending sci-fi films.",
    },
    {
        "name": "Event Meridian",
        "handle": "eventmeridian",
        "monogram": "EM",
        "angle": "Breaking down high-concept time loops, cosmic mysteries, and speculative thrillers.",
    },
    {
        "name": "Drift Protocol",
        "handle": "driftprotocol",
        "monogram": "DP",
        "angle": "Analytical breakdowns of cerebral sci-fi worlds, tension, and speculative craft.",
    },
    {
        "name": "Cold Frame Sci-Fi",
        "handle": "coldframescifi",
        "monogram": "CF",
        "angle": "Minimalist, spoiler-conscious video essays on underrated sci-fi cinema.",
    },
]

REQUEST_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}


def check_handle_availability(handle: str, timeout: int = 12) -> dict[str, Any]:
    """Check whether a YouTube @handle appears available (HTTP 404 = potentially free)."""
    clean_handle = handle.lstrip("@").strip().lower()
    url = f"https://www.youtube.com/@{clean_handle}"
    req = Request(url, headers=REQUEST_HEADERS, method="GET")
    try:
        with urlopen(req, timeout=timeout) as resp:
            code = resp.status
        status = "taken" if code == 200 else "unknown"
        return {
            "handle": clean_handle,
            "url": url,
            "http_status": code,
            "status": status,
        }
    except HTTPError as exc:
        if exc.code == 404:
            status = "available"
        elif exc.code == 200:
            status = "taken"
        else:
            status = "unknown"
        return {
            "handle": clean_handle,
            "url": url,
            "http_status": exc.code,
            "status": status,
        }
    except (URLError, OSError) as exc:
        return {
            "handle": clean_handle,
            "url": url,
            "http_status": None,
            "status": "unknown",
            "error": str(exc),
        }


def check_all_candidates() -> list[dict[str, Any]]:
    """Run live handle checks across all 10 candidate channel names."""
    results: list[dict[str, Any]] = []
    for idx, candidate in enumerate(CHANNEL_CANDIDATES, start=1):
        check = check_handle_availability(candidate["handle"])
        results.append(
            {
                "index": idx,
                "name": candidate["name"],
                "handle": f"@{check['handle']}",
                "handle_slug": check["handle"],
                "monogram": candidate["monogram"],
                "angle": candidate["angle"],
                "status": check["status"],
                "http_status": check["http_status"],
                "url": check["url"],
            }
        )
    return results


def print_candidate_table(results: list[dict[str, Any]]) -> None:
    """Print a clean terminal table of candidate names and YouTube handle availability."""
    print("\n=== SCI-FI CHANNEL NAME & @HANDLE AVAILABILITY ===")
    print(f"Niche: {CHANNEL_NICHE}\n")
    header = f"{'#':<3} {'Channel Name':<22} {'@Handle':<22} {'Status':<14} {'HTTP':<6}"
    print(header)
    print("-" * len(header))
    for item in results:
        status_label = {
            "available": "FREE (404)",
            "taken": "TAKEN (200)",
            "unknown": "UNKNOWN",
        }.get(item["status"], item["status"].upper())
        http_str = str(item["http_status"]) if item["http_status"] is not None else "ERR"
        print(
            f"{item['index']:<3} {item['name']:<22} {item['handle']:<22} "
            f"{status_label:<14} {http_str:<6}"
        )
    print()


def _build_channel_profile(selected: dict[str, Any], all_results: list[dict[str, Any]]) -> dict[str, Any]:
    """Build structured channel profile metadata for branding and YouTube Studio."""
    name = selected["name"]
    handle = selected["handle"]

    about_description = (
        f"Welcome to {name} — deep-dive video essays on {CHANNEL_NICHE}.\n\n"
        "Every week, we spotlight overlooked sci-fi gems, cerebral time-loop puzzles, "
        "claustrophobic space thrillers, and forgotten speculative films that deserved a much bigger audience.\n\n"
        "What to expect in every breakdown:\n"
        "- Spoiler-free premise & context on why the film flew under the radar\n"
        "- Visual breakdowns of the core scientific concept, paradox, or worldbuilding\n"
        "- Craft analysis: direction, tension, pacing, and atmosphere\n"
        "- Our signature Sci-Fi Scorecard (Concept, Mind-Bend Factor, Pacing, Rewatch Value)\n\n"
        "No fluff. No clickbait spoilers. Just smart cinema worth your time.\n\n"
        "Fair Use Notice: All film excerpts used on this channel are short, muted visual references "
        "paired with original analytical commentary, motion graphics, and structural breakdowns."
    )

    keywords = [
        "underrated sci-fi movies",
        "mind-bending sci-fi thrillers",
        "overlooked science fiction",
        "sci-fi movie analysis",
        "hidden gem sci-fi",
        "cerebral sci-fi films",
        "time loop movies explained",
        "dystopian sci-fi breakdown",
        "space isolation thrillers",
        "smart sci-fi recommendations",
        "forgotten sci-fi movies",
        "sci-fi concept breakdown",
        "speculative fiction cinema",
        "sci-fi video essay",
        name.lower(),
    ]

    return {
        "channel_name": name,
        "handle": handle,
        "handle_slug": selected["handle_slug"],
        "monogram": selected["monogram"],
        "niche": CHANNEL_NICHE,
        "tagline": f"{CHANNEL_NICHE.upper()} // VIDEO ESSAYS",
        "angle": selected["angle"],
        "about_description": about_description,
        "channel_keywords": keywords,
        "palette": PALETTE,
        "handle_check_results": all_results,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


def _draw_hud_grid(draw: ImageDraw.ImageDraw, width: int, height: int, step: int = 80) -> None:
    """Draw subtle tactical HUD grid lines on a dark canvas."""
    for x in range(0, width, step):
        draw.line([(x, 0), (x, height)], fill=GRID_LINE, width=1)
    for y in range(0, height, step):
        draw.line([(0, y), (width, y)], fill=GRID_LINE, width=1)


def _draw_clean_brackets(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    color: str,
    arm: int = 36,
    width: int = 4,
) -> None:
    """Draw clean L-shaped HUD brackets on all 4 corners."""
    x1, y1, x2, y2 = box
    draw.line([(x1, y1 + arm), (x1, y1), (x1 + arm, y1)], fill=color, width=width)
    draw.line([(x2 - arm, y1), (x2, y1), (x2, y1 + arm)], fill=color, width=width)
    draw.line([(x1, y2 - arm), (x1, y2), (x1 + arm, y2)], fill=color, width=width)
    draw.line([(x2 - arm, y2), (x2, y2), (x2, y2 - arm)], fill=color, width=width)


def _center_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    cx: int,
    cy: int,
    font: Any,
    fill: str,
) -> tuple[int, int, int, int]:
    """Draw centered text at (cx, cy) and return its bounding box."""
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    tx = cx - tw // 2 - bbox[0]
    ty = cy - th // 2 - bbox[1]
    draw.text((tx, ty), text, font=font, fill=fill)
    return (cx - tw // 2, cy - th // 2, cx + tw // 2, cy + th // 2)


def generate_avatar(profile: dict[str, Any], out_path: Path) -> Path:
    """Generate an 800x800 sci-fi HUD channel avatar PNG."""
    size = 800
    cx = cy = size // 2
    img = Image.new("RGB", (size, size), BG_DARK)
    draw = ImageDraw.Draw(img)

    _draw_hud_grid(draw, size, size, step=64)

    # Outer concentric tactical rings sized cleanly for YouTube's circular crop
    draw.ellipse([70, 70, 730, 730], outline=GRID_LINE, width=3)
    draw.ellipse([105, 105, 695, 695], outline=ACCENT_CYAN, width=5)
    draw.arc([128, 128, 672, 672], start=210, end=330, fill=ACCENT_AMBER, width=6)
    draw.arc([128, 128, 672, 672], start=30, end=150, fill=ACCENT_AMBER, width=6)

    # Cardinal tick marks
    for deg in (0, 90, 180, 270):
        rad = math.radians(deg)
        r1, r2 = 295, 330
        x1 = cx + int(r1 * math.cos(rad))
        y1 = cy + int(r1 * math.sin(rad))
        x2 = cx + int(r2 * math.cos(rad))
        y2 = cy + int(r2 * math.sin(rad))
        draw.line([(x1, y1), (x2, y2)], fill=ACCENT_CYAN, width=4)

    # Inner dark core disc
    draw.ellipse([158, 158, 642, 642], fill=PANEL_BG, outline=GRID_LINE, width=2)

    # Monogram
    monogram = profile.get("monogram") or "".join(w[0] for w in profile["channel_name"].split()[:2]).upper()
    font_mono = load_font(210, role="bold")
    _center_text(draw, monogram, cx, cy - 26, font_mono, TEXT_PRIMARY)

    # Accent divider bar & micro label
    draw.rectangle([cx - 120, cy + 92, cx + 120, cy + 98], fill=ACCENT_AMBER)
    font_sub = load_font(26, role="mono")
    _center_text(draw, "SCI-FI // ARCHIVE", cx, cy + 136, font_sub, ACCENT_CYAN)

    # Subtle outer corner brackets
    _draw_clean_brackets(draw, (44, 44, size - 44, size - 44), ACCENT_CYAN, arm=38, width=3)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="PNG")
    return out_path


def generate_banner(profile: dict[str, Any], out_path: Path) -> Path:
    """Generate a 2560x1440 YouTube channel banner with 1546x423 central safe area."""
    width, height = 2560, 1440
    hero_bg_path = BRANDING_DIR / "hero_backdrop.png"

    if hero_bg_path.exists():
        bg = Image.open(hero_bg_path).convert("RGB")
        src_ratio = bg.width / max(1, bg.height)
        tgt_ratio = width / height
        if src_ratio > tgt_ratio:
            new_h = height
            new_w = int(round(new_h * src_ratio))
        else:
            new_w = width
            new_h = int(round(new_w / src_ratio))
        bg = bg.resize((new_w, new_h), Image.Resampling.LANCZOS)
        left = max(0, (new_w - width) // 2)
        top = max(0, (new_h - height) // 2)
        img = bg.crop((left, top, left + width, top + height)).convert("RGBA")
        # Subtle dark scrim so HUD typography pops cleanly across all screens
        scrim = Image.new("RGBA", (width, height), (11, 15, 23, 108))
        img = Image.alpha_composite(img, scrim)
    else:
        img = Image.new("RGBA", (width, height), BG_DARK)

    draw = ImageDraw.Draw(img)

    # Full-canvas subtle tactical framing for TV/desktop
    draw.line([(0, 260), (width, 260)], fill=(30, 41, 59, 180), width=2)
    draw.line([(0, height - 260), (width, height - 260)], fill=(30, 41, 59, 180), width=2)
    draw.line([(260, 0), (260, height)], fill=(30, 41, 59, 180), width=2)
    draw.line([(width - 260, 0), (width - 260, height)], fill=(30, 41, 59, 180), width=2)

    # Safe area: 1546 x 423 centered at (1280, 720)
    safe_w, safe_h = 1546, 423
    sx1 = (width - safe_w) // 2  # 507
    sy1 = (height - safe_h) // 2  # 508
    sx2 = sx1 + safe_w  # 2053
    sy2 = sy1 + safe_h  # 931
    cx = width // 2
    cy = height // 2

    # Translucent dark HUD panel strictly within safe area
    panel_overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    pdraw = ImageDraw.Draw(panel_overlay)
    pdraw.rectangle([sx1 + 24, sy1 + 18, sx2 - 24, sy2 - 18], fill=(11, 15, 23, 188), outline=(56, 189, 248, 90), width=2)
    img = Image.alpha_composite(img, panel_overlay).convert("RGB")
    draw = ImageDraw.Draw(img)
    _draw_clean_brackets(draw, (sx1 + 24, sy1 + 18, sx2 - 24, sy2 - 18), ACCENT_CYAN, arm=42, width=4)

    # Top-left / top-right telemetry indicators inside safe zone
    font_tele = load_font(22, role="mono")
    draw.text((sx1 + 56, sy1 + 36), f"SYS.CHANNEL // {profile['handle'].upper()}", font=font_tele, fill=ACCENT_CYAN)
    tele_right = "16:9 // 1080P ESSAYS"
    tb = draw.textbbox((0, 0), tele_right, font=font_tele)
    draw.text((sx2 - 56 - (tb[2] - tb[0]), sy1 + 36), tele_right, font=font_tele, fill=TEXT_MUTED)

    # Main channel title
    title = profile["channel_name"].upper()
    font_size = 104
    while font_size >= 56:
        font_title = load_font(font_size, role="bold")
        bbox = draw.textbbox((0, 0), title, font=font_title)
        if (bbox[2] - bbox[0]) <= safe_w - 160:
            break
        font_size -= 6
    _center_text(draw, title, cx, cy - 38, font_title, TEXT_PRIMARY)

    # Amber highlight pill for niche
    niche_text = profile["niche"].upper()
    font_niche = load_font(30, role="bold")
    nb = draw.textbbox((0, 0), niche_text, font=font_niche)
    nw = nb[2] - nb[0]
    nh = nb[3] - nb[1]
    pill_pad_x, pill_pad_y = 28, 12
    px1 = cx - nw // 2 - pill_pad_x
    px2 = cx + nw // 2 + pill_pad_x
    py1 = cy + 36
    py2 = py1 + nh + pill_pad_y * 2
    draw.rectangle([px1, py1, px2, py2], fill=ACCENT_AMBER)
    _center_text(draw, niche_text, cx, (py1 + py2) // 2, font_niche, BG_DARK)

    # Bottom analytical strip inside safe area
    font_strip = load_font(22, role="mono")
    strip_text = "SPOILER-FREE PREMISES   //   CONCEPT BREAKDOWNS   //   SCI-FI SCORECARD"
    _center_text(draw, strip_text, cx, sy2 - 54, font_strip, TEXT_MUTED)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="PNG")
    return out_path


def run_channel_setup(
    auto: bool = False,
    choice: int | None = None,
    check_only: bool = False,
) -> dict[str, Any] | None:
    """Execute channel name research, handle check, selection, and branding generation."""
    ensure_base_dirs()
    results = check_all_candidates()
    print_candidate_table(results)

    if check_only:
        return None

    available = [r for r in results if r["status"] == "available"]
    default_idx = available[0]["index"] if available else 1

    if choice is not None:
        if not 1 <= choice <= len(results):
            raise ValueError(f"--choice must be between 1 and {len(results)}")
        chosen_idx = choice
    elif auto:
        chosen_idx = default_idx
        if not available:
            print("[WARN] No candidate returned HTTP 404; defaulting to #1 for manual check.")
    else:
        raw = input(
            f"Choose a channel number (1-{len(results)}) [default {default_idx}]: "
        ).strip()
        if not raw:
            chosen_idx = default_idx
        else:
            chosen_idx = int(raw)
            if not 1 <= chosen_idx <= len(results):
                raise ValueError(f"Selection must be between 1 and {len(results)}")

    selected = results[chosen_idx - 1]
    print(f"Selected: #{selected['index']} {selected['name']} ({selected['handle']})")

    profile = _build_channel_profile(selected, results)
    profile_path = BRANDING_DIR / "channel_profile.json"
    avatar_path = BRANDING_DIR / "avatar.png"
    banner_path = BRANDING_DIR / "banner.png"

    profile_path.write_text(json.dumps(profile, indent=2, ensure_ascii=False), encoding="utf-8")
    generate_avatar(profile, avatar_path)
    generate_banner(profile, banner_path)

    print(f"Saved channel profile: {profile_path}")
    print(f"Saved avatar (800x800): {avatar_path}")
    print(f"Saved banner (2560x1440): {banner_path}")
    return profile
