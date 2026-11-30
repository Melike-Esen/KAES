/* Yönetim paneli – fiyat geçmişi: her ürünün günlük ortalama net fiyatı, Excel'e aktarma. */
(function () {
  "use strict";

  const core = window.AdminCore;
  const $ = (id) => document.getElementById(id);
  const RANGES = [7, 30, 90];
  const dayFormat = new Intl.DateTimeFormat("tr-TR", { day: "2-digit", month: "2-digit", year: "numeric" });
  const weekdayFormat = new Intl.DateTimeFormat("tr-TR", { weekday: "long" });
  const whole = new Intl.NumberFormat("tr-TR", { maximumFractionDigits: 0 });
  const twoDigits = new Intl.NumberFormat("tr-TR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

  let range = 30;
  let detailed = false;

  function el(tag, className, text) { return core.el(tag, className, text); }

  function todayIso() {
    const d = new Date();
    return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
  }

  /** Ortalama + (ayrıntılıysa) en düşük/en yüksek; üzerine gelince açılış/kapanış da görünür. */
  function statCell(stat, fmt) {
    const td = el("td", "num");
    if (!stat) { td.textContent = "—"; return td; }
    td.appendChild(el("b", "", fmt.format(stat.average)));
    td.title = "En düşük " + fmt.format(stat.low) + " · En yüksek " + fmt.format(stat.high) +
      " · Açılış " + fmt.format(stat.first) + " · Kapanış " + fmt.format(stat.last) + " · " + stat.count + " ölçüm";
    if (detailed) td.appendChild(el("small", "range", "↓" + fmt.format(stat.low) + "  ↑" + fmt.format(stat.high)));
    return td;
  }

  function render(data) {
    const head = el("tr");
    head.append(el("th", "", "Tarih"), el("th", "num", "Gram has (kaynak)"));
    data.labels.forEach((label) => head.appendChild(el("th", "num", label)));
    $("history-head").replaceChildren(head);

    const today = todayIso();
    const rows = data.days.map((day) => {
      const tr = el("tr", day.date === today ? "today" : "");
      const d = new Date(day.date + "T12:00:00");
      const dateCell = el("td", "date-cell");
      dateCell.append(el("b", "", dayFormat.format(d)),
        el("small", "", day.date === today ? "Bugün (devam ediyor)" : weekdayFormat.format(d)));
      tr.append(dateCell, statCell(day.has, twoDigits));
      data.labels.forEach((label) => tr.appendChild(statCell(day.products[label], whole)));
      return tr;
    });
    $("history-body").replaceChildren(...rows);
    $("history-empty").hidden = rows.length > 0;
    $("history-table").hidden = rows.length === 0;
  }

  async function load() {
    try {
      render(await core.api("GET", "/api/admin/history?days=" + range));
    } catch (err) {
      core.toast("Fiyat geçmişi yüklenemedi: " + err.message, "error");
    }
  }

  function renderRanges() {
    $("history-ranges").replaceChildren(...RANGES.map((days) => {
      const b = el("button", "chip" + (days === range ? " active" : ""), "Son " + days + " gün");
      b.type = "button";
      b.addEventListener("click", () => { range = days; renderRanges(); load(); });
      return b;
    }));
    $("history-export").href = "/api/admin/history.csv?days=" + range;
  }

  $("history-detailed").addEventListener("change", (e) => { detailed = e.target.checked; load(); });

  renderRanges();
  load();
  setInterval(load, 300000); // 5 dakikada bir tazele (bugünün ortalaması değişir)
})();
