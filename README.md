# KAES · Kuyumcu Canlı Fiyat Ekranı

Kuyumcu vitrini için **dikey TV'de (1080×1920) canlı altın fiyatı ekranı** ve tarayıcıdan çalışan **yönetim paneli**.
Fiyatlar Haremaltın'ın canlı yayınından otomatik çekilir, dükkânın kâr / milyem / yuvarlama ayarları uygulanır ve ekran sayfa yenilenmeden güncellenir.

Kamil Esen Kuyumculuk için geliştirildi · Windows · Python 3.11+ · FastAPI

<p align="center">
  <img src="docs/kilavuz/tv_numarali.jpg" alt="TV ekranı" height="520">
</p>

## Özellikler

| | |
|---|---|
| **Canlı fiyat** | Haremaltın Socket.IO yayını; 3/5/10 dk veya özel aralıkla çekim, hatada 3 kez tekrar deneme |
| **Fiyat hesabı** | Ürün başına kâr %, sabit ekleme, yuvarlama, elle fiyat ve **milyem** (gram has × milyem) |
| **Değişim eşiği** | TV, gram has fiyatı belirlenen ₺ kadar değişince güncellenir (isteğe bağlı) |
| **Çalışma saatleri** | Haftalık saatler, bayram / yılbaşı gibi özel günler (İstanbul saati); kapalıyken 3 görünüm seçeneği |
| **Fiyat geçmişi** | Her ürünün günlük ortalama, en düşük / en yüksek, açılış / kapanış net fiyatı; Excel'e (CSV) aktarma, 2 yıl saklama |
| **Dayanıklılık** | Bağlantı koparsa son fiyatlar ekranda kalır ve uyarı çıkar; sunucu çökerse bekçi 5 sn'de yeniden başlatır |
| **Ürün yönetimi** | En fazla 16 ürün, serbest ad, ikon seçimi, sıralama; değişiklik kaydedilince TV anında güncellenir |
| **Kolay kurulum** | Yazılım bilmeyen kullanıcı için menü (`BURADAN BAŞLA.bat`), masaüstü kısayolları, tek tıkla güncelleme |
| **Kılavuz** | Resimli, ayrıntılı kullanım kılavuzu (HTML + PDF), panelden de açılır |

<p align="center">
  <img src="docs/kilavuz/panel_urunler.jpg" alt="Yönetim paneli – ürünler ve kâr ayarları" width="900">
</p>

---

## Kullanıcılar için hızlı başlangıç

1. Paketi (`KuyumcuEkran.zip`) bir klasöre çıkarın — Masaüstü/OneDrive yerine örneğin `C:\KuyumcuEkran`.
2. **`BURADAN BAŞLA.bat`** → **1** (ilk kurulum, internet gerekir, 2–5 dk). Python yoksa kendisi kurar; yönetim şifresini sorar.
3. TV'ye bağlı bilgisayarda menüden **6**: açılışta otomatik başlatma, uyku ve ekran koruyucu kapatma.
4. Masaüstündeki kısayollar:
   - **Kuyumcu Ekran** – TV ekranını tam ekran açar (çıkmak için **ESC**)
   - **Fiyat Yönetimi** – kâr, milyem, ürünler, saatler, fiyat geçmişi
   - **Kuyumcu Menü** – şifre, kontrol, kapatma ve diğer işlemler
   - **Kuyumcu Güncelle** – gönderilen güncelleme dosyasını kurar

Ayrıntılar: **`KULLANIM KILAVUZU.html`** / **`.pdf`**.

## Fiyat nasıl hesaplanır?

```
Ham      = milyem boşsa  → Haremaltın'ın o ürün için fiyatı (satış veya alış)
           milyem doluysa → gram has fiyatı × milyem
Ekranda  = yuvarla( Ham × (1 + Kâr% / 100) + Sabit ekle )
Elle fiyat doluysa her zaman o gösterilir.
```

Örnek: gram has 6.000 ₺, milyem 1,64, kâr %1, yuvarlama 5 → 6.000 × 1,64 = 9.840 → × 1,01 = 9.938,40 → **9.940 ₺**.
Milyem yalnızca yönetim panelinde görünür; TV'de sadece sonuç fiyatı çıkar.

---

## Geliştirici kurulumu

```bat
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env          &:: ADMIN_PASSWORD değerini değiştirin
.venv\Scripts\python -m backend.app.main
```

- TV ekranı: <http://127.0.0.1:8000/> · Yönetim paneli: <http://127.0.0.1:8000/admin> (kullanıcı adı önemsiz, şifre `.env` → `ADMIN_PASSWORD`)
- İnternetsiz deneme: `.env` → `MOCK=1` (sahte fiyat üretir; sahte fiyatlar geçmişe yazılmaz)
- VS Code: **F5** → "Sunucu (MOCK - sahte veri)"

### Testler

```bat
.venv\Scripts\python -m pytest
.venv\Scripts\python -m pytest --cov=backend
```

### Otomatik güncelleme

Kurulu program (1.7.1+) `update_check_minutes` dakikada bir (varsayılan 15) GitHub'daki **`deploy`** dalının
`VERSION` dosyasını okur (`api.github.com/repos/<update_repo>/contents/VERSION?ref=<update_branch>`). Kurulu sürümden
büyükse dalın zip'i (`.../zipball/<update_branch>`) `scripts/otomatik_guncelle.ps1` ile gizli olarak indirilir,
içindeki `VERSION` doğrulanır ve `scripts/guncelle.ps1 -Sessiz` çalışır (yedek → kopyalama → bileşenler → ekranı
yeniden açma). Kayıt: `logs/otomatik_guncelleme.log`. (1.7.0 Releases'ı izliyordu; 1.7.1 Release'iyle geçiş yapar.)

- Sadece `deploy` dalı müşteriye gider; `develop`/`main`'deki işler gitmez.
- Başarısız bir sürüm 6 saat tekrar denenmez (`logs/otomatik_guncelleme.json`); hata olursa ekran yeniden açılır.
- Program klasöründe `.git` varsa (geliştirme kopyası) otomatik güncelleme çalışmaz.
- Kapatmak için `config/settings.json` → `"auto_update": false`.

### Paket ve sürüm çıkarma

```bat
.venv\Scripts\python scripts\kilavuz_olustur.py   &:: KULLANIM KILAVUZU.html (şablon: docs/kilavuz/sablon.html)
.venv\Scripts\python scripts\paket_olustur.py     &:: ../KuyumcuEkran.zip ve ../KuyumcuEkran-Guncelleme-<sürüm>.zip
```

- Sürüm `VERSION` dosyasındadır; yenilikler `YENILIKLER.txt` başına eklenir (güncellemede kullanıcıya gösterilir).
- Paketlere girmeyenler: `.env`, `.venv`, `logs`, `tests`, `docs`, `config/last_prices.json`, `config/fiyat_gecmisi.json`.
- Güncelleme paketi ayrıca `config/products.json` ve `config/settings.json` dosyalarını içermez; müşterinin ayarları korunur.
  Güncelleyici (`scripts/guncelle.ps1`) önce yedek alır.

## Dallar ve sürüm akışı

| Dal / etiket | İçerik |
|---|---|
| `deploy` | **Müşteride çalışan sürüm.** Kurulu programlar bu dalı izler; buradaki `VERSION` artınca kendini günceller. |
| `main` | Son kararlı hâl (sürüm birleştirmeleri). `deploy` buradan ileri alınır. |
| `develop` | Geliştirme. Yeni özellikler ve düzeltmeler önce buraya gelir. |
| `vX.Y.Z` etiketleri / Releases | Her sürüm; Releases'ta ilk kurulum için `KuyumcuEkran.zip` ve elle güncelleme zip'i. |

Kurulum ve güncelleme zip'leri depoya girmez; `scripts/paket_olustur.py` ile üretilip ayrı dağıtılır.

**Yeni sürüm çıkarma:**

```bat
git checkout develop
:: ... değişiklikler, testler (pytest) ...
:: VERSION ve YENILIKLER.txt güncellenir, kılavuz ve paketler üretilir
git checkout main
git merge --no-ff develop -m "release: vX.Y.Z"
git tag vX.Y.Z
git push origin main develop --tags
:: müşteriye gönder (kurulu programlar en geç 15 dk içinde kendini günceller):
git push origin main:deploy
:: Release (ilk kurulum zip'i için):
gh release create vX.Y.Z ..\KuyumcuEkran.zip ..\KuyumcuEkran-Guncelleme-X.Y.Z.zip --title "Sürüm X.Y.Z"
```

> `VERSION` artırılmadan `deploy`'a gönderilen değişiklik müşteriye gitmez.

## Proje yapısı

```
backend/app/
  main.py           FastAPI uygulaması, API uçları, WebSocket, arka plan döngüsü
  service.py        Fiyat çekme döngüsü: zamanlama, eşik, tekrar deneme, yayın
  fetcher.py        Haremaltın Socket.IO istemcisi, yedek HTTP kaynakları ve MOCK üretici
  kiosk.py          TV ekranını (tam ekran tarayıcı) ESC ile kapatma
  pricing.py        Sayı ayrıştırma, milyem, kâr ve yuvarlama hesabı
  history.py        Günlük fiyat geçmişi ve CSV
  schedule.py       Çalışma saatleri ve özel günler (Europe/Istanbul)
  threshold.py      Değişim eşiği
  config_store.py   products.json / settings.json okuma-yazma (atomik)
  schemas.py        Pydantic modelleri (doğrulama)
frontend/display/   TV ekranı
frontend/admin/     Yönetim paneli
scripts/            Kurulum, başlatma, bekçi, güncelleme, paketleme betikleri (.bat / .ps1 / .py)
config/             products.json, settings.json (+ çalışırken oluşan önbellek ve geçmiş dosyaları)
docs/kilavuz/       Kullanım kılavuzu şablonu ve ekran görüntüleri
tests/              pytest testleri
```

## API

| Uç | Açıklama |
|---|---|
| `GET /api/health` | Durum: bağlantı, veri yaşı, sürüm |
| `GET /api/display` · `WS /ws` | TV ekranının fiyat verisi / canlı güncelleme |
| `GET/PUT /api/admin/products` | Ürün listesi (Basic auth) |
| `POST /api/admin/preview` | Kaydetmeden fiyat önizleme |
| `GET/PUT /api/admin/settings` | Çalışma saatleri, özel günler, eşik, çekme aralığı |
| `POST /api/admin/fetch-now` | Hemen fiyat çek |
| `GET /api/admin/history[.csv]?days=` | Günlük fiyat geçmişi / Excel dökümü |

Yanıtlar `{"success", "data", "error"}` zarfıyla döner.

## Ayarlar (`config/settings.json`)

| Ayar | Varsayılan | Açıklama |
|---|---|---|
| `fetch_interval_minutes` | `5` | Kaç dakikada bir fiyat çekileceği |
| `threshold_tl` | `0` | Değişim eşiği (₺); 0 = her çekimde güncelle |
| `working_hours` / `special_days` | 24 saat açık | Haftalık saatler ve özel günler |
| `closed_display` | `prices_banner` | Kapalıyken: `prices`, `prices_banner`, `logo` |
| `has_code` | `ALTIN` | Gram has fiyatının (eşik, milyem) okunduğu kaynak kodu |
| `retry_seconds` / `max_retries` | `30` / `3` | Başarısız çekimden sonra tekrar deneme |
| `price_title` | `SATIŞ` | Fiyat sütunu başlığı |
| `flash_seconds` | `2.5` | Fiyat değişince renkli yanıp sönme süresi |
| `socket` | Haremaltın | Canlı yayın adresi ve olay adı |
| `auto_update` / `update_check_minutes` | `true` / `15` | GitHub Releases'tan otomatik güncelleme |
| `update_repo` / `update_branch` | `Melike-Esen/KAES` / `deploy` | Güncellemelerin alındığı depo ve dal |
| `endpoints` | boş | Yedek HTTP kaynakları |

Panelden değişen ayarlar bu dosyaya yazılır; diğer alanlar korunur.

## Veri kaynağı

Fiyatlar Haremaltın'ın kendi sitesinin de kullandığı canlı yayından (`hrmsocketonly.haremaltin.com`, `price_changed` olayı) alınır.
Her çekimde bağlanılır, ilk (tam) mesaj alınır ve bağlantı kapatılır. İşlem görmeyen kodlar (`0`) "fiyat yok" sayılır.
Yayının biçimi değişirse ekranda "bağlantı yok" uyarısı çıkar ve son fiyatlar ekranda kalır.

## Güvenlik notları

- Yönetim şifresi yalnızca yerel `.env` dosyasındadır; depoya ve paketlere girmez.
- Sunucu varsayılan olarak yalnızca `127.0.0.1` adresini dinler.
- **Laptop kısayolu:** `laptop/LAPTOPA KUR.bat` laptopa *Fiyat Yönetimi* simgesi koyar; `laptop/fiyat_yonetimi.ps1`
  yerel /24 ağı tarayıp `/api/health` imzasıyla kasayı bulur, panelini açar (IP değişse de çalışır).
- **Laptoptan yönetim:** menü → `U` (`scripts/uzaktan_yonetim.ps1`) `HOST=0.0.0.0` yapar ve 8000 portuna yalnızca
  yerel ağdan (`LocalSubnet`) izin veren bir güvenlik duvarı kuralı ekler; `K` ile geri alınır. Bağlantı HTTP olduğundan
  yalnızca dükkânın kendi ağında kullanın.
- Yönetim paneli cihaz başına şifre deneme sınırı uygular: 10 dakikada 10 hatalı deneme → 10 dakika engel (`login_guard.py`).

## Görseller

Ürün ve sikke fotoğrafları dükkân sahibine aittir; `coin/bar/bars` görselleri Pexels lisanslıdır. Ayrıntı: [`frontend/assets/photos/KAYNAK.md`](frontend/assets/photos/KAYNAK.md).
