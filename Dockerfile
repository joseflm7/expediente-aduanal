# Imagen para Render (y cualquier servidor): Python + Tesseract OCR en español e inglés
FROM python:3.13-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-spa tesseract-ocr-eng \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY datos_ejemplo ./datos_ejemplo

ENV PORT=10000 HORAS_RETENCION=24 EXPEDIENTE_MAX_OCR=12 OMP_THREAD_LIMIT=1
EXPOSE 10000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT}"]
