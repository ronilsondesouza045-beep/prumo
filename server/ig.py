"""PRUMO — Instagram Graph API (Business Discovery).

Único caminho oficial para ler perfil público de terceiro.
O token fica aqui, nunca no navegador.

Documentação: https://developers.facebook.com/docs/instagram-api/guides/business-discovery
"""

from __future__ import annotations

import os

import httpx

GRAPH = "https://graph.facebook.com/v21.0"

CAMPOS = (
    "business_discovery.username({usuario}){{"
    "id,username,name,biography,followers_count,follows_count,media_count,"
    "profile_picture_url,website,"
    "media.limit(12){{id,caption,media_type,permalink,timestamp,like_count,comments_count}}"
    "}}"
)


class InstagramErro(RuntimeError):
    def __init__(self, mensagem: str, status: int = 502):
        super().__init__(mensagem)
        self.status = status


def configurado() -> bool:
    return bool(os.getenv("IG_ACCESS_TOKEN") and os.getenv("IG_BUSINESS_ID"))


def _normalizar(usuario: str) -> str:
    return usuario.strip().lstrip("@").lower()


def consultar(usuario: str) -> dict:
    token = os.getenv("IG_ACCESS_TOKEN", "")
    conta = os.getenv("IG_BUSINESS_ID", "")

    if not token or not conta:
        raise InstagramErro(
            "Instagram não configurado no servidor. Defina IG_ACCESS_TOKEN e IG_BUSINESS_ID no .env.",
            status=503,
        )

    alvo = _normalizar(usuario)
    if not alvo:
        raise InstagramErro("Informe o @ do perfil.", status=422)

    params = {"fields": CAMPOS.format(usuario=alvo), "access_token": token}

    try:
        with httpx.Client(timeout=25) as cliente:
            resposta = cliente.get(f"{GRAPH}/{conta}", params=params)
    except httpx.HTTPError as exc:
        raise InstagramErro(f"Falha de rede ao falar com a Graph API: {exc}") from exc

    dados = resposta.json() if resposta.content else {}

    if resposta.status_code >= 400:
        detalhe = (dados.get("error") or {}).get("message") or f"HTTP {resposta.status_code}"
        if "does not exist" in detalhe.lower() or "invalid user" in detalhe.lower():
            raise InstagramErro(f"Perfil @{alvo} não encontrado pela API.", status=404)
        raise InstagramErro(f"Graph API recusou: {detalhe}", status=502)

    perfil = (dados.get("business_discovery") or {})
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
        "media": midias,
        "fonte": "graph.facebook.com · business_discovery",
    }
