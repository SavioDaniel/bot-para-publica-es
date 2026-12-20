"""Publicação no LinkedIn pela API oficial (produto "Share on LinkedIn").

Docs:
- Posts:  https://learn.microsoft.com/en-us/linkedin/marketing/community-management/shares/posts-api
- Images: https://learn.microsoft.com/en-us/linkedin/marketing/community-management/shares/images-api
- Videos: https://learn.microsoft.com/en-us/linkedin/marketing/community-management/shares/videos-api
"""
import re
import time

import requests

API = "https://api.linkedin.com/rest"

# Caracteres reservados do "little text format" do LinkedIn. Sem escapar, o texto pode ser cortado.
_RESERVED = set("\\|{}@[]()<>#*_~")
_HASHTAG = re.compile(r"(?<![\w#])#(\w+)", re.UNICODE)


def _escape(text: str) -> str:
    return "".join("\\" + c if c in _RESERVED else c for c in text)


def to_commentary(text: str) -> str:
    """Escapa o texto e transforma #hashtags em hashtags clicáveis."""
    out, pos = [], 0
    for m in _HASHTAG.finditer(text):
        out.append(_escape(text[pos:m.start()]))
        out.append("{hashtag|\\#|" + m.group(1) + "}")
        pos = m.end()
    out.append(_escape(text[pos:]))
    return "".join(out)


def post_url(urn: str) -> str:
    return f"https://www.linkedin.com/feed/update/{urn}/" if urn else "https://www.linkedin.com/in/me/recent-activity/all/"


class LinkedIn:
    def __init__(self, token: str, person_id: str, version: str):
        self.token, self.owner, self.version = token, f"urn:li:person:{person_id}", version

    def _headers(self, json_body=True) -> dict:
        h = {"Authorization": f"Bearer {self.token}", "LinkedIn-Version": self.version,
             "X-Restli-Protocol-Version": "2.0.0"}
        if json_body:
            h["Content-Type"] = "application/json"
        return h

    def _post(self, path: str, body: dict, ok=(200, 201)) -> requests.Response:
        r = requests.post(f"{API}/{path}", json=body, headers=self._headers(), timeout=60)
        if r.status_code not in ok:
            raise RuntimeError(f"LinkedIn {path} respondeu {r.status_code}: {r.text[:300]}")
        return r

    # ---------------------------------------------------------------- uploads
    def upload_image(self, data: bytes) -> str:
        """Sobe uma imagem (JPG, PNG ou GIF) e devolve a URN urn:li:image:..."""
        v = self._post("images?action=initializeUpload",
                       {"initializeUploadRequest": {"owner": self.owner}}).json()["value"]
        r = requests.put(v["uploadUrl"], data=data, timeout=120,
                         headers={"Authorization": f"Bearer {self.token}"})
        if r.status_code not in (200, 201):
            raise RuntimeError(f"Upload da imagem falhou: {r.status_code}")
        return v["image"]

    def upload_video(self, data: bytes, wait_seconds: int = 120) -> str:
        """Sobe um vídeo MP4 em partes de 4 MB e devolve a URN urn:li:video:..."""
        v = self._post("videos?action=initializeUpload", {"initializeUploadRequest": {
            "owner": self.owner, "fileSizeBytes": len(data),
            "uploadCaptions": False, "uploadThumbnail": False}}).json()["value"]
        etags = []
        for part in v["uploadInstructions"]:
            chunk = data[part["firstByte"]:part["lastByte"] + 1]
            r = requests.put(part["uploadUrl"], data=chunk, timeout=300,
                             headers={"Content-Type": "application/octet-stream"})
            if r.status_code not in (200, 201):
                raise RuntimeError(f"Upload do vídeo falhou: {r.status_code}")
            etags.append(r.headers.get("etag", ""))
        self._post("videos?action=finalizeUpload", {"finalizeUploadRequest": {
            "video": v["video"], "uploadToken": v.get("uploadToken", ""), "uploadedPartIds": etags}})
        self._wait_video(v["video"], wait_seconds)
        return v["video"]

    def _wait_video(self, urn: str, wait_seconds: int) -> None:
        deadline = time.time() + wait_seconds
        quoted = requests.utils.quote(urn, safe="")
        while time.time() < deadline:
            r = requests.get(f"{API}/videos/{quoted}", headers=self._headers(False), timeout=30)
            status = r.json().get("status") if r.ok else None
            if status == "AVAILABLE":
                return
            if status == "PROCESSING_FAILED":
                raise RuntimeError("O LinkedIn não conseguiu processar o vídeo (use MP4, de 3 s a 30 min).")
            time.sleep(5)
        # Ainda processando: o LinkedIn aceita o post mesmo assim e o vídeo aparece quando terminar.

    # ---------------------------------------------------------------- post
    def publish(self, text: str, content: dict | None = None) -> str:
        """Publica no perfil pessoal. `content` é o bloco de mídia já montado (ver helpers abaixo)."""
        body = {
            "author": self.owner,
            "commentary": to_commentary(text),
            "visibility": "PUBLIC",
            "distribution": {"feedDistribution": "MAIN_FEED", "targetEntities": [],
                             "thirdPartyDistributionChannels": []},
            "lifecycleState": "PUBLISHED",
            "isReshareDisabledByAuthor": False,
        }
        if content:
            body["content"] = content
        r = self._post("posts", body, ok=(201,))
        return r.headers.get("x-restli-id", "")


# Blocos de conteúdo da Posts API
def image_content(urns: list[str], alt: str = "") -> dict:
    if len(urns) == 1:
        return {"media": {"id": urns[0], "altText": alt[:300]}}
    return {"multiImage": {"images": [{"id": u, "altText": alt[:300]} for u in urns[:20]]}}


def video_content(urn: str, title: str = "") -> dict:
    return {"media": {"id": urn, "title": title[:200]}}


def article_content(url: str, title: str, description: str = "", thumbnail: str | None = None) -> dict:
    art = {"source": url, "title": title[:200] or url}
    if description:
        art["description"] = description[:250]
    if thumbnail:
        art["thumbnail"] = thumbnail
    return {"article": art}
