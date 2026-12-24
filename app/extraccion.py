"""Convierte el texto de un pedimento o de una factura en datos ordenados.

Las expresiones están hechas para tolerar los errores típicos del OCR (I↔1, O↔0, S↔5, corchetes en lugar
de la letra I…). Cuando un dato no se encuentra, queda vacío y el panel lo marca para revisar a mano.
"""
from __future__ import annotations

import re

from .barrenas import analiza, normaliza
from .catalogos import CLAVES_PEDIMENTO, ISO2_A_ISO3

HOJA = re.compile(r"<<<HOJA (\d+)>>>")
RFC = r"[A-ZÑ&]{3,4}\d{6}[A-Z0-9]{3}"
FECHA = r"\d{2}/\d{2}/\d{4}"
NUM = r"[\d,]+(?:\.\d+)?"

# Letras y números que el OCR suele confundir: se usan para comparar identificadores
_CONFUSIONES = str.maketrans({"O": "0", "Q": "0", "D": "0", "I": "1", "L": "1", "|": "1", "[": "1", "]": "1", "!": "1",
                              "S": "5", "B": "8", "Z": "2", "G": "6"})


def clave_difusa(texto: str) -> str:
    """Forma 'resistente al OCR' de un identificador: sin espacios ni guiones y con las letras confusas unificadas."""
    t = re.sub(r"[\s\-_./]", "", normaliza(texto or ""))
    return t.translate(_CONFUSIONES)


def limpia_id(texto: str) -> str:
    """Quita basura del OCR alrededor de un identificador (corchetes, guiones bajos, puntos finales)."""
    t = (texto or "").strip().strip("_.,;:|")
    t = re.sub(r"^[\[\]|!]", "I", t)        # [T88214 → IT88214
    t = re.sub(r"^[1l](T[A-Z]{2}\d)", r"I\1", t)   # 1TMX970405 → ITMX970405
    return t


def _clave_pedimento(c: str) -> str:
    """El OCR a veces lee A1 como AT o AI: si la clave no existe pero corrigiendo números sí, se corrige."""
    c = (c or "").upper()
    if c in CLAVES_PEDIMENTO or not c:
        return c
    corregida = c[0] + c[1:].translate(str.maketrans({"T": "1", "I": "1", "L": "1", "O": "0"}))
    return corregida if corregida in CLAVES_PEDIMENTO else c


def _num(t: str | None) -> float | None:
    if not t:
        return None
    t = t.replace("$", "5").replace(",", "")
    try:
        return float(t)
    except ValueError:
        return None


def fecha_limpia(token: str) -> str:
    """Convierte fechas como 03/08/2020, 03/08/20, 03//0/8/20 o 01/10/7120 (OCR leyó // como /1) a dd/mm/aaaa."""
    from datetime import date
    from itertools import combinations
    d = re.sub(r"\D", "", _digitos(token or ""))

    def valida(x: str) -> str:
        if len(x) == 6:
            x = x[:4] + "20" + x[4:]
        if len(x) != 8:
            return ""
        try:
            f = date(int(x[4:]), int(x[2:4]), int(x[:2]))
        except ValueError:
            return ""
        return f.strftime("%d/%m/%Y") if 1990 <= f.year <= 2100 else ""

    if valida(d):
        return valida(d)
    unos = [i for i, c in enumerate(d) if c == "1"]
    for n in (1, 2):
        for quita in combinations(unos, n):
            v = valida("".join(c for i, c in enumerate(d) if i not in quita))
            if v:
                return v
    return ""


def _fecha_de(etiqueta: str, texto: str) -> str:
    for m in re.finditer(etiqueta + r"\s*:?\s*([0-9OIl][0-9OIl/]{5,11})", texto, re.I):
        f = fecha_limpia(m.group(1))
        if f:
            return f
    return ""


def _busca(patron: str, texto: str, grupo: int = 1, flags=re.I) -> str:
    m = re.search(patron, texto, flags)
    return m.group(grupo).strip() if m else ""


def clasifica(texto: str) -> str:
    t = normaliza(texto)
    puntos_ped = sum(k in t for k in ("PEDIMENTO", "FRACCION", "ADUANA", "CVE. PEDIMENTO", "CUADRO DE LIQUIDACION", "PARTIDAS"))
    puntos_fac = sum(k in t for k in ("INVOICE", "FACTURA COMERCIAL", "COMMERCIAL", "SHIPPER", "CONSIGNEE", "SERIAL", "COUNTRY OF ORIGIN"))
    if puntos_ped >= 2 and puntos_ped >= puntos_fac:
        return "pedimento"
    if puntos_fac >= 1 or "FACTURA" in t:
        return "factura"
    return "otro"


def _hoja_de(texto: str, pos: int) -> int:
    hojas = [(m.start(), int(m.group(1))) for m in HOJA.finditer(texto)]
    actual = 1
    for inicio, n in hojas:
        if inicio <= pos:
            actual = n
    return actual


# ------------------------------------------------------------------ pedimento
_PARTIDA = re.compile(
    r"^\s*(\d{1,4})\s+([0-9OIlSB]{8})\s+([0-9OI]{1,2})\s+([0-9OI])\s+([0-9OI])\s+([0-9OI]{1,2})\s+(" + NUM + r")\s+"
    r"([0-9OI]{1,2})\s+(" + NUM + r")\s+([A-Z]{3})\s+([A-Z]{3})\s*$", re.M)
_SERIE = re.compile(r"(?:NUM\.?\s*(?:DE\s*)?SERIE|N[OUÚ]M\.?\s*SERIE|S/N|SERIAL(?:\s*N[O0]\.?)?)\s*:?\s*([A-Z0-9\[\]|][A-Z0-9\-]{2,})", re.I)
_PARTE = re.compile(r"(?:NUM\.?\s*(?:DE\s*)?PARTE|N[OUÚ]M\.?\s*PARTE|P/N|PART\s*N[O0]\.?)\s*:?\s*([A-Z0-9\[\]|][A-Z0-9\-]{2,})", re.I)
_FACT_PARTIDA = re.compile(r"FACTURA\s*:?\s*([A-Z0-9\[\]|][A-Z0-9\-]{3,})", re.I)


def _digitos(t: str) -> str:
    return t.translate(str.maketrans({"O": "0", "I": "1", "l": "1", "S": "5", "B": "8"}))


def pedimento(texto: str) -> dict:
    t = texto
    p: dict = {}
    # El número viene en el encabezado de cada hoja: se vota carácter por carácter entre todas las lecturas,
    # así una hoja (o un dígito) mal leído por el OCR no lo arruina
    d_ = r"[0-9OIlSB/,]"
    lecturas = [re.sub(r"\s+", "", _digitos(m.group(1)).replace("/", "7").replace(",", "7")) for m in re.finditer(
        r"N\W?[UÚ]M\W*\s*PE\w{0,2}M\w{0,3}NTO\s*:?\s*(" + d_ + r"{2}\s*" + d_ + r"{2}\s*" + d_ + r"{4}\s*" + d_ + r"{7})", t, re.I)]
    lecturas = [x for x in lecturas if len(x) == 15]
    if lecturas:
        from collections import Counter
        votos, acuerdo = [], 1.0
        for i in range(15):
            digitos = [x[i] for x in lecturas if x[i].isdigit()]
            if digitos:
                ganador, cuenta = Counter(digitos).most_common(1)[0]
                acuerdo = min(acuerdo, cuenta / len(digitos))
                votos.append(ganador)
            else:
                votos.append("?")
        n = "".join(votos)
        fmt = lambda x: f"{x[:2]} {x[2:4]} {x[4:8]} {x[8:]}"  # noqa: E731
        p["numero"] = fmt(n) if "?" not in n else ""
        if len(lecturas) >= 2 and acuerdo < 0.8:
            otras = [fmt(x) for x, _ in Counter(lecturas).most_common(4) if fmt(x) != p["numero"]][:3]
            p["numero_dudoso"] = (f"El número de pedimento no se leyó igual en todas las hojas (también salió {', '.join(otras)}). "
                                  "Confírmalo en el original.")
    else:
        p["numero"] = ""
    p["tipo_operacion"] = _busca(r"T\.?\s*OPER\s*:?\s*(IMP|EXP|[12])\b", t).upper()
    p["clave"] = _clave_pedimento(_busca(r"CVE\.?\s*PEDIMENTO\s*:?\s*([A-Z0-9]{2})", t))
    p["regimen"] = _busca(r"REGIMEN\s*:?\s*([A-Z]{3})", t).upper()
    p["destino"] = _busca(r"DESTINO\s*:?\s*(\d)", t)
    p["tipo_cambio"] = _num(_busca(r"TIPO\s*(?:DE\s*)?CAMBIO\s*:?\s*([\d.,]+)", t))
    p["aduana"] = _busca(r"ADUANA\s*E\s*/\s*S\s*:?\s*(\d{2,3})", t)
    p["medio"] = _busca(r"ENTRADA\s*/\s*SALIDA\s*:?\s*(\d{1,2})", t)
    p["valor_dolares"] = _num(_busca(r"VALOR\s*D[OÓ]LARES\s*:?\s*(" + NUM + ")", t))
    p["valor_aduana"] = _num(_busca(r"VALOR\s*ADUANA\s*:?\s*(" + NUM + ")", t))
    p["importador_rfc"] = _busca(r"RFC\s*:?\s*(" + RFC + ")", t)
    p["importador"] = _busca(r"RAZ[OÓ]N\s*SOCIAL\s*:?\s*(.+)", t)
    p["importador"] = re.sub(r"^CURP\s*:?\s*[A-Z0-9]{18}\s*", "", p["importador"], flags=re.I)
    p["fecha_entrada"] = _fecha_de(r"ENTRADA", t)
    p["fecha_pago"] = _fecha_de(r"(?<!DE )PAGO", t) or _fecha_de(r"FECHA\s*DE\s*PAGO", t)
    p["proveedor_id"] = _busca(r"ID\.?\s*FISCAL\s*:?\s*([A-Z0-9\-]*\d[A-Z0-9\-]*)", t)
    p["proveedor"] = _busca(r"ID\.?\s*FISCAL.*?NOMBRE\s*:?\s*(.+?)(?:\s+VINCULACI[OÓ]N|\s+DOMICILIO|$)", t, flags=re.I | re.M)
    if not p["proveedor_id"] or p["proveedor"].upper().startswith((",", "DENOMINACION")):
        # Formato en tabla: encabezados en un renglón y los datos en el siguiente
        m = re.search(r"ID\.?\s*FISCAL[^\n]*\n\s*([A-Z0-9\-]*\d[A-Z0-9\-]*)\s+(.+)", t, re.I)
        if m:
            p["proveedor_id"] = m.group(1)
            nombre = re.match(r"(.+?\b(?:LLC|INC|LTD|CORP|CORPORATION|GMBH|S\.?\s?A\.?(?:\s*DE\s*C\.?\s?V\.?)?|S\.?\s?R\.?\s?L\.?|S\.?\s?P\.?\s?A\.?|AS|PLC|CO)\b\.?)", m.group(2), re.I)
            p["proveedor"] = (nombre.group(1) if nombre else m.group(2)).strip()
    p["vinculacion"] = _busca(r"VINCULACI[OÓ]N\s*:?\s*(SI|NO|[01])\b", t).upper()
    p["guia"] = _busca(r"GU[IÍ]A\s*/?\s*ORDEN\s*EMBARQUE\)?\s*:?\s*([A-Z0-9\-]+)", t)
    p["contenedor"] = _busca(r"CONTENEDOR\s*:?\s*([A-Z]{4}\d{6,7})", t)
    p["agente"] = _busca(r"RAZ\.?\s*SOC\.?\s*:?\s*(.+?)\s+RFC", t)
    if p["agente"].upper().startswith("FALTA"):
        p["agente"] = "FALTA"
    p["patente"] = _busca(r"PATENTE(?:\s*O\s*AUTORIZACI[OÓ]N)?\s*:?\s*(\d{4})", t)

    # Pago: fecha de pago + datos del banco
    senales = [s for s in ("PAGO ELECTRONICO", "OPERACION BANCARIA", "LINEA DE CAPTURA", "BANCO:") if s in normaliza(t)]
    p["pago"] = {"fecha": p["fecha_pago"], "senales": senales,
                 "banco": _busca(r"BANCO\s*:?\s*([A-Z][A-Z .,]+?)(?:\s{2,}|\s+FECHA|$)", t, flags=re.I | re.M),
                 "operacion": _busca(r"OPERACI[OÓ]N\s*BANCARIA\s*:?\s*(\d+)", t),
                 "linea_captura": _busca(r"L[IÍ]NEA\s*DE\s*CAPTURA\s*:?\s*([A-Z0-9]+)", t)}
    # Cuadro de liquidación
    liq = []
    for m in re.finditer(r"^\s*(DTA|IVA\s*PRV|IVA|IGI|IGE|PRV|IEPS)\s+(\d{1,2})\s+(" + NUM + r")", t, re.M):
        liq.append({"concepto": re.sub(r"\s+", " ", m.group(1)), "fp": m.group(2), "importe": _num(m.group(3))})
    p["liquidacion"] = liq
    p["total_efectivo"] = _num(_busca(r"EFECTIVO\s*:?\s*(" + NUM + ")", t))
    p["total"] = _num(_busca(r"TOTAL\s*:?\s*(" + NUM + ")", t))

    # ¿Está pagado? Se necesita fecha de pago y la certificación del banco. Además se buscan señales de que
    # el documento es un borrador: la palabra PROFORMA, total en cero con impuestos calculados o sin firma.
    n = normaliza(t)
    motivos = []
    if re.search(r"\bPRO\s*-?\s*FORMA\b", n):
        motivos.append("Dice PROFORMA: es un borrador, no el pedimento pagado.")
    if not senales:
        motivos.append("No trae la certificación del banco (sello de pago).")
    if not p["fecha_pago"]:
        motivos.append("No tiene fecha de pago.")
    if p["total"] == 0 and any((l["importe"] or 0) > 0 for l in liq):
        motivos.append("El total pagado es 0 aunque tiene impuestos calculados.")
    if re.search(r"FIRMA\s*ELECTRONICA\s*AVANZADA\s*:?\s*FALTA", n):
        motivos.append("Le falta la firma electrónica del agente aduanal.")
    if re.search(r"ACUSE\s*ELECTRONICO.*?VALIDACION\s*:?\s*(?:[-—–_.]+|\s*$)", n, re.S) and not re.search(r"VALIDACION\s*:?\s*[A-Z0-9]{8}", n):
        motivos.append("No tiene acuse electrónico de validación.")
    p["pago"]["motivos"] = motivos
    borrador = motivos and motivos[0].startswith("Dice PROFORMA")
    if borrador:
        p["estado_pago"] = "sin_pagar"
    elif p["fecha_pago"] and senales:
        p["estado_pago"] = "pagado"
    elif len(senales) >= 2 and not p["fecha_pago"]:
        # Se ve el sello del banco pero no se alcanzó a leer la fecha (OCR): no se da por pagado ni por no pagado
        p["estado_pago"] = "dudoso"
        p["pago"]["motivos"] = ["Trae datos del banco pero no se pudo leer la fecha de pago: revísalo en el original."]
    elif not p["fecha_pago"] or len(motivos) >= 3:
        p["estado_pago"] = "sin_pagar"
    else:
        p["estado_pago"] = "dudoso"

    # Facturas que ampara
    facturas = []
    for m in re.finditer(r"^\s*([A-Z0-9\[\]|][A-Z0-9\-]{3,})\s+(" + FECHA + r")\s+([A-Z]{3})\s+([A-Z]{3})\s+(" + NUM + r")\s+([\d.]+)\s+(" + NUM + r")\s*$", t, re.M):
        facturas.append({"numero": limpia_id(m.group(1)), "fecha": m.group(2), "incoterm": m.group(3), "moneda": m.group(4),
                         "valor_moneda": _num(m.group(5)), "factor": _num(m.group(6)), "valor_dolares": _num(m.group(7))})
    p["facturas"] = facturas

    # Partidas. Se buscan los renglones de partida con reglas tolerantes al OCR y, además, cada "NUM. SERIE":
    # si el renglón de una partida salió ilegible, la serie no se pierde (se rescata con lo que haya alrededor).
    partidas = []
    renglones = _renglones_partida(t)
    series = list(_SERIE.finditer(t))
    usadas: set[int] = set()
    for i, (ini_r, fin_r, campos) in enumerate(renglones):
        fin = renglones[i + 1][0] if i + 1 < len(renglones) else len(t)
        propias = [k for k, m in enumerate(series) if fin_r <= m.start() < fin]
        corte = series[propias[1]].start() if len(propias) > 1 else fin
        corte = t.rfind("\n", fin_r, corte) if len(propias) > 1 else corte
        if propias:
            usadas.add(propias[0])
        partidas.append(_partida(t, ini_r, t[fin_r:max(corte, fin_r)], campos))
    # Series sin renglón de partida legible
    inicio_partidas = max(0, t.upper().find("PARTIDAS"))
    for k, m in enumerate(series):
        if k in usadas or m.start() < inicio_partidas:
            continue
        previa = series[k - 1].end() if k else inicio_partidas
        previa = max(previa, max((r[1] for r in renglones if r[1] <= m.start()), default=0))
        segmento = t[t.find("\n", previa) + 1 if t.find("\n", previa) != -1 else previa: t.find("\n", m.end()) if t.find("\n", m.end()) != -1 else len(t)]
        campos = _renglon_suelto(segmento)
        partidas.append(_partida(t, m.start(), segmento, campos, rescatada=True))
    partidas.sort(key=lambda x: x["_pos"])
    # La factura de cada partida debe ser una de las que declara el pedimento: si el OCR cambió un carácter, se corrige
    declaradas = [f["numero"] for f in facturas]
    for x in partidas:
        if x["factura"] and x["factura"] not in declaradas:
            parecidas = [d for d in declaradas if _un_cambio(clave_difusa(x["factura"]), clave_difusa(d))]
            if len(parecidas) == 1:
                x["factura"] = parecidas[0]
    anterior = 0
    for x in partidas:
        x.pop("_pos")
        if not x.get("sec"):
            x["sec"] = anterior + 1      # partida rescatada: se numera después de la anterior
        anterior = x["sec"]
    p["partidas"] = partidas
    return p


# ------------------------------------------------------------------ partidas tolerantes al OCR
_BASURA = re.compile(r"[‘’'\"“”¡!\[\]´`°«»;_~]")
_A_DIGITO = str.maketrans({"O": "0", "o": "0", "Q": "0", "D": "0", "I": "1", "l": "1", "|": "1", "i": "1",
                           "S": "5", "s": "5", "B": "8", "Z": "2", "z": "2", "G": "6", "g": "9"})


def _pais(token: str) -> str:
    """'USA', 'USA.', 'LISA' (U leída como LI), 'U5A' → 'USA'. Solo devuelve códigos del catálogo."""
    from .catalogos import PAISES
    s = re.sub(r"[^A-Za-z0-9]", "", token or "").upper().replace("LI", "U").replace("5", "S").replace("0", "O").replace("1", "I")
    if s in PAISES:
        return s
    if len(s) in (3, 4):
        cerca = [c for c in PAISES if len(s) == 3 and sum(a != b for a, b in zip(s, c)) == 1]
        if len(s) == 4:
            cerca = [c for c in PAISES if c in (s[1:], s[:3])]
        if len(cerca) == 1:
            return cerca[0]
    return ""


def _renglon(linea: str) -> dict | None:
    """Renglón de partida: SEC FRACCIÓN NICO VINC MET.VAL UMC CANT UMT CANT P.V/C P.O/D (con errores de OCR)."""
    toks = _BASURA.sub(" ", linea).split()
    if len(toks) < 4 or not re.fullmatch(r"\d{1,4}", toks[0].translate(_A_DIGITO)):
        return None
    fr = toks[1].translate(_A_DIGITO).replace(".", "")
    if not re.fullmatch(r"\d{8}", fr) or not 1 <= int(fr[:2]) <= 98:
        return None
    paises = [(i, _pais(x)) for i, x in enumerate(toks) if i >= 2 and _pais(x)]
    if not paises:
        return None
    medio = [x.translate(_A_DIGITO).replace(",", ".") for x in toks[2:paises[0][0]]]
    medio = [x for x in medio if re.fullmatch(r"\d+(?:\.\d+)?", x)]
    c = {"sec": int(toks[0].translate(_A_DIGITO)), "fraccion": fr, "nico": "", "vinculacion": "", "metodo_valoracion": "",
         "umc": "", "cantidad_umc": None, "umt": "", "cantidad_umt": None,
         "pais_vc": paises[-2][1] if len(paises) > 1 else "", "pais_od": paises[-1][1]}
    if len(medio) == 7:
        c.update(nico=medio[0], vinculacion=medio[1], metodo_valoracion=medio[2], umc=medio[3], cantidad_umc=_num(medio[4]),
                 umt=medio[5], cantidad_umt=_num(medio[6]))
    elif medio and len(medio[0]) <= 2:
        c["nico"] = medio[0]
    return c


def _un_cambio(a: str, b: str) -> bool:
    """True si a y b son iguales o difieren en un solo carácter (cambiado, sobrante o faltante)."""
    if a == b:
        return True
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) == 1
    corto, largo = sorted((a, b), key=len)
    return any(largo[:i] + largo[i + 1:] == corto for i in range(len(largo)))


def _renglones_partida(t: str) -> list[tuple[int, int, dict]]:
    salida = []
    pos = 0
    for linea in t.splitlines(keepends=True):
        c = _renglon(linea)
        if c:
            salida.append((pos, pos + len(linea.rstrip("\n")), c))
        pos += len(linea)
    return salida


def _renglon_suelto(segmento: str) -> dict:
    """Cuando el renglón no se pudo leer completo: rescata la fracción y los países que se alcancen a ver."""
    c = {"sec": None, "fraccion": "", "nico": "", "vinculacion": "", "metodo_valoracion": "", "umc": "", "cantidad_umc": None,
         "umt": "", "cantidad_umt": None, "pais_vc": "", "pais_od": ""}
    for linea in segmento.splitlines():
        if re.search(r"SERIE|DESCRIPCI|VAL\s*ADU|CONTRIBUC", linea, re.I):
            continue
        toks = _BASURA.sub(" ", linea).split()
        for i, x in enumerate(toks):
            d = x.translate(_A_DIGITO).replace(".", "")
            if not c["fraccion"] and re.fullmatch(r"\d{8}", d) and 1 <= int(d[:2]) <= 98:
                c["fraccion"] = d
                if i and re.fullmatch(r"\d{1,4}", toks[i - 1].translate(_A_DIGITO)):
                    c["sec"] = int(toks[i - 1].translate(_A_DIGITO))
        paises = [_pais(x) for x in toks if _pais(x)]
        if c["fraccion"] and paises and not c["pais_od"]:
            c["pais_od"] = paises[-1]
            c["pais_vc"] = paises[-2] if len(paises) > 1 else ""
    return c


def _partida(t: str, pos: int, bloque: str, campos: dict, rescatada: bool = False) -> dict:
    desc = _busca(r"DESCRIPCI[OÓ]N\s*:?\s*(.+)", bloque)
    valores = []
    if not desc and not rescatada:
        # Formato en tabla: la descripción son los renglones de texto que siguen, luego un renglón de valores
        lineas = []
        for linea in bloque.strip().splitlines():
            if re.fullmatch(r"(?:\s*" + NUM + r")+\s*", linea):
                valores = [_num(v) for v in linea.split()]
                break
            if HOJA.match(linea) or re.match(r"\s*(OBSERVACIONES|MARCA|\d{1,4}\s+\d{8})", linea, re.I):
                break
            lineas.append(linea.strip())
        desc = " ".join(lineas)
    desc = re.sub(r"\b[1l|]ADC\b", "IADC", desc)   # OCR: lADC → IADC
    desc = re.sub(r"(IADC\s*)\$", r"\1S", desc)     # OCR: $223 → S223
    serie = _SERIE.search(bloque)
    parte = _PARTE.search(bloque)
    fact = _FACT_PARTIDA.search(bloque)
    p = dict(campos)
    p.update({
        "hoja": _hoja_de(t, pos), "_pos": pos,
        "descripcion": desc,
        "valor_aduana": _num(_busca(r"IMP\.?\s*PRECIO\s*PAG\.?\s*:?\s*(" + NUM + ")", bloque))
                        or _num(_busca(r"VAL\s*ADU\s*/\s*USD\s*:?\s*(\S+)", bloque))
                        or (valores[0] if valores else None),
        "serie": limpia_id(serie.group(1)) if serie else "",
        "parte": limpia_id(parte.group(1)) if parte else "",
        "factura": limpia_id(fact.group(1)) if fact else "",
        "contribuciones": [{"concepto": c.group(1), "tasa": _num(c.group(2)), "fp": c.group(3), "importe": _num(c.group(4))}
                           for c in re.finditer(r"(IVA|IGI|IEPS|DTA)\s+TASA\s+([\d.]+)\s+F\.?P\.?\s+(\d{1,2})\s+IMPORTE\s+(" + NUM + "|O)", bloque)],
        "barrena": analiza(desc),
    })
    if rescatada:
        p["nota_ocr"] = "Renglón de la partida difícil de leer: confirma fracción y país en el original."
    return p


# ------------------------------------------------------------------ factura
_RENGLON = re.compile(
    r"^\s*(\d{1,3})\s+(.+?)\s+([A-Z0-9][A-Z0-9\-]{2,})\s+([A-Z0-9\[\]|][A-Z0-9\-]{3,})\s+([A-Z]{2,3})\s+(\d{4}\.?\d{2}\.?\d{2,4})\s+(\d+)\s+(" + NUM + r")\s*$",
    re.M)


def ruta_factura(numero: str) -> dict | None:
    """USMX457930 → sale de Estados Unidos (US) hacia México (MX). Es una convención de algunas empresas."""
    n = (numero or "").upper()
    n = re.sub(r"^[1|\[]T", "IT", n)
    m = re.match(r"^([A-Z]{2})([A-Z]{2})\d", n)
    if not m or m.group(1) not in ISO2_A_ISO3 or m.group(2) not in ISO2_A_ISO3:
        return None
    return {"desde": ISO2_A_ISO3[m.group(1)], "hacia": ISO2_A_ISO3[m.group(2)], "prefijo": m.group(1) + m.group(2)}


def factura(texto: str) -> dict:
    t = texto
    f: dict = {}
    f["numero"] = limpia_id(_busca(r"(?:INVOICE\s*(?:NO\.?|NUMBER|#)|FACTURA\s*(?:NO\.?|N[UÚ]M(?:ERO)?\.?|#)?)\s*:?\s*([A-Z0-9\[\]|][A-Z0-9\-]{3,})", t))
    f["fecha"] = _busca(r"(?:DATE|FECHA)\s*:?\s*(" + FECHA + ")", t)
    f["moneda"] = _busca(r"CURRENCY\s*:?\s*([A-Z]{3})", t) or _busca(r"MONEDA\s*:?\s*([A-Z]{3})", t)
    f["incoterm"] = _busca(r"INCOTERM\s*:?\s*([A-Z]{3})", t)
    f["proveedor"] = _busca(r"SHIPPER\s*/\s*EXPORTER.*\n\s*(.+?)(?:\s{2,}[A-Z]|\s+PERFORACIONES|$)", t, flags=re.I | re.M)
    f["total"] = _num(_busca(r"TOTAL\s*[A-Z]{0,3}\s*:?\s*(" + NUM + ")", t))
    f["ruta"] = ruta_factura(f["numero"])
    renglones = []
    for r in _RENGLON.finditer(t):
        coo = r.group(5).upper()
        renglones.append({
            "renglon": int(r.group(1)), "hoja": _hoja_de(t, r.start()), "descripcion": r.group(2).strip(),
            "parte": limpia_id(r.group(3)), "serie": limpia_id(r.group(4)),
            "pais_origen": ISO2_A_ISO3.get(coo, coo) if len(coo) == 2 else coo,
            "hts": r.group(6), "cantidad": _num(r.group(7)), "importe": _num(r.group(8)),
            "barrena": analiza(r.group(2)),
        })
    if not renglones:  # formato distinto: se buscan series sueltas con su número de parte
        for s in _SERIE.finditer(t):
            linea_ini = t.rfind("\n", 0, s.start()) + 1
            linea = t[linea_ini:t.find("\n", s.end()) if t.find("\n", s.end()) > 0 else len(t)]
            pn = _PARTE.search(linea)
            renglones.append({"renglon": len(renglones) + 1, "hoja": _hoja_de(t, s.start()), "descripcion": linea.strip()[:120],
                              "parte": limpia_id(pn.group(1)) if pn else "", "serie": limpia_id(s.group(1)), "pais_origen": "",
                              "hts": "", "cantidad": None, "importe": None, "barrena": analiza(linea)})
    f["renglones"] = renglones
    return f
