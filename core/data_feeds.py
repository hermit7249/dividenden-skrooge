import json
from urllib.parse import quote
from urllib.request import Request, urlopen


SUPPORTED_SOURCES = [
    "Yahoo Finance",
    "wallstreetonline.de",
    "eodhd.com",
    "Finanznachrichten.de",
    "Manuell / CSV",
]


def _http_get_json(url: str, timeout: int = 8) -> dict | list | None:
    req = Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (X11; Fedora; Linux x86_64) DividendenManager/1.0",
            "Accept": "application/json",
        },
    )
    try:
        with urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw)
    except Exception:
        return None


def fetch_yahoo_quote(ticker: str) -> dict | None:
    sym = quote((ticker or "").strip().upper())
    if not sym:
        return None
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=5d&interval=1d"
    data = _http_get_json(url)
    if not isinstance(data, dict):
        return None
    chart = (data.get("chart") or {}).get("result") or []
    if not chart:
        return None
    meta = chart[0].get("meta") or {}
    price = meta.get("regularMarketPrice")
    if price is None:
        return None
    return {
        "ticker": ticker.upper(),
        "price": float(price),
        "currency": (meta.get("currency") or "USD").upper(),
        "source": "Yahoo Finance",
    }


def fetch_eodhd_quote(ticker: str, api_key: str) -> dict | None:
    key = (api_key or "").strip()
    sym = (ticker or "").strip().upper()
    if not key or not sym:
        return None
    eod_sym = sym if "." in sym else f"{sym}.US"
    url = f"https://eodhd.com/api/real-time/{quote(eod_sym)}?api_token={quote(key)}&fmt=json"
    data = _http_get_json(url)
    if not isinstance(data, dict):
        return None
    close_val = data.get("close")
    if close_val is None or str(close_val) == "NA":
        return None
    return {
        "ticker": sym,
        "price": float(close_val),
        "currency": "USD" if eod_sym.endswith(".US") else "EUR",
        "source": "eodhd.com",
    }


def fetch_eodhd_dividends(ticker: str, api_key: str, from_date: str = "2025-01-01") -> list[dict]:
    key = (api_key or "").strip()
    sym = (ticker or "").strip().upper()
    if not key or not sym:
        return []
    eod_sym = sym if "." in sym else f"{sym}.US"
    url = (
        f"https://eodhd.com/api/div/{quote(eod_sym)}"
        f"?api_token={quote(key)}&from={quote(from_date)}&fmt=json"
    )
    data = _http_get_json(url)
    if not isinstance(data, list):
        return []
    out = []
    for item in data:
        if not isinstance(item, dict):
            continue
        amt = item.get("value") or item.get("dividend")
        if amt is None:
            continue
        out.append(
            {
                "ticker": sym,
                "pay_date": str(item.get("paymentDate") or item.get("date") or ""),
                "ex_date": str(item.get("date") or ""),
                "amount": float(amt),
                "currency": str(item.get("currency") or "USD").upper(),
                "source": "eodhd.com",
            }
        )
    return out


def build_portal_url(source: str, ticker: str = "") -> str:
    t_slug = (ticker or "").strip().lower()
    if source == "wallstreetonline.de":
        if t_slug:
            return f"https://www.wallstreet-online.de/aktien/{t_slug}-aktie"
        return "https://www.wallstreet-online.de/nachrichten"
    if source == "Finanznachrichten.de":
        if t_slug:
            return f"https://www.finanznachrichten.de/nachrichten-aktien/{t_slug}.htm"
        return "https://www.finanznachrichten.de"
    if source == "eodhd.com":
        return "https://eodhd.com/financial-apis"
    return "https://finance.yahoo.com"


def fetch_quote_from_source(source: str, ticker: str, eodhd_key: str = "") -> dict | None:
    if source == "eodhd.com":
        return fetch_eodhd_quote(ticker, eodhd_key)
    if source in ("Yahoo Finance", "wallstreetonline.de", "Finanznachrichten.de"):
        return fetch_yahoo_quote(ticker)
    return None

def search_exchange_matches(query: str) -> list[dict]:
    q = (query or "").strip()
    if not q:
        return []
    url = f"https://query1.finance.yahoo.com/v1/finance/search?q={quote(q)}&quotesCount=12&newsCount=0"
    data = _http_get_json(url)
    if not isinstance(data, dict):
        return []
    quotes = data.get("quotes") or []
    results: list[dict] = []
    for item in quotes:
        if not isinstance(item, dict):
            continue
        sym = str(item.get("symbol") or "").strip().upper()
        if not sym:
            continue
        qtype = str(item.get("quoteType") or "").upper()
        asset_type = "ETF" if qtype == "ETF" else "Aktie"
        exch = str(item.get("exchDisp") or item.get("exchange") or "Börse").strip()
        name = str(item.get("shortname") or item.get("longname") or sym).strip()
        results.append(
            {
                "ticker": sym,
                "exchange": exch,
                "name": name,
                "asset_type": asset_type,
                "currency": "EUR" if sym.endswith((".DE", ".F", ".TG", ".DU", ".MU", ".SG", ".AS", ".PA")) else "USD",
            }
        )
    return results
