"""Yönetim paneli şifre denemesi sınırı: panel laptoptan (ağdan) açılınca kaba kuvvet denemesine karşı."""

from datetime import datetime, timedelta

from backend.app.login_guard import LoginGuard


class Clock:
    def __init__(self):
        self.now = datetime(2026, 12, 3, 12, 0)

    def __call__(self):
        return self.now


def test_blocks_after_max_failures_then_releases():
    clock = Clock()
    guard = LoginGuard(max_failures=3, window=timedelta(minutes=10), block=timedelta(minutes=10), now=clock)
    for _ in range(2):
        guard.failure("192.168.1.50")
    assert not guard.is_blocked("192.168.1.50")
    guard.failure("192.168.1.50")
    assert guard.is_blocked("192.168.1.50")
    assert not guard.is_blocked("192.168.1.60")          # başka cihaz etkilenmez
    clock.now += timedelta(minutes=11)
    assert not guard.is_blocked("192.168.1.50")


def test_old_failures_expire_and_success_resets():
    clock = Clock()
    guard = LoginGuard(max_failures=3, window=timedelta(minutes=10), block=timedelta(minutes=10), now=clock)
    guard.failure("a"); guard.failure("a")
    clock.now += timedelta(minutes=11)                   # eski denemeler süre dışı
    guard.failure("a")
    assert not guard.is_blocked("a")
    guard.failure("a"); guard.success("a"); guard.failure("a")
    assert not guard.is_blocked("a")


def test_api_rejects_after_too_many_wrong_passwords(client):
    for _ in range(10):
        assert client.get("/api/admin/products", auth=("x", "yanlis")).status_code == 401
    res = client.get("/api/admin/products", auth=AUTH)   # doğru şifre de bir süre kabul edilmez
    assert res.status_code == 429 and "dakika" in res.json()["detail"]


from tests.test_api import AUTH, client  # noqa: E402,F401  (ortak fixture)
