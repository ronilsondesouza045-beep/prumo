"""PRUMO — camada de dados (SQLite).

Schema mínimo: alvos, eventos com hash, laudos.
Cada evento carrega SHA-256 do próprio conteúdo canônico — é o que
sustenta o laudo depois.
"""

from __future__ import annotations

import json
import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
DATA.mkdir(exist_ok=True)
DB = DATA / "prumo.db"

SCHEMA = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS alvos (
    id        TEXT PRIMARY KEY,
    tipo      TEXT NOT NULL,
    valor     TEXT NOT NULL,
    rotulo    TEXT DEFAULT '',
    criado_em TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_alvo_unico ON alvos (tipo, valor);

CREATE TABLE IF NOT EXISTS eventos (
    id        TEXT PRIMARY KEY,
    alvo_id   TEXT NOT NULL,
    tipo      TEXT NOT NULL,
    payload   TEXT NOT NULL,
    fonte     TEXT DEFAULT '',
    hash      TEXT NOT NULL,
    criado_em TEXT NOT NULL,
    FOREIGN KEY (alvo_id) REFERENCES alvos (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_evento_alvo ON eventos (alvo_id, criado_em DESC);
CREATE INDEX IF NOT EXISTS idx_evento_tipo ON eventos (tipo, criado_em DESC);

CREATE TABLE IF NOT EXISTS laudos (
    id        TEXT PRIMARY KEY,
    alvo_id   TEXT NOT NULL,
    titulo    TEXT NOT NULL,
    arquivo   TEXT NOT NULL,
    criado_em TEXT NOT NULL,
    FOREIGN KEY (alvo_id) REFERENCES alvos (id) ON DELETE CASCADE
);
"""


def agora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def conectar() -> sqlite3.Connection:
    con = sqlite3.connect(DB, timeout=15)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def iniciar() -> None:
    with conectar() as con:
        con.executescript(SCHEMA)


def novo_id(prefixo: str = "") -> str:
    return prefixo + secrets.token_urlsafe(9)


def hash_evento(alvo_id: str, tipo: str, payload: dict, criado_em: str) -> str:
    import hashlib

    corpo = json.dumps(
        {"alvo_id": alvo_id, "tipo": tipo, "payload": payload, "criado_em": criado_em},
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(corpo.encode("utf-8")).hexdigest()


# ---------- alvos ----------

def listar_alvos(tipo: str | None = None) -> list[dict]:
    sql = "SELECT * FROM alvos"
    args: tuple = ()
    if tipo:
        sql += " WHERE tipo = ?"
        args = (tipo,)
    sql += " ORDER BY criado_em DESC"
    with conectar() as con:
        return [dict(r) for r in con.execute(sql, args)]


def criar_alvo(tipo: str, valor: str, rotulo: str) -> dict:
    registro = {
        "id": novo_id("al_"),
        "tipo": tipo,
        "valor": valor,
        "rotulo": rotulo,
        "criado_em": agora(),
    }
    with conectar() as con:
        con.execute(
            "INSERT INTO alvos (id, tipo, valor, rotulo, criado_em) VALUES (?,?,?,?,?)",
            (registro["id"], tipo, valor, rotulo, registro["criado_em"]),
        )
    return registro


def obter_alvo(alvo_id: str) -> dict | None:
    with conectar() as con:
        linha = con.execute("SELECT * FROM alvos WHERE id = ?", (alvo_id,)).fetchone()
        return dict(linha) if linha else None


def remover_alvo(alvo_id: str) -> bool:
    with conectar() as con:
        cur = con.execute("DELETE FROM alvos WHERE id = ?", (alvo_id,))
        return cur.rowcount > 0


# ---------- eventos ----------

def registrar_evento(
    alvo_id: str,
    tipo: str,
    payload: dict,
    fonte: str = "",
    criado_em: str | None = None,
) -> dict:
    quando = criado_em or agora()
    digest = hash_evento(alvo_id, tipo, payload, quando)
    registro = {
        "id": novo_id("ev_"),
        "alvo_id": alvo_id,
        "tipo": tipo,
        "payload": payload,
        "fonte": fonte,
        "hash": digest,
        "criado_em": quando,
    }
    with conectar() as con:
        con.execute(
            "INSERT INTO eventos (id, alvo_id, tipo, payload, fonte, hash, criado_em)"
            " VALUES (?,?,?,?,?,?,?)",
            (
                registro["id"],
                alvo_id,
                tipo,
                json.dumps(payload, ensure_ascii=False),
                fonte,
                digest,
                quando,
            ),
        )
    return registro


def listar_eventos(
    alvo_id: str | None = None,
    tipo: str | None = None,
    limite: int = 200,
) -> list[dict]:
    sql = "SELECT * FROM eventos WHERE 1=1"
    args: list = []
    if alvo_id:
        sql += " AND alvo_id = ?"
        args.append(alvo_id)
    if tipo:
        sql += " AND tipo = ?"
        args.append(tipo)
    sql += " ORDER BY criado_em DESC LIMIT ?"
    args.append(max(1, min(limite, 1000)))

    with conectar() as con:
        linhas = con.execute(sql, args).fetchall()

    saida = []
    for linha in linhas:
        item = dict(linha)
        try:
            item["payload"] = json.loads(item["payload"])
        except (TypeError, ValueError):
            item["payload"] = {}
        saida.append(item)
    return saida


def contar_eventos_desde(desde_iso: str) -> int:
    with conectar() as con:
        linha = con.execute(
            "SELECT COUNT(*) AS n FROM eventos WHERE criado_em >= ?", (desde_iso,)
        ).fetchone()
        return int(linha["n"]) if linha else 0


# ---------- laudos ----------

def registrar_laudo(alvo_id: str, titulo: str, arquivo: str) -> dict:
    registro = {
        "id": novo_id("la_"),
        "alvo_id": alvo_id,
        "titulo": titulo,
        "arquivo": arquivo,
        "criado_em": agora(),
    }
    with conectar() as con:
        con.execute(
            "INSERT INTO laudos (id, alvo_id, titulo, arquivo, criado_em) VALUES (?,?,?,?,?)",
            (registro["id"], alvo_id, titulo, arquivo, registro["criado_em"]),
        )
    return registro


def listar_laudos() -> list[dict]:
    with conectar() as con:
        return [dict(r) for r in con.execute("SELECT * FROM laudos ORDER BY criado_em DESC")]


def obter_laudo(laudo_id: str) -> dict | None:
    with conectar() as con:
        linha = con.execute("SELECT * FROM laudos WHERE id = ?", (laudo_id,)).fetchone()
        return dict(linha) if linha else None
