"""Lee una sola vez los documentos de ejemplo y guarda el resultado en datos_ejemplo/cache.json.

Así la demo pública (que corre en un servidor gratuito y lento) carga el ejemplo al instante en lugar de
hacer OCR de los documentos escaneados en cada visita. Lo que el visitante suba sí se lee en el momento.
"""
import hashlib
import json
from pathlib import Path

from app.extraccion import clasifica, factura, pedimento
from app.lectura import leer

RAIZ = Path(__file__).resolve().parent.parent
cache = {}
for p in sorted((RAIZ / "datos_ejemplo").glob("*/*")):
    contenido = p.read_bytes()
    doc = leer(p.name, contenido)
    tipo = clasifica(doc.texto)
    datos = pedimento(doc.texto) if tipo == "pedimento" else factura(doc.texto) if tipo == "factura" else {}
    cache[hashlib.sha256(contenido).hexdigest()] = {"archivo": p.name, "tipo": tipo, "datos": datos, "texto": doc.texto,
                                                     "paginas": len(doc.paginas), "ocr_paginas": sum(doc.ocr)}
    print(p.name, tipo, sum(doc.ocr), "hojas con OCR")
(RAIZ / "datos_ejemplo" / "cache.json").write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
