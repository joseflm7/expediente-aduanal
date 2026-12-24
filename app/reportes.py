"""Excel de revisión del envío y ZIP con el expediente de exportación."""
from __future__ import annotations

import io
import re
import zipfile
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

from .catalogos import nombre_pais

AZUL = "1F4E79"
ESTADOS = {"lista": "Lista (pedimento pagado y factura)", "falta_factura": "Falta la factura", "sin_pagar": "Pedimento SIN PAGAR",
           "pago_dudoso": "Revisar el pago", "sin_pedimento": "Sin pedimento"}
COLOR_ESTADO = {"lista": "D4EDDA", "falta_factura": "FFF3CD", "sin_pagar": "F8D7DA", "pago_dudoso": "FFF3CD", "sin_pedimento": "F8D7DA"}
CLAVES = {"modelo": "Modelo", "iadc": "Código IADC", "parte": "Número de parte", "ninguna": None}


def limpio(t: str, largo: int = 60) -> str:
    t = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", str(t or "")).strip()
    return re.sub(r"\s+", " ", t)[:largo] or "sin-nombre"


def _clave(h: dict, clave_col: str) -> str:
    b = h["barrena"] or {}
    if clave_col == "modelo":
        return (b.get("modelo") or {}).get("codigo", "")
    if clave_col == "iadc":
        return (b.get("iadc") or {}).get("codigo", "")
    if clave_col == "parte":
        return h["parte"]
    return ""


def excel_revision(herramientas: list[dict], pais_destino: str = "", clave_col: str = "modelo", notas: str = "") -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Revisión del envío"
    ws.sheet_view.showGridLines = False
    ws["A1"] = "Revisión de documentos para exportación"
    ws["A1"].font = Font(size=15, bold=True, color=AZUL)
    ws["A2"] = (f"Destino: {nombre_pais(pais_destino) or '—'} · {len(herramientas)} herramientas · "
                f"generado el {datetime.now().strftime('%d/%m/%Y %H:%M')}")
    ws["A2"].font = Font(color="666666")
    if notas:
        ws["A3"] = notas
    etiqueta_clave = CLAVES.get(clave_col)
    columnas = ["#", "Número de serie", "Número de parte"] + ([f"Número clave ({etiqueta_clave})"] if etiqueta_clave else []) + [
        "Descripción", "Número de factura", "Número de pedimento", "Fecha de pago", "País de origen", "HTC (fracción MX)", "NICO",
        "HTS en factura", "Estado", "Alertas"]
    fila0 = 5
    for j, c in enumerate(columnas, start=1):
        ws.cell(fila0, j, c)
    for i, h in enumerate(herramientas, start=1):
        ped = h["pedimento"] or (h["pedimentos"][0] if h["pedimentos"] else {})
        de = h["datos_envio"]
        alertas = " | ".join(r["texto"] for r in h["revisiones"] if r["nivel"] in ("error", "advertencia"))
        valores = [i, h["serie"], h["parte"]] + ([_clave(h, clave_col)] if etiqueta_clave else []) + [
            h["descripcion"], (h["factura"] or {}).get("numero", ""), ped.get("numero", ""), ped.get("fecha_pago", ""),
            nombre_pais(de["pais_origen"]), de["htc_mx"], de["nico"], de["hts_factura"], ESTADOS.get(h["estado"], h["estado"]), alertas]
        for j, v in enumerate(valores, start=1):
            celda = ws.cell(fila0 + i, j, v)
            celda.alignment = Alignment(vertical="top", wrap_text=columnas[j - 1] in ("Descripción", "Alertas"))
        ws.cell(fila0 + i, columnas.index("Estado") + 1).fill = PatternFill("solid", fgColor=COLOR_ESTADO.get(h["estado"], "FFFFFF"))
    if herramientas:
        t = Table(displayName="Envio", ref=f"A{fila0}:{get_column_letter(len(columnas))}{fila0 + len(herramientas)}")
        t.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
        ws.add_table(t)
    anchos = {"#": 5, "Descripción": 44, "Alertas": 60, "Número de pedimento": 21, "Estado": 30, "País de origen": 20}
    for j, c in enumerate(columnas, start=1):
        ws.column_dimensions[get_column_letter(j)].width = anchos.get(c, max(12, len(c) + 2))
    ws.freeze_panes = ws.cell(fila0 + 1, 3)

    w2 = wb.create_sheet("Revisiones")
    w2.append(["Número de serie", "Nivel", "Qué revisar"])
    for h in herramientas:
        for r in h["revisiones"]:
            w2.append([h["serie"], r["nivel"], r["texto"]])
    w2.column_dimensions["A"].width = 18
    w2.column_dimensions["B"].width = 13
    w2.column_dimensions["C"].width = 120
    for c in w2[1]:
        c.font = Font(bold=True)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def zip_expediente(herramientas: list[dict], obtener_archivo, pais_destino: str, clave_col: str,
                   fotos: list[tuple[str, str, bytes]], otros: list[tuple[str, bytes]], notas: str = "") -> bytes:
    """obtener_archivo(doc_id) -> (nombre, bytes). fotos: (serie, nombre, bytes). otros: (nombre, bytes)."""
    buf = io.BytesIO()
    usados: set[str] = set()

    def escribe(z, ruta, datos):
        base, punto, ext = ruta.rpartition(".")
        candidato, n = ruta, 2
        while candidato.lower() in usados:
            candidato = f"{base} ({n}).{ext}" if punto else f"{ruta} ({n})"
            n += 1
        usados.add(candidato.lower())
        z.writestr(candidato, datos)

    incluidos: set[str] = set()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("Revision_del_envio.xlsx", excel_revision(herramientas, pais_destino, clave_col, notas))
        for h in herramientas:
            ped = h["pedimento"]
            if ped and ped["doc_id"] not in incluidos:
                nombre, datos = obtener_archivo(ped["doc_id"])
                ext = nombre.rsplit(".", 1)[-1].lower()
                escribe(z, f"Pedimentos/Pedimento {limpio(ped['numero'])}.{ext}", datos)
                incluidos.add(ped["doc_id"])
            fac = h["factura"]
            if fac and fac["doc_id"] not in incluidos:
                nombre, datos = obtener_archivo(fac["doc_id"])
                ext = nombre.rsplit(".", 1)[-1].lower()
                escribe(z, f"Facturas/Factura {limpio(fac['numero'])}.{ext}", datos)
                incluidos.add(fac["doc_id"])
        for serie, nombre, datos in fotos:
            escribe(z, f"Fotos/{limpio(serie, 30)}/{limpio(nombre, 80)}", datos)
        for nombre, datos in otros:
            escribe(z, f"Otros documentos/{limpio(nombre, 80)}", datos)
    return buf.getvalue()
