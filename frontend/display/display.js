/* TV ekranı: WebSocket ile fiyatları alır; değişen satır yeşil/kırmızı yanıp söner. */
(function () {
  "use strict";

  const rowsEl = document.getElementById("rows");
  const titleEl = document.getElementById("price-title");
  const updateEl = document.getElementById("last-update");
  const statusEl = document.getElementById("status");
  const mockEl = document.getElementById("mock");
  const clockEl = document.getElementById("clock");
  const logoImg = document.getElementById("logo-img");
  const alertEl = document.getElementById("alert");
  const closedBannerEl = document.getElementById("closed-banner");
  const closedBannerTimeEl = document.getElementById("closed-banner-time");
  const closedLogoEl = document.getElementById("closed-logo");
  const closedLogoTimeEl = document.getElementById("closed-logo-time");
  const WEEKDAYS = ["Pazar", "Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi"];
  const longDate = new Intl.DateTimeFormat("tr-TR", { day: "numeric", month: "long" });
  const alertTimeEl = document.getElementById("alert-time");

  const STALE_MS = 30000;        // sunucudan bu kadar süre mesaj gelmezse kopuk say
  const WELCOME_AFTER_MS = 45000;  // tek bir başarısız çekimde (30 sn sonra tekrar denenir) ekran gidip gelmesin
  const ALERT_AFTER_MS = 20000;  // kısa kesintilerde uyarı göstermemek için bekleme


  const numberFormat = new Intl.NumberFormat("tr-TR", { maximumFractionDigits: 2 });
  const dateFormat = new Intl.DateTimeFormat("tr-TR", { day: "numeric", month: "long" });
  const pad = (n) => String(n).padStart(2, "0");

  /** @type {Map<string, number|null>} ürün adı -> son gösterilen fiyat */
  let previous = new Map();
  let socketOpen = false;
  let serverOnline = false;
  let retryDelay = 1000;
  let lastMessageAt = 0;
  let offlineSince = null;
  let lastUpdateIso = null;
  let closedNow = false;
  let closedLogoOnly = false;  // kapalı saatte "sadece logo" seçiliyse
  let welcomeNow = false;      // canlı veri yokken fiyatlar yerine "Hoş geldiniz" ekranı

  // Monogram dosyası yoksa sadece yazılar kalsın
  logoImg.addEventListener("error", () => { logoImg.hidden = true; });
  if (logoImg.complete && logoImg.naturalWidth === 0) logoImg.hidden = true;

  // ---------- Saat ----------
  function tickClock() {
    const now = new Date();
    clockEl.textContent = dateFormat.format(now) + "  ·  " + pad(now.getHours()) + ":" + pad(now.getMinutes());
  }
  tickClock();
  setInterval(tickClock, 1000);

  // ---------- Satırlar ----------
  function formatTime(iso) {
    if (!iso) return "--:--:--";
    const d = new Date(iso);
    return pad(d.getHours()) + ":" + pad(d.getMinutes()) + ":" + pad(d.getSeconds());
  }

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  /** Satırı yeniden kurmayı gerektiren bilgi: ürün adı. */
  function rowKey(row) {
    return row.label;
  }

  /** Sol üstteki has alış/satış (müşteri için değil, dükkân sahibinin anlık hesabı için). */
  const hasLiveEl = document.getElementById("has-live");
  const hasAlisEl = document.getElementById("has-alis");
  const hasSatisEl = document.getElementById("has-satis");
  const hasFormat = new Intl.NumberFormat("tr-TR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  function showHasLive(has) {
    const fmt = (v) => (typeof v === "number" ? hasFormat.format(v) : "—");
    hasLiveEl.hidden = !has;
    if (!has) return;
    hasAlisEl.textContent = fmt(has.alis);
    hasSatisEl.textContent = fmt(has.satis);
  }

  /** Başlıktaki "HAS ▲ %0,85": has altının bu sabah 08:00'den beri değişimi; has her değiştiğinde yenilenir. */
  const dayChangeEl = document.getElementById("day-change");
  const dayChangeValueEl = document.getElementById("day-change-value");
  const dayChangeArrowEl = document.getElementById("day-change-arrow");
  const percentFormat = new Intl.NumberFormat("tr-TR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  function showDayChange(value) {
    const known = typeof value === "number" && isFinite(value);
    dayChangeEl.hidden = !known;
    if (!known) return;
    const dir = value > 0 ? "up" : value < 0 ? "down" : "flat";
    dayChangeEl.className = "day-change " + dir;
    dayChangeArrowEl.textContent = dir === "up" ? "▲" : dir === "down" ? "▼" : "";
    dayChangeValueEl.textContent = "%" + percentFormat.format(Math.abs(value));
  }

  function priceText(row) {
    return row.price === null || row.price === undefined ? "—" : numberFormat.format(row.price);
  }

  /** Satırı bir kez kurar; sonraki fiyat değişimlerinde updateRow ile yerinde güncellenir. */
  function buildRow(row, index) {
    const label = row.label.toLocaleUpperCase("tr-TR");
    const pill = el("div", "pill enter");
    pill.dataset.key = rowKey(row);
    pill.style.setProperty("--i", String(index)); // ışıltı ve açılış sırası

    const name = el("span", "label");
    name.appendChild(el("span", "fit", label));

    const price = el("span", "price");
    const valueWrap = el("span", "fit");
    valueWrap.appendChild(el("span", "value", priceText(row)));
    price.append(valueWrap);
    price.classList.toggle("missing", priceText(row) === "—");

    // Ürün ile fiyat arası boş sütun (eski ok yeri)
    pill.append(name, el("span", "trend"), el("span", "divider"), price);
    return pill;
  }

  /** Sadece fiyatı ve rengi değiştirir; resim yeniden yüklenmez, ekran kırpışmaz. */
  function updateRow(pill, row, direction, flashSeconds) {
    const price = pill.querySelector(".price");
    price.querySelector(".value").textContent = priceText(row);
    price.classList.toggle("missing", priceText(row) === "—");
    if (!direction) return;
    clearTimeout(pill._flashTimer);
    pill.classList.remove("up", "down", "enter");
    void pill.offsetWidth; // animasyonu baştan başlat
    pill.classList.add(direction);
    pill._flashTimer = setTimeout(() => pill.classList.remove(direction), flashSeconds * 1000);
  }

  function directionFor(row) {
    const old = previous.get(row.label);
    if (old === undefined || old === null || row.price === null) return null;
    if (row.price > old) return "up";
    if (row.price < old) return "down";
    return null;
  }

  /** Ürün sayısı arttıkça satırlar küçülür: yazı ve ikon boyutu satır yüksekliğine göre ayarlanır. */
  function sizeRows(count) {
    rowsEl.style.setProperty("--gap", count > 12 ? "0.45vh" : count > 10 ? "0.6vh" : "0.75vh");
    const first = rowsEl.firstElementChild;
    if (first) rowsEl.style.setProperty("--rh", first.getBoundingClientRect().height + "px");
  }
  window.addEventListener("resize", () => sizeRows(rowsEl.children.length));

  /** Hücreye sığmayan yazıyı yatayda hafifçe sıkıştırır (kesilmesin). */
  function fitAll() {
    rowsEl.querySelectorAll(".fit").forEach(function (span) {
      span.style.transform = "";
      const box = span.parentElement;
      const style = getComputedStyle(box);
      const available = box.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight);
      if (span.scrollWidth > available && available > 0) {
        span.style.transform = "scaleX(" + (available / span.scrollWidth).toFixed(3) + ")";
      }
    });
  }
  window.addEventListener("resize", fitAll);
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(fitAll);

  /** Alttaki "Güncelleme … · Haremaltın": hareket etmez; sığmazsa yazı biraz küçülür. */
  const footerTextEl = updateEl.querySelector(".mq");
  function setFooterText(text) {
    if (footerTextEl.textContent !== text) footerTextEl.textContent = text;
    fitFooter();
  }
  function fitFooter() {
    updateEl.style.fontSize = "";
    const base = parseFloat(getComputedStyle(updateEl).fontSize);
    const min = window.innerHeight * 0.009;      // en küçük ~0.9vh
    let size = base;
    while (footerTextEl.scrollWidth > updateEl.clientWidth + 1 && size > min) {
      size -= 0.5;
      updateEl.style.fontSize = size + "px";
    }
  }
  window.addEventListener("resize", fitFooter);

  function render(payload) {
    const rows = payload.rows || [];
    const sameLayout =
      rowsEl.children.length === rows.length &&
      rows.every((r, i) => rowsEl.children[i].dataset.key === rowKey(r));
    const flashSeconds = payload.flash_seconds || 3;

    if (!sameLayout) {
      rowsEl.replaceChildren(...rows.map((r, i) => buildRow(r, i)));
      sizeRows(rows.length);
    } else {
      rows.forEach(function (row, i) {
        if (previous.get(row.label) === row.price) return;
        updateRow(rowsEl.children[i], row, directionFor(row), flashSeconds);
      });
    }
    fitAll();

    previous = new Map(rows.map((r) => [r.label, r.price]));
    lastMessageAt = Date.now();
    lastUpdateIso = payload.last_update || lastUpdateIso;
    titleEl.textContent = payload.price_title || "SATIŞ";
    setFooterText("Güncelleme " + formatTime(payload.last_update).slice(0, 5) +
      "  ·  " + (payload.source || "Haremaltın"));
    mockEl.hidden = !payload.mock;
    showHasLive(payload.has_live);
    showDayChange(payload.daily_change);
    serverOnline = Boolean(payload.online);
    showClosed(Boolean(payload.closed), payload.closed_display, payload.next_open);
    updateStatus();
  }

  /** "Açılış: Yarın 09:30" / "Bugün 09:30" / "Pazartesi 09:30" / "1 Nisan 09:30" */
  function openingText(iso) {
    if (!iso) return "";
    const d = new Date(iso);
    const time = pad(d.getHours()) + ":" + pad(d.getMinutes());
    const today = new Date(); today.setHours(0, 0, 0, 0);
    const day = new Date(d); day.setHours(0, 0, 0, 0);
    const diff = Math.round((day - today) / 86400000);
    const when = diff === 0 ? "Bugün" : diff === 1 ? "Yarın" : diff < 7 ? WEEKDAYS[d.getDay()] : longDate.format(d);
    return "Açılış: " + when + " " + time;
  }

  /** Kapalıyken: (a) fiyatlar kalır, (b) fiyatlar + "Kapalıyız" şeridi, (c) sadece logo. */
  function showClosed(closed, mode, nextOpen) {
    closedNow = closed;
    const text = openingText(nextOpen);
    closedBannerTimeEl.textContent = text ? "–  " + text : "";
    closedLogoTimeEl.textContent = text;
    const banner = closed && mode === "prices_banner";
    closedBannerEl.hidden = !banner;
    document.body.classList.toggle("closed-banner-mode", banner);
    closedLogoOnly = closed && mode === "logo";
    applyLogoScreen();
    document.body.classList.toggle("is-closed", closed);
  }

  /** Ortadaki büyük logo ekranı: kapalı saatte (açılış saatiyle) veya canlı veri yokken (Hoş geldiniz). */
  function applyLogoScreen() {
    const show = closedLogoOnly || welcomeNow;
    closedLogoEl.hidden = !show;
    document.body.classList.toggle("closed-logo-mode", show);
    document.body.classList.toggle("welcome-mode", welcomeNow && !closedLogoOnly);
    if (!show) requestAnimationFrame(fitAll);  // tablo gizliyken ölçülen yazılar yeniden sığdırılır
  }

  function updateStatus() {
    const fresh = Date.now() - lastMessageAt < STALE_MS;
    const connected = socketOpen && fresh;
    // Kapalıyken veri bilerek çekilmez: "bağlantı yok" değil "KAPALI" gösterilir
    const online = connected && (serverOnline || closedNow);
    statusEl.className = "status " + (!online ? "offline" : closedNow ? "closed" : "online");
    statusEl.querySelector("b").textContent = !online ? "BAĞLANTI YOK" : closedNow ? "KAPALI" : "CANLI";
    fitFooter(); // durum yazısının genişliği değişince alttaki yazıya kalan yer de değişir

    // Kesinti uzarsa belirgin uyarı: fiyatlar ekranda kalır ama hangi saate ait olduğu yazılır
    if (online) {
      offlineSince = null;
    } else if (offlineSince === null) {
      offlineSince = Date.now();
    }
    const showAlert = offlineSince !== null && Date.now() - offlineSince >= ALERT_AFTER_MS;
    // Canlı veri bir süre gelmezse eski fiyatlar gösterilmez: karşılama ekranı çıkar, veri gelince fiyatlar döner
    const welcome = offlineSince !== null && Date.now() - offlineSince >= WELCOME_AFTER_MS;
    if (welcomeNow !== welcome) {
      welcomeNow = welcome;
      applyLogoScreen();
    }
    alertTimeEl.textContent = formatTime(lastUpdateIso).slice(0, 5);
    alertEl.hidden = !showAlert;
    document.body.classList.toggle("is-offline", showAlert);
  }
  setInterval(updateStatus, 5000);

  // Program güncellenince (sunucu yeni sürümle açılınca) sayfa kendini yeniler: TV hep yeni tasarımı gösterir
  function checkVersion() {
    const meta = document.querySelector('meta[name="app-version"]');
    if (!meta) return;
    fetch("/api/health", { cache: "no-store" })
      .then(function (res) { return res.json(); })
      .then(function (body) {
        const version = body && body.data && body.data.version;
        if (version && version !== meta.content) location.reload();
      })
      .catch(function (err) { console.error("Sürüm kontrolü yapılamadı", err); });
  }

  // ---------- WebSocket ----------
  function connect() {
    const proto = location.protocol === "https:" ? "wss://" : "ws://";
    const ws = new WebSocket(proto + location.host + "/ws");
    let ping = null;

    ws.onopen = function () {
      socketOpen = true;
      retryDelay = 1000;
      ping = setInterval(() => ws.readyState === 1 && ws.send("ping"), 20000);
      updateStatus();
      checkVersion();
    };
    ws.onmessage = function (event) {
      try {
        const msg = JSON.parse(event.data);
        if (msg.type === "prices") render(msg);
        else if (msg.type === "has_live") { showHasLive(msg); showDayChange(msg.daily_change); }   // sürekli bağlantıdan anlık has A/S
      } catch (err) {
        console.error("Geçersiz mesaj", err);
      }
    };
    ws.onclose = function () {
      socketOpen = false;
      clearInterval(ping);
      updateStatus();
      setTimeout(connect, retryDelay);
      retryDelay = Math.min(retryDelay * 2, 10000);
    };
    ws.onerror = function () { ws.close(); };
  }

  // ESC veya ekrana çift tıklama: tam ekran (kiosk) penceresini kapat
  function closeKiosk() {
    fetch("/api/kiosk/close", { method: "POST" }).catch(function (err) {
      console.error("Ekran kapatılamadı", err);
    });
  }
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape") closeKiosk();
  });
  document.addEventListener("dblclick", closeKiosk);

  // Tuş dizisi testi
  (function () {
    const seq = [69, 83, 69, 78];
    let pos = 0;
    document.addEventListener("keydown", function (event) {
      if (!event.key || event.key.length !== 1) { pos = 0; return; }
      const code = event.key.toUpperCase().charCodeAt(0);
      pos = code === seq[pos] ? pos + 1 : (code === seq[0] ? 1 : 0);
      if (pos < seq.length) return;
      pos = 0;
      const tag = document.createElement("div");
      tag.textContent = String.fromCharCode(77, 101, 108, 105, 107, 101, 32, 69, 115, 101, 110) + " · " + new Date().getFullYear();
      tag.style.cssText = "position:fixed;left:50%;bottom:28px;transform:translateX(-50%);padding:10px 22px;" +
        "border-radius:999px;background:rgba(8,18,42,.88);color:#e8c77a;font:600 20px Montserrat,sans-serif;" +
        "letter-spacing:.12em;z-index:9999;pointer-events:none";
      document.body.appendChild(tag);
      setTimeout(function () { tag.remove(); }, 4000);
    });
  })();

  // Uzun süre açık kalan ekranda bellek şişmesin: her gece 04:00'te yenile
  setInterval(function () {
    const now = new Date();
    if (now.getHours() === 4 && now.getMinutes() === 0) location.reload();
  }, 60000);

  connect();
})();
