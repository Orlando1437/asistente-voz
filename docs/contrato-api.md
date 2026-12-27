# Contrato de la API (v1)

Base: `http://localhost:8008`, WebSocket `ws://localhost:8008/ws/conversacion`. JSON en UTF-8.
Errores REST en RFC 9457 (`type`, `title`, `status`, `detail`, `code`). Todo local: Ollama, Whisper y Piper corren en la PC.

## REST
- `GET /health` → `200 {"status":"ok","componentes":{"stt":"ok","tts":"ok","ollama":"ok","pronostico":"ok|caido","datos":"ok|caido"}}`
  (`status` es `"degradado"` si falla algo opcional; las herramientas caídas se avisan pero no tumban la API).
- `GET /api/conversaciones?limite=20` → `[{"id":1,"titulo":"¿Cuánto venderemos…","creado_en":"…","turnos":3}]` (solo ACTIVAS).
- `GET /api/conversaciones/{id}` → `{"id","titulo","creado_en","turnos":[Turno]}`; `404 CONVERSACION_NO_ENCONTRADA`.
- `PATCH /api/conversaciones/{id}/estado` `{"estado":"ANULADA"|"ACTIVA"}` (no hay DELETE).
- Turno: `{"id","texto_usuario","origen":"voz"|"texto","texto_respuesta","herramientas":[{"nombre","argumentos","ms","ok","resumen"}],
  "metricas":{"stt_ms","llm_primer_token_ms","primer_audio_ms","total_ms","segundos_audio"},"creado_en"}`.

## WebSocket `/ws/conversacion`
Mensajes de texto = JSON con `tipo`. Mensajes binarios = audio.

Cliente → servidor
| Mensaje | Qué es |
|---|---|
| `{"tipo":"inicio","conversacion_id":null}` | Abre (o retoma con un id) una conversación. Siempre el primero. |
| binario | Audio del micrófono mientras la persona habla: **PCM 16 bits, mono, 16 kHz, little-endian**, trozos de ~100 ms. |
| `{"tipo":"fin_audio"}` | La persona terminó de hablar (soltó el botón o la pantalla detectó silencio). Máximo 30 s de audio por turno. |
| `{"tipo":"texto","texto":"…"}` | Pregunta escrita (misma respuesta, también con voz). |
| `{"tipo":"cancelar"}` | Interrumpe la respuesta en curso (la persona volvió a hablar o tocó "Detener"). |

Servidor → cliente
| Mensaje | Qué es |
|---|---|
| `{"tipo":"listo","conversacion_id":12}` | Conversación abierta. |
| `{"tipo":"transcripcion","texto":"¿cuánto venderemos…","ms":420}` | Lo que entendió Whisper. Si no entendió nada: `texto:""` y luego `error` `AUDIO_SIN_VOZ`. |
| `{"tipo":"herramienta","nombre":"consultar_pronostico","argumentos":{…}}` | Empieza a consultar otro sistema. |
| `{"tipo":"herramienta_fin","nombre":"…","ms":180,"ok":true,"resumen":"Teclado K5: 2944 unidades en 4 semanas"}` | Terminó la consulta. |
| `{"tipo":"frase","indice":0,"texto":"En las próximas cuatro semanas…"}` | Una frase de la respuesta, en cuanto está lista. |
| binario | El audio de la última `frase` anunciada: un **WAV** completo (PCM 16 bits, mono, 22050 Hz). Llega justo después de su `frase`. |
| `{"tipo":"respuesta","texto":"…completa…","turno_id":40,"metricas":{…}}` | Fin del turno (métricas como en Turno). |
| `{"tipo":"cancelado"}` | Se atendió un `cancelar`; no llega más audio de ese turno. |
| `{"tipo":"error","code":"…","detail":"…"}` | Códigos: `AUDIO_SIN_VOZ`, `AUDIO_MUY_LARGO`, `MENSAJE_INVALIDO`, `OLLAMA_NO_DISPONIBLE`, `ERROR_INTERNO`. La conexión sigue abierta salvo `MENSAJE_INVALIDO` repetido. |

## Aclaraciones
- `GET /api/conversaciones` lista solo las que tienen al menos un turno (la pantalla abre una al cargar).
- `inicio` con un `conversacion_id` inexistente o ANULADA crea una nueva y devuelve su id en `listo`.
- `cancelar` responde siempre `cancelado`, haya o no respuesta en curso, y descarta el audio grabado sin `fin_audio`.
- Una pregunta nueva (`fin_audio` o `texto`) mientras se responde interrumpe la anterior: llega `cancelado` y luego la nueva.
- Audio: hasta 30,0 s incluidos (960 000 bytes). `texto`: de 1 a 2000 caracteres; fuera de eso, `MENSAJE_INVALIDO`.
- Cinco mensajes inválidos seguidos cierran la conexión (código 1008); también un `Origin` no permitido.
- `metricas`: `llm_primer_token_ms` se cuenta desde que se llama al modelo; `primer_audio_ms` y `total_ms`, desde que
  llega `fin_audio` o `texto`. En preguntas escritas `stt_ms` y `segundos_audio` son `null`.

## Herramientas del modelo
- `consultar_pronostico(producto?, categoria?, tienda?, semanas=4)` → API de `pronostico-ventas` (`:8007`). El nombre del producto
  o la tienda se busca por parecido (sin tildes ni mayúsculas) en el catálogo; si hay varios parecidos, se le devuelve la lista al modelo.
- `consultar_ventas(pregunta)` → API de `asistente-datos-ia` (`:8035`): crea/reusa una conversación y lee el evento `respuesta` del SSE.
Ambas con tiempo máximo y error claro si el servicio está caído (el asistente lo dice en voz, no se cuelga).

## CORS
`CORS_ORIGINS` (por defecto `http://localhost:5172`); el WebSocket también valida el `Origin`.
