"""Central configuration, dependency checks, font resolution, and helpers."""

from __future__ import annotations

import importlib.util
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from PIL import ImageFont

# Project directories
SRC_DIR = Path(__file__).resolve().parent
BASE_DIR = SRC_DIR.parent
ASSETS_DIR = BASE_DIR / "assets"
MUSIC_DIR = ASSETS_DIR / "music"
FONTS_DIR = ASSETS_DIR / "fonts"
BRANDING_DIR = BASE_DIR / "branding"
PROJECTS_DIR = BASE_DIR / "projects"
DATA_DIR = BASE_DIR / "data"
SITE_DIR = BASE_DIR / "site"
MEDIA_OUT_DIR = BASE_DIR / "media_out"

# Load .env from project root if present
load_dotenv(BASE_DIR / ".env")

# Parameterized editorial niche (override in .env or edit default here)
CHANNEL_NICHE = os.getenv("CHANNEL_NICHE", "Underrated & Mind-Bending Sci-Fi").strip() or "Underrated & Mind-Bending Sci-Fi"

# Cinematic Sci-Fi HUD color palette
BG_DARK = "#0B0F17"
PANEL_BG = "#111827"
GRID_LINE = "#1E293B"
ACCENT_CYAN = "#38BDF8"
ACCENT_AMBER = "#F59E0B"
TEXT_PRIMARY = "#F1F5F9"
TEXT_MUTED = "#94A3B8"

PALETTE = {
    "bg_dark": BG_DARK,
    "panel_bg": PANEL_BG,
    "grid_line": GRID_LINE,
    "accent_cyan": ACCENT_CYAN,
    "accent_amber": ACCENT_AMBER,
    "text_primary": TEXT_PRIMARY,
    "text_muted": TEXT_MUTED,
}

# Video & Anti-Content-ID constraints
VIDEO_WIDTH = 1920
VIDEO_HEIGHT = 1080
VIDEO_FPS = 30
MIN_CLIP_DURATION = 3.0
MAX_CLIP_DURATION = 4.5
MIN_ORIGINAL_VISUAL_RATIO = 0.45
MUSIC_VOLUME_DB = -24.0

# Editorial structure
SCRIPT_BLOCKS = [
    "hook",
    "premise_no_spoilers",
    "why_it_was_overlooked",
    "concept_breakdown",
    "craft_and_tension",
    "verdict",
]

BLOCK_TITLES = {
    "hook": "Intro & Why You Missed It",
    "premise_no_spoilers": "Premise (No Spoilers)",
    "why_it_was_overlooked": "Why It Was Overlooked",
    "concept_breakdown": "Sci-Fi Concept Breakdown",
    "craft_and_tension": "Craft, Atmosphere & Tension",
    "verdict": "Final Verdict & Scorecard",
}

VISUAL_TYPES = [
    "trailer_clip",
    "still_zoom",
    "title_card",
    "concept_card",
    "scorecard",
    "quote_card",
]

ORIGINAL_VISUAL_TYPES = {
    "still_zoom",
    "title_card",
    "concept_card",
    "scorecard",
    "quote_card",
}

SCORECARD_METRICS = [
    "Concept & Worldbuilding",
    "Mind-Bend Factor",
    "Pacing & Tension",
    "Rewatch Value",
]

SCORECARD_VERDICTS = [
    "Hidden Gem",
    "Worth Streaming",
    "Skip",
]

# API & Voice configuration (strip all credentials safely)
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
ELEVENLABS_API_KEY = os.getenv("ELEVENLABS_API_KEY", "").strip()
ELEVENLABS_VOICE_ID = os.getenv("ELEVENLABS_VOICE_ID", "onwK4e9ZLuTAKqWW03F9").strip() or "onwK4e9ZLuTAKqWW03F9"
ELEVENLABS_MODEL_ID = os.getenv("ELEVENLABS_MODEL_ID", "eleven_multilingual_v2").strip() or "eleven_multilingual_v2"
EDGE_TTS_VOICE = os.getenv("EDGE_TTS_VOICE", "en-US-ChristopherNeural").strip() or "en-US-ChristopherNeural"
YOUTUBE_CLIENT_SECRETS = os.getenv("YOUTUBE_CLIENT_SECRETS", "client_secrets.json").strip() or "client_secrets.json"

# Cloud automation & channel lock configuration
YT_CHANNEL_ID = os.getenv("YT_CHANNEL_ID", "UC35M3RlW8aN14pA_VqGj9yg").strip()
YT_CLIENT_ID = os.getenv("YT_CLIENT_ID", "").strip()
YT_CLIENT_SECRET = os.getenv("YT_CLIENT_SECRET", "").strip()
YT_REFRESH_TOKEN = os.getenv("YT_REFRESH_TOKEN", "").strip()
YT_DAILY_LIMIT = max(1, int(os.getenv("YT_DAILY_LIMIT", "1").strip() or "1"))
YT_PRIVACY_STATUS = (os.getenv("YT_PRIVACY_STATUS", "unlisted").strip() or "unlisted").lower()
ALLOW_FALLBACK_PUBLISH = os.getenv("ALLOW_FALLBACK_PUBLISH", "false").strip().lower() in {"1", "true", "yes"}
YT_UPLOAD_CAPTIONS = os.getenv("YT_UPLOAD_CAPTIONS", "false").strip().lower() in {"1", "true", "yes"}
TMDB_API_KEY = os.getenv("TMDB_API_KEY", "").strip()
SITE_URL = os.getenv("SITE_URL", "https://fabiomps-tech.github.io/subtext-orbit/").strip()

WINDOWS_FONTS_DIR = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"

LINUX_FONT_CANDIDATES = {
    "bold": [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ],
    "regular": [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ],
    "mono": [
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    ],
}

WINDOWS_FONT_CANDIDATES = {
    "bold": [
        "bahnschrift.ttf",
        "segoeuib.ttf",
        "arialbd.ttf",
        "calibrib.ttf",
        "tahoma.ttf",
    ],
    "regular": [
        "segoeui.ttf",
        "bahnschrift.ttf",
        "arial.ttf",
        "calibri.ttf",
        "tahoma.ttf",
    ],
    "mono": [
        "consolab.ttf",
        "consola.ttf",
        "bahnschrift.ttf",
        "arial.ttf",
    ],
}


def ensure_base_dirs() -> None:
    """Create standard workspace subdirectories if they do not exist."""
    for folder in (ASSETS_DIR, MUSIC_DIR, FONTS_DIR, BRANDING_DIR, PROJECTS_DIR, DATA_DIR):
        folder.mkdir(parents=True, exist_ok=True)


def slugify(text: str) -> str:
    """Convert an arbitrary movie title into a filesystem-safe lowercase slug."""
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", text.strip().lower()).strip("-")
    return cleaned or "untitled-scifi"


def get_project_dir(slug: str) -> Path:
    """Return the path for a movie project directory under projects/."""
    return PROJECTS_DIR / slug


def find_ffmpeg() -> str | None:
    """Locate ffmpeg executable on PATH."""
    return shutil.which("ffmpeg")


def find_ffprobe() -> str | None:
    """Locate ffprobe executable on PATH."""
    return shutil.which("ffprobe")


def find_yt_dlp() -> list[str] | None:
    """Locate yt-dlp CLI executable or Python module fallback."""
    exe = shutil.which("yt-dlp")
    if exe:
        return [exe]
    if importlib.util.find_spec("yt_dlp") is not None:
        return [sys.executable, "-m", "yt_dlp"]
    return None


def _run_version_probe(cmd: list[str]) -> str | None:
    """Run a version command and return its first output line."""
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        out = (proc.stdout or proc.stderr or "").strip()
        if proc.returncode == 0 and out:
            return out.splitlines()[0].strip()
    except OSError:
        return None
    except subprocess.TimeoutExpired:
        return None
    return None


def validate_dependencies() -> dict[str, dict[str, Any]]:
    """Validate Python, ffmpeg, ffprobe, and yt-dlp availability on Windows."""
    ffmpeg_path = find_ffmpeg()
    ffprobe_path = find_ffprobe()
    yt_dlp_cmd = find_yt_dlp()

    ffmpeg_ver = _run_version_probe([ffmpeg_path, "-version"]) if ffmpeg_path else None
    ffprobe_ver = _run_version_probe([ffprobe_path, "-version"]) if ffprobe_path else None
    yt_dlp_ver = _run_version_probe([*yt_dlp_cmd, "--version"]) if yt_dlp_cmd else None

    return {
        "python": {
            "ok": sys.version_info >= (3, 11),
            "path": sys.executable,
            "version": sys.version.split()[0],
        },
        "ffmpeg": {
            "ok": bool(ffmpeg_path and ffmpeg_ver),
            "path": ffmpeg_path,
            "version": ffmpeg_ver,
        },
        "ffprobe": {
            "ok": bool(ffprobe_path and ffprobe_ver),
            "path": ffprobe_path,
            "version": ffprobe_ver,
        },
        "yt_dlp": {
            "ok": bool(yt_dlp_cmd and yt_dlp_ver),
            "command": yt_dlp_cmd,
            "version": yt_dlp_ver,
        },
    }


def probe_media_duration(media_path: Path) -> float:
    """Measure media duration in seconds using ffprobe."""
    ffprobe = find_ffprobe()
    if not ffprobe:
        raise RuntimeError("ffprobe not found on PATH. Install FFmpeg and add bin/ to PATH.")
    cmd = [
        ffprobe,
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(media_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe failed for {media_path}: {proc.stderr.strip()}")
    try:
        return float(proc.stdout.strip())
    except ValueError as exc:
        raise RuntimeError(f"Invalid duration output from ffprobe for {media_path}: {proc.stdout!r}") from exc


def get_font_path(role: str = "bold") -> str | None:
    """Resolve a TTF/OTF font path from assets/fonts/ or Windows system fonts."""
    if FONTS_DIR.exists():
        custom_fonts = sorted(
            [p for p in FONTS_DIR.iterdir() if p.suffix.lower() in {".ttf", ".otf"}],
            key=lambda p: p.name.lower(),
        )
        if custom_fonts:
            if role == "mono":
                for p in custom_fonts:
                    if "mono" in p.name.lower() or "consol" in p.name.lower():
                        return str(p)
            return str(custom_fonts[0])

    candidates = WINDOWS_FONT_CANDIDATES.get(role, WINDOWS_FONT_CANDIDATES["bold"])
    for filename in candidates:
        candidate = WINDOWS_FONTS_DIR / filename
        if candidate.exists():
            return str(candidate)

    for linux_path in LINUX_FONT_CANDIDATES.get(role, LINUX_FONT_CANDIDATES["bold"]):
        if Path(linux_path).exists():
            return linux_path
    return None


def load_font(size: int, role: str = "bold") -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Load a Pillow FreeType font with graceful fallback to default bitmap font."""
    font_path = get_font_path(role=role)
    if font_path:
        try:
            return ImageFont.truetype(font_path, size=size)
        except OSError:
            pass
    return ImageFont.load_default()
