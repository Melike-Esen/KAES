"""Yönetim paneli için şifre denemesi sınırı (cihaz/IP başına).

Panel laptoptan, yani dükkânın ağından açılabildiğinde aynı ağdaki biri şifreyi deneme-yanılmayla
bulmaya çalışabilir. Bir cihazdan `window` süresi içinde `max_failures` yanlış denemeden sonra o cihaz
`block` süresi boyunca reddedilir (doğru şifreyle bile). Başarılı giriş sayacı sıfırlar.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Callable


class LoginGuard:
    def __init__(
        self,
        max_failures: int = 10,
        window: timedelta = timedelta(minutes=10),
        block: timedelta = timedelta(minutes=10),
        now: Callable[[], datetime] = datetime.now,
    ) -> None:
        self._max = max_failures
        self._window = window
        self._block = block
        self._now = now
        self._failures: dict[str, tuple[datetime, ...]] = {}
        self._blocked_until: dict[str, datetime] = {}

    def is_blocked(self, client: str) -> bool:
        until = self._blocked_until.get(client)
        if until is None:
            return False
        if self._now() >= until:
            self._blocked_until = {k: v for k, v in self._blocked_until.items() if k != client}
            return False
        return True

    def failure(self, client: str) -> None:
        now = self._now()
        recent = tuple(t for t in self._failures.get(client, ()) if now - t < self._window) + (now,)
        if len(recent) >= self._max:
            self._blocked_until = {**self._blocked_until, client: now + self._block}
            recent = ()
        self._failures = {**self._failures, client: recent}

    def success(self, client: str) -> None:
        if client in self._failures:
            self._failures = {k: v for k, v in self._failures.items() if k != client}

    @property
    def block_minutes(self) -> int:
        return int(self._block.total_seconds() // 60)
