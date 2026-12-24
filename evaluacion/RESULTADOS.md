# Evaluación de precisión

Pedimentos ficticios con respuesta conocida, "maltratados" como en la vida real (escaneos de baja resolución, chuecos, borrosos, fotos de celular, fax, JPEG de WhatsApp, sellos encima). Se generan y se miden con `python -m scripts.evaluar`. Cada fila suma 3 pedimentos (corto de 5 partidas, uno de 40 partidas y uno sin pagar de 2; 47 partidas en total). Los porcentajes son sobre todas las partidas.

- **Series encontradas**: partidas cuya serie se leyó exacta.
- **Herramienta encontrada…**: al escribir la serie, el primer resultado es la herramienta correcta, con su país de origen y HTC correctos y ligada a su pedimento (o con aviso de confirmar el número).
- **Número de pedimento**: correcto, leído con dudas y marcado para confirmar, o mal **sin aviso** (lo peligroso).

| Calidad del documento | Series encontradas | Herramienta encontrada con país y HTC correctos | Fracción | País de origen | Factura | Estado de pago correcto | Número de pedimento | Segundos por hoja |
|---|---|---|---|---|---|---|---|---|
| PDF original del sistema (con texto) | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 3/3 | 3/3 | 0.1 |
| Escaneo 300 ppp | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 3/3 | 3/3 | 3.4 |
| Escaneo 200 ppp (típico de oficina) | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 3/3 | 3/3 | 2.9 |
| Escaneo 150 ppp | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 3/3 | 3/3 | 3.6 |
| Escaneo 120 ppp | 97.9% | 97.9% | 97.9% | 97.9% | 97.9% | 3/3 | 3/3 | 3.7 |
| Escaneo 100 ppp | 97.9% | 97.9% | 97.9% | 97.9% | 97.9% | 3/3 | 3/3 | 3.4 |
| Escaneo chueco (3°) | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 3/3 | 3/3 | 3.4 |
| Borroso (fuera de foco) | 70.2% | 61.7% | 70.2% | 70.2% | 68.1% | 3/3 | 2/3, **1 mal sin aviso** | 3.2 |
| Mucho ruido / manchas | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 3/3 | 3/3 | 3.4 |
| JPEG muy comprimido (WhatsApp) | 93.6% | 93.6% | 93.6% | 93.6% | 93.6% | 3/3 | 3/3 | 3.3 |
| Foto con celular (perspectiva y sombra) | 100.0% | 95.7% | 95.7% | 95.7% | 97.9% | 3/3 | 3/3 | 4.7 |
| Fax o fotocopia en blanco y negro | 57.4% | 57.4% | 57.4% | 57.4% | 57.4% | 3/3 | 3/3 | 3.8 |
| Fotocopia de fotocopia (poco contraste) | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 3/3 | 3/3 | 3.1 |
| Con sello y firma encima | 100.0% | 100.0% | 100.0% | 100.0% | 87.2% | 3/3 | 3/3 | 3.5 |

## Pedimento largo (75 hojas, 960 partidas)

| Documento | Hojas | Partidas | Series exactas | Aparece como primer resultado al buscar la serie | Número de pedimento | Estado de pago | Tiempo total (1 núcleo) |
|---|---|---|---|---|---|---|---|
| PDF original del sistema (con texto) | 75 | 960 | 100.0% | 100.0% | 1/1 | correcto | 0.1 min |
| Escaneo 200 ppp (típico de oficina) | 75 | 960 | 94.7% | 99.9% | 1/1 | correcto | 4.7 min |

**Pedimentos sin pagar marcados como pagados por error: 0** de 44 lecturas (el error más caro: exportar con un pedimento que no sirve).

Equipo de prueba: 2 núcleos, sin GPU. En una computadora de oficina normal (4–8 núcleos) es igual o más rápido.
