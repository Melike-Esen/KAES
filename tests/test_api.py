"""API ve WebSocket entegrasyon testleri (MOCK modunda, geçici config klasörüyle)."""

import json
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.main import create_app

ROOT = Path(__file__).resolve().parents[1]
AUTH = ("admin", "test-sifre")


def copy_products_in_default_order(dest: Path) -> None:
    """Dükkanın seçtiği sıradan bağımsız olsun diye ürünleri varsayılan ad sırasına dizer."""
    from backend.app.schemas import DEFAULT_LABELS

    data = json.loads((ROOT / "config" / "products.json").read_text(encoding="utf-8"))
    order = {label: i for i, label in enumerate(DEFAULT_LABELS)}
    ordered = sorted(data["products"], key=lambda p: order.get(p["label"], len(order)))
    dest.write_text(json.dumps({**data, "products": ordered}, ensure_ascii=False), encoding="utf-8")


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ADMIN_PASSWORD", AUTH[1])
    monkeypatch.setenv("MOCK", "1")
    copy_products_in_default_order(tmp_path / "products.json")
    shutil.copy(ROOT / "config" / "settings.json", tmp_path / "settings.json")
    app = create_app(config_dir=tmp_path, start_loop=False)
    with TestClient(app) as c:
        c.portal.call(app.state.service.refresh_once)  # bir tur mock veri çek
        c.config_dir = tmp_path
        yield c


def test_display_page_and_assets(client):
    assert client.get("/").status_code == 200
    assert client.get("/display/display.js").status_code == 200
    assert client.get("/display/display.css").status_code == 200


def test_display_page_is_version_stamped(client):
    from backend.app.main import VERSION

    page = client.get("/").text
    assert f'/display/display.css?v={VERSION}"' in page
    assert f'/display/display.js?v={VERSION}"' in page
    assert f'<meta name="app-version" content="{VERSION}">' in page
    assert client.get(f"/display/display.css?v={VERSION}").status_code == 200


def test_versioned_display_html_escapes_and_skips_external():
    from backend.app.main import versioned_display_html

    page = '<head><link href="/display/a.css"><script src="https://x/y.js"></script></head>'
    out = versioned_display_html(page, '1"2')
    assert 'href="/display/a.css?v=1&quot;2"' in out and 'src="https://x/y.js"' in out
    assert 'content="1&quot;2"' in out


def test_display_payload(client):
    body = client.get("/api/display").json()
    assert body["success"] is True
    data = body["data"]
    assert data["online"] is True and data["mock"] is True
    assert [r["label"] for r in data["rows"]][:2] == ["ÇEYREK", "YARIM"]
    assert all(r["price"] for r in data["rows"])


def test_admin_requires_password(client):
    assert client.get("/admin").status_code == 401
    assert client.get("/admin", auth=("x", "yanlis")).status_code == 401
    assert client.get("/admin", auth=AUTH).status_code == 200
    assert client.get("/api/admin/products").status_code == 401


def test_admin_without_configured_password(client, monkeypatch):
    monkeypatch.setenv("ADMIN_PASSWORD", "")
    assert client.get("/api/admin/products", auth=AUTH).status_code == 503


def test_codes_list_has_raw_prices(client):
    codes = client.get("/api/admin/codes", auth=AUTH).json()["data"]
    by_code = {c["code"]: c for c in codes}
    assert "CEYREK_YENI" in by_code and by_code["CEYREK_YENI"]["satis"] > 0


def test_save_products_writes_file_and_pushes_to_websocket(client):
    products = client.get("/api/admin/products", auth=AUTH).json()["data"]["products"]
    new_products = [{**products[1], "manual_price": 99999}, products[0]]

    with client.websocket_connect("/ws") as ws:
        first = ws.receive_json()
        assert first["type"] == "prices"
        res = client.put("/api/admin/products", json={"products": new_products}, auth=AUTH)
        assert res.status_code == 200
        pushed = ws.receive_json()

    assert [r["label"] for r in pushed["rows"]] == ["YARIM", "ÇEYREK"]
    assert pushed["rows"][0]["price"] == 99999
    saved = json.loads((client.config_dir / "products.json").read_text(encoding="utf-8"))
    assert [p["label"] for p in saved["products"]] == ["YARIM", "ÇEYREK"]


def test_save_rejects_invalid_product(client):
    bad = {"products": [{"label": "", "multiplier": -1}]}
    res = client.put("/api/admin/products", json=bad, auth=AUTH)
    assert res.status_code == 422
    saved = json.loads((client.config_dir / "products.json").read_text(encoding="utf-8"))
    assert len(saved["products"]) == 10  # dosya bozulmadı


def test_preview(client):
    body = {"products": [{"label": "T", "source_code": "CEYREK_YENI", "multiplier": 1.0, "round_to": 1000}]}
    [row] = client.post("/api/admin/preview", json=body, auth=AUTH).json()["data"]
    assert row["raw"] > 0 and row["price"] % 1000 == 0


def test_fetch_failure_keeps_last_prices(client, monkeypatch):
    service = client.app.state.service
    before = service.display_payload()["rows"]
    monkeypatch.setenv("MOCK", "0")  # canlı moda geç; ama hiçbir kaynağa ulaşılamasın
    settings_path = client.config_dir / "settings.json"
    settings_path.write_text(json.dumps({"socket": {"enabled": False},
                                         "endpoints": [{"url": "http://127.0.0.1:9/yok"}],
                                         "request_timeout": 1}), encoding="utf-8")
    client.portal.call(service.refresh_once)
    after = service.display_payload()
    assert after["online"] is False
    assert after["rows"] == before


def test_restart_without_internet_shows_cached_prices(tmp_path, monkeypatch):
    from datetime import datetime

    from backend.app.config_store import ConfigStore
    from backend.app.schemas import Quote

    monkeypatch.setenv("ADMIN_PASSWORD", AUTH[1])
    monkeypatch.setenv("MOCK", "0")
    copy_products_in_default_order(tmp_path / "products.json")
    ConfigStore(tmp_path).save_last_quotes(
        {"CEYREK_YENI": Quote(code="CEYREK_YENI", alis=9900, satis=10003)}, datetime(2026, 1, 2, 3, 4, 5)
    )
    app = create_app(config_dir=tmp_path, start_loop=False)
    with TestClient(app) as c:
        data = c.get("/api/display").json()["data"]
    assert data["online"] is False
    assert data["rows"][0]["price"] == 10005  # round_to=5
    assert data["last_update"] == "2026-01-02T03:04:05+03:00"  # İstanbul saati


def test_admin_lists_suggested_labels(client):
    data = client.get("/api/admin/products", auth=AUTH).json()["data"]
    assert data["suggested_labels"][0] == "ÇEYREK" and len(data["suggested_labels"]) == 10
    assert data["max_products"] == 16


def test_save_accepts_new_product_with_icon(client):
    current = client.get("/api/admin/products", auth=AUTH).json()["data"]["products"]
    new = {"label": "Bilezik 22 Ayar", "source_code": "AYAR22", "multiplier": 1.05, "icon": "gram-22.png"}
    res = client.put("/api/admin/products", json={"products": current + [new]}, auth=AUTH)
    assert res.status_code == 200
    rows = client.get("/api/display").json()["data"]["rows"]
    assert rows[-1]["label"] == "Bilezik 22 Ayar" and rows[-1]["icon"] == "gram-22.png"


@pytest.mark.parametrize("labels", [["ÇEYREK", "ÇEYREK"], ["Çeyrek", "ÇEYREK"], ["CUMHURİYET ATA", "cumhuriyet ata"]])
def test_save_rejects_duplicate_labels_ignoring_case(client, labels):
    body = {"products": [{"label": label, "source_code": "CEYREK_YENI"} for label in labels]}
    res = client.put("/api/admin/products", json=body, auth=AUTH)
    assert res.status_code == 422
    assert "iki kez" in res.json()["detail"]
    saved = json.loads((client.config_dir / "products.json").read_text(encoding="utf-8"))
    assert len(saved["products"]) == 10


def test_save_rejects_more_than_max_products(client):
    body = {"products": [{"label": f"ÜRÜN {i}", "source_code": "ALTIN"} for i in range(17)]}
    assert client.put("/api/admin/products", json=body, auth=AUTH).status_code == 422


@pytest.mark.parametrize("icon", ["../.env", "x.jpg", "Buyuk.png"])
def test_save_rejects_bad_icon_name(client, icon):
    body = {"products": [{"label": "A", "source_code": "ALTIN", "icon": icon}]}
    assert client.put("/api/admin/products", json=body, auth=AUTH).status_code == 422


def test_admin_icons_list(client):
    icons = client.get("/api/admin/icons", auth=AUTH).json()["data"]
    assert "ceyrek.png" in icons and all(name.endswith(".png") for name in icons)
    assert client.get("/api/admin/icons").status_code == 401


def test_kiosk_close_only_from_local(client, monkeypatch):
    import backend.app.main as main_mod
    calls = []
    monkeypatch.setattr(main_mod, "close_kiosk", lambda: calls.append(1) or True)
    assert client.post("/api/kiosk/close").status_code == 403  # TestClient host = "testclient"
    assert calls == []
    monkeypatch.setattr(main_mod, "is_local", lambda host: True)
    res = client.post("/api/kiosk/close")
    assert res.status_code == 200 and res.json()["data"]["closing"] is True
    assert calls == [1]


def test_has_altin_row_shown(client):
    rows = client.get("/api/display").json()["data"]["rows"]
    assert "HAS ALTIN" in [r["label"] for r in rows]


def test_screen_files_are_not_served_stale(client):
    for path in ("/", "/display/display.css", "/display/display.js"):
        assert client.get(path).headers["cache-control"] == "no-cache"


def test_photo_assets_exist(client):
    for name in ("gremse.png", "ceyrek.png", "yarim.png", "tek-ata.png", "cumhuriyet-ata.png",
                 "sari-lira.png", "ata-2-5.png", "bes-bir-yerde.png", "gram-24.png", "gram-22.png", "gremse-arka.png", "bar.png"):
        assert client.get(f"/assets/photos/{name}").status_code == 200


def test_coin_animation_css_served(client):
    res = client.get("/display/coin-anim.css")
    assert res.status_code == 200 and "@keyframes coin-spin" in res.text


def test_health_reports_data_age_and_error(client):
    data = client.get("/api/health").json()["data"]
    assert data["data_age_seconds"] is None  # MOCK modunda canlı yayın yaşı yok
    assert "last_error" in data


def test_file_log_is_written(tmp_path):
    import logging

    from backend.app.main import enable_file_log

    enable_file_log(tmp_path)
    logging.getLogger("kuyumcu").warning("deneme kaydı")
    for h in logging.getLogger().handlers:
        h.flush()
    assert "deneme kaydı" in (tmp_path / "sunucu.log").read_text(encoding="utf-8")
    root = logging.getLogger()
    for h in [h for h in root.handlers if getattr(h, "baseFilename", "").startswith(str(tmp_path))]:
        root.removeHandler(h)
        h.close()
    for h in [h for h in logging.getLogger("uvicorn.error").handlers if getattr(h, "baseFilename", "").startswith(str(tmp_path))]:
        logging.getLogger("uvicorn.error").removeHandler(h)
        h.close()


@pytest.mark.parametrize("pw", ["", "buraya-guclu-bir-sifre-yazin"])
def test_admin_locked_until_real_password_set(client, monkeypatch, pw):
    monkeypatch.setenv("ADMIN_PASSWORD", pw)
    res = client.get("/api/admin/products", auth=("admin", pw))
    assert res.status_code == 503
    assert "Şifre değiştir" in res.json()["detail"]


def test_admin_settings_endpoints(client):
    assert client.get("/api/admin/settings").status_code == 401
    data = client.get("/api/admin/settings", auth=AUTH).json()["data"]
    assert data["weekday_names"][0] == "Pazartesi" and len(data["settings"]["working_hours"]) == 7
    assert data["settings"]["fetch_interval_minutes"] == 5 and data["settings"]["threshold_tl"] == 0

    settings = data["settings"]
    bad = {**settings, "working_hours": [{"open": True, "start": "9:5", "end": "19:30"}] * 7}
    assert client.put("/api/admin/settings", json=bad, auth=AUTH).status_code == 422

    good = {**settings, "threshold_tl": 10, "closed_display": "logo",
            "special_days": [{"start": "2027-03-30", "end": "2027-04-01", "note": "Ramazan Bayramı", "closed": True}]}
    res = client.put("/api/admin/settings", json=good, auth=AUTH)
    assert res.status_code == 200 and res.json()["data"]["threshold_tl"] == 10
    saved = json.loads((client.config_dir / "settings.json").read_text(encoding="utf-8"))
    assert saved["special_days"][0]["note"] == "Ramazan Bayramı" and "socket" in saved


def test_admin_status_and_fetch_now(client):
    info = client.get("/api/admin/status", auth=AUTH).json()["data"]
    assert {"is_open", "live_has", "reference_has", "difference", "next_fetch"} <= set(info)
    res = client.post("/api/admin/fetch-now", auth=AUTH)
    assert res.status_code == 200 and res.json()["data"]["online"] is True
    assert client.post("/api/admin/fetch-now").status_code == 401


def test_milyem_saved_and_previewed(client):
    body = {"products": [{"label": "MİLYEMLİ", "source_code": "CEYREK_YENI", "milyem": 1.64, "round_to": 1}]}
    [row] = client.post("/api/admin/preview", json=body, auth=AUTH).json()["data"]
    has = client.app.state.service.state.shown_quotes["ALTIN"].satis
    assert row["raw"] == pytest.approx(has * 1.64)
    assert client.put("/api/admin/products", json=body, auth=AUTH).status_code == 200
    saved = client.get("/api/admin/products", auth=AUTH).json()["data"]["products"]
    assert saved[0]["milyem"] == 1.64
    bad = {"products": [{"label": "X", "milyem": 0}]}
    assert client.put("/api/admin/products", json=bad, auth=AUTH).status_code == 422
