import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from core.finance import (
    analyze_portfolio_vs_broker,
    calc_asset_projected_annual_gross,
    calc_asset_projected_monthly_eur,
    calc_dividend_net_eur,
    project_horizons,
    to_eur,
)
from db.database import DEFAULT_DB_PATH, Database

BASE_DIR = Path(__file__).resolve().parent
WEB_DIR = BASE_DIR / "web"

env_db = os.environ.get("DIVIDEND_DB_PATH", "").strip()
if env_db:
    DB_PATH = Path(env_db)
elif (BASE_DIR / "data" / "dividends.db").exists():
    DB_PATH = BASE_DIR / "data" / "dividends.db"
else:
    DB_PATH = Path(DEFAULT_DB_PATH)

DB_PATH.parent.mkdir(parents=True, exist_ok=True)
import threading

_DB_LOCK = threading.Lock()

class _ThreadSafeDB:
    def __init__(self, path: Path):
        self._path = path
    def _connect(self):
        con = sqlite3.connect(self._path, check_same_thread=False)
        con.row_factory = sqlite3.Row
        return con
    def __getattr__(self, name: str):
        def _call(*args, **kwargs):
            with _DB_LOCK:
                inst = Database(self._path)
                try:
                    return getattr(inst, name)(*args, **kwargs)
                finally:
                    inst.conn.close()
        return _call

import sqlite3
db = _ThreadSafeDB(DB_PATH)

app = FastAPI(title="Dividenden Skrooge Web API", version="1.0.0")


class AssetPayload(BaseModel):
    ticker: str
    isin: str = ""
    name: str
    asset_type: str = "Aktie"
    sector: str = ""
    country: str = "Deutschland"
    currency: str = "EUR"
    price: float = 0.0
    yield_pct: float = 0.0
    frequency: str = "Quartalsweise"
    pay_months: str = ""
    ter_pct: float = 0.0
    broker: str = ""
    depot_name: str = ""
    in_portfolio: int = 1
    shares: float = 0.0
    avg_buy_price: float = 0.0
    next_pay_date: str = ""
    description: str = ""


class PortfolioStatusPayload(BaseModel):
    in_portfolio: int


class DividendPayload(BaseModel):
    ticker: str
    asset_name: str = ""
    frequency: str = "Quartalsweise"
    ex_date: str = ""
    pay_date: str = ""
    status: str = "Ausgezahlt"
    shares: float = 0.0
    gross_amount: float = 0.0
    currency: str = "EUR"
    fx_to_eur: float = 1.0
    tax_total: float = 0.0
    net_eur: float | None = None
    broker: str = ""
    depot_name: str = ""


class DepotPayload(BaseModel):
    name: str
    broker: str = ""
    depot_type: str = "Wertpapierdepot"
    currency: str = "EUR"
    note: str = ""


class BrokerPayload(BaseModel):
    name: str
    fee_eur: float = 0.99
    country: str = "Deutschland"


class NewsSourcePayload(BaseModel):
    name: str
    url: str


def _rows_to_dicts(cursor, rows) -> list[dict[str, Any]]:
    cols = [d[0] for d in cursor.description] if cursor.description else []
    return [dict(zip(cols, r)) for r in rows]


def _query_all(sql: str, params: tuple = ()) -> list[dict[str, Any]]:
    with db._connect() as con:
        cur = con.execute(sql, params)
        return _rows_to_dicts(cur, cur.fetchall())


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "db_path": str(DB_PATH)}


@app.get("/api/overview")
def get_overview() -> dict[str, Any]:
    settings = db.get_settings()
    assets = _query_all("SELECT * FROM assets ORDER BY sort_order ASC, id ASC")
    dividends = _query_all("SELECT * FROM dividends ORDER BY pay_date DESC, id DESC")
    depots = _query_all("SELECT * FROM depots ORDER BY sort_order ASC, id ASC")
    brokers = _query_all("SELECT * FROM brokers ORDER BY sort_order ASC, id ASC")
    portfolio_assets = [a for a in assets if int(a.get("in_portfolio") or 0) == 1]

    monthly_totals = {m: 0.0 for m in range(1, 13)}
    projected_annual_gross_eur = 0.0
    portfolio_value_eur = 0.0
    invested_eur = 0.0

    for a in portfolio_assets:
        shares = float(a.get("shares") or 0.0)
        price = float(a.get("price") or 0.0)
        avg_buy = float(a.get("avg_buy_price") or price)
        currency = a.get("currency") or "EUR"
        portfolio_value_eur += to_eur(shares * price, currency)
        invested_eur += to_eur(shares * avg_buy, currency)
        projected_annual_gross_eur += to_eur(calc_asset_projected_annual_gross(a), currency)
        for m, val in calc_asset_projected_monthly_eur(a).items():
            monthly_totals[m] += float(val or 0.0)

    tax_rate = float(settings.get("abgeltungssteuer_pct") or 25.0) / 100.0
    soli_rate = float(settings.get("soli_pct") or 5.5) / 100.0
    freibetrag_eur = float(settings.get("freibetrag_eur") or 1000.0)
    taxable_gain_eur = max(0.0, projected_annual_gross_eur - freibetrag_eur)
    estimated_tax_eur = taxable_gain_eur * tax_rate * (1.0 + soli_rate)
    projected_annual_net_eur = max(0.0, projected_annual_gross_eur - estimated_tax_eur)

    realized_gross_eur = 0.0
    realized_net_eur = 0.0
    for d in dividends:
        gross = float(d.get("gross_amount") or 0.0)
        curr = d.get("currency") or "EUR"
        fx = float(d.get("fx_to_eur") or 0.0) or None
        tax = float(d.get("tax_total") or 0.0)
        realized_gross_eur += gross * fx if fx else to_eur(gross, curr)
        net_val = d.get("net_eur")
        realized_net_eur += float(net_val) if net_val is not None and float(net_val) != 0.0 else calc_dividend_net_eur(gross, curr, tax, fx)

    return {
        "kpis": {
            "portfolio_value_eur": round(portfolio_value_eur, 2),
            "invested_eur": round(invested_eur, 2),
            "projected_annual_gross_eur": round(projected_annual_gross_eur, 2),
            "projected_annual_net_eur": round(projected_annual_net_eur, 2),
            "projected_monthly_avg_eur": round(projected_annual_gross_eur / 12.0, 2),
            "estimated_annual_tax_eur": round(estimated_tax_eur, 2),
            "realized_gross_eur": round(realized_gross_eur, 2),
            "realized_net_eur": round(realized_net_eur, 2),
            "dividends_count": len(dividends),
            "depots_count": len(depots),
            "brokers_count": len(brokers),
        },
        "months": [
            {
                "month": m,
                "label": ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"][m - 1],
                "amount_eur": round(monthly_totals[m], 2),
            }
            for m in range(1, 13)
        ],
        "horizons": project_horizons(portfolio_value_eur, projected_annual_gross_eur, 0.0, 0.0),
        "broker_analysis": analyze_portfolio_vs_broker(portfolio_assets, dividends),
        "settings": settings,
    }


@app.get("/api/assets")
def list_assets(only_portfolio: bool = False) -> list[dict[str, Any]]:
    sql = "SELECT * FROM assets WHERE in_portfolio = 1 ORDER BY sort_order ASC, id ASC" if only_portfolio else "SELECT * FROM assets ORDER BY sort_order ASC, id ASC"
    return _query_all(sql)


@app.post("/api/assets", status_code=201)
def create_asset(payload: AssetPayload) -> dict[str, Any]:
    asset_id = db.add_custom_asset(payload.model_dump())
    return _query_all("SELECT * FROM assets WHERE id = ?", (asset_id,))[0]


@app.put("/api/assets/{asset_id}")
def edit_asset(asset_id: int, payload: AssetPayload) -> dict[str, Any]:
    if not _query_all("SELECT id FROM assets WHERE id = ?", (asset_id,)):
        raise HTTPException(status_code=404, detail="Asset nicht gefunden")
    db.update_asset(asset_id, payload.model_dump())
    return _query_all("SELECT * FROM assets WHERE id = ?", (asset_id,))[0]


@app.delete("/api/assets/{asset_id}")
def remove_asset(asset_id: int) -> dict[str, Any]:
    if not _query_all("SELECT id FROM assets WHERE id = ?", (asset_id,)):
        raise HTTPException(status_code=404, detail="Asset nicht gefunden")
    db.delete_asset(asset_id)
    return {"deleted": True, "id": asset_id}


@app.post("/api/assets/{asset_id}/portfolio-status")
def toggle_portfolio_status(asset_id: int, payload: PortfolioStatusPayload) -> dict[str, Any]:
    if not _query_all("SELECT id FROM assets WHERE id = ?", (asset_id,)):
        raise HTTPException(status_code=404, detail="Asset nicht gefunden")
    db.set_portfolio_status(asset_id, int(payload.in_portfolio))
    return _query_all("SELECT * FROM assets WHERE id = ?", (asset_id,))[0]


@app.get("/api/dividends")
def list_dividends() -> list[dict[str, Any]]:
    rows = _query_all("SELECT * FROM dividends ORDER BY pay_date DESC, id DESC")
    for r in rows:
        gross = float(r.get("gross_amount") or 0.0)
        curr = r.get("currency") or "EUR"
        fx = float(r.get("fx_to_eur") or 0.0) or None
        tax = float(r.get("tax_total") or 0.0)
        r["computed_net_eur"] = round(
            float(r["net_eur"]) if r.get("net_eur") is not None and float(r.get("net_eur") or 0.0) != 0.0
            else calc_dividend_net_eur(gross, curr, tax, fx),
            2,
        )
    return rows


@app.post("/api/dividends", status_code=201)
def create_dividend(payload: DividendPayload) -> dict[str, Any]:
    data = payload.model_dump()
    if data.get("net_eur") is None:
        data["net_eur"] = calc_dividend_net_eur(data["gross_amount"], data["currency"], data["tax_total"], data["fx_to_eur"] or None)
    div_id = db.add_dividend(data)
    return _query_all("SELECT * FROM dividends WHERE id = ?", (div_id,))[0]


@app.put("/api/dividends/{div_id}")
def edit_dividend(div_id: int, payload: DividendPayload) -> dict[str, Any]:
    if not _query_all("SELECT id FROM dividends WHERE id = ?", (div_id,)):
        raise HTTPException(status_code=404, detail="Dividende nicht gefunden")
    data = payload.model_dump()
    if data.get("net_eur") is None:
        data["net_eur"] = calc_dividend_net_eur(data["gross_amount"], data["currency"], data["tax_total"], data["fx_to_eur"] or None)
    db.update_dividend(div_id, data)
    return _query_all("SELECT * FROM dividends WHERE id = ?", (div_id,))[0]


@app.delete("/api/dividends/{div_id}")
def remove_dividend(div_id: int) -> dict[str, Any]:
    if not _query_all("SELECT id FROM dividends WHERE id = ?", (div_id,)):
        raise HTTPException(status_code=404, detail="Dividende nicht gefunden")
    db.delete_dividend(div_id)
    return {"deleted": True, "id": div_id}


@app.get("/api/depots")
def list_depots() -> list[dict[str, Any]]:
    return _query_all("SELECT * FROM depots ORDER BY sort_order ASC, id ASC")


@app.post("/api/depots", status_code=201)
def create_depot(payload: DepotPayload) -> dict[str, Any]:
    depot_id = db.add_depot(payload.name, payload.broker, payload.depot_type, payload.currency, payload.note)
    return _query_all("SELECT * FROM depots WHERE id = ?", (depot_id,))[0]


@app.delete("/api/depots/{depot_id}")
def remove_depot(depot_id: int) -> dict[str, Any]:
    if not _query_all("SELECT id FROM depots WHERE id = ?", (depot_id,)):
        raise HTTPException(status_code=404, detail="Depot nicht gefunden")
    db.delete_depot(depot_id)
    return {"deleted": True, "id": depot_id}


@app.get("/api/brokers")
def list_brokers() -> list[dict[str, Any]]:
    return _query_all("SELECT * FROM brokers ORDER BY sort_order ASC, id ASC")


@app.post("/api/brokers", status_code=201)
def create_broker(payload: BrokerPayload) -> dict[str, Any]:
    broker_id = db.add_broker(payload.name, payload.fee_eur, payload.country)
    return _query_all("SELECT * FROM brokers WHERE id = ?", (broker_id,))[0]


@app.delete("/api/brokers/{broker_id}")
def remove_broker(broker_id: int) -> dict[str, Any]:
    if not _query_all("SELECT id FROM brokers WHERE id = ?", (broker_id,)):
        raise HTTPException(status_code=404, detail="Broker nicht gefunden")
    db.delete_broker(broker_id)
    return {"deleted": True, "id": broker_id}


import html
import re
import urllib.request
import xml.etree.ElementTree as ET


def _clean_text(val: str) -> str:
    txt = re.sub(r"<[^>]+>", " ", html.unescape(val or ""))
    txt = re.sub(r"data-push=[^\s]+", " ", txt)
    txt = re.sub(r"[\"\x27][^\"\x27]*[\"\x27]\s*>", " ", txt)
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt


def _fetch_source_items(source: dict[str, Any], limit: int = 8) -> list[dict[str, Any]]:
    name = str(source.get("name") or "Quelle").strip()
    url = str(source.get("url") or "").strip()
    if not url:
        return []
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) Donovia/1.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=6) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    except Exception as exc:
        return [{
            "title": f"{name} — Direktansicht / Quelle öffnen",
            "source": name,
            "url": url,
            "date": "",
            "summary": f"Direkter Abruf im Hintergrund blockiert ({exc}). Nutze den integrierten Viewer oder öffne die Seite direkt.",
        }]

    items: list[dict[str, Any]] = []
    try:
        root = ET.fromstring(raw)
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        for elem in root.findall(".//item")[:limit]:
            title = _clean_text(elem.findtext("title") or "")
            link = (elem.findtext("link") or url).strip()
            pub = _clean_text(elem.findtext("pubDate") or elem.findtext("dc:date") or "")
            desc = _clean_text(elem.findtext("description") or "")[:220]
            if title and "data-push" not in title.lower():
                items.append({"title": title, "source": name, "url": link, "date": pub, "summary": desc})
        if not items:
            for entry in root.findall(".//atom:entry", ns)[:limit]:
                title = _clean_text(entry.findtext("atom:title", namespaces=ns) or "")
                link_el = entry.find("atom:link", ns)
                link = (link_el.attrib.get("href") if link_el is not None else url) or url
                pub = _clean_text(entry.findtext("atom:updated", namespaces=ns) or entry.findtext("atom:published", namespaces=ns) or "")
                summary = _clean_text(entry.findtext("atom:summary", namespaces=ns) or "")[:220]
                if title:
                    items.append({"title": title, "source": name, "url": link, "date": pub, "summary": summary})
        if items:
            return items
    except ET.ParseError:
        pass

    seen_titles: set[str] = set()
    for m in re.finditer(r"<a[^>]+href=[\"\']([^\"\']+)[\"\'][^>]*>(.*?)</a>", raw, flags=re.IGNORECASE | re.DOTALL):
        href = m.group(1).strip()
        raw_inner = m.group(2)
        if "data-push" in raw_inner.lower() or "ls;quotes" in raw_inner.lower():
            continue
        txt = _clean_text(raw_inner)
        if len(txt) < 22 or len(txt) > 130 or txt.lower() in seen_titles:
            continue
        if href.startswith("/"):
            base_m = re.match(r"^(https?://[^/]+)", url)
            if base_m:
                href = base_m.group(1) + href
        elif not href.startswith("http"):
            continue
        seen_titles.add(txt.lower())
        items.append({"title": txt, "source": name, "url": href, "date": "", "summary": f"Meldung von {name} — im Viewer oder Tab öffnen."})
        if len(items) >= limit:
            break

    title_m = re.search(r"<title[^>]*>(.*?)</title>", raw, flags=re.IGNORECASE | re.DOTALL)
    page_title = _clean_text(title_m.group(1)) if title_m else name
    items.insert(0, {
        "title": f"Startseite öffnen: {page_title or name}",
        "source": name,
        "url": url,
        "date": "Direktlink",
        "summary": "Öffnet die Zielseite direkt im integrierten Browser-Rahmen oder in einem neuen Tab.",
    })
    return items[:limit]


@app.get("/api/news-feed")
def get_news_feed(q: str = "", source: str = "") -> list[dict[str, Any]]:
    sources = _query_all("SELECT id, name, url FROM news_sources ORDER BY id ASC")
    all_items: list[dict[str, Any]] = []
    for s in sources:
        if source and str(s.get("name") or "").lower() != source.lower():
            continue
        all_items.extend(_fetch_source_items(s))
    q_low = q.strip().lower()
    if q_low:
        all_items = [
            it for it in all_items
            if q_low in (it.get("title", "") + " " + it.get("summary", "") + " " + it.get("source", "")).lower()
        ]
    return all_items


@app.get("/api/news-sources")
def list_news_sources() -> list[dict[str, Any]]:
    return _query_all("SELECT * FROM news_sources ORDER BY sort_order ASC, id ASC")


@app.post("/api/news-sources", status_code=201)
def create_news_source(payload: NewsSourcePayload) -> dict[str, Any]:
    source_id = db.add_news_source(payload.name, payload.url)
    return _query_all("SELECT * FROM news_sources WHERE id = ?", (source_id,))[0]


@app.delete("/api/news-sources/{source_id}")
def remove_news_source(source_id: int) -> dict[str, Any]:
    if not _query_all("SELECT id FROM news_sources WHERE id = ?", (source_id,)):
        raise HTTPException(status_code=404, detail="News-Quelle nicht gefunden")
    db.delete_news_source(source_id)
    return {"deleted": True, "id": source_id}


@app.get("/api/settings")
def get_settings() -> dict[str, str]:
    return db.get_settings()


@app.put("/api/settings")
def update_settings(updates: dict[str, Any]) -> dict[str, str]:
    db.save_settings({str(k): str(v) for k, v in updates.items()})
    return db.get_settings()


if WEB_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")


@app.get("/")
def serve_index():
    return FileResponse(str(WEB_DIR / "index.html"))
