FROM python:3.14-slim

WORKDIR /app
COPY src/requirements.txt src/requirements-gpu.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Con docker-compose.gpu.yml se construye con CUDA=1 (librerías de NVIDIA para Whisper, ~1,5 GB).
ARG CUDA=0
RUN if [ "$CUDA" = "1" ]; then pip install --no-cache-dir -r requirements-gpu.txt; fi
ENV LD_LIBRARY_PATH=/usr/local/lib/python3.14/site-packages/nvidia/cublas/lib:/usr/local/lib/python3.14/site-packages/nvidia/cudnn/lib

# Sin permisos de administrador dentro del contenedor.
RUN useradd --create-home appuser && mkdir /modelos && chown appuser /modelos

# Los modelos se descargan al construir: la API arranca sin internet.
ARG WHISPER_MODELO=small
ARG PIPER_VOZ=es_MX-claude-high
ENV MODELOS_DIR=/modelos WHISPER_MODELO=$WHISPER_MODELO PIPER_VOZ=$PIPER_VOZ
COPY src/descargar_modelos.py .
USER appuser
RUN python descargar_modelos.py --destino /modelos --whisper "$WHISPER_MODELO" --voz "$PIPER_VOZ"

COPY src/ .

EXPOSE 8000
# Al arrancar se aplican las migraciones pendientes.
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --ws-max-size 1048576"]
