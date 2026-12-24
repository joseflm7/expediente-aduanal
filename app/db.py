"""Archivo de documentos en SQLite.

En la demo pública cada visitante tiene su propio "espacio" (un identificador aleatorio que guarda su
navegador) y sus documentos se borran solos a las 24 horas. En la versión de escritorio todo se guarda
en la computadora y no se borra a menos que el usuario lo pida.
"""
from __future__ import annotations

import json
import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

RUTA = os.environ.get("EXPEDIENTE_DB", "expediente.sqlite3")
HORAS_RETENCION = int(os.environ.get("HORAS_RETENCION", "24"))   # 0 = no borrar nunca

ESQUEMA = """
CREATE TABLE IF NOT EXISTS documentos (
    id          TEXT PRIMARY KEY,
    espacio     TEXT NOT NULL,
    nombre      TEXT NOT NULL,
    tipo        TEXT NOT NULL,
    paginas     INTEGER NOT NULL,
    ocr_paginas INTEGER NOT NULL,
    omitidas    INTEGER NOT NULL DEFAULT 0,
    sha256      TEXT NOT NULL,
    creado      TEXT NOT NULL,
    datos       TEXT NOT NULL,
    texto       TEXT NOT NULL,
    contenido   BLOB NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_doc_espacio ON documentos(espacio);
CREATE INDEX IF NOT EXISTS idx_doc_creado ON documentos(creado);
"""


@contextmanager
def conexion():
    con = sqlite3.connect(RUTA)
    try:
        con.executescript(ESQUEMA)
        yield con
        con.commit()
    finally:
        con.close()


def guardar(espacio: str, nombre: str, tipo: str, paginas: int, ocr_paginas: int, omitidas: int, sha: str,
            datos: dict, texto: str, contenido: bytes) -> str:
    id_ = uuid.uuid4().hex
    with conexion() as con:
        con.execute("INSERT INTO documentos VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (id_, espacio, nombre, tipo, paginas, ocr_paginas, omitidas, sha,
                     datetime.now(timezone.utc).isoformat(), json.dumps(datos, ensure_ascii=False), texto, contenido))
    return id_


def existe(espacio: str, sha: str) -> str | None:
    with conexion() as con:
        fila = con.execute("SELECT nombre FROM documentos WHERE espacio = ? AND sha256 = ?", (espacio, sha)).fetchone()
    return fila[0] if fila else None


def documentos(espacio: str) -> list[dict]:
    with conexion() as con:
        filas = con.execute("SELECT id, nombre, tipo, paginas, ocr_paginas, omitidas, creado, datos FROM documentos "
                            "WHERE espacio = ? ORDER BY creado", (espacio,)).fetchall()
    return [{"id": f[0], "nombre": f[1], "tipo": f[2], "paginas": f[3], "ocr_paginas": f[4], "omitidas": f[5],
             "creado": f[6], "datos": json.loads(f[7])} for f in filas]


def contenido(espacio: str, id_: str) -> tuple[str, bytes] | None:
    with conexion() as con:
        fila = con.execute("SELECT nombre, contenido FROM documentos WHERE espacio = ? AND id = ?", (espacio, id_)).fetchone()
    return (fila[0], fila[1]) if fila else None


def texto(espacio: str, id_: str) -> str | None:
    with conexion() as con:
        fila = con.execute("SELECT texto FROM documentos WHERE espacio = ? AND id = ?", (espacio, id_)).fetchone()
    return fila[0] if fila else None


def borrar(espacio: str, id_: str | None = None) -> int:
    with conexion() as con:
        if id_:
            return con.execute("DELETE FROM documentos WHERE espacio = ? AND id = ?", (espacio, id_)).rowcount
        return con.execute("DELETE FROM documentos WHERE espacio = ?", (espacio,)).rowcount


def cuantos(espacio: str) -> int:
    with conexion() as con:
        return con.execute("SELECT COUNT(*) FROM documentos WHERE espacio = ?", (espacio,)).fetchone()[0]


def version(espacio: str) -> str:
    """Cambia cada vez que se agrega o borra un documento (sirve para no recalcular el índice de más)."""
    with conexion() as con:
        f = con.execute("SELECT COUNT(*), MAX(creado), GROUP_CONCAT(id) FROM documentos WHERE espacio = ?", (espacio,)).fetchone()
    return f"{f[0]}|{f[1]}|{hash(f[2])}"


def limpiar_viejos() -> int:
    if HORAS_RETENCION <= 0:
        return 0
    limite = (datetime.now(timezone.utc) - timedelta(hours=HORAS_RETENCION)).isoformat()
    with conexion() as con:
        return con.execute("DELETE FROM documentos WHERE creado < ?", (limite,)).rowcount
