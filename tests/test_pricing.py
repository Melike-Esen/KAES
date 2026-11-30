import pytest

from backend.app.pricing import (
    build_display_rows,
    build_preview_rows,
    compute_price,
    parse_number,
    round_to_step,
)
from backend.app.schemas import Product, Quote


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (10187, 10187.0),
        (10187.5, 10187.5),
        ("10187", 10187.0),
        ("10187.50", 10187.5),
        ("10.187,50", 10187.5),
        ("10,187.50", 10187.5),
        ("1.234.567", 1234567.0),
        ("1,234,567", 1234567.0),
        ("10187,5", 10187.5),
        (" 10 187 ", 10187.0),
        ("40.9125", 40.9125),
        ("-12,5", -12.5),
    ],
)
def test_parse_number_valid(value, expected):
    assert parse_number(value) == pytest.approx(expected)


@pytest.mark.parametrize("value", [None, "", "-", "abc", "12a", True, [], {}, "1.2.3,4,5x"])
def test_parse_number_invalid(value):
    assert parse_number(value) is None


@pytest.mark.parametrize(
    ("value", "step", "expected"),
    [
        (10187, 50, 10200),  # örnekteki durum
        (10174, 50, 10150),
        (10175, 50, 10200),  # tam yarı -> yukarı
        (5832.4, 5, 5830),
        (5832.5, 5, 5835),
        (6265.49, 1, 6265),
        (6265.5, 0, 6266),  # 0 = tam sayıya
        (101.26, 0.5, 101.5),
        (209855, 1, 209855),
    ],
)
def test_round_to_step(value, step, expected):
    assert round_to_step(value, step) == pytest.approx(expected)


QUOTES = {
    "CEYREK_YENI": Quote(code="CEYREK_YENI", alis=9950, satis=10000),
    "AYAR22": Quote(code="AYAR22", alis=5600, satis=None),
}


def make(**kw) -> Product:
    return Product(label="ÇEYREK", source_code="CEYREK_YENI", **kw)


def test_compute_price_multiplier_add_round():
    # 10000 * 1.02 + -13 = 10187 -> 50'ye yuvarla = 10200
    assert compute_price(make(multiplier=1.02, add=-13, round_to=50), QUOTES) == 10200


def test_compute_price_uses_alis_field():
    assert compute_price(make(field="alis", round_to=1), QUOTES) == 9950


def test_compute_price_avoids_float_error():
    # float ile 10000*1.015 = 10149.999... olur; Decimal ile 10150 kalmalı
    assert compute_price(make(multiplier=1.015, round_to=1), QUOTES) == 10150


def test_manual_price_overrides_automatic():
    assert compute_price(make(multiplier=2, manual_price=12345), QUOTES) == 12345


def test_manual_price_works_without_source():
    product = Product(label="X", source_code="YOK", manual_price=500)
    assert compute_price(product, {}) == 500


def test_missing_code_or_field_returns_none():
    assert compute_price(Product(label="X", source_code="YOK"), QUOTES) is None
    assert compute_price(Product(label="X", source_code="AYAR22", field="satis"), QUOTES) is None


def test_display_rows_skip_invisible_and_keep_order():
    products = [
        make(round_to=1),
        Product(label="GİZLİ", source_code="CEYREK_YENI", visible=False),
        Product(label="ELLE", manual_price=777),
    ]
    rows = build_display_rows(products, QUOTES)
    assert [r.label for r in rows] == ["ÇEYREK", "ELLE"]
    assert rows[0].price == 10000 and rows[0].manual is False
    assert rows[1].manual is True


def test_preview_rows_include_raw_and_invisible():
    products = [Product(label="GİZLİ", source_code="CEYREK_YENI", visible=False, multiplier=1.1)]
    [row] = build_preview_rows(products, QUOTES)
    assert row.raw == 10000 and row.price == 11000 and row.visible is False


def test_product_validation():
    with pytest.raises(ValueError):
        Product(label="   ")
    with pytest.raises(ValueError):
        Product(label="A", multiplier=0)
    with pytest.raises(ValueError):
        Product(label="A", field="orta")
    p = Product(label=" a ", source_code=" ceyrek_yeni ", manual_price="")
    assert p.label == "a" and p.source_code == "CEYREK_YENI" and p.manual_price is None


def test_resolve_icon_uses_choice_then_label_then_default():
    from backend.app.pricing import resolve_icon
    from backend.app.schemas import Product

    assert resolve_icon(Product(label="ÇEYREK", icon="bar.png")) == "bar.png"
    assert resolve_icon(Product(label="çeyrek")) == "ceyrek.png"  # büyük/küçük harf fark etmez
    assert resolve_icon(Product(label="Cumhuriyet Ata")) == "cumhuriyet-ata.png"
    assert resolve_icon(Product(label="PIRLANTA YÜZÜK")) == "coin.png"


# ---------- Milyem: fiyat = gram has × milyem ----------

MILYEM_QUOTES = {
    "ALTIN": Quote(code="ALTIN", alis=5900.0, satis=6000.0),
    "CEYREK_YENI": Quote(code="CEYREK_YENI", alis=7800.0, satis=7920.0),  # kaynak: 6000 × 1.32
}


def test_milyem_uses_has_price_instead_of_source():
    p = Product(label="Ç", source_code="CEYREK_YENI", milyem=1.64, round_to=5)
    assert compute_price(p, MILYEM_QUOTES) == 9840          # 6000 × 1.64


def test_milyem_follows_buy_sell_field():
    p = Product(label="Ç", source_code="CEYREK_YENI", field="alis", milyem=1.64, round_to=1)
    assert compute_price(p, MILYEM_QUOTES) == 9676          # 5900 × 1.64


def test_milyem_then_profit_add_and_rounding():
    p = Product(label="Ç", milyem=1.64, multiplier=1.02, add=7, round_to=10)
    assert compute_price(p, MILYEM_QUOTES) == 10040          # 9840 × 1.02 + 7 = 10043.8 → 10040


def test_milyem_uses_configured_has_code():
    quotes = {**MILYEM_QUOTES, "KULCEALTIN": Quote(code="KULCEALTIN", satis=6100.0)}
    p = Product(label="Ç", milyem=2, round_to=1)
    assert compute_price(p, quotes, "KULCEALTIN") == 12200


def test_milyem_without_has_price_is_missing():
    p = Product(label="Ç", source_code="CEYREK_YENI", milyem=1.64)
    assert compute_price(p, {"CEYREK_YENI": MILYEM_QUOTES["CEYREK_YENI"]}) is None


def test_empty_milyem_keeps_source_price():
    p = Product(label="Ç", source_code="CEYREK_YENI", milyem="", round_to=1)
    assert p.milyem is None
    assert compute_price(p, MILYEM_QUOTES) == 7920


def test_manual_price_wins_over_milyem():
    p = Product(label="Ç", milyem=1.64, manual_price=12345)
    assert compute_price(p, MILYEM_QUOTES) == 12345


@pytest.mark.parametrize("bad", [0, -1, 101])
def test_invalid_milyem_rejected(bad):
    with pytest.raises(ValueError):
        Product(label="Ç", milyem=bad)


def test_preview_and_display_rows_use_milyem():
    p = Product(label="Ç", source_code="CEYREK_YENI", milyem=1.64, round_to=5)
    [preview] = build_preview_rows([p], MILYEM_QUOTES)
    assert preview.raw == 9840 and preview.price == 9840
    [row] = build_display_rows([p], MILYEM_QUOTES)
    assert row.price == 9840
