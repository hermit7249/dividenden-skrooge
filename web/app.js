const state = {
  activeTab: "dashboard",
  assetFilter: "portfolio",
  assets: [],
  dividends: [],
  depots: [],
  brokers: [],
  newsSources: [],
  settings: {},
  overview: null,
};

function showToast(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(window.__toastTimer);
  window.__toastTimer = setTimeout(() => el.classList.add("hidden"), 2800);
}

async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || "API-Fehler");
  }
  return res.json();
}

function fmtEur(val) {
  const n = Number(val || 0);
  return `${n.toLocaleString("de-DE", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} €`;
}

function escapeHtml(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function setTab(tabName) {
  state.activeTab = tabName;
  document.querySelectorAll(".nav-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.tab === tabName);
  });
  document.querySelectorAll(".tab-panel").forEach((p) => {
    p.classList.toggle("active", p.id === `tab-${tabName}`);
  });
  const activeBtn = document.querySelector(`.nav-btn[data-tab="${tabName}"]`);
  document.getElementById("page-title").textContent = activeBtn ? activeBtn.textContent : tabName;
}

async function loadAll() {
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

    document.getElementById("db-status").textContent = `DB verbunden (${health.status})`;
    renderDashboard();
    renderAssets();
    renderDividends();
    renderDepotsAndBrokers();
    renderNewsSources();
    renderSettings();
  } catch (e) {
    document.getElementById("db-status").textContent = "DB-Fehler";
    showToast(e.message);
  }
}

function renderDashboard() {
  const ov = state.overview;
  if (!ov) return;
  const k = ov.kpis;
  const s = ov.settings || {};

  const kpiGrid = document.getElementById("kpi-grid");
  const showKpis = String(s.dash_show_kpis ?? "1") !== "0";
  kpiGrid.classList.toggle("hidden", !showKpis);
  kpiGrid.innerHTML = `
    <div class="kpi-card">
      <div class="kpi-label">Depotwert (Portfolio)</div>
      <div class="kpi-value">${fmtEur(k.portfolio_value_eur)}</div>
      <div class="kpi-sub">Einstand: ${fmtEur(k.invested_eur)}</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Prognose / Jahr (Brutto)</div>
      <div class="kpi-value">${fmtEur(k.projected_annual_gross_eur)}</div>
      <div class="kpi-sub">Ø Monat: ${fmtEur(k.projected_monthly_avg_eur)}</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Prognose / Jahr (Netto gesch.)</div>
      <div class="kpi-value">${fmtEur(k.projected_annual_net_eur)}</div>
      <div class="kpi-sub">Steuer gesch.: ${fmtEur(k.estimated_annual_tax_eur)}</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Vereinnahmt (Netto EUR)</div>
      <div class="kpi-value">${fmtEur(k.realized_net_eur)}</div>
      <div class="kpi-sub">Brutto: ${fmtEur(k.realized_gross_eur)} · ${k.dividends_count} Zahlungen</div>
    </div>
  `;

  const chartCard = document.getElementById("chart-card");
  const showChart = String(s.dash_show_chart ?? "1") !== "0";
  chartCard.classList.toggle("hidden", !showChart);
  const maxVal = Math.max(1, ...ov.months.map((m) => Number(m.amount_eur || 0)));
  document.getElementById("monthly-chart").innerHTML = ov.months
    .map((m) => {
      const pct = Math.round((Number(m.amount_eur || 0) / maxVal) * 100);
      return `
        <div class="month-col">
          <div class="month-val">${Number(m.amount_eur || 0).toFixed(0)}€</div>
          <div class="month-bar-wrap">
            <div class="month-bar" style="height: ${pct}%"></div>
          </div>
          <div class="month-lbl">${m.label}</div>
        </div>
      `;
    })
    .join("");

  const hBox = document.getElementById("horizons-box");
  if (Array.isArray(ov.horizons) && ov.horizons.length) {
    hBox.innerHTML = ov.horizons
      .map(
        (h) => `
        <div class="list-row">
          <div><strong>${escapeHtml(h.label ?? h.years ?? "Horizont")}</strong></div>
          <div class="muted">Wert: ${fmtEur(h.projected_value_eur ?? h.value_eur ?? 0)} · Dividende/J.: ${fmtEur(h.projected_annual_dividend_eur ?? h.annual_dividend_eur ?? 0)}</div>
        </div>
      `
      )
      .join("");
  } else {
    hBox.innerHTML = `<div class="muted">Keine Horizontdaten vorhanden.</div>`;
  }

  const tableCard = document.getElementById("table-card");
  const showTable = String(s.dash_show_table ?? "1") !== "0";
  tableCard.classList.toggle("hidden", !showTable);
  const baBox = document.getElementById("broker-analysis-box");
  const rows = Array.isArray(ov.broker_analysis?.rows)
    ? ov.broker_analysis.rows
    : Array.isArray(ov.broker_analysis)
    ? ov.broker_analysis
    : [];
  if (rows.length) {
    baBox.innerHTML = rows
      .map(
        (r) => `
        <div class="list-row">
          <div><strong>${escapeHtml(r.broker ?? r.name ?? "Unbekannt")}</strong></div>
          <div class="muted">${escapeHtml(JSON.stringify(r))}</div>
        </div>
      `
      )
      .join("");
  } else {
    baBox.innerHTML = `<div class="muted">Keine Broker-Auswertungseinträge vorhanden.</div>`;
  }
}

function renderAssets() {
  const filtered =
    state.assetFilter === "portfolio"
      ? state.assets.filter((a) => Number(a.in_portfolio) === 1)
      : state.assets;

  const tbody = document.getElementById("assets-tbody");
  tbody.innerHTML = filtered
    .map(
      (a) => `
      <tr>
        <td><strong>${escapeHtml(a.ticker)}</strong></td>
        <td>${escapeHtml(a.name)}</td>
        <td><span class="badge">${escapeHtml(a.asset_type || "Aktie")}</span></td>
        <td>${Number(a.price || 0).toFixed(2)} ${escapeHtml(a.currency || "EUR")}</td>
        <td>${Number(a.yield_pct || 0).toFixed(2)} %</td>
        <td>${Number(a.shares || 0)}</td>
        <td>${Number(a.avg_buy_price || 0).toFixed(2)}</td>
        <td>${escapeHtml([a.depot_name, a.broker].filter(Boolean).join(" / ") || "-")}</td>
        <td>
          <button class="btn btn-sm" onclick="toggleAssetPortfolio(${a.id}, ${Number(a.in_portfolio) === 1 ? 0 : 1})">
            ${Number(a.in_portfolio) === 1 ? "Portfolio" : "Watchlist"}
          </button>
        </td>
        <td>
          <button class="btn btn-sm" onclick="openAssetEdit(${a.id})">Edit</button>
          <button class="btn btn-sm btn-danger" onclick="deleteAsset(${a.id})">Löschen</button>
        </td>
      </tr>
    `
    )
    .join("");
}

function openAssetForm(asset = null) {
  const form = document.getElementById("asset-form");
  form.classList.remove("hidden");
  document.getElementById("asset-form-title").textContent = asset ? `Asset bearbeiten (#${asset.id})` : "Asset anlegen";
  document.getElementById("asset-id").value = asset ? asset.id : "";
  document.getElementById("asset-ticker").value = asset ? asset.ticker : "";
  document.getElementById("asset-name").value = asset ? asset.name : "";
  document.getElementById("asset-isin").value = asset ? asset.isin || "" : "";
  document.getElementById("asset-type").value = asset ? asset.asset_type || "Aktie" : "Aktie";
  document.getElementById("asset-currency").value = asset ? asset.currency || "EUR" : "EUR";
  document.getElementById("asset-price").value = asset ? asset.price ?? 0 : 0;
  document.getElementById("asset-yield").value = asset ? asset.yield_pct ?? 0 : 0;
  document.getElementById("asset-frequency").value = asset ? asset.frequency || "Quartalsweise" : "Quartalsweise";
  document.getElementById("asset-pay-months").value = asset ? asset.pay_months || "" : "";
  document.getElementById("asset-ter").value = asset ? asset.ter_pct ?? 0 : 0;
  document.getElementById("asset-shares").value = asset ? asset.shares ?? 0 : 0;
  document.getElementById("asset-avg-buy").value = asset ? asset.avg_buy_price ?? 0 : 0;
  document.getElementById("asset-broker").value = asset ? asset.broker || "" : "";
  document.getElementById("asset-depot").value = asset ? asset.depot_name || "" : "";
  document.getElementById("asset-next-pay").value = asset ? asset.next_pay_date || "" : "";
  document.getElementById("asset-in-portfolio").value = asset ? String(Number(asset.in_portfolio) === 1 ? 1 : 0) : "1";
  document.getElementById("asset-desc").value = asset ? asset.description || "" : "";
}

window.openAssetEdit = function (id) {
  const item = state.assets.find((a) => Number(a.id) === Number(id));
  if (item) openAssetForm(item);
};

window.toggleAssetPortfolio = async function (id, nextStatus) {
  await api(`/api/assets/${id}/portfolio-status`, {
    method: "POST",
    body: JSON.stringify({ in_portfolio: nextStatus }),
  });
  showToast("Portfolio-Status aktualisiert");
  await loadAll();
};

window.deleteAsset = async function (id) {
  await api(`/api/assets/${id}`, { method: "DELETE" });
  showToast("Asset gelöscht");
  await loadAll();
};

function renderDividends() {
  const tbody = document.getElementById("dividends-tbody");
  tbody.innerHTML = state.dividends
    .map(
      (d) => `
      <tr>
        <td>${escapeHtml(d.pay_date || "-")}</td>
        <td><strong>${escapeHtml(d.ticker)}</strong></td>
        <td>${escapeHtml(d.asset_name || "")}</td>
        <td>${Number(d.gross_amount || 0).toFixed(2)} ${escapeHtml(d.currency || "EUR")}</td>
        <td>${Number(d.tax_total || 0).toFixed(2)}</td>
        <td><strong>${fmtEur(d.computed_net_eur ?? d.net_eur ?? 0)}</strong></td>
        <td>${escapeHtml([d.depot_name, d.broker].filter(Boolean).join(" / ") || "-")}</td>
        <td><span class="badge">${escapeHtml(d.status || "Ausgezahlt")}</span></td>
        <td>
          <button class="btn btn-sm" onclick="openDivEdit(${d.id})">Edit</button>
          <button class="btn btn-sm btn-danger" onclick="deleteDiv(${d.id})">Löschen</button>
        </td>
      </tr>
    `
    )
    .join("");
}

function openDivForm(div = null) {
  const form = document.getElementById("div-form");
  form.classList.remove("hidden");
  document.getElementById("div-form-title").textContent = div ? `Dividende bearbeiten (#${div.id})` : "Dividende erfassen";
  document.getElementById("div-id").value = div ? div.id : "";
  document.getElementById("div-ticker").value = div ? div.ticker : "";
  document.getElementById("div-asset-name").value = div ? div.asset_name || "" : "";
  document.getElementById("div-pay-date").value = div ? div.pay_date || "" : "";
  document.getElementById("div-ex-date").value = div ? div.ex_date || "" : "";
  document.getElementById("div-status").value = div ? div.status || "Ausgezahlt" : "Ausgezahlt";
  document.getElementById("div-shares").value = div ? div.shares ?? 0 : 0;
  document.getElementById("div-gross").value = div ? div.gross_amount ?? 0 : 0;
  document.getElementById("div-currency").value = div ? div.currency || "EUR" : "EUR";
  document.getElementById("div-fx").value = div ? div.fx_to_eur ?? 1.0 : 1.0;
  document.getElementById("div-tax").value = div ? div.tax_total ?? 0 : 0;
  document.getElementById("div-net-eur").value = div && div.net_eur != null ? div.net_eur : "";
  document.getElementById("div-broker").value = div ? div.broker || "" : "";
  document.getElementById("div-depot").value = div ? div.depot_name || "" : "";
}

window.openDivEdit = function (id) {
  const item = state.dividends.find((d) => Number(d.id) === Number(id));
  if (item) openDivForm(item);
};

window.deleteDiv = async function (id) {
  await api(`/api/dividends/${id}`, { method: "DELETE" });
  showToast("Dividende gelöscht");
  await loadAll();
};

function renderDepotsAndBrokers() {
  document.getElementById("depots-list").innerHTML = state.depots
    .map(
      (dp) => `
      <div class="list-row">
        <div>
          <strong>${escapeHtml(dp.name)}</strong>
          <div class="muted">${escapeHtml([dp.broker, dp.depot_type, dp.currency].filter(Boolean).join(" · "))}</div>
        </div>
        <button class="btn btn-sm btn-danger" onclick="deleteDepot(${dp.id})">Löschen</button>
      </div>
    `
    )
    .join("");

  document.getElementById("brokers-list").innerHTML = state.brokers
    .map(
      (br) => `
      <div class="list-row">
        <div>
          <strong>${escapeHtml(br.name)}</strong>
          <div class="muted">Gebühr: ${fmtEur(br.fee_eur)} · ${escapeHtml(br.country || "Deutschland")}</div>
        </div>
        <button class="btn btn-sm btn-danger" onclick="deleteBroker(${br.id})">Löschen</button>
      </div>
    `
    )
    .join("");
}

window.deleteDepot = async function (id) {
  await api(`/api/depots/${id}`, { method: "DELETE" });
  showToast("Depot gelöscht");
  await loadAll();
};

window.deleteBroker = async function (id) {
  await api(`/api/brokers/${id}`, { method: "DELETE" });
  showToast("Broker gelöscht");
  await loadAll();
};

function renderNewsSources() {
  document.getElementById("news-list").innerHTML = state.newsSources
    .map(
      (ns) => `
      <div class="list-row">
        <div>
          <strong>${escapeHtml(ns.name)}</strong>
          <div class="muted"><a href="${escapeHtml(ns.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(ns.url)}</a></div>
        </div>
        <button class="btn btn-sm btn-danger" onclick="deleteNewsSource(${ns.id})">Löschen</button>
      </div>
    `
    )
    .join("");
}

window.deleteNewsSource = async function (id) {
  await api(`/api/news-sources/${id}`, { method: "DELETE" });
  showToast("News-Quelle gelöscht");
  await loadAll();
};

function renderSettings() {
  const s = state.settings || {};
  Object.keys(s).forEach((k) => {
    const input = document.getElementById(`set-${k}`);
    if (input) input.value = s[k];
  });
}

document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.addEventListener("click", () => setTab(btn.dataset.tab));
  });

  document.getElementById("btn-refresh").addEventListener("click", loadAll);

  document.querySelectorAll("[data-asset-filter]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.assetFilter = btn.dataset.assetFilter;
      document.querySelectorAll("[data-asset-filter]").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      renderAssets();
    });
  });

  document.getElementById("btn-new-asset").addEventListener("click", () => openAssetForm(null));
  document.getElementById("btn-cancel-asset").addEventListener("click", () => {
    document.getElementById("asset-form").classList.add("hidden");
  });

  document.getElementById("asset-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const id = document.getElementById("asset-id").value;
    const payload = {
      ticker: document.getElementById("asset-ticker").value.trim(),
      name: document.getElementById("asset-name").value.trim(),
      isin: document.getElementById("asset-isin").value.trim(),
      asset_type: document.getElementById("asset-type").value.trim() || "Aktie",
      currency: document.getElementById("asset-currency").value.trim() || "EUR",
      price: Number(document.getElementById("asset-price").value || 0),
      yield_pct: Number(document.getElementById("asset-yield").value || 0),
      frequency: document.getElementById("asset-frequency").value.trim() || "Quartalsweise",
      pay_months: document.getElementById("asset-pay-months").value.trim(),
      ter_pct: Number(document.getElementById("asset-ter").value || 0),
      shares: Number(document.getElementById("asset-shares").value || 0),
      avg_buy_price: Number(document.getElementById("asset-avg-buy").value || 0),
      broker: document.getElementById("asset-broker").value.trim(),
      depot_name: document.getElementById("asset-depot").value.trim(),
      next_pay_date: document.getElementById("asset-next-pay").value.trim(),
      in_portfolio: Number(document.getElementById("asset-in-portfolio").value || 1),
      description: document.getElementById("asset-desc").value.trim(),
    };
    if (id) {
      await api(`/api/assets/${id}`, { method: "PUT", body: JSON.stringify(payload) });
      showToast("Asset aktualisiert");
    } else {
      await api("/api/assets", { method: "POST", body: JSON.stringify(payload) });
      showToast("Asset angelegt");
    }
    document.getElementById("asset-form").classList.add("hidden");
    await loadAll();
  });

  document.getElementById("btn-new-div").addEventListener("click", () => openDivForm(null));
  document.getElementById("btn-cancel-div").addEventListener("click", () => {
    document.getElementById("div-form").classList.add("hidden");
  });

  document.getElementById("div-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const id = document.getElementById("div-id").value;
    const netRaw = document.getElementById("div-net-eur").value.trim();
    const payload = {
      ticker: document.getElementById("div-ticker").value.trim(),
      asset_name: document.getElementById("div-asset-name").value.trim(),
      pay_date: document.getElementById("div-pay-date").value,
      ex_date: document.getElementById("div-ex-date").value,
      status: document.getElementById("div-status").value,
      shares: Number(document.getElementById("div-shares").value || 0),
      gross_amount: Number(document.getElementById("div-gross").value || 0),
      currency: document.getElementById("div-currency").value.trim() || "EUR",
      fx_to_eur: Number(document.getElementById("div-fx").value || 1.0),
      tax_total: Number(document.getElementById("div-tax").value || 0),
      net_eur: netRaw === "" ? null : Number(netRaw),
      broker: document.getElementById("div-broker").value.trim(),
      depot_name: document.getElementById("div-depot").value.trim(),
    };
    if (id) {
      await api(`/api/dividends/${id}`, { method: "PUT", body: JSON.stringify(payload) });
      showToast("Dividende aktualisiert");
    } else {
      await api("/api/dividends", { method: "POST", body: JSON.stringify(payload) });
      showToast("Dividende gespeichert");
    }
    document.getElementById("div-form").classList.add("hidden");
    await loadAll();
  });

  document.getElementById("btn-new-depot").addEventListener("click", () => {
    document.getElementById("depot-form").classList.toggle("hidden");
  });
  document.getElementById("btn-cancel-depot").addEventListener("click", () => {
    document.getElementById("depot-form").classList.add("hidden");
  });
  document.getElementById("depot-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    await api("/api/depots", {
      method: "POST",
      body: JSON.stringify({
        name: document.getElementById("depot-name").value.trim(),
        broker: document.getElementById("depot-broker").value.trim(),
        depot_type: document.getElementById("depot-type").value.trim() || "Wertpapierdepot",
        currency: document.getElementById("depot-currency").value.trim() || "EUR",
        note: document.getElementById("depot-note").value.trim(),
      }),
    });
    e.target.reset();
    document.getElementById("depot-form").classList.add("hidden");
    showToast("Depot angelegt");
    await loadAll();
  });

  document.getElementById("btn-new-broker").addEventListener("click", () => {
    document.getElementById("broker-form").classList.toggle("hidden");
  });
  document.getElementById("btn-cancel-broker").addEventListener("click", () => {
    document.getElementById("broker-form").classList.add("hidden");
  });
  document.getElementById("broker-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    await api("/api/brokers", {
      method: "POST",
      body: JSON.stringify({
        name: document.getElementById("broker-name").value.trim(),
        fee_eur: Number(document.getElementById("broker-fee").value || 0.99),
        country: document.getElementById("broker-country").value.trim() || "Deutschland",
      }),
    });
    e.target.reset();
    document.getElementById("broker-form").classList.add("hidden");
    showToast("Broker angelegt");
    await loadAll();
  });

  document.getElementById("news-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    await api("/api/news-sources", {
      method: "POST",
      body: JSON.stringify({
        name: document.getElementById("news-name").value.trim(),
        url: document.getElementById("news-url").value.trim(),
      }),
    });
    e.target.reset();
    showToast("News-Quelle hinzugefügt");
    await loadAll();
  });

  document.getElementById("settings-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const keys = [
      "base_currency",
      "data_source",
      "auto_sync",
      "abgeltungssteuer_pct",
      "soli_pct",
      "freibetrag_eur",
      "skrooge_export_dir",
      "dash_show_kpis",
      "dash_show_chart",
      "dash_show_table",
    ];
    const updates = {};
    keys.forEach((k) => {
      const el = document.getElementById(`set-${k}`);
      if (el) updates[k] = el.value;
    });
    await api("/api/settings", { method: "PUT", body: JSON.stringify(updates) });
    showToast("Einstellungen gespeichert");
    await loadAll();
  });

  loadAll();
});
