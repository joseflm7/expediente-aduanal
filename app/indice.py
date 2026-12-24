"""Junta pedimentos y facturas por herramienta (número de serie), revisa que todo cuadre y busca.

Cada herramienta reúne todas sus apariciones: en qué pedimentos y facturas está, en qué hoja y partida.
De ahí sale lo que necesita quien arma una exportación: el pedimento PAGADO más reciente, su factura,
el país de origen y el HTC (fracción arancelaria).
"""
from __future__ import annotations

import difflib
import re
from datetime import datetime

from .barrenas import medida as medida_de, normaliza
from .catalogos import fraccion_con_puntos, nombre_pais
from .extraccion import _un_cambio, clave_difusa

SINONIMOS = {"BIT": "BARRENA", "BITS": "BARRENA", "BROCA": "BARRENA", "TREPANO": "BARRENA", "TRICONO": "TRICONICA",
             "TRICONE": "TRICONICA", "REAMER": "AMPLIADOR", "CUTTER": "CORTADORES", "CUTTERS": "CORTADORES",
             "CORTADOR": "CORTADORES", "BARRENAS": "BARRENA"}
VACIAS = {"DE", "LA", "EL", "LOS", "LAS", "UNA", "UN", "CON", "Y", "PARA", "IN", "PULG", "MOD", "MODELO", "DEL"}


def _fecha(t: str) -> datetime:
    try:
        return datetime.strptime(t, "%d/%m/%Y")
    except (TypeError, ValueError):
        return datetime.min


def _mismo(a: str, b: str) -> bool:
    return bool(a) and bool(b) and clave_difusa(a) == clave_difusa(b)


class Indice:
    def __init__(self, documentos: list[dict]):
        """documentos: [{id, nombre, tipo, datos, paginas, ocr_paginas}] tal como se guardan en la base."""
        self.documentos = {d["id"]: d for d in documentos}
        self.herramientas: dict[str, dict] = {}
        self._facturas_por_clave: dict[str, list[dict]] = {}
        self._pedimento_de_factura: dict[str, list[dict]] = {}
        for d in documentos:
            if d["tipo"] == "pedimento":
                self._agrega_pedimento(d)
            elif d["tipo"] == "factura":
                self._agrega_factura(d)
        self._concilia_ocr()
        for h in self.herramientas.values():
            self._completa(h)

    # ------------------------------------------------------------ construcción
    def _herramienta(self, serie: str) -> dict:
        clave = clave_difusa(serie)
        if clave not in self.herramientas:
            self.herramientas[clave] = {"clave": clave, "series_vistas": [], "pedimentos": [], "facturas": []}
        h = self.herramientas[clave]
        h["series_vistas"].append(serie)
        return h

    def _agrega_pedimento(self, d: dict) -> None:
        p = d["datos"]
        for f in p.get("facturas", []):
            self._pedimento_de_factura.setdefault(clave_difusa(f["numero"]), []).append(d)
        for pa in p.get("partidas", []):
            if not pa.get("serie"):
                continue
            self._herramienta(pa["serie"])["pedimentos"].append({
                "doc_id": d["id"], "archivo": d["nombre"], "numero": p.get("numero", ""), "estado_pago": p.get("estado_pago"),
                "fecha_pago": p.get("fecha_pago", ""), "fecha_entrada": p.get("fecha_entrada", ""), "clave": p.get("clave", ""),
                "aduana": p.get("aduana", ""), "hoja": pa["hoja"], "sec": pa["sec"], "fraccion": pa["fraccion"], "nico": pa["nico"],
                "pais_od": pa["pais_od"], "pais_vc": pa["pais_vc"], "descripcion": pa["descripcion"], "parte": pa["parte"],
                "serie": pa["serie"], "factura": pa["factura"], "valor_aduana": pa.get("valor_aduana"), "barrena": pa.get("barrena"),
                "ocr": bool(d.get("ocr_paginas")), "nota_ocr": pa.get("nota_ocr", ""), "numero_dudoso": p.get("numero_dudoso", ""),
            })

    def _concilia_ocr(self) -> None:
        """Si una serie solo aparece en el pedimento y otra solo en la factura que ese pedimento declara, y difieren
        en un carácter, casi seguro es el mismo número leído distinto por el OCR: se unen y se deja una nota."""
        solo_ped = [k for k, h in self.herramientas.items() if h["pedimentos"] and not h["facturas"]]
        solo_fac = {k: h for k, h in self.herramientas.items() if h["facturas"] and not h["pedimentos"]}
        for k in solo_ped:
            h = self.herramientas[k]
            declaradas = {clave_difusa(p["factura"]) for p in h["pedimentos"] if p.get("factura")}
            candidatas = [k2 for k2, h2 in solo_fac.items()
                          if _un_cambio(k, k2) and any(clave_difusa(f["numero"]) in declaradas for f in h2["facturas"])]
            if len(candidatas) != 1:
                continue
            otra = solo_fac.pop(candidatas[0])
            del self.herramientas[candidatas[0]]
            del self.herramientas[k]
            # Se queda la clave del documento que no pasó por OCR (más confiable); si ambos, la de la factura
            base = h if not any(p["ocr"] for p in h["pedimentos"]) and all(f["ocr"] for f in otra["facturas"]) else otra
            union = {"clave": base["clave"], "series_vistas": h["series_vistas"] + otra["series_vistas"],
                     "pedimentos": h["pedimentos"], "facturas": otra["facturas"]}
            nota = (f"El número de serie se leyó distinto en el pedimento ({h['series_vistas'][0]}) y en la factura "
                    f"({otra['series_vistas'][0]}): difieren en un carácter y se tomaron como la misma herramienta. Confírmalo.")
            for p in union["pedimentos"]:
                p["nota_ocr"] = nota
            self.herramientas[base["clave"]] = union

    def _agrega_factura(self, d: dict) -> None:
        f = d["datos"]
        self._facturas_por_clave.setdefault(clave_difusa(f.get("numero", "")), []).append(d)
        for r in f.get("renglones", []):
            if not r.get("serie"):
                continue
            self._herramienta(r["serie"])["facturas"].append({
                "doc_id": d["id"], "archivo": d["nombre"], "numero": f.get("numero", ""), "fecha": f.get("fecha", ""),
                "ruta": f.get("ruta"), "hoja": r["hoja"], "renglon": r["renglon"], "descripcion": r["descripcion"],
                "parte": r["parte"], "serie": r["serie"], "pais_origen": r["pais_origen"], "hts": r["hts"],
                "barrena": r.get("barrena"), "ocr": bool(d.get("ocr_paginas")),
            })

    def _completa(self, h: dict) -> None:
        orden = {"pagado": 0, "dudoso": 1, "sin_pagar": 2}
        h["pedimentos"].sort(key=lambda x: (orden.get(x["estado_pago"], 3), -_fecha(x["fecha_pago"] or x["fecha_entrada"]).toordinal()))
        h["facturas"].sort(key=lambda x: -_fecha(x["fecha"]).toordinal())
        # La serie "buena": la que aparece en un documento con texto (sin OCR), o la más repetida
        vistas = [a["serie"] for a in h["facturas"] + h["pedimentos"] if not a["ocr"]] or h["series_vistas"]
        h["serie"] = max(set(vistas), key=vistas.count)
        ped = h["pedimentos"][0] if h["pedimentos"] else None
        h["pedimento"] = ped if ped and ped["estado_pago"] == "pagado" else None
        fac = None
        if ped and ped.get("factura"):
            fac = next((f for f in h["facturas"] if _mismo(f["numero"], ped["factura"])), None)
        h["factura"] = fac or (h["facturas"][0] if h["facturas"] else None)
        fuente = ped or h["factura"] or {}
        h["parte"] = (h["factura"] or {}).get("parte") or fuente.get("parte", "")
        h["descripcion"] = (ped or {}).get("descripcion") or (h["factura"] or {}).get("descripcion", "")
        h["barrena"] = (ped or {}).get("barrena") or (h["factura"] or {}).get("barrena") or {}
        pais = (ped or {}).get("pais_od") or (h["factura"] or {}).get("pais_origen", "")
        h["datos_envio"] = {
            "pais_origen": pais, "pais_origen_nombre": nombre_pais(pais),
            "pais_origen_fuente": "pedimento (P. O/D)" if ped and ped.get("pais_od") else ("factura (COO)" if pais else ""),
            "htc_mx": f"{fraccion_con_puntos(ped['fraccion'])}" if ped else "",
            "nico": ped["nico"] if ped else "",
            "hts_factura": (h["factura"] or {}).get("hts", ""),
        }
        h["estado"] = self._estado(h)
        h["revisiones"] = self._revisa(h)
        h["texto"] = normaliza(" ".join([h["serie"], h["parte"], h["descripcion"], *(f["numero"] for f in h["facturas"]),
                                         *(p["numero"] for p in h["pedimentos"]), *(f["descripcion"] for f in h["facturas"]),
                                         (h["barrena"].get("modelo") or {}).get("codigo", ""), (h["barrena"].get("iadc") or {}).get("codigo", ""),
                                         h["barrena"].get("tipo", ""), nombre_pais(pais)]))

    @staticmethod
    def _estado(h: dict) -> str:
        if not h["pedimentos"]:
            return "sin_pedimento"
        if h["pedimento"]:
            return "lista" if h["factura"] else "falta_factura"
        return "sin_pagar" if h["pedimentos"][0]["estado_pago"] == "sin_pagar" else "pago_dudoso"

    def _revisa(self, h: dict) -> list[dict]:
        r = []
        peds = h["pedimentos"]
        if not peds:
            r.append({"nivel": "error", "texto": "No hay ningún pedimento cargado con esta serie. Pide el pedimento pagado al almacén o al agente aduanal."})
        elif not h["pedimento"]:
            p0 = peds[0]
            if p0["estado_pago"] == "sin_pagar":
                r.append({"nivel": "error", "texto": f"El pedimento {p0['numero']} no está pagado (no tiene fecha ni certificación de pago). No sirve para la exportación: pide la versión pagada."})
            else:
                r.append({"nivel": "advertencia", "texto": f"El pedimento {p0['numero']} tiene datos de pago incompletos. Revisa en el documento que tenga el sello o los datos del banco."})
        else:
            sin_pagar = [p for p in peds if p["estado_pago"] != "pagado"]
            if sin_pagar:
                r.append({"nivel": "info", "texto": f"También aparece en el pedimento {sin_pagar[0]['numero']} SIN PAGAR. Usa el pagado ({h['pedimento']['numero']})."})
            pagados = {p["numero"] for p in peds if p["estado_pago"] == "pagado"}
            if len(pagados) > 1:
                r.append({"nivel": "info", "texto": f"Aparece en {len(pagados)} pedimentos pagados. Se toma el más reciente ({h['pedimento']['numero']})."})
        ped = peds[0] if peds else None
        if ped and ped.get("factura") and not any(_mismo(f["numero"], ped["factura"]) for f in h["facturas"]):
            r.append({"nivel": "advertencia", "texto": f"El pedimento dice que viene en la factura {ped['factura']}, pero esa factura no está cargada."})
        if ped and not ped.get("factura") and not h["facturas"]:
            r.append({"nivel": "advertencia", "texto": "No hay factura cargada para esta herramienta."})
        # La factura viene en un pedimento que no trae esta serie
        for f in h["facturas"]:
            for d in self._pedimento_de_factura.get(clave_difusa(f["numero"]), []):
                series = {clave_difusa(pa.get("serie", "")) for pa in d["datos"].get("partidas", [])}
                if h["clave"] not in series:
                    r.append({"nivel": "error", "texto": f"La factura {f['numero']} viene amparada en el pedimento {d['datos'].get('numero')}, pero esta serie NO aparece en sus partidas. Puede faltar en el pedimento o venir en otro."})
        # País de origen
        if ped and h["factura"] and ped.get("pais_od") and h["factura"].get("pais_origen") and ped["pais_od"] != h["factura"]["pais_origen"]:
            r.append({"nivel": "advertencia", "texto": f"El país de origen no coincide: el pedimento dice {nombre_pais(ped['pais_od'])} y la factura {nombre_pais(h['factura']['pais_origen'])}. En el envío normalmente va el del pedimento; confírmalo."})
        ruta = (h["factura"] or {}).get("ruta")
        origen = h["datos_envio"]["pais_origen"]
        if ruta and origen and ruta["desde"] != origen:
            r.append({"nivel": "info", "texto": f"La factura {h['factura']['numero']} sale de {nombre_pais(ruta['desde'])} (prefijo {ruta['prefijo']}), pero la herramienta se fabricó en {nombre_pais(origen)}. El país de ORIGEN es donde se fabricó, no de donde se envió."})
        # Número de parte distinto entre documentos
        partes = {clave_difusa(a["parte"]) for a in h["pedimentos"] + h["facturas"] if a.get("parte")}
        if len(partes) > 1:
            r.append({"nivel": "advertencia", "texto": "El número de parte no es igual en todos los documentos: revisa cuál es el correcto."})
        for a in h["pedimentos"][:1]:
            if a.get("numero_dudoso"):
                r.append({"nivel": "advertencia", "texto": a["numero_dudoso"]})
        for a in h["pedimentos"]:
            if a.get("nota_ocr"):
                r.append({"nivel": "advertencia", "texto": f"Pedimento {a['numero']}, hoja {a['hoja']}: {a['nota_ocr']}"})
        if any(a["ocr"] for a in h["pedimentos"] + h["facturas"]):
            r.append({"nivel": "info", "texto": "Algún documento de esta herramienta estaba escaneado y se leyó con OCR: confirma los datos contra la imagen."})
        return r

    # ------------------------------------------------------------ consultas
    def resumen(self, h: dict) -> dict:
        de = h["datos_envio"]
        return {"clave": h["clave"], "serie": h["serie"], "parte": h["parte"], "descripcion": h["descripcion"],
                "tipo": h["barrena"].get("tipo", ""), "medida": h["barrena"].get("medida_texto", ""),
                "modelo": (h["barrena"].get("modelo") or {}).get("codigo", ""), "iadc": (h["barrena"].get("iadc") or {}).get("codigo", ""),
                "estado": h["estado"], "pais_origen": de["pais_origen"], "htc_mx": de["htc_mx"], "nico": de["nico"],
                "pedimento": (h["pedimento"] or (h["pedimentos"][0] if h["pedimentos"] else {})).get("numero", ""),
                "factura": (h["factura"] or {}).get("numero", ""),
                "alertas": sum(1 for x in h["revisiones"] if x["nivel"] in ("error", "advertencia")),
                "errores": sum(1 for x in h["revisiones"] if x["nivel"] == "error")}

    def herramienta(self, clave_o_serie: str) -> dict | None:
        return self.herramientas.get(clave_difusa(clave_o_serie))

    def buscar(self, consulta: str = "", pais: str = "", estado: str = "", tipo: str = "", limite: int = 300) -> list[dict]:
        q = normaliza(consulta).strip()
        q_clave = clave_difusa(q)
        q_medida = medida_de(q, suelta=True) if q else None
        palabras = [SINONIMOS.get(w, w) for w in re.findall(r"[A-Z0-9][A-Z0-9\-./]*", re.sub(r"\d+(\s+|-)\d/\d+|\d+\.\d+", " ", q))]
        palabras = [w for w in palabras if w not in VACIAS and len(w) > 1]
        resultados = []
        for h in self.herramientas.values():
            if pais and h["datos_envio"]["pais_origen"] != pais:
                continue
            if estado and h["estado"] != estado:
                continue
            if tipo and h["barrena"].get("tipo") != tipo:
                continue
            puntos = 0
            if q:
                if q_clave == h["clave"] or q_clave in {clave_difusa(x) for x in h["series_vistas"]}:
                    puntos += 1000
                elif q_clave and q_clave == clave_difusa(h["parte"]):
                    puntos += 600
                elif q_clave and any(q_clave == clave_difusa(x["numero"]) for x in h["facturas"] + h["pedimentos"]):
                    puntos += 500
                elif q_clave and q_clave in (clave_difusa((h["barrena"].get("modelo") or {}).get("codigo", "")),
                                             clave_difusa((h["barrena"].get("iadc") or {}).get("codigo", ""))):
                    puntos += 300
                elif len(q_clave) >= 4 and " " not in q:
                    r = difflib.SequenceMatcher(None, q_clave, h["clave"]).ratio()
                    if r >= 0.8:
                        puntos += int(400 * r)
                if q_medida is not None:
                    if h["barrena"].get("medida") == q_medida:
                        puntos += 150
                    elif puntos < 300:
                        continue
                if palabras and puntos < 300:
                    hallados = [w for w in palabras if w in h["texto"] or clave_difusa(w) in clave_difusa(h["texto"])]
                    if len(hallados) < len(palabras):
                        continue
                    puntos += 40 * len(hallados)
                if puntos == 0:
                    continue
            resultados.append((puntos, h))
        prioridad = {"sin_pedimento": 0, "sin_pagar": 1, "pago_dudoso": 2, "falta_factura": 3, "lista": 4}
        if q:
            resultados.sort(key=lambda x: (-x[0], x[1]["serie"]))
        else:  # sin búsqueda: primero lo que tiene problemas
            resultados.sort(key=lambda x: (prioridad.get(x[1]["estado"], 5), x[1]["serie"]))
        return [dict(self.resumen(h), puntos=p) for p, h in resultados[:limite]]

    def buscar_lista(self, texto: str) -> list[dict]:
        """Busca una lista pegada (una serie, número de parte o descripción por renglón)."""
        salida = []
        for linea in [l.strip() for l in re.split(r"[\n;,\t]+", texto or "") if l.strip()][:500]:
            r = self.buscar(linea, limite=5)
            exactos = [x for x in r if x["puntos"] >= 500]
            salida.append({"buscado": linea, "resultado": "encontrada" if len(exactos) == 1 or (r and r[0]["puntos"] >= 1000) else
                           ("varias" if r else "no_encontrada"), "herramientas": r})
        return salida

    def pedimentos(self) -> list[dict]:
        """Resumen de cada pedimento cargado y qué facturas suyas faltan."""
        salida = []
        for d in self.documentos.values():
            if d["tipo"] != "pedimento":
                continue
            p = d["datos"]
            facturas = []
            for f in p.get("facturas", []):
                cargada = self._facturas_por_clave.get(clave_difusa(f["numero"]))
                facturas.append({"numero": f["numero"], "cargada": bool(cargada), "doc_id": cargada[0]["id"] if cargada else None})
            salida.append({"doc_id": d["id"], "archivo": d["nombre"], "numero": p.get("numero", ""), "clave": p.get("clave", ""),
                           "estado_pago": p.get("estado_pago"), "fecha_pago": p.get("fecha_pago", ""),
                           "motivos": (p.get("pago") or {}).get("motivos", []), "fecha_entrada": p.get("fecha_entrada", ""), "partidas": len(p.get("partidas", [])), "facturas": facturas,
                           "paginas": d.get("paginas", 0), "ocr": bool(d.get("ocr_paginas"))})
        return sorted(salida, key=lambda x: -_fecha(x["fecha_pago"] or x["fecha_entrada"]).toordinal())

    def totales(self) -> dict:
        estados = {}
        for h in self.herramientas.values():
            estados[h["estado"]] = estados.get(h["estado"], 0) + 1
        return {"herramientas": len(self.herramientas), "pedimentos": sum(d["tipo"] == "pedimento" for d in self.documentos.values()),
                "facturas": sum(d["tipo"] == "factura" for d in self.documentos.values()), "estados": estados,
                "paises": sorted({h["datos_envio"]["pais_origen"] for h in self.herramientas.values() if h["datos_envio"]["pais_origen"]}),
                "tipos": sorted({h["barrena"].get("tipo") for h in self.herramientas.values() if h["barrena"].get("tipo")})}
