# asistente-voz

Asistente por voz **100 % local** y en español: le hablas, transcribe con faster-whisper, un LLM en Ollama (qwen3:8b)
consulta el pronóstico de ventas y la base de ventas, y contesta con voz (Piper), frase por frase.
Proyecto de portafolio con datos ficticios.

```
navegador ──WebSocket (audio 16 kHz)──▶ API (FastAPI) ──▶ faster-whisper
          ◀── texto + WAV por frase ──        │──▶ Ollama (tool calling) ──▶ pronostico-ventas :8007
                                              │                          └─▶ asistente-datos-ia :8035
                                              └──▶ Piper · PostgreSQL (historial)
```

## Levantarlo
Necesita Docker, Ollama con `qwen3:8b` en `:11435` y, para las herramientas, `pronostico-ventas` y `asistente-datos-ia`.

```bash
cp .env.example .env    # poner una contraseña
docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d --build   # con GPU NVIDIA
docker compose up -d --build                                                   # solo CPU
```
Pantalla en http://localhost:5172 · API en http://localhost:8008 (`/docs`, `/health`). Los modelos se descargan al
construir la imagen. Puertos atados a `127.0.0.1`: no hay autenticación.

## Decisiones medidas (RTX 5060 Ti, 30 preguntas × 2 variantes: limpia y con ruido, voz distinta a la del asistente)
| Whisper (GPU, float16) | WER | Nombres de producto/tienda | p50 |
|---|---|---|---|
| **small + vocabulario del catálogo** | **5,0 %** | **91,7 %** | **188 ms** |
| small sin vocabulario | 8,5 % | 63,9 % | 172 ms |
| medium + vocabulario | 5,2 % | 83,3 % | 355 ms |
| medium sin vocabulario | 5,7 % | 66,7 % | 324 ms |

Los audios son sintéticos (Piper): con voces reales y un micrófono cualquiera los resultados serán peores.

### Resultado de punta a punta (60 turnos: audio → respuesta hablada)
| Versión | Herramienta correcta | Cifra o respuesta correcta | Primer audio p50 / p95 | Qué cambió |
|---|---|---|---|---|
| v1 | 96,7 % | 88,3 % | 1,4 s / 4,2 s | — |
| v2 | 98,3 % | 98,3 % | 1,5 s / 4,5 s | búsqueda de nombres tolerante a errores de Whisper ("sillas a M3R1" → Silla Gamer R1, "celular Pulsar 5" ya no es "Pulsar 5 Lite"); si niega un producto sin consultar, se le pide revisar el catálogo; en asistente-datos-ia, pista del valor exacto ("Mouse inalámbrico" → "Mouse Inalámbrico") |
| **v3** | **100 %** | **100 %** | **1,4 s / 4,3 s** | verbos de pedidos en el vocabulario de Whisper ("Borra" se oía "Vora" y respondía con datos) |

WER de v3: 5,3 % (los verbos nuevos lo movieron 0,3 puntos; los nombres siguen en 91,7 %). Resultados en `evals/resultados/`.

Voz: `es_MX-claude-high` (≈90 ms por frase en CPU). Se comparó con `es_MX-ald-medium` (78 ms) con resultados parecidos
al volver a transcribirlas; se eligió la de calidad `high`. La naturalidad no se midió: hay que oírla.

## Para que no invente cifras
- El historial que ve el modelo incluye las consultas que hizo (si solo ve respuestas, deja de consultar).
- Si contesta sin consultar y la pregunta pedía datos, o dice cifras que no salen de ningún lado, se le recuerda que
  use la herramienta; si insiste, se responde que no se pudo consultar.
- Se quitan los filtros (tienda, categoría) que el modelo agrega sin que nadie los nombrara.
- Las cifras le llegan ya redondeadas. Solo hay herramientas de consulta.

## Pruebas y evals
```bash
cd service && python -m venv .venv && .venv/Scripts/pip install -r src/requirements-dev.txt
cd src && ../.venv/Scripts/python -m pytest        # base voz_test; Whisper, Piper, Ollama y APIs simulados
cd ../.. && service/.venv/Scripts/python evals/generar_audios.py
service/.venv/Scripts/python evals/evaluar.py --etiqueta <nombre>
```

Contrato de la API en [docs/contrato-api.md](docs/contrato-api.md), errores en [docs/errores.md](docs/errores.md).

`piper-tts` se distribuye con licencia GPL-3.0; Whisper y las voces tienen sus propias licencias.
