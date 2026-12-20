from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from app import config as cfgmod
from app.bot import Bot
from app.linkedin import to_commentary
from app.storage import Store

TZ = ZoneInfo("America/Sao_Paulo")
CHAT = "42"


class FakeTelegram:
    def __init__(self):
        self.sent, self.updates, self.next_id, self.uid = [], [], 100, 1000

    def get_updates(self, offset):
        ups = [u for u in self.updates if u["update_id"] >= offset]
        self.updates = []
        return ups

    def send(self, text, buttons=None):
        self.next_id += 1
        self.sent.append({"text": text, "buttons": buttons, "message_id": self.next_id})
        return {"message_id": self.next_id}

    def download(self, file_id):
        return f"bytes-of-{file_id}".encode()

    def clear_buttons(self, message_id):
        pass

    def answer_callback(self, cid, text=""):
        pass

    # helpers
    def user_says(self, text, reply_to=None, chat=CHAT, **extra):
        msg = {"chat": {"id": int(chat)}, "message_id": 1, **extra}
        if text is not None:
            msg["caption" if ("photo" in extra or "video" in extra) else "text"] = text
        if reply_to:
            msg["reply_to_message"] = {"message_id": reply_to}
        self.uid += 1
        self.updates.append({"update_id": self.uid, "message": msg})

    def user_clicks(self, data, message_id):
        self.uid += 1
        self.updates.append({"update_id": self.uid, "callback_query": {
            "id": "cb", "data": data, "message": {"chat": {"id": int(CHAT)}, "message_id": message_id}}})


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("TELEGRAM_CHAT_ID", CHAT)
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("DRY_RUN", "false")
    monkeypatch.setenv("LINKEDIN_TOKEN_EXPIRES_AT", "")
    cfg = cfgmod.load()
    store = Store(tmp_path)
    tg = FakeTelegram()
    calls = {"gen": [], "pub": []}

    def gen(key, profile, idea, cat, activity, feedback, media_note="", images=None):
        calls["gen"].append((idea, cat, feedback))
        calls["gen_media"] = (media_note, images)
        return f"Post sobre: {idea} #Python"

    bot = Bot(cfg, store, tg, generate=gen, li=FakeLinkedIn(calls), activity=lambda u: "",
              preview=lambda url: {"url": url, "title": "Meu repo", "description": "desc",
                                   "image": "https://x/og.png"},
              fetch_image=lambda url: b"og-image")
    return bot, tg, store, calls


class FakeLinkedIn:
    def __init__(self, calls):
        self.calls = calls
        calls["content"], calls["uploads"] = [], []

    def upload_image(self, data):
        self.calls["uploads"].append(("image", data))
        return f"urn:li:image:{len(self.calls['uploads'])}"

    def upload_video(self, data):
        self.calls["uploads"].append(("video", data))
        return "urn:li:video:1"

    def publish(self, text, content=None):
        self.calls["pub"].append(text)
        self.calls["content"].append(content)
        return "urn:li:share:123"


MONDAY_9 = datetime(2026, 12, 21, 9, 0, tzinfo=TZ)
TUESDAY_9 = datetime(2026, 12, 22, 9, 0, tzinfo=TZ)


def test_ideas_are_saved_with_category(env):
    bot, tg, store, _ = env
    tg.user_says("/livro Clean Code, capítulo 3 sobre funções")
    tg.user_says("subi meu projeto de API no GitHub")
    bot.tick(TUESDAY_9)
    assert [(i["category"], i["text"]) for i in store.ideas] == [
        ("livro", "Clean Code, capítulo 3 sobre funções"), ("geral", "subi meu projeto de API no GitHub")]


def test_strangers_are_ignored(env):
    bot, tg, store, _ = env
    tg.user_says("me publica isso", chat="999")
    bot.tick(TUESDAY_9)
    assert store.ideas == [] and tg.sent == []


def test_no_draft_on_non_post_day(env):
    bot, tg, store, calls = env
    store.add_idea("ideia", "projeto")
    bot.tick(TUESDAY_9)
    assert calls["gen"] == []


def test_full_flow_generate_approve_publish(env):
    bot, tg, store, calls = env
    store.add_idea("terminei o bot do LinkedIn", "projeto")
    bot.tick(MONDAY_9)
    draft_msg = tg.sent[-1]
    assert "Post sobre: terminei o bot do LinkedIn" in draft_msg["text"]
    assert calls["pub"] == []  # nada publicado sem aprovação

    bot.tick(MONDAY_9)  # mesma data: não gera de novo
    assert len(calls["gen"]) == 1

    draft = store.pending_drafts()[0]
    tg.user_clicks(f"ok:{draft['id']}", draft_msg["message_id"])
    bot.tick(MONDAY_9)
    assert calls["pub"] == ["Post sobre: terminei o bot do LinkedIn #Python"]
    assert store.pending_ideas() == []
    assert store.posts[0]["urn"] == "urn:li:share:123"
    assert "Publicado" in tg.sent[-1]["text"]

    tg.user_clicks(f"ok:{draft['id']}", draft_msg["message_id"])  # clique duplo não publica 2x
    bot.tick(MONDAY_9)
    assert len(calls["pub"]) == 1


def test_edit_by_reply_then_publish(env):
    bot, tg, store, calls = env
    store.add_idea("ideia", "projeto")
    bot.tick(MONDAY_9)
    draft = store.pending_drafts()[0]
    tg.user_says("Meu texto corrigido", reply_to=draft["tg_message_id"])
    bot.tick(MONDAY_9)
    assert draft["text"] == "Meu texto corrigido"
    tg.user_clicks(f"ok:{draft['id']}", draft["tg_message_id"])
    bot.tick(MONDAY_9)
    assert calls["pub"] == ["Meu texto corrigido"]


def test_redo_and_discard(env):
    bot, tg, store, calls = env
    store.add_idea("ideia A", "livro")
    bot.tick(MONDAY_9)
    d1 = store.pending_drafts()[0]
    tg.user_clicks(f"redo:{d1['id']}", d1["tg_message_id"])
    bot.tick(MONDAY_9)
    assert calls["gen"][-1][2]  # mandou feedback para reescrever
    d2 = store.pending_drafts()[0]
    assert d2["id"] != d1["id"]
    tg.user_clicks(f"skip:{d2['id']}", d2["tg_message_id"])
    bot.tick(MONDAY_9)
    assert store.pending_drafts() == [] and store.pending_ideas() == [] and calls["pub"] == []


def test_empty_queue_asks_for_idea(env):
    bot, tg, store, calls = env
    bot.tick(MONDAY_9)
    assert calls["gen"] == [] and "fila de ideias está vazia" in tg.sent[-1]["text"]


def test_pending_draft_blocks_new_one(env):
    bot, tg, store, calls = env
    store.add_idea("a", "projeto")
    store.add_idea("b", "livro")
    bot.tick(MONDAY_9)
    bot.tick(datetime(2026, 12, 24, 9, 0, tzinfo=TZ))  # quinta
    assert len(calls["gen"]) == 1 and "esperando sua aprovação" in tg.sent[-1]["text"]


def test_rotation_prefers_other_category(env):
    _, _, store, _ = env
    store.add_idea("p1", "projeto")
    store.add_idea("p2", "projeto")
    store.add_idea("l1", "livro")
    store.posts.append({"category": "projeto"})
    assert store.pick_idea()["text"] == "l1"


def test_dry_run_does_not_publish(env, monkeypatch):
    bot, tg, store, calls = env
    bot.cfg.dry_run = True
    store.add_idea("x", "projeto")
    bot.tick(MONDAY_9)
    d = store.pending_drafts()[0]
    tg.user_clicks(f"ok:{d['id']}", d["tg_message_id"])
    bot.tick(MONDAY_9)
    assert calls["pub"] == [] and d["status"] == "published"


def test_commentary_escaping_and_hashtags():
    out = to_commentary("Usei (FastAPI) + [SQL] e_tal. #Python #APIs")
    assert out == "Usei \\(FastAPI\\) + \\[SQL\\] e\\_tal. {hashtag|\\#|Python} {hashtag|\\#|APIs}"


def test_token_expiry_warning_once_per_day(env):
    bot, tg, store, _ = env
    bot.cfg.linkedin_token_expires_at = "2026-12-25"
    bot.tick(TUESDAY_9)
    bot.tick(TUESDAY_9)
    assert sum("expira" in m["text"] for m in tg.sent) == 1


def photo(fid, size=1000):
    return [{"file_id": fid + "_small", "file_size": 10}, {"file_id": fid, "file_size": size}]


def approve_first(bot, tg, store):
    d = store.pending_drafts()[0]
    tg.user_clicks(f"ok:{d['id']}", d["tg_message_id"])
    bot.tick(MONDAY_9)
    return d


def test_photo_with_caption_becomes_image_post(env):
    bot, tg, store, calls = env
    tg.user_says("/projeto meu dashboard novo", photo=photo("f1"))
    bot.tick(MONDAY_9)
    assert store.ideas[0]["category"] == "projeto" and store.ideas[0]["media"][0]["file_id"] == "f1"
    note, images = calls["gen_media"]
    assert images == [(b"bytes-of-f1", "image/jpeg")] and "1 foto" in note  # o Gemini vê a foto
    assert "Vai junto: 1 foto" in tg.sent[-1]["text"]
    approve_first(bot, tg, store)
    assert calls["uploads"] == [("image", b"bytes-of-f1")]
    assert calls["content"][0] == {"media": {"id": "urn:li:image:1", "altText": ""}}


def test_album_becomes_multi_image(env):
    bot, tg, store, calls = env
    tg.user_says("fotos do hackathon", photo=photo("a"), media_group_id="g1")
    tg.user_says(None, photo=photo("b"), media_group_id="g1")
    tg.user_says(None, photo=photo("c"), media_group_id="g1")
    bot.tick(TUESDAY_9)
    assert len(store.ideas) == 1 and [m["file_id"] for m in store.ideas[0]["media"]] == ["a", "b", "c"]
    bot.tick(MONDAY_9)
    approve_first(bot, tg, store)
    assert list(calls["content"][0]) == ["multiImage"]
    assert len(calls["content"][0]["multiImage"]["images"]) == 3


def test_link_only_becomes_article_card(env):
    bot, tg, store, calls = env
    tg.user_says("/projeto publiquei meu bot: https://github.com/savio/bot.")
    bot.tick(MONDAY_9)
    assert store.pending_drafts()[0]["link"] == "https://github.com/savio/bot"
    approve_first(bot, tg, store)
    assert calls["content"][0] == {"article": {"source": "https://github.com/savio/bot", "title": "Meu repo",
                                               "description": "desc", "thumbnail": "urn:li:image:1"}}


def test_video_post_and_video_wins_over_photos(env):
    bot, tg, store, calls = env
    tg.user_says("demo do app", video={"file_id": "v1", "file_size": 5_000_000, "mime_type": "video/mp4"})
    bot.tick(MONDAY_9)
    d = store.pending_drafts()[0]
    tg.user_says(None, reply_to=d["tg_message_id"], photo=photo("p9"))  # adiciona foto pelo reply
    bot.tick(MONDAY_9)
    assert len(d["media"]) == 2 and "só o vídeo vai" in tg.sent[-1]["text"]
    approve_first(bot, tg, store)
    assert calls["uploads"] == [("video", b"bytes-of-v1")]
    assert calls["content"][0] == {"media": {"id": "urn:li:video:1", "title": ""}}


def test_big_video_is_rejected(env):
    bot, tg, store, _ = env
    tg.user_says("video grande", video={"file_id": "v", "file_size": 50_000_000})
    bot.tick(TUESDAY_9)
    assert store.ideas == [] and "20 MB" in tg.sent[-1]["text"]


def test_publish_error_keeps_draft(env):
    bot, tg, store, calls = env
    store.add_idea("x", "projeto")
    bot.tick(MONDAY_9)

    def boom(text, content=None):
        raise RuntimeError("LinkedIn respondeu 401")
    bot.li.publish = boom
    d = approve_first(bot, tg, store)
    assert d["status"] == "pending"
    assert any("Não consegui publicar" in m["text"] for m in tg.sent)
    assert "401" in tg.sent[-1]["text"]
