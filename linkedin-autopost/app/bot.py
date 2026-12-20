"""Lógica principal: lê o Telegram, gera rascunhos nos dias certos e publica o que for aprovado.

Uso:
  python -m app.bot          # roda uma vez (é o que o GitHub Actions faz a cada 15 min)
  python -m app.bot --loop   # fica rodando no seu PC, respondendo na hora
  python -m app.bot --chat-id  # mostra o seu chat_id do Telegram
"""
import sys
import time
import traceback
from datetime import date, datetime
from zoneinfo import ZoneInfo

from . import config as cfgmod
from . import github_activity, link_preview
from .generator import generate_post
from .linkedin import LinkedIn, article_content, image_content, post_url, video_content
from .storage import Store, now_iso
from .telegram import Telegram

TELEGRAM_MAX_BYTES = 20 * 1024 * 1024  # bots só conseguem baixar arquivos de até 20 MB

HELP = """Comandos:
/projeto <texto>  - ideia sobre um projeto
/aprendizado <texto> - algo que você aprendeu
/livro <texto> - livro que está lendo
(qualquer texto sem comando vira ideia geral)

📷 Fotos e 🎬 vídeos: mande junto com a ideia, com o texto na legenda (pode ser álbum com várias fotos).
🔗 Links: coloque o link no texto. Se não tiver foto/vídeo, o post sai com o card de prévia do link.

/gerar - gerar um rascunho agora
/fila - ver ideias na fila
/apagar <número> - tirar uma ideia da fila
/ajuda - esta mensagem

Para editar um rascunho: responda (reply) a mensagem dele com o texto novo.
Para pôr foto/vídeo num rascunho: responda a mensagem dele com a foto/vídeo."""

CATEGORY_CMDS = {"/projeto": "projeto", "/aprendizado": "aprendizado", "/livro": "livro"}


def extract_media(msg: dict) -> dict | None:
    """Pega a foto/vídeo de uma mensagem do Telegram."""
    if msg.get("photo"):
        p = msg["photo"][-1]  # maior resolução
        return {"type": "image", "file_id": p["file_id"], "mime": "image/jpeg", "size": p.get("file_size", 0)}
    if msg.get("video"):
        v = msg["video"]
        return {"type": "video", "file_id": v["file_id"], "mime": v.get("mime_type", "video/mp4"),
                "size": v.get("file_size", 0)}
    doc = msg.get("document")
    if doc:
        mime = doc.get("mime_type", "")
        if mime.startswith("image/"):
            return {"type": "image", "file_id": doc["file_id"], "mime": mime, "size": doc.get("file_size", 0)}
        if mime.startswith("video/"):
            return {"type": "video", "file_id": doc["file_id"], "mime": mime, "size": doc.get("file_size", 0)}
    return None


def media_summary(media: list[dict], link: str | None) -> str:
    imgs = sum(m["type"] == "image" for m in media)
    vids = sum(m["type"] == "video" for m in media)
    parts = []
    if vids:
        parts.append("1 vídeo" + (" (o LinkedIn não mistura vídeo com foto: só o vídeo vai)" if imgs or vids > 1 else ""))
    elif imgs:
        parts.append(f"{imgs} foto(s)" if imgs <= 20 else "20 fotos (máximo do LinkedIn)")
    if link:
        parts.append(f"link {link}" + ("" if media else " com card de prévia"))
    return ", ".join(parts)


class Bot:
    def __init__(self, cfg: cfgmod.Config, store: Store, tg: Telegram, generate=generate_post, li=None,
                 activity=github_activity.recent_activity, preview=link_preview.fetch_preview,
                 fetch_image=link_preview.fetch_image):
        self.cfg, self.store, self.tg = cfg, store, tg
        self._generate, self._activity = generate, activity
        self._preview, self._fetch_image = preview, fetch_image
        self.li = li or LinkedIn(cfg.linkedin_token, cfg.linkedin_person_id, cfg.linkedin_version)

    # ------------------------------------------------------------------ ciclo
    def tick(self, now: datetime | None = None) -> None:
        now = now or datetime.now(ZoneInfo(self.cfg.timezone))
        self.process_updates()
        self.maybe_generate_scheduled(now)
        self.warn_token_expiry(now.date())

    # ------------------------------------------------------------ telegram in
    def process_updates(self) -> None:
        updates = self.tg.get_updates(self.store.state["telegram_offset"])
        for upd in updates:
            self.store.state["telegram_offset"] = upd["update_id"] + 1
            try:
                if "callback_query" in upd:
                    self.handle_callback(upd["callback_query"])
                elif "message" in upd:
                    self.handle_message(upd["message"])
            except Exception as e:  # um update com erro não pode travar os outros
                traceback.print_exc()
                self.tg.send(f"Deu erro: {e}")
            self.store.save()

    def _authorized(self, chat_id) -> bool:
        return str(chat_id) == self.cfg.telegram_chat_id

    def handle_message(self, msg: dict) -> None:
        if not self._authorized(msg["chat"]["id"]):
            return
        text = (msg.get("text") or msg.get("caption") or "").strip()
        media = extract_media(msg)
        if not text and not media:
            return
        if media and media["size"] > TELEGRAM_MAX_BYTES:
            self.tg.send("Esse arquivo passa de 20 MB, e o Telegram não deixa bots baixarem arquivos desse "
                         "tamanho. Mande uma versão mais leve (dá para comprimir o vídeo) ou poste esse direto no LinkedIn.")
            return

        # Resposta a um rascunho: edita o texto ou adiciona mídia
        reply_to = msg.get("reply_to_message")
        if reply_to:
            draft = self.store.draft_by_message(reply_to["message_id"])
            if draft and draft["status"] == "pending":
                self.tg.clear_buttons(draft["tg_message_id"])
                if media:
                    draft["media"].append(media)
                if text:
                    draft["text"] = text
                    if not draft["link"]:
                        draft["link"] = link_preview.find_link(text)
                self.send_draft(draft, header="✏️ Rascunho atualizado. Confere e aprova:")
                return

        # Álbum: o Telegram manda cada foto numa mensagem separada com o mesmo media_group_id
        group = msg.get("media_group_id")
        if media and group:
            idea = self.store.idea_by_media_group(group)
            if idea:
                idea["media"].append(media)
                if text and not idea["text"]:
                    idea["text"], idea["category"] = self._parse_category(text)
                return

        cmd, _, rest = text.partition(" ")
        cmd = cmd.lower().split("@")[0]
        rest = rest.strip()
        if not media and cmd in ("/start", "/ajuda", "/help"):
            self.tg.send(HELP)
        elif not media and cmd == "/gerar":
            self.generate_and_send()
        elif not media and cmd == "/fila":
            pending = self.store.pending_ideas()
            if not pending:
                self.tg.send("Fila vazia. Me manda uma ideia!")
            else:
                self.tg.send("Ideias na fila:\n" + "\n".join(
                    f"{i['id']}. [{i['category']}] {i['text'][:70] or '(só mídia)'}"
                    + (f" 📎{len(i['media'])}" if i.get("media") else "") for i in pending))
        elif not media and cmd == "/apagar":
            idea = self.store.get_idea(int(rest)) if rest.isdigit() else None
            if idea and not idea["used"]:
                idea["used"] = True
                self.tg.send(f"Ideia {idea['id']} removida da fila.")
            else:
                self.tg.send("Não achei essa ideia. Use /fila para ver os números.")
        elif not media and cmd in CATEGORY_CMDS and not rest:
            self.tg.send(f"Escreve a ideia depois do comando, ex.: {cmd} terminei o capítulo 3")
        elif not media and cmd.startswith("/") and cmd not in CATEGORY_CMDS:
            self.tg.send("Comando desconhecido.\n\n" + HELP)
        else:
            idea_text, category = self._parse_category(text)
            idea = self.store.add_idea(idea_text, category, [media] if media else [], group)
            extra = ""
            if media:
                extra = " com foto" if media["type"] == "image" else " com vídeo"
            elif link_preview.find_link(idea_text):
                extra = " com link"
            self.tg.send(f"Anotado ({idea['category']}){extra}. {len(self.store.pending_ideas())} ideia(s) na fila.")

    @staticmethod
    def _parse_category(text: str) -> tuple[str, str]:
        cmd, _, rest = text.partition(" ")
        cmd = cmd.lower().split("@")[0]
        if cmd in CATEGORY_CMDS:
            return rest.strip(), CATEGORY_CMDS[cmd]
        return text, "geral"

    def handle_callback(self, cq: dict) -> None:
        if not self._authorized(cq["message"]["chat"]["id"]):
            return
        action, _, draft_id = cq.get("data", "").partition(":")
        draft = self.store.get_draft(draft_id)
        if not draft or draft["status"] != "pending":
            self.tg.answer_callback(cq["id"], "Esse rascunho já foi resolvido.")
            self.tg.clear_buttons(cq["message"]["message_id"])
            return
        self.tg.answer_callback(cq["id"])
        self.tg.clear_buttons(draft["tg_message_id"])

        if action == "ok":
            try:
                self.publish_draft(draft)
            except Exception:
                self.send_draft(draft, header="⚠️ Não consegui publicar (erro abaixo). O rascunho continua aqui:")
                raise
        elif action == "redo":
            draft["status"] = "discarded"
            idea = self.store.get_idea(draft["idea_id"]) if draft["idea_id"] else None
            self.generate_and_send(idea=idea, feedback="Mude a abertura e a estrutura.")
        elif action == "skip":
            draft["status"] = "discarded"
            idea = self.store.get_idea(draft["idea_id"]) if draft["idea_id"] else None
            if idea:
                idea["used"] = True
            self.tg.send("Descartado. A ideia saiu da fila.")

    # ----------------------------------------------------------- rascunhos
    def maybe_generate_scheduled(self, now: datetime) -> None:
        today = now.date().isoformat()
        if now.weekday() not in self.cfg.post_days or now.hour < self.cfg.generate_hour:
            return
        if self.store.state.get("last_scheduled_date") == today:
            return
        self.store.state["last_scheduled_date"] = today
        if self.store.pending_drafts():
            self.tg.send("Hoje é dia de post, mas ainda tem rascunho esperando sua aprovação aí em cima. 👆")
        else:
            self.generate_and_send()
        self.store.save()

    def generate_and_send(self, idea: dict | None = None, feedback: str = "") -> dict | None:
        idea = idea or self.store.pick_idea()
        activity = self._activity(self.cfg.github_username)
        if idea:
            idea_text, category, source = idea["text"], idea["category"], "ideia"
            if not idea_text:
                idea_text = "(Mandei só a mídia, sem texto. Escreva com base no que aparece nas imagens.)"
        elif activity:
            idea_text = "Escolha a coisa mais interessante da minha atividade recente no GitHub e escreva sobre ela."
            category, source = "projeto", "github"
        else:
            self.tg.send("Hoje é dia de post, mas a fila de ideias está vazia. "
                         "Me manda uma frase sobre o que você fez ou leu essa semana e depois use /gerar.")
            return None

        media = idea.get("media", []) if idea else []
        link = link_preview.find_link(idea["text"]) if idea else None
        images = [(self.tg.download(m["file_id"]), m["mime"]) for m in media if m["type"] == "image"][:5]
        note = media_summary(media, link)
        if media and link:
            note += ". Como o post já tem mídia, inclua o link no texto."

        profile = self.cfg.profile_path.read_text(encoding="utf-8") if self.cfg.profile_path.exists() else ""
        text = self._generate(self.cfg.gemini_api_key, profile, idea_text, category, activity, feedback,
                              media_note=note, images=images)
        draft = self.store.add_draft(text, idea, source, link=link)
        self.send_draft(draft)
        self.store.save()
        return draft

    def send_draft(self, draft: dict, header: str = "📝 Rascunho para o LinkedIn:") -> None:
        buttons = [[("✅ Publicar", f"ok:{draft['id']}"), ("🔄 Refazer", f"redo:{draft['id']}")],
                   [("🗑️ Descartar", f"skip:{draft['id']}")]]
        summary = media_summary(draft.get("media", []), draft.get("link"))
        attach = f"\n\n📎 Vai junto: {summary}" if summary else ""
        msg = self.tg.send(f"{header}\n\n{draft['text']}{attach}\n\n"
                           "(Para editar, responda esta mensagem com o texto novo ou com uma foto/vídeo.)", buttons)
        draft["tg_message_id"] = msg["message_id"]

    def build_content(self, draft: dict) -> dict | None:
        """Sobe a mídia para o LinkedIn e monta o bloco `content` do post."""
        media = draft.get("media", [])
        videos = [m for m in media if m["type"] == "video"]
        images = [m for m in media if m["type"] == "image"]
        if videos:
            urn = self.li.upload_video(self.tg.download(videos[0]["file_id"]))
            return video_content(urn)
        if images:
            urns = [self.li.upload_image(self.tg.download(m["file_id"])) for m in images[:20]]
            return image_content(urns)
        if draft.get("link"):
            p = self._preview(draft["link"])
            thumb = None
            if p.get("image"):
                data = self._fetch_image(p["image"])
                if data:
                    thumb = self.li.upload_image(data)
            return article_content(draft["link"], p.get("title") or draft["link"], p.get("description", ""), thumb)
        return None

    def publish_draft(self, draft: dict) -> None:
        if self.cfg.dry_run:
            urn = "dry-run"
            summary = media_summary(draft.get("media", []), draft.get("link"))
            self.tg.send("🧪 Modo teste (DRY_RUN): o post NÃO foi enviado ao LinkedIn."
                         + (f" Iria com: {summary}." if summary else ""))
        else:
            urn = self.li.publish(draft["text"], self.build_content(draft))
        draft["status"] = "published"
        idea = self.store.get_idea(draft["idea_id"]) if draft["idea_id"] else None
        if idea:
            idea["used"] = True
        self.store.posts.append({"draft_id": draft["id"], "urn": urn, "category": draft["category"],
                                 "text": draft["text"], "media": draft.get("media", []),
                                 "link": draft.get("link"), "published_at": now_iso()})
        if not self.cfg.dry_run:
            self.tg.send(f"✅ Publicado! {post_url(urn)}")
        self.store.save()

    # ---------------------------------------------------------------- token
    def warn_token_expiry(self, today: date) -> None:
        exp = self.cfg.linkedin_token_expires_at
        if not exp:
            return
        days_left = (date.fromisoformat(exp[:10]) - today).days
        if days_left <= 7 and self.store.state.get("last_expiry_warning") != today.isoformat():
            self.store.state["last_expiry_warning"] = today.isoformat()
            self.tg.send(f"⚠️ O acesso ao LinkedIn expira em {max(days_left, 0)} dia(s). "
                         "Rode `python -m app.auth_linkedin` no seu PC e atualize o secret no GitHub.")
            self.store.save()


def main() -> None:
    cfg = cfgmod.load()
    if "--chat-id" in sys.argv:
        # Ajuda a descobrir o TELEGRAM_CHAT_ID: mande "oi" para o bot e rode este comando.
        if not cfg.telegram_token:
            sys.exit("Preencha TELEGRAM_BOT_TOKEN no .env primeiro.")
        for upd in Telegram(cfg.telegram_token, "").get_updates(0):
            chat = upd.get("message", {}).get("chat")
            if chat:
                print(f"chat_id={chat['id']}  ({chat.get('first_name', '')} {chat.get('username', '')})")
        return
    missing = [n for n, v in (("TELEGRAM_BOT_TOKEN", cfg.telegram_token), ("TELEGRAM_CHAT_ID", cfg.telegram_chat_id))
               if not v]
    if missing:
        sys.exit(f"Faltam variáveis: {', '.join(missing)}. Veja o README.")
    store = Store(cfg.data_dir)
    bot = Bot(cfg, store, Telegram(cfg.telegram_token, cfg.telegram_chat_id))
    if "--loop" in sys.argv:
        print("Bot rodando. Ctrl+C para parar.")
        while True:
            bot.tick()
            time.sleep(5)
    else:
        bot.tick()
    store.save()


if __name__ == "__main__":
    main()
