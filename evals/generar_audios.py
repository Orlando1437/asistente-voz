"""Genera los audios de las evals: cada pregunta leída por una voz de Piper DISTINTA a la del asistente,
limpia y con ruido de fondo leve, en WAV PCM16 mono de 16 kHz (lo que manda el navegador).

    service/.venv/Scripts/python evals/generar_audios.py [--casos evals/casos.json]
"""
import argparse
import io
import json
import sys
import wave
from pathlib import Path

import av
import numpy as np

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "service" / "src"))

from descargar_modelos import descargar_voz  # noqa: E402

VOZ_EVALS = "es_ES-davefx-medium"  # el asistente habla con es_MX-claude-high
SNR_RUIDO_DB = 20


def a_16k(wav: bytes) -> np.ndarray:
    muestreo = av.AudioResampler(format="s16", layout="mono", rate=16000)
    partes = []
    with av.open(io.BytesIO(wav)) as entrada:
        for cuadro in entrada.decode(audio=0):
            partes += [c.to_ndarray().reshape(-1) for c in muestreo.resample(cuadro)]
    partes += [c.to_ndarray().reshape(-1) for c in muestreo.resample(None)]
    silencio = np.zeros(4800, dtype=np.int16)  # 0,3 s antes y después, como al soltar el botón
    return np.concatenate([silencio, *partes, silencio])


def con_ruido(audio: np.ndarray, semilla: int) -> np.ndarray:
    """Ruido grave (tipo oficina/ventilador) con la relación señal/ruido indicada."""
    ruido = np.random.default_rng(semilla).standard_normal(len(audio))
    ruido = np.convolve(ruido, np.ones(4) / 4, mode="same")
    voz = audio.astype(np.float64)
    potencia_voz = np.mean(voz[np.abs(voz) > 500] ** 2)
    ruido *= np.sqrt(potencia_voz / 10 ** (SNR_RUIDO_DB / 10) / np.mean(ruido ** 2))
    return np.clip(voz + ruido, -32768, 32767).astype(np.int16)


def guardar(ruta: Path, audio: np.ndarray) -> None:
    with wave.open(str(ruta), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(audio.tobytes())


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--casos", type=Path, default=RAIZ / "evals" / "casos.json")
    args = p.parse_args()

    from piper_tts import PiperVoice

    voz = PiperVoice.load(str(descargar_voz(VOZ_EVALS, RAIZ / "modelos" / "piper")))
    carpeta = RAIZ / "evals" / "audios"
    carpeta.mkdir(exist_ok=True)
    casos = json.loads(args.casos.read_text(encoding="utf-8"))
    for n, caso in enumerate(casos):
        salida = io.BytesIO()
        with wave.open(salida, "wb") as w:
            voz.synthesize_wav(caso["pregunta"], w)
        audio = a_16k(salida.getvalue())
        guardar(carpeta / f"{caso['id']}_limpio.wav", audio)
        guardar(carpeta / f"{caso['id']}_ruido.wav", con_ruido(audio, n))
    print(f"{len(casos)} preguntas × 2 variantes en {carpeta}")


if __name__ == "__main__":
    main()
