"""Сборка установщика: python installer/build.py  →  dist/VoicePC-<версия>.msi

1) PyInstaller собирает программу в dist/VoicePC;
2) WiX 3 (tools/wix, скачивается сам) собирает из неё MSI;
3) в MSI добавляется резерв места под голоса (таблица ReserveCost), чтобы
   проверка свободного места учитывала то, что скачается во время установки;
4) VoicePC.exe и MSI подписываются, если задан сертификат (см. installer/sign.py)."""
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from voicepc import __version__  # noqa: E402
from voicepc.download import PEAK_BYTES  # noqa: E402

import sign  # noqa: E402  (installer/sign.py)
import ui_texts  # noqa: E402  (installer/ui_texts.py)

BUILD = ROOT / "build"
DIST = ROOT / "dist"
APP = DIST / "VoicePC"
WIX = ROOT / "tools" / "wix"
WIX_URL = "https://github.com/wixtoolset/wix3/releases/download/wix3141rtm/wix314-binaries.zip"
PY = sys.executable


def run(*cmd):
    print(">", " ".join(str(c) for c in cmd), flush=True)
    subprocess.run([str(c) for c in cmd], check=True, cwd=ROOT)


def ensure_wix():
    if (WIX / "candle.exe").exists():
        return
    WIX.mkdir(parents=True, exist_ok=True)
    z = WIX / "wix.zip"
    print("Скачиваю WiX 3.14…")
    urllib.request.urlretrieve(WIX_URL, z)
    with zipfile.ZipFile(z) as f:
        f.extractall(WIX)
    z.unlink()


def version_info():
    v = tuple(int(x) for x in __version__.split(".")) + (0,)
    BUILD.mkdir(exist_ok=True)
    (BUILD / "version_info.txt").write_text(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={v}, prodvers={v}),
  kids=[StringFileInfo([StringTable('041904B0', [
    StringStruct('CompanyName', 'Dilkon'),
    StringStruct('FileDescription', 'Voice PC — озвучка субтитров'),
    StringStruct('FileVersion', '{__version__}'),
    StringStruct('ProductName', 'Voice PC'),
    StringStruct('ProductVersion', '{__version__}')])]),
    VarFileInfo([VarStruct('Translation', [1049, 1200])])])
""", encoding="utf-8")


def pyinstaller():
    shutil.rmtree(APP, ignore_errors=True)
    run(PY, "-m", "PyInstaller", "--noconfirm", "--clean", "--distpath", DIST, "--workpath", BUILD / "pyi",
        ROOT / "installer" / "voicepc.spec")
    tts = APP / "models" / "tts"  # голоса не входят в MSI, их скачивает установщик
    if tts.exists():
        shutil.rmtree(tts)


def wix() -> Path:
    art = BUILD / "art"
    run(PY, ROOT / "installer" / "art.py", art)
    wxs = BUILD / "AppFiles.wxs"
    run(WIX / "heat.exe", "dir", APP, "-nologo", "-cg", "AppFiles", "-dr", "INSTALLFOLDER", "-srd", "-ag",
        "-sfrag", "-sreg", "-scom", "-var", "var.SourceDir", "-out", wxs)
    text = wxs.read_text(encoding="utf-8")
    exe_id = re.search(r'<File Id="(\w+)"[^>]*Source="\$\(var\.SourceDir\)\\VoicePC\.exe"', text).group(1)
    text = text.replace("<Component ", '<Component Win64="yes" ')
    wxs.write_text(text, encoding="utf-8")
    loc, ui = ui_texts.generate(BUILD)
    defs = [f"-dVersion={__version__}", f"-dSourceDir={APP}", f"-dArtDir={art}", f"-dExeId={exe_id}"]
    objs = BUILD / "obj"
    objs.mkdir(exist_ok=True)
    run(WIX / "candle.exe", "-nologo", "-arch", "x64", "-ext", "WixUIExtension", "-ext", "WixUtilExtension",
        *defs, "-out", f"{objs}\\", ROOT / "installer" / "Product.wxs", wxs, ui)
    msi = DIST / f"VoicePC-{__version__}.msi"
    run(WIX / "light.exe", "-nologo", "-ext", "WixUIExtension", "-ext", "WixUtilExtension", "-cultures:ru-ru", "-loc", loc,
        "-spdb", "-sice:ICE61", "-sice:ICE91",
        "-sice:ICE43", "-sice:ICE57", "-sice:ICE69",  # ярлыки per-machine: ложные срабатывания
        "-out", msi, objs / "Product.wixobj", objs / "AppFiles.wixobj", objs / "UiTexts.wixobj")
    return msi


def patch_msi(msi: Path):
    """То, чего не умеет WiX. Резерв места под голоса: MSI покажет его в «Требуется» и не даст ставить на заполненный диск."""
    import warnings
    warnings.simplefilter("ignore", DeprecationWarning)
    import msilib
    db = msilib.OpenDatabase(str(msi), msilib.MSIDBOPEN_TRANSACT)
    db.OpenView("CREATE TABLE `ReserveCost` (`ReserveKey` CHAR(72) NOT NULL, `Component_` CHAR(72) NOT NULL, "
                "`ReserveFolder` CHAR(72), `ReserveLocal` LONG NOT NULL, `ReserveSource` LONG NOT NULL "
                "PRIMARY KEY `ReserveKey`)").Execute(None)
    db.OpenView(f"INSERT INTO `ReserveCost` (`ReserveKey`, `Component_`, `ReserveFolder`, `ReserveLocal`, "
                f"`ReserveSource`) VALUES ('VoiceModels', 'Voices', 'TTSDIR', {PEAK_BYTES}, 0)").Execute(None)
    ui_texts.static_progress(db)
    ui_texts.enlarge_errors(db)
    db.Commit()


if __name__ == "__main__":
    ensure_wix()
    version_info()
    if "--skip-exe" not in sys.argv:
        pyinstaller()
    sign.sign(APP / "VoicePC.exe")  # до упаковки в MSI
    msi = wix()
    patch_msi(msi)
    sign.sign(msi)  # последним: любое изменение MSI портит подпись
    print(f"\nГотово: {msi}  ({msi.stat().st_size / 1e6:.0f} МБ)")
    if not sign.enabled():
        print("Внимание: файлы не подписаны (см. README, «Подпись»).")
