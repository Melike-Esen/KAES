"""Canlı veri kontrolü: sunucu bağlı mı, fiyatlar akıyor mu, oranlar mantıklı mı?

Çalıştırma (sunucu açıkken):  .venv\\Scripts\\python scripts\\veri_kontrol.py
Şifre .env dosyasındaki ADMIN_PASSWORD'dan okunur.
"""

from __future__ import annotations

import base64
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = f"http://127.0.0.1:{os.getenv('PORT', '8000')}"
WATCH_SECONDS = 20

# (açıklama, pay kodu, payda kodu, beklenen alt sınır, üst sınır) — satış fiyatları oranı
RATIO_CHECKS = (
    ("Yarım ≈ 2 × Çeyrek", "YARIM_YENI", "CEYREK_YENI", 1.95, 2.05),
    ("Tek ≈ 2 × Yarım", "TEK_YENI", "YARIM_YENI", 1.95, 2.05),
    ("Gremse (2.5) ≈ 2.5 × Ata", "GREMESE_YENI", "ATA_YENI", 2.35, 2.6),
    ("Ata beşli ≈ 5 × Ata", "ATA5_YENI", "ATA_YENI", 4.8, 5.15),
    ("22 ayar ≈ 0.916 × Has", "AYAR22", "ALTIN", 0.9, 0.96),
    ("Külçe (24 ayar) ≈ Has", "KULCEALTIN", "ALTIN", 0.99, 1.02),
    ("Çeyrek ≈ 1.6 × Has gram", "CEYREK_YENI", "ALTIN", 1.55, 1.75),
)


def read_password() -> str:
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if line.startswith("ADMIN_PASSWORD="):
            return line.split("=", 1)[1].strip()
    raise SystemExit(".env içinde ADMIN_PASSWORD yok")


def get(path: str, password: str | None = None) -> dict:
    req = urllib.request.Request(BASE + path)
    if password:
        token = base64.b64encode(f"admin:{password}".encode()).decode()
        req.add_header("Authorization", "Basic " + token)
    with urllib.request.urlopen(req, timeout=10) as res:
        return json.load(res)["data"]


def main() -> int:
    problems: list[str] = []
    try:
        health = get("/api/health")
    except OSError as exc:
        print(f"[HATA] Sunucuya ulaşılamadı ({BASE}): {exc}")
        return 1

    print(f"Bağlantı: {'CANLI' if health['online'] else 'YOK'} | kod sayısı: {health['codes']} | "
          f"son mesaj: {health.get('data_age_seconds')} sn önce | MOCK: {health['mock']}")
    if not health["online"]:
        problems.append(f"Canlı veri yok: {health.get('last_error')}")
    if health["mock"]:
        problems.append("MOCK (sahte veri) açık")

    password = read_password()
    first = {c["code"]: c for c in get("/api/admin/codes", password)}
    print(f"{WATCH_SECONDS} sn fiyat akışı izleniyor...")
    time.sleep(WATCH_SECONDS)
    second = {c["code"]: c for c in get("/api/admin/codes", password)}
    moved = sorted(code for code in second if first.get(code, {}).get("satis") != second[code]["satis"])
    print(f"Değişen kod sayısı: {len(moved)} ({', '.join(moved[:8])}{'...' if len(moved) > 8 else ''})")
    if not moved:
        problems.append(f"{WATCH_SECONDS} sn içinde hiçbir fiyat değişmedi (piyasa kapalı olabilir)")

    print("\nOran kontrolleri (satış):")
    for title, a, b, lo, hi in RATIO_CHECKS:
        if a not in second or b not in second or not second[b]["satis"]:
            problems.append(f"{title}: kod eksik ({a}/{b})")
            continue
        ratio = second[a]["satis"] / second[b]["satis"]
        ok = lo <= ratio <= hi
        print(f"  [{'OK' if ok else '!!'}] {title}: {ratio:.3f} (beklenen {lo}-{hi})")
        if not ok:
            problems.append(f"{title} oranı beklenmedik: {ratio:.3f}")
        alis = second[a]["alis"]
        if alis and alis > second[a]["satis"]:
            problems.append(f"{a}: alış satıştan yüksek")

    print("\nEkrandaki fiyatlar:")
    display = get("/api/display")
    for row in display["rows"]:
        price = row["price"]
        print(f"  {row['label']:<16} {'—' if price is None else f'{price:,.0f}'.replace(',', '.'):>10}")
        if price is None:
            problems.append(f"{row['label']}: ekranda fiyat yok")

    print()
    if problems:
        print("SORUNLAR:")
        for p in problems:
            print("  - " + p)
        return 1
    print("SONUÇ: Her şey yolunda.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
