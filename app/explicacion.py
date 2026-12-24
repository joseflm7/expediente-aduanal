"""Arma la vista 'pedimento explicado': cada dato con su nombre y lo que significa."""
from __future__ import annotations

from . import catalogos as C
from .barrenas import normaliza


def _campo(clave: str, valor, significado: str = "") -> dict:
    nombre, que_es = C.CAMPOS.get(clave, (clave, ""))
    return {"campo": nombre, "valor": "" if valor is None else valor, "que_es": que_es, "significa": significado}


def _dinero(v) -> str:
    return "" if v is None else f"${v:,.0f}" if v >= 1000 else f"${v:,.2f}"


def pedimento(p: dict) -> dict:
    num = p.get("numero", "")
    partes = num.split()
    sig_num = ""
    if len(partes) == 4:
        sig_num = (f"Año 20{partes[0]} · aduana {partes[1]}0 ({C.ADUANAS.get(partes[1] + '0', 'ver catálogo')}) · "
                   f"patente {partes[2]} · consecutivo {partes[3]}")
    pago = p.get("pago") or {}
    estado = p.get("estado_pago")
    sig_pago = {"pagado": f"PAGADO el {p.get('fecha_pago')}" + (f" en {pago.get('banco')}" if pago.get("banco") else "")
                + (f", operación {pago.get('operacion')}" if pago.get("operacion") else ""),
                "dudoso": "Datos de pago incompletos: revisa el sello o la certificación del banco en el documento.",
                "sin_pagar": "SIN PAGAR: no sirve para exportar."}.get(estado, "")
    if estado != "pagado" and pago.get("motivos"):
        sig_pago += " " + " ".join(pago["motivos"])
    encabezado = [
        _campo("numero", num, (p["numero_dudoso"] + " " if p.get("numero_dudoso") else "") + sig_num),
        _campo("tipo_operacion", p.get("tipo_operacion"), C.explica(C.TIPO_OPERACION, p.get("tipo_operacion"))),
        _campo("clave", p.get("clave"), C.explica(C.CLAVES_PEDIMENTO, p.get("clave"))),
        _campo("regimen", p.get("regimen"), C.explica(C.REGIMENES, p.get("regimen"))),
        _campo("destino", p.get("destino"), C.explica(C.DESTINOS, p.get("destino"))),
        _campo("aduana", p.get("aduana"), C.explica(C.ADUANAS, p.get("aduana"))),
        _campo("medio", p.get("medio"), C.explica(C.MEDIOS_TRANSPORTE, p.get("medio"))),
        _campo("tipo_cambio", p.get("tipo_cambio"), f"{p['tipo_cambio']} pesos por dólar" if p.get("tipo_cambio") else ""),
        _campo("valor_dolares", _dinero(p.get("valor_dolares")), "dólares"),
        _campo("valor_aduana", _dinero(p.get("valor_aduana")), "pesos"),
        _campo("fecha_entrada", p.get("fecha_entrada")),
        _campo("fecha_pago", p.get("fecha_pago") or "—", ("Fecha anotada; solo cuenta si el banco certificó el pago." if estado != "pagado" else "") if p.get("fecha_pago") else "Vacía: el pedimento no se ha pagado."),
        _campo("pago", ", ".join(pago.get("senales") or []) or "—", sig_pago),
        _campo("importador", f"{p.get('importador_rfc', '')} {p.get('importador', '')}".strip()),
        _campo("proveedor", f"{p.get('proveedor_id', '')} {p.get('proveedor', '')}".strip()),
        _campo("vinculacion", p.get("vinculacion"), C.explica(C.VINCULACION, p.get("vinculacion"))),
        _campo("guia", p.get("guia")),
        _campo("contenedor", p.get("contenedor")),
        _campo("agente", f"{p.get('agente', '')} · patente {p.get('patente', '')}".strip(" ·")),
    ]
    liquidacion = [{"concepto": l["concepto"], "nombre": C.CONTRIBUCIONES.get(l["concepto"], ""), "fp": l["fp"],
                    "forma_pago": C.explica(C.FORMAS_PAGO, l["fp"], "Ver Apéndice 13 del Anexo 22"), "importe": l["importe"]}
                   for l in p.get("liquidacion", [])]
    facturas = [dict(f, incoterm_significa=C.INCOTERMS.get(f.get("incoterm", ""), "")) for f in p.get("facturas", [])]
    partidas = []
    for pa in p.get("partidas", []):
        b = pa.get("barrena") or {}
        campos = [
            _campo("sec", pa["sec"]),
            _campo("fraccion", C.fraccion_con_puntos(pa["fraccion"]), C.explica_fraccion(pa["fraccion"])),
            _campo("nico", pa["nico"], C.explica_fraccion(pa["fraccion"], pa["nico"]).split("NICO")[-1].lstrip(" 0123456789:")),
            _campo("vinculacion", pa["vinculacion"], C.explica(C.VINCULACION, pa["vinculacion"])),
            _campo("metodo_valoracion", pa["metodo_valoracion"], C.explica(C.METODOS_VALORACION, pa["metodo_valoracion"])),
            _campo("umc", pa["umc"], C.explica(C.UNIDADES, pa["umc"])),
            _campo("cantidad_umc", pa["cantidad_umc"]),
            _campo("umt", pa["umt"], C.explica(C.UNIDADES, pa["umt"])),
            _campo("cantidad_umt", pa["cantidad_umt"]),
            _campo("pais_vc", pa["pais_vc"], C.nombre_pais(pa["pais_vc"])),
            _campo("pais_od", pa["pais_od"], C.nombre_pais(pa["pais_od"])),
            _campo("valor_aduana_partida", _dinero(pa.get("valor_aduana")), "pesos"),
        ]
        partidas.append({"sec": pa["sec"], "hoja": pa["hoja"], "descripcion": pa["descripcion"], "serie": pa["serie"],
                         "parte": pa["parte"], "factura": pa["factura"], "campos": campos,
                         "contribuciones": [dict(c, nombre=C.CONTRIBUCIONES.get(c["concepto"], ""),
                                                 forma_pago=C.explica(C.FORMAS_PAGO, c["fp"], "")) for c in pa.get("contribuciones", [])],
                         "barrena": b})
    return {"numero": num, "estado_pago": estado, "encabezado": encabezado, "liquidacion": liquidacion, "facturas": facturas,
            "partidas": partidas, "total_efectivo": p.get("total_efectivo"), "total": p.get("total"),
            "faltantes": [e["campo"] for e in encabezado if e["valor"] in ("", None) and normaliza(e["campo"]) not in ("GUIA", "CONTENEDOR")]}
