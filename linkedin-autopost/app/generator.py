"""Gera o texto do post com o Google Gemini (plano gratuito do Google AI Studio)."""
import os

from google import genai
from google.genai import types

# Modelo do plano grátis. Dá para trocar pela variável GEMINI_MODEL se o Google mudar a lista.
DEFAULT_MODEL = "gemini-3.8-flash"

SYSTEM = """Você escreve posts de LinkedIn em português do Brasil, em primeira pessoa, pelo autor descrito no perfil abaixo.

Regras:
- Use SOMENTE fatos que estão na ideia, no contexto ou no perfil. Nunca invente números, resultados, empresas, prazos ou opiniões de terceiros. Se faltar detalhe, escreva de forma honesta e mais curta.
- Estrutura: 1 ou 2 linhas de abertura que prendam a atenção (sem clickbait), depois o conteúdo em parágrafos curtos, depois uma pergunta simples para puxar conversa.
- Entre 600 e 1300 caracteres. Linhas em branco entre parágrafos. No máximo 2 emojis, opcional.
- Termine com 3 a 5 hashtags relevantes na última linha, no formato #Palavra (sem espaço, sem acento quebrado).
- Tom: o do perfil. Nada de "guru", nada de frases motivacionais genéricas.
- Para livros: cite título e autor se estiverem na ideia, e foque no que o autor aprendeu e como aplica.
- Para projetos: o problema, o que construiu, a tecnologia e o que aprendeu. Se houver link na ideia, inclua.
- Se houver imagens anexadas, elas vão junto no post: use o que aparece nelas como contexto, sem descrever a foto de forma óbvia ("nesta imagem vemos...").
- Se houver um link, ele vai como card de prévia no post: não repita a URL no texto, apenas convide a abrir.
- Responda apenas com o texto final do post, sem comentários, sem aspas, sem markdown (nada de ** ou ##).

PERFIL DO AUTOR:
{profile}"""

CATEGORY_HINT = {
    "projeto": "um projeto que estou construindo",
    "aprendizado": "algo que aprendi recentemente",
    "livro": "um livro que estou lendo/estudando",
    "geral": "um assunto da minha rotina de estudo/trabalho",
}


def build_prompt(idea_text: str, category: str, extra_context: str = "", feedback: str = "",
                 media_note: str = "") -> str:
    parts = [f"Tipo de post: {CATEGORY_HINT.get(category, CATEGORY_HINT['geral'])}.",
             f"Ideia (minhas palavras, pode estar bagunçada):\n{idea_text}"]
    if extra_context:
        parts.append(f"Contexto extra (minha atividade recente no GitHub):\n{extra_context}")
    if media_note:
        parts.append(f"Anexos do post: {media_note}")
    if feedback:
        parts.append(f"Já recusei uma versão anterior. Escreva uma versão diferente. {feedback}")
    return "\n\n".join(parts)


def generate_post(api_key: str, profile: str, idea_text: str, category: str,
                  extra_context: str = "", feedback: str = "", media_note: str = "",
                  images: list[tuple[bytes, str]] | None = None) -> str:
    """images: lista de (bytes, mime) que o modelo vai ver para escrever sobre elas."""
    contents: list = []
    for data, mime in (images or [])[:5]:
        if mime in ("image/jpeg", "image/png", "image/webp") and len(data) <= 15_000_000:
            contents.append(types.Part.from_bytes(data=data, mime_type=mime))
    contents.append(build_prompt(idea_text, category, extra_context, feedback, media_note))

    client = genai.Client(api_key=api_key)
    resp = client.models.generate_content(
        model=os.environ.get("GEMINI_MODEL", "").strip() or DEFAULT_MODEL,
        contents=contents,
        config=types.GenerateContentConfig(system_instruction=SYSTEM.format(profile=profile)),
    )
    text = (resp.text or "").strip()
    if not text:
        raise RuntimeError("O Gemini não devolveu texto (pode ter bloqueado o conteúdo). Tente reescrever a ideia.")
    return text
