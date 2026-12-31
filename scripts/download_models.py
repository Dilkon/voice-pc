"""Скачивает голосовые модели (≈1.2 ГБ, в git их нет): Vosk TTS (русский) и Piper (украинский).
Запуск: python scripts/download_models.py  — уже скачанное пропускается."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from voicepc.download import download_all  # noqa: E402
from voicepc.paths import TTS  # noqa: E402

last = [""]


def progress(title, done, total, k, n):
    if title != last[0]:
        print(("\n" if last[0] else "") + f"[{k + 1}/{n}] {title}", flush=True)
        last[0] = title
    if total:
        print(f"\r  {done >> 20} / {total >> 20} МБ", end="", flush=True)


if __name__ == "__main__":
    try:
        download_all(progress)
        print("\nГотово: модели в", TTS)
    except Exception as e:  # noqa: BLE001
        print("\nОшибка:", e)
        sys.exit(1)
