import os
import sys
from pathlib import Path

FROZEN = getattr(sys, "frozen", False)
# В собранной программе (PyInstaller) модели OCR лежат внутри сборки (_internal),
# а голоса скачиваются в папку установки рядом с VoicePC.exe.
ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
APP_DIR = Path(sys.executable).resolve().parent if FROZEN else ROOT
MODELS = ROOT / "models"
PADDLE = MODELS / "paddle"
LEXICON = MODELS / "lexicon"
TTS = APP_DIR / "models" / "tts"
CONFIG_DIR = Path(os.environ.get("APPDATA", Path.home())) / "VoicePC"
