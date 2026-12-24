import io
import json
import uuid
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.lectura import ocr_disponible
from app.main import app

cliente = TestClient(app)
EJEMPLO = Path(__file__).resolve().parent.parent / "datos_ejemplo"


@pytest.fixture()
def esp():
    h = {"X-Espacio": uuid.uuid4().hex}
    cliente.post("/api/ejemplo", headers=h)
    return h


def test_ejemplo_y_totales(esp):
    t = cliente.get("/api/buscar", headers=esp).json()["totales"]
    assert t["pedimentos"] == 8 and t["facturas"] == 12
    assert t["estados"] == {"lista": 58, "sin_pagar": 2, "sin_pedimento": 1}


def test_busquedas(esp):
    def series(q):
        return [r["serie"] for r in cliente.get("/api/buscar", params={"q": q}, headers=esp).json()["resultados"]]
    assert series("JF7842")[0] == "JF7842"
    assert series("jf7824")[:2] == ["JF7842", "JF7843"]          # error de dedo
    assert set(series("100-2245")) >= {"JF7842", "JF7843"}       # número de parte
    assert series("USMX457930") == ["JF7842", "JF7843", "JF8110"]  # factura
    assert len(series("26 43 3812 6005170")) == 4                 # pedimento
    assert "IT90551" in series("ampliador")
    assert all(s.startswith(("IT",)) for s in series("italia"))
    assert len(series("barrena 8½ PDC")) == len(series("8.5 pdc")) > 10


def test_ficha_con_revisiones(esp):
    h = cliente.get("/api/herramientas/IT88301", headers=esp).json()
    assert h["datos_envio"]["pais_origen"] == "DEU" and h["datos_envio"]["htc_mx"] == "8207.19.91"
    assert any("no coincide" in r["texto"] for r in h["revisiones"])
    sin_pagar = cliente.get("/api/herramientas/JF9300", headers=esp).json()
    assert sin_pagar["estado"] == "sin_pagar"
    doble = cliente.get("/api/herramientas/JF9001", headers=esp).json()
    assert doble["pedimento"]["numero"] == "26 43 3812 6005611"     # se elige el pagado
    assert any("SIN PAGAR" in r["texto"] for r in doble["revisiones"])
    falta = cliente.get("/api/herramientas/JF9150", headers=esp).json()
    assert any(r["nivel"] == "error" and "NO aparece" in r["texto"] for r in falta["revisiones"])


def test_lista_pegada(esp):
    r = cliente.post("/api/buscar-lista", json={"texto": "JF7842\nNOEXISTE1\n100-2245"}, headers=esp).json()["resultados"]
    assert [x["resultado"] for x in r] == ["encontrada", "no_encontrada", "varias"]


def test_pedimento_explicado(esp):
    docs = cliente.get("/api/documentos", headers=esp).json()
    ped = next(p for p in docs["pedimentos"] if p["numero"].endswith("6004521"))
    e = cliente.get(f"/api/pedimentos/{ped['doc_id']}/explicado", headers=esp).json()
    clave = next(c for c in e["encabezado"] if c["campo"].startswith("Clave de pedimento"))
    assert "IMMEX" in clave["significa"]
    assert "Veracruz" in e["encabezado"][0]["significa"]
    assert e["partidas"][0]["campos"][1]["campo"] == "Fracción arancelaria (HTC)"


def test_excel_y_expediente(esp):
    from openpyxl import load_workbook
    claves = ["JF7842", "IT88301", "JF9300"]
    x = cliente.post("/api/envio/excel", json={"claves": claves, "pais_destino": "VEN", "clave_col": "iadc"}, headers=esp)
    ws = load_workbook(io.BytesIO(x.content))["Revisión del envío"]
    encabezados = [c.value for c in ws[5]]
    assert "Número clave (Código IADC)" in encabezados and "HTC (fracción MX)" in encabezados
    assert ws.max_row == 5 + 3
    z = cliente.post("/api/envio/expediente", headers=esp,
                     data={"envio": json.dumps({"claves": claves, "pais_destino": "VEN"})},
                     files=[("foto:JF7842", ("frente.jpg", b"x", "image/jpeg")), ("otro", ("TCC.pdf", b"%PDF", "application/pdf"))])
    nombres = zipfile.ZipFile(io.BytesIO(z.content)).namelist()
    assert "Revision_del_envio.xlsx" in nombres and "Fotos/JF7842/frente.jpg" in nombres and "Otros documentos/TCC.pdf" in nombres
    assert sum(n.startswith("Pedimentos/") for n in nombres) == 2       # el sin pagar no se incluye


def test_espacios_separados(esp):
    otro = {"X-Espacio": uuid.uuid4().hex}
    assert cliente.get("/api/buscar", headers=otro).json()["totales"]["herramientas"] == 0
    assert cliente.get("/api/buscar", headers={"X-Espacio": "nope"}).status_code == 400
    assert cliente.get("/api/herramientas/JF7842", headers=otro).status_code == 404


def test_subir_repetido_y_borrar(esp):
    p = EJEMPLO / "facturas" / "factura_USMX457930.pdf"
    r = cliente.post("/api/documentos", headers=esp, files=[("archivos", (p.name, p.read_bytes(), "application/pdf"))]).json()
    assert r["resultados"][0]["estado"] == "repetido"
    assert cliente.delete("/api/documentos", headers=esp).json()["borrados"] == 20


@pytest.mark.skipif(not ocr_disponible(), reason="Tesseract no está instalado")
def test_subir_escaneado_lee_con_ocr():
    h = {"X-Espacio": uuid.uuid4().hex}
    p = EJEMPLO / "pedimentos" / "pedimento_6005902_escaneado.pdf"
    r = cliente.post("/api/documentos", headers=h, files=[("archivos", (p.name, p.read_bytes(), "application/pdf"))]).json()
    assert r["resultados"][0]["tipo"] == "pedimento" and r["resultados"][0]["ocr_paginas"] == 1
    assert cliente.get("/api/herramientas/GB3307", headers=h).json()["datos_envio"]["pais_origen"] == "GBR"
