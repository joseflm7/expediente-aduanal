"""Reconoce barrenas en una descripción y explica sus códigos.

- Medida: 8 1/2, 8-1/2, 8.5, 8½ se tratan igual.
- Tipo: PDC (cortadores fijos de diamante), tricónica (conos), ampliador, cortadores.
- Código IADC de cortador fijo (4 caracteres, p. ej. M323): cuerpo, cantidad de cortadores, tamaño del cortador y perfil.
- Código IADC de conos (3 dígitos y una letra opcional, p. ej. 437X).
- Modelo con la nomenclatura común de los fabricantes (letras + aletas + tamaño del cortador, p. ej. XD616 = 6 aletas, 16 mm).
"""
from __future__ import annotations

import re
import unicodedata

FRACCIONES_UNICODE = {"½": " 1/2", "¼": " 1/4", "¾": " 3/4", "⅛": " 1/8", "⅜": " 3/8", "⅝": " 5/8", "⅞": " 7/8"}

_MEDIDA = re.compile(r"(?<![\d/.])(\d{1,2})(?:(?:\s+|-)(\d)/(\d{1,2})|\.(\d{1,3}))?\s*(?:IN\b|\"|''|PULG|PLG|”)", re.I)
_MEDIDA_SUELTA = re.compile(r"(?<![\d/.])(\d{1,2})(?:(?:\s+|-)(\d)/(\d{1,2})|\.(\d{1,3}))(?![\d/])")
_IADC_FIJO = re.compile(r"\b([MSD])([1-4])([1-4])([1-4])\b")
_IADC_CONOS = re.compile(r"IADC\s*:?\s*([1-8])([1-4])([1-7])([A-Z]?)\b")
_MODELO = re.compile(r"\b(?:MOD(?:EL(?:O)?)?\.?\s*:?\s*)?([A-Z]{1,5}i?)(\d)(08|11|13|16|19|22)\b")

CUERPO = {"M": "cuerpo de matriz (carburo de tungsteno)", "S": "cuerpo de acero", "D": "diamante"}
DENSIDAD = {"1": "30 cortadores o menos", "2": "de 30 a 40 cortadores", "3": "de 40 a 50 cortadores", "4": "50 cortadores o más"}
TAMANO = {"1": "cortadores de más de 24 mm", "2": "cortadores de 14 a 24 mm", "3": "cortadores de más de 8 y menos de 14 mm",
          "4": "cortadores de menos de 8 mm"}
PERFIL = {"1": "perfil tipo cola de pescado o plano", "2": "perfil casi plano", "3": "perfil intermedio", "4": "perfil largo tipo turbina"}


def normaliza(texto: str) -> str:
    """Mayúsculas, sin acentos y con las fracciones unicode convertidas (8½ → 8 1/2)."""
    for k, v in FRACCIONES_UNICODE.items():
        texto = (texto or "").replace(k, v)
    texto = unicodedata.normalize("NFD", texto)
    return "".join(c for c in texto if unicodedata.category(c) != "Mn").upper()


def _a_numero(entero, num, den, dec) -> float:
    valor = float(entero)
    if num and den and int(den):
        valor += int(num) / int(den)
    elif dec:
        valor += float("0." + dec)
    return round(valor, 3)


def medida(texto: str, suelta: bool = False) -> float | None:
    """Diámetro en pulgadas. Con suelta=True acepta '8.5' o '8 1/2' sin la palabra IN (para lo que escribe el usuario)."""
    t = normaliza(texto)
    t = re.sub(r"(\d[\d/ .-]*?)\s*X\s*\d[\d/ .-]*\s*(IN\b|\"|PULG)", r"\1 \2", t)  # 8 1/2 X 9 7/8 IN → 8 1/2 IN
    m = _MEDIDA.search(t) or (_MEDIDA_SUELTA.search(t) if suelta else None)
    if not m:
        return None
    v = _a_numero(*m.groups())
    return v if 2 <= v <= 40 else None


def medida_texto(v: float | None) -> str:
    if v is None:
        return ""
    entero = int(v)
    resto = round(v - entero, 3)
    for den in (2, 4, 8, 16):
        num = round(resto * den)
        if abs(num / den - resto) < 0.001 and num:
            from math import gcd
            g = gcd(num, den)
            return f'{entero} {num // g}/{den // g}"'
    return f'{entero}"' if not resto else f'{v}"'


def tipo(texto: str) -> str:
    t = normaliza(texto)
    if "CORTADOR" in t or "CUTTER" in t:
        return "Cortadores PDC"
    if "AMPLIADOR" in t or "REAMER" in t or "HOLE OPENER" in t:
        return "Ampliador"
    if "TRICON" in t or "ROLLER CONE" in t or "TRICONE" in t:
        return "Barrena tricónica"
    if "PDC" in t and ("BARRENA" in t or "BIT" in t or "TREPANO" in t):
        return "Barrena PDC"
    if "BARRENA" in t or "DRILL BIT" in t or "TREPANO" in t:
        return "Barrena"
    return ""


def iadc(texto: str) -> dict | None:
    t = normaliza(texto)
    m = _IADC_FIJO.search(t)
    if m:
        c, d, s, p = m.groups()
        return {"codigo": "".join(m.groups()), "tipo": "cortador fijo",
                "explicacion": f"{CUERPO[c]}, {DENSIDAD[d]}, {TAMANO[s]}, {PERFIL[p]}"}
    m = _IADC_CONOS.search(t)
    if m:
        serie, dureza, rasgo, letra = m.groups()
        clase = ("dientes de acero" if serie in "123" else "insertos de carburo")
        return {"codigo": f"{serie}{dureza}{rasgo}{letra}", "tipo": "conos",
                "explicacion": f"barrena de conos con {clase}; serie {serie} y dureza {dureza} de 4 dentro de la serie "
                               f"(1 = formación más blanda); {rasgo} = tipo de cojinete y calibre"}
    return None


def modelo(texto: str) -> dict | None:
    t = normaliza(texto)
    for m in _MODELO.finditer(t):
        prefijo, aletas, cortador = m.groups()
        if prefijo in ("IADC", "IN", "MM", "PZAS", "CAJA", "BOX") or _IADC_FIJO.fullmatch(m.group(0)[-4:] or ""):
            continue
        codigo = f"{prefijo}{aletas}{cortador}"
        if _IADC_FIJO.fullmatch(codigo):
            continue
        return {"codigo": codigo, "aletas": int(aletas), "cortador_mm": int(cortador),
                "explicacion": f"según la nomenclatura común de fabricantes: {aletas} aletas y cortadores de {int(cortador)} mm"}
    return None


def analiza(texto: str) -> dict:
    """Todo lo que se puede saber de una herramienta a partir de su descripción."""
    v = medida(texto)
    return {"tipo": tipo(texto), "medida": v, "medida_texto": medida_texto(v), "iadc": iadc(texto), "modelo": modelo(texto)}
