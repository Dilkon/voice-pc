import os
import sys
from pathlib import Path

# В собранном .exe (PyInstaller) данные лежат рядом с программой.
ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
MODELS = ROOT / "models"
PADDLE = MODELS / "paddle"
LEXICON = MODELS / "lexicon"
TTS = MODELS / "tts"
CONFIG_DIR = Path(os.environ.get("APPDATA", Path.home())) / "VoicePC"
