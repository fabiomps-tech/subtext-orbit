"""Voiceover narration generator (ElevenLabs primary with edge-tts free fallback)."""

from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import edge_tts

from .config import (
    EDGE_TTS_VOICE,
    ELEVENLABS_API_KEY,
    ELEVENLABS_MODEL_ID,
    ELEVENLABS_VOICE_ID,
    get_project_dir,
    probe_media_duration,
)


def _synthesize_elevenlabs(text: str, out_path: Path) -> None:
    """Generate calm documentary narration via ElevenLabs REST API."""
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{ELEVENLABS_VOICE_ID}"
    headers = {
        "xi-api-key": ELEVENLABS_API_KEY,
        "Content-Type": "application/json",
        "Accept": "audio/mpeg",
    }
    payload = {
        "text": text,
        "model_id": ELEVENLABS_MODEL_ID,
        "voice_settings": {
            "stability": 0.62,
            "similarity_boost": 0.78,
            "style": 0.15,
            "use_speaker_boost": True,
        },
    }
    data = json.dumps(payload).encode("utf-8")
    req = Request(url, data=data, headers=headers, method="POST")
    try:
        with urlopen(req, timeout=60) as resp:
            if resp.status != 200:
                raise RuntimeError(f"ElevenLabs TTS failed (HTTP {resp.status}).")
            out_path.write_bytes(resp.read())
    except HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")[:300]
        raise RuntimeError(f"ElevenLabs TTS failed (HTTP {exc.code}): {err_body}") from exc
    except URLError as exc:
        raise RuntimeError(f"ElevenLabs TTS connection error: {exc.reason}") from exc


async def _synthesize_edge_async(text: str, out_path: Path, voice: str) -> None:
    """Generate English narration using edge-tts with calm documentary pacing."""
    communicate = edge_tts.Communicate(
        text=text,
        voice=voice,
        rate="-5%",
        pitch="-4Hz",
    )
    await communicate.save(str(out_path))


def _synthesize_edge(text: str, out_path: Path) -> None:
    """Synchronous wrapper around edge-tts with transient WebSocket retries."""
    last_exc: Exception | None = None
    for attempt in range(1, 4):
        try:
            asyncio.run(_synthesize_edge_async(text, out_path, EDGE_TTS_VOICE))
            if out_path.exists() and out_path.stat().st_size > 0:
                return
            raise RuntimeError("edge-tts wrote empty audio file.")
        except Exception as exc:
            last_exc = exc
            if attempt < 3:
                wait_s = 2 * attempt + 1
                print(f"[WARN] edge-tts attempt {attempt}/3 failed ({exc}); retrying in {wait_s}s...")
                time.sleep(wait_s)
    raise RuntimeError(f"edge-tts failed after 3 attempts: {last_exc}") from last_exc


def generate_narration(slug: str, engine: str = "auto") -> Path:
    """Generate per-segment MP3 narration and write projects/<slug>/audio/manifest.json.

    Original trailer audio is NEVER used.
    """
    project_dir = get_project_dir(slug)
    script_path = project_dir / "script.json"
    audio_dir = project_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)

    if not script_path.exists():
        raise FileNotFoundError(f"script.json not found at {script_path}. Run `python main.py script` first.")

    script = json.loads(script_path.read_text(encoding="utf-8"))
    segments = script.get("segments", [])
    if not segments:
        raise ValueError("script.json contains no segments.")

    if engine not in {"auto", "elevenlabs", "edge"}:
        raise ValueError(f"Unsupported tts engine: {engine}")

    use_elevenlabs = engine == "elevenlabs" or (engine == "auto" and bool(ELEVENLABS_API_KEY))
    if engine == "elevenlabs" and not ELEVENLABS_API_KEY:
        raise RuntimeError("ELEVENLABS_API_KEY is not configured in .env.")

    active_engine = "elevenlabs" if use_elevenlabs else "edge-tts"
    print(f"Generating narration for {len(segments)} segments using {active_engine}...")

    manifest_segments: list[dict[str, Any]] = []
    cursor = 0.0

    for seg in segments:
        seg_id = seg["id"]
        text = seg["narration"].strip()
        out_mp3 = audio_dir / f"{seg_id}.mp3"

        if use_elevenlabs:
            try:
                _synthesize_elevenlabs(text, out_mp3)
            except Exception as exc:
                if engine == "elevenlabs":
                    raise
                print(f"[WARN] ElevenLabs failed on {seg_id} ({exc}); falling back to edge-tts.")
                _synthesize_edge(text, out_mp3)
        else:
            _synthesize_edge(text, out_mp3)

        dur = probe_media_duration(out_mp3)
        start_sec = round(cursor, 3)
        end_sec = round(cursor + dur, 3)
        cursor = end_sec

        manifest_segments.append(
            {
                "id": seg_id,
                "block": seg["block"],
                "block_title": seg.get("block_title", seg["block"]),
                "audio_path": str(out_mp3),
                "duration_sec": round(dur, 3),
                "start_sec": start_sec,
                "end_sec": end_sec,
            }
        )
        print(f"  {seg_id} [{seg['block']}] -> {dur:.2f}s")

    manifest = {
        "slug": slug,
        "engine": active_engine,
        "total_duration_sec": round(cursor, 3),
        "segments": manifest_segments,
    }
    manifest_path = audio_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved narration manifest ({cursor:.1f}s total): {manifest_path}")
    return manifest_path
