from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from core.finance import analyze_portfolio_vs_broker, calc_asset_projected_annual_gross, to_eur
from ui.widgets.table_manager import create_managed_table


class DashboardView(QWidget):
    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self._build_ui()
        self.refresh()

    def _build_ui(self):
        layout = QVBoxLayout(self)

        self.kpi_summary = QLabel()
        self.kpi_summary.setTextFormat(Qt.TextFormat.RichText)
        self.kpi_summary.setWordWrap(True)
        layout.addWidget(self.kpi_summary)

        self.next_payout_lbl = QLabel()
        self.next_payout_lbl.setTextFormat(Qt.TextFormat.RichText)
        self.next_payout_lbl.setWordWrap(True)
        layout.addWidget(self.next_payout_lbl)

        depot_box = QGroupBox("Depot-Übersicht (Prognose vs. Gebucht)")
        depot_lay = QVBoxLayout(depot_box)
        self.depot_table = create_managed_table(
            [
                "Depot",
                "Broker",
                "Typ",
                "Depotwert (ca. EUR)",
                "Prognose / Jahr (EUR)",
                "Gebucht Netto (EUR)",
            ]
        )
        depot_lay.addWidget(self.depot_table)
        layout.addWidget(depot_box, stretch=1)

        payout_box = QGroupBox("Nächste Zahltage & Dividendentermine")
        payout_lay = QVBoxLayout(payout_box)
        self.payout_table = create_managed_table(
            ["Zahltag", "Ticker", "Wertpapier", "Broker / Depot", "Status", "Betrag / Prognose"]
        )
        self.payout_table.setMaximumHeight(190)
        payout_lay.addWidget(self.payout_table)
        layout.addWidget(payout_box)

    def refresh(self):
        portfolio_assets = list(self.db.get_assets(only_portfolio=True))
        all_divs = list(self.db.get_dividends())
        analysis = analyze_portfolio_vs_broker(portfolio_assets, all_divs)

        forecast_total = float(analysis["total_forecast_eur"])
        booked_total = float(analysis["total_booked_eur"])
        diff_total = float(analysis["diff_eur"])

        portfolio_value_eur = sum(
            to_eur(float(a["shares"] or 0.0) * float(a["price"] or 0.0), a["currency"] or "EUR")
            for a in portfolio_assets
        )

        self.kpi_summary.setText(
            f"<b>Depotwert (ca.):</b> {portfolio_value_eur:,.2f} EUR   |   "
            f"<b>Prognose / Jahr:</b> {forecast_total:,.2f} EUR   |   "
            f"<b>Gebucht (Netto):</b> {booked_total:,.2f} EUR   |   "
            f"<b>Differenz (Ist − Soll):</b> {diff_total:+,.2f} EUR"
        )

        # Nächste Zahltage aus geplanten Buchungen bzw. Portfolio-Positionen
        upcoming: list[tuple[str, str, str, str, str, str]] = []
        for d in all_divs:
            pay_dt = str(d["pay_date"] or "").strip()
            if not pay_dt:
                continue
            keys = d.keys() if hasattr(d, "keys") else []
            depot_name = d["depot_name"] if "depot_name" in keys and d["depot_name"] else f"{d['broker']} Depot"
            upcoming.append(
                (
                    pay_dt,
                    str(d["ticker"]),
                    str(d["asset_name"]),
                    f"{d['broker']} / {depot_name}",
                    str(d["status"]),
                    f"{float(d['net_eur'] or 0.0):,.2f} EUR",
                )
            )

        for a in portfolio_assets:
            pay_dt = str(a["next_pay_date"] or "").strip()
            if not pay_dt:
                continue
            keys = a.keys() if hasattr(a, "keys") else []
            depot_name = a["depot_name"] if "depot_name" in keys and a["depot_name"] else f"{a['broker']} Depot"
            ann_eur = to_eur(calc_asset_projected_annual_gross(a), a["currency"] or "EUR")
            upcoming.append(
                (
                    pay_dt,
                    str(a["ticker"]),
                    str(a["name"]),
                    f"{a['broker']} / {depot_name}",
                    "Prognose",
                    f"~{ann_eur:,.2f} EUR/J",
                )
            )

        upcoming.sort(key=lambda item: item[0])

        if upcoming:
            first_dt, first_tkr, first_name, first_src, first_st, first_amt = upcoming[0]
            self.next_payout_lbl.setText(
                f"<b>Nächster Zahltag:</b> {first_dt} — <b>{first_tkr}</b> ({first_name}) · "
                f"{first_src} · <i>{first_st}</i> · <b>{first_amt}</b>"
            )
        else:
            self.next_payout_lbl.setText("<b>Nächster Zahltag:</b> Keine anstehenden Termine hinterlegt.")

        self.payout_table.setRowCount(0)
        for row_vals in upcoming[:10]:
            idx = self.payout_table.rowCount()
            self.payout_table.insertRow(idx)
            for c, val in enumerate(row_vals):
                self.payout_table.setItem(idx, c, QTableWidgetItem(str(val)))

        # Depot-Übersicht aufbauen
        depots_meta: dict[str, dict] = {}
        if hasattr(self.db, "get_depots"):
            for dep in self.db.get_depots():
                depots_meta[str(dep["name"])] = {
                    "depot": str(dep["name"]),
                    "broker": str(dep["broker"]),
                    "type": str(dep["depot_type"]),
                    "value_eur": 0.0,
                    "forecast_eur": 0.0,
                    "booked_eur": 0.0,
                }

        for a in portfolio_assets:
            keys = a.keys() if hasattr(a, "keys") else []
            d_name = str(a["depot_name"]) if "depot_name" in keys and a["depot_name"] else f"{a['broker']} Depot"
            entry = depots_meta.setdefault(
                d_name,
                {
                    "depot": d_name,
                    "broker": str(a["broker"]),
                    "type": "Analyse / Beobachtung" if "donovia" in str(a["broker"]).lower() else "Echt-Depot",
                    "value_eur": 0.0,
                    "forecast_eur": 0.0,
                    "booked_eur": 0.0,
                },
            )
            entry["value_eur"] += to_eur(
                float(a["shares"] or 0.0) * float(a["price"] or 0.0),
                a["currency"] or "EUR",
            )
            entry["forecast_eur"] += to_eur(
                calc_asset_projected_annual_gross(a),
                a["currency"] or "EUR",
            )

        for d in all_divs:
            keys = d.keys() if hasattr(d, "keys") else []
            d_name = str(d["depot_name"]) if "depot_name" in keys and d["depot_name"] else f"{d['broker']} Depot"
            entry = depots_meta.setdefault(
                d_name,
                {
                    "depot": d_name,
                    "broker": str(d["broker"]),
                    "type": "Analyse / Beobachtung" if "donovia" in str(d["broker"]).lower() else "Echt-Depot",
                    "value_eur": 0.0,
                    "forecast_eur": 0.0,
                    "booked_eur": 0.0,
                },
            )
            entry["booked_eur"] += float(d["net_eur"] or 0.0)

        self.depot_table.setRowCount(0)
        for item in depots_meta.values():
            idx = self.depot_table.rowCount()
            self.depot_table.insertRow(idx)
            vals = [
                item["depot"],
                item["broker"],
                item["type"],
                f"{item['value_eur']:,.2f}",
                f"{item['forecast_eur']:,.2f}",
                f"{item['booked_eur']:,.2f}",
            ]
            for c, v in enumerate(vals):
                self.depot_table.setItem(idx, c, QTableWidgetItem(str(v)))
