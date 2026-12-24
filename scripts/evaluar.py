"""Evaluación de precisión: ¿qué tanto acierta el lector con pedimentos largos y de mala calidad?

Genera pedimentos FICTICIOS cuya respuesta correcta se conoce (cada serie, número de parte, fracción,
país y factura), los "maltrata" como pasa en la vida real (baja resolución, chuecos, borrosos, con
ruido, JPEG muy comprimido, foto de celular, fax, sello encima) y mide:

- Por partida: serie, número de parte, fracción, país de origen y factura leídos correctamente.
- Búsqueda: de cada serie, si la herramienta se encuentra y con el pedimento y país correctos.
- Por pedimento: número, fecha de pago y estado de pago (pagado / sin pagar).
- Tiempo por hoja.

Uso:
    python -m scripts.evaluar            # completa (incluye el pedimento de 75 hojas escaneado)
    python -m scripts.evaluar --rapida   # sin el escaneo de 75 hojas
Resultados: evaluacion/resultados.json y evaluacion/RESULTADOS.md
"""
from __future__ import annotations

import argparse
import io
import json
import os
import random
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

os.environ.setdefault("OMP_THREAD_LIMIT", "1")

import cv2  # noqa: E402
import numpy as np  # noqa: E402
import pypdfium2 as pdfium  # noqa: E402
from PIL import Image, ImageDraw, ImageFilter, ImageFont  # noqa: E402

from app import extraccion  # noqa: E402
from app.extraccion import clave_difusa  # noqa: E402
from app.indice import Indice  # noqa: E402
from app.lectura import leer  # noqa: E402
from scripts.generar_ejemplo import Factura, Herramienta, Pedimento, _barrena_pdc, catalogo, dibujar_pedimento  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
SALIDA = RAIZ / "evaluacion"


# ------------------------------------------------------------------ casos con respuesta conocida
def pedimento_largo(cat: dict[str, Herramienta]) -> Pedimento:
    """~960 partidas (unas 75 hojas): series con letras que el OCR suele confundir (O/0, I/1, S/5, B/8)."""
    rnd = random.Random(7)
    medidas = [("6 1/8", "XD513", "M423", 16500), ("8 1/2", "XD616", "M323", 28500), ("8 3/4", "XD616", "M323", 29400),
               ("12 1/4", "XS519", "S323", 41200), ("17 1/2", "XS619", "S223", 58800), ("26", "XS716", "S123", 71200)]
    prefijos = ["JF", "JL", "SB", "BO", "IS", "OD", "ZG", "LX"]
    origenes = ["USA", "USA", "USA", "CHN", "MEX", "DEU"]
    series = []
    for i in range(960):
        med, mod, iadc, val = medidas[i % len(medidas)]
        s = f"{prefijos[i % len(prefijos)]}{rnd.randint(10000, 99999)}"
        while s in cat:
            s = f"{prefijos[i % len(prefijos)]}{rnd.randint(10000, 99999)}"
        cat[s] = _barrena_pdc(s, f"{rnd.choice(['100', '200', 'SB', 'OD'])}-{rnd.randint(1000, 9999)}", med, mod, iadc,
                              origenes[i % len(origenes)], val)
        series.append(s)
    facturas = [Factura(f"USMX{470000 + k}", "15/11/2026", "USA", series[k * 48:(k + 1) * 48]) for k in range(20)]
    return Pedimento("26 43 3812 6007777", "pedimento_largo.pdf", "IN", 19.9640, "18/11/2026", "20/11/2026", facturas)


def casos(cat: dict[str, Herramienta]) -> list[Pedimento]:
    g = [s for s in cat if s.startswith("JL")]
    return [
        Pedimento("26 43 3812 6004521", "corto.pdf", "IN", 18.4520, "10/09/2026", "11/09/2026",
                  [Factura("USMX457930", "02/09/2026", "USA", ["JF7842", "JF7843", "JF8110"]),
                   Factura("USMX457988", "04/09/2026", "USA", ["JR2207", "JC5531"])]),
        Pedimento("26 43 3812 6006044", "cuarenta.pdf", "IN", 19.9640, "27/11/2026", "28/11/2026",
                  [Factura("USMX459120", "20/11/2026", "USA", g[:20]), Factura("USMX459121", "20/11/2026", "USA", g[20:])]),
        Pedimento("26 43 3812 6006120", "sin_pagar.pdf", "IN", 20.0110, "18/12/2026", None,
                  [Factura("USMX459300", "10/12/2026", "USA", ["JF9300", "JF9301"])]),
    ]


def verdad(p: Pedimento, cat: dict[str, Herramienta]) -> dict:
    partidas = [{"serie": s, "parte": cat[s].parte, "fraccion": cat[s].fraccion.replace(".", ""), "pais_od": cat[s].origen,
                 "factura": f.numero} for f in p.facturas for s in f.series]
    return {"numero": p.numero, "fecha_pago": p.fecha_pago or "", "estado": "pagado" if p.fecha_pago else "sin_pagar",
            "partidas": partidas}


# ------------------------------------------------------------------ cómo se maltrata un documento
def _hojas(pdf: Path, dpi: int) -> list[Image.Image]:
    doc = pdfium.PdfDocument(str(pdf))
    hojas = [pg.render(scale=dpi / 72).to_pil().convert("L") for pg in doc]
    doc.close()
    return hojas


def _escaneo(img: Image.Image, rnd: random.Random, giro=0.6, ruido=0.05, blur=0.4) -> Image.Image:
    img = img.rotate(rnd.uniform(-giro, giro), fillcolor=255, resample=Image.BICUBIC)
    img = Image.blend(img, Image.effect_noise(img.size, 20).convert("L"), ruido)
    return img.filter(ImageFilter.GaussianBlur(blur)) if blur else img


def _foto(img: Image.Image, rnd: random.Random) -> Image.Image:
    """Foto de celular: en perspectiva, con una sombra y algo de desenfoque, sobre un escritorio."""
    a = np.array(img)
    h, w = a.shape
    m = int(w * 0.04)
    org = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    dst = np.float32([[m + rnd.randint(0, m), m], [w - m, rnd.randint(0, m)], [w - rnd.randint(0, m), h - m],
                      [rnd.randint(0, m), h - rnd.randint(0, m)]])
    a = cv2.warpPerspective(a, cv2.getPerspectiveTransform(org, dst), (w, h), borderValue=95)
    yy, xx = np.mgrid[0:h, 0:w]
    sombra = 1 - 0.38 * np.clip(1 - np.hypot(xx - w * 0.85, yy - h * 0.15) / (w * 0.9), 0, 1)
    a = (a * sombra * 0.92 + 10).clip(0, 255).astype(np.uint8)
    return Image.fromarray(cv2.GaussianBlur(a, (0, 0), 0.9))


def _fax(img: Image.Image) -> Image.Image:
    """Fax/fotocopia mala: 200 × 100 ppp, blanco y negro duro."""
    w, h = img.size
    img = img.resize((w, h // 2), Image.BILINEAR).resize((w, h), Image.NEAREST)
    return img.point(lambda v: 0 if v < 150 else 255)


def _sello(img: Image.Image, rnd: random.Random) -> Image.Image:
    """Sello de recibido y firma a mano encima del texto."""
    img = img.convert("RGB")
    d = ImageDraw.Draw(img)
    w, h = img.size
    for _ in range(2):
        cx, cy, r = rnd.randint(w // 4, 3 * w // 4), rnd.randint(h // 4, 3 * h // 4), w // 9
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(60, 60, 170), width=max(3, w // 300))
        try:
            fuente = ImageFont.truetype("DejaVuSans-Bold.ttf", w // 45)
        except OSError:
            fuente = ImageFont.load_default()
        d.text((cx - r * 0.75, cy - w // 90), "RECIBIDO ALMACEN", fill=(60, 60, 170), font=fuente)
    pts = [(rnd.randint(w // 2, w - 50), rnd.randint(h - h // 6, h - 40))]
    for _ in range(30):
        x, y = pts[-1]
        pts.append((x + rnd.randint(-30, 40), y + rnd.randint(-25, 25)))
    d.line(pts, fill=(20, 20, 90), width=max(2, w // 500))
    return img.convert("L")


def _fotocopia(img: Image.Image) -> Image.Image:
    """Fotocopia de fotocopia: fondo gris, poco contraste, texto 'comido'."""
    a = np.array(img).astype(np.float32)
    a = 90 + a * 0.55
    a = cv2.erode(a, np.ones((2, 2), np.uint8))
    return Image.fromarray(a.clip(0, 255).astype(np.uint8))


VARIANTES = {
    # nombre: (descripción, dpi de origen, función)
    "pdf_texto": ("PDF original del sistema (con texto)", None, None),
    "escaneo_300": ("Escaneo 300 ppp", 300, lambda im, r: _escaneo(im, r)),
    "escaneo_200": ("Escaneo 200 ppp (típico de oficina)", 200, lambda im, r: _escaneo(im, r)),
    "escaneo_150": ("Escaneo 150 ppp", 150, lambda im, r: _escaneo(im, r)),
    "escaneo_120": ("Escaneo 120 ppp", 120, lambda im, r: _escaneo(im, r, blur=0)),
    "escaneo_100": ("Escaneo 100 ppp", 100, lambda im, r: _escaneo(im, r, blur=0)),
    "chueco_3g": ("Escaneo chueco (3°)", 200, lambda im, r: im.rotate(3, fillcolor=255, resample=Image.BICUBIC)),
    "borroso": ("Borroso (fuera de foco)", 200, lambda im, r: _escaneo(im, r, blur=1.3)),
    "ruido": ("Mucho ruido / manchas", 200, lambda im, r: _escaneo(im, r, ruido=0.22)),
    "jpeg_malo": ("JPEG muy comprimido (WhatsApp)", 150, None),
    "foto_celular": ("Foto con celular (perspectiva y sombra)", 220, lambda im, r: _foto(_escaneo(im, r), r)),
    "fax": ("Fax o fotocopia en blanco y negro", 200, lambda im, r: _fax(im)),
    "fotocopia": ("Fotocopia de fotocopia (poco contraste)", 200, lambda im, r: _fotocopia(_escaneo(im, r))),
    "sello_firma": ("Con sello y firma encima", 200, lambda im, r: _sello(_escaneo(im, r), r)),
}


def maltrata(pdf: Path, variante: str, destino: Path, semilla: int = 0) -> Path:
    _, dpi, fn = VARIANTES[variante]
    if dpi is None:
        return pdf
    rnd = random.Random(semilla)
    hojas = []
    for im in _hojas(pdf, dpi):
        if variante == "jpeg_malo":
            buf = io.BytesIO()
            _escaneo(im, rnd).save(buf, "JPEG", quality=22)
            im = Image.open(io.BytesIO(buf.getvalue())).convert("L")
        else:
            im = fn(im, rnd)
        hojas.append(im.convert("RGB"))
    hojas[0].save(destino, "PDF", resolution=dpi, save_all=True, append_images=hojas[1:])
    return destino


# ------------------------------------------------------------------ medición
def _igual(a: str, b: str) -> bool:
    return clave_difusa(a) == clave_difusa(b)


def evalua(pdf: Path, ver: dict) -> dict:
    inicio = time.perf_counter()
    doc = leer(pdf.name, pdf.read_bytes())
    seg = time.perf_counter() - inicio
    p = extraccion.pedimento(doc.texto)
    (SALIDA / "textos").mkdir(parents=True, exist_ok=True)
    (SALIDA / "textos" / f"{pdf.stem}.txt").write_text(doc.texto, encoding="utf-8")
    leidas = {clave_difusa(x["serie"]): x for x in p["partidas"] if x.get("serie")}
    campos = {"serie": 0, "parte": 0, "fraccion": 0, "pais_od": 0, "factura": 0}
    for v in ver["partidas"]:
        x = leidas.get(clave_difusa(v["serie"]))
        if not x:
            continue
        campos["serie"] += 1
        campos["parte"] += _igual(x.get("parte", ""), v["parte"])
        campos["fraccion"] += x.get("fraccion") == v["fraccion"]
        campos["pais_od"] += x.get("pais_od") == v["pais_od"]
        campos["factura"] += _igual(x.get("factura", ""), v["factura"])
    # Búsqueda como la haría el usuario: escribe la serie y revisa pedimento y país
    ind = Indice([{"id": "d1", "nombre": pdf.name, "tipo": "pedimento", "datos": p, "paginas": len(doc.paginas),
                   "ocr_paginas": sum(doc.ocr)}])
    from app.extraccion import _un_cambio
    encontradas = correctas = aproximadas = 0
    for v in ver["partidas"]:
        r = ind.buscar(v["serie"], limite=1)
        if r and _un_cambio(clave_difusa(r[0]["serie"]), clave_difusa(v["serie"])):
            aproximadas += 1   # aparece como primer resultado aunque el OCR haya cambiado un carácter
        if r and _igual(r[0]["serie"], v["serie"]):
            encontradas += 1
            correctas += (r[0]["pais_origen"] == v["pais_od"] and r[0]["htc_mx"] == "8207.19.91"
                          and (r[0]["pedimento"] == ver["numero"] or bool(p.get("numero_dudoso"))))
    n = len(ver["partidas"])
    return {"hojas": len(doc.paginas), "ocr": sum(doc.ocr), "segundos": round(seg, 2),
            "seg_por_hoja": round(seg / max(1, len(doc.paginas)), 2), "partidas": n,
            "campos": {k: round(100 * c / n, 1) for k, c in campos.items()},
            "busqueda_encontradas": round(100 * encontradas / n, 1), "busqueda_correctas": round(100 * correctas / n, 1),
            "busqueda_aproximada": round(100 * aproximadas / n, 1),
            "numero_ok": p["numero"] == ver["numero"], "numero_avisado": bool(p.get("numero_dudoso")), "fecha_pago_ok": p["fecha_pago"] == ver["fecha_pago"],
            "estado_ok": p["estado_pago"] == ver["estado"], "estado_leido": p["estado_pago"],
            "partidas_leidas": len(p["partidas"]),
            "falsos_pagados": int(ver["estado"] != "pagado" and p["estado_pago"] == "pagado")}


def _tarea(args):
    caso, variante, pdf, ver, tmp = args
    destino = maltrata(Path(pdf), variante, Path(tmp) / f"{caso}_{variante}.pdf", semilla=hash((caso, variante)) % 1000)
    r = evalua(destino, ver)
    r.update({"caso": caso, "variante": variante})
    print(f"  {caso:10s} {variante:13s} serie {r['campos']['serie']:5.1f}%  búsqueda ok {r['busqueda_correctas']:5.1f}%  "
          f"estado {'ok' if r['estado_ok'] else 'MAL'}  {r['seg_por_hoja']:.1f} s/hoja", flush=True)
    return r


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rapida", action="store_true", help="omite el escaneo del pedimento de 75 hojas")
    ap.add_argument("--solo-largo", action="store_true", help="solo el pedimento de 75 hojas escaneado")
    ap.add_argument("--procesos", type=int, default=os.cpu_count() or 2)
    a = ap.parse_args()
    SALIDA.mkdir(exist_ok=True)
    cat = catalogo()
    normales = casos(cat)              # antes de agregar las series del largo (si no, se mezclan)
    largo = pedimento_largo(cat)
    tmp = Path(tempfile.mkdtemp())
    tareas = []
    for p in normales:
        pdf = tmp / p.archivo
        dibujar_pedimento(p, cat, pdf)
        ver = verdad(p, cat)
        tareas += [(pdf.stem, v, str(pdf), ver, str(tmp)) for v in VARIANTES]
    pdf_largo = tmp / largo.archivo
    dibujar_pedimento(largo, cat, pdf_largo)
    ver_largo = verdad(largo, cat)
    tareas.append(("largo", "pdf_texto", str(pdf_largo), ver_largo, str(tmp)))
    if not a.rapida:
        tareas.append(("largo", "escaneo_200", str(pdf_largo), ver_largo, str(tmp)))
    if a.solo_largo:
        tareas = [x for x in tareas if x[0] == "largo" and x[1] != "pdf_texto"]
        r = _tarea(tareas[0])
        anteriores = json.loads((SALIDA / "resultados.json").read_text(encoding="utf-8"))
        anteriores = [x for x in anteriores if not (x["caso"] == "largo" and x["variante"] == r["variante"])] + [r]
        (SALIDA / "resultados.json").write_text(json.dumps(anteriores, ensure_ascii=False, indent=1), encoding="utf-8")
        escribe_md(anteriores, 0)
        return
    print(f"Evaluando {len(tareas)} combinaciones con {a.procesos} procesos…", flush=True)
    t0 = time.perf_counter()
    with ProcessPoolExecutor(a.procesos) as ex:
        resultados = list(ex.map(_tarea, tareas))
    (SALIDA / "resultados.json").write_text(json.dumps(resultados, ensure_ascii=False, indent=1), encoding="utf-8")
    escribe_md(resultados, time.perf_counter() - t0)
    print(f"Listo en {time.perf_counter() - t0:.0f} s → {SALIDA}")


def escribe_md(res: list[dict], seg: float) -> None:
    filas = ["| Calidad del documento | Series encontradas | Herramienta encontrada con país y HTC correctos | Fracción | "
             "País de origen | Factura | Estado de pago correcto | Número de pedimento | Segundos por hoja |",
             "|---|---|---|---|---|---|---|---|---|"]
    normales = [r for r in res if r["caso"] != "largo"]

    def num(rs):
        ok = sum(r["numero_ok"] for r in rs)
        avis = sum(not r["numero_ok"] and r.get("numero_avisado", False) for r in rs)
        mal = len(rs) - ok - avis
        return f"{ok}/{len(rs)}" + (f", {avis} con aviso" if avis else "") + (f", **{mal} mal sin aviso**" if mal else "")

    for v, (desc, _, _) in VARIANTES.items():
        rs = [r for r in normales if r["variante"] == v]
        if not rs:
            continue
        n = sum(r["partidas"] for r in rs)
        prom = lambda k: sum(r["campos"][k] * r["partidas"] for r in rs) / n  # noqa: E731
        busq = sum(r["busqueda_correctas"] * r["partidas"] for r in rs) / n
        filas.append(f"| {desc} | {prom('serie'):.1f}% | {busq:.1f}% | {prom('fraccion'):.1f}% | {prom('pais_od'):.1f}% | "
                     f"{prom('factura'):.1f}% | {sum(r['estado_ok'] for r in rs)}/{len(rs)} | {num(rs)} | "
                     f"{sum(r['seg_por_hoja'] for r in rs) / len(rs):.1f} |")
    largo = [r for r in res if r["caso"] == "largo"]
    lineas = [f"| {VARIANTES[r['variante']][0]} | {r['hojas']} | {r['partidas']} | {r['campos']['serie']:.1f}% | "
              f"{r.get('busqueda_aproximada', r['busqueda_encontradas']):.1f}% | {num([r])} | "
              f"{'correcto' if r['estado_ok'] else 'incorrecto'} | {r['segundos'] / 60:.1f} min |" for r in largo]
    falsos = sum(r["falsos_pagados"] for r in res)
    md = [
        "# Evaluación de precisión", "",
        "Pedimentos ficticios con respuesta conocida, \"maltratados\" como en la vida real (escaneos de baja resolución, "
        "chuecos, borrosos, fotos de celular, fax, JPEG de WhatsApp, sellos encima). Se generan y se miden con "
        "`python -m scripts.evaluar`. Cada fila suma 3 pedimentos (corto de 5 partidas, uno de 40 partidas y uno sin pagar "
        "de 2; 47 partidas en total). Los porcentajes son sobre todas las partidas.", "",
        "- **Series encontradas**: partidas cuya serie se leyó exacta.",
        "- **Herramienta encontrada…**: al escribir la serie, el primer resultado es la herramienta correcta, con su país de "
        "origen y HTC correctos y ligada a su pedimento (o con aviso de confirmar el número).",
        "- **Número de pedimento**: correcto, leído con dudas y marcado para confirmar, o mal **sin aviso** (lo peligroso).", "",
        *filas, "",
        "## Pedimento largo (75 hojas, 960 partidas)", "",
        "| Documento | Hojas | Partidas | Series exactas | Aparece como primer resultado al buscar la serie | "
        "Número de pedimento | Estado de pago | Tiempo total (1 núcleo) |", "|---|---|---|---|---|---|---|---|", *lineas, "",
        f"**Pedimentos sin pagar marcados como pagados por error: {falsos}** de {len(res)} lecturas "
        "(el error más caro: exportar con un pedimento que no sirve).", "",
        "Equipo de prueba: 2 núcleos, sin GPU. En una computadora de oficina normal (4–8 núcleos) es igual o más rápido.",
    ]
    (SALIDA / "RESULTADOS.md").write_text("\n".join(md) + "\n", encoding="utf-8")

if __name__ == "__main__":
    main()
