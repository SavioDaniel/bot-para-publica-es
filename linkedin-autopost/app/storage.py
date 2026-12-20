"""Estado guardado em arquivos JSON dentro de data/ (o GitHub Actions faz commit deles)."""
import json
from datetime import datetime, timezone
from pathlib import Path


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    def __init__(self, data_dir: Path):
        self.dir = data_dir
        self.dir.mkdir(parents=True, exist_ok=True)
        self.ideas: list[dict] = self._read("ideas.json", [])
        self.state: dict = self._read("state.json", {})
        self.posts: list[dict] = self._read("posts.json", [])
        self.state.setdefault("drafts", {})
        self.state.setdefault("telegram_offset", 0)
        self.state.setdefault("next_id", 1)

    def _read(self, name, default):
        p = self.dir / name
        if not p.exists():
            return default
        txt = p.read_text(encoding="utf-8").strip()
        return json.loads(txt) if txt else default

    def save(self) -> None:
        for name, obj in (("ideas.json", self.ideas), ("state.json", self.state), ("posts.json", self.posts)):
            (self.dir / name).write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def _new_id(self) -> int:
        i = self.state["next_id"]
        self.state["next_id"] = i + 1
        return i

    # ---- ideias ----
    def add_idea(self, text: str, category: str = "geral", media: list[dict] | None = None,
                 media_group_id: str | None = None) -> dict:
        idea = {"id": self._new_id(), "text": text, "category": category, "used": False,
                "media": media or [], "media_group_id": media_group_id, "created_at": now_iso()}
        self.ideas.append(idea)
        return idea

    def pending_ideas(self) -> list[dict]:
        return [i for i in self.ideas if not i["used"]]

    def pick_idea(self) -> dict | None:
        """Ideia mais antiga, preferindo uma categoria diferente do último post."""
        pending = self.pending_ideas()
        if not pending:
            return None
        last_cat = self.posts[-1]["category"] if self.posts else None
        different = [i for i in pending if i["category"] != last_cat]
        return (different or pending)[0]

    def idea_by_media_group(self, group_id: str) -> dict | None:
        return next((i for i in self.ideas if group_id and i.get("media_group_id") == group_id), None)

    def get_idea(self, idea_id) -> dict | None:
        return next((i for i in self.ideas if i["id"] == idea_id), None)

    # ---- rascunhos ----
    def add_draft(self, text: str, idea: dict | None, source: str, link: str | None = None) -> dict:
        d = {
            "id": self._new_id(),
            "text": text,
            "idea_id": idea["id"] if idea else None,
            "category": idea["category"] if idea else "projeto",
            "source": source,
            "media": list(idea.get("media", [])) if idea else [],
            "link": link,
            "status": "pending",
            "tg_message_id": None,
            "created_at": now_iso(),
        }
        self.state["drafts"][str(d["id"])] = d
        return d

    def get_draft(self, draft_id) -> dict | None:
        return self.state["drafts"].get(str(draft_id))

    def draft_by_message(self, message_id: int) -> dict | None:
        return next((d for d in self.state["drafts"].values() if d["tg_message_id"] == message_id), None)

    def pending_drafts(self) -> list[dict]:
        return [d for d in self.state["drafts"].values() if d["status"] == "pending"]
