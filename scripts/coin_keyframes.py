"""Dönen sikkenin animasyon karelerini üretir -> frontend/display/coin-anim.css

Dönüş sabit hızda değil: yüzler bize dönükken yavaşlar, kenardan geçerken hızlanır
(hiç durmaz). Işık ve yüzey parlaması her karede sikkenin gerçek açısından
hesaplandığı için hepsi birbiriyle tam uyumlu kalır.

Çalıştırma:  .venv\\Scripts\\python scripts\\coin_keyframes.py
"""

from __future__ import annotations

import math
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "frontend" / "display" / "coin-anim.css"
STEPS = 60          # kare sayısı (yüzde adımı = 100 / STEPS)
LINEAR_SHARE = 0.75 # 0 = yüzlerde tam durur, 1 = sabit hız


def eased(x: float) -> float:
    """0..1 -> 0..1; uçlarda yavaş, ortada hızlı (sinüs) + bir miktar sabit hız."""
    sine = 0.5 - 0.5 * math.cos(math.pi * x)
    return LINEAR_SHARE * x + (1 - LINEAR_SHARE) * sine


def angle_at(t: float) -> float:
    """Tur oranı t (0..1) için derece: her yarım tur kendi içinde yumuşatılır."""
    half = 0 if t < 0.5 else 1
    return 180 * half + 180 * eased((t - 0.5 * half) * 2)


def pct(t: float) -> str:
    return f"{t * 100:.3f}".rstrip("0").rstrip(".") + "%"


def frames(fn) -> str:
    lines = []
    for i in range(STEPS + 1):
        t = i / STEPS
        lines.append(f"  {pct(t)} {{ {fn(angle_at(t))} }}")
    return "\n".join(lines)


def facing(angle: float) -> float:
    """Ön yüzün bize dönüklüğü: 1 tam karşı, 0 tam yan, eksi = arkası dönük."""
    return math.cos(math.radians(angle))


def light(angle: float) -> str:
    c = max(facing(angle), 0.0)
    shade = c ** 0.7
    bright = 0.72 + 0.3 * shade           # koyu stüdyo: yana dönünce yumuşakça kararır
    sat = 1.05 - 0.05 * shade             # yan ışıkta altın biraz daha sıcak
    return f"filter: brightness({bright:.3f}) saturate({sat:.3f}) contrast(1.03);"


def sheen(angle: float) -> str:
    c = facing(angle)
    if c <= 0:
        return "background-position: 130% 0, 0 0, 0 0; opacity: 0;"
    a = ((angle + 180) % 360) - 180          # -90..90 arası
    pos = 50 - a / 90 * 75
    return f"background-position: {pos:.1f}% 0, 0 0, 0 0; opacity: {min(1.0, c * 1.4):.3f};"



def main() -> None:
    css = f"""/* OTOMATİK ÜRETİLDİ: scripts/coin_keyframes.py — elle düzenlemeyin. */
@keyframes coin-spin {{
{frames(lambda a: f"transform: rotateY({a:.2f}deg);")}
}}
@keyframes coin-light {{
{frames(light)}
}}
@keyframes coin-sheen {{
{frames(sheen)}
}}
"""
    OUT.write_text(css, encoding="utf-8")
    print(f"{OUT} yazıldı ({len(css.splitlines())} satır)")


if __name__ == "__main__":
    main()
