"""Скачивает голосовые модели (≈1.2 ГБ, в git их нет): Vosk TTS (русский) и Piper (украинский).
Запуск: python scripts/download_models.py  — уже скачанное пропускается."""
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

TTS = Path(__file__).resolve().parent.parent / "models" / "tts"
VOSK = ("vosk-model-tts-ru-0.9-multi", "https://alphacephei.com/vosk/models/vosk-model-tts-ru-0.9-multi.zip")
PIPER = "https://huggingface.co/rhasspy/piper-voices/resolve/main/uk/uk_UA/{n}/high/uk_UA-{n}-high.onnx"
PIPER_VOICES = ["mykyta", "oleksa", "tetiana"]


def download(url: str, dest: Path):
    tmp = dest.with_suffix(dest.suffix + ".part")
    print(f"↓ {url}")
    with urllib.request.urlopen(url, timeout=60) as r, open(tmp, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while chunk := r.read(1 << 20):
            f.write(chunk)
            done += len(chunk)
            if total:
                print(f"\r  {done >> 20} / {total >> 20} МБ", end="", flush=True)
    print()
    tmp.replace(dest)


def main():
    TTS.mkdir(parents=True, exist_ok=True)
    name, url = VOSK
    if not (TTS / name / "model.onnx").exists():
        z = TTS / f"{name}.zip"
        download(url, z)
        print("  распаковка…")
        with zipfile.ZipFile(z) as f:
            f.extractall(TTS)
        z.unlink()
    for n in PIPER_VOICES:
        onnx = TTS / f"uk_UA-{n}-high.onnx"
        for u, d in ((PIPER.format(n=n), onnx), (PIPER.format(n=n) + ".json", Path(str(onnx) + ".json"))):
            if not d.exists():
                download(u, d)
    print("Готово: модели в", TTS)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001
        print("Ошибка:", e)
        sys.exit(1)
