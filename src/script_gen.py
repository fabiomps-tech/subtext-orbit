"""Sci-fi video essay scripts without AI: authored JSON first, deterministic builder second."""

from __future__ import annotations

import json
import random
import re
import zlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import script_banks as banks
from .config import (
    BLOCK_TITLES,
    CHANNEL_NICHE,
    MAX_CLIP_DURATION,
    MIN_CLIP_DURATION,
    MIN_ORIGINAL_VISUAL_RATIO,
    ORIGINAL_VISUAL_TYPES,
    SCORECARD_METRICS,
    SCORECARD_VERDICTS,
    SCRIPT_BLOCKS,
    SCRIPTS_DIR,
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

MAX_ON_SCREEN_CHARS = 110
MIN_SEGMENTS = 18
MAX_SEGMENTS = 24
# en-US-ChristopherNeural at -5% measured ~152 words/min, so this range lands between 6.7 and 8.1 min.
TARGET_MIN_WORDS = 1030
TARGET_MAX_WORDS = 1230


def _validate_and_normalize_script(data: dict[str, Any], brief: dict[str, Any]) -> dict[str, Any]:
    """Enforce block order, clip duration caps, required cards, and >=50% original visuals."""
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

        on_screen = _clip(str(seg.get("on_screen_text", "")).strip() or narration)
        concept_points = seg.get("concept_points")
        if isinstance(concept_points, list):
            concept_points = [str(p).strip() for p in concept_points if str(p).strip()][:4]
        else:
            concept_points = []

        segments.append(
            {
                "id": f"seg_{i:02d}",
                "block": block,
                "block_title": str(seg.get("block_title") or BLOCK_TITLES[block]).strip(),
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

    # Enforce >= 50% original visual ratio across segments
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

    result = {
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
    if isinstance(data.get("custom_description"), str) and data["custom_description"].strip():
        result["custom_description"] = data["custom_description"].strip()
    if isinstance(data.get("custom_tags"), list) and data["custom_tags"]:
        result["custom_tags"] = [str(t).strip() for t in data["custom_tags"] if str(t).strip()]
    return result


def _build_varied_thumb_hook(title: str, slug: str) -> str:
    """Return a deterministic neutral thumbnail hook for authored scripts that omit one."""
    hooks = banks.THUMB_HOOKS["general"]
    return hooks[_seed(slug or title) % len(hooks)]


def _seed(slug: str) -> int:
    """Stable per-film seed (identical on every machine and run)."""
    return zlib.crc32(slug.strip().lower().encode("utf-8"))


def _pick_family(subgenre: str) -> str:
    """Map a free-form subgenre label to one of the phrase-bank families."""
    for family, pattern in banks.FAMILY_PATTERNS:
        if re.search(pattern, subgenre, re.IGNORECASE):
            return family
    return "general"


def _clip(text: str, limit: int = MAX_ON_SCREEN_CHARS) -> str:
    """Shorten text at a word boundary so it fits the HUD cards."""
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    return text[: limit - 3].rsplit(" ", 1)[0].rstrip(",;:.") + "..."


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[\"'A-Z0-9])", " ".join(text.split())) if s.strip()]


def _clean(text: str, max_words: int = 80) -> str:
    """Normalize external text: drop cliché sentences, cap length, end with punctuation."""
    kept: list[str] = []
    count = 0
    for sentence in _sentences(text):
        if any(c in sentence.lower() for c in FORBIDDEN_CLICHES):
            continue
        count += len(sentence.split())
        if kept and count > max_words:
            break
        kept.append(sentence)
    result = " ".join(kept)
    return result if not result or result[-1] in ".!?\"'" else result + "."


_VERB_OPENERS = (
    "accumulates|asks|balances|builds|delays|demonstrates|explores|frames|holds|intercuts|proves|questions|"
    "raises|refuses|shows|treats|uses|struggled|suffered|marks|turns|gradually \\w+s|quietly \\w+s"
)
_PARTICIPLE_OPENERS = (
    "admired|based|compared|crafted|delayed|dismissed|grouped|lumped|made|marketed|often grouped|produced|"
    "recut|released|shot|sold|treated"
)
_NOUN_FRAGMENT = re.compile(r"^(a |an )?(?=[\w\s,-]{0,30}?\b(release|film|feature|indie|gem|title)\b)", re.IGNORECASE)


def _to_sentence(note: str) -> str:
    """Turn a telegraphic queue note ('Uses practical sets.') into a spoken sentence."""
    note = _clean(note, max_words=60)
    lowered = note[:1].lower() + note[1:]
    if re.match(rf"^({_VERB_OPENERS})\b", note, re.IGNORECASE):
        return f"It {lowered}"
    if re.match(rf"^({_PARTICIPLE_OPENERS})\b", note, re.IGNORECASE):
        return f"It {'is' if lowered.startswith('based') else 'was'} {lowered}"
    if note.lower().startswith("same director as"):
        return f"It comes from the {lowered}"
    return note


def _why_sentence(why: str) -> str:
    """Like _to_sentence, plus noun fragments such as 'A small release in 2016 with...'."""
    sentence = _to_sentence(why)
    if sentence[:3] != "It " and _NOUN_FRAGMENT.match(sentence) and not re.match(r"^(its|the)\b", sentence, re.I):
        body = sentence[:1].lower() + sentence[1:]
        return f"It was {body}" if re.match(r"^an? ", body) else f"It was a {body}"
    return sentence


def _join(items: list[str], conj: str = "and") -> str:
    if len(items) < 2:
        return "".join(items)
    return f"{', '.join(items[:-1])}{',' if len(items) > 2 else ''} {conj} {items[-1]}"


def _money(amount: int) -> str:
    """Format dollars for narration: 15000000 -> '15 million dollars'."""
    if amount >= 1_000_000_000:
        return f"{amount / 1_000_000_000:.1f} billion dollars"
    if amount >= 1_000_000:
        return f"{amount / 1_000_000:.1f}".removesuffix(".0") + " million dollars"
    return f"{round(amount, -3):,} dollars"


def _money_segment(budget: int, revenue: int) -> tuple[str, str] | None:
    """Compare budget and box office, stating only what the two figures support."""
    if budget < 10_000 or revenue < 10_000:
        return None
    ratio = revenue / budget
    if ratio < 1:
        reading = "Theaters alone never returned the production cost, and that kind of number follows a film around for years."
    elif ratio < 2.5:
        reading = (
            "That looks respectable until you remember that cinemas keep a share of every ticket "
            "and marketing is paid for separately. It is not the sort of result that gets a film talked about."
        )
    else:
        reading = (
            "So people did pay to see it. Being overlooked, in this case, is less about money and more about "
            "how rarely it comes up when the best of the genre is discussed."
        )
    narration = (
        f"The numbers help. TMDb lists a budget of about {_money(budget)} and a worldwide gross of about "
        f"{_money(revenue)}. {reading}"
    )
    return narration, f"BUDGET ${budget:,} // BOX OFFICE ${revenue:,}"


def _wikipedia_context(extract: str) -> str:
    """Keep only production/reception sentences; plot sentences could spoil the film."""
    wanted = re.compile(
        r"premiered|released|grossed|box office|budget|critics|reviews|award|nominat|filmed|principal photography",
        re.IGNORECASE,
    )
    plot = re.compile(r"\b(follows|tells the story|stars|plot|set in|revolves|centers)\b", re.IGNORECASE)
    picked = [s for s in _sentences(extract) if wanted.search(s) and not plot.search(s)]
    return _clean(" ".join(picked[:2]), max_words=55)


def _build_scorecard(brief: dict[str, Any], family: str, rng: random.Random) -> dict[str, Any]:
    """Derive the scorecard from the TMDb rating plus the family emphasis and a small seeded spread."""
    rating = float(brief.get("tmdb_rating", 0) or 0)
    base = 8.4 if rating <= 0 else min(9.0, max(7.2, rating + 1.2))
    scores = {
        metric: round(min(9.6, max(6.5, base + offset + rng.choice((-0.2, -0.1, 0.0, 0.1, 0.2)))), 1)
        for metric, offset in zip(SCORECARD_METRICS, banks.SCORE_OFFSETS[family])
    }
    average = round(sum(scores.values()) / len(scores), 1)
    verdict = "Hidden Gem" if average >= 8.5 else ("Worth Streaming" if average >= 7.2 else "Skip")
    return {"scores": scores, "average": average, "verdict": verdict}


def build_deterministic_script(brief: dict[str, Any]) -> dict[str, Any]:
    """Build a 6-block, 18-24 segment essay from the brief and the phrase banks, without any AI call."""
    slug = str(brief.get("slug") or brief.get("movie_title") or "untitled")
    title = str(brief.get("movie_title", "Untitled Sci-Fi")).strip()
    year = int(brief.get("year", 2010))
    director = str(brief.get("director") or "the director").strip()
    subgenre = str(brief.get("sci_fi_subgenre") or "sci-fi thriller").strip()
    thesis = _clean(str(brief.get("my_thesis") or f"{title} follows its premise further than most films dare."))
    why = _why_sentence(str(brief.get("why_overlooked") or "It released quietly with minimal marketing."))
    overview = _clean(str(brief.get("overview") or ""))
    notes = [_to_sentence(str(n)) for n in (brief.get("my_notes") or []) if str(n).strip()][:6]
    notes = [n for n in notes if n]

    family = _pick_family(subgenre)
    rng = random.Random(_seed(slug))
    # "a {sg}" templates need a noun phrase that reads well after the article "a".
    spoken_subgenre = f"{banks.FAMILY_LABELS[family]} story"
    ctx: dict[str, Any] = {"t": title, "y": year, "d": director, "sg": spoken_subgenre}
    title_subgenre = re.sub(r"\bAi\b", "AI", subgenre.title())

    def say(bank: list[str], **extra: Any) -> str:
        return rng.choice(bank).format(**ctx, **extra)

    lenses = rng.sample(banks.LENSES[family], len(banks.LENSES[family]))
    if family != "general":
        # Broader lenses at the bottom of the stack, used only when the family bank runs out.
        lenses = rng.sample(banks.LENSES["general"], 3) + lenses
    comments = rng.sample(banks.NOTE_COMMENTS, len(banks.NOTE_COMMENTS))
    note_intros = rng.sample(banks.NOTE_INTROS[2:], len(banks.NOTE_INTROS) - 2)
    still_or_quote = ["still_zoom", "quote_card"] if rng.random() < 0.5 else ["quote_card", "still_zoom"]

    blocks: dict[str, list[dict[str, Any]]] = {name: [] for name in SCRIPT_BLOCKS}

    def add(block: str, narration: str, visual: str, text: str, points: list[str] | None = None,
            optional: bool = False) -> None:
        blocks[block].append(
            {
                "block": block,
                "narration": narration,
                "visual_type": visual,
                "on_screen_text": _clip(text),
                "clip_duration_max": rng.choice((3.4, 3.6, 3.8, 4.0, 4.2, 4.4)),
                "concept_points": points or [],
                "optional": optional,
            }
        )

    def add_lens(block: str, visual: str = "concept_card", optional: bool = False) -> None:
        headline, points, paragraph = lenses.pop()
        add(block, paragraph.format(**ctx), visual, headline, [p.format(**ctx) for p in points], optional)

    def add_note(block: str, note: str, index: int) -> None:
        intro = banks.NOTE_INTROS[rng.randrange(2)] if index == 0 else note_intros.pop()
        add(block, f"{intro.format(note=note)} {comments.pop()}", still_or_quote[index % 2], note)

    # 1. Hook
    add("hook", f"{say(banks.FAMILY_HOOKS[family])} {say(banks.HOOKS)}", "title_card", f"{title.upper()} ({year})")
    add("hook", say(banks.HOOK_PROMISES, thesis=thesis), "still_zoom", thesis)

    # 2. Premise
    if not overview:
        overview = f"{title} is a {subgenre} directed by {director}, and it wastes little time before the rules change."
    add("premise_no_spoilers", say(banks.PREMISE_INTROS, overview=overview), "still_zoom",
        f"{title} ({year}) // Directed by {director}")
    add("premise_no_spoilers", say(banks.PREMISE_REACTIONS), "still_zoom", f"PREMISE // {title_subgenre}", optional=True)
    add_lens("premise_no_spoilers")

    # 3. Why it was overlooked
    add("why_it_was_overlooked", f"{say(banks.OVERLOOKED_INTROS, why=why)} {say(banks.OVERLOOKED_REACTIONS)}",
        "quote_card", why)
    if money := _money_segment(int(brief.get("budget") or 0), int(brief.get("revenue") or 0)):
        add("why_it_was_overlooked", money[0], "still_zoom", money[1])
    if context := _wikipedia_context(str((brief.get("wikipedia") or {}).get("extract") or "")):
        add("why_it_was_overlooked", f"For the record, here is how Wikipedia sums up that history. {context}",
            "still_zoom", context, optional=True)
    add("why_it_was_overlooked", say(banks.EXPECTATION_PARAGRAPHS), "still_zoom",
        f"{brief.get('studio') or title_subgenre} // {year}")

    # 4. Concept breakdown (first half of the notes)
    split = (len(notes) + 1) // 2
    headline, points, paragraph = lenses.pop()
    add("concept_breakdown", f"{say(banks.CONCEPT_SPOILER_NOTES)} {paragraph.format(**ctx)}", "concept_card",
        headline, [p.format(**ctx) for p in points])
    for i, note in enumerate(notes[:split]):
        add_note("concept_breakdown", note, i)
    add_lens("concept_breakdown")
    keywords = [str(k) for k in (brief.get("keywords") or [])][:6]
    if len(keywords) >= 2:
        add("concept_breakdown", say(banks.KEYWORD_PARAGRAPHS, kw=_join(keywords)), "concept_card",
            "HOW VIEWERS TAG IT", [k.capitalize() for k in keywords[:4]], optional=True)

    # 5. Craft and tension (remaining notes, crew, cast)
    add("craft_and_tension", say(banks.DIRECTION_PARAGRAPHS), "still_zoom", f"DIRECTED BY {director.upper()}")
    for i, note in enumerate(notes[split:], start=split):
        add_note("craft_and_tension", note, i)
    dp, composer = str(brief.get("cinematographer") or ""), str(brief.get("composer") or "")
    if dp or composer:
        kind = "both" if dp and composer else ("dp" if dp else "mu")
        credit = " // ".join(x for x in (f"CINEMATOGRAPHY: {dp}" if dp else "", f"MUSIC: {composer}" if composer else "") if x)
        add("craft_and_tension", say(banks.CRAFT_CREW[kind], dp=dp, mu=composer), "still_zoom", credit)
    cast = [c for c in (brief.get("cast") or []) if isinstance(c, dict) and c.get("name")][:4]
    if cast:
        def role(member: dict[str, Any]) -> str:
            character = re.split(r"\s*/\s*|\s*\(", str(member.get("character") or ""))[0].strip()
            return f"{member['name']} as {character}" if character else str(member["name"])
        add("craft_and_tension", say(banks.CAST_PARAGRAPHS, cast=f"The cast includes {_join([role(c) for c in cast])}"),
            "quote_card", "CAST // " + ", ".join(str(c["name"]) for c in cast))
    if tagline := _clean(str(brief.get("tagline") or ""), max_words=25):
        add("craft_and_tension", say(banks.TAGLINE_PARAGRAPHS, tag=tagline), "quote_card", tagline, optional=True)

    # 6. Verdict
    scorecard = _build_scorecard(brief, family, rng)
    scores = scorecard["scores"]
    best, worst = max(scores, key=scores.get), min(scores, key=scores.get)
    runtime = int(brief.get("runtime") or 0)
    runtime_line = f" {say(banks.RUNTIME_LINES, rt=runtime)}" if runtime else ""
    add("verdict", say(banks.AUDIENCE_PARAGRAPHS) + runtime_line, "still_zoom", f"WHO IS {title.upper()} FOR?")
    add("verdict", say(banks.SCORE_PARAGRAPHS, hi=best.replace("&", "and"), hiv=scores[best],
                       lo=worst.replace("&", "and"), lov=scores[worst], avg=scorecard["average"],
                       v=scorecard["verdict"]),
        "scorecard", f"FINAL VERDICT: {scorecard['verdict'].upper()} // {title.upper()} ({year})")
    if similar := [str(s) for s in (brief.get("similar_titles") or [])][:3]:
        add("verdict", say(banks.SIMILAR_PARAGRAPHS, sim=_join(similar)), "quote_card", "WATCH NEXT // " + ", ".join(similar))
    add("verdict", say(banks.CLOSINGS), "still_zoom", "SUBTEXT ORBIT // What did we miss?")

    # Fit the length target: sparse briefs gain lenses, rich briefs lose optional segments.
    def totals() -> tuple[int, int]:
        segs = [s for name in SCRIPT_BLOCKS for s in blocks[name]]
        return len(segs), sum(len(s["narration"].split()) for s in segs)

    targets = ["craft_and_tension", "concept_breakdown"]
    while lenses and (totals()[0] < MIN_SEGMENTS or totals()[1] < TARGET_MIN_WORDS) and totals()[0] < MAX_SEGMENTS:
        add_lens(targets[len(lenses) % 2])
    for name in ("craft_and_tension", "premise_no_spoilers", "concept_breakdown", "why_it_was_overlooked"):
        for seg in [s for s in reversed(blocks[name]) if s["optional"]]:
            count, words = totals()
            if count <= MAX_SEGMENTS and words <= TARGET_MAX_WORDS:
                break
            blocks[name].remove(seg)

    # Still short at the segment cap: lengthen two segments with unused reactions.
    used = " ".join(s["narration"] for name in SCRIPT_BLOCKS for s in blocks[name])
    spare = [
        (target, line)
        for pair in zip(
            [("premise_no_spoilers", x) for x in banks.PREMISE_REACTIONS if x not in used][:3],
            [("why_it_was_overlooked", x) for x in banks.OVERLOOKED_REACTIONS if x not in used][:3],
        )
        for target, line in pair
    ]
    while spare and totals()[1] < TARGET_MIN_WORDS:
        target, line = spare.pop(0)
        blocks[target][-1]["narration"] += f" {line}"

    family_titles = rng.sample(banks.TITLES_FAMILY[family], 2)
    general_title = rng.choice(banks.TITLES_GENERAL)
    title_templates = [general_title, *family_titles] if rng.random() < 0.4 else [*family_titles, general_title]

    payload = {
        "title_options": [tpl.format(t=title, y=year) for tpl in title_templates],
        "thumb_hook": rng.choice(banks.THUMB_HOOKS[family]),
        "segments": [s for name in SCRIPT_BLOCKS for s in blocks[name]],
        "scorecard": {"scores": scores, "verdict": scorecard["verdict"], "verdict_summary": _clip(thesis, 140)},
    }
    return _validate_and_normalize_script(payload, brief)


def _load_authored_script(slug: str, brief: dict[str, Any]) -> dict[str, Any] | None:
    """Load and validate scripts/<slug>.json when the creator wrote one."""
    path = SCRIPTS_DIR / f"{slug}.json"
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError(f"{path.name} must contain a JSON object.")
    return _validate_and_normalize_script(data, brief)


def generate_script(slug: str, force: bool = False) -> Path:
    """Write projects/<slug>/script.json: authored JSON first, deterministic builder second."""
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
    generation_error: str | None = None
    script: dict[str, Any] | None = None
    try:
        script = _load_authored_script(slug, brief)
    except (ValueError, AttributeError) as exc:  # JSONDecodeError is a ValueError
        generation_error = f"authored script rejected: {exc}"[:300]
        print(f"[WARN] scripts/{slug}.json is invalid ({exc}); using the deterministic builder.")

    if script is not None:
        generation_source = "authored_json"
    else:
        script = build_deterministic_script(brief)
        generation_source = "deterministic_v2"

    script["generation_source"] = generation_source
    script["generation_error"] = generation_error
    script_path.write_text(json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")

    stats = script["stats"]
    sc = script["scorecard"]
    print(f"\n=== SCRIPT GENERATED ({generation_source}) ===")
    print(f"Saved: {script_path}")
    print(f"Segments: {stats['segment_count']} | Words: {stats['word_count']} (~{stats['estimated_runtime_min']} min)")
    print(f"Original visual segment ratio: {stats['original_visual_ratio'] * 100:.1f}%")
    print(f"Scorecard: {sc['scores']} -> Verdict: {sc['verdict']} ({sc['average']}/10)")
    return script_path
