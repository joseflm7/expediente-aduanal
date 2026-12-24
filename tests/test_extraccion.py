import json
from pathlib import Path

import pytest

from app.extraccion import clasifica, clave_difusa, factura, limpia_id, pedimento, ruta_factura
from app.lectura import leer, ocr_disponible

EJEMPLO = Path(__file__).resolve().parent.parent / "datos_ejemplo"


def _doc(nombre):
    p = next(EJEMPLO.glob(f"*/{nombre}"))
    return leer(p.name, p.read_bytes()).texto


def test_identificadores_resistentes_al_ocr():
    assert clave_difusa("IT88213") == clave_difusa("1T88213") == clave_difusa("[T88213")
    assert limpia_id("[T88214") == "IT88214"
    assert limpia_id("1TMX970405") == "ITMX970405"
    assert ruta_factura("USMX457930") == {"desde": "USA", "hacia": "MEX", "prefijo": "USMX"}
    assert ruta_factura("1435546") is None


def test_pedimento_con_texto():
    t = _doc("pedimento_6004521.pdf")
    assert clasifica(t) == "pedimento"
    p = pedimento(t)
    assert p["numero"] == "26 43 3812 6004521"
    assert p["clave"] == "IN" and p["aduana"] == "430" and p["estado_pago"] == "pagado"
    assert [f["numero"] for f in p["facturas"]] == ["USMX457930", "USMX457988"]
    assert [x["serie"] for x in p["partidas"]] == ["JF7842", "JF7843", "JF8110", "JR2207", "JC5531"]
    primera = p["partidas"][0]
    assert primera["fraccion"] == "82071991" and primera["nico"] == "05" and primera["pais_od"] == "USA"
    assert primera["factura"] == "USMX457930" and primera["parte"] == "100-2245"


def test_pedimento_sin_pagar():
    p = pedimento(_doc("pedimento_6005608_SIN_PAGAR.pdf"))
    assert p["estado_pago"] == "sin_pagar" and not p["fecha_pago"]


def test_pedimento_largo():
    p = pedimento(_doc("pedimento_6006044_40_partidas.pdf"))
    assert len(p["partidas"]) == 40
    assert max(x["hoja"] for x in p["partidas"]) > 1


@pytest.mark.skipif(not ocr_disponible(), reason="Tesseract no está instalado")
def test_pedimento_escaneado_con_ocr():
    p = pedimento(_doc("pedimento_6004893_escaneado.pdf"))
    assert p["numero"] == "26 43 3812 6004893" and p["estado_pago"] == "pagado"
    assert {clave_difusa(x["serie"]) for x in p["partidas"]} == {clave_difusa(s) for s in ["IT88213", "IT88214", "IT90551", "IT88301"]}
    assert p["partidas"][3]["pais_od"] == "DEU"


@pytest.mark.skipif(not ocr_disponible(), reason="Tesseract no está instalado")
def test_factura_en_foto():
    f = factura(_doc("factura_NOMX310877_foto.jpg"))
    assert f["numero"] == "NOMX310877"
    assert [r["serie"] for r in f["renglones"]] == ["NO5530", "NO5531", "NO6012"]


def test_factura_y_pais_de_origen():
    f = factura(_doc("factura_USMX458410.pdf"))
    assert f["ruta"]["desde"] == "USA"
    assert {r["pais_origen"] for r in f["renglones"]} == {"CHN"}


def test_cache_de_ejemplo_actualizado():
    """Si cambian los documentos de ejemplo hay que volver a correr scripts/precalcular.py."""
    import hashlib
    cache = json.loads((EJEMPLO / "cache.json").read_text(encoding="utf-8"))
    for p in EJEMPLO.glob("*/*"):
        assert hashlib.sha256(p.read_bytes()).hexdigest() in cache, p.name
