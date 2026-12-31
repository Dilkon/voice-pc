"""Скачивание голосовых моделей (в git и в установщике их нет — ≈1.2 ГБ):
Vosk TTS (русский) и Piper (украинский). Уже скачанное пропускается, обрыв докачивается заново."""
import shutil
import threading
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from .errors import UserError
from .i18n import tr
from .paths import TTS

VOSK_NAME = "vosk-model-tts-ru-0.9-multi"
VOSK_URL = f"https://alphacephei.com/vosk/models/{VOSK_NAME}.zip"
PIPER = "https://huggingface.co/rhasspy/piper-voices/resolve/main/uk/uk_UA/{n}/high/uk_UA-{n}-high.onnx"
PIPER_VOICES = ["mykyta", "oleksa", "tetiana"]

# Для проверки места: архив Vosk (783 МБ) лежит на диске, пока распаковывается (894 МБ).
FINAL_BYTES = 1_230_000_000
PEAK_BYTES = 2_020_000_000


class Cancelled(Exception):
    pass


@dataclass
class Item:
    title: str
    url: str
    dest: Path
    unzip: bool = False


def missing(folder: Path = TTS) -> list[Item]:
    items = []
    if not (folder / VOSK_NAME / "model.onnx").exists():
        items.append(Item(tr("Русские голоса (Vosk)"), VOSK_URL, folder / f"{VOSK_NAME}.zip", unzip=True))
    for n in PIPER_VOICES:
        onnx = folder / f"uk_UA-{n}-high.onnx"
        title = tr("Украинский голос {name}", name=n.capitalize())
        if not Path(str(onnx) + ".json").exists():
            items.append(Item(tr("{title} (настройки)", title=title), PIPER.format(n=n) + ".json", Path(str(onnx) + ".json")))
        if not onnx.exists():
            items.append(Item(title, PIPER.format(n=n), onnx))
    return items


def needed_bytes(items: list[Item]) -> int:
    if not items:
        return 0
    return PEAK_BYTES if any(i.unzip for i in items) else 340_000_000


# progress(title, done_bytes, total_bytes, index, count)
Progress = Callable[[str, int, int, int, int], None]


def download_all(progress: Progress, cancel: Optional[threading.Event] = None, folder: Path = TTS):
    folder.mkdir(parents=True, exist_ok=True)
    items = missing(folder)
    free = shutil.disk_usage(folder).free
    need = needed_bytes(items)
    if free < need:
        raise UserError(tr("Мало места на диске: нужно {need} ГБ, свободно {free} ГБ", need=f"{need / 1e9:.1f}", free=f"{free / 1e9:.1f}"))
    for k, it in enumerate(items):
        _fetch(it, lambda d, t: progress(it.title, d, t, k, len(items)), cancel)
        if it.unzip:
            progress(tr("{title} — распаковка", title=it.title), 0, 0, k, len(items))
            with zipfile.ZipFile(it.dest) as z:
                for m in z.infolist():
                    if cancel and cancel.is_set():
                        raise Cancelled()
                    z.extract(m, folder)
            it.dest.unlink()


def _fetch(it: Item, progress: Callable[[int, int], None], cancel: Optional[threading.Event]):
    if it.dest.exists():  # скачанный, но не распакованный архив
        return
    tmp = it.dest.with_suffix(it.dest.suffix + ".part")
    req = urllib.request.Request(it.url, headers={"User-Agent": "VoicePC"})
    with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while chunk := r.read(1 << 20):
            if cancel and cancel.is_set():
                f.close()
                tmp.unlink(missing_ok=True)
                raise Cancelled()
            f.write(chunk)
            done += len(chunk)
            progress(done, total)
    tmp.replace(it.dest)
