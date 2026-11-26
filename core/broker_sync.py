from dataclasses import dataclass


@dataclass
class BrokerSyncResult:
    broker_name: str
    depot_name: str
    mode: str
    status: str
    message: str


def run_broker_online_sync(
    broker_name: str,
    depot_name: str,
    depot_type: str = "Echt-Depot",
    csv_path: str = "",
) -> BrokerSyncResult:
    """Platzhalter & Einstiegspunkt für 'Broker abrufen / Online'."""
    b_clean = (broker_name or "Unbekannter Broker").strip()
    d_clean = (depot_name or f"{b_clean} Depot").strip()

    if "analyse" in (depot_type or "").lower() or "beobacht" in (depot_type or "").lower():
        return BrokerSyncResult(
            broker_name=b_clean,
            depot_name=d_clean,
            mode="Analyse / Beobachtung",
            status="Lokal",
            message=(
                f"'{d_clean}' ({b_clean}) ist als Analyse-/Beobachtungs-Depot markiert "
                "und wird manuell/über Marktfeeds gepflegt."
            ),
        )

    if csv_path:
        return BrokerSyncResult(
            broker_name=b_clean,
            depot_name=d_clean,
            mode="Auszug / CSV",
            status="Bereit",
            message=f"Auszugsdatei ausgewählt: {csv_path}. Import-Pipeline für '{d_clean}' bereit.",
        )

    return BrokerSyncResult(
        broker_name=b_clean,
        depot_name=d_clean,
        mode="Broker abrufen / Online",
        status="Vorbereitet",
        message=(
            f"Online-Abruf für Broker '{b_clean}' / Depot '{d_clean}' ist als Schnittstelle vorbereitet. "
            "Sobald API-/Session-Adapter hinterlegt sind, laufen Bestände und Dividendenbuchungen hier ein."
        ),
    )


import csv
from dataclasses import dataclass
from pathlib import Path


@dataclass
class BrokerSyncResult:
    broker_name: str
    depot_name: str
    mode: str
    status: str
    message: str
    imported_count: int = 0


def _parse_float(raw: str | None, default: float = 0.0) -> float:
    if raw is None:
        return default
    cleaned = (
        str(raw)
        .strip()
        .replace("EUR", "")
        .replace("USD", "")
        .replace("CHF", "")
        .replace("€", "")
        .replace("$", "")
        .replace(" ", "")
        .replace(",", ".")
    )
    if not cleaned:
        return default
    try:
        return float(cleaned)
    except ValueError:
        return default


def _pick_col(row_lower: dict[str, str], candidates: list[str]) -> str:
    for cand in candidates:
        if cand.lower() in row_lower and row_lower[cand.lower()].strip():
            return row_lower[cand.lower()].strip()
    return ""


def _detect_delimiter(sample_text: str) -> str:
    first_line = next((ln for ln in sample_text.splitlines() if ln.strip()), "")
    if first_line.count(";") >= first_line.count(","):
        return ";"
    return ","


def import_broker_csv_to_depot(
    db,
    csv_path: str,
    broker_name: str,
    depot_name: str,
    default_currency: str = "EUR",
) -> BrokerSyncResult:
    """Liest einen Broker-Auszug (CSV) ein und speichert Buchungen im gewählten Depot."""
    b_clean = (broker_name or "Unbekannter Broker").strip()
    d_clean = (depot_name or f"{b_clean} Depot").strip()
    path_obj = Path((csv_path or "").strip())

    if not path_obj.exists() or not path_obj.is_file():
        return BrokerSyncResult(
            broker_name=b_clean,
            depot_name=d_clean,
            mode="Auszug / CSV",
            status="Fehler",
            message=f"Datei nicht gefunden: {csv_path}",
            imported_count=0,
        )

    raw_text = path_obj.read_text(encoding="utf-8-sig", errors="replace")
    delim = _detect_delimiter(raw_text)

    imported = 0
    lines = [ln for ln in raw_text.splitlines() if ln.strip()]
    reader = csv.DictReader(lines, delimiter=delim)

    for raw_row in reader:
        if not isinstance(raw_row, dict):
            continue
        row_lower = {str(k or "").strip().lower(): str(v or "").strip() for k, v in raw_row.items()}

        ticker = _pick_col(
            row_lower,
            ["ticker", "symbol", "wertpapier", "isin", "name", "instrument"],
        ).upper()
        if not ticker:
            continue

        asset_name = _pick_col(
            row_lower,
            ["wertpapier", "name", "bezeichnung", "asset_name", "ticker", "symbol"],
        ) or ticker

        pay_date = _pick_col(
            row_lower,
            ["datum", "zahltag", "pay_date", "valuta", "buchungstag", "date"],
        ) or "2026-12-15"

        ex_date = _pick_col(
            row_lower,
            ["ex-tag", "ex_date", "exdate"],
        ) or pay_date

        status = _pick_col(row_lower, ["status", "buchungsstatus"]) or "Erhalten"
        frequency = _pick_col(row_lower, ["rhythmus", "frequency", "intervall"]) or "Quartalsweise"
        currency = (
            _pick_col(row_lower, ["währung", "waehrung", "currency", "curr"])
            or default_currency
        ).upper()

        shares = _parse_float(
            _pick_col(row_lower, ["stück", "stueck", "shares", "anzahl", "menge"]),
            default=1.0,
        )
        fx_raw = _pick_col(row_lower, ["fx->eur", "fx_to_eur", "fx", "kurs"])
        fx_to_eur = _parse_float(fx_raw, default=1.0 if currency == "EUR" else 0.92)
        if currency == "EUR":
            fx_to_eur = 1.0

        gross_str = _pick_col(row_lower, ["brutto", "gross", "gross_amount"])
        tax_str = _pick_col(row_lower, ["steuern", "steuer", "tax", "tax_total"])
        net_str = _pick_col(
            row_lower,
            ["netto eur", "net_eur", "netto", "betrag_eur", "betrag", "amount", "value"],
        )

        if net_str:
            net_eur = _parse_float(net_str, default=0.0)
        else:
            gross_val = _parse_float(gross_str, default=0.0)
            tax_val = _parse_float(tax_str, default=0.0)
            net_eur = max(0.0, gross_val * fx_to_eur - tax_val)

        gross_amount = (
            _parse_float(gross_str, default=0.0)
            if gross_str
            else (net_eur / fx_to_eur if fx_to_eur > 0 else net_eur)
        )
        tax_total = _parse_float(tax_str, default=0.0)

        db.add_dividend(
            {
                "ticker": ticker[:16],
                "asset_name": asset_name,
                "frequency": frequency,
                "ex_date": ex_date,
                "pay_date": pay_date,
                "status": status,
                "shares": shares,
                "gross_amount": gross_amount,
                "currency": currency[:4],
                "fx_to_eur": fx_to_eur,
                "tax_total": tax_total,
                "net_eur": net_eur,
                "broker": b_clean,
                "depot_name": d_clean,
            }
        )
        imported += 1

    return BrokerSyncResult(
        broker_name=b_clean,
        depot_name=d_clean,
        mode="Auszug / CSV",
        status="Importiert",
        message=f"{imported} Buchung(en) aus '{path_obj.name}' in Depot '{d_clean}' ({b_clean}) übernommen.",
        imported_count=imported,
    )


def run_broker_online_sync(
    broker_name: str,
    depot_name: str,
    depot_type: str = "Echt-Depot",
    csv_path: str = "",
    db=None,
) -> BrokerSyncResult:
    """Einstiegspunkt für 'Broker abrufen / Online' sowie Auszugs-/CSV-Import."""
    b_clean = (broker_name or "Unbekannter Broker").strip()
    d_clean = (depot_name or f"{b_clean} Depot").strip()

    if csv_path and db is not None:
        return import_broker_csv_to_depot(
            db=db,
            csv_path=csv_path,
            broker_name=b_clean,
            depot_name=d_clean,
        )

    if csv_path:
        return BrokerSyncResult(
            broker_name=b_clean,
            depot_name=d_clean,
            mode="Auszug / CSV",
            status="Bereit",
            message=f"Auszugsdatei ausgewählt: {csv_path}. Für direkten Import `db` übergeben.",
        )

    if "analyse" in (depot_type or "").lower() or "beobacht" in (depot_type or "").lower():
        return BrokerSyncResult(
            broker_name=b_clean,
            depot_name=d_clean,
            mode="Analyse / Beobachtung",
            status="Lokal",
            message=(
                f"'{d_clean}' ({b_clean}) ist als Analyse-/Beobachtungs-Depot markiert "
                "und wird manuell/über Marktfeeds gepflegt."
            ),
        )

    return BrokerSyncResult(
        broker_name=b_clean,
        depot_name=d_clean,
        mode="Broker abrufen / Online",
        status="Vorbereitet",
        message=(
            f"Online-Abruf für Broker '{b_clean}' / Depot '{d_clean}' ist als Schnittstelle vorbereitet. "
            "Sobald API-/Session-Adapter hinterlegt sind, laufen Bestände und Dividendenbuchungen hier ein."
        ),
    )
