"""Цифровая подпись файлов (Authenticode). Подпись включается переменной окружения:

VOICEPC_SIGN_THUMBPRINT — отпечаток сертификата из хранилища текущего пользователя (certmgr.msc → Личное).
    Подходит и для сертификатов на токене или в облаке, если их программа показывает сертификат в хранилище.
VOICEPC_SIGN_CMD — своя команда, {file} заменяется путём к файлу (например, signtool с облачной подписью).

Без переменных файлы остаются неподписанными. Если подпись запрошена, но не прошла, сборка останавливается."""
import base64
import os
import subprocess
from pathlib import Path

TIMESTAMP = "http://time.certum.pl"  # метка времени: подпись действует и после окончания сертификата

_SIGN = r"""
$ErrorActionPreference = 'Stop'
$cert = Get-ChildItem Cert:\CurrentUser\My -CodeSigningCert | Where-Object Thumbprint -eq $env:SIGN_THUMB
if (-not $cert) { throw "Сертификат $env:SIGN_THUMB не найден" }
Set-AuthenticodeSignature -LiteralPath $env:SIGN_FILE -Certificate $cert -HashAlgorithm SHA256 `
    -IncludeChain NotRoot -TimestampServer $env:SIGN_TS | Out-Null
"""
_CHECK = r"""
$s = Get-AuthenticodeSignature -LiteralPath $env:SIGN_FILE
if ($s.Status -ne 'Valid') { throw "Подпись недействительна: $($s.Status) $($s.StatusMessage)" }
if (-not $s.TimeStamperCertificate) { throw 'В подписи нет метки времени' }
"""


def _powershell(script: str, **env):
    # PSModulePath от PowerShell 7 мешает Windows PowerShell найти свои модули.
    e = {k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"}
    script = ("[Console]::OutputEncoding = [Text.Encoding]::UTF8\n$ProgressPreference = 'SilentlyContinue'\n"
              "try {" + script + "} catch { Write-Output $_.Exception.Message; exit 1 }")
    code = base64.b64encode(script.encode("utf-16-le")).decode()
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-OutputFormat", "Text", "-EncodedCommand", code],
                       env={**e, **env}, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise RuntimeError(r.stdout.strip() or r.stderr.strip())


def enabled() -> bool:
    return bool(os.environ.get("VOICEPC_SIGN_THUMBPRINT") or os.environ.get("VOICEPC_SIGN_CMD"))


def sign(path: Path):
    """Подписать файл и проверить подпись. Без настроек подписи ничего не делает."""
    if not enabled():
        return
    print("Подпись:", path, flush=True)
    cmd = os.environ.get("VOICEPC_SIGN_CMD")
    if cmd:
        subprocess.run(cmd.replace("{file}", f'"{path}"'), shell=True, check=True)
    else:
        thumb = os.environ["VOICEPC_SIGN_THUMBPRINT"].replace(" ", "").upper()
        _powershell(_SIGN, SIGN_FILE=str(path), SIGN_THUMB=thumb, SIGN_TS=TIMESTAMP)
    _powershell(_CHECK, SIGN_FILE=str(path))
