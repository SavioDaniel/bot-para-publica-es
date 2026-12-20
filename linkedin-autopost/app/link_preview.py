"""Lê título, descrição e imagem (tags Open Graph) de um link para montar o card de prévia.

A API do LinkedIn não monta a prévia sozinha: quem publica precisa mandar título e miniatura.
"""
import html
import re
from urllib.parse import urljoin

import requests

URL_RE = re.compile(r"https?://[^\s<>()\"']+")
_META = re.compile(r"<meta\s+[^>]*>", re.I)
_ATTR = re.compile(r'(\w[\w:-]*)\s*=\s*("([^"]*)"|\'([^\']*)\')', re.I)
_TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)


def find_link(text: str) -> str | None:
    m = URL_RE.search(text or "")
    return m.group(0).rstrip(".,;:!?") if m else None


def parse_preview(page: str, base_url: str) -> dict:
    meta = {}
    for tag in _META.findall(page):
        attrs = {m.group(1).lower(): (m.group(3) if m.group(3) is not None else m.group(4)) for m in _ATTR.finditer(tag)}
        key = (attrs.get("property") or attrs.get("name") or "").lower()
        if key and "content" in attrs and key not in meta:
            meta[key] = html.unescape(attrs["content"]).strip()
    title = meta.get("og:title") or meta.get("twitter:title")
    if not title:
        m = _TITLE.search(page)
        title = html.unescape(m.group(1)).strip() if m else ""
    image = meta.get("og:image") or meta.get("twitter:image")
    return {
        "url": base_url,
        "title": title,
        "description": meta.get("og:description") or meta.get("description") or "",
        "image": urljoin(base_url, image) if image else None,
    }


def fetch_preview(url: str) -> dict:
    try:
        r = requests.get(url, timeout=20, headers={"User-Agent": "Mozilla/5.0 (linkedin-autopost)"})
        r.raise_for_status()
        return parse_preview(r.text[:500_000], r.url)
    except requests.RequestException:
        return {"url": url, "title": "", "description": "", "image": None}


def fetch_image(url: str) -> bytes | None:
    try:
        r = requests.get(url, timeout=30, headers={"User-Agent": "Mozilla/5.0 (linkedin-autopost)"})
        r.raise_for_status()
        if not r.headers.get("Content-Type", "").startswith("image/"):
            return None
        return r.content
    except requests.RequestException:
        return None
