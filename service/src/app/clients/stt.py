"""Voz a texto con faster-whisper. El modelo se carga una sola vez."""
import logging
import threading

import numpy as np

logger = logging.getLogger(__name__)


class SttWhisper:
    def __init__(self, modelo: str, dispositivo: str, carpeta, beam: int = 5):
        self.nombre = modelo
        self.dispositivo = dispositivo
        self.carpeta = carpeta
        self.beam = beam
        self.vocabulario = ""  # nombres del catálogo, para que los reconozca mejor
        self._modelo = None
        self._candado = threading.Lock()  # el modelo atiende un audio a la vez

    def cargar(self) -> None:
        import ctranslate2
        from faster_whisper import WhisperModel

        local = self.carpeta / self.nombre
        origen = str(local) if local.is_dir() else self.nombre
        hay_gpu = ctranslate2.get_cuda_device_count() > 0
        if self.dispositivo == "cuda" or (self.dispositivo == "auto" and hay_gpu):
            try:
                modelo = WhisperModel(origen, device="cuda", compute_type="float16",
                                      download_root=str(self.carpeta))
                # Una transcripción de prueba: si faltan librerías CUDA, falla aquí y no en el primer usuario.
                list(modelo.transcribe(np.zeros(16000, dtype=np.float32), language="es")[0])
                self._modelo, self.dispositivo = modelo, "cuda"
                logger.info("Whisper %s en GPU (float16)", self.nombre)
                return
            except Exception:
                logger.exception("Whisper no pudo usar la GPU; se usa la CPU")
        self._modelo = WhisperModel(origen, device="cpu", compute_type="int8", download_root=str(self.carpeta))
        self.dispositivo = "cpu"
        logger.info("Whisper %s en CPU (int8)", self.nombre)

    @property
    def listo(self) -> bool:
        return self._modelo is not None

    def transcribir(self, pcm: bytes) -> str:
        """pcm: PCM16 mono 16 kHz. Devuelve "" si no hay voz."""
        audio = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768.0
        with self._candado:
            segmentos, _ = self._modelo.transcribe(
                audio,
                language="es",
                beam_size=self.beam,
                vad_filter=True,
                initial_prompt=self.vocabulario or None,
                condition_on_previous_text=False,
            )
            # Se descartan los segmentos que Whisper "inventa" sobre ruido.
            partes = [s.text for s in segmentos if not (s.no_speech_prob > 0.6 and s.avg_logprob < -0.8)]
        return " ".join("".join(partes).split())
