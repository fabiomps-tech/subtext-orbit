"""1920x1080 Sci-Fi HUD graphic cards and stylized still-frame generator."""

from __future__ import annotations

import json
import subprocess
import zlib
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageEnhance, ImageOps

from .config import (
    ACCENT_AMBER,
    ACCENT_CYAN,
    BG_DARK,
    CHANNEL_NICHE,
    GRID_LINE,
    PANEL_BG,
    SCORECARD_METRICS,
    TEXT_MUTED,
    TEXT_PRIMARY,
    VIDEO_HEIGHT,
    VIDEO_WIDTH,
    find_ffmpeg,
    get_project_dir,
    load_font,
)


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font: Any, max_width: int) -> list[str]:
    """Word-wrap text using actual Pillow textbbox measurements."""
    words = text.split()
    if not words:
        return [""]
    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        candidate = f"{current} {word}"
        bbox = draw.textbbox((0, 0), candidate, font=font)
        if (bbox[2] - bbox[0]) <= max_width:
            current = candidate
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


def _draw_hud_backdrop(draw: ImageDraw.ImageDraw, header_tag: str, right_tag: str = "") -> None:
    """Draw standard 1920x1080 sci-fi HUD grid, frame, and telemetry header."""
    for x in range(0, VIDEO_WIDTH, 80):
        draw.line([(x, 0), (x, VIDEO_HEIGHT)], fill=GRID_LINE, width=1)
    for y in range(0, VIDEO_HEIGHT, 80):
        draw.line([(0, y), (VIDEO_WIDTH, y)], fill=GRID_LINE, width=1)

    # Outer tactical frame
    m = 56
    arm = 44
    x1, y1, x2, y2 = m, m, VIDEO_WIDTH - m, VIDEO_HEIGHT - m
    draw.rectangle([x1, y1, x2, y2], outline=GRID_LINE, width=2)
    draw.line([(x1, y1 + arm), (x1, y1), (x1 + arm, y1)], fill=ACCENT_CYAN, width=4)
    draw.line([(x2 - arm, y1), (x2, y1), (x2, y1 + arm)], fill=ACCENT_CYAN, width=4)
    draw.line([(x1, y2 - arm), (x1, y2), (x1 + arm, y2)], fill=ACCENT_CYAN, width=4)
    draw.line([(x2 - arm, y2), (x2, y2), (x2, y2 - arm)], fill=ACCENT_CYAN, width=4)

    font_mono = load_font(24, role="mono")
    draw.text((x1 + 28, y1 + 22), header_tag.upper(), font=font_mono, fill=ACCENT_CYAN)
    if right_tag:
        rb = draw.textbbox((0, 0), right_tag.upper(), font=font_mono)
        draw.text((x2 - 28 - (rb[2] - rb[0]), y1 + 22), right_tag.upper(), font=font_mono, fill=TEXT_MUTED)


def _draw_wrapped_block(
    draw: ImageDraw.ImageDraw,
    text: str,
    x: int,
    y: int,
    max_width: int,
    font: Any,
    fill: str,
    line_gap: int = 12,
    centered: bool = False,
) -> int:
    """Draw wrapped text and return the bottom Y coordinate."""
    lines = _wrap_text(draw, text, font, max_width)
    cur_y = y
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=font)
        lw = bbox[2] - bbox[0]
        lh = bbox[3] - bbox[1]
        draw_x = (x - lw // 2) if centered else x
        draw.text((draw_x - bbox[0], cur_y - bbox[1]), line, font=font, fill=fill)
        cur_y += lh + line_gap
    return cur_y


def render_title_card(brief: dict[str, Any], out_path: Path) -> Path:
    """Render a 1920x1080 title card with movie title, year, director, and subgenre."""
    img = Image.new("RGB", (VIDEO_WIDTH, VIDEO_HEIGHT), BG_DARK)
    draw = ImageDraw.Draw(img)
    _draw_hud_backdrop(draw, "DOSSIER // FILM IDENTIFICATION", brief.get("channel_niche", CHANNEL_NICHE))

    # Central HUD card panel
    px1, py1, px2, py2 = 160, 200, VIDEO_WIDTH - 160, VIDEO_HEIGHT - 190
    draw.rectangle([px1, py1, px2, py2], fill=PANEL_BG, outline=GRID_LINE, width=3)
    draw.rectangle([px1, py1, px1 + 10, py2], fill=ACCENT_CYAN)

    # Subgenre pill
    subgenre = str(brief.get("sci_fi_subgenre", "SCI-FI THRILLER")).upper()
    font_pill = load_font(28, role="bold")
    pb = draw.textbbox((0, 0), subgenre, font=font_pill)
    pill_w = (pb[2] - pb[0]) + 48
    pill_h = (pb[3] - pb[1]) + 22
    draw.rectangle([px1 + 70, py1 + 68, px1 + 70 + pill_w, py1 + 68 + pill_h], fill=ACCENT_AMBER)
    draw.text((px1 + 94, py1 + 78 - pb[1]), subgenre, font=font_pill, fill=BG_DARK)

    # Movie Title
    title = str(brief.get("movie_title", "Untitled Film")).upper()
    font_title = load_font(104, role="bold")
    if len(title) > 22:
        font_title = load_font(82, role="bold")
    next_y = _draw_wrapped_block(
        draw,
        title,
        px1 + 70,
        py1 + 170,
        (px2 - px1) - 140,
        font_title,
        TEXT_PRIMARY,
        line_gap=18,
    )

    # Divider line
    div_y = max(next_y + 34, py1 + 370)
    draw.line([(px1 + 70, div_y), (px2 - 70, div_y)], fill=ACCENT_CYAN, width=3)

    # Metadata grid
    font_label = load_font(24, role="mono")
    font_val = load_font(40, role="bold")
    cols = [
        ("RELEASE YEAR", str(brief.get("year", "N/A"))),
        ("DIRECTED BY", str(brief.get("director", "Unknown"))),
        ("STUDIO", str(brief.get("studio", "Independent"))),
    ]
    col_w = ((px2 - px1) - 140) // 3
    for i, (label, val) in enumerate(cols):
        cx = px1 + 70 + i * col_w
        draw.text((cx, div_y + 38), label, font=font_label, fill=ACCENT_CYAN)
        _draw_wrapped_block(draw, val, cx, div_y + 78, col_w - 30, font_val, TEXT_PRIMARY, line_gap=8)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="PNG")
    return out_path


def render_concept_card(
    movie_title: str,
    headline: str,
    points: list[str],
    out_path: Path,
) -> Path:
    """Render a 1920x1080 schematic concept breakdown card."""
    img = Image.new("RGB", (VIDEO_WIDTH, VIDEO_HEIGHT), BG_DARK)
    draw = ImageDraw.Draw(img)
    _draw_hud_backdrop(draw, "CONCEPT BREAKDOWN // SPECULATIVE MECHANIC", movie_title)

    # Headline
    font_badge = load_font(26, role="mono")
    draw.text((130, 148), "CORE PARADOX / PREMISE ARCHITECTURE", font=font_badge, fill=ACCENT_AMBER)
    font_head = load_font(56, role="bold")
    head_bottom = _draw_wrapped_block(
        draw, headline, 130, 195, VIDEO_WIDTH - 260, font_head, TEXT_PRIMARY, line_gap=12
    )

    # Connector backbone line
    nodes = (points or [headline])[:4]
    top_y = max(head_bottom + 42, 330)
    avail_h = (VIDEO_HEIGHT - 110) - top_y
    node_count = len(nodes)
    card_gap = 22
    card_h = max(110, (avail_h - card_gap * (node_count - 1)) // node_count)

    backbone_x = 185
    if node_count > 1:
        first_cy = top_y + card_h // 2
        last_cy = top_y + (node_count - 1) * (card_h + card_gap) + card_h // 2
        draw.line([(backbone_x, first_cy), (backbone_x, last_cy)], fill=ACCENT_CYAN, width=4)

    font_num = load_font(34, role="mono")
    font_body = load_font(34, role="regular")

    for idx, point in enumerate(nodes, start=1):
        cy1 = top_y + (idx - 1) * (card_h + card_gap)
        cy2 = cy1 + card_h
        mid_y = (cy1 + cy2) // 2

        # Node circle on backbone
        draw.ellipse([backbone_x - 28, mid_y - 28, backbone_x + 28, mid_y + 28], fill=BG_DARK, outline=ACCENT_CYAN, width=4)
        nb = draw.textbbox((0, 0), f"0{idx}", font=font_num)
        draw.text(
            (backbone_x - (nb[2] - nb[0]) // 2 - nb[0], mid_y - (nb[3] - nb[1]) // 2 - nb[1]),
            f"0{idx}",
            font=font_num,
            fill=ACCENT_AMBER,
        )

        # Horizontal connector & panel
        draw.line([(backbone_x + 28, mid_y), (255, mid_y)], fill=ACCENT_CYAN, width=3)
        draw.rectangle([255, cy1, VIDEO_WIDTH - 130, cy2], fill=PANEL_BG, outline=GRID_LINE, width=2)
        draw.rectangle([255, cy1, 263, cy2], fill=ACCENT_AMBER if idx % 2 == 0 else ACCENT_CYAN)

        _draw_wrapped_block(
            draw,
            point,
            295,
            cy1 + max(18, (card_h - 46) // 2 - 8),
            VIDEO_WIDTH - 460,
            font_body,
            TEXT_PRIMARY,
            line_gap=10,
        )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="PNG")
    return out_path


def render_quote_card(movie_title: str, block_title: str, quote_text: str, out_path: Path) -> Path:
    """Render a 1920x1080 analytical pull-quote card."""
    img = Image.new("RGB", (VIDEO_WIDTH, VIDEO_HEIGHT), BG_DARK)
    draw = ImageDraw.Draw(img)
    _draw_hud_backdrop(draw, f"ANALYTICAL NOTE // {block_title}", movie_title)

    px1, py1, px2, py2 = 170, 220, VIDEO_WIDTH - 170, VIDEO_HEIGHT - 200
    draw.rectangle([px1, py1, px2, py2], fill=PANEL_BG, outline=GRID_LINE, width=2)
    draw.rectangle([px1, py1, px1 + 14, py2], fill=ACCENT_AMBER)

    font_mark = load_font(120, role="bold")
    draw.text((px1 + 56, py1 + 36), '"', font=font_mark, fill=ACCENT_CYAN)

    font_quote = load_font(54, role="bold")
    if len(quote_text) > 120:
        font_quote = load_font(44, role="bold")
    _draw_wrapped_block(
        draw,
        quote_text,
        px1 + 72,
        py1 + 165,
        (px2 - px1) - 144,
        font_quote,
        TEXT_PRIMARY,
        line_gap=18,
    )

    font_foot = load_font(26, role="mono")
    draw.text((px1 + 72, py2 - 66), f"SUBJECT: {movie_title.upper()}", font=font_foot, fill=TEXT_MUTED)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="PNG")
    return out_path


def render_scorecard(movie_title: str, scorecard: dict[str, Any], out_path: Path) -> Path:
    """Render the channel's signature 1920x1080 Sci-Fi Scorecard (0-10 bars + verdict stamp)."""
    img = Image.new("RGB", (VIDEO_WIDTH, VIDEO_HEIGHT), BG_DARK)
    draw = ImageDraw.Draw(img)
    _draw_hud_backdrop(draw, "CHANNEL EVALUATION // SCI-FI SCORECARD", movie_title)

    # Header
    font_title = load_font(58, role="bold")
    draw.text((130, 140), f"{movie_title.upper()} — FINAL SCORECARD", font=font_title, fill=TEXT_PRIMARY)
    draw.line([(130, 222), (VIDEO_WIDTH - 130, 222)], fill=GRID_LINE, width=3)

    scores = scorecard.get("scores", {})
    font_metric = load_font(34, role="bold")
    font_score = load_font(36, role="mono")

    bar_x = 130
    bar_w = 1080
    bar_h = 34
    start_y = 285
    row_step = 148

    for idx, metric in enumerate(SCORECARD_METRICS):
        val = float(scores.get(metric, 8.0))
        val = min(max(val, 0.0), 10.0)
        y = start_y + idx * row_step

        draw.text((bar_x, y), metric.upper(), font=font_metric, fill=TEXT_PRIMARY)
        score_str = f"{val:.1f} / 10"
        sb = draw.textbbox((0, 0), score_str, font=font_score)
        draw.text((bar_x + bar_w - (sb[2] - sb[0]), y), score_str, font=font_score, fill=ACCENT_CYAN)

        # Track and fill bar
        by1 = y + 54
        by2 = by1 + bar_h
        draw.rectangle([bar_x, by1, bar_x + bar_w, by2], fill=PANEL_BG, outline=GRID_LINE, width=2)
        fill_w = int((val / 10.0) * (bar_w - 4))
        fill_color = ACCENT_AMBER if val >= 8.5 else ACCENT_CYAN
        if fill_w > 0:
            draw.rectangle([bar_x + 2, by1 + 2, bar_x + 2 + fill_w, by2 - 2], fill=fill_color)

    # Right verdict panel
    vx1, vy1, vx2, vy2 = 1280, 285, VIDEO_WIDTH - 130, 880
    draw.rectangle([vx1, vy1, vx2, vy2], fill=PANEL_BG, outline=ACCENT_CYAN, width=3)

    avg = float(scorecard.get("average", sum(float(scores.get(m, 8.0)) for m in SCORECARD_METRICS) / 4.0))
    font_lbl = load_font(26, role="mono")
    draw.text((vx1 + 42, vy1 + 44), "OVERALL INDEX", font=font_lbl, fill=TEXT_MUTED)

    font_avg = load_font(122, role="bold")
    draw.text((vx1 + 42, vy1 + 88), f"{avg:.1f}", font=font_avg, fill=TEXT_PRIMARY)

    # Verdict seal
    verdict = str(scorecard.get("verdict", "Hidden Gem")).upper()
    seal_color = ACCENT_AMBER if verdict == "HIDDEN GEM" else (ACCENT_CYAN if verdict == "WORTH STREAMING" else "#EF4444")
    draw.rectangle([vx1 + 42, vy1 + 265, vx2 - 42, vy1 + 355], fill=seal_color)
    font_verdict = load_font(42, role="bold")
    vb = draw.textbbox((0, 0), verdict, font=font_verdict)
    v_cx = (vx1 + 42 + vx2 - 42) // 2
    v_cy = (vy1 + 265 + vy1 + 355) // 2
    draw.text((v_cx - (vb[2] - vb[0]) // 2 - vb[0], v_cy - (vb[3] - vb[1]) // 2 - vb[1]), verdict, font=font_verdict, fill=BG_DARK)

    summary = str(scorecard.get("verdict_summary", "")).strip()
    if summary:
        font_sum = load_font(28, role="regular")
        _draw_wrapped_block(draw, summary, vx1 + 42, vy1 + 390, (vx2 - vx1) - 84, font_sum, TEXT_MUTED, line_gap=10)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="PNG")
    return out_path


def _apply_hud_still_overlay(
    img: Image.Image,
    caption: str,
    header_tag: str,
    out_path: Path,
) -> Path:
    """Apply dark contrast grading, HUD brackets, and lower analytical caption."""
    img = ImageEnhance.Brightness(img).enhance(0.68)
    img = ImageEnhance.Contrast(img).enhance(1.12)

    overlay = Image.new("RGBA", (VIDEO_WIDTH, VIDEO_HEIGHT), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    odraw.rectangle([0, VIDEO_HEIGHT - 220, VIDEO_WIDTH, VIDEO_HEIGHT], fill=(11, 15, 23, 205))
    odraw.rectangle([0, 0, VIDEO_WIDTH, 76], fill=(11, 15, 23, 150))

    composed = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
    draw = ImageDraw.Draw(composed)

    m, arm = 48, 36
    x1, y1, x2, y2 = m, m, VIDEO_WIDTH - m, VIDEO_HEIGHT - m
    draw.line([(x1, y1 + arm), (x1, y1), (x1 + arm, y1)], fill=ACCENT_CYAN, width=3)
    draw.line([(x2 - arm, y1), (x2, y1), (x2, y1 + arm)], fill=ACCENT_CYAN, width=3)
    draw.line([(x1, y2 - arm), (x1, y2), (x1 + arm, y2)], fill=ACCENT_CYAN, width=3)
    draw.line([(x2 - arm, y2), (x2, y2), (x2, y2 - arm)], fill=ACCENT_CYAN, width=3)

    font_top = load_font(22, role="mono")
    draw.text((88, 26), header_tag.upper(), font=font_top, fill=ACCENT_CYAN)

    if caption:
        draw.rectangle([88, VIDEO_HEIGHT - 175, 96, VIDEO_HEIGHT - 68], fill=ACCENT_AMBER)
        font_cap = load_font(38, role="bold")
        _draw_wrapped_block(
            draw, caption, 120, VIDEO_HEIGHT - 172, VIDEO_WIDTH - 220, font_cap, TEXT_PRIMARY, line_gap=8
        )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    composed.save(out_path, format="PNG")
    return out_path


def render_procedural_still_card(
    movie_title: str,
    block_title: str,
    caption: str,
    out_path: Path,
    backdrop_path: Path | None = None,
    variant_idx: int = 0,
) -> Path:
    """Render a 1920x1080 HUD still from an official TMDb backdrop or procedural sci-fi plate."""
    if backdrop_path and backdrop_path.exists():
        src = Image.open(backdrop_path).convert("RGB")
        src_ratio = src.width / max(1, src.height)
        target_ratio = VIDEO_WIDTH / VIDEO_HEIGHT
        if src_ratio > target_ratio:
            new_h = VIDEO_HEIGHT
            new_w = int(round(new_h * src_ratio))
        else:
            new_w = VIDEO_WIDTH
            new_h = int(round(new_w / src_ratio))
        resized = src.resize((new_w, new_h), Image.Resampling.LANCZOS)
        left = max(0, (new_w - VIDEO_WIDTH) // 2)
        top = max(0, (new_h - VIDEO_HEIGHT) // 2)
        base = resized.crop((left, top, left + VIDEO_WIDTH, top + VIDEO_HEIGHT))
        return _apply_hud_still_overlay(base, caption, f"DOSSIER VISUAL // {movie_title}", out_path)

    # Procedural sci-fi HUD atmospheric plate (100% original, zero external media required)
    base = Image.new("RGB", (VIDEO_WIDTH, VIDEO_HEIGHT), BG_DARK)
    draw = ImageDraw.Draw(base)
    _draw_hud_backdrop(draw, f"VISUAL DOSSIER // {block_title}", movie_title)

    cx = 960 + ((variant_idx % 3) - 1) * 180
    cy = 480 + ((variant_idx % 2) * 60 - 30)
    for r, col in ((420, GRID_LINE), (310, ACCENT_CYAN), (210, GRID_LINE), (120, ACCENT_AMBER)):
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=col, width=2)
    draw.line([(cx - 480, cy), (cx + 480, cy)], fill=GRID_LINE, width=2)
    draw.line([(cx, cy - 360), (cx, cy + 360)], fill=GRID_LINE, width=2)

    font_mid = load_font(30, role="mono")
    draw.text((130, 180), f"SECTOR // {block_title.upper()}", font=font_mid, fill=TEXT_MUTED)
    return _apply_hud_still_overlay(base, caption, f"FRAME STUDY // {movie_title}", out_path)


def render_still_zoom_base(
    trailer_path: Path,
    timestamp_sec: float,
    caption: str,
    movie_title: str,
    out_path: Path,
) -> Path:
    """Extract a muted frame from trailer.mp4 and stylize it as a 1920x1080 HUD still."""
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        raise RuntimeError("ffmpeg not found on PATH.")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    raw_frame = out_path.with_suffix(".raw.png")

    cmd = [
        ffmpeg,
        "-y",
        "-ss",
        f"{max(0.0, timestamp_sec):.3f}",
        "-i",
        str(trailer_path),
        "-an",
        "-frames:v",
        "1",
        "-vf",
        f"scale={VIDEO_WIDTH}:{VIDEO_HEIGHT}:force_original_aspect_ratio=increase,crop={VIDEO_WIDTH}:{VIDEO_HEIGHT},setsar=1",
        str(raw_frame),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0 or not raw_frame.exists():
        img = Image.new("RGB", (VIDEO_WIDTH, VIDEO_HEIGHT), BG_DARK)
    else:
        img = Image.open(raw_frame).convert("RGB")
        raw_frame.unlink(missing_ok=True)

    return _apply_hud_still_overlay(img, caption, f"FRAME STUDY // {movie_title}", out_path)


def generate_all_cards(slug: str) -> dict[str, Path]:
    """Pre-generate title, concept, quote, and scorecard PNGs for a project."""
    project_dir = get_project_dir(slug)
    brief = json.loads((project_dir / "brief.json").read_text(encoding="utf-8"))
    script = json.loads((project_dir / "script.json").read_text(encoding="utf-8"))
    cards_dir = project_dir / "cards"
    cards_dir.mkdir(parents=True, exist_ok=True)

    generated: dict[str, Path] = {}
    movie_title = brief["movie_title"]

    # Always build shared title_card & scorecard assets
    title_card_path = cards_dir / "title_card.png"
    render_title_card(brief, title_card_path)
    generated["title_card"] = title_card_path

    scorecard_path = cards_dir / "scorecard.png"
    render_scorecard(movie_title, script["scorecard"], scorecard_path)
    generated["scorecard"] = scorecard_path

    for seg in script["segments"]:
        seg_id = seg["id"]
        vtype = seg["visual_type"]
        if vtype == "title_card":
            generated[seg_id] = title_card_path
        elif vtype == "scorecard":
            generated[seg_id] = scorecard_path
        elif vtype == "concept_card":
            out_p = cards_dir / f"{seg_id}_concept.png"
            points = seg.get("concept_points") or [seg.get("on_screen_text", seg["narration"][:110])]
            render_concept_card(movie_title, seg.get("on_screen_text", "Core Concept"), points, out_p)
            generated[seg_id] = out_p
        elif vtype == "quote_card":
            out_p = cards_dir / f"{seg_id}_quote.png"
            render_quote_card(
                movie_title,
                seg.get("block_title", seg["block"]),
                seg.get("on_screen_text", seg["narration"][:120]),
                out_p,
            )
            generated[seg_id] = out_p

    print(f"Generated {len(set(generated.values()))} HUD graphic card(s) in {cards_dir}")
    return generated


def render_youtube_thumbnail(
    brief: dict[str, Any],
    scorecard: dict[str, Any] | None,
    out_path: Path | str,
    backdrop_path: Path | str | None = None,
    thumb_hook: str | None = None,
) -> Path:
    """Render a high-CTR 1280x720 YouTube thumbnail in Subtext Orbit's sci-fi HUD palette."""
    thumb_w, thumb_h = 1280, 720
    dest = Path(out_path)
    dest.parent.mkdir(parents=True, exist_ok=True)

    bg_rgb = (11, 15, 23)
    b_path = Path(backdrop_path) if backdrop_path else None
    if b_path and b_path.exists():
        raw_bg = Image.open(b_path).convert("RGB")
        canvas = ImageOps.fit(raw_bg, (thumb_w, thumb_h), method=Image.Resampling.LANCZOS, centering=(0.55, 0.45))
        canvas = ImageEnhance.Contrast(canvas).enhance(1.14)
        canvas = ImageEnhance.Color(canvas).enhance(1.10)
    else:
        canvas = Image.new("RGB", (thumb_w, thumb_h), bg_rgb)
        bg_draw = ImageDraw.Draw(canvas)
        for r, col in ((340, GRID_LINE), (245, ACCENT_CYAN), (155, GRID_LINE), (85, ACCENT_AMBER)):
            bg_draw.ellipse([930 - r, 360 - r, 930 + r, 360 + r], outline=col, width=3)

    # Dark horizontal scrim (strong left legibility for title, open backdrop on right) + subtle top/bottom vignette
    scrim = Image.new("RGBA", (thumb_w, thumb_h), (0, 0, 0, 0))
    scrim_draw = ImageDraw.Draw(scrim)
    for x in range(thumb_w):
        if x < 540:
            alpha = 228
        elif x < 1020:
            t = (x - 540) / 480.0
            alpha = int(228 - t * 172)
        else:
            alpha = 56
        scrim_draw.line([(x, 0), (x, thumb_h)], fill=(11, 15, 23, alpha))
    for y in range(70):
        va = int(120 * (1.0 - y / 70.0))
        scrim_draw.line([(0, y), (thumb_w, y)], fill=(11, 15, 23, va))
        scrim_draw.line([(0, thumb_h - 1 - y), (thumb_w, thumb_h - 1 - y)], fill=(11, 15, 23, va))

    canvas = Image.alpha_composite(canvas.convert("RGBA"), scrim).convert("RGB")
    draw = ImageDraw.Draw(canvas)

    # Subtle technical HUD grid & corner brackets
    draw.rectangle([24, 20, thumb_w - 24, thumb_h - 20], outline="#1E293B", width=2)
    leg = 44
    for cx, cy, sx, sy in (
        (24, 20, 1, 1),
        (thumb_w - 24, 20, -1, 1),
        (24, thumb_h - 20, 1, -1),
        (thumb_w - 24, thumb_h - 20, -1, -1),
    ):
        draw.line([(cx, cy), (cx + sx * leg, cy)], fill=ACCENT_CYAN, width=4)
        draw.line([(cx, cy), (cx, cy + sy * leg)], fill=ACCENT_CYAN, width=4)

    # Vertical cyan HUD guide along left text block
    draw.rectangle([62, 162, 71, 560], fill=ACCENT_CYAN)

    # Top-left amber scorecard / hook pill
    sc = scorecard or {}
    verdict = str(sc.get("verdict") or "HIDDEN GEM").strip().upper()
    avg_val = sc.get("average")
    badge_text = f"{verdict}  //  {float(avg_val):.1f}/10" if avg_val is not None else f"{verdict}  //  SCI-FI ESSAY"
    font_badge = load_font(27, role="bold")
    bb = draw.textbbox((0, 0), badge_text, font=font_badge)
    pill_w = (bb[2] - bb[0]) + 42
    pill_h = (bb[3] - bb[1]) + 22
    draw.rectangle([62, 58, 62 + pill_w, 58 + pill_h], fill=ACCENT_AMBER)
    draw.text((83, 68 - bb[1]), badge_text, font=font_badge, fill=BG_DARK)

    # Top-right left clean so the film backdrop breathes on small screens

    # Main bold movie title (auto-scaled so 1-3 lines always stay bold and unobstructed)
    movie_title = str(brief.get("movie_title", "Untitled Sci-Fi")).strip().upper()
    max_title_w = 720
    font_title = load_font(92, role="bold")
    lines = _wrap_text(draw, movie_title, font_title, max_title_w)
    if len(lines) > 2 or len(movie_title) > 16:
        font_title = load_font(76, role="bold")
        lines = _wrap_text(draw, movie_title, font_title, max_title_w)
    if len(lines) > 3:
        font_title = load_font(62, role="bold")
        lines = _wrap_text(draw, movie_title, font_title, max_title_w)[:3]

    cur_y = 170
    for line in lines:
        lb = draw.textbbox((0, 0), line, font=font_title)
        lh = lb[3] - lb[1]
        draw.text((98 + 4, cur_y - lb[1] + 4), line, font=font_title, fill="#030712")
        draw.text((98, cur_y - lb[1]), line, font=font_title, fill="#FFFFFF")
        cur_y += lh + 16

    # Year & subgenre cyan line under title
    year = brief.get("year", "")
    subgenre = str(brief.get("sci_fi_subgenre", "SCI-FI THRILLER")).strip().upper()
    meta_line = f"{year}  //  {subgenre}" if year else subgenre
    font_meta = load_font(31, role="mono")
    _draw_wrapped_block(draw, meta_line, 98, max(cur_y + 24, 300), 700, font_meta, ACCENT_CYAN, line_gap=8)

    # Bottom-left high-CTR analytical hook tag (custom per movie or varied fallback)
    if thumb_hook and str(thumb_hook).strip():
        hook_tag = str(thumb_hook).strip().upper()[:38]
    else:
        fallback_hooks = [
            "ZERO HYPE. PURE GENIUS.",
            "MIND-BENDING PUZZLE",
            "THE ENDING CHANGES ALL",
            "FORGOTTEN SCI-FI GEM",
            "SMARTEST SCI-FI TWIST",
            "PURE PARANOIA CRAFT",
        ]
        seed = str(brief.get("slug") or brief.get("movie_title") or "scifi").lower().encode("utf-8")
        hook_tag = fallback_hooks[zlib.crc32(seed) % len(fallback_hooks)]
    font_hook = load_font(28, role="bold")
    hb = draw.textbbox((0, 0), hook_tag, font=font_hook)
    hw = (hb[2] - hb[0]) + 34
    hh = (hb[3] - hb[1]) + 20
    hy = 594
    draw.rectangle([98, hy, 98 + hw, hy + hh], fill="#111827", outline=GRID_LINE, width=2)
    draw.text((115, hy + 9 - hb[1]), hook_tag, font=font_hook, fill=TEXT_PRIMARY)

    if dest.suffix.lower() in {".jpg", ".jpeg"}:
        canvas.save(dest, format="JPEG", quality=94, optimize=True)
    else:
        canvas.save(dest, format="PNG")
    print(f"Rendered YouTube thumbnail ({thumb_w}x{thumb_h}): {dest}")
    return dest
