"""Понятное объяснение ошибки на языке программы. Технические подробности — в журнале."""
import errno
import socket
import urllib.error
import zipfile

from .i18n import tr


class UserError(Exception):
    """Ошибка с готовым переведённым текстом."""


def explain(e: Exception) -> str:
    if isinstance(e, UserError):
        return str(e)
    if isinstance(e, urllib.error.HTTPError):
        return tr("Сервер ответил ошибкой {code}.", code=e.code)
    if isinstance(e, (urllib.error.URLError, socket.timeout, ConnectionError, TimeoutError)):
        return tr("Нет связи с сервером — проверьте подключение к интернету.")
    if isinstance(e, zipfile.BadZipFile):
        return tr("Скачанный архив повреждён — повторите загрузку.")
    if type(e).__name__ == "PortAudioError":  # sounddevice; без импорта, чтобы не открывать звук ради проверки
        return tr("Нет устройства вывода звука — подключите наушники или колонки и перезапустите программу.")
    if isinstance(e, PermissionError):
        return tr("Нет доступа к файлу или папке: {path}", path=e.filename or "?")
    if isinstance(e, FileNotFoundError):
        return tr("Файл не найден: {path}. Переустановите программу.", path=e.filename or "?")
    if isinstance(e, MemoryError):
        return tr("Не хватает оперативной памяти — закройте другие программы.")
    if isinstance(e, OSError) and e.errno == errno.ENOSPC:
        return tr("На диске закончилось место.")
    return tr("непредвиденная ошибка {name}, подробности в файле %APPDATA%\\VoicePC\\log.txt", name=type(e).__name__)
