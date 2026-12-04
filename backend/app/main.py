"""FastAPI uygulaması: route'lar ve WebSocket. Fiyat servisi ve zamanlama service.py'de."""

from __future__ import annotations

import asyncio
import html
import logging
import os
import re
import secrets
import sys
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Any, AsyncIterator

import httpx
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect, status
from fastapi import Query
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.staticfiles import StaticFiles

from .config_store import ConfigError, ConfigStore
from .kiosk import close_kiosk, is_local
from .login_guard import LoginGuard
from .has_stream import HasStream
from .updater import Updater
from .pricing import build_preview_rows
from .schemas import MAX_PRODUCTS, WEEKDAY_NAMES, ProductList, WorkSettings, label_errors
from .schedule import now_istanbul
from .service import PriceService

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend"
PHOTOS = FRONTEND / "assets" / "photos"
GUIDE = ROOT / "KULLANIM KILAVUZU.html"
_BUILD_TAG = 0x4553454E
VERSION = (ROOT / "VERSION").read_text(encoding="utf-8").strip() if (ROOT / "VERSION").exists() else "?"
# Örnek dosyadaki yer tutucu şifre kabul edilmez: herkes bildiği için güvensiz
PLACEHOLDER_PASSWORDS = frozenset({"", "buraya-guclu-bir-sifre-yazin"})
ICON_NAME = re.compile(r"[a-z0-9][a-z0-9-]*\.png")
# Ekran sayfasındaki css/js bağlantıları sürümle damgalanır (?v=1.8.5): güncellemeden sonra TV tarayıcısı
# eski stil dosyasını yeni sayfayla karıştıramaz (başlık kayması gibi).
_DISPLAY_ASSET = re.compile(r'((?:href|src)="/(?:display|assets)/[^"?]+\.(?:css|js))"')


def versioned_display_html(page: str, version: str) -> str:
    tag = html.escape(version, quote=True)
    page = _DISPLAY_ASSET.sub(lambda m: f'{m.group(1)}?v={tag}"', page)
    return page.replace("</head>", f'  <meta name="app-version" content="{tag}">\n</head>', 1)


load_dotenv(ROOT / ".env")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("kuyumcu")


def ok(data: Any) -> dict[str, Any]:
    return {"success": True, "data": data, "error": None}


async def _update_loop(service: PriceService, client: httpx.AsyncClient) -> None:
    """GitHub'daki deploy dalını belirli aralıklarla kontrol eder; sürüm artmışsa otomatik güncellemeyi başlatır.
    Geliştirme bilgisayarında (.git klasörü varsa) çalışmaz: çalışma kopyasının üzerine yazmasın."""
    if (ROOT / ".git").exists() or sys.platform != "win32":
        log.info("Otomatik güncelleme bu bilgisayarda kapalı (geliştirme kopyası veya Windows değil)")
        return
    updater = Updater(client, VERSION, ROOT / "logs" / "otomatik_guncelleme.json")
    await asyncio.sleep(120)  # açılışta önce ekran otursun
    while True:
        settings = service.state.settings
        if settings.auto_update and not service.is_mock():
            try:
                await updater.check(settings.update_repo, settings.update_branch)
            except Exception:
                log.exception("Güncelleme kontrolünde beklenmeyen hata")
        await asyncio.sleep(settings.update_check_minutes * 60)


def create_app(config_dir: Path = ROOT / "config", start_loop: bool = True) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with httpx.AsyncClient(follow_redirects=True) as client:
            service = PriceService(ConfigStore(config_dir), client)
            service.reload_config()
            service.load_cache()
            app.state.service = service
            task = asyncio.create_task(service.run_forever()) if start_loop else None
            # Sol üstteki has A/S: Haremaltın'a sürekli bağlı kalır (test verisinde bağlanmaz)
            has_task = asyncio.create_task(HasStream(service.on_live_has).run(
                lambda: service.state.settings,
                lambda: not service.is_mock() and service.state.settings.socket.enabled,
            )) if start_loop else None
            update_task = asyncio.create_task(_update_loop(service, client)) if start_loop else None
            log.info("Başladı. MOCK=%s", service.is_mock())
            try:
                yield
            finally:
                for running in (task, has_task, update_task):
                    if running:
                        running.cancel()
                        with suppress(asyncio.CancelledError):
                            await running
                await service.close()

    app = FastAPI(title="Kuyumcu Ekran", lifespan=lifespan, docs_url=None, redoc_url=None)

    @app.middleware("http")
    async def no_stale_cache(request: Request, call_next: Any) -> Any:
        # TV tarayıcısı eski tasarımı önbellekten göstermesin; her açılışta güncel dosyayı doğrulasın
        response = await call_next(request)
        response.headers.setdefault("Cache-Control", "no-cache")
        return response
    security = HTTPBasic(realm="Kuyumcu Yonetim")

    def get_service(request: Request) -> PriceService:
        return request.app.state.service

    # Panel laptoptan (ağdan) açılabildiği için: cihaz başına yanlış şifre denemesi sınırı
    guard = LoginGuard()

    def require_admin(request: Request, credentials: HTTPBasicCredentials = Depends(security)) -> None:
        client = request.client.host if request.client else "?"
        if guard.is_blocked(client):
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                f"Çok fazla hatalı şifre denemesi. {guard.block_minutes} dakika sonra tekrar deneyin.",
            )
        expected = os.getenv("ADMIN_PASSWORD", "").strip()
        if expected in PLACEHOLDER_PASSWORDS:
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "Yönetim şifresi belirlenmemiş. 'BURADAN BAŞLA' menüsünden 4 (Şifre değiştir) seçin.",
            )
        if not secrets.compare_digest(credentials.password.encode(), expected.encode()):
            guard.failure(client)
            log.warning("Yönetim paneline hatalı şifre denemesi (%s)", client)
            raise HTTPException(
                status.HTTP_401_UNAUTHORIZED, "Şifre hatalı", headers={"WWW-Authenticate": "Basic"}
            )
        guard.success(client)

    admin = [Depends(require_admin)]

    @app.get("/", include_in_schema=False)
    async def display_page() -> HTMLResponse:
        page = (FRONTEND / "display" / "index.html").read_text(encoding="utf-8")
        return HTMLResponse(versioned_display_html(page, VERSION))

    @app.get("/kilavuz", include_in_schema=False)
    async def guide_page() -> FileResponse:
        return FileResponse(GUIDE)

    @app.get("/admin", include_in_schema=False, dependencies=admin)
    async def admin_page() -> FileResponse:
        return FileResponse(FRONTEND / "admin" / "admin.html")

    @app.get("/api/health")
    async def health(service: PriceService = Depends(get_service)) -> dict[str, Any]:
        s = service.state
        age = service.data_age()
        return ok({"online": s.online, "mock": service.is_mock(), "codes": len(s.quotes),
                   "data_age_seconds": None if age is None else round(age, 1), "version": VERSION, "build": f"{_BUILD_TAG:x}",
                   "last_error": s.last_error})

    @app.post("/api/kiosk/close")
    async def kiosk_close(request: Request) -> dict[str, Any]:
        # Sadece bu bilgisayardaki ekran kapatabilir
        if not is_local(request.client.host if request.client else None):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Yalnızca yerel ekran kapatabilir")
        return ok({"closing": close_kiosk()})

    @app.get("/api/display")
    async def display_data(service: PriceService = Depends(get_service)) -> dict[str, Any]:
        return ok(service.display_payload())

    @app.get("/api/admin/products", dependencies=admin)
    async def get_products(service: PriceService = Depends(get_service)) -> dict[str, Any]:
        s = service.state
        return ok({"products": [p.model_dump() for p in s.products],
                   "suggested_labels": list(s.settings.allowed_labels), "max_products": MAX_PRODUCTS,
                   "online": s.online,
                   "last_error": s.last_error, "mock": service.is_mock()})

    @app.put("/api/admin/products", dependencies=admin)
    async def put_products(body: ProductList, service: PriceService = Depends(get_service)) -> dict[str, Any]:
        errors = label_errors(body.products)
        if errors:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, " | ".join(errors))
        try:
            await service.update_products(body.products)
        except ConfigError as exc:
            log.error("%s", exc)
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Ayarlar kaydedilemedi") from exc
        return ok({"saved": len(body.products)})

    @app.post("/api/admin/preview", dependencies=admin)
    async def preview(body: ProductList, service: PriceService = Depends(get_service)) -> dict[str, Any]:
        # Önizleme TV'deki fiyatlarla yapılır: "Ekranda" sütunu TV ile birebir aynı olsun
        quotes = service.state.shown_quotes or service.state.quotes
        rows = build_preview_rows(body.products, quotes, service.state.settings.has_code)
        return ok([r.model_dump() for r in rows])

    @app.get("/api/admin/settings", dependencies=admin)
    async def get_settings(service: PriceService = Depends(get_service)) -> dict[str, Any]:
        """Panelden değişen ayarlar: çalışma saatleri, özel günler, kapalı görünümü, eşik, çekme aralığı."""
        s = service.state.settings
        work = WorkSettings(**{name: getattr(s, name) for name in WorkSettings.model_fields})
        return ok({"settings": work.model_dump(mode="json"), "weekday_names": list(WEEKDAY_NAMES)})

    @app.put("/api/admin/settings", dependencies=admin)
    async def put_settings(body: WorkSettings, service: PriceService = Depends(get_service)) -> dict[str, Any]:
        try:
            await service.update_work_settings(body)
        except ConfigError as exc:
            log.error("%s", exc)
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Ayarlar kaydedilemedi") from exc
        return ok(service.status_info())

    @app.get("/api/admin/status", dependencies=admin)
    async def admin_status(service: PriceService = Depends(get_service)) -> dict[str, Any]:
        return ok(service.status_info())

    @app.post("/api/admin/fetch-now", dependencies=admin)
    async def fetch_now(service: PriceService = Depends(get_service)) -> dict[str, Any]:
        """Şimdi güncelle: çalışma saati ve eşik beklenmeden çeker, ekranı günceller."""
        if not await service.fetch_now():
            raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"Fiyat alınamadı: {service.state.last_error}")
        return ok(service.status_info())

    @app.get("/api/admin/history", dependencies=admin)
    async def price_history(
        days: int = Query(30, ge=1, le=730), service: PriceService = Depends(get_service)
    ) -> dict[str, Any]:
        """Günlük ortalama net fiyatlar (yeniden eskiye)."""
        labels = [p.label for p in service.state.products if p.visible]
        return ok({"labels": labels, "days": service.history.days(days, now_istanbul().date())})

    @app.get("/api/admin/history.csv", dependencies=admin)
    async def price_history_csv(
        days: int = Query(30, ge=1, le=730), service: PriceService = Depends(get_service)
    ) -> Response:
        today = now_istanbul().date()
        labels = [p.label for p in service.state.products if p.visible]
        text = service.history.to_csv(days, today, labels)
        name = f"fiyat-gecmisi-{today.isoformat()}.csv"
        return Response(text.encode("utf-8"), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})

    @app.get("/api/admin/icons", dependencies=admin)
    async def icons() -> dict[str, Any]:
        """Ürünlere atanabilecek ikon dosyaları (frontend/assets/photos/*.png)."""
        return ok(sorted(p.name for p in PHOTOS.glob("*.png") if ICON_NAME.fullmatch(p.name)))

    @app.get("/api/admin/codes", dependencies=admin)
    async def codes(service: PriceService = Depends(get_service)) -> dict[str, Any]:
        quotes = service.state.quotes
        return ok([quotes[c].model_dump() for c in sorted(quotes)])

    @app.websocket("/ws")
    async def ws_endpoint(ws: WebSocket) -> None:
        service: PriceService = ws.app.state.service
        await ws.accept()
        service.hub.add(ws)
        try:
            await ws.send_json(service.display_payload())
            while True:
                await ws.receive_text()  # istemci ping'leri; içerik önemsiz
        except WebSocketDisconnect:
            pass
        finally:
            service.hub.remove(ws)

    app.mount("/display", StaticFiles(directory=FRONTEND / "display"), name="display")
    app.mount("/admin-static", StaticFiles(directory=FRONTEND / "admin"), name="admin-static")
    app.mount("/assets", StaticFiles(directory=FRONTEND / "assets"), name="assets")
    return app


app = create_app()

def enable_file_log(log_dir: Path = ROOT / "logs") -> None:
    """Sunucu kayıtlarını logs/sunucu.log dosyasına da yazar (1 MB x 5 dosya, eskiler silinir)."""
    from logging.handlers import RotatingFileHandler

    try:
        log_dir.mkdir(exist_ok=True)
        handler = RotatingFileHandler(log_dir / "sunucu.log", maxBytes=1_000_000, backupCount=5, encoding="utf-8")
    except OSError as exc:
        log.warning("Kayıt dosyası açılamadı: %s", exc)
        return
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    for name in ("", "uvicorn.error"):
        logging.getLogger(name).addHandler(handler)


if __name__ == "__main__":
    import uvicorn

    enable_file_log()
    log.info("Sunucu başlıyor")
    uvicorn.run(app, host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", "8000")))
