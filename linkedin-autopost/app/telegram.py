"""Cliente mínimo da API de bots do Telegram."""
import requests

API = "https://api.telegram.org/bot{token}/{method}"


class Telegram:
    def __init__(self, token: str, chat_id: str):
        self.token = token
        self.chat_id = str(chat_id)

    def _call(self, method: str, **payload):
        r = requests.post(API.format(token=self.token, method=method), json=payload, timeout=30)
        data = r.json()
        if not data.get("ok"):
            raise RuntimeError(f"Telegram {method} falhou: {data.get('description')}")
        return data["result"]

    def get_updates(self, offset: int) -> list[dict]:
        return self._call("getUpdates", offset=offset, timeout=0, allowed_updates=["message", "callback_query"])

    def send(self, text: str, buttons: list[list[tuple[str, str]]] | None = None) -> dict:
        payload = {"chat_id": self.chat_id, "text": text, "disable_web_page_preview": True}
        if buttons:
            payload["reply_markup"] = {
                "inline_keyboard": [[{"text": t, "callback_data": d} for t, d in row] for row in buttons]
            }
        return self._call("sendMessage", **payload)

    def download(self, file_id: str) -> bytes:
        """Baixa um arquivo enviado ao bot. Limite da API do Telegram para bots: 20 MB."""
        info = self._call("getFile", file_id=file_id)
        r = requests.get(f"https://api.telegram.org/file/bot{self.token}/{info['file_path']}", timeout=120)
        r.raise_for_status()
        return r.content

    def clear_buttons(self, message_id: int) -> None:
        try:
            self._call("editMessageReplyMarkup", chat_id=self.chat_id, message_id=message_id,
                       reply_markup={"inline_keyboard": []})
        except RuntimeError:
            pass  # mensagem antiga ou já sem botões

    def answer_callback(self, callback_id: str, text: str = "") -> None:
        try:
            self._call("answerCallbackQuery", callback_query_id=callback_id, text=text)
        except RuntimeError:
            pass  # callbacks expiram depois de alguns minutos; não é erro grave
