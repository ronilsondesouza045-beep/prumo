"""PRUMO — análise de imagem.

Extrai EXIF (inclusive GPS), calcula hash e monta os links de busca reversa.
Sem inventar inferência visual: o que o arquivo carrega, e só.
"""

from __future__ import annotations

import hashlib
import io
from datetime import datetime, timezone

import httpx
from PIL import Image, ExifTags

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"

LIMITE_BYTES = 20 * 1024 * 1024
TIPOS = {"image/jpeg", "image/png", "image/webp", "image/tiff", "image/heic", "image/heif"}


def _racional(valor) -> float | None:
    try:
        if hasattr(valor, "numerator") and hasattr(valor, "denominator"):
            if valor.denominator == 0:
                return None
            return valor.numerator / valor.denominator
        return float(valor)
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def _gps(ifd: dict) -> dict | None:
    if not ifd:
        return None

    def coordenada(chave, ref):
        bruto = ifd.get(chave)
        if not bruto or len(bruto) != 3:
            return None
        graus, minutos, segundos = (_racional(v) for v in bruto)
        if None in (graus, minutos, segundos):
            return None
        total = graus + minutos / 60 + segundos / 3600
        if str(ref).upper() in ("S", "W"):
            total = -total
        return round(total, 7)

    lat = coordenada(2, ifd.get(1, "N"))
    lon = coordenada(4, ifd.get(3, "E"))
    if lat is None or lon is None:
        return None

    return {
        "lat": lat,
        "lon": lon,
        "mapa": f"https://www.google.com/maps?q={lat},{lon}",
        "osm": f"https://www.openstreetmap.org/?mlat={lat}&mlon={lon}#map=16/{lat}/{lon}",
    }


def _dimensoes_lidas(img: Image.Image) -> dict:
    return {"largura": img.width, "altura": img.height, "modo": img.mode}


def analisar_bytes(conteudo: bytes, origem: str = "upload", url: str | None = None) -> dict:
    if len(conteudo) > LIMITE_BYTES:
        raise ValueError("Imagem acima de 20 MB.")

    digest = hashlib.sha256(conteudo).hexdigest()

    try:
        img = Image.open(io.BytesIO(conteudo))
        img.load()
    except Exception as exc:  # noqa: BLE001 - qualquer falha de decodificação é dado
        raise ValueError(f"Arquivo não é imagem legível: {exc}") from exc

    exif = img.getexif()
    gps_ifd = {}
    try:
        gps_ifd = exif.get_ifd(0x8825) or {}
    except Exception:  # noqa: BLE001
        gps_ifd = {}

    nomes = {v: k for k, v in ExifTags.TAGS.items()}
    campos = {}
    for tag, valor in exif.items():
        nome = ExifTags.TAGS.get(tag, str(tag))
        if isinstance(valor, bytes):
            try:
                valor = valor.decode("utf-8", "ignore").strip("\x00")
            except Exception:  # noqa: BLE001
                valor = repr(valor[:60])
        if isinstance(valor, (int, float, str)):
            campos[nome] = valor

    interessantes = [
        "Make",
        "Model",
        "LensModel",
        "DateTime",
        "DateTimeOriginal",
        "DateTimeDigitized",
        "Software",
        "Artist",
        "Copyright",
        "Orientation",
        "ImageWidth",
        "ImageLength",
        "ExposureTime",
        "FNumber",
        "ISOSpeedRatings",
        "FocalLength",
    ]
    exif_limpo = {k: campos[k] for k in interessantes if k in campos}

    coordenadas = _gps(gps_ifd)

    buscas = []
    if url:
        buscas = [
            {
                "motor": "Google Lens",
                "url": f"https://lens.google.com/uploadbyurl?url={httpx.URL(url)}",
            },
            {"motor": "Yandex", "url": f"https://yandex.com/images/search?rpt=imageview&url={httpx.URL(url)}"},
            {
                "motor": "Bing",
                "url": f"https://www.bing.com/images/search?view=detailv2&iss=sbi&q=imgurl:{httpx.URL(url)}",
            },
            {"motor": "TinEye", "url": f"https://tineye.com/search?url={httpx.URL(url)}"},
        ]

    aviso = None
    if not exif_limpo and not coordenadas:
        aviso = (
            "Sem EXIF. Redes sociais removem metadados no upload — ausência aqui "
            "não significa que a foto não tenha sido tirada com câmera."
        )

    return {
        "origem": origem,
        "hash_sha256": digest,
        "bytes": len(conteudo),
        "formato": img.format,
        "dimensoes": _dimensoes_lidas(img),
        "exif": exif_limpo,
        "gps": coordenadas,
        "buscas": buscas,
        "aviso": aviso,
        "criado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def analisar_url(url: str) -> dict:
    if not url.lower().startswith(("http://", "https://")):
        raise ValueError("URL precisa começar com http:// ou https://.")

    try:
        with httpx.Client(timeout=25, follow_redirects=True, headers={"User-Agent": UA}) as cliente:
            resposta = cliente.get(url)
    except httpx.HTTPError as exc:
        raise ValueError(f"Falha ao baixar a imagem: {exc}") from exc

    if resposta.status_code >= 400:
        raise ValueError(f"URL respondeu HTTP {resposta.status_code}.")

    tipo = (resposta.headers.get("content-type") or "").split(";")[0].strip().lower()
    if tipo and tipo not in TIPOS:
        raise ValueError(f"Conteúdo não é imagem ({tipo}).")

    return analisar_bytes(resposta.content, origem="url", url=url)
