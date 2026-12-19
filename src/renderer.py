"""FFmpeg 1080p video assembly, anti-Content-ID visual interleaving, music mixing, and SRT generation."""

from __future__ import annotations

import json
import math
import shutil
import subprocess
from pathlib import Path
from typing import Any

from .config import (
    MAX_CLIP_DURATION,
    MIN_CLIP_DURATION,
    MIN_ORIGINAL_VISUAL_RATIO,
    MUSIC_DIR,
    MUSIC_VOLUME_DB,
    ORIGINAL_VISUAL_TYPES,
    VIDEO_FPS,
    VIDEO_HEIGHT,
    VIDEO_WIDTH,
    find_ffmpeg,
    get_project_dir,
    probe_media_duration,
)
from .visuals import (
    generate_all_cards,
    render_procedural_still_card,
    render_quote_card,
    render_still_zoom_base,
)

SUPPORTED_MUSIC_EXTS = {".mp3", ".wav", ".m4a", ".ogg", ".flac"}


def _build_non_sequential_offsets(trailer_duration: float, count: int = 80) -> list[float]:
    """Generate deterministic, non-sequential timestamp offsets across the trailer."""
    if trailer_duration <= 6.0:
        return [0.0] * count

    # Skip initial 5% and trailing 8% (studio logos / end title slate) when trailer is long enough
    safe_start = 4.0 if trailer_duration > 35.0 else 0.0
    safe_end = max(safe_start + 5.0, trailer_duration - (6.0 if trailer_duration > 35.0 else 4.5))
    span = max(1.0, safe_end - safe_start)

    # Golden-ratio quasi-random sequence guarantees non-sequential jumps across the timeline
    phi_step = 0.61803398875
    offsets: list[float] = []
    for i in range(count):
        frac = ((i + 1) * phi_step) % 1.0
        ts = safe_start + frac * max(0.5, span - MAX_CLIP_DURATION)
        offsets.append(round(ts, 2))
    return offsets


def _plan_visual_chunks(
    segments: list[dict[str, Any]],
    manifest_segments: list[dict[str, Any]],
    trailer_duration: float,
    cloud_mode: bool = False,
) -> list[dict[str, Any]]:
    """Split segment durations into <=4.5s muted trailer clips interleaved with >=45% authored visuals."""
    dur_by_id = {m["id"]: float(m["duration_sec"]) for m in manifest_segments}
    offsets = _build_non_sequential_offsets(trailer_duration, count=max(80, len(segments) * 4))
    offset_idx = 0

    def next_offset() -> float:
        nonlocal offset_idx
        val = offsets[offset_idx % len(offsets)]
        offset_idx += 1
        return val

    chunks: list[dict[str, Any]] = []

    for seg in segments:
        seg_id = seg["id"]
        total_dur = max(0.5, dur_by_id[seg_id])
        vtype = seg["visual_type"]
        clip_cap = min(max(float(seg.get("clip_duration_max", MAX_CLIP_DURATION)), MIN_CLIP_DURATION), MAX_CLIP_DURATION)

        if vtype != "trailer_clip":
            if cloud_mode and vtype == "still_zoom" and total_dur > 8.0:
                remaining_st = total_dur
                while remaining_st > 0.05:
                    sub_d = min(remaining_st, 7.0)
                    if remaining_st - sub_d < 3.0 and remaining_st <= 9.5:
                        sub_d = remaining_st
                    chunks.append(
                        {
                            "seg_id": seg_id,
                            "visual_type": "still_zoom",
                            "duration": round(sub_d, 3),
                            "trailer_start": next_offset(),
                            "on_screen_text": seg.get("on_screen_text", ""),
                            "block_title": seg.get("block_title", seg["block"]),
                        }
                    )
                    remaining_st = round(remaining_st - sub_d, 3)
            else:
                chunks.append(
                    {
                        "seg_id": seg_id,
                        "visual_type": vtype,
                        "duration": total_dur,
                        "trailer_start": next_offset(),
                        "on_screen_text": seg.get("on_screen_text", ""),
                        "block_title": seg.get("block_title", seg["block"]),
                    }
                )
            continue

        # Break trailer_clip segments into alternating <=4.5s muted clips + authored still_zoom
        remaining = total_dur
        turn = 0
        while remaining > 0.05:
            if turn % 2 == 0:
                sub_dur = min(remaining, clip_cap)
                if remaining - sub_dur < 1.5 and remaining <= clip_cap:
                    sub_dur = remaining
                chunks.append(
                    {
                        "seg_id": seg_id,
                        "visual_type": "trailer_clip",
                        "duration": round(sub_dur, 3),
                        "trailer_start": next_offset(),
                        "on_screen_text": seg.get("on_screen_text", ""),
                        "block_title": seg.get("block_title", seg["block"]),
                    }
                )
            else:
                sub_dur = min(remaining, 4.2)
                if remaining - sub_dur < 1.5 and remaining <= 5.5:
                    sub_dur = remaining
                chunks.append(
                    {
                        "seg_id": seg_id,
                        "visual_type": "still_zoom",
                        "duration": round(sub_dur, 3),
                        "trailer_start": next_offset(),
                        "on_screen_text": seg.get("on_screen_text", ""),
                        "block_title": seg.get("block_title", seg["block"]),
                    }
                )
            remaining = round(remaining - sub_dur, 3)
            turn += 1

    # Guarantee total authored/original visual time >= 45%
    total_time = sum(c["duration"] for c in chunks)
    orig_time = sum(c["duration"] for c in chunks if c["visual_type"] in ORIGINAL_VISUAL_TYPES)
    if total_time > 0 and (orig_time / total_time) < MIN_ORIGINAL_VISUAL_RATIO:
        # Upgrade alternating trailer_clip chunks to still_zoom until >= 45%
        for idx, chunk in enumerate(chunks):
            if (orig_time / total_time) >= MIN_ORIGINAL_VISUAL_RATIO:
                break
            if chunk["visual_type"] == "trailer_clip" and idx % 2 == 0:
                chunk["visual_type"] = "still_zoom"
                orig_time += chunk["duration"]

    return chunks


def _run_ffmpeg(cmd: list[str], step_label: str) -> None:
    """Execute an FFmpeg command and raise a clear error if it fails."""
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        tail = "\n".join(proc.stderr.splitlines()[-15:])
        raise RuntimeError(f"FFmpeg failed during {step_label}:\n{tail}")


def _encode_trailer_subclip(
    ffmpeg: str,
    trailer_path: Path,
    start_sec: float,
    duration_sec: float,
    out_mp4: Path,
) -> None:
    """Extract a strictly muted (-an), 1080p30 subclip from trailer.mp4."""
    safe_dur = min(duration_sec, MAX_CLIP_DURATION)
    vf = (
        f"scale={VIDEO_WIDTH}:{VIDEO_HEIGHT}:force_original_aspect_ratio=increase,"
        f"crop={VIDEO_WIDTH}:{VIDEO_HEIGHT},setsar=1,fps={VIDEO_FPS},format=yuv420p"
    )
    cmd = [
        ffmpeg,
        "-y",
        "-ss",
        f"{start_sec:.3f}",
        "-t",
        f"{safe_dur:.3f}",
        "-i",
        str(trailer_path),
        "-an",
        "-vf",
        vf,
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "20",
        "-pix_fmt",
        "yuv420p",
        str(out_mp4),
    ]
    _run_ffmpeg(cmd, f"trailer_clip {out_mp4.name}")


def _encode_still_zoom(
    ffmpeg: str,
    image_path: Path,
    duration_sec: float,
    out_mp4: Path,
    reverse: bool = False,
) -> None:
    """Animate a 1920x1080 HUD still image with smooth Ken Burns zoom-in or zoom-out."""
    frames = max(1, int(math.ceil(duration_sec * VIDEO_FPS)))
    denom = max(1, frames - 1)
    if reverse:
        zoom_expr = f"1.12-0.12*(on/{denom})"
    else:
        zoom_expr = f"1.0+0.12*(on/{denom})"
    vf = (
        f"zoompan=z='{zoom_expr}':"
        f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
        f"d={frames}:s={VIDEO_WIDTH}x{VIDEO_HEIGHT}:fps={VIDEO_FPS},"
        f"format=yuv420p"
    )
    cmd = [
        ffmpeg,
        "-y",
        "-loop",
        "1",
        "-i",
        str(image_path),
        "-an",
        "-t",
        f"{duration_sec:.3f}",
        "-vf",
        vf,
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "20",
        "-pix_fmt",
        "yuv420p",
        str(out_mp4),
    ]
    _run_ffmpeg(cmd, f"still_zoom {out_mp4.name}")


def _encode_card_clip(
    ffmpeg: str,
    image_path: Path,
    duration_sec: float,
    out_mp4: Path,
) -> None:
    """Render a 1920x1080 graphic card with clean fade-in/fade-out transitions."""
    fade_d = min(0.25, duration_sec * 0.2)
    fade_out_start = max(0.0, duration_sec - fade_d)
    vf = (
        f"scale={VIDEO_WIDTH}:{VIDEO_HEIGHT},setsar=1,fps={VIDEO_FPS},"
        f"fade=t=in:st=0:d={fade_d:.3f},fade=t=out:st={fade_out_start:.3f}:d={fade_d:.3f},"
        f"format=yuv420p"
    )
    cmd = [
        ffmpeg,
        "-y",
        "-loop",
        "1",
        "-i",
        str(image_path),
        "-an",
        "-t",
        f"{duration_sec:.3f}",
        "-vf",
        vf,
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "20",
        "-pix_fmt",
        "yuv420p",
        str(out_mp4),
    ]
    _run_ffmpeg(cmd, f"card_clip {out_mp4.name}")


def _find_music_track(explicit_music: str | None) -> Path | None:
    """Select background synth/ambient sci-fi music from explicit path or assets/music/."""
    if explicit_music:
        p = Path(explicit_music)
        if not p.exists():
            raise FileNotFoundError(f"Music file not found: {p}")
        return p
    if not MUSIC_DIR.exists():
        return None
    tracks = sorted(
        [p for p in MUSIC_DIR.iterdir() if p.is_file() and p.suffix.lower() in SUPPORTED_MUSIC_EXTS],
        key=lambda p: p.name.lower(),
    )
    return tracks[0] if tracks else None


def _format_srt_timestamp(seconds: float) -> str:
    """Format seconds as SRT timestamp HH:MM:SS,mmm."""
    ms_total = max(0, int(round(seconds * 1000)))
    hours, rem = divmod(ms_total, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def _split_subtitle_chunks(text: str, max_chars_per_cue: int = 80) -> list[str]:
    """Split narration text into readable 1-to-2 line subtitle blocks."""
    words = text.split()
    if not words:
        return []
    blocks: list[str] = []
    cur: list[str] = []
    cur_len = 0
    for w in words:
        add_len = len(w) + (1 if cur else 0)
        if cur and cur_len + add_len > max_chars_per_cue:
            blocks.append(" ".join(cur))
            cur = [w]
            cur_len = len(w)
        else:
            cur.append(w)
            cur_len += add_len
    if cur:
        blocks.append(" ".join(cur))

    # Wrap each block at ~42 chars for 2 clean lines
    formatted: list[str] = []
    for block in blocks:
        if len(block) <= 42:
            formatted.append(block)
            continue
        b_words = block.split()
        mid = len(block) // 2
        line1: list[str] = []
        acc = 0
        split_idx = len(b_words)
        for idx, bw in enumerate(b_words):
            acc += len(bw) + (1 if line1 else 0)
            line1.append(bw)
            if acc >= mid:
                split_idx = idx + 1
                break
        part1 = " ".join(b_words[:split_idx])
        part2 = " ".join(b_words[split_idx:])
        formatted.append(f"{part1}\n{part2}" if part2 else part1)
    return formatted


def generate_srt(segments: list[dict[str, Any]], manifest_segments: list[dict[str, Any]], out_srt: Path) -> Path:
    """Generate clean, time-synced SRT subtitles from narration segments and audio durations."""
    seg_by_id = {s["id"]: s for s in segments}
    cue_num = 1
    lines: list[str] = []

    for m in manifest_segments:
        seg = seg_by_id.get(m["id"])
        if not seg:
            continue
        start = float(m["start_sec"])
        dur = float(m["duration_sec"])
        cues = _split_subtitle_chunks(seg["narration"])
        if not cues:
            continue
        word_counts = [max(1, len(c.split())) for c in cues]
        total_words = sum(word_counts)
        cursor = start
        for idx, (cue_text, wc) in enumerate(zip(cues, word_counts)):
            if idx == len(cues) - 1:
                cue_end = float(m["end_sec"])
            else:
                cue_end = cursor + dur * (wc / total_words)
            lines.append(str(cue_num))
            lines.append(f"{_format_srt_timestamp(cursor)} --> {_format_srt_timestamp(cue_end)}")
            lines.append(cue_text)
            lines.append("")
            cursor = cue_end
            cue_num += 1

    out_srt.write_text("\n".join(lines), encoding="utf-8")
    return out_srt


def _ffmpeg_concat_path(path: Path) -> str:
    """Format an absolute path safely for FFmpeg concat demuxer on Windows."""
    posix = path.resolve().as_posix()
    return posix.replace("'", "'\\''")


def render_project_video(
    slug: str,
    music_path: str | None = None,
    skip_cards: bool = False,
    cloud_mode: bool = False,
) -> dict[str, Any]:
    """Assemble final 1080p MP4 with muted non-sequential clips, HUD cards, -24dB music, and SRT."""
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        raise RuntimeError("ffmpeg not found on PATH.")

    project_dir = get_project_dir(slug)
    brief_path = project_dir / "brief.json"
    script_path = project_dir / "script.json"
    trailer_path = project_dir / "trailer.mp4"
    backdrop_path = project_dir / "backdrop.jpg"
    backdrops_dir = project_dir / "backdrops"
    backdrop_pool: list[Path] = []
    if backdrops_dir.exists():
        backdrop_pool.extend(sorted(p for p in backdrops_dir.iterdir() if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png"}))
    if backdrop_path.exists() and backdrop_path not in backdrop_pool:
        backdrop_pool.append(backdrop_path)
    manifest_path = project_dir / "audio" / "manifest.json"

    for req in (brief_path, script_path, manifest_path):
        if not req.exists():
            raise FileNotFoundError(f"Required project file missing: {req}")

    use_trailer = (not cloud_mode) and trailer_path.exists()
    if not cloud_mode and not trailer_path.exists():
        print(f"[INFO] trailer.mp4 not found at {trailer_path}; using 100% original HUD stills.")

    brief = json.loads(brief_path.read_text(encoding="utf-8"))
    script = json.loads(script_path.read_text(encoding="utf-8"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    trailer_duration = probe_media_duration(trailer_path) if use_trailer else 0.0
    segments = script["segments"]
    manifest_segments = manifest["segments"]

    cards_map = generate_all_cards(slug) if not skip_cards else {}
    cards_dir = project_dir / "cards"

    tmp_dir = project_dir / "_tmp"
    if tmp_dir.exists():
        shutil.rmtree(tmp_dir)
    tmp_dir.mkdir(parents=True, exist_ok=True)

    chunks = _plan_visual_chunks(segments, manifest_segments, trailer_duration, cloud_mode=(not use_trailer))

    video_parts: list[Path] = []
    trailer_time = 0.0
    original_time = 0.0
    still_counter = 0

    print(
        f"Rendering {len(chunks)} visual chunks "
        f"(mode={'cloud-original' if not use_trailer else f'trailer={trailer_duration:.1f}s'}, "
        f"backdrops={len(backdrop_pool)})..."
    )
    for idx, chunk in enumerate(chunks, start=1):
        vtype = chunk["visual_type"]
        dur = chunk["duration"]
        seg_id = chunk["seg_id"]
        part_mp4 = tmp_dir / f"v_{idx:04d}.mp4"

        if vtype == "trailer_clip" and use_trailer:
            _encode_trailer_subclip(ffmpeg, trailer_path, chunk["trailer_start"], dur, part_mp4)
            trailer_time += dur
        elif vtype in {"still_zoom", "trailer_clip"}:
            still_png = cards_dir / f"still_{idx:04d}.png"
            if use_trailer and vtype == "still_zoom":
                render_still_zoom_base(
                    trailer_path=trailer_path,
                    timestamp_sec=chunk["trailer_start"],
                    caption=chunk["on_screen_text"],
                    movie_title=brief["movie_title"],
                    out_path=still_png,
                )
            else:
                chosen_bg = backdrop_pool[still_counter % len(backdrop_pool)] if backdrop_pool else None
                still_counter += 1
                render_procedural_still_card(
                    movie_title=brief["movie_title"],
                    block_title=chunk["block_title"],
                    caption=chunk["on_screen_text"],
                    out_path=still_png,
                    backdrop_path=chosen_bg,
                    variant_idx=idx,
                )
            _encode_still_zoom(ffmpeg, still_png, dur, part_mp4, reverse=(idx % 2 == 0))
            original_time += dur
        else:
            card_png = cards_map.get(seg_id)
            if not card_png or not card_png.exists():
                # Look up standard fallback paths
                if vtype == "title_card":
                    card_png = cards_dir / "title_card.png"
                elif vtype == "scorecard":
                    card_png = cards_dir / "scorecard.png"
                elif vtype == "concept_card":
                    card_png = cards_dir / f"{seg_id}_concept.png"
                else:
                    card_png = cards_dir / f"{seg_id}_quote.png"
                if not card_png.exists():
                    render_quote_card(brief["movie_title"], chunk["block_title"], chunk["on_screen_text"], card_png)
            _encode_card_clip(ffmpeg, card_png, dur, part_mp4)
            original_time += dur

        video_parts.append(part_mp4)

    # Concatenate video-only parts
    concat_video_txt = tmp_dir / "concat_video.txt"
    concat_video_txt.write_text(
        "\n".join(f"file '{_ffmpeg_concat_path(p)}'" for p in video_parts),
        encoding="utf-8",
    )
    merged_video = tmp_dir / "merged_video.mp4"
    _run_ffmpeg(
        [
            ffmpeg,
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_video_txt),
            "-c",
            "copy",
            "-an",
            str(merged_video),
        ],
        "concat video chunks",
    )

    # Concatenate narration audio cleanly to 48kHz stereo WAV
    concat_audio_txt = tmp_dir / "concat_audio.txt"
    concat_audio_txt.write_text(
        "\n".join(f"file '{_ffmpeg_concat_path(Path(m['audio_path']))}'" for m in manifest_segments),
        encoding="utf-8",
    )
    merged_voice = tmp_dir / "merged_voice.wav"
    _run_ffmpeg(
        [
            ffmpeg,
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_audio_txt),
            "-ar",
            "48000",
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            str(merged_voice),
        ],
        "concat narration audio",
    )

    final_video = project_dir / "final_video.mp4"
    chosen_music = _find_music_track(music_path)

    voice_dur = probe_media_duration(merged_voice)
    if chosen_music:
        print(f"Mixing background track at {MUSIC_VOLUME_DB:.0f} dB with voice loudnorm: {chosen_music.name}")
        fade_out_st = max(0.0, voice_dur - 2.5)
        filter_complex = (
            f"[2:a]aresample=48000,aformat=channel_layouts=stereo,"
            f"afade=t=in:st=0:d=1.5,afade=t=out:st={fade_out_st:.2f}:d=2.5,"
            f"volume={MUSIC_VOLUME_DB}dB[bg];"
            f"[1:a]aresample=48000,aformat=channel_layouts=stereo,"
            f"loudnorm=I=-16:TP=-1.5:LRA=11[vo];"
            f"[vo][bg]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[aout]"
        )
        _run_ffmpeg(
            [
                ffmpeg,
                "-y",
                "-i",
                str(merged_video),
                "-i",
                str(merged_voice),
                "-stream_loop",
                "-1",
                "-i",
                str(chosen_music),
                "-filter_complex",
                filter_complex,
                "-map",
                "0:v:0",
                "-map",
                "[aout]",
                "-c:v",
                "copy",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-shortest",
                "-movflags",
                "+faststart",
                str(final_video),
            ],
            "mux video + voice + -24dB music",
        )
    else:
        print(
            f"[INFO] No music track found in {MUSIC_DIR}. Rendering with voiceover only. "
            "Drop a YouTube Audio Library synth/ambient track into assets/music/ for background scoring."
        )
        _run_ffmpeg(
            [
                ffmpeg,
                "-y",
                "-i",
                str(merged_video),
                "-i",
                str(merged_voice),
                "-map",
                "0:v:0",
                "-map",
                "1:a:0",
                "-af",
                "loudnorm=I=-16:TP=-1.5:LRA=11",
                "-c:v",
                "copy",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-shortest",
                "-movflags",
                "+faststart",
                str(final_video),
            ],
            "mux video + voice",
        )

    srt_path = generate_srt(segments, manifest_segments, project_dir / "subtitles.srt")

    total_rendered = trailer_time + original_time
    orig_ratio = (original_time / total_rendered) if total_rendered > 0 else 1.0
    final_dur = probe_media_duration(final_video)

    shutil.rmtree(tmp_dir, ignore_errors=True)

    telemetry = {
        "final_video": str(final_video),
        "subtitles_srt": str(srt_path),
        "duration_sec": round(final_dur, 2),
        "trailer_visual_sec": round(trailer_time, 2),
        "original_visual_sec": round(original_time, 2),
        "original_visual_ratio": round(orig_ratio, 3),
        "music_track": str(chosen_music) if chosen_music else None,
    }
    print("\n=== RENDER COMPLETE ===")
    print(f"Video: {final_video} ({final_dur:.1f}s)")
    print(f"Subtitles: {srt_path}")
    print(
        f"Visual Mix: {orig_ratio * 100:.1f}% original graphics/stills "
        f"({original_time:.1f}s) vs {trailer_time:.1f}s muted trailer clips (<= {MAX_CLIP_DURATION}s each)"
    )
    return telemetry
