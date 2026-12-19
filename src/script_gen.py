"""Sci-fi video essay script generation via the Google GenAI Interactions API."""

from __future__ import annotations

import json
import re
import time
import zlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from google import genai
from google.genai import types

from .config import (
    BLOCK_TITLES,
    CHANNEL_NICHE,
    GEMINI_API_KEY,
    GEMINI_MODEL,
    MAX_CLIP_DURATION,
    MIN_CLIP_DURATION,
    MIN_ORIGINAL_VISUAL_RATIO,
    ORIGINAL_VISUAL_TYPES,
    SCORECARD_METRICS,
    SCORECARD_VERDICTS,
    SCRIPT_BLOCKS,
    VISUAL_TYPES,
    get_project_dir,
)

FORBIDDEN_CLICHES = [
    "in a world where",
    "delve into",
    "tapestry",
    "testament to",
    "rollercoaster",
    "let's dive in",
    "without further ado",
    "mind-bending masterpiece",
    "buckle up",
]

SCRIPT_RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "title_options": {
            "type": "array",
            "items": {"type": "string"},
            "description": "3 high-CTR YouTube titles in English tailored to underrated sci-fi fans.",
        },
        "thumb_hook": {
            "type": "string",
            "description": "Punchy 2-to-4 word uppercase thumbnail hook in English (do not repeat movie title).",
        },
        "segments": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "block": {"type": "string", "enum": SCRIPT_BLOCKS},
                    "narration": {"type": "string"},
                    "visual_type": {"type": "string", "enum": VISUAL_TYPES},
                    "on_screen_text": {"type": "string"},
                    "clip_duration_max": {"type": "number"},
                    "concept_points": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                },
                "required": [
                    "id",
                    "block",
                    "narration",
                    "visual_type",
                    "on_screen_text",
                    "clip_duration_max",
                ],
            },
        },
        "scorecard": {
            "type": "object",
            "properties": {
                "scores": {
                    "type": "object",
                    "properties": {
                        "Concept & Worldbuilding": {"type": "number"},
                        "Mind-Bend Factor": {"type": "number"},
                        "Pacing & Tension": {"type": "number"},
                        "Rewatch Value": {"type": "number"},
                    },
                    "required": SCORECARD_METRICS,
                },
                "verdict": {"type": "string", "enum": SCORECARD_VERDICTS},
                "verdict_summary": {"type": "string"},
            },
            "required": ["scores", "verdict", "verdict_summary"],
        },
    },
    "required": ["title_options", "segments", "scorecard"],
}

SYSTEM_PROMPT = f"""You are the lead writer for an analytical English-language YouTube channel focused on "{CHANNEL_NICHE}".
Your voiceover style is sharp, understated, atmospheric, and deeply informed about cinema craft and speculative fiction — closer to Every Frame a Painting meets a late-night sci-fi dossier.

STRICT EDITORIAL RULES:
1. Target an 8 to 10 minute video (~1,250 to 1,450 words across 24 to 30 segments).
2. Write natural spoken English. NEVER use generic AI filler or clichés such as: {", ".join(FORBIDDEN_CLICHES)}.
3. Follow the exact 6-block progression in order:
   - hook (0-20s: 1-2 crisp segments explaining why almost nobody saw this film and why it hits harder than its reputation)
   - premise_no_spoilers (set up the premise and central stakes WITHOUT spoiling twists or the ending)
   - why_it_was_overlooked (release context, studio marketing misses, budget scale, or bad timing)
   - concept_breakdown (deep analysis of the core sci-fi premise, rules, paradox, or worldbuilding)
   - craft_and_tension (directing choices, performances, cinematography, sound design, pacing)
   - verdict (final takeaway + explicit discussion of the Sci-Fi Scorecard and final verdict seal)
4. Ground the analysis directly in the creator's thesis, notes, and release context from brief.json.
5. Visual variety & Anti-Content-ID rules:
   - Use all visual types strategically: title_card (early), trailer_clip, still_zoom, concept_card (especially in concept_breakdown), quote_card, and scorecard (in verdict).
   - At least 50% of segments MUST use authored/original visuals (title_card, concept_card, quote_card, scorecard, still_zoom).
   - Every segment's clip_duration_max MUST be <= 4.5 (between 3.0 and 4.5).
   - For concept_card segments, include 3-4 concise bullet strings in concept_points.
   - Keep on_screen_text concise (<= 110 chars) so it renders cleanly inside 1920x1080 HUD cards.
6. Provide 3 strong, curiosity-driven English YouTube title options (high CTR, honest, no clickbait lies) and a punchy 2-to-4 word `thumb_hook` for the thumbnail (without repeating the movie title).
"""


def _strip_json_fences(raw_text: str) -> str:
    """Remove optional markdown code fences around JSON output."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


def _validate_and_normalize_script(data: dict[str, Any], brief: dict[str, Any]) -> dict[str, Any]:
    """Enforce block order, clip duration caps, required cards, and >=45% original visuals."""
    raw_segments = data.get("segments")
    if not isinstance(raw_segments, list) or not raw_segments:
        raise ValueError("Generated script contains no segments.")

    block_rank = {name: idx for idx, name in enumerate(SCRIPT_BLOCKS)}
    segments: list[dict[str, Any]] = []

    for i, seg in enumerate(raw_segments, start=1):
        block = seg.get("block", "premise_no_spoilers")
        if block not in block_rank:
            block = "concept_breakdown"
        visual_type = seg.get("visual_type", "still_zoom")
        if visual_type not in VISUAL_TYPES:
            visual_type = "still_zoom"

        try:
            dur_cap = float(seg.get("clip_duration_max", MAX_CLIP_DURATION))
        except (TypeError, ValueError):
            dur_cap = MAX_CLIP_DURATION
        dur_cap = round(min(max(dur_cap, MIN_CLIP_DURATION), MAX_CLIP_DURATION), 2)

        narration = str(seg.get("narration", "")).strip()
        if not narration:
            continue

        on_screen = str(seg.get("on_screen_text", "")).strip() or narration[:90]
        concept_points = seg.get("concept_points")
        if isinstance(concept_points, list):
            concept_points = [str(p).strip() for p in concept_points if str(p).strip()][:4]
        else:
            concept_points = []

        segments.append(
            {
                "id": f"seg_{i:02d}",
                "block": block,
                "block_title": BLOCK_TITLES[block],
                "narration": narration,
                "visual_type": visual_type,
                "on_screen_text": on_screen,
                "clip_duration_max": dur_cap,
                "concept_points": concept_points,
            }
        )

    if not segments:
        raise ValueError("All generated segments had empty narration.")

    # Stable-sort by editorial block order and re-number IDs
    segments.sort(key=lambda s: block_rank[s["block"]])
    for idx, seg in enumerate(segments, start=1):
        seg["id"] = f"seg_{idx:02d}"

    # Guarantee presence of key card types
    present_types = {s["visual_type"] for s in segments}
    if "title_card" not in present_types:
        target = next((s for s in segments if s["block"] == "premise_no_spoilers"), segments[0])
        target["visual_type"] = "title_card"
    if "concept_card" not in present_types:
        target = next((s for s in segments if s["block"] == "concept_breakdown"), segments[len(segments) // 2])
        target["visual_type"] = "concept_card"
        if not target["concept_points"]:
            target["concept_points"] = brief.get("my_notes", [])[:3] or [brief.get("my_thesis", "Core speculative premise")]
    if "quote_card" not in present_types:
        target = next((s for s in segments if s["block"] == "craft_and_tension"), segments[max(0, len(segments) - 2)])
        target["visual_type"] = "quote_card"
    if "scorecard" not in present_types:
        target = next((s for s in reversed(segments) if s["block"] == "verdict"), segments[-1])
        target["visual_type"] = "scorecard"

    # Enforce >= 45% original visual ratio across segments
    min_original_count = max(1, int(len(segments) * MIN_ORIGINAL_VISUAL_RATIO + 0.9999))
    original_count = sum(1 for s in segments if s["visual_type"] in ORIGINAL_VISUAL_TYPES)
    if original_count < min_original_count:
        for seg in segments:
            if original_count >= min_original_count:
                break
            if seg["visual_type"] == "trailer_clip":
                seg["visual_type"] = "still_zoom"
                original_count += 1

    # Normalize scorecard
    raw_sc = data.get("scorecard") or {}
    raw_scores = raw_sc.get("scores") or {}
    scores: dict[str, float] = {}
    for metric in SCORECARD_METRICS:
        try:
            val = float(raw_scores.get(metric, 8.0))
        except (TypeError, ValueError):
            val = 8.0
        scores[metric] = round(min(max(val, 0.0), 10.0), 1)

    verdict = raw_sc.get("verdict", "Hidden Gem")
    if verdict not in SCORECARD_VERDICTS:
        verdict = "Hidden Gem"

    titles = [str(t).strip() for t in (data.get("title_options") or []) if str(t).strip()][:3]
    while len(titles) < 3:
        fallback_titles = [
            f"Why Almost Nobody Saw {brief['movie_title']} ({brief['year']})",
            f"{brief['movie_title']}: The Underrated {brief['sci_fi_subgenre'].title()} Thriller You Missed",
            f"The Brilliant Sci-Fi Concept Hidden Inside {brief['movie_title']}",
        ]
        titles.append(fallback_titles[len(titles)])

    total_words = sum(len(s["narration"].split()) for s in segments)
    est_minutes = round(total_words / 145.0, 2)
    orig_ratio = round(original_count / len(segments), 3)

    raw_hook = str(data.get("thumb_hook", "")).strip()
    thumb_hook = raw_hook[:40].upper() if raw_hook else _build_varied_thumb_hook(
        brief["movie_title"], brief.get("slug", "")
    )

    return {
        "slug": brief["slug"],
        "movie_title": brief["movie_title"],
        "year": brief["year"],
        "channel_niche": brief.get("channel_niche", CHANNEL_NICHE),
        "title_options": titles,
        "thumb_hook": thumb_hook,
        "segments": segments,
        "scorecard": {
            "scores": scores,
            "average": round(sum(scores.values()) / len(scores), 1),
            "verdict": verdict,
            "verdict_summary": str(raw_sc.get("verdict_summary", brief.get("my_thesis", ""))).strip(),
        },
        "stats": {
            "segment_count": len(segments),
            "word_count": total_words,
            "estimated_runtime_min": est_minutes,
            "original_visual_ratio": orig_ratio,
        },
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


def _build_varied_thumb_hook(title: str, slug: str) -> str:
    """Return a short deterministic 2-to-4 word high-CTR thumbnail hook."""
    hooks = [
        "ZERO HYPE. PURE GENIUS.",
        "MIND-BENDING PUZZLE",
        "THE ENDING CHANGES ALL",
        "FORGOTTEN SCI-FI GEM",
        "SMARTEST SCI-FI TWIST",
        "PURE PARANOIA CRAFT",
    ]
    seed = (slug or title).strip().lower().encode("utf-8")
    return hooks[zlib.crc32(seed) % len(hooks)]


def _build_varied_titles(title: str, year: int, subgenre: str, slug: str) -> list[str]:
    """Return 3 deterministic, varied high-CTR YouTube title options for a sci-fi essay."""
    sg = re.sub(r"\bAi\b", "AI", subgenre.strip().title() or "Sci-Fi")
    templates = [
        f"Why {title} ({year}) Outsmarts Modern Sci-Fi",
        f"The Disturbing Genius of {title} ({year})",
        f"How {title} Quietly Redefined {sg}",
        f"{title} ({year}): The Smartest {sg} You Missed",
        f"Inside the Mind-Bending Puzzle of {title} ({year})",
        f"Why {title} Hits Harder Today Than in {year}",
        f"The Overlooked Sci-Fi Gem Nobody Talks About: {title}",
        f"What Big-Budget Sci-Fi Gets Wrong — And {title} Nailed",
    ]
    seed = (slug or title).strip().lower().encode("utf-8")
    idx = zlib.crc32(seed) % len(templates)
    return [
        templates[idx],
        templates[(idx + 2) % len(templates)],
        templates[(idx + 5) % len(templates)],
    ]


def build_deterministic_script(brief: dict[str, Any]) -> dict[str, Any]:
    """Build a structured 6-block analytical script without paid AI calls (zero-credit fallback)."""
    slug = str(brief.get("slug", "")).strip()
    title = str(brief.get("movie_title", "Untitled Sci-Fi")).strip()
    year = int(brief.get("year", 2010))
    director = str(brief.get("director", "the director")).strip()
    studio = str(brief.get("studio", "an independent distributor")).strip()
    subgenre = str(brief.get("sci_fi_subgenre", "sci-fi thriller")).strip()
    why_overlooked = str(brief.get("why_overlooked", "It released quietly with minimal marketing.")).strip()
    thesis = str(brief.get("my_thesis", "Its central speculative concept carries lasting tension.")).strip()
    notes = [str(n).strip() for n in (brief.get("my_notes") or []) if str(n).strip()]
    overview = str(brief.get("overview", "")).strip()

    while len(notes) < 3:
        notes.append(f"Lean storytelling keeps the focus tightly on {subgenre} consequences.")

    premise_extra = (
        overview
        if overview
        else f"Directed by {director}, the story drops ordinary characters into an escalating {subgenre} anomaly where every rule has real human stakes."
    )

    extra_note = (
        f" {notes[3]}"
        if len(notes) > 3 and notes[3] and notes[3] not in {notes[0], notes[1], notes[2]}
        else ""
    )
    hook_idx = zlib.crc32(((slug or title).strip().lower()).encode("utf-8")) % 4
    hook_openers = [
        (
            f"Most big-budget sci-fi fades the moment the credits roll. "
            f"Yet back in {year}, {title} delivered a razor-sharp {subgenre} premise with a fraction of the hype."
        ),
        (
            f"Every decade produces a handful of cerebral sci-fi films that audiences sleep on at release. "
            f"{title}, released in {year}, is one of the sharpest examples in modern genre cinema."
        ),
        (
            f"You do not need a two-hundred-million-dollar spectacle to bend an audience's perception of reality. "
            f"In {year}, director {director} proved that with {title} — a lean {subgenre} standout that demands a second look."
        ),
        (
            f"Some sci-fi stories rely on noisy exposition. {title} trusts its audience enough to let paranoia, "
            f"subtext, and strict speculative rules do the heavy lifting."
        ),
    ]

    raw_segments = [
        {
            "block": "hook",
            "narration": hook_openers[hook_idx],
            "visual_type": "title_card",
            "on_screen_text": f"{title.upper()} ({year}) // OVERLOOKED {subgenre.upper()}",
            "clip_duration_max": 4.2,
        },
        {
            "block": "hook",
            "narration": f"Here is why {title} deserves a spot at the top of your watchlist, without spoiling its biggest turns.",
            "visual_type": "trailer_clip",
            "on_screen_text": f"{thesis[:105]}",
            "clip_duration_max": 4.0,
        },
        {
            "block": "premise_no_spoilers",
            "narration": (
                f"Keeping things strictly spoiler-free: {premise_extra} "
                f"What makes the setup immediately gripping is how grounded the characters feel before the speculative premise tightens around them."
            ),
            "visual_type": "still_zoom",
            "on_screen_text": f"PREMISE (NO SPOILERS): {title} ({year}) — {subgenre.title()}",
            "clip_duration_max": 4.2,
        },
        {
            "block": "why_it_was_overlooked",
            "narration": (
                f"So why did {title} fly under the radar when it arrived in {year}? "
                f"{why_overlooked} Released through {studio}, it never got the massive promotional push reserved for franchise sequels."
            ),
            "visual_type": "quote_card",
            "on_screen_text": why_overlooked[:110],
            "clip_duration_max": 4.2,
        },
        {
            "block": "concept_breakdown",
            "narration": (
                f"At its core, {title} works because {thesis} "
                f"Instead of drowning the audience in empty jargon, {director} treats the sci-fi premise as a strict set of dramatic rules."
            ),
            "visual_type": "concept_card",
            "on_screen_text": thesis[:105],
            "clip_duration_max": 4.4,
            "concept_points": notes[:4],
        },
        {
            "block": "concept_breakdown",
            "narration": (
                f"Look closely at how those ideas stack together: {notes[0]} "
                f"And just as importantly, {notes[1]}"
            ),
            "visual_type": "still_zoom",
            "on_screen_text": notes[0][:105],
            "clip_duration_max": 4.2,
        },
        {
            "block": "craft_and_tension",
            "narration": (
                f"What elevates {title} beyond a clever Wikipedia summary is pure filmmaking craft. "
                f"{notes[2]} Every scene uses restraint, pacing, and atmosphere to earn real suspense."
            ),
            "visual_type": "quote_card",
            "on_screen_text": notes[2][:108],
            "clip_duration_max": 4.2,
        },
        {
            "block": "craft_and_tension",
            "narration": (
                f"Even on a modest scale, {director} builds dread through framing, sound texture, and choices that force the viewer to pay attention to small details."
                f"{extra_note}"
            ),
            "visual_type": "trailer_clip",
            "on_screen_text": f"Directed by {director} // {studio}",
            "clip_duration_max": 4.0,
        },
        {
            "block": "verdict",
            "narration": (
                f"On the Subtext Orbit Scorecard, {title} scores high for concept, mind-bend payoff, tension, and rewatch value. "
                f"If you want smart {subgenre} cinema that respects your intelligence, this one is an easy Hidden Gem."
            ),
            "visual_type": "scorecard",
            "on_screen_text": f"FINAL VERDICT: HIDDEN GEM — {title.upper()} ({year})",
            "clip_duration_max": 4.5,
        },
    ]

    rating = float(brief.get("tmdb_rating", 0) or 0)
    base_score = 8.6 if rating <= 0 else round(min(9.5, max(7.6, rating + 1.2)), 1)

    scores_map = {
        "Concept & Worldbuilding": min(9.6, round(base_score + 0.4, 1)),
        "Mind-Bend Factor": min(9.5, round(base_score + 0.3, 1)),
        "Pacing & Tension": base_score,
        "Rewatch Value": min(9.6, round(base_score + 0.5, 1)),
    }
    avg_score = round(sum(scores_map.values()) / len(scores_map), 1)
    verdict = "Hidden Gem" if avg_score >= 8.5 else ("Worth Streaming" if avg_score >= 7.2 else "Skip")

    payload = {
        "title_options": _build_varied_titles(title, year, subgenre, slug),
        "thumb_hook": _build_varied_thumb_hook(title, slug),
        "segments": raw_segments,
        "scorecard": {
            "scores": scores_map,
            "verdict": verdict,
            "verdict_summary": thesis[:140],
        },
    }
    return _validate_and_normalize_script(payload, brief)


def generate_script(
    slug: str,
    model: str | None = None,
    force: bool = False,
    allow_fallback: bool = False,
) -> Path:
    """Generate script.json from brief.json via Gemini Interactions API (with optional zero-AI fallback)."""
    project_dir = get_project_dir(slug)
    brief_path = project_dir / "brief.json"
    script_path = project_dir / "script.json"

    if not brief_path.exists():
        raise FileNotFoundError(f"brief.json not found at {brief_path}. Run `python main.py init` first.")
    if script_path.exists() and not force:
        raise FileExistsError(
            f"script.json already exists at {script_path}. Pass --force to overwrite."
        )

    brief = json.loads(brief_path.read_text(encoding="utf-8"))
    chosen_model = model or GEMINI_MODEL
    normalized: dict[str, Any] | None = None

    generation_source = "gemini"
    generation_error: str | None = None

    if GEMINI_API_KEY:
        user_prompt = (
            "Write a complete 8-to-10 minute YouTube sci-fi video essay script as JSON matching the schema.\n\n"
            f"MOVIE BRIEF:\n{json.dumps(brief, indent=2, ensure_ascii=False)}\n\n"
            "Remember: return ONLY valid JSON matching the response schema, no spoilers in premise_no_spoilers, "
            "clip_duration_max <= 4.5 on every segment, and at least 50% authored visuals."
        )
        client = genai.Client(api_key=GEMINI_API_KEY)
        last_exc: Exception | None = None
        for attempt in range(1, 4):
            try:
                print(
                    f"Generating script with model={chosen_model} "
                    f"(attempt {attempt}/3) for '{brief['movie_title']}'..."
                )
                response = client.models.generate_content(
                    model=chosen_model,
                    contents=user_prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=SYSTEM_PROMPT,
                        response_mime_type="application/json",
                        response_schema=SCRIPT_RESPONSE_SCHEMA,
                    ),
                )
                raw_text = getattr(response, "text", None) or ""
                if not raw_text.strip():
                    raise RuntimeError("Gemini API returned empty response text.")
                parsed = json.loads(_strip_json_fences(raw_text))
                normalized = _validate_and_normalize_script(parsed, brief)
                generation_source = "gemini"
                generation_error = None
                break
            except Exception as exc:
                last_exc = exc
                generation_error = str(exc)[:300]
                if attempt < 3:
                    wait_s = 2 * attempt
                    print(f"[WARN] Gemini attempt {attempt} failed ({exc}); retrying in {wait_s}s...")
                    time.sleep(wait_s)
        if normalized is None:
            if not allow_fallback:
                raise RuntimeError(f"Gemini generation failed after 3 attempts: {last_exc}") from last_exc
            print(f"[WARN] Gemini generation failed ({last_exc}); using deterministic fallback script.")
    elif not allow_fallback:
        raise RuntimeError(
            "GEMINI_API_KEY is missing. Copy .env.example to .env and set GEMINI_API_KEY."
        )
    else:
        generation_error = "GEMINI_API_KEY is missing"

    if normalized is None:
        print(f"Generating deterministic zero-credit script for '{brief['movie_title']}'...")
        normalized = build_deterministic_script(brief)
        generation_source = "deterministic_fallback"

    normalized["generation_source"] = generation_source
    normalized["generation_error"] = generation_error

    script_path.write_text(json.dumps(normalized, indent=2, ensure_ascii=False), encoding="utf-8")

    stats = normalized["stats"]
    sc = normalized["scorecard"]
    print("\n=== SCRIPT GENERATED (STOPPING FOR MANUAL REVIEW) ===")
    print(f"Saved: {script_path}")
    print(f"Segments: {stats['segment_count']} | Words: {stats['word_count']} (~{stats['estimated_runtime_min']} min)")
    print(f"Original visual segment ratio: {stats['original_visual_ratio'] * 100:.1f}%")
    print(f"Scorecard: {sc['scores']} -> Verdict: {sc['verdict']} ({sc['average']}/10)")
    print("\nReview/edit script.json if desired, then run:")
    print(f"  python main.py render --slug {slug}")
    return script_path
