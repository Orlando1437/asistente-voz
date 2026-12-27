# asistente-voz

Asistente por voz local (solo español). Portafolio personal: datos ficticios, nada de Deltron.

## Servicios (docker compose; puertos elegidos con la skill puertos-docker, atados a 127.0.0.1)
- `voz-db` :5437 · `voz-api` :8008 · `voz-front` :5172. GPU: `-f docker-compose.yml -f docker-compose.gpu.yml`
  (sin el segundo archivo la API se recrea en CPU). Recrear solo la API: `up -d --build --no-deps api`.
- Externos: `rag-ollama` :11435 (qwen3:8b), `pronostico-api` :8007, `asistente-api` :8035.
- `.env` raíz = DB_*; `service/src/.env` para correr fuera de Docker (ambos gitignored).

## Backend (`service/src/app`)
- `routers/voz.py`: WebSocket y estado de la conexión. `services/conversacion_service.py`: un turno (STT → frases →
  TTS en paralelo al modelo), cancelación y persistencia. Sesiones de base cortas, nunca abiertas mientras se espera.
- `services/agente.py`: tool calling en streaming. Antes de la primera consulta la respuesta se retiene y se revisa
  (`utils/cifras.py`); después se habla mientras genera. `services/herramientas.py`: `depurar` y redondeo.
- `utils/hablado.py` (solo el audio), `utils/frases.py`, `utils/nombres.py`.
- **Cambiar el prompt o las herramientas → correr las evals** (`evals/evaluar.py`).

## Pruebas (desde service/src, venv service/.venv, Python 3.14)
- `..\.venv\Scripts\python -m pytest` · pyflakes app migraciones tests descargar_modelos.py ../../evals ·
  `alembic check` · `bandit -r app -ll` · `pip-audit -r requirements.txt` · `pytest ../../evals/tests` (desde la raíz).
- Comparar modelos de Whisper: `evals/medir_stt.py` dentro del contenedor (ver su cabecera).
- Las evals escriben conversaciones en voz y en asistente-datos-ia (título "Asistente por voz") y las anulan al final.
- Front (`front/`): skills de diseño en `front/.claude/` + `front/skills-lock.json` (gitignored).
