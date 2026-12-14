"""PRUMO — vigia do Instagram.

Polling é o que existe de legítimo sem a conta do alvo. A cada ciclo o perfil
é relido, comparado com o estado anterior e a diferença vira evento assinado.
Intervalo mínimo de 10 minutos para não queimar a cota anônima.
"""

from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path

import db
import ig

BASE = Path(__file__).resolve().parent
ARQUIVO = BASE / "data" / "vigia.json"

CAMPOS = ("followers_count", "media_count", "name", "biography", "website")


def _carregar() -> dict:
    try:
        return json.loads(ARQUIVO.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}


def _salvar(estados: dict) -> None:
    try:
        ARQUIVO.parent.mkdir(parents=True, exist_ok=True)
        ARQUIVO.write_text(json.dumps(estados, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass


def _resumo(dado: dict) -> dict:
    media = dado.get("media") or []
    return {
        "followers_count": dado.get("followers_count"),
        "media_count": dado.get("media_count"),
        "name": dado.get("name"),
        "biography": dado.get("biography"),
        "website": dado.get("website"),
        "ultimo_post": media[0].get("id") if media else None,
        "ultimo_post_url": media[0].get("permalink") if media else None,
        "ultimo_post_data": media[0].get("data") if media else None,
        "privado": dado.get("privado", False),
    }


class Vigia(threading.Thread):
    def __init__(self, intervalo_s: int = 900, ao_evento=None):
        super().__init__(daemon=True, name="prumo-vigia")
        self.intervalo = max(600, int(intervalo_s))
        self.ao_evento = ao_evento
        self._parar = threading.Event()
        self._estados = _carregar()
        self.ultimo_ciclo: str | None = None
        self.ultimo_erro: str | None = None

    # ---------- ciclo ----------

    def run(self) -> None:
        while not self._parar.is_set():
            try:
                self._ciclo()
                self.ultimo_erro = None
            except Exception as exc:  # noqa: BLE001 - o vigia não pode morrer
                self.ultimo_erro = str(exc)
                print(f"[vigia] ciclo falhou: {exc}")
            self._parar.wait(self.intervalo)

    def _ciclo(self) -> None:
        alvos = db.listar_alvos("instagram")
        for alvo in alvos:
            if self._parar.is_set():
                return
            try:
                dado = ig.consultar(alvo["valor"])
            except ig.InstagramErro as exc:
                print(f"[vigia] {alvo['valor']}: {exc}")
                continue

            self._comparar(alvo, dado)

        _salvar(self._estados)
        self.ultimo_ciclo = datetime.now(timezone.utc).isoformat(timespec="seconds")

    def _comparar(self, alvo: dict, dado: dict) -> None:
        estado = _resumo(dado)
        anterior = self._estados.get(alvo["id"])

        if not anterior:
            self._estados[alvo["id"]] = estado
            db.registrar_evento(
                alvo["id"],
                "perfil_inicial",
                {
                    "followers_count": estado["followers_count"],
                    "media_count": estado["media_count"],
                    "privado": estado["privado"],
                },
                fonte="vigia/instagram",
            )
            return

        mudancas = {}
        for campo in CAMPOS:
            antes = anterior.get(campo)
            depois = estado.get(campo)
            if antes == depois:
                continue

            # contagem pública oscila alguns segundos por cache da CDN;
            # variação abaixo de 0,5% é ruído, não notícia
            if campo == "followers_count" and isinstance(antes, int) and isinstance(depois, int):
                if abs(depois - antes) / max(antes, 1) < 0.005:
                    continue

            mudancas[campo] = {"antes": antes, "depois": depois}

        self._estados[alvo["id"]] = estado

        if mudancas:
            db.registrar_evento(
                alvo["id"], "perfil_mudanca", {"mudancas": mudancas}, fonte="vigia/instagram"
            )
            if self.ao_evento:
                self.ao_evento(alvo["id"], "perfil_mudanca", mudancas)

        novo = estado.get("ultimo_post")
        antigo = anterior.get("ultimo_post")
        if novo and antigo and novo != antigo:
            payload = {
                "id": novo,
                "url": estado.get("ultimo_post_url"),
                "data": estado.get("ultimo_post_data"),
            }
            db.registrar_evento(alvo["id"], "novo_post", payload, fonte="vigia/instagram")
            if self.ao_evento:
                self.ao_evento(alvo["id"], "novo_post", payload)

    # ---------- controle ----------

    def parar(self) -> None:
        self._parar.set()

    def status(self) -> dict:
        return {
            "ativo": self.is_alive() and not self._parar.is_set(),
            "intervalo_min": self.intervalo // 60,
            "ultimo_ciclo": self.ultimo_ciclo,
            "erro": self.ultimo_erro,
            "alvos_vigiados": len(self._estados),
        }
