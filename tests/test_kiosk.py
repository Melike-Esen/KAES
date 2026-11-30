"""Kiosk kapatma yardımcıları."""

import subprocess
import sys

import pytest

from backend.app import kiosk


@pytest.mark.parametrize(("host", "expected"), [("127.0.0.1", True), ("::1", True), ("192.168.1.5", False), (None, False)])
def test_is_local(host, expected):
    assert kiosk.is_local(host) is expected


@pytest.mark.skipif(sys.platform != "win32", reason="Windows'a özel")
def test_close_kiosk_targets_only_kiosk_profile(monkeypatch):
    seen = {}
    monkeypatch.setattr(kiosk.subprocess, "Popen", lambda args, **kw: seen.setdefault("args", args))
    assert kiosk.close_kiosk() is True
    assert "KuyumcuEkranChrome" in seen["args"][-1]


@pytest.mark.skipif(sys.platform != "win32", reason="Windows'a özel")
def test_close_kiosk_handles_error(monkeypatch):
    def boom(*a, **k):
        raise OSError("yok")
    monkeypatch.setattr(kiosk.subprocess, "Popen", boom)
    assert kiosk.close_kiosk() is False
