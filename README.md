# Expediente Aduanal

Herramienta para **Supply Chain de comercio exterior**: lee **pedimentos y facturas** (también **escaneados** o en foto), encuentra cada herramienta por **número de serie**, revisa que el **pedimento esté pagado** y arma el **expediente de exportación** con un Excel para quien revisa.

**Demo:** https://expediente-aduanal.onrender.com · *(el plan gratuito tarda ~1 minuto en despertar la primera vez)*
**Versión de escritorio para Windows:** [descargar ExpedienteAduanal.exe](https://github.com/joseflm7/expediente-aduanal/releases/latest) · los documentos no salen de tu computadora

![Ficha de una herramienta](docs/captura.png)

## El problema

Para exportar una herramienta (por ejemplo, una barrena de perforación que un cliente pide en otro país), quien trabaja en Supply Chain tiene que juntar **el pedimento pagado y la factura** con los que esa herramienta entró al país, y capturar en el sistema de envíos su **país de origen** y su **HTC** (fracción arancelaria). En la práctica:

- Los documentos están **dispersos**: en correos, en el almacén, en una plataforma interna incompleta. Pedirlos toma días.
- Un pedimento puede tener **decenas de hojas y de partidas**, y cada herramienta puede venir en una **factura distinta**.
- Muchos llegan **escaneados**: el buscador del PDF no funciona y hay que revisar **hoja por hoja**.
- El pedimento está lleno de **claves y números** que una persona nueva no sabe leer.
- Un pedimento **sin pagar** no sirve para exportar, y es fácil confundirlo con la versión pagada.

El diseño salió de **entrevistas con personal de Supply Chain de una empresa de servicios petroleros**.

## Qué hace

**1. Lee cualquier documento**
- PDF con texto, **PDF escaneados y fotos** (JPG, PNG, TIFF) con OCR (Tesseract, español e inglés). Antes del OCR **borra las líneas de las tablas**, porque el pedimento es una cuadrícula y las líneas confunden la lectura.
- Reconoce si es **pedimento o factura** y extrae:
  - Del pedimento: número, tipo de operación, clave, aduana, fechas, **pago** (fecha y certificación del banco), cuadro de liquidación, facturas que ampara y cada **partida** (fracción, NICO, país de origen, valor, serie, número de parte y factura).
  - De la factura: número, fecha, **prefijo de ruta** (USMX, ITMX, NOMX…) y cada renglón (serie, número de parte, país de origen, código HTS).
- Tolera errores típicos del OCR (I↔1, O↔0, S↔$…) al comparar identificadores.

**2. Encuentra la herramienta como te la pidan**
- Por **número de serie** (aunque tenga un error de dedo), **número de parte**, **descripción** ("barrena 8½ PDC", "8.5 pdc", "8-1/2"), **modelo**, **código IADC**, **factura**, **pedimento** o **país**.
- **Lista pegada**: pegas 20 series de un correo o una columna de Excel y te dice cuáles están, cuáles no y cuáles tienen varias coincidencias.

**3. Te da lo que pide el sistema de envíos**
- **País de origen** (de la columna P. O/D del pedimento) y **HTC México** (fracción y NICO), con botón de copiar, más el **HTS de la factura** cuando es de otro país.
- Elige el **pedimento pagado más reciente** y la **factura** que cita ese pedimento.

**4. Revisa que todo cuadre**
- Pedimento **sin pagar** o con pago incompleto.
- Misma herramienta en una versión **sin pagar** y otra pagada → indica cuál usar.
- Serie que viene en una factura pero **no aparece en el pedimento** que la ampara.
- **País de origen distinto** entre factura y pedimento, y la diferencia entre "de dónde se envió" (prefijo USMX) y "dónde se fabricó".
- Facturas citadas en el pedimento que **no se han cargado**.

**5. Explica el pedimento**
- Cada dato con su nombre y lo que significa: número de pedimento desglosado, tipo de operación, clave (A1, IN…), régimen, aduana, medio de transporte, impuestos (DTA, IVA, IGI, PRV) y formas de pago, incoterms, y en cada partida la **fracción (HTC)**, NICO, vinculación, método de valoración, unidades y países.
- Para **barrenas**: diámetro, tipo (PDC, tricónica), **código IADC** (cuerpo, cantidad y tamaño de cortadores, perfil) y **modelo** (aletas y tamaño de cortador).

**6. Arma el expediente de exportación**
- Lista "Mi envío" con **país destino** y los documentos que pide cada país (por ejemplo, **TCC** para Venezuela), editables por el usuario.
- **Fotos** por herramienta y **otros documentos** adjuntos.
- Descarga el **Excel de revisión** (serie, número de parte, número clave, factura, pedimento, fecha de pago, país de origen, HTC, estado y alertas) y un **ZIP** con los pedimentos pagados, las facturas, las fotos y los demás documentos.

**7. Convierte escaneados en PDF con texto**, para que el buscador normal del PDF funcione.

## Qué tan bien lee (evaluación)

Para saber si serviría con documentos reales, `scripts/evaluar.py` genera pedimentos ficticios con respuesta conocida, los "maltrata" como pasa en la práctica y mide cada dato. Resultados completos en [evaluacion/RESULTADOS.md](evaluacion/RESULTADOS.md).

| Documento | Series leídas | Herramienta encontrada con país y HTC correctos |
|---|---|---|
| PDF original del sistema | 100% | 100% |
| Escaneo de oficina (150–300 ppp) | 100% | 100% |
| Escaneo de baja resolución (100–120 ppp) | 97.9% | 97.9% |
| Escaneo chueco, con manchas, fotocopia de fotocopia | 100% | 100% |
| Foto con celular (perspectiva y sombra) | 100% | 95.7% |
| JPEG muy comprimido (WhatsApp) | 93.6% | 93.6% |
| Con sello y firma encima | 100% | 100% |
| Borroso, fuera de foco | 70.2% | 61.7% |
| Fax en blanco y negro | 57.4% | 57.4% |
| **Pedimento de 75 hojas (960 partidas) escaneado a 200 ppp** | **94.7%** (99.9% aparece como primer resultado) | — · 4.7 min en 1 núcleo |

- **Ningún pedimento sin pagar se marcó como pagado** en las 44 lecturas. Cuando el sello del banco se ve pero la fecha no se alcanza a leer, queda como "pago por revisar", no como pagado.
- Cuando el OCR duda, la herramienta lo dice en lugar de adivinar: partidas difíciles de leer, número de pedimento que no se leyó igual en todas las hojas (se vota carácter por carácter entre hojas) y series que difieren en un carácter entre pedimento y factura (se unen y se pide confirmarlo).
- Las mejoras salieron de esta misma evaluación: en la primera corrida, un escaneo chueco 3° o a 100 ppp leía **0** series. Se agregó enderezado automático, lectura de la imagen en su resolución original, borrado de las líneas de la tabla sin binarizar el texto y reglas tolerantes para los renglones de partida.
- Límite honesto: con documentos borrosos o de fax conviene pedir un escaneo mejor; la herramienta lo detecta porque encuentra pocas partidas.

## Privacidad

- **Demo pública:** cada visitante tiene su propio espacio, invisible para los demás, y todo se borra a las 24 horas. Usa los documentos **ficticios** de ejemplo.
- **Versión de escritorio:** todo se lee y se guarda **en tu computadora**; solo escucha en `127.0.0.1`.
- Antes de usarla con documentos reales de una empresa, consulta las políticas de tu área.

## Tecnología

| Parte | Herramientas |
|---|---|
| Lectura | pdfplumber, pypdfium2, **Tesseract OCR** (pytesseract) y OpenCV para limpiar las imágenes |
| Extracción y cruces | Python (expresiones regulares tolerantes al OCR, índice por número de serie) |
| API | FastAPI · documentación en `/docs` |
| Datos | SQLite |
| Reportes | openpyxl (Excel), ZIP del expediente |
| Panel | HTML, CSS y JavaScript sin frameworks, modo claro y oscuro |
| Calidad | 23 pruebas automáticas (pytest) en GitHub Actions, con OCR real |
| Publicación | Docker en Render (con Tesseract) · ejecutable de Windows con PyInstaller (con Tesseract adentro), armado y probado por GitHub Actions |

```
app/
├── lectura.py      texto de cada hoja; OCR con limpieza de líneas de tabla
├── extraccion.py   pedimento y factura → datos; identificadores resistentes al OCR
├── indice.py       herramientas por número de serie, búsqueda y revisiones
├── barrenas.py     medida, tipo, código IADC y modelo de barrenas
├── catalogos.py    significado de claves del pedimento (Anexo 22, TIGIE)
├── explicacion.py  vista "pedimento explicado"
├── reportes.py     Excel de revisión y ZIP del expediente
├── db.py           archivo de documentos (SQLite)
├── main.py         API (FastAPI)
└── web/            panel
scripts/generar_ejemplo.py  pedimentos y facturas ficticios (incluye escaneados y uno de 40 partidas)
scripts/precalcular.py      lectura previa del ejemplo para la demo
scripts/evaluar.py          evaluación de precisión con documentos degradados
escritorio.py               versión de escritorio
```

## Ejecutar

```bash
# Necesita Tesseract: Ubuntu → sudo apt install tesseract-ocr tesseract-ocr-spa · Windows → instalador de UB Mannheim
pip install -r requirements-dev.txt
uvicorn app.main:app --reload          # http://localhost:8000
python escritorio.py                   # versión de escritorio
pytest -v
python scripts/generar_ejemplo.py && python -m scripts.precalcular   # regenerar el ejemplo
python -m scripts.evaluar                                          # evaluación de precisión (~10 min)
```

## Límites conocidos

- Los pedimentos de ejemplo son **ficticios** e imitan el formato impreso. Los pedimentos reales cambian un poco según el sistema del agente aduanal; la extracción busca etiquetas y no posiciones fijas para tolerarlo, pero hay que **probarla con documentos reales** y ajustarla.
- El OCR puede equivocarse. Por eso cada dato viene con la **hoja y partida** de donde salió, para confirmarlo en el original.
- Los catálogos incluyen las claves más comunes. Una clave que no esté se marca para consultarla con el agente aduanal.

---
Proyecto de [José Francisco López Macías](https://joseflm7.github.io) · Ingeniería en Sistemas Computacionales, TecNM campus Veracruz.
