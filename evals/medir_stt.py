"""Compara modelos de Whisper (precisión y latencia) sobre los audios de las evals. Corre dentro del
contenedor de la API, donde está la GPU:

    docker compose -f docker-compose.yml -f docker-compose.gpu.yml run --rm --no-deps \
        -v ./evals:/evals api python /evals/medir_stt.py --modelos small medium
"""
import argparse
import asyncio
import json
import statistics
import sys
import time
import wave
from pathlib import Path

EVALS = Path(__file__).resolve().parent
sys.path[:0] = [str(EVALS), "/app", str(EVALS.parent / "service" / "src")]

from app.clients.stt import SttWhisper  # noqa: E402
from app.core import config  # noqa: E402
from app.dependencies.servicios import get_pronostico  # noqa: E402
from app.services import vocabulario  # noqa: E402
from metricas import contiene_nombre, wer  # noqa: E402


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--modelos", nargs="+", default=["small", "medium"])
    args = p.parse_args()
    casos = json.loads((EVALS / "casos.json").read_text(encoding="utf-8"))
    prompt = vocabulario.armar(asyncio.run(get_pronostico().catalogo()))

    for modelo in args.modelos:
        stt = SttWhisper(modelo, "auto", config.MODELOS_DIR / "whisper", config.WHISPER_BEAM)
        stt.cargar()
        for con_vocabulario in (False, True):
            stt.vocabulario = prompt if con_vocabulario else ""
            errores, nombres, tiempos = [], [], []
            for caso in casos:
                for variante in ("limpio", "ruido"):
                    with wave.open(str(EVALS / "audios" / f"{caso['id']}_{variante}.wav")) as w:
                        audio = w.readframes(w.getnframes())
                    t0 = time.perf_counter()
                    texto = stt.transcribir(audio)
                    tiempos.append((time.perf_counter() - t0) * 1000)
                    errores.append(wer(caso["pregunta"], texto))
                    nombres += [contiene_nombre(texto, n) for n in caso["nombres"]]
            print(f"{modelo:7} {stt.dispositivo} vocabulario={'sí' if con_vocabulario else 'no'}: "
                  f"WER {100 * statistics.mean(errores):.1f} % · nombres {100 * sum(nombres) / len(nombres):.1f} % · "
                  f"p50 {statistics.median(tiempos):.0f} ms · máx {max(tiempos):.0f} ms", flush=True)


if __name__ == "__main__":
    main()
