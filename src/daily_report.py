"""Zero-AI 24-hour GitHub Actions & publishing auditor that opens daily GitHub Issues."""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .config import BASE_DIR, MIN_PENDING_QUEUE, MUSIC_DIR, SITE_URL, YT_CHANNEL_ID, YT_DAILY_LIMIT
from .state import get_today_publish_count, load_published, load_social_log, today_brt

GITHUB_API = "https://api.github.com"
REPORT_LABEL = "daily-report"
FAILURE_WINDOW_DAYS = 3
FAILURE_STATUSES = {"paused_channel_mismatch", "skipped_missing_oauth"}


def _gh_request(
    method: str,
    path: str,
    token: str,
    payload: dict[str, Any] | None = None,
) -> Any:
    """Call GitHub REST API with Bearer token."""
    url = f"{GITHUB_API}{path}"
    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "subtext-orbit-auditor",
    }
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"

    req = Request(url, data=data, headers=headers, method=method)
    with urlopen(req, timeout=20) as resp:
        raw = resp.read().decode("utf-8")
        return json.loads(raw) if raw else {}


def _check_site_http(url: str) -> tuple[int | None, str]:
    """Check HTTP status of the public GitHub Pages showcase."""
    if not url:
        return None, "SITE_URL empty"
    req = Request(url, headers={"User-Agent": "subtext-orbit-auditor"}, method="GET")
    try:
        with urlopen(req, timeout=15) as resp:
            return resp.status, "OK"
    except HTTPError as exc:
        return exc.code, f"HTTP {exc.code}"
    except (URLError, OSError) as exc:
        return None, str(exc)


def _audit_workflows_24h(repo: str, token: str) -> tuple[dict[str, dict[str, int]], list[str]]:
    """Summarize GitHub Actions runs over the last 24 hours without AI."""
    counts: dict[str, dict[str, int]] = {}
    failures: list[str] = []
    if not (repo and token):
        return counts, failures

    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
    data = _gh_request("GET", f"/repos/{repo}/actions/runs?per_page=50", token)
    for run in data.get("workflow_runs", []):
        created = datetime.fromisoformat(run["created_at"].replace("Z", "+00:00"))
        if created < cutoff:
            continue
        wf_name = str(run.get("name", "unknown"))
        counts.setdefault(wf_name, {"total": 0, "success": 0, "failure": 0, "other": 0})
        counts[wf_name]["total"] += 1
        conclusion = run.get("conclusion")
        if conclusion == "success":
            counts[wf_name]["success"] += 1
        elif conclusion in {"failure", "timed_out", "cancelled"}:
            counts[wf_name]["failure"] += 1
            failures.append(f"{wf_name} (#{run.get('run_number')}): {conclusion} — {run.get('html_url')}")
        else:
            counts[wf_name]["other"] += 1
    return counts, failures


def _recent_publish_failures(social_log: dict[str, Any]) -> list[dict[str, Any]]:
    """Group failures logged in the last days by slug and status, most recent first."""
    cutoff = (datetime.now(timezone.utc) - timedelta(days=FAILURE_WINDOW_DAYS)).isoformat()
    grouped: dict[tuple[str, str], dict[str, Any]] = {}
    for entries in social_log.get("daily", {}).values():
        for entry in entries:
            status = str(entry.get("status", ""))
            stamp = str(entry.get("timestamp", ""))
            if not (status.startswith("failed") or status in FAILURE_STATUSES) or stamp < cutoff:
                continue
            slug = str(entry.get("slug", "?"))
            info = grouped.setdefault(
                (slug, status), {"slug": slug, "status": status, "count": 0, "last": "", "reason": ""}
            )
            info["count"] += 1
            if stamp >= info["last"]:
                info["last"] = stamp
                info["reason"] = " ".join(str(entry.get("reason", "")).split())[:200]
    return sorted(grouped.values(), key=lambda i: i["last"], reverse=True)


def run_daily_report(dry_run: bool = False) -> dict[str, Any]:
    """Audit last 24h runs, publications, paused networks, and site HTTP; open GitHub Issue."""
    day_brt = today_brt()
    token = os.getenv("GITHUB_TOKEN", "").strip()
    repo = os.getenv("GITHUB_REPOSITORY", "").strip()

    wf_counts, wf_failures = _audit_workflows_24h(repo, token)
    published_data = load_published()
    social_log = load_social_log()
    today_pub_count = get_today_publish_count("youtube", day_brt)

    today_items = [
        item for item in published_data.get("items", []) if item.get("published_date_brt") == day_brt
    ]
    paused_networks = {
        k: v for k, v in social_log.get("paused_networks", {}).items() if isinstance(v, dict) and v.get("paused")
    }
    site_status, site_note = _check_site_http(SITE_URL)

    attention: list[str] = []
    if wf_failures:
        attention.append(f"{len(wf_failures)} falha(s) em workflows nas últimas 24h")
    if paused_networks:
        for net, info in paused_networks.items():
            attention.append(f"Rede pausada ({net}): {info.get('reason', 'sem motivo')}")
    if site_status != 200:
        attention.append(f"Site fora do ar ou não retornou HTTP 200 ({SITE_URL} -> {site_note})")

    queue_file = BASE_DIR / "queue.json"
    if queue_file.exists():
        try:
            q_items = json.loads(queue_file.read_text(encoding="utf-8"))
            if isinstance(q_items, list):
                pending_enabled = sum(
                    1
                    for it in q_items
                    if it.get("enabled", True) and it.get("status", "pending") not in {"published", "uploaded_unlisted"}
                )
                if pending_enabled < MIN_PENDING_QUEUE:
                    attention.append(f"Fila baixa em queue.json: apenas {pending_enabled} filme(s) pendente(s) (mínimo {MIN_PENDING_QUEUE})")
        except Exception:
            pass

    music_exts = {".mp3", ".wav", ".m4a", ".ogg", ".flac"}
    music_count = (
        sum(1 for p in MUSIC_DIR.iterdir() if p.is_file() and p.suffix.lower() in music_exts)
        if MUSIC_DIR.exists()
        else 0
    )
    if music_count == 0:
        attention.append("Nenhuma trilha de fundo encontrada em assets/music/ (vídeos saindo só com narração)")

    publish_failures = _recent_publish_failures(social_log)
    for info in publish_failures:
        attention.append(f"{info['count']}x `{info['status']}` em **{info['slug']}** (últimos {FAILURE_WINDOW_DAYS} dias)")

    n_att = len(attention)
    if n_att == 0:
        title = f"✅ Relatório Diário — Subtext Orbit ({day_brt})"
    else:
        title = f"⚠️ Relatório Diário — Subtext Orbit ({day_brt}) — {n_att} ponto(s) de atenção"

    wf_lines = [
        f"- **{name}**: {st['success']}/{st['total']} sucesso(s), {st['failure']} falha(s)"
        for name, st in sorted(wf_counts.items())
    ] or ["- Sem execuções registradas via GitHub API (execução local ou token ausente)."]

    pub_lines = [
        f"- **{it.get('movie_title')} ({it.get('year')})** [`{it.get('privacy_status')}`] — {it.get('watch_url')}"
        for it in today_items
    ] or ["- Nenhuma publicação concluída hoje."]

    paused_lines = [
        f"- **{net}**: {info.get('reason', '')} (desde {info.get('paused_at', '')})"
        for net, info in paused_networks.items()
    ] or ["- Nenhuma rede pausada."]

    failure_lines = [
        f"- ❌ **{i['slug']}** `{i['status']}` ({i['count']}x, última em {i['last'][:16]} UTC): {i['reason']}"
        for i in publish_failures
    ] or ["- Nenhuma falha registrada."]

    att_lines = [f"- ⚠️ {a}" for a in attention] or ["- ✅ Nenhum ponto de atenção."]

    body = "\n".join(
        [
            f"## Auditoria Automática — {day_brt} (BRT)",
            "",
            f"- **Canal alvo (`YT_CHANNEL_ID`)**: `{YT_CHANNEL_ID}`",
            f"- **Publicações hoje vs meta**: `{today_pub_count} / {YT_DAILY_LIMIT}`",
            f"- **Vitrine pública**: {SITE_URL} (HTTP `{site_status}` — {site_note})",
            "",
            "### Pontos de atenção",
            *att_lines,
            "",
            f"### Falhas de publicação (últimos {FAILURE_WINDOW_DAYS} dias)",
            *failure_lines,
            "",
            "### Workflows (últimas 24h)",
            *wf_lines,
            *(["", "**Falhas detectadas:**", *[f"- {f}" for f in wf_failures]] if wf_failures else []),
            "",
            "### Publicações confirmadas hoje",
            *pub_lines,
            "",
            "### Redes pausadas",
            *paused_lines,
        ]
    )

    if dry_run or not (token and repo):
        print(f"\nTITLE: {title}\n\n{body}")
        return {"title": title, "attention_points": n_att, "issue_url": None, "dry_run": True}

    # Ensure label exists (ignore error if already exists)
    try:
        _gh_request(
            "POST",
            f"/repos/{repo}/labels",
            token,
            {"name": REPORT_LABEL, "color": "38BDF8", "description": "Automated daily pipeline audit"},
        )
    except HTTPError:
        pass

    # Close open previous daily-report issues
    open_issues = _gh_request(
        "GET",
        f"/repos/{repo}/issues?state=open&labels={REPORT_LABEL}&per_page=20",
        token,
    )
    for iss in open_issues:
        num = iss.get("number")
        if num:
            _gh_request("PATCH", f"/repos/{repo}/issues/{num}", token, {"state": "closed"})

    created = _gh_request(
        "POST",
        f"/repos/{repo}/issues",
        token,
        {"title": title, "body": body, "labels": [REPORT_LABEL]},
    )
    issue_url = created.get("html_url")
    print(f"Opened daily report issue: {issue_url}")
    return {"title": title, "attention_points": n_att, "issue_url": issue_url, "dry_run": False}
