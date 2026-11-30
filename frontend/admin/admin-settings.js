/* Yönetim paneli – ayarlar: güncelleme sıklığı, değişim eşiği, çalışma saatleri, özel günler.
   Değişiklikler alttaki ortak "Kaydet" ile (admin.js) kaydedilir ve yeniden başlatmadan uygulanır. */
(function () {
  "use strict";

  const core = window.AdminCore;
  const $ = (id) => document.getElementById(id);
  const pad = (n) => String(n).padStart(2, "0");

  const INTERVALS = [3, 5, 10];          // dakika
  const THRESHOLDS = [0, 5, 10, 20];     // ₺ (0 = kapalı)
  const TIME_RE = /^([01]\d|2[0-3]):[0-5]\d$/;

  /** @type {Object|null} düzenlenen ayarlar */
  let settings = null;
  /** @type {string} sunucudaki (kaydedilmiş) ayarların JSON hali */
  let savedJson = "";
  let weekdayNames = [];

  // ---------- Durum ----------

  function isDirty() {
    return settings !== null && JSON.stringify(settings) !== savedJson;
  }

  /** Ayarı değiştirir (yeni nesne üretir) ve kaydet çubuğunu günceller. */
  function patch(changes, rerender) {
    settings = Object.assign({}, settings, changes);
    core.refreshSaveBar();
    if (rerender) rerender();
  }

  function el(tag, className, text) { return core.el(tag, className, text); }

  function hhmm(iso) {
    if (!iso) return "—";
    const d = new Date(iso);
    return pad(d.getHours()) + ":" + pad(d.getMinutes());
  }

  function dayAndTime(iso) {
    if (!iso) return "—";
    const d = new Date(iso);
    const today = new Date(); today.setHours(0, 0, 0, 0);
    const day = new Date(d); day.setHours(0, 0, 0, 0);
    const diff = Math.round((day - today) / 86400000);
    const when = diff === 0 ? "bugün" : diff === 1 ? "yarın"
      : d.toLocaleDateString("tr-TR", { day: "numeric", month: "long", weekday: "long" });
    return when + " " + hhmm(iso);
  }

  function money(n) { return n === null || n === undefined ? "—" : core.fmtNum(n) + " ₺"; }

  // ---------- Seçim düğmeleri (sıklık / eşik) ----------

  function chips(container, options, current, label, onPick, customUnit, customMin) {
    const isCustom = !options.includes(current);
    const buttons = options.map((value) => {
      const b = el("button", "chip" + (value === current ? " active" : ""), label(value));
      b.type = "button";
      b.addEventListener("click", () => onPick(value));
      return b;
    });
    const custom = el("span", "chip-custom" + (isCustom ? " active" : ""));
    const input = document.createElement("input");
    input.type = "number";
    input.min = String(customMin);
    input.step = "1";
    input.placeholder = "Özel";
    input.value = isCustom ? String(current) : "";
    input.addEventListener("change", () => {
      const n = Number(String(input.value).replace(",", "."));
      const valid = input.value !== "" && Number.isFinite(n) && n >= customMin;
      input.classList.toggle("invalid", !valid);
      if (valid) onPick(n);
    });
    custom.append(input, el("em", "", customUnit));
    container.replaceChildren(...buttons, custom);
  }

  function renderUpdateCard() {
    chips($("interval-chips"), INTERVALS, settings.fetch_interval_minutes, (m) => m + " dk",
      (m) => patch({ fetch_interval_minutes: m }, renderUpdateCard), "dk", 1);
    chips($("threshold-chips"), THRESHOLDS, settings.threshold_tl, (t) => (t ? "±" + t + " ₺" : "Kapalı"),
      (t) => patch({ threshold_tl: t }, renderUpdateCard), "₺", 0);
  }

  // ---------- Haftalık saatler ----------

  function timeInput(value, disabled, onChange) {
    const input = document.createElement("input");
    input.type = "time";
    input.step = "60";
    input.value = value;
    input.disabled = disabled;
    input.addEventListener("change", () => {
      const ok = TIME_RE.test(input.value);
      input.classList.toggle("invalid", !ok);
      if (ok) onChange(input.value);
    });
    return input;
  }

  function hoursNote(day) {
    if (!day.open) return "Kapalı";
    if (day.start === day.end) return "24 saat açık";
    return day.end < day.start ? "Ertesi gün " + day.end + "'e kadar" : "";
  }

  function setDay(index, changes) {
    const hours = settings.working_hours.map((d, i) => (i === index ? Object.assign({}, d, changes) : d));
    patch({ working_hours: hours }, renderHours);
  }

  function renderHours() {
    const rows = settings.working_hours.map((day, i) => {
      const tr = el("tr", day.open ? "" : "is-closed");
      const toggle = document.createElement("input");
      toggle.type = "checkbox";
      toggle.className = "switch";
      toggle.checked = day.open;
      toggle.title = day.open ? "Açık" : "Kapalı";
      toggle.addEventListener("change", () => setDay(i, { open: toggle.checked }));
      const cells = [
        el("td", "day-name", weekdayNames[i] || ""),
        el("td", "center"),
        el("td"),
        el("td"),
        el("td", "hours-note", hoursNote(day)),
      ];
      cells[1].appendChild(toggle);
      cells[2].appendChild(timeInput(day.start, !day.open, (v) => setDay(i, { start: v })));
      cells[3].appendChild(timeInput(day.end, !day.open, (v) => setDay(i, { end: v })));
      tr.append(...cells);
      return tr;
    });
    $("hours-body").replaceChildren(...rows);
    document.querySelectorAll('input[name="closed-display"]').forEach((r) => {
      r.checked = r.value === settings.closed_display;
    });
  }

  // ---------- Özel günler ----------

  function setSpecial(index, changes) {
    const list = settings.special_days.map((d, i) => (i === index ? Object.assign({}, d, changes) : d));
    patch({ special_days: list }, renderSpecials);
  }

  function dateInput(value, onChange, allowEmpty) {
    const input = document.createElement("input");
    input.type = "date";
    input.value = value || "";
    input.addEventListener("change", () => {
      const ok = input.value !== "" || allowEmpty;
      input.classList.toggle("invalid", !ok);
      if (ok) onChange(input.value || null);
    });
    return input;
  }

  function renderSpecials() {
    const rows = settings.special_days.map((sp, i) => {
      const tr = el("tr");
      const yearly = document.createElement("input");
      yearly.type = "checkbox";
      yearly.checked = Boolean(sp.yearly);
      yearly.title = "Her yıl aynı tarihlerde tekrarlansın (ör. yılbaşı)";
      yearly.addEventListener("change", () => setSpecial(i, { yearly: yearly.checked }));

      const note = document.createElement("input");
      note.type = "text";
      note.className = "note";
      note.maxLength = 60;
      note.placeholder = "Ör. Ramazan Bayramı";
      note.value = sp.note || "";
      note.addEventListener("input", () => {
        settings = Object.assign({}, settings, {
          special_days: settings.special_days.map((d, j) => (j === i ? Object.assign({}, d, { note: note.value }) : d)),
        });
        core.refreshSaveBar();
      });

      const mode = document.createElement("select");
      [["closed", "Kapalı"], ["hours", "Özel saat"]].forEach(([v, t]) => {
        const opt = el("option", "", t); opt.value = v; mode.appendChild(opt);
      });
      mode.value = sp.closed ? "closed" : "hours";
      mode.addEventListener("change", () => setSpecial(i, { closed: mode.value === "closed" }));

      const del = el("button", "icon-btn danger");
      del.type = "button";
      del.title = "Sil";
      del.setAttribute("aria-label", "Özel günü sil");
      del.innerHTML = '<svg viewBox="0 0 24 24"><path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"/></svg>';
      del.addEventListener("click", () => {
        if (!confirm('"' + (sp.note || sp.start) + '" silinsin mi?')) return;
        patch({ special_days: settings.special_days.filter((_, j) => j !== i) }, renderSpecials);
      });

      const cells = [el("td"), el("td"), el("td", "center"), el("td"), el("td"), el("td"), el("td"), el("td")];
      cells[0].appendChild(dateInput(sp.start, (v) => setSpecial(i, { start: v }), false));
      cells[1].appendChild(dateInput(sp.end, (v) => setSpecial(i, { end: v }), true));
      cells[2].appendChild(yearly);
      cells[3].appendChild(note);
      cells[4].appendChild(mode);
      cells[5].appendChild(timeInput(sp.open_time, sp.closed, (v) => setSpecial(i, { open_time: v })));
      cells[6].appendChild(timeInput(sp.close_time, sp.closed, (v) => setSpecial(i, { close_time: v })));
      cells[7].appendChild(del);
      tr.append(...cells);
      return tr;
    });
    $("special-body").replaceChildren(...rows);
    $("special-empty").hidden = rows.length > 0;
  }

  function todayIso() {
    const d = new Date();
    return d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate());
  }

  // ---------- Yükleme / doğrulama / kaydetme ----------

  function renderAll() {
    renderUpdateCard();
    renderHours();
    renderSpecials();
  }

  async function reload() {
    try {
      const data = await core.api("GET", "/api/admin/settings");
      weekdayNames = data.weekday_names || [];
      settings = data.settings;
      savedJson = JSON.stringify(settings);
      renderAll();
      core.refreshSaveBar();
    } catch (err) {
      core.toast("Ayarlar yüklenemedi: " + err.message, "error");
    }
  }

  /** Kaydetmeden önce: tarihler dolu ve sıralı mı? */
  function validate() {
    const problem = settings.special_days.map((sp, i) => {
      if (!sp.start) return (i + 1) + ". özel gün: başlangıç tarihi seçin";
      if (sp.end && sp.end < sp.start) return (i + 1) + ". özel gün: bitiş tarihi başlangıçtan önce olamaz";
      return "";
    }).find(Boolean);
    if (problem) {
      core.toast(problem, "error");
      document.getElementById("hours-card").scrollIntoView({ behavior: "smooth" });
      return false;
    }
    return true;
  }

  async function save() {
    const info = await core.api("PUT", "/api/admin/settings", settings);
    savedJson = JSON.stringify(settings);
    showStatus(info);
  }

  // ---------- Durum (has altın, çekim saatleri, açık/kapalı) ----------

  function showStatus(info) {
    $("has-live").textContent = money(info.live_has);
    $("has-ref").textContent = money(info.reference_has);
    const diff = info.difference;
    const diffEl = $("has-diff");
    diffEl.textContent = diff === null ? "—" : (diff > 0 ? "+" : diff < 0 ? "−" : "") + core.fmtNum(Math.abs(diff)) + " ₺";
    diffEl.className = diff > 0 ? "up" : diff < 0 ? "down" : "";
    $("has-note").textContent = !info.threshold_tl
      ? "Eşik kapalı: her çekimde TV güncellenir."
      : diff !== null && Math.abs(diff) >= info.threshold_tl
        ? "Fark eşiği geçti; bir sonraki çekimde TV güncellenecek."
        : "Fark ±" + core.fmtNum(info.threshold_tl) + " ₺ olunca TV güncellenir.";

    const parts = ["Son çekim: " + (info.last_fetch ? dayAndTime(info.last_fetch) : "—")];
    if (info.is_open && info.next_fetch) parts.push("Sonraki çekim: " + hhmm(info.next_fetch));
    if (!info.is_open) parts.push("Dükkân kapalı: fiyat çekilmiyor");
    if (info.retries) parts.push("Tekrar deneme " + info.retries + "/3");
    if (!info.online && info.last_error) parts.push("Hata: " + info.last_error);
    $("fetch-info").textContent = parts.join("   ·   ");
    $("fetch-info").classList.toggle("bad", !info.online && Boolean(info.last_error));

    const shop = $("stat-shop");
    shop.textContent = info.is_open ? "Açık" : "Kapalı";
    shop.className = info.is_open ? "ok" : "closed";
    $("stat-shop-sub").textContent = info.is_open
      ? (info.closes_at ? "Kapanış: " + dayAndTime(info.closes_at) : "Sürekli açık")
      : (info.next_open ? "Açılış: " + dayAndTime(info.next_open) : "Açılış saati yok");
    $("stat-time").textContent = hhmm(info.shown_at);
    $("stat-time-sub").textContent = "Her " + core.fmtNum(info.fetch_interval_minutes) + " dk'da bir çekilir";
  }

  async function refreshStatus() {
    try {
      showStatus(await core.api("GET", "/api/admin/status"));
    } catch (e) { /* bir sonraki turda tekrar dener */ }
  }

  $("fetch-now").addEventListener("click", async () => {
    const btn = $("fetch-now");
    btn.disabled = true;
    try {
      showStatus(await core.api("POST", "/api/admin/fetch-now"));
      core.onPublished();
      core.toast("Fiyatlar çekildi, TV güncellendi.", "ok");
    } catch (err) {
      core.toast(err.message, "error");
      refreshStatus();
    } finally {
      btn.disabled = false;
    }
  });

  document.querySelectorAll('input[name="closed-display"]').forEach((radio) => {
    radio.addEventListener("change", () => { if (radio.checked) patch({ closed_display: radio.value }); });
  });

  $("special-add").addEventListener("click", () => {
    const fresh = { start: todayIso(), end: null, yearly: false, note: "", closed: true,
      open_time: "09:30", close_time: "19:30" };
    patch({ special_days: settings.special_days.concat([fresh]) }, renderSpecials);
    const last = $("special-body").lastElementChild;
    const note = last && last.querySelector("input.note");
    if (note) { note.focus(); last.scrollIntoView({ block: "center", behavior: "smooth" }); }
  });

  window.AdminSettings = Object.freeze({ isDirty, validate, save, reload, refreshStatus });

  reload();
  refreshStatus();
  setInterval(refreshStatus, 10000);
})();
