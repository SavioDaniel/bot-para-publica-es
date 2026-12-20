"""Faz o login no LinkedIn (OAuth) e salva o token no arquivo .env. Rode no SEU computador:

    python -m app.auth_linkedin

Antes, preencha LINKEDIN_CLIENT_ID e LINKEDIN_CLIENT_SECRET no .env e cadastre
http://localhost:8765/callback como "Authorized redirect URL" no app do LinkedIn.
O token não é mostrado na tela: vai direto para o .env.
"""
import secrets
import sys
import urllib.parse
import webbrowser
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer

import requests
from dotenv import set_key

from .config import ROOT, _get

REDIRECT_URI = "http://localhost:8765/callback"
SCOPES = "openid profile w_member_social"
ENV_PATH = ROOT / ".env"


def main() -> None:
    client_id, client_secret = _get("LINKEDIN_CLIENT_ID"), _get("LINKEDIN_CLIENT_SECRET")
    if not client_id or not client_secret:
        sys.exit("Preencha LINKEDIN_CLIENT_ID e LINKEDIN_CLIENT_SECRET no arquivo .env (veja o README).")

    state = secrets.token_urlsafe(16)
    url = "https://www.linkedin.com/oauth/v2/authorization?" + urllib.parse.urlencode({
        "response_type": "code", "client_id": client_id, "redirect_uri": REDIRECT_URI,
        "state": state, "scope": SCOPES,
    })
    result: dict = {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            result.update({k: v[0] for k, v in qs.items()})
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write("<h2>Pronto! Pode fechar esta aba e voltar ao terminal.</h2>".encode())

        def log_message(self, *args):
            pass

    print("Abrindo o navegador para você autorizar o app no LinkedIn...")
    print(f"Se não abrir, copie este link:\n{url}\n")
    webbrowser.open(url)
    server = HTTPServer(("localhost", 8765), Handler)
    while "code" not in result and "error" not in result:
        server.handle_request()

    if "error" in result:
        sys.exit(f"LinkedIn recusou: {result.get('error_description', result['error'])}")
    if result.get("state") != state:
        sys.exit("State inválido. Tente de novo.")

    tok = requests.post("https://www.linkedin.com/oauth/v2/accessToken", data={
        "grant_type": "authorization_code", "code": result["code"], "redirect_uri": REDIRECT_URI,
        "client_id": client_id, "client_secret": client_secret,
    }, timeout=30)
    tok.raise_for_status()
    data = tok.json()
    access_token = data["access_token"]
    expires_at = (datetime.now(timezone.utc) + timedelta(seconds=int(data.get("expires_in", 5184000)))).date()

    me = requests.get("https://api.linkedin.com/v2/userinfo",
                      headers={"Authorization": f"Bearer {access_token}"}, timeout=30)
    me.raise_for_status()
    person_id = me.json()["sub"]

    ENV_PATH.touch(exist_ok=True)
    set_key(str(ENV_PATH), "LINKEDIN_ACCESS_TOKEN", access_token)
    set_key(str(ENV_PATH), "LINKEDIN_PERSON_ID", person_id)
    set_key(str(ENV_PATH), "LINKEDIN_TOKEN_EXPIRES_AT", expires_at.isoformat())

    print(f"OK! Logado como {me.json().get('name', person_id)}. Token salvo no .env (válido até {expires_at}).")
    print("\nSe você usa o GitHub Actions, atualize os secrets (com o GitHub CLI instalado):")
    print("  gh secret set -f .env")
    print("Isso envia todas as variáveis do .env como secrets do repositório.")


if __name__ == "__main__":
    main()
