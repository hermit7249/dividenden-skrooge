FX_TO_EUR = {
    "EUR": 1.0,
    "USD": 0.92,
    "CHF": 1.06,
    "GBP": 1.19,
    "DKK": 0.134,
}

WITHHOLDING_TAX_BY_COUNTRY = {
    "USA": 15.0,
    "Deutschland": 0.0,
    "Irland": 0.0,
    "Niederlande": 15.0,
    "Dänemark": 27.0,
    "Schweiz": 35.0,
    "Großbritannien": 0.0,
    "Global": 15.0,
}


def fx_rate(currency: str | None) -> float:
    curr = (currency or "EUR").strip().upper()
    return FX_TO_EUR.get(curr, 1.0)


def to_eur(amount: float, currency: str | None) -> float:
    val = float(amount or 0.0)
    return val * fx_rate(currency)


def calc_dividend_net_eur(
    gross_amount: float,
    currency: str,
    country: str = "USA",
    abgeltungssteuer_pct: float = 25.0,
    soli_pct: float = 5.5,
    freibetrag_remaining_eur: float = 0.0,
) -> tuple[float, float, float]:
    gross_eur = to_eur(gross_amount, currency)
    wh_pct = WITHHOLDING_TAX_BY_COUNTRY.get(country, 15.0)
    wh_eur = gross_eur * (wh_pct / 100.0)

    taxable_after_wh = max(0.0, gross_eur - wh_eur)
    freibetrag_used = min(taxable_after_wh, max(0.0, freibetrag_remaining_eur))
    taxable_base = max(0.0, taxable_after_wh - freibetrag_used)

    eff_local_pct = (abgeltungssteuer_pct / 100.0) * (1.0 + soli_pct / 100.0)
    local_eur = taxable_base * eff_local_pct
    total_tax_eur = wh_eur + local_eur
    net_eur = max(0.0, gross_eur - total_tax_eur)
    return gross_eur, total_tax_eur, net_eur


def project_horizons(
    current_portfolio_eur: float,
    annual_dividend_eur: float,
    div_growth_pct: float = 5.0,
    price_growth_pct: float = 4.0,
    monthly_add_eur: float = 100.0,
    reinvest_dividends: bool = True,
) -> list[dict]:
    horizons = [
        ("1 Monat", 1 / 12),
        ("1 Jahr", 1.0),
        ("5 Jahre", 5.0),
        ("10 Jahre", 10.0),
        ("20 Jahre", 20.0),
    ]
    results = []
    g_div = div_growth_pct / 100.0
    g_px = price_growth_pct / 100.0
    monthly_px_rate = (1.0 + g_px) ** (1.0 / 12.0) - 1.0

    for label, years in horizons:
        months = max(1, int(round(years * 12)))
        val = current_portfolio_eur
        cum_div = 0.0
        for m in range(1, months + 1):
            yr_factor = (1.0 + g_div) ** ((m - 1) / 12.0)
            monthly_div = (annual_dividend_eur * yr_factor) / 12.0
            if current_portfolio_eur > 0:
                scale = val / current_portfolio_eur
                monthly_div *= min(max(scale, 0.25), 10.0)
            cum_div += monthly_div
            val = val * (1.0 + monthly_px_rate) + monthly_add_eur
            if reinvest_dividends:
                val += monthly_div

        if label == "1 Monat" or years < 1:
            period_div = annual_dividend_eur / 12.0
        else:
            period_div = sum(
                annual_dividend_eur * ((1.0 + g_div) ** y)
                for y in range(int(years))
            )

        results.append(
            {
                "horizon": label,
                "period_div_eur": period_div,
                "cum_div_eur": cum_div,
                "est_wealth_eur": val,
            }
        )
    return results


def calc_asset_projected_annual_gross(asset_row) -> float:
    shares = float(asset_row["shares"] or 0.0)
    price = float(asset_row["price"] or 0.0)
    yld_pct = float(asset_row["yield_pct"] or 0.0)
    return max(0.0, shares * price * (yld_pct / 100.0))


def calc_asset_projected_monthly_eur(asset_row) -> dict[int, float]:
    """Verteilt die prognostizierte Jahresdividende (in EUR) auf die Zahlmonate 1..12."""
    annual_native = calc_asset_projected_annual_gross(asset_row)
    curr = asset_row["currency"] or "EUR"
    annual_eur = to_eur(annual_native, curr)

    raw_months = str(asset_row["pay_months"] or "").split(",")
    months = sorted(
        {
            int(m.strip())
            for m in raw_months
            if m.strip().isdigit() and 1 <= int(m.strip()) <= 12
        }
    )

    if not months:
        freq = (asset_row["frequency"] or "Quartalsweise").lower()
        if "monat" in freq:
            months = list(range(1, 13))
        elif "halb" in freq:
            months = [6, 12]
        elif "jähr" in freq:
            months = [12]
        else:
            months = [3, 6, 9, 12]

    per_payout = annual_eur / len(months) if months else 0.0
    out = {m: 0.0 for m in range(1, 13)}
    for m in months:
        out[m] += per_payout
    return out


def analyze_portfolio_vs_broker(assets_rows, dividends_rows) -> dict:
    """Vergleicht prognostizierte Portfolio-/Einzelaktien-Dividenden mit gebuchten Broker-Dividenden."""
    per_ticker_forecast: dict[str, dict] = {}
    monthly_forecast_eur = {m: 0.0 for m in range(1, 13)}
    total_forecast_eur = 0.0

    for a in assets_rows:
        t = str(a["ticker"]).upper()
        ann_eur = to_eur(calc_asset_projected_annual_gross(a), a["currency"] or "EUR")
        m_map = calc_asset_projected_monthly_eur(a)
        for m, val in m_map.items():
            monthly_forecast_eur[m] += val
        total_forecast_eur += ann_eur

        entry = per_ticker_forecast.setdefault(
            t,
            {
                "ticker": t,
                "name": a["name"],
                "broker": a["broker"],
                "forecast_annual_eur": 0.0,
                "booked_net_eur": 0.0,
                "booked_count": 0,
            },
        )
        entry["forecast_annual_eur"] += ann_eur

    total_booked_eur = 0.0
    for d in dividends_rows:
        t = str(d["ticker"]).upper()
        net_val = float(d["net_eur"] or 0.0)
        total_booked_eur += net_val
        entry = per_ticker_forecast.setdefault(
            t,
            {
                "ticker": t,
                "name": d["asset_name"] or t,
                "broker": d["broker"],
                "forecast_annual_eur": 0.0,
                "booked_net_eur": 0.0,
                "booked_count": 0,
            },
        )
        entry["booked_net_eur"] += net_val
        entry["booked_count"] += 1

    for entry in per_ticker_forecast.values():
        entry["diff_eur"] = entry["booked_net_eur"] - entry["forecast_annual_eur"]

    return {
        "total_forecast_eur": total_forecast_eur,
        "total_booked_eur": total_booked_eur,
        "diff_eur": total_booked_eur - total_forecast_eur,
        "monthly_forecast_eur": monthly_forecast_eur,
        "by_ticker": sorted(
            per_ticker_forecast.values(),
            key=lambda x: x["forecast_annual_eur"],
            reverse=True,
        ),
    }


def calc_dividend_yield_pct(annual_dividend: float, share_price: float) -> float:
    if share_price <= 0:
        return 0.0
    return (float(annual_dividend) / float(share_price)) * 100.0


def calc_net_dividend_eur(
    gross_amount: float,
    fx_to_eur: float = 1.0,
    tax_rate_pct: float = 26.375,
) -> dict[str, float]:
    gross_eur = max(0.0, float(gross_amount) * float(fx_to_eur))
    tax_eur = gross_eur * (max(0.0, float(tax_rate_pct)) / 100.0)
    net_eur = max(0.0, gross_eur - tax_eur)
    return {"gross_eur": gross_eur, "tax_eur": tax_eur, "net_eur": net_eur}


def calc_compound_savings(
    start_capital: float,
    monthly_savings: float,
    annual_rate_pct: float,
    years: int,
) -> dict[str, float]:
    capital = max(0.0, float(start_capital))
    monthly = max(0.0, float(monthly_savings))
    r_month = (float(annual_rate_pct) / 100.0) / 12.0
    months = max(0, int(years) * 12)

    for _ in range(months):
        capital = capital * (1.0 + r_month) + monthly

    invested = max(0.0, float(start_capital)) + monthly * months
    gain = capital - invested
    return {"final_value": capital, "invested": invested, "gain": gain}


def calc_averaging_down(
    old_shares: float,
    old_buy_price: float,
    add_shares: float,
    add_buy_price: float,
) -> dict[str, float]:
    s1 = max(0.0, float(old_shares))
    p1 = max(0.0, float(old_buy_price))
    s2 = max(0.0, float(add_shares))
    p2 = max(0.0, float(add_buy_price))
    total_shares = s1 + s2
    total_cost = s1 * p1 + s2 * p2
    avg_price = (total_cost / total_shares) if total_shares > 0 else 0.0
    return {"total_shares": total_shares, "total_cost": total_cost, "avg_price": avg_price}
