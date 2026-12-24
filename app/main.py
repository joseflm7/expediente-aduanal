"""API y panel web de Expediente Aduanal."""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import zipfile
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, File, Form, Header, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import db, explicacion
from .extraccion import clasifica, factura, pedimento
from .indice import Indice
from .lectura import EXT_IMAGEN, ErrorLectura, leer, ocr_disponible, pdf_con_texto
from .reportes import excel_revision, zip_expediente

RAIZ = Path(__file__).resolve().parent.parent
WEB = Path(__file__).resolve().parent / "web"
EJEMPLO = RAIZ / "datos_ejemplo"
MODO = os.environ.get("EXPEDIENTE_MODO", "publico")
LOCAL = MODO == "local"
MAX_MB = int(os.environ.get("EXPEDIENTE_MAX_MB", "200" if LOCAL else "20"))
MAX_OCR = None if LOCAL else int(os.environ.get("EXPEDIENTE_MAX_OCR", "12"))
MAX_DOCS = 100000 if LOCAL else 150

app = FastAPI(title="Expediente Aduanal",
              description="Lee pedimentos y facturas (también escaneados), encuentra cada herramienta por número de serie, "
                          "revisa que el pedimento esté pagado y arma el expediente de exportación.",
              version="1.0.0")

_cache: dict[str, tuple[str, Indice]] = {}


def espacio_de(x_espacio: str | None) -> str:
    if LOCAL:
        return "local"
    if not x_espacio or not re.fullmatch(r"[a-f0-9]{32}", x_espacio):
        raise HTTPException(400, "Falta el identificador de tu espacio. Recarga la página.")
    return x_espacio


def indice(espacio: str) -> Indice:
    v = db.version(espacio)
    if espacio in _cache and _cache[espacio][0] == v:
        return _cache[espacio][1]
    ix = Indice(db.documentos(espacio))
    _cache[espacio] = (v, ix)
    if len(_cache) > 200:
        _cache.pop(next(iter(_cache)))
    return ix


def _descarga(contenido: bytes, nombre: str, tipo: str, adjunto: bool = True) -> Response:
    ascii_ = nombre.encode("ascii", "ignore").decode() or "archivo"
    disp = "attachment" if adjunto else "inline"
    return Response(contenido, media_type=tipo, headers={"Content-Disposition": f"{disp}; filename=\"{ascii_}\"; filename*=UTF-8''{quote(nombre)}"})


def _procesa(espacio: str, nombre: str, contenido: bytes, cache: dict | None = None) -> dict:
    sha = hashlib.sha256(contenido).hexdigest()
    previo = db.existe(espacio, sha)
    if previo:
        return {"archivo": nombre, "estado": "repetido", "mensaje": f"Ya estaba cargado como {previo}."}
    if cache and sha in cache:
        c = cache[sha]
        tipo, datos, texto, paginas, ocr, omitidas = c["tipo"], c["datos"], c["texto"], c["paginas"], c["ocr_paginas"], 0
    else:
        try:
            doc = leer(nombre, contenido, max_ocr=MAX_OCR)
        except ErrorLectura as e:
            return {"archivo": nombre, "estado": "error", "mensaje": str(e)}
        texto, paginas, ocr, omitidas = doc.texto, len(doc.paginas), sum(doc.ocr), doc.omitidas
        tipo = clasifica(texto)
        datos = pedimento(texto) if tipo == "pedimento" else factura(texto) if tipo == "factura" else {}
    id_ = db.guardar(espacio, nombre, tipo, paginas, ocr, omitidas, sha, datos, texto, contenido)
    resumen = {"archivo": nombre, "estado": "ok", "id": id_, "tipo": tipo, "paginas": paginas, "ocr_paginas": ocr}
    if tipo == "pedimento":
        resumen["mensaje"] = (f"Pedimento {datos.get('numero') or '(sin número)'} · {len(datos.get('partidas', []))} partidas · "
                              + {"pagado": "pagado", "sin_pagar": "SIN PAGAR", "dudoso": "pago por revisar"}.get(datos.get("estado_pago"), ""))
    elif tipo == "factura":
        resumen["mensaje"] = f"Factura {datos.get('numero') or '(sin número)'} · {len(datos.get('renglones', []))} herramientas"
    else:
        resumen["mensaje"] = "No parece pedimento ni factura: se guardó, pero no se usa en las búsquedas."
    if omitidas:
        resumen["mensaje"] += f" · {omitidas} hojas escaneadas no se leyeron (límite de la demo: {MAX_OCR}). La versión de escritorio no tiene límite."
    return resumen


@app.post("/api/documentos", summary="Sube uno o varios documentos (PDF, imágenes o ZIP)")
async def subir(archivos: list[UploadFile] = File(...), x_espacio: str | None = Header(None)):
    espacio = espacio_de(x_espacio)
    db.limpiar_viejos()
    resultados = []
    for a in archivos:
        datos = await a.read()
        if len(datos) > MAX_MB * 1024 * 1024:
            resultados.append({"archivo": a.filename, "estado": "error", "mensaje": f"Pesa más de {MAX_MB} MB."})
            continue
        if (a.filename or "").lower().endswith(".zip"):
            try:
                with zipfile.ZipFile(io.BytesIO(datos)) as z:
                    for info in z.infolist():
                        if info.is_dir() or "__MACOSX" in info.filename or info.file_size > MAX_MB * 1024 * 1024:
                            continue
                        nombre = info.filename.split("/")[-1]
                        if nombre.lower().endswith((".pdf",) + EXT_IMAGEN):
                            resultados.append(_procesa(espacio, nombre, z.read(info)))
            except zipfile.BadZipFile:
                resultados.append({"archivo": a.filename, "estado": "error", "mensaje": "El ZIP está dañado."})
            continue
        if db.cuantos(espacio) >= MAX_DOCS:
            resultados.append({"archivo": a.filename, "estado": "error", "mensaje": f"Llegaste al límite de {MAX_DOCS} documentos de la demo."})
            continue
        resultados.append(_procesa(espacio, a.filename or "documento", datos))
    return {"resultados": resultados, "totales": indice(espacio).totales()}


@app.post("/api/ejemplo", summary="Carga los pedimentos y facturas de ejemplo (ficticios)")
def ejemplo(x_espacio: str | None = Header(None)):
    espacio = espacio_de(x_espacio)
    db.limpiar_viejos()
    cache_ruta = EJEMPLO / "cache.json"
    cache = json.loads(cache_ruta.read_text(encoding="utf-8")) if cache_ruta.exists() else {}
    resultados = [_procesa(espacio, p.name, p.read_bytes(), cache) for p in sorted(EJEMPLO.glob("*/*")) if p.is_file()]
    return {"resultados": resultados, "totales": indice(espacio).totales()}


@app.get("/api/documentos", summary="Documentos cargados")
def lista_documentos(x_espacio: str | None = Header(None)):
    espacio = espacio_de(x_espacio)
    ix = indice(espacio)
    docs = []
    for d in ix.documentos.values():
        datos = d["datos"]
        docs.append({"id": d["id"], "nombre": d["nombre"], "tipo": d["tipo"], "paginas": d["paginas"], "ocr_paginas": d["ocr_paginas"],
                     "omitidas": d.get("omitidas", 0), "numero": datos.get("numero", ""), "estado_pago": datos.get("estado_pago"),
                     "elementos": len(datos.get("partidas", datos.get("renglones", [])))})
    return {"documentos": docs, "pedimentos": ix.pedimentos(), "totales": ix.totales()}


@app.delete("/api/documentos/{id_}", summary="Borra un documento")
def borra_documento(id_: str, x_espacio: str | None = Header(None)):
    if not db.borrar(espacio_de(x_espacio), id_):
        raise HTTPException(404, "Ese documento no existe.")
    return {"ok": True}


@app.delete("/api/documentos", summary="Borra todos tus documentos")
def borra_todo(x_espacio: str | None = Header(None)):
    return {"borrados": db.borrar(espacio_de(x_espacio))}


def _archivo(espacio: str, id_: str) -> tuple[str, bytes]:
    r = db.contenido(espacio, id_)
    if not r:
        raise HTTPException(404, "Ese documento no existe o ya se borró.")
    return r


@app.get("/api/documentos/{id_}/archivo", summary="El documento original")
def archivo(id_: str, espacio: str = Query(..., description="Tu espacio (en la demo)"), descargar: bool = False):
    nombre, datos = _archivo(espacio_de(espacio), id_)
    tipo = "application/pdf" if nombre.lower().endswith(".pdf") else "image/jpeg" if nombre.lower().endswith((".jpg", ".jpeg")) else "image/png"
    return _descarga(datos, nombre, tipo, adjunto=descargar)


@app.get("/api/documentos/{id_}/pdf-con-texto", summary="El documento escaneado convertido en PDF en el que se puede buscar")
def con_texto(id_: str, espacio: str = Query(...)):
    if not ocr_disponible():
        raise HTTPException(503, "El OCR no está disponible en este servidor.")
    nombre, datos = _archivo(espacio_de(espacio), id_)
    base = nombre.rsplit(".", 1)[0]
    return _descarga(pdf_con_texto(nombre, datos), f"{base} (con texto).pdf", "application/pdf")


@app.get("/api/documentos/{id_}/texto", summary="Texto leído del documento")
def texto_doc(id_: str, x_espacio: str | None = Header(None)):
    t = db.texto(espacio_de(x_espacio), id_)
    if t is None:
        raise HTTPException(404, "Ese documento no existe.")
    return {"texto": t}


@app.get("/api/pedimentos/{id_}/explicado", summary="El pedimento con cada dato explicado")
def explicado(id_: str, x_espacio: str | None = Header(None)):
    ix = indice(espacio_de(x_espacio))
    d = ix.documentos.get(id_)
    if not d or d["tipo"] != "pedimento":
        raise HTTPException(404, "Ese pedimento no existe.")
    return dict(explicacion.pedimento(d["datos"]), doc_id=id_, archivo=d["nombre"], paginas=d["paginas"], ocr=bool(d["ocr_paginas"]))


@app.get("/api/buscar", summary="Busca herramientas por serie, número de parte, descripción, modelo, factura o pedimento")
def buscar(q: str = "", pais: str = "", estado: str = "", tipo: str = "", x_espacio: str | None = Header(None)):
    ix = indice(espacio_de(x_espacio))
    return {"resultados": ix.buscar(q, pais=pais, estado=estado, tipo=tipo), "totales": ix.totales()}


class Lista(BaseModel):
    texto: str = Field(..., max_length=50000)


@app.post("/api/buscar-lista", summary="Busca una lista de series o números de parte (uno por renglón)")
def buscar_lista(lista: Lista, x_espacio: str | None = Header(None)):
    return {"resultados": indice(espacio_de(x_espacio)).buscar_lista(lista.texto)}


@app.get("/api/herramientas/{clave}", summary="Todo sobre una herramienta")
def herramienta(clave: str, x_espacio: str | None = Header(None)):
    ix = indice(espacio_de(x_espacio))
    h = ix.herramienta(clave)
    if not h:
        raise HTTPException(404, "No encontré esa herramienta.")
    return {k: v for k, v in h.items() if k != "texto"} | {"resumen": ix.resumen(h)}


class Envio(BaseModel):
    claves: list[str] = Field(..., min_length=1, max_length=2000)
    pais_destino: str = ""
    clave_col: str = "modelo"
    notas: str = ""


def _herramientas(ix: Indice, claves: list[str]) -> list[dict]:
    hs = [ix.herramienta(c) for c in dict.fromkeys(claves)]
    hs = [h for h in hs if h]
    if not hs:
        raise HTTPException(404, "Ninguna de esas herramientas está cargada.")
    return hs


@app.post("/api/envio/excel", summary="Excel de revisión del envío")
def envio_excel(envio: Envio, x_espacio: str | None = Header(None)):
    ix = indice(espacio_de(x_espacio))
    contenido = excel_revision(_herramientas(ix, envio.claves), envio.pais_destino, envio.clave_col, envio.notas)
    return _descarga(contenido, f"Revision envio {envio.pais_destino or ''}".strip() + ".xlsx",
                     "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.post("/api/envio/expediente", summary="ZIP con pedimentos, facturas, fotos, otros documentos y el Excel de revisión")
async def envio_zip(request: Request, x_espacio: str | None = Header(None)):
    espacio = espacio_de(x_espacio)
    form = await request.form()
    try:
        envio = Envio(**json.loads(form.get("envio") or "{}"))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(422, "Faltan los datos del envío.") from e
    ix = indice(espacio)
    hs = _herramientas(ix, envio.claves)
    fotos, otros = [], []
    for campo, valor in form.multi_items():
        if not hasattr(valor, "read"):
            continue
        datos = await valor.read()
        if campo.startswith("foto:"):
            fotos.append((campo[5:], valor.filename or "foto.jpg", datos))
        elif campo == "otro":
            otros.append((valor.filename or "documento", datos))
    contenido = zip_expediente(hs, lambda i: _archivo(espacio, i), envio.pais_destino, envio.clave_col, fotos, otros, envio.notas)
    return _descarga(contenido, f"Expediente exportacion {envio.pais_destino or ''}".strip() + ".zip", "application/zip")


@app.get("/api/config", include_in_schema=False)
def config():
    return {"modo": MODO, "max_mb": MAX_MB, "max_ocr": MAX_OCR, "ocr": ocr_disponible(), "horas_retencion": db.HORAS_RETENCION}


@app.get("/api/salud", include_in_schema=False)
def salud():
    return {"ok": True, "ocr": ocr_disponible()}


@app.exception_handler(Exception)
async def error_general(_, exc: Exception):
    return JSONResponse({"detail": "Algo falló al procesar la solicitud. Intenta de nuevo."}, status_code=500)


@app.get("/", include_in_schema=False)
def inicio():
    return FileResponse(WEB / "index.html")


app.mount("/static", StaticFiles(directory=WEB), name="static")
