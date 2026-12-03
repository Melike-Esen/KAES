"""Otomatik güncelleme: GitHub'daki deploy dalını izler (VERSION büyükse dalın zip'ini kurar)."""

import asyncio
import json
from datetime import datetime, timedelta

import httpx
import pytest

from backend.app.schedule import TZ
from backend.app.schemas import Settings
from backend.app.updater import UpdateInfo, Updater, branch_update, parse_version

REPO = "Melike-Esen/KAES"
ZIP = "https://api.github.com/repos/Melike-Esen/KAES/zipball/deploy"


def test_parse_version():
    assert parse_version("v1.7.0") == (1, 7, 0)
    assert parse_version("1.6.1\n") == (1, 6, 1)
    assert parse_version("1.10") == (1, 10, 0)
    assert parse_version("bozuk") is None


def test_branch_update_only_when_newer():
    assert branch_update("1.7.1\n", "1.7.0", REPO, "deploy") == UpdateInfo(version="1.7.1", url=ZIP)
    assert branch_update("1.7.0", "1.7.0", REPO, "deploy") is None       # zaten güncel
    assert branch_update("1.6.9", "1.7.0", REPO, "deploy") is None       # dal daha eski
    assert branch_update("<html>", "1.7.0", REPO, "deploy") is None      # VERSION okunamadı


def test_settings_validate_repo_and_branch():
    assert Settings().update_branch == "deploy" and Settings().update_repo == REPO
    with pytest.raises(ValueError):
        Settings(update_branch="deploy?x=1")
    with pytest.raises(ValueError):
        Settings(update_repo="https://evil.example/x")


class Clock:
    def __init__(self):
        self.now = datetime(2026, 12, 3, 12, 0, tzinfo=TZ)

    def __call__(self):
        return self.now


def make_updater(tmp_path, handler, current="1.7.0"):
    launched = []
    clock = Clock()
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    updater = Updater(client, current_version=current, state_path=tmp_path / "guncelleme.json",
                      launcher=lambda info: launched.append(info), now=clock)
    return updater, launched, clock


def test_check_reads_branch_version_and_waits_before_retrying(tmp_path):
    calls = []

    def handler(request):
        calls.append((str(request.url), request.headers.get("accept")))
        return httpx.Response(200, text="1.7.1\n")

    updater, launched, _ = make_updater(tmp_path, handler)
    assert asyncio.run(updater.check(REPO, "deploy")) == "launched"
    assert launched == [UpdateInfo("1.7.1", ZIP)]
    assert calls == [(f"https://api.github.com/repos/{REPO}/contents/VERSION?ref=deploy", "application/vnd.github.raw")]
    # Program yeniden başladı ama sürüm değişmedi (kurulum olmadı): aynı sürüm 6 saat denenmez
    again, launched2, clock2 = make_updater(tmp_path, handler)
    assert asyncio.run(again.check(REPO, "deploy")) == "waiting"
    assert launched2 == []
    clock2.now += timedelta(hours=7)
    assert asyncio.run(again.check(REPO, "deploy")) == "launched"
    assert json.loads((tmp_path / "guncelleme.json").read_text(encoding="utf-8"))["version"] == "1.7.1"


def test_check_handles_up_to_date_and_errors(tmp_path):
    updater, launched, _ = make_updater(tmp_path, lambda r: httpx.Response(200, text="1.7.0"))
    assert asyncio.run(updater.check(REPO, "deploy")) == "up_to_date"
    missing, launched2, _ = make_updater(tmp_path, lambda r: httpx.Response(404))   # dal yok
    assert asyncio.run(missing.check(REPO, "deploy")) == "error"
    assert launched == launched2 == []
