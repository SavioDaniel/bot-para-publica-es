# LinkedIn Autopost

Um bot que escreve seus posts de LinkedIn e só publica depois que você aprova pelo Telegram.
Os posts podem ser só texto, ter **fotos** (uma ou várias), **vídeo** ou **link com card de prévia**.

**Como funciona**

1. Você manda ideias soltas para o bot no Telegram, quando lembrar:
   `/livro Clean Code, cap. 3: funções pequenas` · `/projeto subi minha API de tarefas em FastAPI` · `/aprendizado entendi como funciona índice no Postgres`
   Para post com **foto**, mande a foto pelo Telegram com a ideia na legenda. Para várias fotos, mande um álbum.
   Para **vídeo**, é igual. Para **link**, coloque o link no texto da ideia.
2. Toda **segunda e quinta às 8h** (configurável), o bot pega uma ideia da fila, alternando os temas, e o Google Gemini escreve o post no seu tom (definido em `perfil.md`).
   Se a fila estiver vazia e você configurou `GITHUB_USERNAME`, ele escreve sobre seus commits recentes. Se não tiver nada, ele te pede uma ideia.
3. O rascunho chega no Telegram com os botões **✅ Publicar**, **🔄 Refazer** e **🗑️ Descartar**. Para editar, responda a mensagem do rascunho com o texto corrigido.
4. Quando você clica em Publicar, o post vai para o seu perfil pela API oficial do LinkedIn. **Nada é publicado sem o seu clique.**

Roda de graça no GitHub Actions a cada 30 minutos, das 7h às 23h30. Por isso, depois de clicar, o post pode levar até uns 30 minutos para sair (o GitHub às vezes atrasa um pouco mais). De madrugada ele fica parado e processa tudo às 7h. Se preferir resposta na hora, rode `python -m app.bot --loop` no seu PC. Use um dos dois modos, não os dois ao mesmo tempo.

## Fotos, vídeos e links

| Você manda | O post sai com |
|---|---|
| Só texto | texto |
| Foto + legenda | a foto. O Gemini também **vê a foto** para escrever melhor. |
| Álbum (2 a 20 fotos) | carrossel de fotos |
| Vídeo + legenda | o vídeo |
| Texto com link (sem foto/vídeo) | card de prévia do link, com título, descrição e imagem tirados da página |
| Foto/vídeo + link | a mídia, e o link vai no texto (o LinkedIn não deixa ter os dois juntos) |

Limites:
- **Arquivos de até 20 MB.** É um limite do Telegram para bots. Vídeo maior precisa ser comprimido antes de enviar.
- Vídeo em **MP4**, de 3 segundos a 30 minutos.
- Não dá para misturar vídeo e foto no mesmo post. Se tiver os dois, só o vídeo vai.
- Para adicionar foto ou vídeo a um rascunho, **responda a mensagem do rascunho** com a foto ou o vídeo.

Outros comandos: `/gerar` (gera um rascunho agora), `/fila` (mostra as ideias), `/apagar 3` (tira uma ideia da fila), `/ajuda`.

---

## Configuração (uns 20 minutos, uma vez só)

> ⚠️ Chaves e tokens ficam **só** no arquivo `.env` do seu PC e nos *Secrets* do GitHub. Nunca cole em chat, issue ou commit. O `.env` já está no `.gitignore`.

### 0. Preparar o projeto

```bash
git clone <seu repositório privado> && cd linkedin-autopost
python -m venv .venv && source .venv/bin/activate   # no Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
```

Edite o `perfil.md` com suas informações. A qualidade dos posts depende muito disso.

### 1. Google Gemini (gera os textos, grátis)

Entre em <https://aistudio.google.com/apikey> com sua conta Google, clique em **Create API key** e coloque a chave em `GEMINI_API_KEY` no `.env`.
Não precisa de cartão. **Não ative o faturamento (billing)** nesse projeto do Google: assim ele fica sempre no plano grátis e nunca cobra nada.
O plano grátis sobra para este uso, que é de 2 a 10 chamadas por semana.
Se o Google tirar o modelo padrão do plano grátis, troque pela variável `GEMINI_MODEL` (veja os modelos grátis em <https://ai.google.dev/gemini-api/docs/pricing>).

> No plano grátis, o Google pode usar o que você manda (ideias e fotos) para melhorar os produtos dele. Para posts que vão ser públicos no LinkedIn isso não costuma ser problema, mas não mande nada confidencial.

### 2. Bot do Telegram (onde você aprova)

1. No Telegram, fale com **@BotFather**, mande `/newbot` e escolha um nome. Ele te dá um token: coloque em `TELEGRAM_BOT_TOKEN`.
2. Abra o seu bot e mande "oi".
3. Rode `python -m app.bot --chat-id`. Ele mostra o seu `chat_id`: coloque em `TELEGRAM_CHAT_ID`.
   O bot só obedece a esse chat. Mensagens de outras pessoas são ignoradas.

### 3. App do LinkedIn (API oficial, gratuita)

1. Entre em <https://www.linkedin.com/developers/apps> e clique em **Create app**.
   O LinkedIn exige associar o app a uma página de empresa. Se você não tem uma, crie uma página simples (pode ser com o seu nome ou do seu portfólio).
2. Na aba **Products**, adicione **Share on LinkedIn** e **Sign In with LinkedIn using OpenID Connect**. Os dois são aprovados na hora.
3. Na aba **Auth**, em *Authorized redirect URLs*, adicione: `http://localhost:8765/callback`
4. Copie o **Client ID** e o **Client Secret** para `LINKEDIN_CLIENT_ID` e `LINKEDIN_CLIENT_SECRET` no `.env`.
5. Rode `python -m app.auth_linkedin`. O navegador abre, você autoriza, e o token é salvo sozinho no `.env`.

O token do LinkedIn vale **60 dias**. Uma semana antes de vencer, o bot te avisa no Telegram. Aí é só rodar o passo 5 de novo e atualizar os secrets.

### 4. Testar no seu PC

```bash
echo "DRY_RUN=true" >> .env       # modo teste: faz tudo, menos publicar
python -m app.bot --loop
```

No Telegram, mande `/projeto testando meu bot de LinkedIn` e depois `/gerar`. O rascunho deve chegar com os botões.
Quando estiver tudo certo, apague a linha `DRY_RUN=true` do `.env`.

### 5. Colocar no GitHub Actions (roda sozinho, sem o PC ligado)

1. Suba o projeto para um repositório **privado** no GitHub. Suas ideias e posts ficam salvos em `data/`.
2. Envie os secrets. Com o [GitHub CLI](https://cli.github.com/): `gh secret set -f .env`.
   Ou cadastre manualmente em *Settings → Secrets and variables → Actions → Secrets*:
   `GEMINI_API_KEY`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `LINKEDIN_ACCESS_TOKEN`, `LINKEDIN_PERSON_ID`, `LINKEDIN_TOKEN_EXPIRES_AT`.
3. Opcional, em *Variables*: `GEMINI_MODEL`, `GITHUB_USERNAME`, `POST_DAYS` (ex.: `mon,wed,fri`), `GENERATE_HOUR` (ex.: `8`), `DRY_RUN`.
4. Na aba **Actions**, habilite os workflows e rode o "LinkedIn bot" uma vez manualmente (*Run workflow*) para conferir.

---

## Quanto custa: R$ 0

| Peça | Plano grátis | Uso do bot |
|---|---|---|
| Google Gemini (AI Studio) | sem cartão, com limite diário de chamadas | poucas chamadas por semana |
| GitHub Actions (repo privado) | ~2.000 min/mês | ~1.050 min/mês (34 execuções/dia de menos de 1 min) |
| Telegram Bot API | grátis | — |
| LinkedIn API ("Share on LinkedIn") | grátis | — |

Para garantir que nunca cobre nada:
- **Não cadastre cartão no GitHub.** Sem cartão, se os minutos acabarem, o GitHub só pausa os workflows até o mês virar, sem cobrar. Na aba *Settings → Billing* dá para ver o consumo.
- **Não ative billing no Google AI Studio.** Sem billing, se passar do limite a chamada só falha naquele dia.
- Se quiser folga de minutos, rode o bot no seu PC com `python -m app.bot --loop` e desative o workflow. Outra opção é deixar o repositório **público**, porque aí o Actions é ilimitado. Mas suas ideias e rascunhos ficariam visíveis.

## Estrutura

```
app/bot.py             lógica: Telegram, agendamento, aprovação, publicação
app/generator.py       prompt e chamada ao Gemini (plano grátis)
app/linkedin.py        publicação via Posts API oficial
app/auth_linkedin.py   login OAuth do LinkedIn (rodar no seu PC)
app/github_activity.py lê seus commits públicos recentes
perfil.md              seu perfil e tom de voz
data/                  ideias, rascunhos e histórico de posts
tests/                 testes (pytest)
```

Rodar os testes: `pip install pytest && pytest -q`

## Problemas comuns

- **LinkedIn 401**: o token venceu. Rode `python -m app.auth_linkedin` e atualize os secrets.
- **LinkedIn 426 ou erro de versão**: a versão da API ficou velha. Ajuste `LINKEDIN_VERSION` (formato `AAAAMM`, ex.: `202611`).
- **O bot não responde no Telegram**: confira se o workflow está habilitado na aba Actions e se o `TELEGRAM_CHAT_ID` está certo.
