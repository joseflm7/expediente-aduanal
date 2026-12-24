"""Versión de escritorio de Expediente Aduanal.

Arranca el programa en tu computadora y lo abre en el navegador. Los documentos se leen y se guardan
AQUÍ: no se suben a internet. Tu archivo de pedimentos y facturas se conserva entre usos.

Uso:  python escritorio.py          (o el ejecutable ExpedienteAduanal.exe en Windows)
"""
from __future__ import annotations

import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path


def carpeta_datos() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "ExpedienteAduanal"
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support" / "ExpedienteAduanal"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "expediente-aduanal"
    base.mkdir(parents=True, exist_ok=True)
    return base


def puerto_libre(preferido: int = 8790) -> int:
    for puerto in range(preferido, preferido + 30):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", puerto)) != 0:
                return puerto
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def abrir_cuando_este_listo(url: str) -> None:
    for _ in range(80):
        try:
            urllib.request.urlopen(url + "api/salud", timeout=1)
            break
        except OSError:
            time.sleep(0.25)
    if not os.environ.get("EXPEDIENTE_SIN_NAVEGADOR"):
        webbrowser.open(url)


def main() -> None:
    datos = carpeta_datos()
    # Se configura antes de importar la app: la base de datos lee estas variables al cargar
    os.environ.setdefault("EXPEDIENTE_MODO", "local")
    os.environ.setdefault("EXPEDIENTE_DB", str(datos / "documentos.sqlite3"))
    os.environ.setdefault("HORAS_RETENCION", "0")   # en tu computadora no se borra nada solo

    import uvicorn
    from app.main import app

    puerto = int(os.environ.get("EXPEDIENTE_PUERTO") or puerto_libre())
    url = f"http://127.0.0.1:{puerto}/"
    print("=" * 64)
    print(" Expediente Aduanal · versión de escritorio")
    print(f" Abierto en: {url}")
    print(f" Tus documentos se guardan en: {datos}")
    print(" Todo se procesa en esta computadora; nada se sube a internet.")
    print(" Para salir, cierra esta ventana.")
    print("=" * 64)
    threading.Thread(target=abrir_cuando_este_listo, args=(url,), daemon=True).start()
    uvicorn.run(app, host="127.0.0.1", port=puerto, log_level="warning")   # solo esta computadora puede entrar


if __name__ == "__main__":
    main()
