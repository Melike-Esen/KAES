"""GitHub Releases'tan otomatik güncelleme: sürüm karşılaştırma, güvenli adres, tekrar deneme sınırı."""

import asyncio
import json
from datetime import datetime, timedelta

import httpx

from backend.app.schedule import TZ
from backend.app.updater import UpdateInfo, Updater, find_update, parse_version

REPO = "Melike-Esen/KAES"
ASSET = "https://github.com/Melike-Esen/KAES/releases/download/v1.7.0/KuyumcuEkran-Guncelleme-1.7.0.zip"


def release(tag="v1.7.0", assets=None, draft=False, prerelease=False):
    if assets is None:
        assets = [{"name": "KuyumcuEkran.zip",
                   "browser_download_url": "https://github.com/Melike-Esen/KAES/releases/download/v1.7.0/KuyumcuEkran.zip"},
                  {"name": "KuyumcuEkran-Guncelleme-1.7.0.zip", "browser_download_url": ASSET}]
    return {"tag_name": tag, "draft": draft, "prerelease": prerelease, "assets": assets}


def test_parse_version():
    assert parse_version("v1.7.0") == (1, 7, 0)
    assert parse_version("1.6.1\n") == (1, 6, 1)
    assert parse_version("1.10") == (1, 10, 0)
    assert parse_version("bozuk") is None


def test_find_update_only_when_newer_with_update_zip():
    assert find_update(release(), "1.6.1", REPO) == UpdateInfo(version="1.7.0", url=ASSET)
    assert find_update(release(), "1.7.0", REPO) is None               # zaten güncel
    assert find_update(release(), "1.8.0", REPO) is None               # kurulu daha yeni
    assert find_update(release(assets=[]), "1.6.1", REPO) is None      # güncelleme zip'i yok
    assert find_update(release(draft=True), "1.6.1", REPO) is None
    assert find_update(release(prerelease=True), "1.6.1", REPO) is None
    assert find_update({"bozuk": 1}, "1.6.1", REPO) is None


def test_find_update_rejects_foreign_or_mismatched_urls():
    evil = [{"name": "KuyumcuEkran-Guncelleme-1.7.0.zip", "browser_download_url": "https://evil.example/x.zip"}]
    assert find_update(release(assets=evil), "1.6.1", REPO) is None
    other_tag = [{"name": "KuyumcuEkran-Guncelleme-1.7.0.zip",
                  "browser_download_url": "https://github.com/Melike-Esen/KAES/releases/download/v9.9.9/x.zip"}]
    assert find_update(release(assets=other_tag), "1.6.1", REPO) is None


class Clock:
    def __init__(self):
        self.now = datetime(2026, 12, 3, 12, 0, tzinfo=TZ)

    def __call__(self):
        return self.now


def make_updater(tmp_path, handler, current="1.6.1"):
    launched = []
    clock = Clock()
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    updater = Updater(client, current_version=current, state_path=tmp_path / "guncelleme.json",
                      launcher=lambda info: launched.append(info), now=clock)
    return updater, launched, clock, client


def test_check_launches_once_and_waits_before_retrying_same_version(tmp_path):
    calls = []

    def handler(request):
        calls.append(str(request.url))
        return httpx.Response(200, json=release())

    updater, launched, clock, client = make_updater(tmp_path, handler)
    assert asyncio.run(updater.check(REPO)) == "launched"
    assert launched == [UpdateInfo("1.7.0", ASSET)]
    assert calls == [f"https://api.github.com/repos/{REPO}/releases/latest"]
    # Program yeniden başladı ama güncelleme olmadı (aynı sürüm hâlâ kurulu): 6 saat denenmez
    again, launched2, clock2, _ = make_updater(tmp_path, handler)
    assert asyncio.run(again.check(REPO)) == "waiting"
    assert launched2 == []
    clock2.now += timedelta(hours=7)
    assert asyncio.run(again.check(REPO)) == "launched"
    saved = json.loads((tmp_path / "guncelleme.json").read_text(encoding="utf-8"))
    assert saved["version"] == "1.7.0"


def test_check_handles_up_to_date_and_errors(tmp_path):
    updater, launched, _, _ = make_updater(tmp_path, lambda r: httpx.Response(200, json=release()), current="1.7.0")
    assert asyncio.run(updater.check(REPO)) == "up_to_date"
    failing, launched2, _, _ = make_updater(tmp_path, lambda r: httpx.Response(500))
    assert asyncio.run(failing.check(REPO)) == "error"
    assert launched == launched2 == []
