"""TV ekranındaki kiosk tarayıcı penceresini (Chrome veya Edge) kapatma (ESC tuşu için)."""

from __future__ import annotations

import logging
import subprocess
import sys

log = logging.getLogger("kuyumcu")

# baslat.bat'taki --user-data-dir adı; yalnızca bu profille açılan tarayıcı kapatılır.
KIOSK_PROFILE = "KuyumcuEkranChrome"
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "::1", "localhost"})

_PS_SCRIPT = (
    "Get-CimInstance Win32_Process -Filter \"Name='chrome.exe' OR Name='msedge.exe'\" | "
    f"Where-Object {{ $_.CommandLine -like '*{KIOSK_PROFILE}*' }} | "
    "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
)


def is_local(host: str | None) -> bool:
    return host in LOOPBACK_HOSTS


def close_kiosk() -> bool:
    """Kiosk Chrome'u arka planda kapatır. Windows dışında bir şey yapmaz."""
    if sys.platform != "win32":
        log.warning("Kiosk kapatma yalnızca Windows'ta desteklenir")
        return False
    try:
        subprocess.Popen(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", _PS_SCRIPT],
            creationflags=subprocess.CREATE_NO_WINDOW,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        return True
    except OSError as exc:
        log.error("Kiosk kapatılamadı: %s", exc)
        return False
