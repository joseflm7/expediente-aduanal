"""Genera pedimentos y facturas FICTICIOS para la demo y las pruebas.

Todo es inventado: empresas, RFC, números de pedimento, series y montos. El formato del pedimento imita
la forma impresa (encabezado, cuadro de liquidación, facturas, partidas y certificación de pago).

Lo que incluye a propósito:
- Pedimentos en PDF con texto y otros "escaneados" (solo imagen), para probar la lectura con OCR.
- Un pedimento largo (40 partidas) y una versión SIN PAGAR de un pedimento que también existe pagado.
- Facturas con prefijo de ruta (USMX, ITMX, NOMX, GBMX) y una sin prefijo; una llega como foto (JPG).
- Inconsistencias: un país de origen distinto entre factura y pedimento, una serie que está en la factura
  pero no en el pedimento y una barrena hecha en China que viaja desde Estados Unidos.

Uso: python scripts/generar_ejemplo.py   →  datos_ejemplo/
"""
from __future__ import annotations

import io
import random
import shutil
from dataclasses import dataclass, field
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image, ImageFilter
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

RAIZ = Path(__file__).resolve().parent.parent
SALIDA = RAIZ / "datos_ejemplo"
ANCHO, ALTO = letter
M = 28  # margen

IMPORTADOR = {"rfc": "PDG150301AB2", "nombre": "PERFORACIONES DEMO DEL GOLFO, S.A. DE C.V.",
              "domicilio": "AV. PUERTO DEMO 120, COL. CENTRO, VERACRUZ, VER. C.P. 91700"}
AGENTE = {"nombre": "LUIS ALBERTO RAMOS DEMO", "rfc": "RADL700101AB1", "patente": "3812"}

PROVEEDORES = {
    "USA": {"id": "74-1234567", "nombre": "DEMO DRILLING TECHNOLOGIES INC.", "dom": "1200 DEMO PARKWAY, HOUSTON, TX 77032, USA",
            "prefijo": "USMX", "moneda": "USD"},
    "ITA": {"id": "IT01234567890", "nombre": "TECNOPERFORAZIONI DEMO S.R.L.", "dom": "VIA DEMO 45, RAVENNA 48122, ITALIA",
            "prefijo": "ITMX", "moneda": "EUR"},
    "NOR": {"id": "NO912345678", "nombre": "NORDIC DRILL DEMO AS", "dom": "DEMOVEGEN 8, STAVANGER 4020, NORUEGA",
            "prefijo": "NOMX", "moneda": "USD"},
    "GBR": {"id": "GB123456789", "nombre": "DEMO BITS UK LTD", "dom": "12 DEMO ROAD, ABERDEEN AB12 3CD, REINO UNIDO",
            "prefijo": "GBMX", "moneda": "USD"},
}


ISO2 = {"USA": "US", "ITA": "IT", "NOR": "NO", "GBR": "GB", "CHN": "CN", "DEU": "DE"}


@dataclass
class Herramienta:
    serie: str
    parte: str
    desc_es: str
    desc_en: str
    origen: str          # país de fabricación (ISO 3)
    fraccion: str = "8207.19.91"
    nico: str = "05"
    valor: float = 0.0   # USD
    modelo: str = ""
    iadc: str = ""


def _barrena_pdc(serie, parte, medida, modelo, iadc, origen, valor):
    return Herramienta(serie, parte, f"BARRENA PDC {medida} IN MOD {modelo} IADC {iadc}",
                       f"PDC DRILL BIT {medida} IN {modelo} IADC {iadc}", origen, valor=valor, modelo=modelo, iadc=iadc)


def _tricono(serie, parte, medida, iadc, origen, valor):
    return Herramienta(serie, parte, f"BARRENA TRICONICA {medida} IN IADC {iadc}",
                       f"TRICONE BIT {medida} IN IADC {iadc}", origen, valor=valor, iadc=iadc)


def catalogo() -> dict[str, Herramienta]:
    h = [
        _barrena_pdc("JF7842", "100-2245", "8 1/2", "XD616", "M323", "USA", 28500),
        _barrena_pdc("JF7843", "100-2245", "8 1/2", "XD616", "M323", "USA", 28500),
        _barrena_pdc("JF8110", "100-3310", "12 1/4", "XS519", "S323", "USA", 41200),
        _tricono("JR2207", "200-1175", "17 1/2", "437X", "USA", 19800),
        Herramienta("JC5531", "300-0420", "CORTADORES PDC 16 MM CAJA CON 50 PZAS", "PDC CUTTERS 16 MM BOX 50 PCS",
                    "USA", nico="06", valor=9750),
        _barrena_pdc("IT88213", "IT-4410", "8 1/2", "XD713", "M333", "ITA", 31200),
        _barrena_pdc("IT88214", "IT-4410", "8 1/2", "XD713", "M333", "ITA", 31200),
        Herramienta("IT90551", "IT-6021", "AMPLIADOR 8 1/2 X 9 7/8 IN", "HOLE OPENER 8 1/2 X 9 7/8 IN",
                    "ITA", nico="99", valor=22400),
        _barrena_pdc("IT88301", "IT-4420", "6 1/8", "XD516", "M423", "DEU", 17900),   # país distinto en la factura
        _barrena_pdc("NO5530", "NO-1180", "12 1/4", "XS616", "S333", "NOR", 43800),
        _barrena_pdc("NO5531", "NO-1180", "12 1/4", "XS616", "S333", "NOR", 43800),
        _tricono("NO6012", "NO-2290", "26", "117", "NOR", 35600),
        _barrena_pdc("NO5544", "NO-1190", "8 1/2", "XD616", "M323", "NOR", 29900),
        _barrena_pdc("JF9001", "100-2260", "8 1/2", "XD619", "M343", "CHN", 21800),   # fabricada en China, viaja de EE. UU.
        _barrena_pdc("JF9002", "100-2260", "8 1/2", "XD619", "M343", "CHN", 21800),
        _barrena_pdc("JF9150", "100-3320", "12 1/4", "XS616", "S333", "USA", 42100),
        _barrena_pdc("GB3307", "GB-0815", "16", "XS519", "S223", "GBR", 52700),
        _barrena_pdc("GB3308", "GB-0815", "16", "XS519", "S223", "GBR", 52700),
        _barrena_pdc("JF9300", "100-2245", "8 1/2", "XD616", "M323", "USA", 28900),     # pedimento aún sin pagar
        _barrena_pdc("JF9301", "100-3310", "12 1/4", "XS519", "S323", "USA", 41600),
        _barrena_pdc("NO5600", "NO-1180", "12 1/4", "XS616", "S333", "NOR", 44100),     # factura sin pedimento
    ]
    # Lote grande para el pedimento largo: 40 barrenas
    medidas = [("6 1/8", "XD513", "M423", 16500), ("8 1/2", "XD616", "M323", 28500), ("8 3/4", "XD616", "M323", 29400),
               ("12 1/4", "XS519", "S323", 41200), ("17 1/2", "XS619", "S223", 58800)]
    for i in range(40):
        med, mod, iadc, val = medidas[i % len(medidas)]
        h.append(_barrena_pdc(f"JL{6000 + i * 7}", f"100-{4000 + (i % len(medidas)) * 15}", med, mod, iadc, "USA", val))
    return {x.serie: x for x in h}


@dataclass
class Factura:
    numero: str
    fecha: str
    pais: str            # país del proveedor (de donde sale)
    series: list[str]
    incoterm: str = "DAP"
    extra_series: list[str] = field(default_factory=list)       # vienen en la factura pero no en el pedimento
    origen_factura: dict[str, str] = field(default_factory=dict)  # país de origen distinto al del pedimento


@dataclass
class Pedimento:
    numero: str
    archivo: str
    clave: str
    tipo_cambio: float
    fecha_entrada: str
    fecha_pago: str | None
    facturas: list[Factura]
    medio: str = "1"
    escaneado: bool = False
    guia: str = ""
    contenedor: str = ""


def _fmt(n: float, dec: int = 2) -> str:
    return f"{n:,.{dec}f}"


# ---------------------------------------------------------------- pedimento
class Hoja:
    def __init__(self, c: canvas.Canvas, titulo: str, total_paginas_marca: str, encabezado: str = ""):
        self.c = c
        self.encabezado = encabezado
        self.titulo = titulo
        self.y = ALTO - M
        self.pagina = 0
        self.marca = total_paginas_marca
        self.nueva()

    def nueva(self):
        if self.pagina:
            self.c.showPage()
        self.pagina += 1
        c = self.c
        c.setLineWidth(0.6)
        c.setFont("Helvetica-Bold", 11)
        c.drawCentredString(ANCHO / 2, ALTO - M - 4, self.titulo)
        c.setFont("Helvetica", 7)
        c.drawRightString(ANCHO - M, ALTO - M - 4, f"Página {self.pagina} de {self.marca}")
        self.y = ALTO - M - 14
        if self.pagina > 1 and self.encabezado:   # hojas secundarias: se repite el número de pedimento (como el formato oficial)
            c.setFont("Helvetica-Bold", 7)
            c.rect(M, self.y - 11, ANCHO - 2 * M, 11)
            c.drawString(M + 2, self.y - 8, self.encabezado)
            self.y -= 13

    def espacio(self, alto):
        if self.y - alto < M + 20:
            self.nueva()

    def barra(self, texto):
        self.espacio(14)
        c = self.c
        c.setFillGray(0.85)
        c.rect(M, self.y - 10, ANCHO - 2 * M, 10, fill=1, stroke=1)
        c.setFillGray(0)
        c.setFont("Helvetica-Bold", 7.5)
        c.drawCentredString(ANCHO / 2, self.y - 7.6, texto)
        self.y -= 10

    def fila(self, celdas: list[tuple[float, str]], alto=11, bold=False, borde=True):
        """celdas: (ancho relativo, texto)."""
        self.espacio(alto)
        c = self.c
        total = sum(w for w, _ in celdas)
        x = M
        disponible = ANCHO - 2 * M
        c.setFont("Helvetica-Bold" if bold else "Helvetica", 7)
        for w, texto in celdas:
            ancho = disponible * w / total
            if borde:
                c.rect(x, self.y - alto, ancho, alto)
            c.drawString(x + 2, self.y - alto + 3.2, texto)
            x += ancho
        self.y -= alto

    def texto(self, lineas: list[str], tam=7, bold=False):
        c = self.c
        for ln in lineas:
            self.espacio(9)
            c.setFont("Helvetica-Bold" if bold else "Helvetica", tam)
            c.drawString(M + 2, self.y - 8, ln)
            self.y -= 9


def dibujar_pedimento(p: Pedimento, cat: dict[str, Herramienta], destino: Path) -> None:
    partidas = []
    for f in p.facturas:
        for s in f.series:
            partidas.append((cat[s], f))
    valor_usd = sum(h.valor for h, _ in partidas)
    valor_aduana = round(valor_usd * p.tipo_cambio, 0)
    dta = round(valor_aduana * 0.008, 0)
    iva = round((valor_aduana + dta) * 0.16, 0)
    prv = 290
    iva_prv = round(prv * 0.16, 0)
    temporal = p.clave == "IN"

    # Primero se calcula cuántas páginas salen, para poner "Página X de N"
    for paso in ("medir", "dibujar"):
        buf = io.BytesIO() if paso == "medir" else str(destino)
        c = canvas.Canvas(buf, pagesize=letter)
        c.setTitle(f"Pedimento {p.numero}")
        h = Hoja(c, "PEDIMENTO", str(total) if paso == "dibujar" else "?",
                 encabezado=f"NUM. PEDIMENTO: {p.numero}   T. OPER: IMP   CVE. PEDIMENTO: {p.clave}   RFC: {IMPORTADOR['rfc']}")
        h.fila([(3, f"NUM. PEDIMENTO: {p.numero}"), (1.2, "T. OPER: IMP"), (1.4, f"CVE. PEDIMENTO: {p.clave}"),
                (1.4, f"REGIMEN: {'TEM' if temporal else 'IMD'}"), (2.2, "CERTIFICACIONES")], bold=True)
        h.fila([(1.3, "DESTINO: 9"), (1.7, f"TIPO CAMBIO: {p.tipo_cambio:.4f}"),
                (2.2, f"PESO BRUTO: {_fmt(len(partidas) * 412.5, 3)}"), (1.6, "ADUANA E/S: 430"), (2.2, "")])
        h.barra("MEDIOS DE TRANSPORTE")
        h.fila([(2, f"ENTRADA/SALIDA: {p.medio}"), (1.4, f"ARRIBO: {p.medio}"), (1.4, f"SALIDA: {p.medio}"),
                (3, f"VALOR DOLARES: {_fmt(valor_usd)}"), (2.2, "")])
        h.fila([(4.8, ""), (3, f"VALOR ADUANA: {_fmt(valor_aduana, 0)}"), (2.2, "")])
        h.fila([(4.8, ""), (3, f"PRECIO PAGADO/VALOR COMERCIAL: {_fmt(valor_aduana, 0)}"), (2.2, "")])
        h.barra("DATOS DEL IMPORTADOR / EXPORTADOR")
        h.fila([(2.2, f"RFC: {IMPORTADOR['rfc']}"), (7.8, f"NOMBRE, DENOMINACION O RAZON SOCIAL: {IMPORTADOR['nombre']}")])
        h.fila([(10, f"DOMICILIO: {IMPORTADOR['domicilio']}")])
        h.fila([(2, "VAL. SEGUROS: 0"), (2, "SEGUROS: 0"), (2, f"FLETES: {_fmt(len(partidas) * 850, 0)}"),
                (2, "EMBALAJES: 0"), (2, "OTROS INCREMENTABLES: 0")])
        h.fila([(5, f"ACUSE ELECTRONICO DE VALIDACION: {p.numero[-7:]}A{p.numero[3:5]}"),
                (5, "CLAVE DE LA SECCION ADUANERA DE DESPACHO: 430")])
        h.barra("FECHAS")
        h.fila([(5, f"ENTRADA: {p.fecha_entrada}"), (5, f"PAGO: {p.fecha_pago or ''}")])
        h.barra("CUADRO DE LIQUIDACION")
        h.fila([(2, "CONCEPTO"), (1, "F.P."), (2, "IMPORTE"), (5, "TOTALES")], bold=True)
        fp = "21" if temporal else "0"
        h.fila([(2, "DTA"), (1, "0"), (2, _fmt(dta, 0)), (5, f"EFECTIVO: {_fmt(dta + prv + iva_prv + (0 if temporal else iva), 0)}")])
        h.fila([(2, "IVA"), (1, fp), (2, _fmt(iva, 0)), (5, f"OTROS: {_fmt(iva if temporal else 0, 0)}")])
        h.fila([(2, "IGI"), (1, "0"), (2, "0"), (5, f"TOTAL: {_fmt(dta + iva + prv + iva_prv, 0)}")])
        h.fila([(2, "PRV"), (1, "0"), (2, _fmt(prv, 0)), (5, "")])
        h.fila([(2, "IVA PRV"), (1, "0"), (2, _fmt(iva_prv, 0)), (5, "")])

        prov_vistos = []
        for f in p.facturas:
            if f.pais not in prov_vistos:
                prov_vistos.append(f.pais)
        for pais in prov_vistos:
            pv = PROVEEDORES[pais]
            h.barra("DATOS DEL PROVEEDOR O COMPRADOR")
            h.fila([(2.2, f"ID. FISCAL: {pv['id']}"), (4, f"NOMBRE: {pv['nombre']}"), (1.4, "VINCULACION: SI")])
            h.fila([(10, f"DOMICILIO: {pv['dom']}")])
            h.fila([(2.1, "NUM. FACTURA"), (1.4, "FECHA"), (1.1, "INCOTERM"), (1.2, "MONEDA FACT"), (1.6, "VAL.MON.FACT"),
                    (1.2, "FACTOR MON"), (1.4, "VAL. DOLARES")], bold=True)
            for f in p.facturas:
                if f.pais != pais:
                    continue
                v = sum(cat[s].valor for s in f.series)
                factor = 1.0 if pv["moneda"] == "USD" else 1.0850
                h.fila([(2.1, f.numero), (1.4, f.fecha), (1.1, f.incoterm), (1.2, pv["moneda"]), (1.6, _fmt(v / factor)),
                        (1.2, f"{factor:.4f}"), (1.4, _fmt(v))])
        h.barra("TRANSPORTE / GUIA / CONTENEDOR")
        h.fila([(5, f"NUMERO (GUIA/ORDEN EMBARQUE): {p.guia}"), (5, f"CONTENEDOR: {p.contenedor}")])
        h.barra("PARTIDAS")
        h.fila([(0.6, "SEC"), (1.5, "FRACCION"), (0.8, "NICO"), (0.7, "VINC"), (0.9, "MET VAL"), (0.7, "UMC"),
                (1.3, "CANTIDAD UMC"), (0.7, "UMT"), (1.3, "CANTIDAD UMT"), (0.8, "P.V/C"), (0.8, "P.O/D")], bold=True)
        for i, (herr, f) in enumerate(partidas, start=1):
            h.espacio(64)
            h.fila([(0.6, str(i)), (1.5, herr.fraccion.replace(".", "")), (0.8, herr.nico), (0.7, "1"), (0.9, "1"), (0.7, "6"),
                    (1.3, "1.000"), (0.7, "6"), (1.3, "1.000"), (0.8, f.pais), (0.8, herr.origen)])
            va = round(herr.valor * p.tipo_cambio, 0)
            h.texto([f"DESCRIPCION: {herr.desc_es}",
                     f"VAL ADU/USD: {_fmt(va, 0)}   IMP. PRECIO PAG.: {_fmt(va, 0)}   PRECIO UNIT.: {_fmt(va, 2)}   VAL. AGREG.: 0",
                     f"NUM. SERIE: {herr.serie}   NUM. PARTE: {herr.parte}   FACTURA: {f.numero}",
                     f"CONTRIBUCIONES: IVA TASA 16.0000 F.P. {fp} IMPORTE {_fmt(round(va * 0.16, 0), 0)}   IGI TASA 0.0000 F.P. 0 IMPORTE 0"])
            h.y -= 2
        h.barra("OBSERVACIONES")
        h.texto(["LAS MERCANCIAS SE IMPORTAN TEMPORALMENTE PARA SU USO EN OPERACIONES DE PERFORACION." if temporal
                 else "IMPORTACION DEFINITIVA DE HERRAMIENTAS DE PERFORACION."])
        h.barra("AGENTE ADUANAL, APODERADO ADUANAL O ALMACEN")
        h.texto([f"NOMBRE O RAZ. SOC: {AGENTE['nombre']}   RFC: {AGENTE['rfc']}   PATENTE O AUTORIZACION: {AGENTE['patente']}",
                 "DECLARO BAJO PROTESTA DE DECIR VERDAD, EN LOS TERMINOS DE LO DISPUESTO POR EL ARTICULO 81 DE LA LEY ADUANERA."])
        # Certificación de pago (solo si está pagado)
        h.espacio(48)
        c.rect(ANCHO - M - 210, h.y - 44, 210, 42)
        c.setFont("Helvetica-Bold", 7)
        if p.fecha_pago:
            c.drawString(ANCHO - M - 205, h.y - 12, "PAGO ELECTRONICO")
            c.setFont("Helvetica", 7)
            c.drawString(ANCHO - M - 205, h.y - 22, f"BANCO: BANCO DEMO, S.A.   FECHA DE PAGO: {p.fecha_pago}")
            c.drawString(ANCHO - M - 205, h.y - 31, f"NUM. OPERACION BANCARIA: {abs(hash(p.numero)) % 10**10:010d}")
            c.drawString(ANCHO - M - 205, h.y - 40, f"LINEA DE CAPTURA: 0326{p.numero.replace(' ', '')[-9:]}PDG")
        else:
            c.drawString(ANCHO - M - 205, h.y - 12, "CERTIFICACION DE PAGO:")
        h.y -= 50
        total = h.pagina
        c.save()


# ---------------------------------------------------------------- factura comercial
def dibujar_factura(f: Factura, cat: dict[str, Herramienta], destino: Path) -> None:
    pv = PROVEEDORES[f.pais]
    c = canvas.Canvas(str(destino), pagesize=letter)
    c.setTitle(f"Commercial invoice {f.numero}")
    y = ALTO - 40
    c.setFont("Helvetica-Bold", 15)
    c.drawString(40, y, "COMMERCIAL INVOICE")
    c.setFont("Helvetica", 9)
    c.drawRightString(ANCHO - 40, y, f"Invoice No.: {f.numero}")
    c.drawRightString(ANCHO - 40, y - 12, f"Date: {f.fecha}")
    c.drawRightString(ANCHO - 40, y - 24, f"Incoterm: {f.incoterm}   Currency: {pv['moneda']}")
    y -= 50
    c.setFont("Helvetica-Bold", 9)
    c.drawString(40, y, "Shipper / Exporter")
    c.drawString(320, y, "Consignee / Importer")
    c.setFont("Helvetica", 8.5)
    for i, (a, b) in enumerate([(pv["nombre"], IMPORTADOR["nombre"]), (pv["dom"][:48], IMPORTADOR["domicilio"][:52]),
                                (f"Tax ID: {pv['id']}", f"RFC: {IMPORTADOR['rfc']}")]):
        c.drawString(40, y - 12 - i * 11, a)
        c.drawString(320, y - 12 - i * 11, b)
    y -= 62
    cols = [(40, "Item"), (68, "Description"), (262, "Part No."), (318, "Serial No."), (378, "COO"), (408, "HTS Code"),
            (470, "Qty"), (494, "Amount")]
    c.setFillGray(0.88)
    c.rect(36, y - 4, ANCHO - 72, 14, fill=1, stroke=0)
    c.setFillGray(0)
    c.setFont("Helvetica-Bold", 7.5)
    for x, t in cols:
        c.drawString(x, y, t)
    y -= 16
    c.setFont("Helvetica", 7.5)
    total = 0.0
    factor = 1.0 if pv["moneda"] == "USD" else 1.0850
    for i, s in enumerate(f.series + f.extra_series, start=1):
        h = cat[s]
        monto = h.valor / factor
        total += monto
        coo = f.origen_factura.get(s, h.origen)
        hts = "8207.19.6070" if h.nico != "99" else "8207.19.6090"
        if y < 80:
            c.showPage()
            y = ALTO - 60
            c.setFont("Helvetica", 7.5)
        c.drawString(40, y, str(i))
        c.drawString(68, y, h.desc_en[:48])
        c.drawString(262, y, h.parte)
        c.drawString(318, y, h.serie)
        c.drawString(378, y, ISO2[coo])
        c.drawString(408, y, hts)
        c.drawString(470, y, "1")
        c.drawString(494, y, f"{monto:,.2f}")
        y -= 13
    y -= 6
    c.line(36, y + 8, ANCHO - 36, y + 8)
    c.setFont("Helvetica-Bold", 9)
    c.drawRightString(ANCHO - 40, y - 4, f"TOTAL {pv['moneda']}: {total:,.2f}")
    c.setFont("Helvetica", 7)
    c.drawString(40, 50, "COO = Country of Origin (ISO 3166-1 alpha-2). Goods temporarily imported for drilling operations. FICTITIOUS DEMO DOCUMENT.")
    c.save()


# ---------------------------------------------------------------- simular escaneo
def escanear(pdf: Path, destino: Path, como_jpg: bool = False, semilla: int = 0) -> None:
    """Convierte un PDF en imágenes con ruido y un poco de giro, como si se hubiera escaneado."""
    rnd = random.Random(semilla)
    doc = pdfium.PdfDocument(str(pdf))
    hojas = []
    for pagina in doc:
        img = pagina.render(scale=200 / 72).to_pil().convert("L")
        img = img.rotate(rnd.uniform(-0.8, 0.8), expand=False, fillcolor=255, resample=Image.BICUBIC)
        ruido = Image.effect_noise(img.size, 18).convert("L")
        img = Image.blend(img, ruido, 0.06).filter(ImageFilter.GaussianBlur(0.4))
        img = img.point(lambda v: min(255, v + 8))
        hojas.append(img.convert("RGB"))
    doc.close()
    if como_jpg:
        hojas[0].save(destino, "JPEG", quality=72)
    else:
        hojas[0].save(destino, "PDF", resolution=200, save_all=True, append_images=hojas[1:])


def main() -> None:
    if SALIDA.exists():
        shutil.rmtree(SALIDA)
    (SALIDA / "pedimentos").mkdir(parents=True)
    (SALIDA / "facturas").mkdir(parents=True)
    cat = catalogo()
    grande = [s for s in cat if s.startswith("JL")]

    f = {
        "USMX457930": Factura("USMX457930", "02/09/2026", "USA", ["JF7842", "JF7843", "JF8110"]),
        "USMX457988": Factura("USMX457988", "04/09/2026", "USA", ["JR2207", "JC5531"], extra_series=["JF9150"]),
        "ITMX970405": Factura("ITMX970405", "18/09/2026", "ITA", ["IT88213", "IT88214", "IT90551", "IT88301"],
                              incoterm="FCA", origen_factura={"IT88301": "ITA"}),
        "NOMX310877": Factura("NOMX310877", "07/10/2026", "NOR", ["NO5530", "NO5531", "NO6012"], incoterm="CPT"),
        "NOMX310902": Factura("NOMX310902", "09/10/2026", "NOR", ["NO5544"], incoterm="CPT"),
        "USMX458410": Factura("USMX458410", "28/10/2026", "USA", ["JF9001", "JF9002"]),
        "1435546": Factura("1435546", "30/10/2026", "USA", ["JF9150"]),
        "GBMX220871": Factura("GBMX220871", "12/11/2026", "GBR", ["GB3307", "GB3308"], incoterm="CIP"),
        "USMX459120": Factura("USMX459120", "20/11/2026", "USA", grande[:20]),
        "USMX459121": Factura("USMX459121", "20/11/2026", "USA", grande[20:]),
        "USMX459300": Factura("USMX459300", "10/12/2026", "USA", ["JF9300", "JF9301"]),
        "NOMX311050": Factura("NOMX311050", "14/12/2026", "NOR", ["NO5600"], incoterm="CPT"),
    }
    pedimentos = [
        Pedimento("26 43 3812 6004521", "pedimento_6004521.pdf", "IN", 18.4520, "10/09/2026", "11/09/2026",
                  [f["USMX457930"], f["USMX457988"]], guia="MSDU-DEMO-88421", contenedor="MSDU7712045"),
        Pedimento("26 43 3812 6004893", "pedimento_6004893_escaneado.pdf", "IN", 18.6110, "29/09/2026", "30/09/2026",
                  [f["ITMX970405"]], escaneado=True, guia="ITVRC-DEMO-5512", contenedor="CMAU3390218"),
        Pedimento("26 43 3812 6005170", "pedimento_6005170.pdf", "IN", 18.2975, "16/10/2026", "17/10/2026",
                  [f["NOMX310877"], f["NOMX310902"]], guia="NOSVG-DEMO-2207", contenedor="MAEU6630481"),
        Pedimento("26 43 3812 6005608", "pedimento_6005608_SIN_PAGAR.pdf", "IN", 19.8510, "06/11/2026", None,
                  [f["USMX458410"], f["1435546"]], guia="USHOU-DEMO-9013", contenedor="HLXU5521873"),
        Pedimento("26 43 3812 6005611", "pedimento_6005611.pdf", "IN", 19.8510, "06/11/2026", "09/11/2026",
                  [f["USMX458410"], f["1435546"]], guia="USHOU-DEMO-9013", contenedor="HLXU5521873"),
        Pedimento("26 43 3812 6005902", "pedimento_6005902_escaneado.pdf", "A1", 19.9020, "19/11/2026", "20/11/2026",
                  [f["GBMX220871"]], escaneado=True, guia="GBABZ-DEMO-3318", contenedor="OOLU8812044"),
        Pedimento("26 43 3812 6006044", "pedimento_6006044_40_partidas.pdf", "IN", 19.9640, "27/11/2026", "28/11/2026",
                  [f["USMX459120"], f["USMX459121"]], guia="USHOU-DEMO-9455", contenedor="MSCU4471920"),
        Pedimento("26 43 3812 6006120", "pedimento_6006120_SIN_PAGAR.pdf", "IN", 20.0110, "18/12/2026", None,
                  [f["USMX459300"]], guia="USHOU-DEMO-9601", contenedor="MSDU8810344"),
    ]
    tmp = SALIDA / "_tmp"
    tmp.mkdir()
    for i, p in enumerate(pedimentos):
        destino = SALIDA / "pedimentos" / p.archivo
        if p.escaneado:
            limpio = tmp / p.archivo
            dibujar_pedimento(p, cat, limpio)
            escanear(limpio, destino, semilla=i)
        else:
            dibujar_pedimento(p, cat, destino)
    for numero, fac in f.items():
        if numero == "NOMX310877":
            limpio = tmp / f"factura_{numero}.pdf"
            dibujar_factura(fac, cat, limpio)
            escanear(limpio, SALIDA / "facturas" / f"factura_{numero}_foto.jpg", como_jpg=True, semilla=99)
        else:
            dibujar_factura(fac, cat, SALIDA / "facturas" / f"factura_{numero}.pdf")
    shutil.rmtree(tmp)
    print(f"Listo: {len(pedimentos)} pedimentos y {len(f)} facturas en {SALIDA}")


if __name__ == "__main__":
    main()
