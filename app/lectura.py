"""Saca el texto de cada hoja de un documento: PDF con texto, PDF escaneado o imagen (JPG, PNG, TIFF).

Si una hoja no trae texto (es una imagen), se lee con OCR (Tesseract). Antes de leerla se borran las
líneas de las tablas, porque el pedimento es una cuadrícula y las líneas confunden al OCR.
"""
from __future__ import annotations

import io
import os
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
import pdfplumber
import pypdfium2 as pdfium
import pytesseract
from PIL import Image, ImageOps

DPI_OCR = 300
MIN_CARACTERES = 40          # menos texto que esto en una hoja = hoja escaneada
EXT_IMAGEN = (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".webp")


class ErrorLectura(Exception):
    pass


def _configura_tesseract() -> None:
    """En la versión de escritorio Tesseract viaja dentro del programa; aquí se le dice dónde está."""
    base = Path(getattr(sys, "_MEIPASS", "")) / "tesseract"
    exe = base / ("tesseract.exe" if os.name == "nt" else "tesseract")
    if exe.exists():
        pytesseract.pytesseract.tesseract_cmd = str(exe)
        os.environ.setdefault("TESSDATA_PREFIX", str(base / "tessdata"))
    elif os.environ.get("TESSERACT_CMD"):
        pytesseract.pytesseract.tesseract_cmd = os.environ["TESSERACT_CMD"]


_configura_tesseract()


def ocr_disponible() -> bool:
    cmd = pytesseract.pytesseract.tesseract_cmd
    return bool(shutil.which(cmd) or Path(cmd).exists())


@dataclass
class Documento:
    nombre: str
    paginas: list[str] = field(default_factory=list)
    ocr: list[bool] = field(default_factory=list)       # True si esa hoja se leyó con OCR
    omitidas: int = 0                                    # hojas no leídas por el límite de OCR

    @property
    def texto(self) -> str:
        return "\n".join(f"<<<HOJA {i}>>>\n{t}" for i, t in enumerate(self.paginas, start=1))


def _mascara_lineas(gris: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    bn = cv2.adaptiveThreshold(gris, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 31, 15)
    escala = max(1, gris.shape[1] // 2550)
    horiz = cv2.morphologyEx(bn, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (60 * escala, 1)))
    vert = cv2.morphologyEx(bn, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, 40 * escala)))
    return bn, cv2.bitwise_or(horiz, vert)


def _gris_sin_lineas(gris: np.ndarray) -> np.ndarray:
    """Borra solo las líneas de la tabla y deja el texto en escala de grises (sin binarizar): en las pruebas es la
    forma que mejor lee tanto escaneos buenos como de baja resolución o JPEG comprimido."""
    _, lineas = _mascara_lineas(gris)
    salida = gris.copy()
    salida[cv2.dilate(lineas, np.ones((5, 5), np.uint8)) > 0] = 255
    return salida


def _limpia_lineas(gris: np.ndarray) -> np.ndarray:
    """Quita líneas horizontales y verticales (bordes de tabla) y deja solo el texto."""
    bn = cv2.adaptiveThreshold(gris, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 31, 15)
    escala = max(1, gris.shape[1] // 2550)
    horiz = cv2.morphologyEx(bn, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (60 * escala, 1)))
    vert = cv2.morphologyEx(bn, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, 40 * escala)))
    lineas = cv2.dilate(cv2.bitwise_or(horiz, vert), np.ones((3, 3), np.uint8))
    return 255 - cv2.bitwise_and(bn, cv2.bitwise_not(lineas))


def _endereza(gris: np.ndarray) -> np.ndarray:
    """Endereza una hoja escaneada chueca usando las líneas largas de la tabla del documento."""
    escala = 1200 / gris.shape[1]
    chica = cv2.resize(gris, None, fx=escala, fy=escala, interpolation=cv2.INTER_AREA)
    bn = cv2.threshold(chica, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]
    lineas = cv2.HoughLinesP(bn, 1, np.pi / 1800, threshold=120, minLineLength=chica.shape[1] // 4, maxLineGap=6)
    if lineas is None:
        return gris
    angulos = [np.degrees(np.arctan2(y2 - y1, x2 - x1)) for x1, y1, x2, y2 in lineas.reshape(-1, 4)]
    angulos = [a for a in angulos if abs(a) < 15]
    if len(angulos) < 3:
        return gris
    angulo = float(np.median(angulos))
    if abs(angulo) < 0.3:
        return gris
    h, w = gris.shape
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angulo, 1.0)
    return cv2.warpAffine(gris, m, (w, h), flags=cv2.INTER_CUBIC, borderValue=255)


def _puntaje(texto: str) -> int:
    """Cuántos datos reconocibles salieron: sirve para elegir la mejor de dos lecturas de la misma hoja."""
    from .extraccion import _SERIE, _renglon
    etiquetas = ("PEDIMENTO", "ADUANA", "FECHA", "FACTURA", "PARTIDA", "IMPORTE", "DESCRIPCION", "TOTAL", "INVOICE", "SERIAL")
    t = texto.upper()
    return (3 * len(_SERIE.findall(texto)) + 3 * sum(1 for ln in texto.splitlines() if _renglon(ln))
            + sum(t.count(e) for e in etiquetas))


def ocr_imagen(img: Image.Image) -> str:
    """OCR de una hoja: se lleva a ~300 ppp con suavizado, se endereza, se borran las líneas de la tabla y se lee.
    Si la lectura reconoce muy pocos datos, se intenta binarizando y se queda la mejor."""
    img = ImageOps.exif_transpose(img).convert("L")
    gris = np.array(img)
    if gris.shape[1] < 2400:
        factor = 2550 / gris.shape[1]
        gris = cv2.resize(gris, None, fx=factor, fy=factor, interpolation=cv2.INTER_CUBIC)
    gris = _endereza(gris)
    config = "--psm 6"
    a = pytesseract.image_to_string(Image.fromarray(_gris_sin_lineas(gris)), lang="spa+eng", config=config)
    pa = _puntaje(a)
    if pa >= 8:
        return a
    b = pytesseract.image_to_string(Image.fromarray(_limpia_lineas(gris)), lang="spa+eng", config=config)
    return b if _puntaje(b) > pa else a


def _imagen_original(contenido: bytes, indice: int) -> Image.Image | None:
    """Si la hoja del PDF es una sola imagen (escaneo), la saca en su resolución original: re-dibujarla a
    otra resolución la "pixelea" y el OCR lee peor."""
    try:
        from pypdf import PdfReader
        pagina = PdfReader(io.BytesIO(contenido)).pages[indice]
        imagenes = list(pagina.images)
        if len(imagenes) == 1:
            im = imagenes[0].image
            if 500 <= im.width < 1450:   # solo para escaneos de baja resolución; los demás se dibujan a 300 ppp
                return im
    except Exception:  # noqa: BLE001
        pass
    return None


def leer(nombre: str, contenido: bytes, max_ocr: int | None = None) -> Documento:
    """Lee un PDF o una imagen. max_ocr limita cuántas hojas escaneadas se leen (en la demo pública)."""
    doc = Documento(nombre)
    bajo = nombre.lower()
    if bajo.endswith(EXT_IMAGEN):
        if not ocr_disponible():
            raise ErrorLectura("Para leer imágenes hace falta Tesseract (OCR), que no está instalado.")
        try:
            img = Image.open(io.BytesIO(contenido))
        except Exception as e:  # noqa: BLE001
            raise ErrorLectura(f"{nombre}: no es una imagen válida") from e
        doc.paginas.append(ocr_imagen(img))
        doc.ocr.append(True)
        return doc
    if not bajo.endswith(".pdf"):
        raise ErrorLectura(f"{nombre}: solo se aceptan PDF o imágenes (JPG, PNG, TIFF)")
    try:
        pdf = pdfium.PdfDocument(contenido)
    except Exception as e:  # noqa: BLE001
        raise ErrorLectura(f"{nombre}: el PDF está dañado o protegido con contraseña") from e
    usados = 0
    try:
        with pdfplumber.open(io.BytesIO(contenido)) as plumber:
            for i, pagina in enumerate(plumber.pages):
                texto = pagina.extract_text() or ""
                if len(texto.strip()) >= MIN_CARACTERES:
                    doc.paginas.append(texto)
                    doc.ocr.append(False)
                    continue
                if not ocr_disponible() or (max_ocr is not None and usados >= max_ocr):
                    doc.paginas.append(texto)
                    doc.ocr.append(False)
                    doc.omitidas += 1
                    continue
                img = _imagen_original(contenido, i) or pdf[i].render(scale=DPI_OCR / 72).to_pil()
                doc.paginas.append(ocr_imagen(img))
                doc.ocr.append(True)
                usados += 1
    finally:
        pdf.close()
    return doc


def pdf_con_texto(nombre: str, contenido: bytes) -> bytes:
    """Convierte un PDF escaneado o una imagen en un PDF en el que se puede buscar (capa de texto del OCR)."""
    from pypdf import PdfReader, PdfWriter

    if nombre.lower().endswith(EXT_IMAGEN):
        imagenes = [ImageOps.exif_transpose(Image.open(io.BytesIO(contenido))).convert("RGB")]
    else:
        pdf = pdfium.PdfDocument(contenido)
        imagenes = [p.render(scale=200 / 72).to_pil().convert("RGB") for p in pdf]
        pdf.close()
    salida = PdfWriter()
    for img in imagenes:
        hoja = pytesseract.image_to_pdf_or_hocr(img, extension="pdf", lang="spa+eng", config="--psm 6")
        for p in PdfReader(io.BytesIO(hoja)).pages:
            salida.add_page(p)
    buf = io.BytesIO()
    salida.write(buf)
    return buf.getvalue()
