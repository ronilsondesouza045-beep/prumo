"""PRUMO — Instagram.

Dois caminhos, escolhidos pelo que estiver configurado:

1. graph        — Business Discovery oficial da Meta. Precisa de conta
                  profissional + app + token de 60 dias.
2. instaloader  — leitura anônima de perfil público. Não exige conta business.
                  Com IG_SESSIONID (cookie de um navegador logado) o limite sobe
                  e story/seguidor também abrem.

O caminho 2 é o que funciona hoje sem conta profissional.
"""

from __future__ import annotations

import os
import time

import httpx

GRAPH = "https://graph.facebook.com/v21.0"

CAMPOS = (
    "business_discovery.username({usuario}){{"
    "id,username,name,biography,followers_count,follows_count,media_count,"
    "profile_picture_url,website,"
    "media.limit(12){{id,caption,media_type,permalink,timestamp,like_count,comments_count}}"
    "}}"
)

_CACHE: dict[str, tuple[float, dict]] = {}
_CACHE_TTL = 600  # 10 min: evita bater no Instagram a cada clique

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


class InstagramErro(RuntimeError):
    def __init__(self, mensagem: str, status: int = 502):
        super().__init__(mensagem)
        self.status = status


def _token() -> str:
    return os.getenv("IG_ACCESS_TOKEN", "").strip()


def _conta() -> str:
    return os.getenv("IG_BUSINESS_ID", "").strip()


def _sessao() -> str:
    return os.getenv("IG_SESSIONID", "").strip()


def modo() -> str:
    if _token() and _conta():
        return "graph"
    try:
        import instaloader  # noqa: F401
    except ImportError:
        return "off"
    return "instaloader"


def configurado() -> bool:
    return modo() != "off"


def _normalizar(usuario: str) -> str:
    limpo = usuario.strip().lstrip("@").lower()
    for ruim in (" ", "/", "?", "#", "&"):
        if ruim in limpo:
            limpo = limpo.split(ruim)[0]
    return limpo


def consultar(usuario: str) -> dict:
    alvo = _normalizar(usuario)
    if not alvo:
        raise InstagramErro("Informe o @ do perfil.", status=422)

    guardado = _CACHE.get(alvo)
    if guardado and guardado[0] > time.time():
        return {**guardado[1], "cache": True}

    caminho = modo()
    if caminho == "graph":
        dado = _graph(alvo)
    elif caminho == "instaloader":
        dado = _anonimo(alvo)
    else:
        raise InstagramErro(
            "Nenhum caminho do Instagram disponível. Instale o instaloader "
            "ou configure IG_ACCESS_TOKEN e IG_BUSINESS_ID.",
            status=503,
        )

    _CACHE[alvo] = (time.time() + _CACHE_TTL, dado)
    return dado


# ---------------------------------------------------------------- graph

def _graph(alvo: str) -> dict:
    params = {"fields": CAMPOS.format(usuario=alvo), "access_token": _token()}

    try:
        with httpx.Client(timeout=25) as cliente:
            resposta = cliente.get(f"{GRAPH}/{_conta()}", params=params)
    except httpx.HTTPError as exc:
        raise InstagramErro(f"Falha de rede ao falar com a Graph API: {exc}") from exc

    dados = resposta.json() if resposta.content else {}

    if resposta.status_code >= 400:
        detalhe = (dados.get("error") or {}).get("message") or f"HTTP {resposta.status_code}"
        if "does not exist" in detalhe.lower() or "invalid user" in detalhe.lower():
            raise InstagramErro(f"Perfil @{alvo} não encontrado pela API.", status=404)
        raise InstagramErro(f"Graph API recusou: {detalhe}", status=502)

    perfil = dados.get("business_discovery") or {}
    if not perfil:
        raise InstagramErro(
            f"@{alvo} não retornou dados. Conta privada, inexistente ou sem permissão do app.",
            status=404,
        )

    midias = []
    for m in (perfil.get("media") or {}).get("data", []):
        midias.append(
            {
                "id": m.get("id"),
                "tipo": m.get("media_type"),
                "permalink": m.get("permalink"),
                "data": m.get("timestamp"),
                "legenda": (m.get("caption") or "")[:600],
                "curtidas": m.get("like_count"),
                "comentarios": m.get("comments_count"),
            }
        )

    return {
        "username": perfil.get("username"),
        "name": perfil.get("name"),
        "biography": perfil.get("biography"),
        "followers_count": perfil.get("followers_count"),
        "follows_count": perfil.get("follows_count"),
        "media_count": perfil.get("media_count"),
        "profile_picture_url": perfil.get("profile_picture_url"),
        "website": perfil.get("website"),
        "privado": False,
        "media": midias,
        "fonte": "graph.facebook.com · business_discovery",
    }


# ---------------------------------------------------------------- instaloader

def _anonimo(alvo: str) -> dict:
    import instaloader
    from instaloader.exceptions import (
        ConnectionException,
        LoginRequiredException,
        ProfileNotExistsException,
        TooManyRequestsException,
    )

    leitor = instaloader.Instaloader(
        quiet=True,
        request_timeout=25,
        download_pictures=False,
        download_videos=False,
        download_video_thumbnails=False,
        download_geotags=False,
        download_comments=False,
        save_metadata=False,
        compress_json=False,
        user_agent=USER_AGENT,
    )

    sessao = _sessao()
    if sessao:
        leitor.context._session.cookies.set("sessionid", sessao, domain=".instagram.com")

    try:
        perfil = instaloader.Profile.from_username(leitor.context, alvo)
    except ProfileNotExistsException as exc:
        raise InstagramErro(f"Perfil @{alvo} não existe.", status=404) from exc
    except LoginRequiredException as exc:
        raise InstagramErro(
            f"O Instagram exigiu login para ler @{alvo}. Configure IG_SESSIONID "
            "no .env com o cookie `sessionid` de um navegador logado.",
            status=503,
        ) from exc
    except TooManyRequestsException as exc:
        raise InstagramErro(
            "Instagram limitou as consultas anônimas. Aguarde alguns minutos "
            "ou use IG_SESSIONID.", status=429
        ) from exc
    except ConnectionException as exc:
        raise InstagramErro(f"Instagram recusou a conexão: {exc}", status=502) from exc

    privado = bool(perfil.is_private)
    midias: list[dict] = []

    if not privado:
        try:
            for post in perfil.get_posts():
                midias.append(
                    {
                        "id": post.shortcode,
                        "tipo": post.typename,
                        "permalink": f"https://www.instagram.com/p/{post.shortcode}/",
                        "data": post.date_utc.isoformat() if post.date_utc else None,
                        "legenda": (post.caption or "")[:600],
                        "curtidas": post.likes,
                        "comentarios": post.comments,
                    }
                )
                if len(midias) >= 12:
                    break
        except Exception:
            # muro de login no feed não derruba o perfil: entrega o cabeçalho
            pass

    def seguro(funcao, padrao=None):
        """Alguns campos pedem login. Ausente é melhor que erro 500."""
        try:
            return funcao()
        except Exception:
            return padrao

    return {
        "username": perfil.username,
        "name": seguro(lambda: perfil.full_name, ""),
        "biography": seguro(lambda: perfil.biography, ""),
        "followers_count": seguro(lambda: perfil.followers),
        "follows_count": seguro(lambda: perfil.followees),
        "media_count": seguro(lambda: perfil.mediacount),
        "profile_picture_url": seguro(lambda: perfil.profile_pic_url),
        "website": seguro(lambda: perfil.external_url),
        "privado": privado,
        "media": midias,
        "fonte": "instaloader · " + ("sessão" if sessao else "acesso anônimo"),
    }
