"""Texto a voz con Piper. Devuelve un WAV PCM16 mono."""
import io
import threading
import wave


class TtsPiper:
    def __init__(self, voz: str, carpeta):
        self.voz = voz
        self.ruta = carpeta / "piper" / f"{voz}.onnx"
        self._voz = None
        self._candado = threading.Lock()

    def cargar(self) -> None:
        from piper_tts import PiperVoice

        self._voz = PiperVoice.load(str(self.ruta))

    @property
    def listo(self) -> bool:
        return self._voz is not None

    def sintetizar(self, texto: str) -> bytes:
        salida = io.BytesIO()
        with self._candado, wave.open(salida, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(self._voz.config.sample_rate)
            self._voz.synthesize_wav(texto, wav, set_wav_format=False)
        return salida.getvalue()
