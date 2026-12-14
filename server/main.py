"""PRUMO — API do painel.

Roda o site estático, a autenticação, a consulta ao Instagram e a
recepção de eventos da ponte de WhatsApp.

    cd server
    pip install -r requirements.txt
    uvicorn main:app --reload --port 8787

O site fica em http://127.0.0.1:8787
"""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import db
import ig
import imagem
import pivot
import report
import watcher

BASE = Path(__file__).resolve().parent
RAIZ = BASE.parent
LAUDOS = BASE / "data" / "laudos"
LAUDOS.mkdir(parents=True, exist_ok=True)

try:
    from dotenv import load_dotenv

    load_dotenv(BASE / ".env")
except ImportError:
    pass

VERSAO = "1.0.0"
SEGREDO = os.getenv("PRUMO_SEGREDO", "troque-este-segredo-no-.env")
CODIGO = os.getenv("PRUMO_CODIGO", "prumo2026")
PONTE_SEGREDO = os.getenv("PONTE_SEGREDO", "ponte-local")
TOKEN_HORAS = int(os.getenv("PRUMO_TOKEN_HORAS", "12"))
ORIGENS = [o.strip() for o in os.getenv("PRUMO_ORIGENS", "").split(",") if o.strip()]

PAGINAS = ("index", "login", "painel", "precos", "politica")

ULTIMO_PING = 0.0
LIMITE_ALVOS = int(os.getenv("LIMITE_ALVOS", "5"))
VIGIA_MINUTOS = int(os.getenv("VIGIA_MINUTOS", "15"))
VIGIA: watcher.Vigia | None = None


# ---------------------------------------------------------------- auth

def _assinar(corpo: str) -> str:
    return hmac.new(SEGREDO.encode(), corpo.encode(), hashlib.sha256).hexdigest()


def criar_token(papel: str = "cliente") -> tuple[str, int]:
    expira = int(time.time()) + TOKEN_HORAS * 3600
    corpo = f"{papel}.{expira}"
    return f"{corpo}.{_assinar(corpo)}", expira


def verificar_token(token: str) -> str | None:
    partes = token.split(".")
    if len(partes) != 3:
        return None
    papel, expira, assinatura = partes
    corpo = f"{papel}.{expira}"
    if not hmac.compare_digest(assinatura, _assinar(corpo)):
        return None
    try:
        if int(expira) < time.time():
            return None
    except ValueError:
        return None
    return papel


_CACHE_GITHUB: dict[str, tuple[float, str]] = {}


def validar_github(token: str) -> str | None:
    """Aceita token do GitHub para a equipe. Cache de 5 min para não bater na API a cada request."""
    agora = time.time()
    guardado = _CACHE_GITHUB.get(token)
    if guardado and guardado[0] > agora:
        return guardado[1]

    try:
        resposta = httpx.get(
            "https://api.github.com/user",
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "User-Agent": "prumo-api",
            },
            timeout=6,
        )
    except httpx.HTTPError:
        return None

    if resposta.status_code != 200:
        return None

    login = (resposta.json() or {}).get("login", "equipe")
    _CACHE_GITHUB[token] = (agora + 300, login)
    return login


def sessao(authorization: str | None = Header(default=None)) -> str:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Sessão ausente.")
    token = authorization[7:].strip()
    papel = verificar_token(token) or validar_github(token)
    if not papel:
        raise HTTPException(401, "Sessão expirada.")
    return papel


def ponte(x_ponte_segredo: str | None = Header(default=None)) -> None:
    if not x_ponte_segredo or not hmac.compare_digest(x_ponte_segredo, PONTE_SEGREDO):
        raise HTTPException(401, "Ponte não autorizada.")


# ---------------------------------------------------------------- modelos

class Login(BaseModel):
    codigo: str = Field(min_length=1, max_length=120)


class AlvoEntrada(BaseModel):
    tipo: str = Field(pattern="^(whatsapp|instagram|email|username)$")
    valor: str = Field(min_length=2, max_length=180)
    rotulo: str = Field(default="", max_length=120)


class EventoEntrada(BaseModel):
    alvo_id: str
    tipo: str = Field(min_length=2, max_length=40)
    payload: dict = Field(default_factory=dict)
    fonte: str = Field(default="bridge/baileys", max_length=120)
    criado_em: str | None = None


class LaudoEntrada(BaseModel):
    alvo_id: str
    titulo: str = Field(default="Dossiê de identidade digital", max_length=160)


class PivoEntrada(BaseModel):
    tipo: str = Field(pattern="^(username|email|telefone)$")
    valor: str = Field(min_length=3, max_length=180)


# ---------------------------------------------------------------- app

app = FastAPI(title="PRUMO API", version=VERSAO, docs_url="/api/docs", redoc_url=None)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ORIGENS or ["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def iniciar() -> None:
    global VIGIA
    db.iniciar()
    if SEGREDO.startswith("troque"):
        print("[aviso] PRUMO_SEGREDO padrão em uso. Troque antes de expor o serviço.")
    if ig.configurado():
        VIGIA = watcher.Vigia(VIGIA_MINUTOS * 60, ao_evento=_evento_do_vigia)
        VIGIA.start()
        print(f"[vigia] ativo · ciclo de {VIGIA_MINUTOS} min · {ig.modo()}")


@app.on_event("shutdown")
def encerrar() -> None:
    if VIGIA:
        VIGIA.parar()


# ---------------------------------------------------------------- sistema

@app.get("/api/health")
def saude() -> dict:
    ultimo = next(
        (
            e
            for e in db.listar_eventos(limite=50)
            if str(e.get("fonte", "")).startswith("bridge")
        ),
        None,
    )
    ponte_viva = False
    if ultimo:
        try:
            marca = datetime.fromisoformat(ultimo["criado_em"])
            ponte_viva = (datetime.now(timezone.utc) - marca).total_seconds() < 600
        except ValueError:
            ponte_viva = False

    ponte_viva = ponte_viva or (time.time() - ULTIMO_PING < 180)

    return {
        "status": "ok",
        "versao": VERSAO,
        "instagram": ig.modo(),
        "whatsapp": "ponte ativa" if ponte_viva else "sem sinal",
        "alvos": len(db.listar_alvos()),
        "limite_alvos": LIMITE_ALVOS,
        "eventos": len(db.listar_eventos(limite=1000)),
        "vigia": VIGIA.status() if VIGIA else {"ativo": False},
    }


@app.post("/api/auth/login")
def entrar(corpo: Login) -> dict:
    if not hmac.compare_digest(corpo.codigo.strip(), CODIGO):
        raise HTTPException(401, "Código recusado.")
    token, expira = criar_token("cliente")
    return {
        "token": token,
        "exp": expira * 1000,
        "usuario": {"nome": "Cliente", "nivel": "cliente"},
    }


@app.get("/api/auth/me")
def quem_sou(papel: str = Depends(sessao)) -> dict:
    return {"nome": "Cliente" if papel == "cliente" else papel, "nivel": papel}


# ---------------------------------------------------------------- alvos

def _normalizar(tipo: str, valor: str) -> str:
    limpo = valor.strip()
    if tipo == "whatsapp":
        digitos = "".join(c for c in limpo if c.isdigit() or c == "+")
        if not digitos.startswith("+"):
            digitos = "+" + digitos.lstrip("+")
        return digitos
    if tipo == "instagram":
        return limpo.lstrip("@").lower()
    if tipo == "email":
        return limpo.lower()
    return limpo.lstrip("@").lower()


@app.get("/api/alvos")
def alvos(papel: str = Depends(sessao)) -> list[dict]:
    return db.listar_alvos()


@app.post("/api/alvos")
def criar(corpo: AlvoEntrada, papel: str = Depends(sessao)) -> dict:
    if len(db.listar_alvos()) >= LIMITE_ALVOS:
        raise HTTPException(
            409,
            f"Limite de {LIMITE_ALVOS} alvos do plano atingido. Remova um alvo ou amplie o plano.",
        )

    valor = _normalizar(corpo.tipo, corpo.valor)
    existentes = [a for a in db.listar_alvos() if a["tipo"] == corpo.tipo and a["valor"] == valor]
    if existentes:
        raise HTTPException(409, "Este alvo já está na watchlist.")

    alvo = db.criar_alvo(corpo.tipo, valor, corpo.rotulo.strip())
    db.registrar_evento(
        alvo["id"],
        "cadastro",
        {"tipo": corpo.tipo, "valor": valor},
        fonte="painel",
    )
    return alvo


@app.delete("/api/alvos/{alvo_id}")
def excluir(alvo_id: str, papel: str = Depends(sessao)) -> dict:
    if not db.remover_alvo(alvo_id):
        raise HTTPException(404, "Alvo não encontrado.")
    return {"removido": alvo_id}


# ---------------------------------------------------------------- eventos

@app.get("/api/eventos")
def eventos(
    limit: int = 200,
    tipo: str | None = None,
    alvo_id: str | None = None,
    papel: str = Depends(sessao),
) -> list[dict]:
    return db.listar_eventos(alvo_id=alvo_id, tipo=tipo, limite=limit)


@app.post("/api/eventos")
def receber(corpo: EventoEntrada, _: None = Depends(ponte)) -> dict:
    if not db.obter_alvo(corpo.alvo_id):
        raise HTTPException(404, "Alvo desconhecido pela API.")
    evento = db.registrar_evento(
        corpo.alvo_id, corpo.tipo, corpo.payload, corpo.fonte, corpo.criado_em
    )
    _alertar_telegram(corpo.alvo_id, corpo.tipo, corpo.payload)
    return {"id": evento["id"], "hash": evento["hash"]}


@app.get("/api/ponte/alvos")
def alvos_da_ponte(_: None = Depends(ponte)) -> list[dict]:
    return [a for a in db.listar_alvos() if a["tipo"] == "whatsapp"]


@app.post("/api/ponte/ping")
def ping(_: None = Depends(ponte)) -> dict:
    global ULTIMO_PING
    ULTIMO_PING = time.time()
    return {"ok": True}


# ---------------------------------------------------------------- instagram

@app.get("/api/ig/{usuario}")
def perfil(usuario: str, papel: str = Depends(sessao)) -> dict:
    try:
        dado = ig.consultar(usuario)
    except ig.InstagramErro as exc:
        raise HTTPException(exc.status, str(exc)) from exc

    alvo = next(
        (a for a in db.listar_alvos("instagram") if a["valor"] == usuario.lstrip("@").lower()),
        None,
    )
    if alvo:
        db.registrar_evento(
            alvo["id"],
            "perfil",
            {
                "username": dado.get("username"),
                "followers_count": dado.get("followers_count"),
                "media_count": dado.get("media_count"),
            },
            fonte="graph.facebook.com",
        )
    return dado


# ---------------------------------------------------------------- pivô e imagem

@app.post("/api/pivo")
def pivo(corpo: PivoEntrada, papel: str = Depends(sessao)) -> dict:
    try:
        return pivot.consultar(corpo.tipo, corpo.valor)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/imagem")
def analisar_imagem(
    arquivo: UploadFile | None = File(default=None),
    url: str | None = Form(default=None),
    alvo_id: str | None = Form(default=None),
    papel: str = Depends(sessao),
) -> dict:
    try:
        if arquivo is not None:
            conteudo = arquivo.file.read()
            if not conteudo:
                raise ValueError("Arquivo vazio.")
            dado = imagem.analisar_bytes(conteudo, origem=arquivo.filename or "upload")
        elif url:
            dado = imagem.analisar_url(url)
        else:
            raise ValueError("Envie um arquivo ou informe uma URL.")
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    if alvo_id and db.obter_alvo(alvo_id):
        db.registrar_evento(
            alvo_id,
            "imagem",
            {
                "hash": dado["hash_sha256"],
                "origem": dado["origem"],
                "gps": dado.get("gps"),
            },
            fonte="analise/imagem",
        )
    return dado


@app.get("/api/vigia")
def status_vigia(papel: str = Depends(sessao)) -> dict:
    if not VIGIA:
        return {"ativo": False, "motivo": "Instagram não configurado"}
    return VIGIA.status()


# ---------------------------------------------------------------- laudos

@app.get("/api/laudos")
def laudos(papel: str = Depends(sessao)) -> list[dict]:
    saida = []
    for item in db.listar_laudos():
        saida.append({**item, "url": f"/laudos/{item['arquivo']}"})
    return saida


@app.post("/api/laudos")
def emitir(corpo: LaudoEntrada, papel: str = Depends(sessao)) -> dict:
    alvo = db.obter_alvo(corpo.alvo_id)
    if not alvo:
        raise HTTPException(404, "Alvo não encontrado.")

    eventos = db.listar_eventos(alvo_id=alvo["id"], limite=1000)
    numero = f"{datetime.now(timezone.utc):%Y%m%d}-{secrets.token_hex(3).upper()}"
    html = report.gerar(
        numero=numero,
        titulo=corpo.titulo,
        alvo=alvo,
        eventos=list(reversed(eventos)),
        emissor="PRUMO · mesa de operações",
    )

    arquivo = f"{numero}.html"
    (LAUDOS / arquivo).write_text(html, encoding="utf-8")
    registro = db.registrar_laudo(alvo["id"], corpo.titulo, arquivo)
    return {**registro, "url": f"/laudos/{arquivo}"}


@app.get("/laudos/{arquivo}")
def abrir_laudo(arquivo: str, papel: str = Depends(sessao)):
    seguro = Path(arquivo).name
    caminho = LAUDOS / seguro
    if not caminho.exists():
        raise HTTPException(404, "Laudo não encontrado.")
    return FileResponse(caminho, media_type="text/html")


# ---------------------------------------------------------------- telegram

def _evento_do_vigia(alvo_id: str, tipo: str, payload: dict) -> None:
    """Evento gerado dentro do servidor também precisa tocar o Telegram."""
    _alertar_telegram(alvo_id, tipo, payload)


def _chat_id() -> str:
    """Chat configurado no .env; se vazio, pega o primeiro que falou com o bot."""
    fixo = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if fixo:
        return fixo

    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        return ""

    try:
        resposta = httpx.get(f"https://api.telegram.org/bot{token}/getUpdates", timeout=8)
        for item in resposta.json().get("result") or []:
            chat = (
                (item.get("message") or item.get("edited_message") or {}).get("chat") or {}
            )
            if chat.get("id"):
                return str(chat["id"])
    except (httpx.HTTPError, ValueError):
        return ""
    return ""


def _alertar_telegram(alvo_id: str, tipo: str, payload: dict) -> None:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat = _chat_id()
    if not token or not chat:
        return

    alvo = db.obter_alvo(alvo_id) or {}
    texto = (
        f"PRUMO · {tipo.upper()}\n"
        f"alvo: {alvo.get('valor', alvo_id)}\n"
        f"caso: {alvo.get('rotulo') or '—'}\n"
        f"dado: {payload}"
    )
    try:
        httpx.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat, "text": texto[:3800], "disable_web_page_preview": True},
            timeout=10,
        )
    except httpx.HTTPError:
        pass


@app.post("/api/telegram/test")
def telegram_teste(papel: str = Depends(sessao)) -> dict:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat = _chat_id()
    if not token:
        raise HTTPException(503, "TELEGRAM_BOT_TOKEN ausente no .env.")
    if not chat:
        raise HTTPException(
            503,
            "Nenhum chat encontrado. Abra o bot no Telegram e mande /start, depois teste de novo.",
        )

    try:
        resposta = httpx.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat, "text": "PRUMO · teste de canal. Se chegou, o alerta está ligado."},
            timeout=15,
        )
    except httpx.HTTPError as exc:
        raise HTTPException(502, f"Falha de rede ao falar com o Telegram: {exc}") from exc

    if resposta.status_code >= 400:
        raise HTTPException(502, f"Telegram recusou: {resposta.text[:200]}")
    return {"enviado": True, "chat": chat}


# ---------------------------------------------------------------- site estático

@app.get("/")
def raiz():
    return FileResponse(RAIZ / "index.html")


def _pagina(nome: str):
    return FileResponse(RAIZ / f"{nome}.html")


for _nome in PAGINAS:
    app.add_api_route(f"/{_nome}.html", (lambda n: (lambda: _pagina(n)))(_nome), methods=["GET"])

if (RAIZ / "assets").exists():
    app.mount("/assets", StaticFiles(directory=RAIZ / "assets"), name="assets")


@app.exception_handler(404)
async def nao_encontrado(request: Request, exc: Exception):
    if request.url.path.startswith("/api/"):
        return JSONResponse({"erro": "rota inexistente"}, status_code=404)
    return FileResponse(RAIZ / "index.html")
