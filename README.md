# Bot de posts para LinkedIn com IA

Mando uma ideia pelo Telegram, a IA escreve o rascunho e o post só vai para o LinkedIn depois que eu aprovo.

**Python · Google Gemini · Telegram · API do LinkedIn · GitHub Actions**

**[Veja um post publicado pelo bot](https://www.linkedin.com/feed/update/urn:li:share:7540958905212747776)**

<!-- GIF de demonstração aqui -->

## Por que fiz

Eu queria postar com mais frequência no LinkedIn, mas perdia o ânimo na hora de escrever. O bot cuida do rascunho, e a decisão final continua sendo minha.

## Como funciona

```mermaid
flowchart LR
    A[Ideia no Telegram] --> B[Gemini escreve o rascunho]
    B --> C{Eu reviso}
    C -->|Publicar| D[LinkedIn]
    C -->|Refazer| B
    C -->|Descartar| E[Fim]
```

1. Envio uma ideia em texto, foto, vídeo ou link.
2. Nos dias agendados, ou quando mando `/gerar`, o Gemini escreve o post no tom definido em `perfil.md`.
3. O rascunho chega no Telegram com botões para publicar, refazer ou descartar. Também posso editar o texto.
4. Depois da aprovação, o bot publica pela API oficial do LinkedIn.

## Funcionalidades

- Posts com texto, foto, carrossel de fotos, vídeo ou link com prévia
- Leitura das fotos pela IA para escrever um texto melhor
- Fila de ideias, alternando entre os temas
- Sugestão de posts a partir dos commits recentes no GitHub
- Aviso antes de o token do LinkedIn vencer
- Modo de teste, que faz tudo menos publicar

## Tecnologias

| Tecnologia | Uso |
|---|---|
| Python | Lógica do bot |
| Google Gemini | Geração dos textos e leitura das fotos |
| API do Telegram | Envio de ideias e aprovação |
| API do LinkedIn | Login OAuth e publicação |
| GitHub Actions | Execução agendada, sem servidor |
| pytest | Testes automatizados |

## Comandos

| Comando | O que faz |
|---|---|
| `/projeto`, `/aprendizado`, `/livro` + texto | Guarda uma ideia por tema |
| `/gerar` | Cria um rascunho agora |
| `/fila` | Mostra as ideias guardadas |
| `/apagar 3` | Remove a ideia 3 |
| `/ajuda` | Lista os comandos |

## Como rodar

```bash
git clone https://github.com/SavioDaniel/bot-para-publica-es.git
cd bot-para-publica-es/linkedin-autopost
python -m venv .venv
source .venv/bin/activate   # no Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
```

Preencha o `.env` com as suas chaves e inicie:

```bash
python -m app.bot --loop
```

O passo a passo para criar cada chave está no [guia de instalação](linkedin-autopost/README.md).

Para rodar os testes:

```bash
pip install pytest
pytest -q
```

## O que aprendi

- Integrar três APIs diferentes em um mesmo fluxo
- Autenticar com OAuth e manter as chaves fora do código
- Automatizar tarefas com GitHub Actions
- Usar IA com revisão humana antes de publicar

## Autor

**Sávio Daniel**, formado em Engenharia de Computação, com foco em análise e ciência de dados.

[GitHub](https://github.com/SavioDaniel)
