const FX_RATES = { EUR: 1.0, USD: 0.92, CHF: 1.06, GBP: 1.19, DKK: 0.134 };

const state = {
  tab: "dashboard",
  overview: null,
  assets: [],
  dividends: [],
  depots: [],
  brokers: [],
  newsSources: [],
  newsItems: [],
  settings: {},
};

function showToast(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => el.classList.add("hidden"), 2500);
}

function setActiveTab(tabName) {
  state.tab = tabName;
  document.querySelectorAll(".nav-item").forEach((b) => {
    b.classList.toggle("active", b.dataset.tab === tabName);
  });
  document.querySelectorAll(".view-panel").forEach((p) => {
    p.classList.toggle("active", p.id === `tab-${tabName}`);
  });
  if (tabName === "news" && !state.newsItems.length) {
    loadNewsFeed();
  }
}

function closeAllMenus() {
  document.querySelectorAll(".menu-dropdown").forEach((m) => m.classList.remove("open"));
  document.querySelectorAll(".menu-trigger").forEach((t) => t.classList.remove("open"));
}

function initMenubar() {
  document.querySelectorAll(".menu-trigger").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      const target = document.getElementById(`menu-${btn.dataset.menu}`);
      const wasOpen = target.classList.contains("open");
      closeAllMenus();
      if (!wasOpen) {
        target.classList.add("open");
        btn.classList.add("open");
      }
    });
  });

  document.addEventListener("click", () => closeAllMenus());

  document.querySelectorAll(".menu-action").forEach((actBtn) => {
    actBtn.addEventListener("click", async () => {
      closeAllMenus();
      const nav = actBtn.dataset.nav;
      const act = actBtn.dataset.act;
      if (nav) {
        setActiveTab(nav);
        return;
      }
      if (act === "refresh") {
        await refreshAll();
        showToast("Daten neu geladen");
      } else if (act === "jump-booking") {
        setActiveTab("dividends");
        document.getElementById("div-ticker").focus();
      } else if (act === "jump-settings") {
        setActiveTab("settings");
      } else if (act === "toggle-theme") {
        const toggle = document.getElementById("toggle-dark-mode");
        toggle.checked = !toggle.checked;
        toggle.dispatchEvent(new Event("change"));
      } else if (act === "open-calc") {
        document.getElementById("calc-modal").classList.remove("hidden");
      } else if (act === "focus-fx") {
        document.getElementById("fx-amount").focus();
      }
    });
  });
}

function initThemeToggle() {
  const toggle = document.getElementById("toggle-dark-mode");
  const statusTheme = document.getElementById("status-theme");
  const saved = localStorage.getItem("donovia_theme") || "light";

  function applyTheme(mode) {
    const isDark = mode === "dark";
    document.documentElement.setAttribute("data-theme", isDark ? "dark" : "light");
    toggle.checked = isDark;
    statusTheme.textContent = isDark ? "Theme: Dunkel (Hebel aktiv)" : "Theme: Hell (Standard)";
    localStorage.setItem("donovia_theme", isDark ? "dark" : "light");
  }

  applyTheme(saved);
  toggle.addEventListener("change", () => applyTheme(toggle.checked ? "dark" : "light"));
}

function updateFxCalculator() {
  const amount = parseFloat(document.getElementById("fx-amount").value) || 0;
  const from = document.getElementById("fx-from").value;
  const rate = FX_RATES[from] || 1;
  const eur = (amount * rate).toFixed(2).replace(".", ",");
  document.getElementById("fx-result").textContent = `In EUR: ${eur} EUR`;
}

function updateModalCalc() {
  const gross = parseFloat(document.getElementById("calc-gross").value) || 0;
  const taxRate = parseFloat(document.getElementById("calc-tax-rate").value) || 0;
  const fx = parseFloat(document.getElementById("calc-fx").value) || 1;
  const tax = gross * (taxRate / 100);
  const netLocal = gross - tax;
  const netEur = netLocal * fx;
  document.getElementById("calc-output").textContent =
    `Steuer: ${tax.toFixed(2)} | Netto lokal: ${netLocal.toFixed(2)} | Netto EUR: ${netEur.toFixed(2)} EUR`;
}

async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) throw new Error(`${path} -> HTTP ${res.status}`);
  return res.json();
}

function divNetEur(d) {
  if (d.net_eur != null && Number(d.net_eur) !== 0) return Number(d.net_eur);
  if (d.computed_net_eur != null) return Number(d.computed_net_eur);
  const gross = Number(d.gross_amount || 0);
  const tax = Number(d.tax_total || 0);
  const fx = Number(d.fx_to_eur || 1);
  return (gross - tax) * fx;
}

function openExternalNews(url) {
  if (!url) return;
  window.open(url, "_blank", "noopener,noreferrer");
}

function renderDashboard() {
  const ov = state.overview || {};
  const kpis = ov.kpis || {};

  const realizedNet = Number(kpis.realized_net_eur ?? 0);
  const realizedGross = Number(kpis.realized_gross_eur ?? 0);
  const projAnnualNet = Number(kpis.projected_annual_net_eur ?? 0);
  const portfolioVal = Number(kpis.portfolio_value_eur ?? 0);
  const investedVal = Number(kpis.invested_eur ?? 0);
  const totalTaxes = state.dividends.reduce((acc, d) => acc + Number(d.tax_total || 0), 0);
  const plannedNet = state.dividends
    .filter((d) => String(d.status || "").toLowerCase() !== "erhalten" && String(d.status || "").toLowerCase() !== "ausgezahlt")
    .reduce((acc, d) => acc + divNetEur(d), 0);

  document.getElementById("kpi-strip").textContent =
    `Erhalten (Netto): ${realizedNet.toFixed(2)} EUR | Geplant (Netto): ${plannedNet.toFixed(2)} EUR | Brutto: ${realizedGross.toFixed(2)} EUR | Steuern: ${totalTaxes.toFixed(2)} EUR | Prognose/J: ${projAnnualNet.toFixed(2)} EUR | Depotwert: ${portfolioVal.toFixed(2)} EUR`;

  document.getElementById("status-totals").textContent =
    `Erhalten: ${realizedNet.toFixed(2)} EUR | Geplant: ${plannedNet.toFixed(2)} EUR`;

  const months = ov.months || [];
  const maxM = Math.max(1, ...months.map((m) => Number(m.amount_eur || 0)));
  document.getElementById("chart-monthly").innerHTML = months.length
    ? months
        .map((m) => {
          const val = Number(m.amount_eur || 0);
          const pct = Math.min(100, Math.round((val / maxM) * 100));
          return `<div class="bar-row"><span>${m.label || m.month || ""}</span><div class="bar-track"><div class="bar-fill" style="width:${pct}%"></div></div><span>${val.toFixed(2)} €</span></div>`;
        })
        .join("")
    : "<div class='info-text'>Keine Monatsdaten vorhanden.</div>";

  const brokerTotals = new Map();
  for (const d of state.dividends) {
    const key = d.broker || d.depot_name || "Ohne Zuordnung";
    brokerTotals.set(key, (brokerTotals.get(key) || 0) + divNetEur(d));
  }
  const byBroker = Array.from(brokerTotals.entries()).map(([broker, net_eur]) => ({ broker, net_eur }));
  const maxB = Math.max(1, ...byBroker.map((b) => b.net_eur));
  document.getElementById("chart-depots").innerHTML = byBroker.length
    ? byBroker
        .map((b) => {
          const pct = Math.min(100, Math.round((b.net_eur / maxB) * 100));
          return `<div class="bar-row"><span>${b.broker}</span><div class="bar-track"><div class="bar-fill depot" style="width:${pct}%"></div></div><span>${b.net_eur.toFixed(2)} €</span></div>`;
        })
        .join("")
    : "<div class='info-text'>Keine Broker-Daten vorhanden.</div>";

  const nextDiv =
    state.dividends.find((d) => String(d.status || "").toLowerCase() === "geplant") || state.dividends[0];
  document.getElementById("next-event-box").textContent = nextDiv
    ? `Wertpapier: ${nextDiv.asset_name || "-"} (${nextDiv.ticker || ""})\nZahltag: ${nextDiv.pay_date || "-"}\nEx-Tag: ${nextDiv.ex_date || "-"}\nStatus: ${nextDiv.status || "-"}\nNetto EUR: ${divNetEur(nextDiv).toFixed(2)} EUR\nJahresprognose: ${projAnnualNet.toFixed(2)} EUR`
    : "Keine Dividendenbuchungen eingetragen.";

  document.getElementById("calendar-list").innerHTML = renderSimpleTable(
    ["Zahltag", "Ex-Tag", "Ticker", "Wertpapier", "Rhythmus", "Status", "Netto EUR"],
    state.dividends.map((d) => [
      d.pay_date,
      d.ex_date,
      d.ticker,
      d.asset_name,
      d.frequency,
      d.status,
      divNetEur(d).toFixed(2),
    ])
  );

  const taxRate = realizedGross > 0 ? ((totalTaxes / realizedGross) * 100).toFixed(1) : "0.0";
  const gainEur = portfolioVal - investedVal;
  document.getElementById("analytics-cards").innerHTML = [
    ["Depotwert", `${portfolioVal.toFixed(2)} EUR`],
    ["Investiert", `${investedVal.toFixed(2)} EUR`],
    ["Buchgewinn", `${gainEur.toFixed(2)} EUR`],
    ["Erhalten (Netto)", `${realizedNet.toFixed(2)} EUR`],
    ["Geplant (Netto)", `${plannedNet.toFixed(2)} EUR`],
    ["Steuerquote (Ist)", `${taxRate} %`],
  ]
    .map(([lbl, val]) => `<div class="stat-tile"><div class="stat-label">${lbl}</div><div class="stat-val">${val}</div></div>`)
    .join("");

  const maxA = Math.max(1, portfolioVal, investedVal, projAnnualNet);
  document.getElementById("analytics-chart").innerHTML = [
    ["Depotwert", portfolioVal, "depot"],
    ["Investiert", investedVal, ""],
    ["Jahresprognose", projAnnualNet, "amber"],
  ]
    .map(([lbl, val, cls]) => {
      const pct = Math.min(100, Math.round((val / maxA) * 100));
      return `<div class="bar-row"><span>${lbl}</span><div class="bar-track"><div class="bar-fill ${cls}" style="width:${pct}%"></div></div><span>${val.toFixed(2)} €</span></div>`;
    })
    .join("");
}

function renderSimpleTable(headers, rows) {
  if (!rows.length) return "<div class='info-text'>Keine Einträge vorhanden.</div>";
  const ths = headers.map((h) => `<th>${h}</th>`).join("");
  const trs = rows
    .map((r) => `<tr>${r.map((c) => `<td>${c ?? ""}</td>`).join("")}</tr>`)
    .join("");
  return `<table class="data-table"><thead><tr>${ths}</tr></thead><tbody>${trs}</tbody></table>`;
}

function renderDividendsTable() {
  const statusFilter = document.getElementById("filter-status").value.trim().toLowerCase();
  const q = document.getElementById("filter-query").value.trim().toLowerCase();

  const filtered = state.dividends.filter((d) => {
    const matchStatus = !statusFilter || String(d.status || "").toLowerCase() === statusFilter;
    const hay = `${d.ticker || ""} ${d.asset_name || ""} ${d.broker || ""} ${d.depot_name || ""}`.toLowerCase();
    const matchQ = !q || hay.includes(q);
    return matchStatus && matchQ;
  });

  const rowsHtml = filtered
    .map(
      (d) => `<tr data-id="${d.id}">
        <td>${d.id}</td>
        <td>${d.ticker || ""}</td>
        <td>${d.asset_name || ""}</td>
        <td>${d.frequency || ""}</td>
        <td>${d.ex_date || ""}</td>
        <td>${d.pay_date || ""}</td>
        <td>${d.status || ""}</td>
        <td>${Number(d.shares || 0).toFixed(2)}</td>
        <td>${Number(d.gross_amount || 0).toFixed(2)}</td>
        <td>${d.currency || "EUR"}</td>
        <td>${Number(d.tax_total || 0).toFixed(2)}</td>
        <td>${divNetEur(d).toFixed(2)}</td>
        <td>${d.broker || ""}</td>
        <td>${d.depot_name || ""}</td>
        <td><button type="button" class="btn-secondary btn-del-div" data-id="${d.id}">Löschen</button></td>
      </tr>`
    )
    .join("");

  document.getElementById("dividends-table-wrap").innerHTML = filtered.length
    ? `<table class="data-table"><thead><tr>
        <th>ID</th><th>Ticker</th><th>Wertpapier</th><th>Rhythmus</th><th>Ex-Tag</th><th>Zahltag</th>
        <th>Status</th><th>Stück</th><th>Brutto</th><th>Währ.</th><th>Steuern</th><th>Netto EUR</th>
        <th>Broker</th><th>Depot</th><th>Aktion</th>
      </tr></thead><tbody>${rowsHtml}</tbody></table>`
    : "<div class='info-text'>Keine passenden Dividendenbuchungen gefunden.</div>";

  document.querySelectorAll(".btn-del-div").forEach((btn) => {
    btn.addEventListener("click", async (ev) => {
      ev.stopPropagation();
      await api(`/api/dividends/${btn.dataset.id}`, { method: "DELETE" });
      showToast("Buchung gelöscht");
      await refreshAll();
    });
  });
}

function renderFinderAndPortfolio() {
  const q = (document.getElementById("finder-search").value || "").trim().toLowerCase();
  const assets = state.assets.filter((a) =>
    `${a.ticker || ""} ${a.name || ""} ${a.isin || ""}`.toLowerCase().includes(q)
  );

  document.getElementById("finder-list").innerHTML = renderSimpleTable(
    ["Ticker", "Name", "ISIN", "Währung", "Kurs", "Rendite %", "Portfolio"],
    assets.map((a) => [
      a.ticker,
      a.name,
      a.isin,
      a.currency,
      Number(a.price || 0).toFixed(2),
      Number(a.yield_pct || 0).toFixed(2),
      a.in_portfolio ? "Ja" : "Nein",
    ])
  );

  const inPortfolio = state.assets.filter((a) => a.in_portfolio);
  document.getElementById("portfolio-list").innerHTML = renderSimpleTable(
    ["Ticker", "Name", "Stück", "Kaufkurs"],
    inPortfolio.map((a) => [a.ticker, a.name, a.shares, a.avg_buy_price])
  );

  document.getElementById("depot-list").innerHTML = renderSimpleTable(
    ["ID", "Depot"],
    state.depots.map((d) => [d.id, d.name])
  );

  document.getElementById("broker-list").innerHTML = renderSimpleTable(
    ["ID", "Broker"],
    state.brokers.map((b) => [b.id, b.name])
  );

  document.getElementById("news-list").innerHTML = renderSimpleTable(
    ["ID", "Quelle", "URL"],
    state.newsSources.map((n) => [n.id, n.name, n.url])
  );

  const sel = document.getElementById("news-filter-source");
  const curVal = sel.value;
  sel.innerHTML = `<option value="">Alle Quellen</option>` +
    state.newsSources.map((n) => `<option value="${n.name}">${n.name}</option>`).join("");
  sel.value = curVal;
}

function renderNewsFeed() {
  const wrap = document.getElementById("news-feed-list");
  if (!state.newsItems.length) {
    wrap.innerHTML = "<div class='info-text'>Keine Meldungen für diesen Filter gefunden.</div>";
    return;
  }
  wrap.innerHTML = state.newsItems
    .map(
      (it, idx) => `<article class="news-card" data-news-idx="${idx}">
        <div class="news-card-title">${it.title}</div>
        <div class="news-card-meta">${it.source || ""}${it.date ? " • " + it.date : ""}</div>
        ${it.summary ? `<div class="news-card-summary">${it.summary}</div>` : ""}
      </article>`
    )
    .join("");

  wrap.querySelectorAll(".news-card").forEach((card) => {
    card.addEventListener("click", () => {
      const item = state.newsItems[Number(card.dataset.newsIdx)];
      if (item && item.url) openExternalNews(item.url);
    });
  });
}

async function loadNewsFeed() {
  const q = encodeURIComponent(document.getElementById("news-filter-q").value.trim());
  const source = encodeURIComponent(document.getElementById("news-filter-source").value.trim());
  document.getElementById("news-feed-list").innerHTML = "<div class='info-text'>Lade aktuelle Meldungen…</div>";
  try {
    state.newsItems = await api(`/api/news-feed?q=${q}&source=${source}`);
    renderNewsFeed();
  } catch (err) {
    document.getElementById("news-feed-list").innerHTML = `<div class='info-text'>Fehler beim Laden: ${err.message}</div>`;
  }
}

function renderSettings() {
  const form = document.getElementById("settings-form");
  const entries = Object.entries(state.settings || {});
  if (!entries.length) {
    form.innerHTML = "<div class='info-text'>Keine Einstellungen geladen.</div>";
    return;
  }
  form.innerHTML = entries
    .map(
      ([k, v]) => `<label class="field-box">${k}<input data-setting-key="${k}" type="text" value="${String(v ?? "")}" /></label>`
    )
    .join("");
}

async function refreshAll() {
  const statusDb = document.getElementById("status-db");
  try {
    const [health, overview, assets, dividends, depots, brokers, newsSources, settings] = await Promise.all([
      api("/api/health"),
      api("/api/overview"),
      api("/api/assets"),
      api("/api/dividends"),
      api("/api/depots"),
      api("/api/brokers"),
      api("/api/news-sources"),
      api("/api/settings"),
    ]);

    state.overview = overview;
    state.assets = assets;
    state.dividends = dividends;
    state.depots = depots;
    state.brokers = brokers;
    state.newsSources = newsSources;
    state.settings = settings;

    statusDb.textContent = `DB verbunden (${health.db_path || "SQLite"})`;
    renderDashboard();
    renderDividendsTable();
    renderFinderAndPortfolio();
    renderSettings();
  } catch (err) {
    statusDb.textContent = `Verbindungshinweis: ${err.message}`;
  }
}

document.addEventListener("DOMContentLoaded", () => {
  initThemeToggle();
  initMenubar();
  updateFxCalculator();
  updateModalCalc();

  document.getElementById("nav").addEventListener("click", (e) => {
    const btn = e.target.closest(".nav-item");
    if (btn) setActiveTab(btn.dataset.tab);
  });

  document.getElementById("toolbar").addEventListener("click", (e) => {
    const btn = e.target.closest(".tool-btn[data-nav]");
    if (btn) setActiveTab(btn.dataset.nav);
  });

  document.getElementById("btn-refresh").addEventListener("click", async () => {
    await refreshAll();
    if (state.tab === "news") await loadNewsFeed();
    showToast("Daten aktualisiert");
  });

  document.getElementById("fx-amount").addEventListener("input", updateFxCalculator);
  document.getElementById("fx-from").addEventListener("change", updateFxCalculator);

  document.getElementById("btn-calc").addEventListener("click", () => {
    document.getElementById("calc-modal").classList.remove("hidden");
  });
  document.getElementById("btn-close-calc").addEventListener("click", () => {
    document.getElementById("calc-modal").classList.add("hidden");
  });
  ["calc-gross", "calc-tax-rate", "calc-fx"].forEach((id) => {
    document.getElementById(id).addEventListener("input", updateModalCalc);
  });

  document.getElementById("filter-status").addEventListener("change", renderDividendsTable);
  document.getElementById("filter-query").addEventListener("input", renderDividendsTable);
  document.getElementById("finder-search").addEventListener("input", renderFinderAndPortfolio);

  document.getElementById("btn-load-news").addEventListener("click", loadNewsFeed);
  document.getElementById("news-filter-q").addEventListener("input", renderNewsFeed);
  document.getElementById("news-filter-source").addEventListener("change", loadNewsFeed);

  document.getElementById("dividend-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const gross = parseFloat(document.getElementById("div-gross").value) || 0;
    const tax = parseFloat(document.getElementById("div-tax").value) || 0;
    const fx = parseFloat(document.getElementById("div-fx").value) || 1;
    const payload = {
      ticker: document.getElementById("div-ticker").value.trim(),
      asset_name: document.getElementById("div-name").value.trim(),
      frequency: document.getElementById("div-rhythm").value,
      ex_date: document.getElementById("div-ex-date").value || "",
      pay_date: document.getElementById("div-pay-date").value || "",
      status: document.getElementById("div-status").value,
      shares: parseFloat(document.getElementById("div-shares").value) || 0,
      gross_amount: gross,
      currency: document.getElementById("div-currency").value,
      fx_to_eur: fx,
      tax_total: tax,
      net_eur: (gross - tax) * fx,
      broker: document.getElementById("div-broker").value.trim(),
      depot_name: document.getElementById("div-depot").value.trim(),
    };
    await api("/api/dividends", { method: "POST", body: JSON.stringify(payload) });
    showToast("Dividendenbuchung gespeichert");
    e.target.reset();
    await refreshAll();
  });

  document.getElementById("btn-reset-div").addEventListener("click", () => {
    document.getElementById("dividend-form").reset();
  });

  document.getElementById("btn-add-depot").addEventListener("click", async () => {
    const name = document.getElementById("new-depot-name").value.trim();
    if (!name) return;
    await api("/api/depots", { method: "POST", body: JSON.stringify({ name }) });
    document.getElementById("new-depot-name").value = "";
    showToast("Depot angelegt");
    await refreshAll();
  });

  document.getElementById("btn-add-broker").addEventListener("click", async () => {
    const name = document.getElementById("new-broker-name").value.trim();
    if (!name) return;
    await api("/api/brokers", { method: "POST", body: JSON.stringify({ name }) });
    document.getElementById("new-broker-name").value = "";
    showToast("Broker angelegt");
    await refreshAll();
  });

  document.getElementById("btn-add-news").addEventListener("click", async () => {
    const name = document.getElementById("news-name").value.trim();
    const url = document.getElementById("news-url").value.trim();
    if (!name || !url) return;
    await api("/api/news-sources", { method: "POST", body: JSON.stringify({ name, url }) });
    document.getElementById("news-name").value = "";
    document.getElementById("news-url").value = "";
    showToast("News-Quelle gespeichert");
    await refreshAll();
    await loadNewsFeed();
  });

  document.getElementById("btn-save-settings").addEventListener("click", async () => {
    const updates = {};
    document.querySelectorAll("[data-setting-key]").forEach((inp) => {
      updates[inp.dataset.settingKey] = inp.value;
    });
    await api("/api/settings", { method: "PUT", body: JSON.stringify(updates) });
    showToast("Einstellungen gespeichert");
    await refreshAll();
  });

  refreshAll();
});


function bindBackgroundButtonsNow() {
const applyBtn = document.getElementById("btn-apply-bg");
const clearBtn = document.getElementById("btn-clear-bg");
const fileInp = document.getElementById("bg-image-file");

if (applyBtn && !applyBtn.dataset.boundBg) {
applyBtn.dataset.boundBg = "1";
applyBtn.addEventListener("click", () => {
  const urlVal = (document.getElementById("bg-image-url")?.value || "").trim();
  const alphaVal = parseFloat(document.getElementById("bg-card-alpha")?.value || "0.88");
  const strVal = parseFloat(document.getElementById("bg-overlay-strength")?.value || "0.35");

  if (urlVal) {
    localStorage.setItem("donovia_bg_url", urlVal);
  }
  if (!Number.isNaN(alphaVal)) {
    localStorage.setItem("donovia_card_alpha", String(alphaVal));
  }
  if (!Number.isNaN(strVal)) {
    localStorage.setItem("donovia_bg_strength", String(strVal));
  }
  if (typeof applyCustomBackground === "function") {
    applyCustomBackground();
  }
  const activeUrl = localStorage.getItem("donovia_bg_url") || "";
  showToast(activeUrl ? "Hintergrundbild übernommen" : "Deckkraft/Stärke übernommen (kein Bild gesetzt)");
});
}

if (clearBtn && !clearBtn.dataset.boundBg) {
clearBtn.dataset.boundBg = "1";
clearBtn.addEventListener("click", () => {
  localStorage.removeItem("donovia_bg_url");
  localStorage.setItem("donovia_card_alpha", "0.88");
  localStorage.setItem("donovia_bg_strength", "0.35");
  if (document.getElementById("bg-image-url")) document.getElementById("bg-image-url").value = "";
  if (document.getElementById("bg-image-file")) document.getElementById("bg-image-file").value = "";
  if (typeof applyCustomBackground === "function") applyCustomBackground();
  showToast("Hintergrund zurückgesetzt");
});
}

if (fileInp && !fileInp.dataset.boundBg) {
fileInp.dataset.boundBg = "1";
fileInp.addEventListener("change", () => {
  const file = fileInp.files && fileInp.files[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = () => {
    localStorage.setItem("donovia_bg_url", String(reader.result || ""));
    if (typeof applyCustomBackground === "function") applyCustomBackground();
    showToast("Bilddatei geladen & übernommen");
  };
  reader.readAsDataURL(file);
});
}
}

if (document.readyState === "loading") {
document.addEventListener("DOMContentLoaded", bindBackgroundButtonsNow);
} else {
bindBackgroundButtonsNow();
}


function applyCustomBackground() {
  const url = (localStorage.getItem("donovia_bg_url") || "").trim();
  const alpha = parseFloat(localStorage.getItem("donovia_card_alpha") || "0.84");
  const strength = parseFloat(localStorage.getItem("donovia_bg_strength") || "0.92");

  const root = document.documentElement;
  const safeAlpha = Number.isNaN(alpha) ? 0.84 : alpha;
  const safeStrength = Number.isNaN(strength) ? 0.92 : strength;
  root.style.setProperty("--card-alpha", String(safeAlpha));
  root.style.setProperty("--bg-custom-opacity", String(safeStrength));

  const img = document.getElementById("bg-wallpaper-img");
  if (img) {
    if (url) {
      img.src = url;
      img.classList.remove("hidden");
    } else {
      img.removeAttribute("src");
      img.classList.add("hidden");
    }
  }

  const urlInp = document.getElementById("bg-image-url");
  const alphaInp = document.getElementById("bg-card-alpha");
  const strInp = document.getElementById("bg-overlay-strength");
  if (urlInp && !url.startsWith("data:")) urlInp.value = url;
  if (alphaInp) alphaInp.value = String(safeAlpha);
  if (strInp) strInp.value = String(safeStrength);
}

function bindBackgroundButtonsNow() {
  applyCustomBackground();

  const applyBtn = document.getElementById("btn-apply-bg");
  const clearBtn = document.getElementById("btn-clear-bg");
  const fileInp = document.getElementById("bg-image-file");

  if (applyBtn && !applyBtn.dataset.boundImgBg) {
    applyBtn.dataset.boundImgBg = "1";
    applyBtn.addEventListener("click", () => {
      const urlVal = (document.getElementById("bg-image-url")?.value || "").trim();
      const alphaVal = parseFloat(document.getElementById("bg-card-alpha")?.value || "0.84");
      const strVal = parseFloat(document.getElementById("bg-overlay-strength")?.value || "0.92");

      if (urlVal) {
        localStorage.setItem("donovia_bg_url", urlVal);
      }
      if (!Number.isNaN(alphaVal)) {
        localStorage.setItem("donovia_card_alpha", String(alphaVal));
      }
      if (!Number.isNaN(strVal)) {
        localStorage.setItem("donovia_bg_strength", String(strVal));
      }
      applyCustomBackground();
      const active = localStorage.getItem("donovia_bg_url") || "";
      showToast(active ? "Hintergrundbild aktiv" : "Deckkraft aktualisiert (kein Bild gewählt)");
    });
  }

  if (clearBtn && !clearBtn.dataset.boundImgBg) {
    clearBtn.dataset.boundImgBg = "1";
    clearBtn.addEventListener("click", () => {
      localStorage.removeItem("donovia_bg_url");
      localStorage.setItem("donovia_card_alpha", "0.84");
      localStorage.setItem("donovia_bg_strength", "0.92");
      if (document.getElementById("bg-image-url")) document.getElementById("bg-image-url").value = "";
      if (document.getElementById("bg-image-file")) document.getElementById("bg-image-file").value = "";
      applyCustomBackground();
      showToast("Hintergrundbild entfernt");
    });
  }

  if (fileInp && !fileInp.dataset.boundImgBg) {
    fileInp.dataset.boundImgBg = "1";
    fileInp.addEventListener("change", () => {
      const file = fileInp.files && fileInp.files[0];
      if (!file) return;
      const reader = new FileReader();
      reader.onload = () => {
        localStorage.setItem("donovia_bg_url", String(reader.result || ""));
        applyCustomBackground();
        showToast(`Bild "${file.name}" als Hintergrund gesetzt`);
      };
      reader.readAsDataURL(file);
    });
  }
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", bindBackgroundButtonsNow);
} else {
  bindBackgroundButtonsNow();
}


function renderPieChart(containerId, entries) {
  const wrap = document.getElementById(containerId);
  if (!wrap) return;
  const total = entries.reduce((acc, e) => acc + Number(e.value || 0), 0);
  if (!entries.length || total <= 0) {
    wrap.innerHTML = "<div class='info-text'>Keine Daten für Kreisdiagramm.</div>";
    return;
  }

  const palette = ["#2563eb", "#16a34a", "#d97706", "#0891b2", "#7c3aed", "#db2777"];
  const r = 46;
  const cx = 62;
  const cy = 62;
  const circ = 2 * Math.PI * r;
  let offset = 0;

  const circles = entries.map((e, idx) => {
    const val = Math.max(0, Number(e.value || 0));
    const frac = val / total;
    const dash = frac * circ;
    const color = palette[idx % palette.length];
    const seg = `<circle cx="${cx}" cy="${cy}" r="${r}" fill="none" stroke="${color}" stroke-width="18" stroke-dasharray="${dash.toFixed(2)} ${circ.toFixed(2)}" stroke-dashoffset="${(-offset).toFixed(2)}" transform="rotate(-90 ${cx} ${cy})" />`;
    offset += dash;
    return { seg, label: e.label, val, pct: (frac * 100).toFixed(0), color };
  });

  const legendHtml = circles
    .map(
      (c) => `<div class="pie-leg-item">
        <span><span class="pie-swatch" style="background:${c.color}"></span>${c.label} (${c.pct}%)</span>
        <strong>${c.val.toFixed(2)} €</strong>
      </div>`
    )
    .join("");

  wrap.innerHTML = `
    <svg class="pie-svg" viewBox="0 0 124 124" aria-label="Kreisdiagramm">
      <circle cx="${cx}" cy="${cy}" r="${r}" fill="none" stroke="rgba(148,163,184,0.22)" stroke-width="18" />
      ${circles.map((c) => c.seg).join("")}
      <text x="${cx}" y="${cy + 4}" text-anchor="middle" fill="currentColor" font-size="11" font-weight="700">${total.toFixed(0)}€</text>
    </svg>
    <div class="pie-legend">${legendHtml}</div>
  `;
}

function enhanceDashboardWidgets() {
  const brokerTotals = new Map();
  for (const d of state.dividends || []) {
    const key = d.broker || d.depot_name || "Ohne Zuordnung";
    brokerTotals.set(key, (brokerTotals.get(key) || 0) + divNetEur(d));
  }
  const pieEntries = Array.from(brokerTotals.entries()).map(([label, value]) => ({ label, value }));
  renderPieChart("chart-pie-wrap", pieEntries);

  const listEl = document.getElementById("dash-upcoming-list");
  if (listEl) {
    const items = (state.dividends || []).slice(0, 6);
    listEl.innerHTML = items.length
      ? items
          .map(
            (d) => `<li>
              <div>
                <div><strong>${d.ticker || "-"}</strong> — ${d.asset_name || ""}</div>
                <div class="dash-list-sub">${d.pay_date || "-"} • ${d.frequency || ""} • ${d.status || ""}</div>
              </div>
              <div class="dash-list-amt">${divNetEur(d).toFixed(2)} €</div>
            </li>`
          )
          .join("")
      : "<li><span class='dash-list-sub'>Keine Einträge vorhanden.</span></li>";
  }

  const tblEl = document.getElementById("dash-dividends-table");
  if (tblEl) {
    tblEl.innerHTML = renderSimpleTable(
      ["Ticker", "Wertpapier", "Zahltag", "Status", "Netto EUR", "Depot"],
      (state.dividends || []).slice(0, 8).map((d) => [
        d.ticker,
        d.asset_name,
        d.pay_date,
        d.status,
        divNetEur(d).toFixed(2),
        d.depot_name || d.broker || "",
      ])
    );
  }
}

const _origRenderDashboard = typeof renderDashboard === "function" ? renderDashboard : null;
if (_origRenderDashboard) {
  renderDashboard = function patchedRenderDashboard() {
    _origRenderDashboard();
    enhanceDashboardWidgets();
  };
}


function setTextSafe(id, text) {
  const el = document.getElementById(id);
  if (el) el.textContent = text;
}

function setHtmlSafe(id, htmlStr) {
  const el = document.getElementById(id);
  if (el) el.innerHTML = htmlStr;
}

function renderPieChart(containerId, entries) {
  const wrap = document.getElementById(containerId);
  if (!wrap) return;
  const total = entries.reduce((acc, e) => acc + Math.max(0, Number(e.value || 0)), 0);
  if (!entries.length || total <= 0) {
    wrap.innerHTML = "<div class='info-text'>Keine Daten für Kreisdiagramm.</div>";
    return;
  }

  const palette = ["#2563eb", "#16a34a", "#d97706", "#0891b2", "#7c3aed", "#db2777"];
  const r = 46;
  const cx = 62;
  const cy = 62;
  const circ = 2 * Math.PI * r;
  let offset = 0;

  const segments = entries
    .filter((e) => Number(e.value || 0) > 0)
    .map((e, idx) => {
      const val = Number(e.value || 0);
      const frac = val / total;
      const dash = frac * circ;
      const color = palette[idx % palette.length];
      const seg = `<circle cx="${cx}" cy="${cy}" r="${r}" fill="none" stroke="${color}" stroke-width="18" stroke-dasharray="${dash.toFixed(2)} ${circ.toFixed(2)}" stroke-dashoffset="${(-offset).toFixed(2)}" transform="rotate(-90 ${cx} ${cy})" />`;
      offset += dash;
      return { seg, label: e.label, val, pct: (frac * 100).toFixed(0), color };
    });

  const legendHtml = segments
    .map(
      (c) => `<div class="pie-leg-item">
        <span><span class="pie-swatch" style="background:${c.color}"></span>${c.label} (${c.pct}%)</span>
        <strong>${c.val.toFixed(2)} €</strong>
      </div>`
    )
    .join("");

  wrap.innerHTML = `
    <svg class="pie-svg" viewBox="0 0 124 124" aria-label="Kreisdiagramm">
      <circle cx="${cx}" cy="${cy}" r="${r}" fill="none" stroke="rgba(148,163,184,0.22)" stroke-width="18" />
      ${segments.map((c) => c.seg).join("")}
      <text x="${cx}" y="${cy + 4}" text-anchor="middle" fill="currentColor" font-size="11" font-weight="700">${total.toFixed(0)}€</text>
    </svg>
    <div class="pie-legend">${legendHtml}</div>
  `;
}

renderDashboard = function fixedRenderDashboard() {
  const ov = state.overview || {};
  const kpis = ov.kpis || {};
  const divs = Array.isArray(state.dividends) ? state.dividends : [];

  const realizedNet = Number(kpis.realized_net_eur ?? 0);
  const realizedGross = Number(kpis.realized_gross_eur ?? 0);
  const projAnnualNet = Number(kpis.projected_annual_net_eur ?? 0);
  const portfolioVal = Number(kpis.portfolio_value_eur ?? 0);
  const investedVal = Number(kpis.invested_eur ?? 0);
  const totalTaxes = divs.reduce((acc, d) => acc + Number(d.tax_total || 0), 0);
  const plannedNet = divs
    .filter((d) => !["erhalten", "ausgezahlt"].includes(String(d.status || "").toLowerCase()))
    .reduce((acc, d) => acc + divNetEur(d), 0);

  setTextSafe(
    "kpi-strip",
    `Erhalten (Netto): ${realizedNet.toFixed(2)} EUR | Geplant (Netto): ${plannedNet.toFixed(2)} EUR | Brutto: ${realizedGross.toFixed(2)} EUR | Steuern: ${totalTaxes.toFixed(2)} EUR | Prognose/J: ${projAnnualNet.toFixed(2)} EUR | Depotwert: ${portfolioVal.toFixed(2)} EUR`
  );
  setTextSafe("status-totals", `Erhalten: ${realizedNet.toFixed(2)} EUR | Geplant: ${plannedNet.toFixed(2)} EUR`);

  const months = Array.isArray(ov.months) ? ov.months : [];
  const maxM = Math.max(1, ...months.map((m) => Number(m.amount_eur || 0)));
  setHtmlSafe(
    "chart-monthly",
    months.length
      ? months
          .map((m) => {
            const val = Number(m.amount_eur || 0);
            const pct = Math.min(100, Math.round((val / maxM) * 100));
            return `<div class="bar-row"><span>${m.label || m.month || ""}</span><div class="bar-track"><div class="bar-fill" style="width:${pct}%"></div></div><span>${val.toFixed(2)} €</span></div>`;
          })
          .join("")
      : "<div class='info-text'>Keine Monatsdaten vorhanden.</div>"
  );

  const brokerTotals = new Map();
  for (const d of divs) {
    const key = d.broker || d.depot_name || "Ohne Zuordnung";
    brokerTotals.set(key, (brokerTotals.get(key) || 0) + divNetEur(d));
  }
  const pieEntries = Array.from(brokerTotals.entries()).map(([label, value]) => ({ label, value }));
  renderPieChart("chart-pie-wrap", pieEntries);

  const nextDiv =
    divs.find((d) => String(d.status || "").toLowerCase() === "geplant") || divs[0];
  setTextSafe(
    "next-event-box",
    nextDiv
      ? `Wertpapier: ${nextDiv.asset_name || "-"} (${nextDiv.ticker || ""})
Zahltag: ${nextDiv.pay_date || "-"}
Ex-Tag: ${nextDiv.ex_date || "-"}
Status: ${nextDiv.status || "-"}
Netto EUR: ${divNetEur(nextDiv).toFixed(2)} EUR
Jahresprognose: ${projAnnualNet.toFixed(2)} EUR`
      : "Keine Dividendenbuchungen eingetragen."
  );

  const listItems = divs.slice(0, 6);
  setHtmlSafe(
    "dash-upcoming-list",
    listItems.length
      ? listItems
          .map(
            (d) => `<li>
              <div>
                <div><strong>${d.ticker || "-"}</strong> — ${d.asset_name || ""}</div>
                <div class="dash-list-sub">${d.pay_date || "-"} • ${d.frequency || ""} • ${d.status || ""}</div>
              </div>
              <div class="dash-list-amt">${divNetEur(d).toFixed(2)} €</div>
            </li>`
          )
          .join("")
      : "<li><span class='dash-list-sub'>Keine Einträge vorhanden.</span></li>"
  );

  setHtmlSafe(
    "dash-dividends-table",
    renderSimpleTable(
      ["Ticker", "Wertpapier", "Zahltag", "Status", "Netto EUR", "Depot"],
      divs.slice(0, 8).map((d) => [
        d.ticker,
        d.asset_name,
        d.pay_date,
        d.status,
        divNetEur(d).toFixed(2),
        d.depot_name || d.broker || "",
      ])
    )
  );

  setHtmlSafe(
    "calendar-list",
    renderSimpleTable(
      ["Zahltag", "Ex-Tag", "Ticker", "Wertpapier", "Rhythmus", "Status", "Netto EUR"],
      divs.map((d) => [
        d.pay_date,
        d.ex_date,
        d.ticker,
        d.asset_name,
        d.frequency,
        d.status,
        divNetEur(d).toFixed(2),
      ])
    )
  );

  const taxRate = realizedGross > 0 ? ((totalTaxes / realizedGross) * 100).toFixed(1) : "0.0";
  const gainEur = portfolioVal - investedVal;
  setHtmlSafe(
    "analytics-cards",
    [
      ["Depotwert", `${portfolioVal.toFixed(2)} EUR`],
      ["Investiert", `${investedVal.toFixed(2)} EUR`],
      ["Buchgewinn", `${gainEur.toFixed(2)} EUR`],
      ["Erhalten (Netto)", `${realizedNet.toFixed(2)} EUR`],
      ["Geplant (Netto)", `${plannedNet.toFixed(2)} EUR`],
      ["Steuerquote (Ist)", `${taxRate} %`],
    ]
      .map(([lbl, val]) => `<div class="stat-tile"><div class="stat-label">${lbl}</div><div class="stat-val">${val}</div></div>`)
      .join("")
  );

  const maxA = Math.max(1, portfolioVal, investedVal, projAnnualNet);
  setHtmlSafe(
    "analytics-chart",
    [
      ["Depotwert", portfolioVal, "depot"],
      ["Investiert", investedVal, ""],
      ["Jahresprognose", projAnnualNet, "amber"],
    ]
      .map(([lbl, val, cls]) => {
        const pct = Math.min(100, Math.round((val / maxA) * 100));
        return `<div class="bar-row"><span>${lbl}</span><div class="bar-track"><div class="bar-fill ${cls}" style="width:${pct}%"></div></div><span>${val.toFixed(2)} €</span></div>`;
      })
      .join("")
  );
};


function escapeHtml(val) {
  return String(val ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

async function tryDeleteEndpoints(urls) {
  for (const url of urls) {
    try {
      const res = await fetch(url, { method: "DELETE" });
      if (res.ok) return true;
    } catch (_) {}
  }
  throw new Error("Löschen fehlgeschlagen");
}

function renderGroupedAssetsList(assets, groupBy) {
  if (!assets.length) {
    return "<div class='info-text'>Keine passenden Aktien oder ETFs gefunden.</div>";
  }

  const buckets = new Map();
  for (const a of assets) {
    let key = "Alle";
    if (groupBy === "portfolio") {
      key = a.in_portfolio ? "Im Portfolio" : "Watchlist / Nicht im Portfolio";
    } else if (groupBy === "currency") {
      key = a.currency || "Ohne Währung";
    }
    if (!buckets.has(key)) buckets.set(key, []);
    buckets.get(key).push(a);
  }

  return `<div class="group-stack">` +
    Array.from(buckets.entries())
      .map(([groupName, items]) => {
        const rows = items
          .map(
            (a) => `<li class="group-list-row">
              <div>
                <div><strong>${escapeHtml(a.ticker || "-")}</strong> — ${escapeHtml(a.name || "")}</div>
                <div class="dash-list-sub">ISIN: ${escapeHtml(a.isin || "-")} • Kurs: ${Number(a.price || 0).toFixed(2)} ${escapeHtml(a.currency || "")} • Rendite: ${Number(a.yield_pct || 0).toFixed(2)}% • Bestand: ${Number(a.shares || 0)}</div>
              </div>
              <div class="group-row-actions">
                <button type="button" class="btn-danger-sm btn-del-asset" data-id="${escapeHtml(a.id ?? "")}" data-ticker="${escapeHtml(a.ticker || "")}">Löschen</button>
              </div>
            </li>`
          )
          .join("");

        return `<div class="group-box">
          <div class="group-box-head">
            <span>${escapeHtml(groupName)}</span>
            <span>${items.length} Einträge</span>
          </div>
          <ul class="group-list">${rows}</ul>
        </div>`;
      })
      .join("") +
    `</div>`;
}

renderFinderAndPortfolio = function patchedFinderAndPortfolio() {
  const q = (document.getElementById("finder-search")?.value || "").trim().toLowerCase();
  const groupBy = document.getElementById("finder-group-by")?.value || "none";
  const assets = (state.assets || []).filter((a) =>
    `${a.ticker || ""} ${a.name || ""} ${a.isin || ""} ${a.currency || ""}`.toLowerCase().includes(q)
  );

  const finderEl = document.getElementById("finder-list");
  if (finderEl) {
    if (groupBy !== "none") {
      finderEl.innerHTML = renderGroupedAssetsList(assets, groupBy);
    } else {
      const ths = ["Ticker", "Name", "ISIN", "Währung", "Kurs", "Rendite %", "Portfolio", "Aktion"]
        .map((h) => `<th>${h}</th>`)
        .join("");
      const trs = assets.length
        ? assets
            .map(
              (a) => `<tr>
                <td>${escapeHtml(a.ticker)}</td>
                <td>${escapeHtml(a.name)}</td>
                <td>${escapeHtml(a.isin)}</td>
                <td>${escapeHtml(a.currency)}</td>
                <td>${Number(a.price || 0).toFixed(2)}</td>
                <td>${Number(a.yield_pct || 0).toFixed(2)}</td>
                <td>${a.in_portfolio ? "Ja" : "Nein"}</td>
                <td><button type="button" class="btn-danger-sm btn-del-asset" data-id="${escapeHtml(a.id ?? "")}" data-ticker="${escapeHtml(a.ticker || "")}">Löschen</button></td>
              </tr>`
            )
            .join("")
        : `<tr><td colspan="8">Keine Einträge vorhanden.</td></tr>`;
      finderEl.innerHTML = `<table class="data-table"><thead><tr>${ths}</tr></thead><tbody>${trs}</tbody></table>`;
    }
  }

  const inPortfolio = (state.assets || []).filter((a) => a.in_portfolio);
  setHtmlSafe(
    "portfolio-list",
    renderSimpleTable(
      ["Ticker", "Name", "Stück", "Kaufkurs"],
      inPortfolio.map((a) => [a.ticker, a.name, a.shares, a.avg_buy_price])
    )
  );

  setHtmlSafe(
    "depot-list",
    state.depots?.length
      ? `<table class="data-table"><thead><tr><th>ID</th><th>Depot</th><th>Aktion</th></tr></thead><tbody>` +
          state.depots
            .map(
              (d) => `<tr>
                <td>${escapeHtml(d.id)}</td>
                <td>${escapeHtml(d.name)}</td>
                <td><button type="button" class="btn-danger-sm btn-del-depot" data-id="${escapeHtml(d.id)}">Löschen</button></td>
              </tr>`
            )
            .join("") +
          `</tbody></table>`
      : "<div class='info-text'>Keine Depots vorhanden.</div>"
  );

  setHtmlSafe(
    "broker-list",
    state.brokers?.length
      ? `<table class="data-table"><thead><tr><th>ID</th><th>Broker</th><th>Aktion</th></tr></thead><tbody>` +
          state.brokers
            .map(
              (b) => `<tr>
                <td>${escapeHtml(b.id)}</td>
                <td>${escapeHtml(b.name)}</td>
                <td><button type="button" class="btn-danger-sm btn-del-broker" data-id="${escapeHtml(b.id)}">Löschen</button></td>
              </tr>`
            )
            .join("") +
          `</tbody></table>`
      : "<div class='info-text'>Keine Broker vorhanden.</div>"
  );

  setHtmlSafe(
    "news-list",
    state.newsSources?.length
      ? `<table class="data-table"><thead><tr><th>ID</th><th>Quelle</th><th>URL</th><th>Aktion</th></tr></thead><tbody>` +
          state.newsSources
            .map(
              (n) => `<tr>
                <td>${escapeHtml(n.id)}</td>
                <td>${escapeHtml(n.name)}</td>
                <td>${escapeHtml(n.url)}</td>
                <td><button type="button" class="btn-danger-sm btn-del-news" data-id="${escapeHtml(n.id)}">Löschen</button></td>
              </tr>`
            )
            .join("") +
          `</tbody></table>`
      : "<div class='info-text'>Keine News-Quellen vorhanden.</div>"
  );

  const sel = document.getElementById("news-filter-source");
  if (sel) {
    const curVal = sel.value;
    sel.innerHTML = `<option value="">Alle Quellen</option>` +
      (state.newsSources || []).map((n) => `<option value="${escapeHtml(n.name)}">${escapeHtml(n.name)}</option>`).join("");
    sel.value = curVal;
  }

  document.querySelectorAll(".btn-del-asset").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const id = btn.dataset.id;
      const ticker = encodeURIComponent(btn.dataset.ticker || "");
      const urls = id ? [`/api/assets/${id}`, `/api/assets/${ticker}`] : [`/api/assets/${ticker}`];
      await tryDeleteEndpoints(urls);
      showToast("Wertpapier gelöscht");
      await refreshAll();
    });
  });

  document.querySelectorAll(".btn-del-depot").forEach((btn) => {
    btn.addEventListener("click", async () => {
      await tryDeleteEndpoints([`/api/depots/${btn.dataset.id}`]);
      showToast("Depot gelöscht");
      await refreshAll();
    });
  });

  document.querySelectorAll(".btn-del-broker").forEach((btn) => {
    btn.addEventListener("click", async () => {
      await tryDeleteEndpoints([`/api/brokers/${btn.dataset.id}`]);
      showToast("Broker gelöscht");
      await refreshAll();
    });
  });

  document.querySelectorAll(".btn-del-news").forEach((btn) => {
    btn.addEventListener("click", async () => {
      await tryDeleteEndpoints([`/api/news-sources/${btn.dataset.id}`, `/api/news/${btn.dataset.id}`]);
      showToast("News-Quelle gelöscht");
      await refreshAll();
      await loadNewsFeed();
    });
  });
};

function bindFinderExtraControls() {
  const grpSel = document.getElementById("finder-group-by");
  if (grpSel && !grpSel.dataset.boundGrp) {
    grpSel.dataset.boundGrp = "1";
    grpSel.addEventListener("change", () => renderFinderAndPortfolio());
  }

  const addBtn = document.getElementById("btn-finder-add");
  const addForm = document.getElementById("finder-add-form");
  const cancelBtn = document.getElementById("btn-cancel-asset");

  if (addBtn && addForm && !addBtn.dataset.boundAdd) {
    addBtn.dataset.boundAdd = "1";
    addBtn.addEventListener("click", () => {
      addForm.classList.toggle("hidden");
    });
  }

  if (cancelBtn && addForm && !cancelBtn.dataset.boundCancel) {
    cancelBtn.dataset.boundCancel = "1";
    cancelBtn.addEventListener("click", () => {
      addForm.classList.add("hidden");
      addForm.reset();
    });
  }

  if (addForm && !addForm.dataset.boundSubmit) {
    addForm.dataset.boundSubmit = "1";
    addForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const payload = {
        ticker: document.getElementById("asset-ticker").value.trim(),
        name: document.getElementById("asset-name").value.trim(),
        isin: document.getElementById("asset-isin").value.trim(),
        currency: document.getElementById("asset-currency").value,
        price: parseFloat(document.getElementById("asset-price").value) || 0,
        yield_pct: parseFloat(document.getElementById("asset-yield").value) || 0,
        in_portfolio: document.getElementById("asset-in-pf").value === "1",
        shares: parseFloat(document.getElementById("asset-shares").value) || 0,
      };
      await api("/api/assets", { method: "POST", body: JSON.stringify(payload) });
      showToast("Wertpapier gespeichert");
      addForm.reset();
      addForm.classList.add("hidden");
      await refreshAll();
    });
  }
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", bindFinderExtraControls);
} else {
  bindFinderExtraControls();
}


state.selectedAssetId = null;

function buildAssetPayload(item, overrides = {}) {
  const merged = { ...item, ...overrides };
  return {
    ticker: String(merged.ticker || "").trim(),
    isin: String(merged.isin || "").trim(),
    name: String(merged.name || "").trim(),
    asset_type: String(merged.asset_type || merged.type || "Aktie").trim() || "Aktie",
    sector: String(merged.sector || "").trim(),
    country: String(merged.country || "Deutschland").trim() || "Deutschland",
    currency: String(merged.currency || "EUR").trim() || "EUR",
    price: Number(merged.price || 0) || 0,
    yield_pct: Number(merged.yield_pct || 0) || 0,
    frequency: String(merged.frequency || "Quartalsweise").trim() || "Quartalsweise",
    pay_months: String(merged.pay_months || "").trim(),
    ter_pct: Number(merged.ter_pct || 0) || 0,
    broker: String(merged.broker || "").trim(),
    depot_name: String(merged.depot_name || "").trim(),
    in_portfolio: merged.in_portfolio ? 1 : 0,
    shares: Number(merged.shares || 0) || 0,
    avg_buy_price: Number(merged.avg_buy_price || merged.price || 0) || 0,
    next_pay_date: String(merged.next_pay_date || "").trim(),
    description: String(merged.description || "").trim(),
  };
}

function getFilteredAssets() {
  const q = (document.getElementById("finder-search")?.value || "").trim().toLowerCase();
  return (state.assets || []).filter((a) =>
    `${a.ticker || ""} ${a.name || ""} ${a.isin || ""} ${a.currency || ""} ${a.sector || ""} ${a.country || ""} ${a.broker || ""}`
      .toLowerCase()
      .includes(q)
  );
}

function getSelectedAsset(filtered) {
  if (!filtered.length) return null;
  if (state.selectedAssetId != null) {
    const found = filtered.find((a) => String(a.id) === String(state.selectedAssetId));
    if (found) return found;
  }
  return filtered[0];
}

function syncDocTabs(tabName) {
  document.querySelectorAll(".doc-tab").forEach((b) => {
    b.classList.toggle("active", b.dataset.docTab === tabName);
  });
}

const _prevSetActiveTab = typeof setActiveTab === "function" ? setActiveTab : null;
if (_prevSetActiveTab) {
  setActiveTab = function patchedSetActiveTab(tabName) {
    _prevSetActiveTab(tabName);
    syncDocTabs(tabName);
  };
}

renderFinderAndPortfolio = function desktopFinderRenderer() {
  const assets = getFilteredAssets();
  const selected = getSelectedAsset(assets);
  if (selected && selected.id != null) {
    state.selectedAssetId = selected.id;
  }

  const headers = [
    "ID", "Ticker", "ISIN", "Name", "Typ", "Sektor", "Land",
    "Währung", "Kurs", "Rendite %", "Rhythmus", "TER %", "Broker", "Im Portfolio"
  ];
  const ths = headers.map((h) => `<th>${h}</th>`).join("");

  const trs = assets.length
    ? assets
        .map((a, idx) => {
          const isSel = selected && String(a.id ?? idx) === String(selected.id ?? idx);
          const selAttr = isSel ? " class=\"selected-row\"" : "";
          return `<tr data-asset-id="${escapeHtml(a.id ?? idx)}"${selAttr}>
            <td>${escapeHtml(a.id ?? idx + 1)}</td>
            <td><strong>${escapeHtml(a.ticker || "")}</strong></td>
            <td>${escapeHtml(a.isin || "N/A")}</td>
            <td>${escapeHtml(a.name || "")}</td>
            <td>${escapeHtml(a.asset_type || a.type || "Aktie")}</td>
            <td>${escapeHtml(a.sector || "-")}</td>
            <td>${escapeHtml(a.country || "-")}</td>
            <td>${escapeHtml(a.currency || "EUR")}</td>
            <td>${Number(a.price || 0).toFixed(2)}</td>
            <td>${Number(a.yield_pct || 0).toFixed(2)}%</td>
            <td>${escapeHtml(a.frequency || "Monatlich")}</td>
            <td>${Number(a.ter_pct || 0).toFixed(2)}%</td>
            <td>${escapeHtml(a.broker || "-")}</td>
            <td>${a.in_portfolio ? "Ja" : "Nein"}</td>
          </tr>`;
        })
        .join("")
    : `<tr><td colspan="14">Keine Einträge vorhanden.</td></tr>`;

  setHtmlSafe(
    "finder-list",
    `<table class="data-table"><thead><tr>${ths}</tr></thead><tbody>${trs}</tbody></table>`
  );

  const exRows = assets.slice(0, 4).map((a) => [
    a.ticker,
    a.exchange || a.broker || "XETRA / NYSE",
    a.name,
    a.asset_type || "Aktie",
    a.currency || "EUR",
    Number(a.price || 0).toFixed(2),
  ]);
  setHtmlSafe(
    "finder-exchanges-table",
    renderSimpleTable(["Ticker", "Börsenplatz", "Name", "Typ", "Währung", "Kurs"], exRows)
  );

  document.querySelectorAll("#finder-list tbody tr[data-asset-id]").forEach((tr) => {
    tr.addEventListener("click", () => {
      state.selectedAssetId = tr.dataset.assetId;
      desktopFinderRenderer();
    });
  });

  const inPortfolio = (state.assets || []).filter((a) => Number(a.in_portfolio) === 1);
  setHtmlSafe(
    "portfolio-list",
    renderSimpleTable(
      ["Ticker", "Name", "Stück", "Kaufkurs"],
      inPortfolio.map((a) => [a.ticker, a.name, a.shares, a.avg_buy_price])
    )
  );

  setHtmlSafe(
    "depot-list",
    state.depots?.length
      ? `<table class="data-table"><thead><tr><th>ID</th><th>Depot</th><th>Aktion</th></tr></thead><tbody>` +
          state.depots
            .map(
              (d) => `<tr>
                <td>${escapeHtml(d.id)}</td>
                <td>${escapeHtml(d.name)}</td>
                <td><button type="button" class="btn-danger-sm btn-del-depot" data-id="${escapeHtml(d.id)}">Löschen</button></td>
              </tr>`
            )
            .join("") +
          `</tbody></table>`
      : "<div class='info-text'>Keine Depots vorhanden.</div>"
  );

  setHtmlSafe(
    "broker-list",
    state.brokers?.length
      ? `<table class="data-table"><thead><tr><th>ID</th><th>Broker</th><th>Aktion</th></tr></thead><tbody>` +
          state.brokers
            .map(
              (b) => `<tr>
                <td>${escapeHtml(b.id)}</td>
                <td>${escapeHtml(b.name)}</td>
                <td><button type="button" class="btn-danger-sm btn-del-broker" data-id="${escapeHtml(b.id)}">Löschen</button></td>
              </tr>`
            )
            .join("") +
          `</tbody></table>`
      : "<div class='info-text'>Keine Broker vorhanden.</div>"
  );

  setHtmlSafe(
    "news-list",
    state.newsSources?.length
      ? `<table class="data-table"><thead><tr><th>ID</th><th>Quelle</th><th>URL</th><th>Aktion</th></tr></thead><tbody>` +
          state.newsSources
            .map(
              (n) => `<tr>
                <td>${escapeHtml(n.id)}</td>
                <td>${escapeHtml(n.name)}</td>
                <td>${escapeHtml(n.url)}</td>
                <td><button type="button" class="btn-danger-sm btn-del-news" data-id="${escapeHtml(n.id)}">Löschen</button></td>
              </tr>`
            )
            .join("") +
          `</tbody></table>`
      : "<div class='info-text'>Keine News-Quellen vorhanden.</div>"
  );

  const sel = document.getElementById("news-filter-source");
  if (sel) {
    const curVal = sel.value;
    sel.innerHTML = `<option value="">Alle Quellen</option>` +
      (state.newsSources || []).map((n) => `<option value="${escapeHtml(n.name)}">${escapeHtml(n.name)}</option>`).join("");
    sel.value = curVal;
  }

  document.querySelectorAll(".btn-del-depot").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        await api(`/api/depots/${btn.dataset.id}`, { method: "DELETE" });
        showToast("Depot gelöscht");
        await refreshAll();
      } catch (err) {
        showToast(err.message || "Depot konnte nicht gelöscht werden");
      }
    });
  });

  document.querySelectorAll(".btn-del-broker").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        await api(`/api/brokers/${btn.dataset.id}`, { method: "DELETE" });
        showToast("Broker gelöscht");
        await refreshAll();
      } catch (err) {
        showToast(err.message || "Broker konnte nicht gelöscht werden");
      }
    });
  });

  document.querySelectorAll(".btn-del-news").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        await api(`/api/news-sources/${btn.dataset.id}`, { method: "DELETE" });
        showToast("News-Quelle gelöscht");
        await refreshAll();
        await loadNewsFeed();
      } catch (err) {
        showToast(err.message || "News-Quelle konnte nicht gelöscht werden");
      }
    });
  });
};

function bindDesktopFinderActions() {
  document.querySelectorAll(".doc-tab").forEach((btn) => {
    if (!btn.dataset.boundDocTab) {
      btn.dataset.boundDocTab = "1";
      btn.addEventListener("click", () => setActiveTab(btn.dataset.docTab));
    }
  });

  const moveRow = (dir) => {
    const filtered = getFilteredAssets();
    const current = getSelectedAsset(filtered);
    if (!current || !Array.isArray(state.assets)) return;
    const idx = state.assets.findIndex((a) => a === current || String(a.id) === String(current.id));
    const targetIdx = idx + dir;
    if (idx < 0 || targetIdx < 0 || targetIdx >= state.assets.length) return;
    const [moved] = state.assets.splice(idx, 1);
    state.assets.splice(targetIdx, 0, moved);
    state.selectedAssetId = moved.id ?? targetIdx;
    renderFinderAndPortfolio();
  };

  const upBtn = document.getElementById("btn-finder-up");
  if (upBtn && !upBtn.dataset.boundUp) {
    upBtn.dataset.boundUp = "1";
    upBtn.addEventListener("click", () => moveRow(-1));
  }

  const downBtn = document.getElementById("btn-finder-down");
  if (downBtn && !downBtn.dataset.boundDown) {
    downBtn.dataset.boundDown = "1";
    downBtn.addEventListener("click", () => moveRow(1));
  }

  const delBtn = document.getElementById("btn-finder-del");
  if (delBtn && !delBtn.dataset.boundDel) {
    delBtn.dataset.boundDel = "1";
    delBtn.addEventListener("click", async () => {
      const item = getSelectedAsset(getFilteredAssets());
      if (!item || !item.id) {
        showToast("Kein Wertpapier ausgewählt");
        return;
      }
      try {
        await api(`/api/assets/${item.id}`, { method: "DELETE" });
        state.selectedAssetId = null;
        showToast(`Wertpapier ${item.ticker || ""} gelöscht`);
        await refreshAll();
      } catch (err) {
        showToast(err.message || "Löschen fehlgeschlagen");
      }
    });
  }

  const parkHandler = async () => {
    const item = getSelectedAsset(getFilteredAssets());
    if (!item) {
      showToast("Kein Wertpapier ausgewählt");
      return;
    }
    const qty = parseFloat(document.getElementById("finder-quick-shares")?.value || item.shares || 10) || 10;
    try {
      if (item.id) {
        await api(`/api/assets/${item.id}/portfolio-status`, {
          method: "POST",
          body: JSON.stringify({ in_portfolio: 1 }),
        });
        await api(`/api/assets/${item.id}`, {
          method: "PUT",
          body: JSON.stringify(buildAssetPayload(item, {
            in_portfolio: 1,
            shares: qty,
            avg_buy_price: Number(item.avg_buy_price || item.price || 0) || 0,
          })),
        });
      } else {
        await api("/api/assets", {
          method: "POST",
          body: JSON.stringify(buildAssetPayload(item, {
            in_portfolio: 1,
            shares: qty,
            avg_buy_price: Number(item.avg_buy_price || item.price || 0) || 0,
          })),
        });
      }
      state.selectedAssetId = item.id;
      showToast(`${item.ticker || "Wertpapier"} ins Portfolio übernommen (${qty} Stück)`);
      await refreshAll();
    } catch (err) {
      showToast(err.message || "Portfolio-Aktion fehlgeschlagen");
    }
  };

  ["btn-finder-park", "btn-finder-to-pf", "btn-insert-portfolio"].forEach((id) => {
    const el = document.getElementById(id);
    if (el && !el.dataset.boundPark) {
      el.dataset.boundPark = "1";
      el.addEventListener("click", parkHandler);
    }
  });

  const quickForm = document.getElementById("finder-quick-form");
  if (quickForm && !quickForm.dataset.boundQuickForm) {
    quickForm.dataset.boundQuickForm = "1";
    quickForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const qty = parseFloat(document.getElementById("finder-quick-shares")?.value || "10") || 10;
      const payload = buildAssetPayload({
        ticker: document.getElementById("ins-ticker")?.value,
        isin: document.getElementById("ins-isin")?.value,
        name: document.getElementById("ins-name")?.value,
        asset_type: document.getElementById("ins-type")?.value,
        sector: document.getElementById("ins-sector")?.value,
        country: document.getElementById("ins-country")?.value,
        currency: document.getElementById("ins-currency")?.value,
        price: parseFloat(document.getElementById("ins-price")?.value) || 0,
        yield_pct: parseFloat(document.getElementById("ins-yield")?.value) || 0,
        frequency: document.getElementById("ins-freq")?.value,
        pay_months: document.getElementById("ins-pay-months")?.value,
        ter_pct: parseFloat(document.getElementById("ins-ter")?.value) || 0,
        broker: document.getElementById("ins-broker")?.value,
        in_portfolio: 1,
        shares: qty,
      });
      try {
        await api("/api/assets", { method: "POST", body: JSON.stringify(payload) });
        showToast("Wertpapier in Liste Portfolio eingefügt");
        quickForm.reset();
        await refreshAll();
      } catch (err) {
        showToast(err.message || "Einfügen fehlgeschlagen");
      }
    });
  }
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", bindDesktopFinderActions);
} else {
  bindDesktopFinderActions();
}


state.selectedExchangeRow = null;

function buildExchangeCandidates(query, typeFilter) {
  const q = String(query || "").trim().toLowerCase();
  const tf = String(typeFilter || "Alle").trim();
  const assets = Array.isArray(state.assets) ? state.assets : [];

  const matchedAssets = assets.filter((a) => {
    const t = String(a.asset_type || a.type || "Aktie");
    const typeOk = tf === "Alle" || t.toLowerCase() === tf.toLowerCase();
    const textOk =
      !q ||
      `${a.ticker || ""} ${a.name || ""} ${a.isin || ""} ${a.broker || ""} ${a.currency || ""}`
        .toLowerCase()
        .includes(q);
    return typeOk && textOk;
  });

  const rows = [];
  for (const a of matchedAssets) {
    const brokers = a.broker ? [a.broker, "XETRA / Tradegate"] : ["XETRA", "Tradegate", "NYSE"];
    for (const ex of brokers.slice(0, 2)) {
      rows.push({
        ticker: a.ticker || "TICK",
        exchange: ex,
        name: a.name || "",
        isin: a.isin || "",
        asset_type: a.asset_type || a.type || "Aktie",
        sector: a.sector || "",
        country: a.country || "Deutschland",
        currency: a.currency || "EUR",
        price: Number(a.price || 0) || 0,
        yield_pct: Number(a.yield_pct || 0) || 0,
        frequency: a.frequency || "Quartalsweise",
        ter_pct: Number(a.ter_pct || 0) || 0,
      });
    }
  }

  if (!rows.length) {
    const sampleExchanges = ["XETRA", "Tradegate", "Gettex", "NYSE"];
    const baseTicker = (q || "AAPL").toUpperCase().slice(0, 10);
    const baseName = query && query.trim() ? query.trim() : "Apple Inc.";
    const chosenType = tf === "Alle" ? "Aktie" : tf;
    for (let i = 0; i < sampleExchanges.length; i++) {
      rows.push({
        ticker: baseTicker,
        exchange: sampleExchanges[i],
        name: baseName,
        isin: "",
        asset_type: chosenType,
        sector: chosenType === "ETF" ? "Breit gestreut" : "Technologie",
        country: i === 3 ? "USA" : "Deutschland",
        currency: i === 3 ? "USD" : "EUR",
        price: Number((50 + i * 12.5).toFixed(2)),
        yield_pct: 1.5,
        frequency: "Quartalsweise",
        ter_pct: chosenType === "ETF" ? 0.2 : 0.0,
      });
    }
  }

  return rows.slice(0, 10);
}

function renderExchangeResults() {
  const q = document.getElementById("finder-market-query")?.value || "";
  const tf = document.getElementById("finder-market-filter")?.value || "Alle";
  const rows = buildExchangeCandidates(q, tf);

  if (!state.selectedExchangeRow && rows.length) {
    state.selectedExchangeRow = rows[0];
  }

  const ths = ["Ticker", "Börsenplatz", "Name", "Typ", "Währung", "Kurs"]
    .map((h) => `<th>${h}</th>`)
    .join("");

  const trs = rows
    .map((r, idx) => {
      const active =
        state.selectedExchangeRow &&
        state.selectedExchangeRow.ticker === r.ticker &&
        state.selectedExchangeRow.exchange === r.exchange;
      const cls = active ? " class=\"selected-row\"" : "";
      return `<tr data-ex-idx="${idx}"${cls}>
        <td><strong>${escapeHtml(r.ticker)}</strong></td>
        <td>${escapeHtml(r.exchange)}</td>
        <td>${escapeHtml(r.name)}</td>
        <td>${escapeHtml(r.asset_type)}</td>
        <td>${escapeHtml(r.currency)}</td>
        <td>${Number(r.price || 0).toFixed(2)}</td>
      </tr>`;
    })
    .join("");

  setHtmlSafe(
    "finder-exchanges-table",
    `<table class="data-table"><thead><tr>${ths}</tr></thead><tbody>${trs}</tbody></table>`
  );

  document.querySelectorAll("#finder-exchanges-table tbody tr[data-ex-idx]").forEach((tr) => {
    tr.addEventListener("click", () => {
      const idx = Number(tr.dataset.exIdx);
      const picked = rows[idx];
      if (!picked) return;
      state.selectedExchangeRow = picked;
      const setVal = (id, v) => {
        const el = document.getElementById(id);
        if (el && v !== undefined && v !== null) el.value = String(v);
      };
      setVal("ins-ticker", picked.ticker);
      setVal("ins-isin", picked.isin);
      setVal("ins-name", picked.name);
      setVal("ins-type", picked.asset_type);
      setVal("ins-sector", picked.sector);
      setVal("ins-country", picked.country);
      setVal("ins-currency", picked.currency);
      setVal("ins-price", picked.price);
      setVal("ins-yield", picked.yield_pct);
      setVal("ins-freq", picked.frequency);
      setVal("ins-ter", picked.ter_pct);
      setVal("ins-broker", picked.exchange);
      renderExchangeResults();
    });
  });
}

function bindExchangeSearchInstant() {
  const qInput = document.getElementById("finder-market-query");
  const tSelect = document.getElementById("finder-market-filter");
  const searchBtn = document.getElementById("btn-search-exchanges");
  const insListBtn = document.getElementById("btn-insert-list");

  if (qInput && !qInput.dataset.boundExQ) {
    qInput.dataset.boundExQ = "1";
    qInput.addEventListener("input", () => {
      state.selectedExchangeRow = null;
      renderExchangeResults();
    });
  }
  if (tSelect && !tSelect.dataset.boundExT) {
    tSelect.dataset.boundExT = "1";
    tSelect.addEventListener("change", () => {
      state.selectedExchangeRow = null;
      renderExchangeResults();
    });
  }
  if (searchBtn && !searchBtn.dataset.boundExBtn) {
    searchBtn.dataset.boundExBtn = "1";
    searchBtn.addEventListener("click", () => {
      state.selectedExchangeRow = null;
      renderExchangeResults();
      showToast("Börsenplätze aktualisiert");
    });
  }
  if (insListBtn && !insListBtn.dataset.boundInsList) {
    insListBtn.dataset.boundInsList = "1";
    insListBtn.addEventListener("click", async () => {
      const picked = state.selectedExchangeRow;
      if (!picked) {
        showToast("Bitte zuerst einen Börsenplatz anklicken");
        return;
      }
      try {
        await api("/api/assets", {
          method: "POST",
          body: JSON.stringify(buildAssetPayload(picked, { in_portfolio: 0, shares: 0 })),
        });
        showToast(`${picked.ticker} (${picked.exchange}) in Liste eingefügt`);
        await refreshAll();
      } catch (err) {
        showToast(err.message || "Einfügen fehlgeschlagen");
      }
    });
  }

  renderExchangeResults();
}

const _origFinderFn = typeof renderFinderAndPortfolio === "function" ? renderFinderAndPortfolio : null;
if (_origFinderFn) {
  renderFinderAndPortfolio = function wrappedFinderWithExchanges() {
    _origFinderFn();
    renderExchangeResults();
  };
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", bindExchangeSearchInstant);
} else {
  bindExchangeSearchInstant();
}


state.miniSelectedRow = null;

function renderMiniFinderResults() {
  const q = document.getElementById("mini-finder-query")?.value ?? document.getElementById("finder-market-query")?.value ?? "";
  const tf = document.getElementById("mini-finder-type")?.value ?? document.getElementById("finder-market-filter")?.value ?? "Alle";
  const rows = buildExchangeCandidates(q, tf);
  if (!state.miniSelectedRow && rows.length) {
    state.miniSelectedRow = rows[0];
  }

  const ths = ["Ticker", "Börsenplatz", "Name", "Typ", "Währung", "Kurs"]
    .map((h) => `<th>${h}</th>`)
    .join("");
  const trs = rows
    .map((r, idx) => {
      const sel =
        state.miniSelectedRow &&
        state.miniSelectedRow.ticker === r.ticker &&
        state.miniSelectedRow.exchange === r.exchange;
      const cls = sel ? " class=\"selected-row\"" : "";
      return `<tr data-mini-idx="${idx}"${cls}>
        <td><strong>${escapeHtml(r.ticker)}</strong></td>
        <td>${escapeHtml(r.exchange)}</td>
        <td>${escapeHtml(r.name)}</td>
        <td>${escapeHtml(r.asset_type)}</td>
        <td>${escapeHtml(r.currency)}</td>
        <td>${Number(r.price || 0).toFixed(2)}</td>
      </tr>`;
    })
    .join("");

  setHtmlSafe(
    "mini-finder-results",
    `<table class="data-table"><thead><tr>${ths}</tr></thead><tbody>${trs}</tbody></table>`
  );

  document.querySelectorAll("#mini-finder-results tbody tr[data-mini-idx]").forEach((tr) => {
    tr.addEventListener("click", () => {
      const picked = rows[Number(tr.dataset.miniIdx)];
      if (picked) {
        state.miniSelectedRow = picked;
        renderMiniFinderResults();
      }
    });
  });
}

function openMiniFinderModal() {
  const modal = document.getElementById("mini-finder-modal");
  if (!modal) return;
  const mainQ = document.getElementById("finder-market-query")?.value || "";
  const mainT = document.getElementById("finder-market-filter")?.value || "Alle";
  const mq = document.getElementById("mini-finder-query");
  const mt = document.getElementById("mini-finder-type");
  if (mq) mq.value = mainQ;
  if (mt) mt.value = mainT;
  state.miniSelectedRow = null;
  modal.classList.remove("hidden");
  renderMiniFinderResults();
  if (mq) mq.focus();
}

function closeMiniFinderModal() {
  const modal = document.getElementById("mini-finder-modal");
  if (modal) modal.classList.add("hidden");
}

function bindMiniFinderModal() {
  const popBtn = document.getElementById("btn-popout-finder");
  const closeBtn = document.getElementById("btn-close-mini-finder");
  const modal = document.getElementById("mini-finder-modal");
  const mq = document.getElementById("mini-finder-query");
  const mt = document.getElementById("mini-finder-type");
  const sBtn = document.getElementById("btn-mini-search");
  const addListBtn = document.getElementById("btn-mini-add-list");
  const addPfBtn = document.getElementById("btn-mini-add-pf");

  if (popBtn && !popBtn.dataset.boundPop) {
    popBtn.dataset.boundPop = "1";
    popBtn.addEventListener("click", (e) => {
      e.preventDefault();
      openMiniFinderModal();
    });
  }

  if (closeBtn && !closeBtn.dataset.boundCloseMini) {
    closeBtn.dataset.boundCloseMini = "1";
    closeBtn.addEventListener("click", closeMiniFinderModal);
  }

  if (modal && !modal.dataset.boundBackdropMini) {
    modal.dataset.boundBackdropMini = "1";
    modal.addEventListener("click", (e) => {
      if (e.target === modal) closeMiniFinderModal();
    });
  }

  if (!document.body.dataset.boundEscMini) {
    document.body.dataset.boundEscMini = "1";
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") closeMiniFinderModal();
    });
  }

  if (mq && !mq.dataset.boundMq) {
    mq.dataset.boundMq = "1";
    mq.addEventListener("input", () => {
      state.miniSelectedRow = null;
      renderMiniFinderResults();
    });
  }

  if (mt && !mt.dataset.boundMt) {
    mt.dataset.boundMt = "1";
    mt.addEventListener("change", () => {
      state.miniSelectedRow = null;
      renderMiniFinderResults();
    });
  }

  if (sBtn && !sBtn.dataset.boundMs) {
    sBtn.dataset.boundMs = "1";
    sBtn.addEventListener("click", () => {
      state.miniSelectedRow = null;
      renderMiniFinderResults();
    });
  }

  const insertMini = async (inPortfolio) => {
    const picked = state.miniSelectedRow;
    if (!picked) {
      showToast("Bitte zuerst einen Eintrag auswählen");
      return;
    }
    const qty = parseFloat(document.getElementById("mini-finder-shares")?.value || "10") || 10;
    try {
      await api("/api/assets", {
        method: "POST",
        body: JSON.stringify(buildAssetPayload(picked, {
          in_portfolio: inPortfolio ? 1 : 0,
          shares: inPortfolio ? qty : 0,
          avg_buy_price: Number(picked.price || 0) || 0,
        })),
      });
      showToast(inPortfolio ? `${picked.ticker} ins Portfolio eingefügt` : `${picked.ticker} in Liste eingefügt`);
      closeMiniFinderModal();
      await refreshAll();
    } catch (err) {
      showToast(err.message || "Einfügen fehlgeschlagen");
    }
  };

  if (addListBtn && !addListBtn.dataset.boundMiniList) {
    addListBtn.dataset.boundMiniList = "1";
    addListBtn.addEventListener("click", () => insertMini(false));
  }

  if (addPfBtn && !addPfBtn.dataset.boundMiniPf) {
    addPfBtn.dataset.boundMiniPf = "1";
    addPfBtn.addEventListener("click", () => insertMini(true));
  }
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", bindMiniFinderModal);
} else {
  bindMiniFinderModal();
}


const MINI_GEOM_KEY = "donovia_mini_finder_geom_v1";

function applySavedMiniGeometry(card) {
  if (!card) return;
  try {
    const raw = localStorage.getItem(MINI_GEOM_KEY);
    if (!raw) return;
    const g = JSON.parse(raw);
    if (typeof g.left === "number") card.style.left = `${Math.max(8, Math.min(window.innerWidth - 140, g.left))}px`;
    if (typeof g.top === "number") card.style.top = `${Math.max(8, Math.min(window.innerHeight - 90, g.top))}px`;
    if (typeof g.width === "number") card.style.width = `${Math.max(440, g.width)}px`;
    if (typeof g.height === "number") card.style.height = `${Math.max(260, g.height)}px`;
  } catch (_) {}
}

function saveMiniGeometry(card) {
  if (!card) return;
  try {
    const r = card.getBoundingClientRect();
    localStorage.setItem(
      MINI_GEOM_KEY,
      JSON.stringify({ left: Math.round(r.left), top: Math.round(r.top), width: Math.round(r.width), height: Math.round(r.height) })
    );
  } catch (_) {}
}

function bindDraggableAndResizableMini() {
  const modal = document.getElementById("mini-finder-modal");
  const card = modal?.querySelector(".mini-modal-card");
  const head = modal?.querySelector(".mini-modal-head");
  const handle = document.getElementById("mini-resize-handle");
  if (!card || !head || card.dataset.boundFlex) return;
  card.dataset.boundFlex = "1";

  applySavedMiniGeometry(card);

  let mode = null;
  let startX = 0;
  let startY = 0;
  let startLeft = 0;
  let startTop = 0;
  let startW = 0;
  let startH = 0;

  head.addEventListener("mousedown", (e) => {
    if (e.button !== 0 || e.target.closest("button")) return;
    const rect = card.getBoundingClientRect();
    mode = "drag";
    startX = e.clientX;
    startY = e.clientY;
    startLeft = rect.left;
    startTop = rect.top;
    document.body.style.userSelect = "none";
  });

  if (handle) {
    handle.addEventListener("mousedown", (e) => {
      if (e.button !== 0) return;
      e.preventDefault();
      const rect = card.getBoundingClientRect();
      mode = "resize";
      startX = e.clientX;
      startY = e.clientY;
      startW = rect.width;
      startH = rect.height;
      document.body.style.userSelect = "none";
    });
  }

  document.addEventListener("mousemove", (e) => {
    if (!mode) return;
    const dx = e.clientX - startX;
    const dy = e.clientY - startY;
    if (mode === "drag") {
      const nextLeft = Math.max(6, Math.min(window.innerWidth - 120, startLeft + dx));
      const nextTop = Math.max(6, Math.min(window.innerHeight - 80, startTop + dy));
      card.style.left = `${nextLeft}px`;
      card.style.top = `${nextTop}px`;
    } else if (mode === "resize") {
      const nextW = Math.max(440, Math.min(window.innerWidth - 16, startW + dx));
      const nextH = Math.max(260, Math.min(window.innerHeight - 16, startH + dy));
      card.style.width = `${nextW}px`;
      card.style.height = `${nextH}px`;
    }
  });

  document.addEventListener("mouseup", () => {
    if (!mode) return;
    mode = null;
    document.body.style.userSelect = "";
    saveMiniGeometry(card);
  });
}

const _prevOpenMini = typeof openMiniFinderModal === "function" ? openMiniFinderModal : null;
if (_prevOpenMini) {
  openMiniFinderModal = function wrappedOpenMini() {
    _prevOpenMini();
    const card = document.querySelector("#mini-finder-modal .mini-modal-card");
    applySavedMiniGeometry(card);
    bindDraggableAndResizableMini();
  };
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", bindDraggableAndResizableMini);
} else {
  bindDraggableAndResizableMini();
}


function renderPortfolioTabEnhanced() {
  const inPortfolio = (state.assets || []).filter((a) => Number(a.in_portfolio) === 1);
  const pfEl = document.getElementById("portfolio-list");
  if (!pfEl) return;

  if (!inPortfolio.length) {
    pfEl.innerHTML = "<div class='info-text'>Keine Positionen im Portfolio vorhanden.</div>";
    return;
  }

  let totalValue = 0;
  const rowsHtml = inPortfolio
    .map((a) => {
      const shares = Number(a.shares || 0) || 0;
      const buyPrice = Number(a.avg_buy_price || 0) || 0;
      const curPrice = Number(a.price || buyPrice || 0) || 0;
      const posVal = shares * curPrice;
      totalValue += posVal;
      const diffPct = buyPrice > 0 ? (((curPrice - buyPrice) / buyPrice) * 100).toFixed(1) : "0.0";
      return `<tr>
        <td><strong>${escapeHtml(a.ticker || "")}</strong></td>
        <td>${escapeHtml(a.name || "")}</td>
        <td>${shares.toFixed(2)}</td>
        <td>${buyPrice.toFixed(2)} ${escapeHtml(a.currency || "EUR")}</td>
        <td>${curPrice.toFixed(2)} ${escapeHtml(a.currency || "EUR")}</td>
        <td><strong>${posVal.toFixed(2)}</strong> ${escapeHtml(a.currency || "EUR")}</td>
        <td>${diffPct}%</td>
        <td class="group-row-actions">
          <button type="button" class="btn-secondary btn-pf-park-out" data-id="${escapeHtml(a.id ?? "")}">Aus Portfolio</button>
          <button type="button" class="btn-danger-sm btn-pf-del" data-id="${escapeHtml(a.id ?? "")}">Löschen</button>
        </td>
      </tr>`;
    })
    .join("");

  pfEl.innerHTML = `
    <div class="info-text">Positionen: <strong>${inPortfolio.length}</strong> • Summenwert (roh): <strong>${totalValue.toFixed(2)}</strong></div>
    <table class="data-table">
      <thead>
        <tr>
          <th>Ticker</th><th>Name</th><th>Stück</th><th>Kaufkurs</th>
          <th>Kurs</th><th>Wert</th><th>Diff %</th><th>Aktion</th>
        </tr>
      </thead>
      <tbody>${rowsHtml}</tbody>
    </table>
  `;

  pfEl.querySelectorAll(".btn-pf-park-out").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const id = btn.dataset.id;
      if (!id) return;
      try {
        await api(`/api/assets/${id}/portfolio-status`, {
          method: "POST",
          body: JSON.stringify({ in_portfolio: 0 }),
        });
        showToast("Position aus Portfolio entfernt");
        await refreshAll();
      } catch (err) {
        showToast(err.message || "Aktion fehlgeschlagen");
      }
    });
  });

  pfEl.querySelectorAll(".btn-pf-del").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const id = btn.dataset.id;
      if (!id) return;
      try {
        await api(`/api/assets/${id}`, { method: "DELETE" });
        showToast("Wertpapier gelöscht");
        await refreshAll();
      } catch (err) {
        showToast(err.message || "Löschen fehlgeschlagen");
      }
    });
  });
}

const _prevFinderRender = typeof renderFinderAndPortfolio === "function" ? renderFinderAndPortfolio : null;
if (_prevFinderRender) {
  renderFinderAndPortfolio = function wrappedWithEnhancedPortfolio() {
    _prevFinderRender();
    renderPortfolioTabEnhanced();
  };
}


state.selectedPfId = null;
state.pfScope = "ALL";
state.pfDetailPos = "right";

function formatEur(val) {
  return `${Number(val || 0).toFixed(2).replace(".", ",")} EUR`;
}

function getPortfolioPositions() {
  const allPf = (state.assets || []).filter((a) => Number(a.in_portfolio) === 1);
  const scope = state.pfScope || "ALL";
  if (scope === "ALL") return allPf;
  return allPf.filter((a) => {
    const dep = String(a.depot_name || a.depot || "").trim();
    const brk = String(a.broker || "").trim();
    return dep === scope || brk === scope;
  });
}

function getSelectedPfAsset(list) {
  if (!list.length) return null;
  if (state.selectedPfId != null) {
    const found = list.find((a) => String(a.id) === String(state.selectedPfId));
    if (found) return found;
  }
  return list[0];
}

function populatePfScopeSelect(allPf) {
  const sel = document.getElementById("pf-filter-scope");
  if (!sel) return;
  const names = new Set();
  (state.depots || []).forEach((d) => d?.name && names.add(String(d.name).trim()));
  (state.brokers || []).forEach((b) => b?.name && names.add(String(b.name).trim()));
  allPf.forEach((a) => {
    if (a.depot_name) names.add(String(a.depot_name).trim());
    if (a.broker) names.add(String(a.broker).trim());
  });
  const current = state.pfScope || "ALL";
  sel.innerHTML =
    `<option value="ALL">Alle Depots</option>` +
    Array.from(names)
      .filter(Boolean)
      .map((n) => `<option value="${escapeHtml(n)}">${escapeHtml(n)}</option>`)
      .join("");
  sel.value = Array.from(sel.options).some((o) => o.value === current) ? current : "ALL";
}

function renderPortfolioWorkspace() {
  const pfEl = document.getElementById("portfolio-list");
  if (!pfEl) return;

  const allPf = (state.assets || []).filter((a) => Number(a.in_portfolio) === 1);
  populatePfScopeSelect(allPf);

  const positions = getPortfolioPositions();
  const selected = getSelectedPfAsset(positions);
  if (selected && selected.id != null) {
    state.selectedPfId = selected.id;
  }

  let totalValue = 0;
  let totalGain = 0;
  positions.forEach((a) => {
    const shares = Number(a.shares || 0) || 0;
    const buy = Number(a.avg_buy_price || 0) || 0;
    const cur = Number(a.price || buy || 0) || 0;
    totalValue += shares * cur;
    totalGain += shares * (cur - buy);
  });

  const sumEl = document.getElementById("pf-summary-bar");
  if (sumEl) {
    const sign = totalGain >= 0 ? "+" : "";
    sumEl.textContent = `Positionen (${state.pfScope === "ALL" ? "Alle Depots" : state.pfScope}): ${positions.length} | Depotwert (ca.): ${formatEur(totalValue)} | Kursgewinn (ca.): ${sign}${formatEur(totalGain)}`;
  }

  const gridEl = document.getElementById("pf-split-workspace");
  if (gridEl) {
    gridEl.classList.toggle("detail-bottom", state.pfDetailPos === "bottom");
  }

  const headers = [
    "ID", "Ticker", "Name", "Typ", "Sektor", "Land", "Stück",
    "Kaufkurs", "Akt. Kurs", "Rendite %", "YoC %", "Ausschüttung",
    "TER %", "Broker", "Depot", "Nächster Zahltag"
  ];
  const ths = headers.map((h) => `<th>${h}</th>`).join("");

  const trs = positions.length
    ? positions
        .map((a, idx) => {
          const shares = Number(a.shares || 0) || 0;
          const buy = Number(a.avg_buy_price || 0) || 0;
          const cur = Number(a.price || buy || 0) || 0;
          const yld = Number(a.yield_pct || 0) || 0;
          const yoc = buy > 0 ? (cur * yld) / buy : yld;
          const isSel = selected && String(a.id ?? idx) === String(selected.id ?? idx);
          const selAttr = isSel ? " class=\"selected-row\"" : "";
          const curStr = `${cur.toFixed(2)} ${escapeHtml(a.currency || "EUR")}`;
          const buyStr = `${buy.toFixed(2)} ${escapeHtml(a.currency || "EUR")}`;
          return `<tr data-pf-id="${escapeHtml(a.id ?? idx)}"${selAttr}>
            <td>${escapeHtml(a.id ?? idx + 1)}</td>
            <td><strong>${escapeHtml(a.ticker || "")}</strong></td>
            <td>${escapeHtml(a.name || "")}</td>
            <td>${escapeHtml(a.asset_type || a.type || "Aktie")}</td>
            <td>${escapeHtml(a.sector || "-")}</td>
            <td>${escapeHtml(a.country || "-")}</td>
            <td>${shares.toFixed(2)}</td>
            <td>${buyStr}</td>
            <td>${curStr}</td>
            <td>${yld.toFixed(1)}%</td>
            <td>${yoc.toFixed(1)}%</td>
            <td>${escapeHtml(a.frequency || "Monatlich")}</td>
            <td>${Number(a.ter_pct || 0).toFixed(2)}%</td>
            <td>${escapeHtml(a.broker || "-")}</td>
            <td>${escapeHtml(a.depot_name || a.depot || "Interne Box")}</td>
            <td>${escapeHtml(a.next_pay_date || "-")}</td>
          </tr>`;
        })
        .join("")
    : `<tr><td colspan="16">Keine Positionen im Portfolio vorhanden.</td></tr>`;

  pfEl.innerHTML = `<table class="data-table"><thead><tr>${ths}</tr></thead><tbody>${trs}</tbody></table>`;

  pfEl.querySelectorAll("tbody tr[data-pf-id]").forEach((tr) => {
    tr.addEventListener("click", () => {
      state.selectedPfId = tr.dataset.pfId;
      renderPortfolioWorkspace();
    });
  });

  const detailEl = document.getElementById("pf-detail-card");
  if (detailEl) {
    if (!selected) {
      detailEl.innerHTML = "<div class='info-text'>Keine Position ausgewählt.</div>";
    } else {
      const shares = Number(selected.shares || 0) || 0;
      const buy = Number(selected.avg_buy_price || 0) || 0;
      const cur = Number(selected.price || buy || 0) || 0;
      const val = shares * cur;
      const diffPct = buy > 0 ? (((cur - buy) / buy) * 100).toFixed(1) : "0.0";
      const signPct = Number(diffPct) >= 0 ? "+" : "";
      const yearlyEst = (val * (Number(selected.yield_pct || 0) || 0)) / 100;
      const monthlyEst = yearlyEst / 12;
      const depotLabel = selected.depot_name || selected.depot || "Interne Box";
      const brokerLabel = selected.broker ? ` (${selected.broker})` : "";

      detailEl.innerHTML = `
        <div class="pf-detail-title">${escapeHtml(selected.ticker || "")} — ${escapeHtml(selected.name || "")}</div>
        <div><strong>Liegt in:</strong> ${escapeHtml(depotLabel)}${escapeHtml(brokerLabel)}</div>
        <div><strong>Bestand:</strong> ${shares.toFixed(2)} Stk. • <strong>Kauf:</strong> ${buy.toFixed(2)} ${escapeHtml(selected.currency || "EUR")} • <strong>Akt.:</strong> ${cur.toFixed(2)} ${escapeHtml(selected.currency || "EUR")}</div>
        <div><strong>Wert:</strong> ${formatEur(val)} • <strong>Kurs:</strong> ${signPct}${diffPct}%</div>
        <div><strong>Prognose:</strong> ${monthlyEst.toFixed(2)} EUR/M (${yearlyEst.toFixed(2)} EUR/J) • ${escapeHtml(selected.frequency || "Monatlich")}</div>
        <div><strong>Nächster Zahltag:</strong> ${escapeHtml(selected.next_pay_date || "-")}</div>
      `;
    }
  }

  const zuordEl = document.getElementById("pf-depot-zuordnung");
  if (zuordEl) {
    const groups = new Map();
    allPf.forEach((a) => {
      const box = String(a.depot_name || a.depot || "Interne Box").trim() || "Interne Box";
      const brk = String(a.broker || "").trim();
      const key = brk ? `${box} (${brk})` : box;
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(a);
    });

    if (!groups.size) {
      zuordEl.innerHTML = "<div class='info-text'>Keine Depot-Zuordnungen vorhanden.</div>";
    } else {
      zuordEl.innerHTML = Array.from(groups.entries())
        .map(([label, items]) => {
          const boxSum = items.reduce(
            (acc, it) => acc + (Number(it.shares || 0) || 0) * (Number(it.price || it.avg_buy_price || 0) || 0),
            0
          );
          const posList = items
            .map((it) => `${escapeHtml(it.ticker || "")} (${Number(it.shares || 0).toFixed(0)})`)
            .join(", ");
          return `<div class="pf-box-card">
            <div><strong>${escapeHtml(label)}</strong></div>
            <div>Wert: ${formatEur(boxSum)}</div>
            <div>Aktien: ${posList}</div>
          </div>`;
        })
        .join("");
    }
  }
}

function bindPortfolioWorkspaceActions() {
  const scopeSel = document.getElementById("pf-filter-scope");
  if (scopeSel && !scopeSel.dataset.boundPfScope) {
    scopeSel.dataset.boundPfScope = "1";
    scopeSel.addEventListener("change", () => {
      state.pfScope = scopeSel.value;
      renderPortfolioWorkspace();
    });
  }

  const posSel = document.getElementById("pf-detail-pos");
  if (posSel && !posSel.dataset.boundPfPos) {
    posSel.dataset.boundPfPos = "1";
    posSel.addEventListener("change", () => {
      state.pfDetailPos = posSel.value;
      renderPortfolioWorkspace();
    });
  }

  const addBoxBtn = document.getElementById("btn-pf-add-depot-box");
  if (addBoxBtn && !addBoxBtn.dataset.boundAddBox) {
    addBoxBtn.dataset.boundAddBox = "1";
    addBoxBtn.addEventListener("click", async () => {
      const name = window.prompt("Name für neues Depot / Interne Box:");
      if (!name || !name.trim()) return;
      try {
        await api("/api/depots", { method: "POST", body: JSON.stringify({ name: name.trim() }) });
        showToast(`Depot "${name.trim()}" angelegt`);
        await refreshAll();
      } catch (err) {
        showToast(err.message || "Depot konnte nicht angelegt werden");
      }
    });
  }

  const editBtn = document.getElementById("btn-pf-edit");
  if (editBtn && !editBtn.dataset.boundPfEdit) {
    editBtn.dataset.boundPfEdit = "1";
    editBtn.addEventListener("click", async () => {
      const cur = getSelectedPfAsset(getPortfolioPositions());
      if (!cur || !cur.id) return;
      const nextSharesRaw = window.prompt(`Stückzahl für ${cur.ticker}:`, String(cur.shares ?? 0));
      if (nextSharesRaw === null) return;
      const nextBuyRaw = window.prompt(`Kaufkurs für ${cur.ticker}:`, String(cur.avg_buy_price ?? cur.price ?? 0));
      if (nextBuyRaw === null) return;
      const nextDepotRaw = window.prompt(`Depot für ${cur.ticker}:`, String(cur.depot_name || "Interne Box"));
      if (nextDepotRaw === null) return;

      const payload = buildAssetPayload(cur, {
        shares: parseFloat(nextSharesRaw) || 0,
        avg_buy_price: parseFloat(nextBuyRaw) || 0,
        depot_name: nextDepotRaw.trim() || "Interne Box",
        in_portfolio: 1,
      });
      try {
        await api(`/api/assets/${cur.id}`, { method: "PUT", body: JSON.stringify(payload) });
        showToast(`${cur.ticker} aktualisiert`);
        await refreshAll();
      } catch (err) {
        showToast(err.message || "Aktualisierung fehlgeschlagen");
      }
    });
  }

  const movePf = (dir) => {
    const cur = getSelectedPfAsset(getPortfolioPositions());
    if (!cur || !Array.isArray(state.assets)) return;
    const idx = state.assets.findIndex((a) => String(a.id) === String(cur.id));
    const target = idx + dir;
    if (idx < 0 || target < 0 || target >= state.assets.length) return;
    const [moved] = state.assets.splice(idx, 1);
    state.assets.splice(target, 0, moved);
    state.selectedPfId = moved.id;
    renderPortfolioWorkspace();
  };

  const upBtn = document.getElementById("btn-pf-up");
  if (upBtn && !upBtn.dataset.boundPfUp) {
    upBtn.dataset.boundPfUp = "1";
    upBtn.addEventListener("click", () => movePf(-1));
  }

  const downBtn = document.getElementById("btn-pf-down");
  if (downBtn && !downBtn.dataset.boundPfDown) {
    downBtn.dataset.boundPfDown = "1";
    downBtn.addEventListener("click", () => movePf(1));
  }

  const remBtn = document.getElementById("btn-pf-remove");
  if (remBtn && !remBtn.dataset.boundPfRem) {
    remBtn.dataset.boundPfRem = "1";
    remBtn.addEventListener("click", async () => {
      const cur = getSelectedPfAsset(getPortfolioPositions());
      if (!cur || !cur.id) return;
      try {
        await api(`/api/assets/${cur.id}/portfolio-status`, {
          method: "POST",
          body: JSON.stringify({ in_portfolio: 0 }),
        });
        showToast(`${cur.ticker} aus Portfolio entfernt`);
        await refreshAll();
      } catch (err) {
        showToast(err.message || "Entfernen fehlgeschlagen");
      }
    });
  }

  const delBtn = document.getElementById("btn-pf-delete");
  if (delBtn && !delBtn.dataset.boundPfDel) {
    delBtn.dataset.boundPfDel = "1";
    delBtn.addEventListener("click", async () => {
      const cur = getSelectedPfAsset(getPortfolioPositions());
      if (!cur || !cur.id) return;
      try {
        await api(`/api/assets/${cur.id}`, { method: "DELETE" });
        state.selectedPfId = null;
        showToast(`${cur.ticker} gelöscht`);
        await refreshAll();
      } catch (err) {
        showToast(err.message || "Löschen fehlgeschlagen");
      }
    });
  }
}

const _prevRenderBeforePf = typeof renderFinderAndPortfolio === "function" ? renderFinderAndPortfolio : null;
if (_prevRenderBeforePf) {
  renderFinderAndPortfolio = function wrappedPfWorkspaceRenderer() {
    _prevRenderBeforePf();
    renderPortfolioWorkspace();
  };
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", bindPortfolioWorkspaceActions);
} else {
  bindPortfolioWorkspaceActions();
}


function collectFinderInsertData(inPortfolio) {
  const tickerInput = (document.getElementById("ins-ticker")?.value || "").trim();
  const nameInput = (document.getElementById("ins-name")?.value || "").trim();
  const picked = state.selectedExchangeRow || null;

  const ticker = tickerInput || (picked?.ticker || "").trim();
  const name = nameInput || (picked?.name || "").trim() || ticker;
  if (!ticker) return null;

  const qty = parseFloat(document.getElementById("finder-quick-shares")?.value || "10") || 10;
  const priceVal = parseFloat(document.getElementById("ins-price")?.value || "");
  const price = Number.isFinite(priceVal) && priceVal > 0 ? priceVal : Number(picked?.price || 0) || 0;

  return buildAssetPayload({
    ticker,
    isin: (document.getElementById("ins-isin")?.value || picked?.isin || "").trim(),
    name,
    asset_type: document.getElementById("ins-type")?.value || picked?.asset_type || "Aktie",
    sector: (document.getElementById("ins-sector")?.value || picked?.sector || "").trim(),
    country: (document.getElementById("ins-country")?.value || picked?.country || "Deutschland").trim(),
    currency: document.getElementById("ins-currency")?.value || picked?.currency || "EUR",
    price,
    yield_pct: parseFloat(document.getElementById("ins-yield")?.value || picked?.yield_pct || "0") || 0,
    frequency: document.getElementById("ins-freq")?.value || picked?.frequency || "Quartalsweise",
    pay_months: (document.getElementById("ins-pay-months")?.value || "").trim(),
    ter_pct: parseFloat(document.getElementById("ins-ter")?.value || picked?.ter_pct || "0") || 0,
    broker: (document.getElementById("ins-broker")?.value || picked?.exchange || "").trim(),
    in_portfolio: inPortfolio ? 1 : 0,
    shares: inPortfolio ? qty : 0,
    avg_buy_price: price,
  });
}

async function submitFinderInsert(inPortfolio) {
  const payload = collectFinderInsertData(inPortfolio);
  if (!payload) {
    showToast("Bitte zuerst einen Börsenplatz anklicken oder Ticker/Name eingeben");
    return;
  }
  try {
    await api("/api/assets", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    showToast(
      inPortfolio
        ? `${payload.ticker} in Liste & Portfolio eingefügt`
        : `${payload.ticker} in Liste eingefügt`
    );
    const form = document.getElementById("finder-quick-form");
    if (form) form.reset();
    await refreshAll();
  } catch (err) {
    showToast(err.message || "Einfügen fehlgeschlagen");
  }
}

function rebindFinderInsertButtons() {
  const replaceAndBind = (id, handler) => {
    const oldEl = document.getElementById(id);
    if (!oldEl) return;
    const clone = oldEl.cloneNode(true);
    oldEl.parentNode.replaceChild(clone, oldEl);
    clone.addEventListener("click", (e) => {
      e.preventDefault();
      handler();
    });
  };

  replaceAndBind("btn-insert-list", () => submitFinderInsert(false));
  replaceAndBind("btn-insert-portfolio", () => submitFinderInsert(true));

  const oldForm = document.getElementById("finder-quick-form");
  if (oldForm && !oldForm.dataset.boundCleanSubmit) {
    oldForm.dataset.boundCleanSubmit = "1";
    oldForm.addEventListener("submit", (e) => {
      e.preventDefault();
      submitFinderInsert(true);
    });
  }
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", rebindFinderInsertButtons);
} else {
  rebindFinderInsertButtons();
}
