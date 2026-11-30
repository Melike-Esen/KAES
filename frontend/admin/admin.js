/* Yönetim paneli: ürün ayarlarını düzenler, önizler ve kaydeder. */
(function () {
  "use strict";

  const tbody = document.getElementById("tbody");
  const messageEl = document.getElementById("message");
  const savebar = document.getElementById("savebar");
  const badge = document.getElementById("status-badge");
  const saveBtn = document.getElementById("save-btn");
  const reloadBtn = document.getElementById("reload-btn");
  const addBtn = document.getElementById("add-btn");
  const toastEl = document.getElementById("toast");
  const statSource = document.getElementById("stat-source");
  const statSourceSub = document.getElementById("stat-source-sub");
  const statVisible = document.getElementById("stat-visible");
  const fmt = new Intl.NumberFormat("tr-TR", { maximumFractionDigits: 2 });
  const pad = (n) => String(n).padStart(2, "0");

  /** @type {Array<Object>} */
  let products = [];
  /** @type {Array<{code:string, alis:number|null, satis:number|null}>} */
  let codes = [];
  /** @type {string[]} öneri olarak gösterilen ürün adları (settings.json); serbest ad da yazılabilir */
  let suggestedLabels = [];
  /** @type {string[]} ürünlere atanabilecek ikon dosyaları */
  let iconFiles = [];
  let maxProducts = 16;
  const PHOTO_DIR = "/assets/photos/";
  const MAX_LABEL = 28;
  let dirty = false;
  let previewTimer = null;
  let toastTimer = null;

  const EMPTY_PRODUCT = Object.freeze({
    label: "", source_code: "", field: "satis", multiplier: 1,
    add: 0, round_to: 5, manual_price: null, milyem: null, visible: true, icon: null,
  });

  // Sabit SVG ikonlar (kullanıcı verisi içermez)
  const ICON = Object.freeze({
    up: '<svg viewBox="0 0 24 24"><path d="M6 15l6-6 6 6"/></svg>',
    down: '<svg viewBox="0 0 24 24"><path d="M6 9l6 6 6-6"/></svg>',
    trash: '<svg viewBox="0 0 24 24"><path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"/></svg>',
  });

  /** Sunucudaki label_key ile aynı: büyük/küçük harf ve Türkçe İ/ı farkı yok sayılır. */
  function labelKey(label) {
    return String(label || "").replace(/İ/g, "i").replace(/I/g, "ı").toLowerCase().trim().replace(/\s+/g, " ");
  }

  function unusedSuggestions() {
    const used = new Set(products.map((p) => labelKey(p.label)));
    return suggestedLabels.filter((l) => !used.has(labelKey(l)));
  }

  /** Yeni ürün için boş bir ad: önce önerilerden, yoksa "YENİ ÜRÜN 2" gibi. */
  function nextLabel() {
    const free = unusedSuggestions();
    if (free.length) return free[0];
    const used = new Set(products.map((p) => labelKey(p.label)));
    let n = 1;
    while (used.has(labelKey("YENİ ÜRÜN" + (n > 1 ? " " + n : "")))) n += 1;
    return "YENİ ÜRÜN" + (n > 1 ? " " + n : "");
  }

  function labelProblem(index, label) {
    if (!label.trim()) return "Ad boş olamaz";
    const key = labelKey(label);
    if (products.some((p, i) => i !== index && labelKey(p.label) === key)) return "Bu ad zaten kullanılıyor";
    return "";
  }

  /** Çarpan (1.02) <-> kâr yüzdesi (2) */
  function toPercent(multiplier) { return Math.round((multiplier - 1) * 100 * 10000) / 10000; }
  function toMultiplier(percent) { return Math.round((1 + percent / 100) * 1000000) / 1000000; }

  async function api(method, url, body) {
    // location.origin şifre içermez; adres çubuğunda kullanıcı:şifre@ olsa da çalışır
    const res = await fetch(new URL(url, location.origin), {
      method,
      headers: body ? { "Content-Type": "application/json" } : {},
      body: body ? JSON.stringify(body) : undefined,
      credentials: "same-origin",
    });
    let json = null;
    try { json = await res.json(); } catch (e) { /* boş gövde */ }
    if (!res.ok) throw new Error(describeError(res.status, json));
    return json.data;
  }

  function describeError(status, json) {
    if (status === 401) return "Oturum düştü, sayfayı yenileyip şifreyi tekrar girin.";
    if (json && Array.isArray(json.detail)) {
      return json.detail.map((d) => {
        const row = d.loc && typeof d.loc[2] === "number" ? (d.loc[2] + 1) + ". satır: " : "";
        return row + (d.loc ? d.loc[d.loc.length - 1] : "") + " — " + d.msg;
      }).join(" | ");
    }
    if (json && json.detail) return String(json.detail);
    return "Sunucu hatası (" + status + ")";
  }

  // ---------- Geri bildirim ----------

  function toast(text, kind) {
    toastEl.textContent = text;
    toastEl.className = "toast show " + (kind || "ok");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { toastEl.className = "toast " + (kind || "ok"); }, kind === "error" ? 7000 : 3000);
  }

  /** Ürünler veya ayarlar (admin-settings.js) değiştiyse kaydet çubuğu sarı olur. */
  function anyDirty() {
    return dirty || Boolean(window.AdminSettings && window.AdminSettings.isDirty());
  }

  function refreshSaveBar() {
    const value = anyDirty();
    saveBtn.disabled = !value;
    reloadBtn.disabled = !value;
    savebar.classList.toggle("dirty", value);
    messageEl.textContent = value ? "Kaydedilmemiş değişiklikler var" : "Tüm değişiklikler kayıtlı";
  }

  function setDirty(value) {
    dirty = value;
    refreshSaveBar();
    updateVisibleStat();
  }

  function updateVisibleStat() {
    statVisible.textContent = products.filter((p) => p.visible).length + " / " + products.length;
  }

  function fmtNum(n) { return n === null || n === undefined ? "—" : fmt.format(n); }

  // ---------- Form öğeleri ----------

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function input(type, value, onChange, extra) {
    const node = document.createElement("input");
    node.type = type;
    if (type === "checkbox") node.checked = Boolean(value);
    else node.value = value === null || value === undefined ? "" : value;
    Object.assign(node, extra || {});
    node.addEventListener(type === "checkbox" ? "change" : "input", () => onChange(node));
    return node;
  }

  /** Giriş kutusunun sağına birim (%, ₺) yazar. */
  function affix(inputEl, unit) {
    const wrap = el("span", "affix");
    wrap.append(inputEl, el("em", "", unit));
    return wrap;
  }

  function select(className, options, current, onChange) {
    const sel = el("select", className);
    options.forEach((o) => {
      const opt = el("option", "", o.text);
      opt.value = o.value;
      opt.disabled = Boolean(o.disabled);
      sel.appendChild(opt);
    });
    sel.value = current;
    sel.addEventListener("change", () => onChange(sel.value));
    return sel;
  }

  function codeSelect(current, onChange) {
    const opts = [{ value: "", text: "— kaynak seçin —" }].concat(
      codes.map((c) => ({ value: c.code, text: c.code + "  —  A " + fmtNum(c.alis) + " / S " + fmtNum(c.satis) }))
    );
    if (current && !codes.some((c) => c.code === current)) {
      opts.push({ value: current, text: current + "  (şu an veride yok)" });
    }
    return select("code", opts, current || "", onChange);
  }

  /** Serbest ad kutusu: yazarken öneriler çıkar, çıkınca BÜYÜK HARFE çevrilir. */
  function labelInput(index, current) {
    const node = input("text", current, (el) => {
      const problem = labelProblem(index, el.value);
      el.classList.toggle("invalid", Boolean(problem));
      el.title = problem;
      update(index, { label: el.value });
    }, { className: "label", maxLength: MAX_LABEL, placeholder: "Ürün adı", spellcheck: false });
    node.setAttribute("list", "label-suggestions");
    node.addEventListener("change", () => {
      const clean = node.value.trim().replace(/\s+/g, " ").toLocaleUpperCase("tr-TR");
      node.value = clean;
      update(index, { label: clean });
    });
    const problem = labelProblem(index, current);
    node.classList.toggle("invalid", Boolean(problem));
    node.title = problem;
    return node;
  }

  /** İkon seçimi + küçük önizleme ("Otomatik" = ada göre varsayılan). */
  function iconPicker(index, current) {
    const wrap = el("span", "icon-pick");
    const thumb = el("img", "icon-thumb");
    thumb.alt = "";
    if (current) thumb.src = PHOTO_DIR + current;
    const opts = [{ value: "", text: "Otomatik" }].concat(
      iconFiles.map((f) => ({ value: f, text: f.replace(/\.png$/, "") })));
    const sel = select("icon-sel", opts, current || "", (v) => {
      update(index, { icon: v || null });
      if (v) thumb.src = PHOTO_DIR + v;
    });
    wrap.append(thumb, sel);
    return wrap;
  }

  function renderSuggestions() {
    const list = document.getElementById("label-suggestions");
    list.replaceChildren(...suggestedLabels.map((name) => {
      const opt = document.createElement("option");
      opt.value = name;
      return opt;
    }));
  }

  function iconButton(icon, title, onClick, disabled, extraClass) {
    const b = el("button", "icon-btn" + (extraClass ? " " + extraClass : ""));
    b.type = "button";
    b.title = title;
    b.setAttribute("aria-label", title);
    b.innerHTML = ICON[icon]; // sabit ikon
    b.disabled = Boolean(disabled);
    b.addEventListener("click", onClick);
    return b;
  }

  function cell(child, className) {
    const td = el("td", className);
    if (child instanceof Node) td.appendChild(child);
    else if (child !== undefined) td.textContent = child;
    return td;
  }

  // ---------- Değer işleyicileri ----------

  function parseNumber(raw) {
    const text = raw.trim().replace(",", ".");
    const n = Number(text);
    return { empty: text === "", valid: text !== "" && Number.isFinite(n), value: n };
  }

  function percentHandler(index) {
    return function (node) {
      const p = parseNumber(node.value);
      const valid = p.valid && p.value > -100;
      node.classList.toggle("invalid", !valid);
      if (valid) update(index, { multiplier: toMultiplier(p.value) });
    };
  }

  /** Milyem: boş = kaynak fiyat; dolu = gram has × milyem (0'dan büyük, en çok 100). */
  function milyemHandler(index, tr) {
    return function (node) {
      const p = parseNumber(node.value);
      const valid = p.empty || (p.valid && p.value > 0 && p.value <= 100);
      node.classList.toggle("invalid", !valid);
      if (!valid) return;
      tr.classList.toggle("uses-milyem", !p.empty);
      update(index, { milyem: p.empty ? null : p.value });
    };
  }

  function numberHandler(index, key, allowEmpty) {
    return function (node) {
      const p = parseNumber(node.value);
      if (p.empty && allowEmpty) { node.classList.remove("invalid"); return update(index, { [key]: null }); }
      node.classList.toggle("invalid", !p.valid);
      if (p.valid) update(index, { [key]: p.value });
    };
  }

  function update(index, patch) {
    products = products.map((p, i) => (i === index ? Object.assign({}, p, patch) : p));
    setDirty(true);
    schedulePreview();
  }

  function move(index, delta) {
    const target = index + delta;
    if (target < 0 || target >= products.length) return;
    const copy = products.slice();
    [copy[index], copy[target]] = [copy[target], copy[index]];
    products = copy;
    setDirty(true);
    render();
  }

  function remove(index) {
    if (!confirm('"' + products[index].label + '" listeden silinsin mi?')) return;
    products = products.filter((_, i) => i !== index);
    setDirty(true);
    render();
  }

  // ---------- Tablo ----------

  function buildRow(p, i) {
    const tr = el("tr", p.visible ? "" : "hidden-row");
    tr.classList.toggle("uses-milyem", p.milyem != null);

    const order = el("span", "order");
    order.append(
      iconButton("up", "Yukarı taşı", () => move(i, -1), i === 0),
      iconButton("down", "Aşağı taşı", () => move(i, 1), i === products.length - 1)
    );

    const source = el("span", "source");
    source.append(
      codeSelect(p.source_code, (v) => update(i, { source_code: v })),
      select("field-sel", [{ value: "satis", text: "Satış" }, { value: "alis", text: "Alış" }], p.field,
        (v) => update(i, { field: v }))
    );

    const visible = input("checkbox", p.visible, (node) => {
      update(i, { visible: node.checked });
      tr.classList.toggle("hidden-row", !node.checked);
    }, { className: "switch", title: "TV ekranında göster" });

    const result = el("span", "result-chip");
    result.append(el("span", "value", "…"), el("small", "delta", ""));

    tr.append(
      cell(order),
      cell(labelInput(i, p.label)),
      cell(iconPicker(i, p.icon)),
      cell(source),
      cell(input("number", p.milyem, milyemHandler(i, tr), { step: "0.001", min: "0", placeholder: "—", className: "milyem",
        title: "Boş: Haremaltın fiyatı. Dolu: Gram has × milyem (örn. 1,64)" })),
      cell(affix(input("number", toPercent(p.multiplier), percentHandler(i), { step: "0.1", title: "Örn: 2 yazarsanız %2 kâr eklenir" }), "%")),
      cell(affix(input("number", p.add, numberHandler(i, "add"), { step: "1" }), "₺")),
      cell(affix(input("number", p.round_to, numberHandler(i, "round_to"), { step: "1", min: "0" }), "₺")),
      cell(affix(input("number", p.manual_price, numberHandler(i, "manual_price", true), { step: "1", min: "0", placeholder: "otomatik", className: "manual" }), "₺")),
      cell("…", "num raw"),
      cell(result, "num result"),
      cell(visible, "center keep"),
      cell(iconButton("trash", "Ürünü sil", () => remove(i), false, "danger"), "keep")
    );
    return tr;
  }

  function render() {
    tbody.replaceChildren(...products.map(buildRow));
    addBtn.disabled = products.length >= maxProducts;
    addBtn.title = addBtn.disabled ? "Ekranda en fazla " + maxProducts + " ürün gösterilebilir" : "";
    updateVisibleStat();
    schedulePreview(0);
  }

  // ---------- Önizleme ----------

  function schedulePreview(delay) {
    clearTimeout(previewTimer);
    previewTimer = setTimeout(runPreview, delay === undefined ? 300 : delay);
  }

  /** Kaynaktaki satış fiyatı (zararına satış uyarısı için). */
  function sourceSatis(index) {
    const p = products[index];
    const c = p && codes.find((x) => x.code === p.source_code);
    return c && typeof c.satis === "number" ? c.satis : null;
  }

  function showResult(tr, row, index) {
    const thumb = tr.querySelector(".icon-thumb");
    if (thumb && row.icon && !thumb.getAttribute("src")?.endsWith(row.icon)) thumb.src = PHOTO_DIR + row.icon;
    tr.querySelector(".raw").textContent = fmtNum(row.raw);
    const resCell = tr.querySelector(".result");
    resCell.querySelector(".value").textContent = fmtNum(row.price);
    resCell.classList.toggle("missing", row.price === null);
    const delta = resCell.querySelector(".delta");
    const diff = row.price !== null && row.raw !== null ? row.price - row.raw : null;
    if (diff === null || Math.abs(diff) < 0.005) {
      delta.textContent = "";
      delta.className = "delta";
    } else {
      delta.textContent = (diff > 0 ? "+" : "−") + fmtNum(Math.abs(diff)) + " ₺";
      delta.className = "delta " + (diff > 0 ? "up" : "down");
    }
    // Ekrandaki fiyat kaynağın satış fiyatının altındaysa uyar (elle fiyat hariç değil: o da kontrol edilir)
    const satis = sourceSatis(index);
    // Yuvarlamanın yarattığı küçük farkı (en çok adımın yarısı) uyarı sayma
    const tolerance = Math.max((products[index] && products[index].round_to) || 0, 1) / 2 + 0.01;
    const below = row.price !== null && satis !== null && row.price < satis - tolerance;
    tr.classList.toggle("below-source", below);
    resCell.title = below ? "Dikkat: Haremaltın satış fiyatının (" + fmtNum(satis) + " ₺) altında" : "";
    if (below) {
      delta.textContent = "satışın altında!";
      delta.className = "delta warn";
    }
  }

  async function runPreview() {
    try {
      const rows = await api("POST", "/api/admin/preview", { products: products });
      rows.forEach((r, i) => { if (tbody.children[i]) showResult(tbody.children[i], r, i); });
    } catch (err) {
      // Doğrulanmamış bir alan varsa önizleme yapılamaz; kaydetmede detaylı hata gösterilir.
      tbody.querySelectorAll(".result .value").forEach((c) => { c.textContent = "?"; });
    }
  }

  // ---------- Toplu uygulama ----------

  function applyBulk(event) {
    event.preventDefault();
    const percentEl = document.getElementById("bulk-percent");
    const roundEl = document.getElementById("bulk-round");
    const percent = parseNumber(percentEl.value);
    const round = parseNumber(roundEl.value);
    const percentOk = percent.empty || (percent.valid && percent.value > -100);
    const roundOk = round.empty || (round.valid && round.value >= 0);
    percentEl.classList.toggle("invalid", !percentOk);
    roundEl.classList.toggle("invalid", !roundOk);
    if (!percentOk || !roundOk) return toast("Geçerli bir sayı yazın.", "error");
    if (percent.empty && round.empty) return toast("Önce kâr % veya yuvarlama değeri yazın.", "error");

    const patch = Object.assign({},
      percent.empty ? {} : { multiplier: toMultiplier(percent.value) },
      round.empty ? {} : { round_to: round.value });
    products = products.map((p) => Object.assign({}, p, patch));
    setDirty(true);
    render();
    percentEl.value = "";
    roundEl.value = "";
    toast(products.length + " ürüne uygulandı. Ekrana göndermek için Kaydet'e basın.", "ok");
  }

  // ---------- Durum ----------

  function setBadge(info) {
    const label = badge.querySelector("b");
    if (info.mock) {
      badge.className = "status-pill mock"; label.textContent = "Test verisi";
      statSource.textContent = "Test verisi"; statSource.className = "";
      statSourceSub.textContent = "MOCK modu açık";
    } else if (info.online) {
      badge.className = "status-pill online"; label.textContent = "Canlı · bağlı";
      statSource.textContent = "Bağlı"; statSource.className = "ok";
      statSourceSub.textContent = "Haremaltın canlı yayın";
    } else {
      badge.className = "status-pill offline"; label.textContent = "Bağlantı yok";
      statSource.textContent = "Bağlantı yok"; statSource.className = "bad";
      statSourceSub.textContent = info.last_error || "Son fiyatlar ekranda kalıyor";
    }
  }

  // ---------- Yükleme / kaydetme ----------

  async function loadAll() {
    try {
      const [productData, codeData, iconData] = await Promise.all([
        api("GET", "/api/admin/products"),
        api("GET", "/api/admin/codes"),
        api("GET", "/api/admin/icons"),
      ]);
      products = productData.products;
      suggestedLabels = productData.suggested_labels || [];
      maxProducts = productData.max_products || maxProducts;
      codes = codeData;
      iconFiles = iconData || [];
      renderSuggestions();
      setBadge(productData);
      setDirty(false);
      render();
      if (!codes.length) toast("Kaynaktan henüz veri gelmedi; kod listesi boş.", "error");
    } catch (err) {
      toast("Yüklenemedi: " + err.message, "error");
    }
  }

  async function save() {
    const bad = products.map((p, i) => [i, labelProblem(i, p.label)]).find(([, msg]) => msg);
    if (bad) {
      toast((bad[0] + 1) + ". satır: " + bad[1], "error");
      const field = tbody.children[bad[0]] && tbody.children[bad[0]].querySelector("input.label");
      if (field) field.focus();
      return;
    }
    const settingsModule = window.AdminSettings;
    if (settingsModule && settingsModule.isDirty() && !settingsModule.validate()) return;
    saveBtn.disabled = true;
    saveBtn.textContent = "Kaydediliyor…";
    try {
      if (dirty) {
        await api("PUT", "/api/admin/products", { products: products });
        setDirty(false);
      }
      if (settingsModule && settingsModule.isDirty()) await settingsModule.save();
      refreshSaveBar();
      toast("Kaydedildi. TV ekranı güncellendi.", "ok");
    } catch (err) {
      saveBtn.disabled = false;
      toast("Kaydedilemedi: " + err.message, "error");
    } finally {
      saveBtn.textContent = "Kaydet";
    }
  }

  document.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
      e.preventDefault();
      if (anyDirty()) save();
    }
  });

  addBtn.addEventListener("click", () => {
    if (products.length >= maxProducts) return;
    products = products.concat([Object.assign({}, EMPTY_PRODUCT, { label: nextLabel() })]);
    setDirty(true);
    render();
    // Yeni satırın ad kutusuna geç: adı hemen yazılabilsin
    const last = tbody.lastElementChild;
    const name = last && last.querySelector("input.label");
    if (name) { name.focus(); name.select(); last.scrollIntoView({ block: "center", behavior: "smooth" }); }
  });
  reloadBtn.addEventListener("click", () => {
    if (!anyDirty() || !confirm("Kaydedilmemiş değişiklikler silinsin mi?")) return;
    loadAll();
    if (window.AdminSettings) window.AdminSettings.reload();
  });
  saveBtn.addEventListener("click", save);
  document.getElementById("bulk-form").addEventListener("submit", applyBulk);
  window.addEventListener("beforeunload", (e) => { if (anyDirty()) { e.preventDefault(); e.returnValue = ""; } });

  // Ham fiyatları ve bağlantı durumunu arada bir tazele (düzenlemeyi bozmadan)
  setInterval(async () => {
    try {
      codes = await api("GET", "/api/admin/codes");
      const info = await api("GET", "/api/admin/products");
      setBadge(info);
      schedulePreview(0);
    } catch (e) { /* bir sonraki turda tekrar dener */ }
  }, 15000);

  // Ayar modülü (admin-settings.js) için ortak yardımcılar
  window.AdminCore = Object.freeze({
    api, toast, el, fmtNum, refreshSaveBar,
    onPublished: () => schedulePreview(0),  // ekran güncellenince "Ekranda" sütunu da tazelensin
  });

  loadAll();
})();
