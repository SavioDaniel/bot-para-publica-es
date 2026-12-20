"""Lê a atividade pública recente no GitHub para servir de assunto quando a fila de ideias está vazia."""
from datetime import datetime, timedelta, timezone

import requests


def recent_activity(username: str, days: int = 7) -> str:
    if not username:
        return ""
    try:
        r = requests.get(f"https://api.github.com/users/{username}/events/public", timeout=20,
                         headers={"Accept": "application/vnd.github+json"})
        r.raise_for_status()
    except requests.RequestException:
        return ""
    since = datetime.now(timezone.utc) - timedelta(days=days)
    lines = []
    for ev in r.json():
        created = datetime.fromisoformat(ev["created_at"].replace("Z", "+00:00"))
        if created < since:
            continue
        repo = ev["repo"]["name"]
        if ev["type"] == "PushEvent":
            for c in ev["payload"].get("commits", [])[:5]:
                lines.append(f"- commit em {repo}: {c['message'].splitlines()[0]}")
        elif ev["type"] == "CreateEvent" and ev["payload"].get("ref_type") == "repository":
            lines.append(f"- criou o repositório {repo}: {ev['payload'].get('description') or ''}")
        elif ev["type"] == "ReleaseEvent":
            lines.append(f"- publicou release em {repo}: {ev['payload']['release'].get('name')}")
    return "\n".join(lines[:30])
