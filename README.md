# PRUMO — site, painel, API e ponte de WhatsApp

Sistema de inteligência em fontes abertas: site institucional, área do cliente,
consulta de perfil público no Instagram pela API oficial e monitoramento de
presença no WhatsApp via ponte Baileys. Login por código de acesso ou GitHub.

---

## O que está aqui

```
prumo/
├── index.html              site institucional
├── precos.html             planos e comparativo
├── politica.html           privacidade (LGPD) + termos
├── login.html              entrada: código do cliente ou GitHub
├── painel.html             área operacional
├── assets/
│   ├── css/site.css        sistema visual do site
│   ├── css/painel.css      sistema visual do painel
│   └── js/
│       ├── config.js       ← único arquivo que você precisa editar
│       ├── auth.js         sessão, hash, OAuth
│       ├── ig.js           cliente do Instagram
│       ├── wa.js           leitura de presença
│       ├── login.js        tela de entrada
│       ├── painel.js       controlador do painel
│       └── site.js         revelação no scroll
├── server/
│   ├── main.py             FastAPI: auth, alvos, eventos, laudos, IG, Telegram
│   ├── db.py               SQLite + hash de evento
│   ├── ig.py               Graph API · Business Discovery
│   ├── report.py           gerador do laudo HTML
│   ├── requirements.txt
│   └── .env.example
├── bridge/
│   ├── wa_presence.js      Baileys: presença, foto, perfil público
│   ├── package.json
│   └── .env.example
├── worker/
│   └── oauth.js            Cloudflare Worker do login GitHub
└── .github/workflows/pages.yml
```

---

## 1. Rodar só o site (30 segundos)

```bash
cd prumo
python -m http.server 5500
```

Abra `http://127.0.0.1:5500`.

- Código de acesso: `PRUMO-7K2M-9QX4` (conferido no navegador por SHA-256, em `assets/js/config.js`).
  Troque antes de abrir para cliente: gere o hash com
  `node -e "console.log(require('crypto').createHash('sha256').update('SEU-CODIGO').digest('hex'))"`
  e atualize `codigoHash` e `PRUMO_CODIGO` no `.env`.
- Painel com dados de exemplo, sem servidor: `http://127.0.0.1:5500/painel.html?demo=1`.
- Nesse modo o Instagram não responde — a consulta precisa do servidor.

---

## 2. Rodar com a API (modo real)

```bash
cd server
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
uvicorn main:app --reload --port 8787
```

Abra `http://127.0.0.1:8787` — o uvicorn serve o site e a API na mesma origem,
então não há CORS para resolver.

- Docs da API: `http://127.0.0.1:8787/api/docs`
- Saúde: `GET /api/health`
- Banco: `server/data/prumo.db` (SQLite, criado no primeiro boot)
- Laudos: `server/data/laudos/*.html` (abra e imprima em PDF pelo navegador)

O que já funciona sem nenhum token externo: login, watchlist, eventos, laudos,
Telegram (depois de configurar) e todo o site.

---

## 3. Instagram de verdade (API oficial)

Business Discovery é o único caminho legítimo para ler perfil público de
terceiro. O token fica no servidor.

**Passo a passo**

1. Transforme a conta que vai consultar em **profissional** (Empresa ou Criador),
   nas configurações do Instagram.
2. Vincule essa conta a uma **Página do Facebook**.
3. Em <https://developers.facebook.com>, crie um app do tipo **Empresa**.
4. Adicione o produto **Instagram Graph API**.
5. No **Graph API Explorer**, gere um token com os escopos:
   `instagram_basic`, `pages_show_list`, `pages_read_engagement`, `business_management`.
6. Descubra o ID da conta profissional:

   ```
   GET /me/accounts
   GET /{page-id}?fields=instagram_business_account
   ```

7. Troque o token curto por um de **60 dias**:

   ```
   GET /oauth/access_token
     ?grant_type=fb_exchange_token
     &client_id=SEU_APP_ID
     &client_secret=SEU_APP_SECRET
     &fb_exchange_token=TOKEN_CURTO
   ```

8. Preencha no `server/.env`:

   ```
   IG_ACCESS_TOKEN=IGAA...
   IG_BUSINESS_ID=1784140...
   ```

9. Reinicie o uvicorn. Teste: painel → alvo tipo Instagram → `ler perfil`.

**Limites reais:** conta privada não retorna dado; a API tem cota por hora;
o token expira em 60 dias e precisa ser renovado. Nada disso é contornável —
é o desenho da Meta.

### Caminho B — sem conta profissional (instaloader)

É o caminho que já está ativo por padrão. Lê perfil público sem token e sem
app da Meta:

```
pip install instaloader
```

Para subir o limite e abrir story, seguidor e feed completo, cole o cookie de
um navegador logado no Instagram:

```
IG_SESSIONID=<valor do cookie sessionid em instagram.com>
```

Sem sessão, o Instagram limita consultas anônimas e pode pedir login em alguns
perfis. Nesse caso o painel devolve a mensagem exata — não dado inventado.

---

## 4. WhatsApp: a ponte

Um número **burner** pareado observa vários alvos. A ponte não lê mensagem —
só presença, foto pública e existência do número.

```bash
cd bridge
npm install
copy .env.example .env
npm start
```

O QR aparece no terminal. No celular do número burner:
**WhatsApp → Aparelhos conectados → Conectar aparelho**.

Variáveis:

| Variável | Para quê |
|---|---|
| `PRUMO_API` | endereço da API (`http://127.0.0.1:8787`) |
| `PONTE_SEGREDO` | igual ao `PONTE_SEGREDO` do `server/.env` |
| `INTERVALO_ALVOS` | ms entre releituras da watchlist (padrão 60000) |

**Como funciona:** a cada leitura, a ponte pega os alvos `whatsapp`, confirma
`onWhatsApp`, chama `presenceSubscribe` e escuta `presence.update`. Mudança de
estado vira evento com hash. Foto pública é enviada uma vez.

**Limite honesto:** se o alvo esconde "visto por último" para todos, não há
presença — o painel mostra *sem sinal*. Se o número for banido pela automação,
troque o burner. Use um número dedicado, nunca o pessoal.

---

## 5. Telegram

1. Fale com **@BotFather**, `/newbot`, guarde o token.
2. Mande uma mensagem para o seu bot.
3. Pegue o `chat_id`:

   ```
   GET https://api.telegram.org/bot<TOKEN>/getUpdates
   ```

4. No `server/.env`:

   ```
   TELEGRAM_BOT_TOKEN=123:ABC
   TELEGRAM_CHAT_ID=987654321
   ```

5. Painel → Configuração → **Testar Telegram**.

Se `TELEGRAM_CHAT_ID` estiver vazio, a API descobre o chat sozinha na primeira
mensagem enviada ao bot (`/start`). Basta abrir o bot, mandar `/start` e testar.

Todo evento recebido pela API dispara alerta no canal configurado.

---

## 6. GitHub Pages

O repositório já traz o workflow. Depois do `git push` na `main`:

1. **Settings → Pages → Source: GitHub Actions**.
2. O site publica em `https://seuusuario.github.io/seurepo/`.

No Pages o login funciona no modo local (hash do código). Para o painel falar
com a API, abra **Configuração** no painel e cole a URL pública da API — ela
fica em `localStorage`, sem precisar rebuildar.

Para o site apontar direto para a API, edite `assets/js/config.js`:

```js
api: 'https://api.seudominio.com'
```

---

## 7. Login com GitHub (worker)

```bash
cd worker
npm i -g wrangler
wrangler login
wrangler secret put GITHUB_CLIENT_ID
wrangler secret put GITHUB_CLIENT_SECRET
wrangler secret put ORIGEM_PERMITIDA   # https://seuusuario.github.io
wrangler deploy
```

No GitHub: **Settings → Developer settings → OAuth Apps → New OAuth App**.
Callback: `https://SEU-WORKER.workers.dev/auth/github/callback`.

Depois, em `assets/js/config.js`:

```js
auth: {
  modo: 'github',
  githubWorker: 'https://SEU-WORKER.workers.dev'
}
```

O worker devolve o token no fragmento (`#gh_token=…`), o painel guarda em
`sessionStorage` e valida em `/auth/me` chamando a API do GitHub.

---

## 8. Pivô, imagem e vigia

Três módulos que rodam sem token externo.

**Pivô** — `POST /api/pivo` com `{"tipo":"username|email|telefone","valor":"..."}`.
Lê 20 fontes públicas em paralelo e devolve `presente: true/false/null`, confiança
e link. Telefone usa `phonenumbers` (formato, operadora, região, tipo de linha).
E-mail consulta Gravatar e deriva usernames do endereço.

**Imagem** — `POST /api/imagem` (multipart: `arquivo` ou `url`). Devolve EXIF,
GPS com link de mapa, SHA-256 e quatro motores de busca reversa.

**Vigia** — thread que relê cada alvo `instagram` a cada `VIGIA_MINUTOS`
(padrão 15, mínimo 10) e grava `perfil_inicial`, `perfil_mudanca` e `novo_post`.
Estado em `server/data/vigia.json`.

Variáveis novas no `.env`: `LIMITE_ALVOS` (padrão 5), `VIGIA_MINUTOS`, `IG_SESSIONID`.
O limite de alvos é aplicado na API — o sexto cadastro devolve 409.

---

## 9. Personalizar

| O que | Onde |
|---|---|
| Marca e cores | `assets/css/site.css` — bloco `:root` |
| Nome, código de acesso, API | `assets/js/config.js` |
| Textos do site | `index.html`, `precos.html`, `politica.html` |
| Números do hero (casos, prazo) | `index.html`, seção `.hero__meta` |
| Fotos | tags `<img>` — troque a URL do Unsplash pela sua foto |
| Razão social, CNPJ, endereço, e-mail | rodapé e `politica.html` |
| Segredos | `server/.env` e `bridge/.env` |

Fotos atuais são do Unsplash (uso livre). Para trocar por fotos suas, mantenha
o mesmo enquadramento: hero e login em 1600–1900px de largura, método em 1200px.

**Antes de publicar:** troque CNPJ, endereço, e-mail e os números de
credibilidade do hero. Os placeholders estão marcados em maiúsculas ou entre
colchetes.

---

## 10. Segurança

- `PRUMO_SEGREDO`, `PONTE_SEGREDO` e o código do cliente são segredos de
  produção. Gere com `node -e "console.log(require('crypto').randomBytes(24).toString('hex'))"`.
- `.env` e `server/data/` estão no `.gitignore`. Não comite.
- Tokens são HMAC-assinados, com validade de `PRUMO_TOKEN_HORAS` (12h padrão).
- Ponha a API atrás de HTTPS (Caddy ou Nginx + Let's Encrypt) e limite taxa por IP.
- O laudo tem hash por evento. Faça backup do SQLite, não só do PDF: o hash só
  prova algo se o evento original existir.
- O modo local do login é um portão de interface, não autenticação forte. Para
  produção com múltiplos clientes, use o modo `github` ou troque por OAuth
  completo com banco de sessões.

---

## 11. Limites do produto (declarados no site)

- WhatsApp: presença só quando a privacidade do alvo permite.
- Instagram: só o que a Business Discovery devolve; conta privada não abre.
- Imagem: EXIF só existe se o arquivo preservar metadados.
- Laudo é documento de parte; não substitui perícia oficial.

O sistema não intercepta comunicação, não acessa conta de terceiro e não instala
nada em aparelho alheio. Isso não é limitação de código — é o desenho do
WhatsApp e do Instagram.
