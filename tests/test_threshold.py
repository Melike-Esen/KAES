"""Değişim eşiği: küçük değişim, birikerek eşiği geçme, eşik kapalı."""

from backend.app.schemas import Quote
from backend.app.threshold import has_price, should_update


def test_small_change_does_not_update():
    assert not should_update(reference=6000, live=6004.9, threshold=5)
    assert not should_update(reference=6000, live=5995.1, threshold=5)   # düşüşte de


def test_accumulated_change_crosses_threshold():
    reference = 6000.0
    shown = []
    for live in (6002, 6004, 6006, 6007, 6009):   # her adım küçük ama ekrandaki referansa göre birikir
        if should_update(reference, live, threshold=5):
            reference = live
            shown.append(live)
    assert shown == [6006]  # 6006'da eşik (5 ₺) geçildi; sonra referans 6006, 6009'da fark 3 → güncelleme yok
    assert should_update(6006, 6011, 5)  # eşiğe eşit fark → güncellenir


def test_threshold_off_always_updates():
    assert should_update(reference=6000, live=6000.01, threshold=0)
    assert should_update(reference=6000, live=6000, threshold=0)


def test_missing_reference_or_has_price_updates():
    assert should_update(reference=None, live=6000, threshold=10)
    assert should_update(reference=6000, live=None, threshold=10)


def test_has_price_reads_satis():
    assert has_price({"ALTIN": Quote(code="ALTIN", alis=6100, satis=6120)}, "ALTIN") == 6120
    assert has_price({}, "ALTIN") is None
