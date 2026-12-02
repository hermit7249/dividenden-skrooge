from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from core.finance import analyze_portfolio_vs_broker
from ui.widgets.table_manager import create_managed_table


class AnalyticsView(QWidget):
    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self._build_ui()
        self.refresh()

    def _build_ui(self):
        layout = QVBoxLayout(self)

        filter_row = QHBoxLayout()
        filter_row.addWidget(QLabel("<b>Analyse-Ansicht:</b>"))

        self.scope_combo = QComboBox()
        self.scope_combo.addItem("Gesamtes Portfolio")
        self.scope_combo.currentTextChanged.connect(self._render_comparison)

        self.depot_combo = QComboBox()
        self.depot_combo.addItem("Alle Depots")
        self.depot_combo.currentTextChanged.connect(self.refresh)

        filter_row.addWidget(QLabel("Position / Bereich:"))
        filter_row.addWidget(self.scope_combo)
        filter_row.addWidget(QLabel("Depot / Broker:"))
        filter_row.addWidget(self.depot_combo)
        filter_row.addStretch()
        layout.addLayout(filter_row)

        self.kpi_label = QLabel()
        self.kpi_label.setTextFormat(Qt.TextFormat.RichText)
        layout.addWidget(self.kpi_label)

        comp_box = QGroupBox("Dividenden-Vergleich: Prognose (Wertpapier) vs. Gebucht (Broker)")
        comp_lay = QVBoxLayout(comp_box)

        self.comp_table = create_managed_table(
            [
                "Ticker",
                "Name",
                "Broker",
                "Prognose / Jahr (EUR)",
                "Gebucht Netto (EUR)",
                "Buchungen",
                "Differenz (EUR)",
            ]
        )
        comp_lay.addWidget(self.comp_table)
        layout.addWidget(comp_box, stretch=1)

        month_box = QGroupBox("Prognostizierte Monatsverteilung (EUR, auf Basis Portfolio-Positionen)")
        month_lay = QVBoxLayout(month_box)
        self.month_table = QTableWidget(1, 12)
        self.month_table.setHorizontalHeaderLabels(
            ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"]
        )
        self.month_table.setMaximumHeight(68)
        month_lay.addWidget(self.month_table)
        layout.addWidget(month_box)

        self._last_analysis: dict | None = None

    def _reload_depot_combo(self):
        cur = self.depot_combo.currentText()
        items = ["Alle Depots"]
        if hasattr(self.db, "get_depots"):
            for d in self.db.get_depots():
                items.append(f"{d['name']} ({d['broker']})")
        self.depot_combo.blockSignals(True)
        self.depot_combo.clear()
        self.depot_combo.addItems(items)
        if cur in items:
            self.depot_combo.setCurrentText(cur)
        self.depot_combo.blockSignals(False)

    def _matches_depot_filter(self, row, selected_filter: str) -> bool:
        if not selected_filter or selected_filter == "Alle Depots":
            return True
        keys = row.keys() if hasattr(row, "keys") else []
        broker = row["broker"] if "broker" in keys else ""
        depot_name = row["depot_name"] if "depot_name" in keys and row["depot_name"] else f"{broker} Depot"
        pair = f"{depot_name} ({broker})"
        return selected_filter in (pair, depot_name, broker)

    def refresh(self):
        self._reload_depot_combo()
        depot_filter = self.depot_combo.currentText()

        assets = [
            a for a in self.db.get_assets(only_portfolio=True)
            if self._matches_depot_filter(a, depot_filter)
        ]
        divs = [
            d for d in self.db.get_dividends()
            if self._matches_depot_filter(d, depot_filter)
        ]

        self._last_analysis = analyze_portfolio_vs_broker(assets, divs)

        cur_scope = self.scope_combo.currentText()
        tickers = ["Gesamtes Portfolio"] + [row["ticker"] for row in self._last_analysis["by_ticker"]]
        self.scope_combo.blockSignals(True)
        self.scope_combo.clear()
        self.scope_combo.addItems(tickers)
        if cur_scope in tickers:
            self.scope_combo.setCurrentText(cur_scope)
        self.scope_combo.blockSignals(False)

        self._render_comparison()
        self._render_monthly_forecast()

    def _render_comparison(self):
        if not self._last_analysis:
            return
        scope = self.scope_combo.currentText()
        rows = self._last_analysis["by_ticker"]

        if scope and scope != "Gesamtes Portfolio":
            target = next((r for r in rows if r["ticker"] == scope), None)
            if target:
                forecast = float(target["forecast_annual_eur"])
                booked = float(target["booked_net_eur"])
                diff = float(target["diff_eur"])
                self.kpi_label.setText(
                    f"<b>Einzelanalyse ({target['ticker']} – {target['name']}):</b> "
                    f"Prognose/Jahr: <b>{forecast:,.2f} EUR</b>  |  "
                    f"Gebucht (Broker): <b>{booked:,.2f} EUR</b>  |  "
                    f"Differenz: <b>{diff:+,.2f} EUR</b>"
                )
        else:
            forecast = float(self._last_analysis["total_forecast_eur"])
            booked = float(self._last_analysis["total_booked_eur"])
            diff = float(self._last_analysis["diff_eur"])
            self.kpi_label.setText(
                f"<b>Gesamtes Portfolio:</b> "
                f"Prognose/Jahr: <b>{forecast:,.2f} EUR</b>  |  "
                f"Gebucht (Broker): <b>{booked:,.2f} EUR</b>  |  "
                f"Differenz: <b>{diff:+,.2f} EUR</b>"
            )

        self.comp_table.setRowCount(0)
        for r in rows:
            if scope and scope != "Gesamtes Portfolio" and r["ticker"] != scope:
                continue
            idx = self.comp_table.rowCount()
            self.comp_table.insertRow(idx)
            vals = [
                r["ticker"],
                r["name"],
                r["broker"],
                f"{float(r['forecast_annual_eur']):,.2f}",
                f"{float(r['booked_net_eur']):,.2f}",
                int(r["booked_count"]),
                f"{float(r['diff_eur']):+,.2f}",
            ]
            for c, v in enumerate(vals):
                self.comp_table.setItem(idx, c, QTableWidgetItem(str(v)))

    def _render_monthly_forecast(self):
        if not self._last_analysis:
            return
        m_map = self._last_analysis["monthly_forecast_eur"]
        for m in range(1, 13):
            val = float(m_map.get(m, 0.0))
            item = QTableWidgetItem(f"{val:,.2f} €")
            item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.month_table.setItem(0, m - 1, item)
