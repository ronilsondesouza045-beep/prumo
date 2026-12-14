"""PRUMO — pivô de identidade.

Recebe username, e-mail ou telefone e devolve o que a fonte aberta confirma,
com grau de confiança por sinal. Não é API oficial de rede social: é leitura
HTTP de perfil público, e o relatório diz isso.

Regra de ouro: ausência de resposta vira "indeterminado", nunca "não existe".
"""

from __future__ import annotations

import concurrent.futures
import hashlib
import re
import unicodedata

import httpx

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

TIMEOUT = 9.0
MAX_WORKERS = 12

# marcadores de "perfil inexistente" em sites que devolvem 200 mesmo assim
SITES = [
    {
        "fonte": "GitHub",
        "url": "https://github.com/{u}",
        "categoria": "código",
        "nota": "",
    },
    {
        "fonte": "TikTok",
        "url": "https://www.tiktok.com/@{u}",
        "categoria": "social",
        "nao_existe": ["couldn't find this account", "não foi possível encontrar esta conta"],
    },
    {
        "fonte": "X (Twitter)",
        "url": "https://x.com/{u}",
        "categoria": "social",
        "nao_existe": ["this account doesn", "account doesn’t exist", "esta conta não existe"],
    },
    {
        "fonte": "Reddit",
        "url": "https://www.reddit.com/user/{u}/about.json",
        "categoria": "social",
        "json": True,
    },
    {
        "fonte": "Pinterest",
        "url": "https://www.pinterest.com/{u}/",
        "categoria": "social",
    },
    {
        "fonte": "Tumblr",
        "url": "https://{u}.tumblr.com/",
        "categoria": "social",
    },
    {
        "fonte": "SoundCloud",
        "url": "https://soundcloud.com/{u}",
        "categoria": "áudio",
    },
    {
        "fonte": "Steam",
        "url": "https://steamcommunity.com/id/{u}",
        "categoria": "games",
        "nao_existe": ["the specified profile could not be found"],
    },
    {
        "fonte": "YouTube",
        "url": "https://www.youtube.com/@{u}",
        "categoria": "vídeo",
    },
    {
        "fonte": "Vimeo",
        "url": "https://vimeo.com/{u}",
        "categoria": "vídeo",
    },
    {
        "fonte": "Flickr",
        "url": "https://www.flickr.com/people/{u}/",
        "categoria": "imagem",
    },
    {
        "fonte": "Behance",
        "url": "https://www.behance.net/{u}",
        "categoria": "design",
    },
    {
        "fonte": "Dribbble",
        "url": "https://dribbble.com/{u}",
        "categoria": "design",
    },
    {
        "fonte": "Patreon",
        "url": "https://www.patreon.com/{u}",
        "categoria": "assinatura",
    },
    {
        "fonte": "Letterboxd",
        "url": "https://letterboxd.com/{u}/",
        "categoria": "cinema",
    },
    {
        "fonte": "Duolingo",
        "url": "https://www.duolingo.com/profile/{u}",
        "categoria": "educação",
    },
    {
        "fonte": "Linktree",
        "url": "https://linktr.ee/{u}",
        "categoria": "agregador",
    },
    {
        "fonte": "Pinterest",
        "url": "https://www.pinterest.com/{u}/",
        "categoria": "social",
    },
    {
        "fonte": "Twitch",
        "url": "https://www.twitch.tv/{u}",
        "categoria": "stream",
        "nao_existe": ["time machine", "page not found"],
    },
    {
        "fonte": "Medium",
        "url": "https://medium.com/@{u}",
        "categoria": "texto",
        "nao_existe": ["page not found", "404"],
    },
]

# duplicata proposital removida na carga
SITES = [s for i, s in enumerate(SITES) if s["fonte"] not in [x["fonte"] for x in SITES[:i]]]

SITES_RAPIDOS = {"GitHub", "TikTok", "X (Twitter)", "Pinterest", "Linktree", "YouTube"}


def normalizar_usuario(valor: str) -> str:
    limpo = valor.strip().lstrip("@")
    limpo = unicodedata.normalize("NFKC", limpo)
    limpo = re.sub(r"[^A-Za-z0-9._-]", "", limpo)
    return limpo


def _checar(site: dict, usuario: str) -> dict:
    url = site["url"].format(u=usuario)
    sinal = {
        "fonte": site["fonte"],
        "categoria": site.get("categoria", "perfil"),
        "url": url,
        "presente": None,
        "confianca": 0.0,
        "detalhe": "",
    }

    try:
        with httpx.Client(
            timeout=TIMEOUT,
            follow_redirects=True,
            headers={"User-Agent": UA, "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8"},
        ) as cliente:
            resposta = cliente.get(url)
    except httpx.HTTPError as exc:
        sinal["detalhe"] = f"sem resposta ({type(exc).__name__})"
        return sinal

    codigo = resposta.status_code
    sinal["detalhe"] = f"HTTP {codigo}"

    if codigo in (404, 410):
        sinal.update(presente=False, confianca=0.9)
        return sinal

    if codigo in (401, 403, 429, 451):
        sinal["detalhe"] = f"HTTP {codigo} · bloqueio ou limite"
        sinal["presente"] = None
        return sinal

    if codigo >= 500:
        sinal["presente"] = None
        return sinal

    if codigo == 200:
        corpo = resposta.text[:40000].lower()
        marcadores = [m.lower() for m in site.get("nao_existe", [])]
        if any(m in corpo for m in marcadores):
            sinal.update(presente=False, confianca=0.6)
            sinal["detalhe"] += " · página de ausência"
            return sinal

        if site.get("json"):
            try:
                dados = resposta.json()
            except ValueError:
                sinal["presente"] = None
                return sinal
            if not dados or dados.get("error") or dados.get("message") == "Not Found":
                sinal.update(presente=False, confianca=0.8)
                return sinal

        sinal.update(presente=True, confianca=0.9 if not marcadores else 0.7)
        return sinal

    sinal["presente"] = None
    return sinal


def consultar_username(valor: str) -> dict:
    usuario = normalizar_usuario(valor)
    if len(usuario) < 2:
        raise ValueError("Username curto demais.")

    with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        sinais = list(pool.map(lambda s: _checar(s, usuario), SITES))

    return _pacote("username", usuario, sinais)


def consultar_email(valor: str) -> dict:
    email = valor.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[a-zA-Z]{2,}", email):
        raise ValueError("E-mail inválido.")

    sinais: list[dict] = []
    dominio = email.split("@")[1]

    digest = hashlib.md5(email.encode()).hexdigest()
    url_gravatar = f"https://www.gravatar.com/avatar/{digest}?d=404&s=200"
    try:
        with httpx.Client(timeout=TIMEOUT, follow_redirects=True, headers={"User-Agent": UA}) as c:
            r = c.get(url_gravatar)
        sinais.append(
            {
                "fonte": "Gravatar",
                "categoria": "identidade",
                "url": f"https://gravatar.com/{digest}",
                "presente": r.status_code == 200,
                "confianca": 0.85,
                "detalhe": f"HTTP {r.status_code} · avatar público {'existe' if r.status_code == 200 else 'ausente'}",
            }
        )
    except httpx.HTTPError:
        pass

    # provedor e MX não provam dono; provam infraestrutura
    sinais.append(
        {
            "fonte": "Domínio",
            "categoria": "infra",
            "url": f"https://{dominio}",
            "presente": True,
            "confianca": 0.4,
            "detalhe": "dominio do e-mail; nao vincula pessoa sozinho",
        }
    )

    local = email.split("@")[0]
    candidatos = []
    base = re.sub(r"[^a-z0-9._-]", "", local)
    if len(base) >= 3:
        candidatos.append(base)
    for parte in re.split(r"[._-]", local):
        if len(parte) >= 3 and parte not in candidatos:
            candidatos.append(parte)

    with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        for candidato in candidatos[:2]:
            alvo = normalizar_usuario(candidato)
            sub = list(
                pool.map(
                    lambda s: _checar(s, alvo),
                    [s for s in SITES if s["fonte"] in SITES_RAPIDOS],
                )
            )
            for sinal in sub:
                sinal["derivado"] = True
                sinal["detalhe"] = f"username '{alvo}' · " + sinal["detalhe"]
                sinais.append(sinal)

    saida = _pacote("email", email, sinais)
    saida["candidatos"] = candidatos
    return saida


def consultar_telefone(valor: str) -> dict:
    import phonenumbers
    from phonenumbers import carrier, geocoder, timezone as fuso

    bruto = valor.strip()
    try:
        numero = phonenumbers.parse(bruto, "BR" if not bruto.startswith("+") else None)
    except phonenumbers.NumberParseException as exc:
        raise ValueError(f"Número inválido: {exc}") from exc

    valido = phonenumbers.is_valid_number(numero)
    e164 = phonenumbers.format_number(numero, phonenumbers.PhoneNumberFormat.E164)
    internacional = phonenumbers.format_number(numero, phonenumbers.PhoneNumberFormat.INTERNATIONAL)
    nacional = phonenumbers.format_number(numero, phonenumbers.PhoneNumberFormat.NATIONAL)
    regiao = phonenumbers.region_code_for_number(numero) or "—"
    descricao = geocoder.description_for_number(numero, "pt") or "—"
    operadora = carrier.name_for_number(numero, "pt") or "—"
    fusos = ", ".join(fuso.time_zones_for_number(numero)) or "—"
    tipo_codigo = phonenumbers.number_type(numero)
    tipo = {
        0: "desconhecido",
        1: "fixo",
        2: "celular",
        3: "fixo ou celular",
        4: "toll free",
        5: "premium",
        6: "compartilhado",
        7: "VoIP",
        8: "pessoal",
        9: "pager",
    }.get(tipo_codigo, "desconhecido")

    # Brasil: número de 11 dígitos com 9 após o DDD é celular
    if regiao == "BR":
        nacional_limpo = re.sub(r"\D", "", nacional)
        if len(nacional_limpo) == 11 and nacional_limpo[2] == "9":
            tipo = "celular"

    sinais = [
        {
            "fonte": "E.164",
            "categoria": "formato",
            "url": "",
            "presente": True,
            "confianca": 1.0,
            "detalhe": e164,
        },
        {
            "fonte": "Validação",
            "categoria": "técnico",
            "url": "",
            "presente": valido,
            "confianca": 0.95 if valido else 0.3,
            "detalhe": "número válido" if valido else "número inválido ou incompleto",
        },
        {
            "fonte": "Tipo de linha",
            "categoria": "técnico",
            "url": "",
            "presente": True,
            "confianca": 0.85,
            "detalhe": tipo,
        },
        {
            "fonte": "Operadora",
            "categoria": "técnico",
            "url": "",
            "presente": operadora != "—",
            "confianca": 0.7,
            "detalhe": operadora,
        },
        {
            "fonte": "Região",
            "categoria": "geografia",
            "url": "",
            "presente": descricao != "—",
            "confianca": 0.6,
            "detalhe": f"{regiao} · {descricao} · fuso {fusos}",
        },
        {
            "fonte": "WhatsApp",
            "categoria": "mensageria",
            "url": f"https://wa.me/{re.sub(r'[^0-9]', '', e164)}",
            "presente": None,
            "confianca": 0.0,
            "detalhe": "existência exige a ponte pareada; o link só abre a conversa",
        },
    ]

    saida = _pacote("telefone", e164, sinais)
    saida["formatos"] = {"e164": e164, "internacional": internacional, "nacional": nacional}
    saida["whatsapp_link"] = f"https://wa.me/{re.sub(r'[^0-9]', '', e164)}"
    saida["nota"] = (
        "Operadora e região vêm da numeração, não do dono. Vínculo com pessoa "
        "exige a ponte do WhatsApp ou outra fonte."
    )
    return saida


def consultar(tipo: str, valor: str) -> dict:
    if tipo == "username":
        return consultar_username(valor)
    if tipo == "email":
        return consultar_email(valor)
    if tipo == "telefone":
        return consultar_telefone(valor)
    raise ValueError("Tipo inválido. Use username, email ou telefone.")


def _pacote(tipo: str, valor: str, sinais: list[dict]) -> dict:
    encontrados = sum(1 for s in sinais if s["presente"] is True)
    ausentes = sum(1 for s in sinais if s["presente"] is False)
    incertos = sum(1 for s in sinais if s["presente"] is None)

    return {
        "tipo": tipo,
        "valor": valor,
        "sinais": sinais,
        "resumo": {
            "encontrados": encontrados,
            "ausentes": ausentes,
            "indeterminados": incertos,
            "fontes": len(sinais),
        },
        "nota": (
            "Sinais vêm de leitura HTTP de página pública. Indeterminado não é "
            "ausência: é bloqueio, limite ou página que exige login."
        ),
    }
