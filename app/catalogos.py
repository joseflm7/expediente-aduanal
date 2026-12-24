"""Qué significa cada dato del pedimento, en lenguaje normal.

Las claves vienen de los catálogos oficiales del Anexo 22 de las Reglas Generales de Comercio Exterior
(apéndices) y de la Tarifa (TIGIE). Aquí solo están las más comunes; si una clave no aparece, el panel
lo dice y sugiere consultarla con el agente aduanal.
"""
from __future__ import annotations

# Qué es cada campo del pedimento
CAMPOS = {
    "numero": ("Número de pedimento", "Identifica la operación: año (2 dígitos), aduana (2), patente del agente aduanal (4) y número consecutivo (7)."),
    "tipo_operacion": ("Tipo de operación (T. OPER)", "Si la mercancía entra al país (importación) o sale (exportación)."),
    "clave": ("Clave de pedimento (CVE. PEDIMENTO)", "El tipo de trámite aduanero. Define si la importación es definitiva, temporal, un retorno, etc."),
    "regimen": ("Régimen", "Cómo queda la mercancía ante la aduana: definitiva o temporal (tiene que salir del país en un plazo)."),
    "destino": ("Destino / origen", "A qué zona del país va la mercancía (interior, franja o región fronteriza)."),
    "tipo_cambio": ("Tipo de cambio", "Pesos por dólar usados para convertir el valor de la mercancía."),
    "aduana": ("Aduana E/S", "Clave de la aduana por donde entró o salió la mercancía."),
    "medio": ("Medio de transporte", "Cómo llegó o salió la mercancía (barco, avión, camión…)."),
    "valor_dolares": ("Valor en dólares", "Valor total de la mercancía declarado, convertido a dólares."),
    "valor_aduana": ("Valor en aduana", "Valor en pesos sobre el que se calculan los impuestos (incluye fletes y seguros)."),
    "fecha_entrada": ("Fecha de entrada", "Día en que la mercancía llegó a la aduana."),
    "fecha_pago": ("Fecha de pago", "Día en que se pagaron los impuestos del pedimento. Sin esta fecha, el pedimento no está pagado."),
    "importador": ("Importador / exportador", "La empresa a nombre de la que se hace el trámite (RFC y razón social)."),
    "proveedor": ("Proveedor o comprador", "Quién vende o compra la mercancía en el extranjero."),
    "vinculacion": ("Vinculación", "Si el proveedor y el importador son de la misma empresa o grupo."),
    "facturas": ("Facturas", "Las facturas que ampara el pedimento: número, fecha, incoterm, moneda y valor."),
    "guia": ("Guía / orden de embarque", "Número del documento de transporte (conocimiento de embarque, guía aérea…)."),
    "contenedor": ("Contenedor", "Número del contenedor en el que viajó la mercancía."),
    "agente": ("Agente aduanal", "Quién hizo el trámite, con su número de patente."),
    "pago": ("Certificación de pago", "Sello o datos del banco que prueban que se pagaron los impuestos (banco, número de operación, línea de captura)."),
    # Partidas
    "sec": ("Secuencia (SEC)", "Número de la partida dentro del pedimento. Cada herramienta o grupo de mercancía es una partida."),
    "fraccion": ("Fracción arancelaria (HTC)", "Código de 8 dígitos que clasifica la mercancía en la tarifa mexicana y define sus impuestos. En inglés le dicen HTC o HS code."),
    "nico": ("NICO", "Número de Identificación Comercial: 2 dígitos que se agregan a la fracción para detallar la mercancía."),
    "metodo_valoracion": ("Método de valoración (MET VAL)", "Cómo se calculó el valor en aduana. 1 = valor de transacción (el precio de la factura)."),
    "umc": ("UMC", "Unidad de medida comercial (la de la factura)."),
    "cantidad_umc": ("Cantidad UMC", "Cuántas unidades comerciales son."),
    "umt": ("UMT", "Unidad de medida de la tarifa (la que pide la fracción arancelaria)."),
    "cantidad_umt": ("Cantidad UMT", "Cuántas unidades de la tarifa son."),
    "pais_vc": ("P. V/C", "País vendedor (en importación) o comprador (en exportación)."),
    "pais_od": ("P. O/D", "País de ORIGEN (en importación) o de destino (en exportación). Es el país de origen que pide el sistema de envíos."),
    "valor_aduana_partida": ("Valor en aduana de la partida", "Valor en pesos de esa partida."),
    "contribuciones": ("Contribuciones de la partida", "Impuestos de esa partida: tasa, forma de pago e importe."),
}

TIPO_OPERACION = {"IMP": "Importación (la mercancía entra a México)", "EXP": "Exportación (la mercancía sale de México)",
                  "1": "Importación", "2": "Exportación"}

CLAVES_PEDIMENTO = {
    "A1": "Importación o exportación definitiva",
    "IN": "Importación temporal de empresas con programa IMMEX",
    "RT": "Retorno de mercancías importadas o exportadas temporalmente",
    "V1": "Transferencia de mercancías (operación virtual)",
}

REGIMENES = {"IMD": "Importación definitiva", "EXD": "Exportación definitiva", "ITR": "Importación temporal para elaboración, transformación o reparación",
             "ITE": "Importación temporal", "TEM": "Temporal", "ETR": "Exportación temporal", "DFI": "Depósito fiscal"}

DESTINOS = {"9": "Interior del país", "1": "Franja fronteriza", "2": "Región fronteriza"}

ADUANAS = {"430": "Veracruz, Ver.", "470": "Aeropuerto Internacional de la Ciudad de México", "240": "Nuevo Laredo, Tamps.",
           "160": "Manzanillo, Col.", "510": "Lázaro Cárdenas, Mich.", "810": "Altamira, Tamps.",
           "480": "Guadalajara, Jal."}

MEDIOS_TRANSPORTE = {"1": "Marítimo", "4": "Aéreo", "6": "Ferroviario", "7": "Carretero"}

CONTRIBUCIONES = {"DTA": "Derecho de Trámite Aduanero", "IVA": "Impuesto al Valor Agregado", "IGI": "Impuesto General de Importación (arancel)",
                  "IGE": "Impuesto General de Exportación", "PRV": "Prevalidación electrónica del pedimento",
                  "IVA PRV": "IVA de la prevalidación", "IEPS": "Impuesto Especial sobre Producción y Servicios"}

FORMAS_PAGO = {"0": "Efectivo (se paga en el banco)", "21": "Crédito fiscal de IVA e IEPS (empresas certificadas: no se paga en efectivo)"}

VINCULACION = {"0": "No vinculados", "1": "Vinculados (misma empresa o grupo)", "SI": "Vinculados (misma empresa o grupo)",
               "NO": "No vinculados"}

METODOS_VALORACION = {"1": "Valor de transacción de las mercancías (precio de la factura)"}

UNIDADES = {"1": "Kilo", "6": "Pieza", "8": "Litro", "9": "Par", "11": "Juego"}

INCOTERMS = {"EXW": "En fábrica: el comprador se encarga de todo el transporte", "FCA": "Franco transportista: el vendedor entrega al transportista del comprador",
             "FOB": "Libre a bordo: el vendedor entrega en el barco", "CPT": "Transporte pagado hasta el destino por el vendedor",
             "CIP": "Transporte y seguro pagados hasta el destino por el vendedor", "CIF": "Costo, seguro y flete pagados hasta el puerto de destino",
             "DAP": "Entregado en el lugar convenido (sin impuestos de importación)", "DDP": "Entregado con impuestos pagados por el vendedor"}

PAISES = {"USA": "Estados Unidos", "MEX": "México", "ITA": "Italia", "NOR": "Noruega", "GBR": "Reino Unido", "CHN": "China",
          "DEU": "Alemania", "FRA": "Francia", "CAN": "Canadá", "BRA": "Brasil", "ARG": "Argentina", "COL": "Colombia",
          "VEN": "Venezuela", "ECU": "Ecuador", "PER": "Perú", "SAU": "Arabia Saudita", "ARE": "Emiratos Árabes Unidos",
          "NLD": "Países Bajos", "ESP": "España", "SGP": "Singapur", "JPN": "Japón", "KOR": "Corea del Sur", "IND": "India",
          "TTO": "Trinidad y Tobago", "AUS": "Australia", "MYS": "Malasia", "IRL": "Irlanda", "BEL": "Bélgica", "SWE": "Suecia"}

ISO2_A_ISO3 = {"US": "USA", "MX": "MEX", "IT": "ITA", "NO": "NOR", "GB": "GBR", "UK": "GBR", "CN": "CHN", "DE": "DEU",
               "FR": "FRA", "CA": "CAN", "BR": "BRA", "AR": "ARG", "CO": "COL", "VE": "VEN", "EC": "ECU", "PE": "PER",
               "SA": "SAU", "AE": "ARE", "NL": "NLD", "ES": "ESP", "SG": "SGP", "JP": "JPN", "KR": "KOR", "IN": "IND",
               "TT": "TTO", "AU": "AUS", "MY": "MYS", "IE": "IRL", "BE": "BEL", "SE": "SWE"}

# Fracción 8207.19.91 (útiles de perforación o sondeo) y sus NICO, según la TIGIE
FRACCIONES = {
    "82071991": "Útiles de perforación o sondeo, intercambiables, incluidas las partes (con parte operante distinta de carburo o cermet)",
    "82071308": "Útiles de perforación o sondeo con parte operante de cermet",
    "84314399": "Partes de máquinas de sondeo o perforación",
}
NICOS = {
    "82071991": {"01": "Brocas con parte operante de carburos",
                 "02": "Reconocibles como diseñados exclusivamente para martillos neumáticos",
                 "03": "Brocas de 1.00 mm a 64.1 mm de diámetro",
                 "04": "Brocas de menos de 1.00 mm o más de 64.1 mm de diámetro",
                 "05": "Trépanos (de tricono, de corona y otros)",
                 "06": "Estructuras de corte y/o conos, para trépanos", "07": "Barrenas", "99": "Los demás"},
}


def nombre_pais(iso: str) -> str:
    iso = (iso or "").upper()
    return f"{iso} · {PAISES[iso]}" if iso in PAISES else iso


def explica(catalogo: dict, clave: str, faltante: str = "Clave no incluida aquí; consúltala con el agente aduanal (Anexo 22).") -> str:
    clave = (clave or "").strip().upper()
    if not clave:
        return ""
    return catalogo.get(clave, faltante)


def fraccion_con_puntos(f: str) -> str:
    d = "".join(ch for ch in (f or "") if ch.isdigit())
    return f"{d[:4]}.{d[4:6]}.{d[6:8]}" if len(d) == 8 else (f or "")


def explica_fraccion(fraccion: str, nico: str = "") -> str:
    d = "".join(ch for ch in (fraccion or "") if ch.isdigit())
    texto = FRACCIONES.get(d, "")
    n = NICOS.get(d, {}).get((nico or "").strip())
    if n:
        texto = f"{texto}. NICO {nico}: {n}" if texto else f"NICO {nico}: {n}"
    return texto or "Fracción no incluida en este catálogo de ejemplo; su descripción está en la TIGIE."
