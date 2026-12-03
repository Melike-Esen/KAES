"""Otomatik güncelleme: GitHub Releases'taki son sürümü kontrol eder, yeniyse kendini günceller.

Akış: belirli aralıklarla https://api.github.com/repos/<repo>/releases/latest okunur. Etiket (vX.Y.Z)
kurulu sürümden yeniyse ve sürümde "KuyumcuEkran-Guncelleme-X.Y.Z.zip" varsa, gizli bir PowerShell
işlemi (scripts/otomatik_guncelle.ps1) başlatılır. O işlem zip'i indirir, doğrular ve mevcut
güncelleyiciyi sessiz modda çalıştırır (yedek alır, ayarları korur, ekranı yeniden açar).

Güvenlik: yalnızca ayarlardaki deponun Release adresinden indirilir. Aynı sürüm için başarısız bir
denemeden sonra RETRY_HOURS saat beklenir; ekran sürekli kapanıp açılmaz.
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Mapping, Optional

import httpx

log = logging.getLogger("kuyumcu")

RETRY_HOURS = 6
UPDATE_ASSET = re.compile(r"^KuyumcuEkran-Guncelleme-(\d+\.\d+(?:\.\d+)?)\.zip$")
SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "otomatik_guncelle.ps1"


@dataclass(frozen=True)
class UpdateInfo:
    version: str
    url: str


def parse_version(text: str) -> Optional[tuple[int, int, int]]:
    match = re.fullmatch(r"v?(\d+)\.(\d+)(?:\.(\d+))?", str(text).strip())
    if not match:
        return None
    major, minor, patch = match.groups()
    return int(major), int(minor), int(patch or 0)


def find_update(release: Any, current: str, repo: str) -> Optional[UpdateInfo]:
    """Son sürüm kuruludan yeniyse ve güvenli bir güncelleme zip'i varsa onu döndürür."""
    if not isinstance(release, Mapping) or release.get("draft") or release.get("prerelease"):
        return None
    tag = str(release.get("tag_name", ""))
    latest, installed = parse_version(tag), parse_version(current)
    if latest is None or installed is None or latest <= installed:
        return None
    prefix = f"https://github.com/{repo}/releases/download/{tag}/"
    for asset in release.get("assets") or []:
        if not isinstance(asset, Mapping):
            continue
        name, url = str(asset.get("name", "")), str(asset.get("browser_download_url", ""))
        match = UPDATE_ASSET.match(name)
        if match and parse_version(match.group(1)) == latest and url.startswith(prefix):
            return UpdateInfo(version=".".join(map(str, latest)), url=url)
    return None


def launch_windows(info: UpdateInfo) -> None:
    """Güncelleyiciyi sunucudan bağımsız, gizli bir işlem olarak başlatır (sunucu kapansa da sürer)."""
    if sys.platform != "win32":
        raise RuntimeError("Otomatik güncelleme yalnızca Windows'ta çalışır")
    # Kurulu dosyalar güncelleme sırasında değişeceği için betiğin bir kopyası çalıştırılır
    copy = Path(tempfile.gettempdir()) / "kuyumcu_otomatik_guncelle.ps1"
    shutil.copyfile(SCRIPT, copy)
    # Gizli bir konsol: alt işlemler (powershell, robocopy, pip) bunu paylaşır, TV'de pencere açılmaz.
    # Windows'ta alt işlem, ana işlem (sunucu) kapatılınca kapanmaz; güncelleme sürer.
    flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
    subprocess.Popen(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-File", str(copy),
         "-Url", info.url, "-Surum", info.version, "-Hedef", str(SCRIPT.parents[1])],
        creationflags=flags, close_fds=True, cwd=str(SCRIPT.parents[1]),
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


class Updater:
    def __init__(
        self,
        client: httpx.AsyncClient,
        current_version: str,
        state_path: Path,
        launcher: Callable[[UpdateInfo], None] = launch_windows,
        now: Callable[[], datetime] = datetime.now,
    ) -> None:
        self._client = client
        self._current = current_version
        self._state_path = Path(state_path)
        self._launch = launcher
        self._now = now

    async def check(self, repo: str) -> str:
        """Sonuç: 'up_to_date', 'launched', 'waiting' (yakın zamanda denendi) veya 'error'."""
        try:
            res = await self._client.get(
                f"https://api.github.com/repos/{repo}/releases/latest",
                headers={"Accept": "application/vnd.github+json", "User-Agent": "KuyumcuEkran-Updater"},
                timeout=15,
            )
            res.raise_for_status()
            info = find_update(res.json(), self._current, repo)
        except (httpx.HTTPError, ValueError) as exc:
            log.warning("Güncelleme kontrolü yapılamadı: %s", exc)
            return "error"
        if info is None:
            return "up_to_date"
        last = self._last_attempt()
        if last and last.get("version") == info.version:
            when = _parse_time(last.get("at"))
            if when and self._now() - when < timedelta(hours=RETRY_HOURS):
                return "waiting"
        self._save_attempt(info.version)
        log.info("Yeni sürüm bulundu (%s -> %s); otomatik güncelleme başlatılıyor", self._current, info.version)
        try:
            self._launch(info)
        except (OSError, RuntimeError) as exc:
            log.error("Otomatik güncelleme başlatılamadı: %s", exc)
            return "error"
        return "launched"

    def _last_attempt(self) -> Optional[dict[str, Any]]:
        try:
            data = json.loads(self._state_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else None
        except (OSError, ValueError):
            return None

    def _save_attempt(self, version: str) -> None:
        try:
            self._state_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._state_path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"version": version, "at": self._now().isoformat()}), encoding="utf-8")
            os.replace(tmp, self._state_path)
        except OSError as exc:
            log.error("Güncelleme denemesi kaydedilemedi: %s", exc)


def _parse_time(value: Any) -> Optional[datetime]:
    try:
        return datetime.fromisoformat(str(value))
    except ValueError:
        return None
