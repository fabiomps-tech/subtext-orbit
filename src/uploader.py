"""YouTube Data API v3 uploader with headless OAuth and strict YT_CHANNEL_ID lock."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

from .config import (
    BASE_DIR,
    YOUTUBE_CLIENT_SECRETS,
    YT_CHANNEL_ID,
    YT_CLIENT_ID,
    YT_CLIENT_SECRET,
    YT_REFRESH_TOKEN,
    YT_UPLOAD_CAPTIONS,
    get_project_dir,
)
from .state import log_publish_attempt, pause_network

YOUTUBE_UPLOAD_SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]


class ChannelLockError(RuntimeError):
    """Raised when authenticated YouTube channel does not match YT_CHANNEL_ID."""


def _resolve_client_secrets(explicit_path: str | None) -> Path:
    """Resolve path to OAuth client_secrets.json."""
    raw = (explicit_path or YOUTUBE_CLIENT_SECRETS).strip()
    p = Path(raw)
    if not p.is_absolute():
        p = BASE_DIR / p
    if not p.exists():
        raise FileNotFoundError(
            f"YouTube OAuth client secrets file not found: {p}\n"
            "Download your Desktop App OAuth JSON from Google Cloud Console and save it as client_secrets.json."
        )
    return p


def _get_authenticated_service(client_secrets_path: Path | None = None):
    """Authenticate via headless env Secrets (YT_CLIENT_ID/SECRET/REFRESH_TOKEN) or local OAuth."""
    if YT_CLIENT_ID and YT_CLIENT_SECRET and YT_REFRESH_TOKEN:
        creds = Credentials(
            token=None,
            refresh_token=YT_REFRESH_TOKEN,
            token_uri="https://oauth2.googleapis.com/token",
            client_id=YT_CLIENT_ID,
            client_secret=YT_CLIENT_SECRET,
            scopes=YOUTUBE_UPLOAD_SCOPES,
        )
        creds.refresh(Request())
        return build("youtube", "v3", credentials=creds)

    secrets_path = _resolve_client_secrets(str(client_secrets_path) if client_secrets_path else None)
    token_path = BASE_DIR / "token.json"
    creds: Credentials | None = None

    if token_path.exists():
        creds = Credentials.from_authorized_user_file(str(token_path), YOUTUBE_UPLOAD_SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
            except Exception:
                creds = None
        if not creds or not creds.valid:
            flow = InstalledAppFlow.from_client_secrets_file(str(secrets_path), YOUTUBE_UPLOAD_SCOPES)
            creds = flow.run_local_server(port=0)
        token_path.write_text(creds.to_json(), encoding="utf-8")

    return build("youtube", "v3", credentials=creds)


def verify_authenticated_channel(youtube, expected_channel_id: str | None = None) -> tuple[str, str]:
    """Verify the authenticated YouTube channel ID matches YT_CHANNEL_ID; pause network if not."""
    expected = (expected_channel_id if expected_channel_id is not None else YT_CHANNEL_ID).strip()
    resp = youtube.channels().list(part="id,snippet", mine=True).execute()
    items = resp.get("items") or []
    if not items:
        reason = "Authenticated Google account has no active YouTube channel."
        pause_network("youtube", reason)
        raise ChannelLockError(reason)

    channel = items[0]
    actual_id = str(channel.get("id", "")).strip()
    actual_title = str(channel.get("snippet", {}).get("title", "")).strip()

    if not expected:
        reason = f"YT_CHANNEL_ID is empty; refusing upload to unverified channel '{actual_title}' ({actual_id})."
        pause_network("youtube", reason)
        raise ChannelLockError(reason)

    if actual_id != expected:
        reason = (
            f"Channel lock mismatch: authenticated channel is '{actual_title}' ({actual_id}), "
            f"expected YT_CHANNEL_ID={expected}."
        )
        pause_network("youtube", reason)
        raise ChannelLockError(reason)

    print(f"Channel lock verified: {actual_title} ({actual_id})")
    return actual_id, actual_title


def export_oauth_env(client_secrets: str | None = None) -> dict[str, str]:
    """Run interactive OAuth once locally and print YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN."""
    secrets_path = _resolve_client_secrets(client_secrets)
    flow = InstalledAppFlow.from_client_secrets_file(str(secrets_path), YOUTUBE_UPLOAD_SCOPES)
    creds = flow.run_local_server(port=0)
    (BASE_DIR / "token.json").write_text(creds.to_json(), encoding="utf-8")

    youtube = build("youtube", "v3", credentials=creds)
    resp = youtube.channels().list(part="id,snippet", mine=True).execute()
    items = resp.get("items") or []
    ch_id = items[0]["id"] if items else "UNKNOWN"
    ch_title = items[0]["snippet"]["title"] if items else "UNKNOWN"

    print("\n=== YOUTUBE OAUTH SECRETS FOR GITHUB ACTIONS ===")
    print(f"Authenticated Channel: {ch_title} ({ch_id})")
    if YT_CHANNEL_ID and ch_id != YT_CHANNEL_ID:
        print(f"[WARN] Channel ID {ch_id} != expected YT_CHANNEL_ID {YT_CHANNEL_ID}!")
    print(f"YT_CLIENT_ID={creds.client_id}")
    print(f"YT_CLIENT_SECRET={creds.client_secret}")
    print(f"YT_REFRESH_TOKEN={creds.refresh_token}")
    print(f"YT_CHANNEL_ID={ch_id}")
    return {
        "YT_CLIENT_ID": str(creds.client_id or ""),
        "YT_CLIENT_SECRET": str(creds.client_secret or ""),
        "YT_REFRESH_TOKEN": str(creds.refresh_token or ""),
        "YT_CHANNEL_ID": str(ch_id),
    }


def set_video_thumbnail(youtube: Any, video_id: str, thumbnail_path: Path | str) -> bool:
    """Upload a custom 1280x720 thumbnail to YouTube; log warning and continue cleanly if unauthorized."""
    thumb = Path(thumbnail_path)
    if not thumb.exists():
        print(f"[WARN] Thumbnail file not found at {thumb}; skipping thumbnail upload.")
        return False
    size_bytes = thumb.stat().st_size
    if size_bytes > 2 * 1024 * 1024:
        print(f"[WARN] Thumbnail {thumb} is {size_bytes} bytes (>2 MB YouTube limit); skipping.")
        return False

    mimetype = "image/jpeg" if thumb.suffix.lower() in {".jpg", ".jpeg"} else "image/png"
    try:
        youtube.thumbnails().set(
            videoId=video_id,
            media_body=MediaFileUpload(str(thumb), mimetype=mimetype),
        ).execute()
        print(f"[OK] Custom thumbnail uploaded for video {video_id}.")
        return True
    except Exception as exc:
        print(f"[WARN] Could not upload custom thumbnail for {video_id} (non-fatal): {exc}")
        return False


def upload_video_captions(
    youtube: Any,
    video_id: str,
    srt_path: Path | str,
    language: str = "en",
) -> bool:
    """Upload SRT captions to YouTube (non-fatal if OAuth token lacks youtube.force-ssl scope)."""
    srt = Path(srt_path)
    if not srt.exists():
        return False
    try:
        youtube.captions().insert(
            part="snippet",
            body={
                "snippet": {
                    "videoId": video_id,
                    "language": language,
                    "name": "English",
                    "isDraft": False,
                }
            },
            media_body=MediaFileUpload(str(srt), mimetype="application/octet-stream"),
        ).execute()
        print(f"[OK] Captions uploaded ({language}) for video {video_id}.")
        return True
    except Exception as exc:
        print(f"[WARN] Could not upload captions for {video_id} (non-fatal): {exc}")
        return False


def upload_video(
    slug: str,
    title_index: int = 0,
    client_secrets: str | None = None,
    privacy_status: str = "unlisted",
    enforce_channel_lock: bool = True,
    thumbnail_path: Path | str | None = None,
) -> dict[str, Any]:
    """Upload final_video.mp4 to YouTube after validating channel lock."""
    allowed_privacy = {"unlisted", "public", "private"}
    resolved_privacy = privacy_status.strip().lower()
    if resolved_privacy not in allowed_privacy:
        raise ValueError(f"Unsupported privacy_status '{privacy_status}'.")

    project_dir = get_project_dir(slug)
    video_path = project_dir / "final_video.mp4"
    meta_path = project_dir / "metadata.json"

    if not video_path.exists():
        raise FileNotFoundError(f"final_video.mp4 not found at {video_path}. Run `python main.py render` first.")
    if not meta_path.exists():
        raise FileNotFoundError(f"metadata.json not found at {meta_path}. Run `python main.py render` first.")

    metadata = json.loads(meta_path.read_text(encoding="utf-8"))
    titles = metadata.get("title_options", [])
    if not titles:
        raise ValueError("metadata.json has no title_options.")
    idx = min(max(0, title_index), len(titles) - 1)
    chosen_title = titles[idx][:100]

    youtube = _get_authenticated_service(Path(client_secrets) if client_secrets else None)
    channel_id = ""
    channel_title = ""
    if enforce_channel_lock:
        try:
            channel_id, channel_title = verify_authenticated_channel(youtube)
        except ChannelLockError as exc:
            log_publish_attempt("youtube", slug, "paused_channel_mismatch", {"reason": str(exc)})
            raise

    body: dict[str, Any] = {
        "snippet": {
            "title": chosen_title,
            "description": metadata["description"][:5000],
            "tags": metadata.get("tags", [])[:30],
            "categoryId": metadata.get("category_id", "1"),
            "defaultLanguage": metadata.get("default_language", "en"),
            "defaultAudioLanguage": "en",
        },
        "status": {
            "privacyStatus": resolved_privacy,
            "selfDeclaredMadeForKids": False,
        },
    }

    media = MediaFileUpload(
        str(video_path),
        mimetype="video/mp4",
        chunksize=8 * 1024 * 1024,
        resumable=True,
    )

    print(f"Uploading '{chosen_title}' as {resolved_privacy.upper()} to YouTube...")
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)

    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            print(f"  Upload progress: {int(status.progress() * 100)}%")

    video_id = response["id"]
    watch_url = f"https://www.youtube.com/watch?v={video_id}"
    studio_checks_url = f"https://studio.youtube.com/video/{video_id}/edit"
    actual_privacy = response.get("status", {}).get("privacyStatus", resolved_privacy)

    resolved_thumb = Path(thumbnail_path) if thumbnail_path else (project_dir / "thumbnail.jpg")
    thumb_uploaded = set_video_thumbnail(youtube, video_id, resolved_thumb) if resolved_thumb.exists() else False

    srt_path = project_dir / "subtitles.srt"
    captions_uploaded = (
        upload_video_captions(youtube, video_id, srt_path)
        if (YT_UPLOAD_CAPTIONS and srt_path.exists())
        else False
    )

    print(f"\n=== {actual_privacy.upper()} UPLOAD COMPLETE ===")
    print(f"Video ID: {video_id}")
    print(f"Privacy Status: {actual_privacy}")
    print(f"Thumbnail uploaded: {thumb_uploaded}")
    print(f"Watch URL: {watch_url}")
    print(f"YouTube Studio: {studio_checks_url}")

    return {
        "video_id": video_id,
        "privacy_status": actual_privacy,
        "thumbnail_uploaded": thumb_uploaded,
        "captions_uploaded": captions_uploaded,
        "title_used": chosen_title,
        "channel_id": channel_id,
        "channel_title": channel_title,
        "watch_url": watch_url,
        "studio_url": studio_checks_url,
    }


def upload_unlisted(
    slug: str,
    title_index: int = 0,
    client_secrets: str | None = None,
) -> dict[str, Any]:
    """Upload final_video.mp4 strictly as privacyStatus='unlisted' for Content ID check."""
    return upload_video(
        slug=slug,
        title_index=title_index,
        client_secrets=client_secrets,
        privacy_status="unlisted",
        enforce_channel_lock=True,
    )
