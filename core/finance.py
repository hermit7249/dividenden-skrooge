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


def fx_rate(currency: str) -> float:
    return FX_TO_EUR.get((currency or "EUR").upper(), 1.0)


def to_eur(amount: float, currency: str) -> float:
    return float(amount) * fx_rate(currency)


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

        period_div = (
            annual_dividend_eur / 12.0
            if label == "1 Monat"
            else sum(
                (annual_dividend_eur * ((1.0 + g_div) ** y))
                for y in range(int(years))
            )
            if years >= 1
            else annual_dividend_eur / 12.0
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
