# PyInstaller: сборка папки dist/VoicePC (VoicePC.exe + _internal). Запуск: python installer/build.py
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

ROOT = Path(SPECPATH).parent
datas = [
    (str(ROOT / "models" / "paddle"), "models/paddle"),
    (str(ROOT / "models" / "lexicon"), "models/lexicon"),
]
datas += [(str(ROOT / "voicepc" / "ui" / "icon.png"), "voicepc/ui")]
datas += collect_data_files("piper_tts")  # espeak-ng-data
datas += collect_data_files("vosk_tts")
binaries = collect_dynamic_libs("onnxruntime") + collect_dynamic_libs("sounddevice")

a = Analysis(
    [str(ROOT / "installer" / "launcher.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=["piper_tts.config", "vosk_tts", "tokenizers.implementations"],
    excludes=["tkinter", "matplotlib", "torch", "pytest", "IPython", "PySide6.QtWebEngineCore",
              "PySide6.QtQuick", "PySide6.QtQml", "PySide6.QtPdf", "PySide6.Qt3DCore"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="VoicePC",
    icon=str(ROOT / "installer" / "voicepc.ico"),
    console=False,
    version=str(ROOT / "build" / "version_info.txt"),
)
coll = COLLECT(exe, a.binaries, a.datas, name="VoicePC")
