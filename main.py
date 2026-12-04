"""CLI entrypoint for scifi-dark-pipeline."""

from __future__ import annotations

import argparse
import sys

from src.config import (
    CHANNEL_NICHE,
    ELEVENLABS_API_KEY,
    GEMINI_API_KEY,
    MUSIC_DIR,
    ensure_base_dirs,
    get_font_path,
    validate_dependencies,
)


def cmd_doctor(_args: argparse.Namespace) -> int:
    """Validate Python 3.11+, ffmpeg, ffprobe, yt-dlp, fonts, music, and API keys."""
    ensure_base_dirs()
    deps = validate_dependencies()
    print("\n=== SCIFI-DARK-PIPELINE ENVIRONMENT CHECK ===")
    print(f"Configured Niche : {CHANNEL_NICHE}")
    print(f"Python           : {'OK' if deps['python']['ok'] else 'FAIL'} ({deps['python']['version']} @ {deps['python']['path']})")
    print(f"ffmpeg           : {'OK' if deps['ffmpeg']['ok'] else 'MISSING'} ({deps['ffmpeg']['version'] or deps['ffmpeg']['path']})")
    print(f"ffprobe          : {'OK' if deps['ffprobe']['ok'] else 'MISSING'} ({deps['ffprobe']['version'] or deps['ffprobe']['path']})")
    print(f"yt-dlp           : {'OK' if deps['yt_dlp']['ok'] else 'MISSING'} ({deps['yt_dlp']['version'] or 'not found'})")
    print(f"HUD Font (bold)  : {get_font_path('bold') or 'Pillow default'}")
    print(f"HUD Font (mono)  : {get_font_path('mono') or 'Pillow default'}")
    print(f"GEMINI_API_KEY   : {'SET' if GEMINI_API_KEY else 'NOT SET (.env)'}")
    print(f"ELEVENLABS_KEY   : {'SET' if ELEVENLABS_API_KEY else 'NOT SET (using free edge-tts fallback)'}")

    music_files = [
        p for p in MUSIC_DIR.iterdir()
        if p.is_file() and p.suffix.lower() in {".mp3", ".wav", ".m4a", ".ogg", ".flac"}
    ]
    print(f"Music Tracks     : {len(music_files)} file(s) in {MUSIC_DIR}")

    all_core_ok = deps["python"]["ok"] and deps["ffmpeg"]["ok"] and deps["ffprobe"]["ok"] and deps["yt_dlp"]["ok"]
    if not all_core_ok:
        print("\n[ACTION REQUIRED] Ensure Python 3.11+, ffmpeg, ffprobe, and yt-dlp are installed.")
        return 1
    print("\nAll core media dependencies are ready.")
    return 0


def _require_core_deps() -> None:
    """Fail fast with clear Windows instructions if ffmpeg or yt-dlp are missing."""
    deps = validate_dependencies()
    missing = [name for name in ("ffmpeg", "ffprobe", "yt_dlp") if not deps[name]["ok"]]
    if missing:
        raise RuntimeError(
            f"Missing required dependencies: {', '.join(missing)}. "
            "Run `python main.py doctor` and check README.md for Windows setup."
        )


def cmd_setup_channel(args: argparse.Namespace) -> int:
    from src.channel_setup import run_channel_setup

    run_channel_setup(auto=args.auto, choice=args.choice, check_only=args.check_only)
    return 0


def cmd_init(args: argparse.Namespace) -> int:
    from src.ingest import init_project

    if not args.skip_download:
        _require_core_deps()
    init_project(
        slug=args.slug,
        movie_title=args.title,
        year=args.year,
        director=args.director,
        studio=args.studio,
        trailer_url=args.trailer_url,
        sci_fi_subgenre=args.subgenre,
        why_overlooked=args.why_overlooked,
        my_thesis=args.thesis,
        my_notes=args.notes,
        skip_download=args.skip_download,
    )
    return 0


def cmd_script(args: argparse.Namespace) -> int:
    from src.script_gen import generate_script

    generate_script(slug=args.slug, model=args.model, force=args.force)
    return 0


def cmd_render(args: argparse.Namespace) -> int:
    from src.audio_gen import generate_narration
    from src.packager import build_youtube_package
    from src.renderer import render_project_video

    _require_core_deps()
    if not args.skip_audio:
        generate_narration(slug=args.slug, engine=args.tts_engine)
    render_project_video(slug=args.slug, music_path=args.music, skip_cards=args.skip_cards)
    build_youtube_package(slug=args.slug)
    return 0


def cmd_upload_unlisted(args: argparse.Namespace) -> int:
    from src.uploader import upload_unlisted

    upload_unlisted(
        slug=args.slug,
        title_index=args.title_index,
        client_secrets=args.client_secrets,
    )
    return 0


def cmd_batch(args: argparse.Namespace) -> int:
    from src.orchestrator import run_batch

    if not args.dry_run:
        _require_core_deps()
    report = run_batch(
        queue_path=args.queue,
        until=args.until,
        limit=args.limit,
        only_slug=args.slug,
        tts_engine=args.tts_engine,
        music_path=args.music,
        model=args.model,
        title_index=args.title_index,
        client_secrets=args.client_secrets,
        dry_run=args.dry_run,
        force=args.force,
        continue_on_error=not args.stop_on_error,
    )
    return 1 if report.get("failed_count", 0) > 0 else 0


def cmd_queue(args: argparse.Namespace) -> int:
    from src.orchestrator import list_queue, reset_queue_item

    if args.queue_action == "list":
        list_queue(queue_path=args.queue)
        return 0
    if args.queue_action == "reset":
        reset_queue_item(queue_path=args.queue, slug=args.slug)
        return 0
    raise ValueError(f"Unsupported queue action: {args.queue_action}")


def cmd_build_site(args: argparse.Namespace) -> int:
    from src.catalog import refresh_catalog_and_build_site

    refresh_catalog_and_build_site(queue_path=args.queue)
    return 0


def cmd_cloud_publish(args: argparse.Namespace) -> int:
    from src.cloud_runner import run_cloud_publish

    if not args.dry_run:
        deps = validate_dependencies()
        if not (deps["ffmpeg"]["ok"] and deps["ffprobe"]["ok"]):
            raise RuntimeError("ffmpeg and ffprobe are required for cloud-publish.")
    res = run_cloud_publish(queue_path=args.queue, dry_run=args.dry_run, only_slug=args.slug)
    return 1 if res.get("status") == "paused_channel_mismatch" else 0


def cmd_daily_report(args: argparse.Namespace) -> int:
    from src.daily_report import run_daily_report

    run_daily_report(dry_run=args.dry_run)
    return 0


def cmd_auth_export(args: argparse.Namespace) -> int:
    from src.uploader import export_oauth_env

    export_oauth_env(client_secrets=args.client_secrets)
    return 0


def build_parser() -> argparse.ArgumentParser:
    STAGE_ORDER = ["init", "script", "render", "upload-unlisted"]
    parser = argparse.ArgumentParser(
        prog="scifi-dark-pipeline",
        description="Automated dark YouTube channel pipeline for underrated & mind-bending sci-fi essays.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_doc = sub.add_parser("doctor", help="Validate ffmpeg, ffprobe, yt-dlp, Python, fonts, and env config.")
    p_doc.set_defaults(func=cmd_doctor)

    p_setup = sub.add_parser("setup-channel", help="Research 10 sci-fi channel names, check @handles, and generate branding.")
    p_setup.add_argument("--auto", action="store_true", help="Automatically select the first available @handle.")
    p_setup.add_argument("--choice", type=int, default=None, help="Select candidate number (1-10) directly.")
    p_setup.add_argument("--check-only", action="store_true", help="Only print availability table without saving branding.")
    p_setup.set_defaults(func=cmd_setup_channel)

    p_init = sub.add_parser("init", help="Create projects/<slug>/brief.json and download official trailer via yt-dlp.")
    p_init.add_argument("--slug", default=None, help="Custom project slug (defaults to slugified title).")
    p_init.add_argument("--title", default=None, help="Movie title in English.")
    p_init.add_argument("--year", type=int, default=None, help="Release year.")
    p_init.add_argument("--director", default=None, help="Director name.")
    p_init.add_argument("--studio", default=None, help="Studio or distributor.")
    p_init.add_argument("--trailer-url", default=None, help="YouTube URL of the official trailer.")
    p_init.add_argument("--subgenre", default=None, help="Sci-fi subgenre (e.g. time loop, AI thriller, dystopia).")
    p_init.add_argument("--why-overlooked", default=None, help="Why the film was overlooked on release.")
    p_init.add_argument("--thesis", default=None, help="Your central analytical thesis.")
    p_init.add_argument("--notes", nargs="+", default=None, help="3 to 5 personal observations.")
    p_init.add_argument("--skip-download", action="store_true", help="Skip downloading trailer.mp4.")
    p_init.set_defaults(func=cmd_init)

    p_script = sub.add_parser("script", help="Generate script.json via Gemini API and pause for review.")
    p_script.add_argument("--slug", required=True, help="Project slug under projects/.")
    p_script.add_argument("--model", default=None, help="Override GEMINI_MODEL (default: gemini-4-hydrogen).")
    p_script.add_argument("--force", action="store_true", help="Overwrite existing script.json.")
    p_script.set_defaults(func=cmd_script)

    p_render = sub.add_parser("render", help="Generate narration, HUD cards, 1080p video, SRT, and YouTube metadata.")
    p_render.add_argument("--slug", required=True, help="Project slug under projects/.")
    p_render.add_argument("--tts-engine", choices=["auto", "elevenlabs", "edge"], default="auto", help="Narration TTS engine.")
    p_render.add_argument("--music", default=None, help="Optional explicit path to background music track.")
    p_render.add_argument("--skip-audio", action="store_true", help="Reuse existing projects/<slug>/audio/manifest.json.")
    p_render.add_argument("--skip-cards", action="store_true", help="Reuse existing projects/<slug>/cards/ graphics.")
    p_render.set_defaults(func=cmd_render)

    p_up = sub.add_parser("upload-unlisted", help="Upload final_video.mp4 strictly as unlisted for Content ID check.")
    p_up.add_argument("--slug", required=True, help="Project slug under projects/.")
    p_up.add_argument("--title-index", type=int, default=0, help="Title option index (0, 1, or 2).")
    p_up.add_argument("--client-secrets", default=None, help="Path to Google OAuth client_secrets.json.")
    p_up.set_defaults(func=cmd_upload_unlisted)

    p_batch = sub.add_parser("batch", help="Run the automated resumable pipeline across queue.json.")
    p_batch.add_argument("--queue", default="queue.json", help="Path to queue JSON file (default: queue.json).")
    p_batch.add_argument(
        "--until",
        choices=STAGE_ORDER,
        default="render",
        help="Stop each movie after this stage (default: render).",
    )
    p_batch.add_argument("--limit", type=int, default=None, help="Maximum number of enabled queue items to process.")
    p_batch.add_argument("--slug", default=None, help="Process only this movie slug from the queue.")
    p_batch.add_argument("--tts-engine", choices=["auto", "elevenlabs", "edge"], default="auto", help="Narration TTS engine.")
    p_batch.add_argument("--music", default=None, help="Optional explicit path to background music track.")
    p_batch.add_argument("--model", default=None, help="Override GEMINI_MODEL.")
    p_batch.add_argument("--title-index", type=int, default=0, help="Title option index (0, 1, or 2) for upload.")
    p_batch.add_argument("--client-secrets", default=None, help="Path to Google OAuth client_secrets.json.")
    p_batch.add_argument("--dry-run", action="store_true", help="Preview stages to run/skip without modifying files.")
    p_batch.add_argument("--force", action="store_true", help="Re-run stages even if outputs already exist.")
    p_batch.add_argument("--stop-on-error", action="store_true", help="Abort batch immediately on first failure.")
    p_batch.set_defaults(func=cmd_batch)

    p_queue = sub.add_parser("queue", help="Inspect or reset items in queue.json.")
    q_sub = p_queue.add_subparsers(dest="queue_action", required=True)

    p_q_list = q_sub.add_parser("list", help="List movies in queue.json and their on-disk readiness.")
    p_q_list.add_argument("--queue", default="queue.json", help="Path to queue JSON file (default: queue.json).")
    p_q_list.set_defaults(func=cmd_queue)

    p_q_reset = q_sub.add_parser("reset", help="Reset a movie's status in queue.json back to pending.")
    p_q_reset.add_argument("--slug", required=True, help="Movie slug to reset.")
    p_q_reset.add_argument("--queue", default="queue.json", help="Path to queue JSON file (default: queue.json).")
    p_q_reset.set_defaults(func=cmd_queue)

    p_site = sub.add_parser("build-site", help="Enrich catalog via official TMDb API and build site/ for GitHub Pages.")
    p_site.add_argument("--queue", default="queue.json", help="Path to queue JSON file (default: queue.json).")
    p_site.set_defaults(func=cmd_build_site)

    p_cloud = sub.add_parser("cloud-publish", help="Autonomous cloud publish for 1 movie with channel lock and daily limit.")
    p_cloud.add_argument("--queue", default="queue.json", help="Path to queue JSON file (default: queue.json).")
    p_cloud.add_argument("--slug", default=None, help="Optional specific movie slug to publish.")
    p_cloud.add_argument("--dry-run", action="store_true", help="Preview next movie without rendering or uploading.")
    p_cloud.set_defaults(func=cmd_cloud_publish)

    p_rep = sub.add_parser("daily-report", help="Run zero-AI 24h audit and open daily GitHub Issue.")
    p_rep.add_argument("--dry-run", action="store_true", help="Print report locally without opening a GitHub Issue.")
    p_rep.set_defaults(func=cmd_daily_report)

    p_auth = sub.add_parser("auth-export", help="Run local YouTube OAuth once and print Secrets for GitHub Actions.")
    p_auth.add_argument("--client-secrets", default=None, help="Path to client_secrets.json.")
    p_auth.set_defaults(func=cmd_auth_export)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except Exception as exc:
        print(f"\n[ERROR] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
