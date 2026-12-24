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


def _limpia_lineas(gris: np.ndarray) -> np.ndarray:
    """Quita líneas horizontales y verticales (bordes de tabla) y deja solo el texto."""
    bn = cv2.adaptiveThreshold(gris, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 31, 15)
    escala = max(1, gris.shape[1] // 2550)
    horiz = cv2.morphologyEx(bn, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (60 * escala, 1)))
    vert = cv2.morphologyEx(bn, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, 40 * escala)))
    lineas = cv2.dilate(cv2.bitwise_or(horiz, vert), np.ones((3, 3), np.uint8))
    return 255 - cv2.bitwise_and(bn, cv2.bitwise_not(lineas))


def ocr_imagen(img: Image.Image) -> str:
    img = ImageOps.exif_transpose(img).convert("L")
    if img.width < 1800:  # fotos o escaneos chicos: se agrandan para que el OCR lea mejor
        factor = 2200 / img.width
        img = img.resize((int(img.width * factor), int(img.height * factor)), Image.LANCZOS)
    limpia = _limpia_lineas(np.array(img))
    return pytesseract.image_to_string(Image.fromarray(limpia), lang="spa+eng", config="--psm 6")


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
                img = pdf[i].render(scale=DPI_OCR / 72).to_pil()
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
