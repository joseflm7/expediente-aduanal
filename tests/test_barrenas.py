from app.barrenas import analiza, medida, medida_texto


def test_medidas_equivalentes():
    for t in ["BARRENA 8 1/2 IN", "barrena 8-1/2\"", "8.5 IN", "8½\""]:
        assert medida(t) == 8.5, t
    assert medida("8.5 pdc", suelta=True) == 8.5
    assert medida("AMPLIADOR 8 1/2 X 9 7/8 IN") == 8.5
    assert medida_texto(12.25) == '12 1/4"'


def test_codigo_iadc_y_modelo():
    a = analiza("BARRENA PDC 8 1/2 IN MOD XD616 IADC M323")
    assert a["tipo"] == "Barrena PDC"
    assert a["iadc"]["codigo"] == "M323" and "matriz" in a["iadc"]["explicacion"]
    assert a["modelo"] == {"codigo": "XD616", "aletas": 6, "cortador_mm": 16,
                           "explicacion": "según la nomenclatura común de fabricantes: 6 aletas y cortadores de 16 mm"}
    conos = analiza("BARRENA TRICONICA 17 1/2 IN IADC 437X")
    assert conos["tipo"] == "Barrena tricónica" and conos["iadc"]["tipo"] == "conos"
