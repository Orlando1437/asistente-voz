"""Descarga el modelo de Whisper y la voz de Piper (se usa al construir la imagen).

    python descargar_modelos.py --destino /modelos --whisper medium --voz es_MX-claude-high
"""
import argparse
import urllib.request
from pathlib import Path

VOCES = "https://huggingface.co/rhasspy/piper-voices/resolve/main"


def descargar_voz(voz: str, carpeta: Path) -> Path:
    """es_MX-claude-high → es/es_MX/claude/high/es_MX-claude-high.onnx (+ .json)."""
    idioma, nombre, calidad = voz.split("-")
    base = f"{VOCES}/{idioma.split('_')[0]}/{idioma}/{nombre}/{calidad}/{voz}.onnx"
    carpeta.mkdir(parents=True, exist_ok=True)
    for url, archivo in ((base, f"{voz}.onnx"), (base + ".json", f"{voz}.onnx.json")):
        destino = carpeta / archivo
        if not destino.exists():
            urllib.request.urlretrieve(url, destino)  # nosec B310 - URL fija https
    return carpeta / f"{voz}.onnx"


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--destino", type=Path, required=True)
    p.add_argument("--whisper", default="")
    p.add_argument("--voz", default="")
    args = p.parse_args()
    if args.voz:
        descargar_voz(args.voz, args.destino / "piper")
    if args.whisper:
        from faster_whisper import download_model

        download_model(args.whisper, output_dir=str(args.destino / "whisper" / args.whisper))


if __name__ == "__main__":
    main()
