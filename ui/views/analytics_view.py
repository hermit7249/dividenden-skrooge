from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from core.finance import project_horizons, to_eur
from ui.widgets.chart_widget import ThemeChartWidget
from ui.widgets.table_manager import create_managed_table


class AnalyticsView(QWidget):
    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self._build_ui()
        self.refresh()

    def _build_ui(self):
        layout = QVBoxLayout(self)

        ctrl = QGroupBox("Zukunfts- & Vermögensanalyse (1 Monat, 1 Jahr, 5 Jahre, 10 Jahre, 20 Jahre)")
        cl = QHBoxLayout(ctrl)

        self.scope_combo = QComboBox()
        self.scope_combo.currentTextChanged.connect(self.refresh)

        self.div_growth = QDoubleSpinBox(); self.div_growth.setRange(0.0, 30.0); self.div_growth.setValue(5.0); self.div_growth.setPrefix("Div.-Wachstum: "); self.div_growth.setSuffix(" %")
        self.px_growth = QDoubleSpinBox(); self.px_growth.setRange(0.0, 30.0); self.px_growth.setValue(4.0); self.px_growth.setPrefix("Kurs-Wachstum: "); self.px_growth.setSuffix(" %")
        self.monthly_add = QDoubleSpinBox(); self.monthly_add.setRange(0.0, 50000.0); self.monthly_add.setValue(100.0); self.monthly_add.setPrefix("Sparrate/M: "); self.monthly_add.setSuffix(" EUR")
        self.reinvest_cb = QCheckBox("Dividenden reinvestieren")
        self.reinvest_cb.setChecked(True)

        for w in (self.div_growth, self.px_growth, self.monthly_add, self.reinvest_cb):
            if isinstance(w, QDoubleSpinBox):
                w.valueChanged.connect(self.refresh)
            else:
                w.stateChanged.connect(self.refresh)

        cl.addWidget(QLabel("Analyse für:"))
        cl.addWidget(self.scope_combo)
        for w in (self.div_growth, self.px_growth, self.monthly_add, self.reinvest_cb):
            cl.addWidget(w)
        layout.addWidget(ctrl)

        self.proj_table = create_managed_table(
            ["Zeitraum", "Dividende (Zeitraum EUR)", "Kumulierte Dividenden (EUR)", "Geschätztes Vermögen (EUR)"]
        )
        layout.addWidget(self.proj_table, stretch=1)

        charts_row = QHBoxLayout()
        self.wealth_chart = ThemeChartWidget(self)
        self.sector_chart = ThemeChartWidget(self)
        charts_row.addWidget(self.wealth_chart)
        charts_row.addWidget(self.sector_chart)
        layout.addLayout(charts_row, stretch=2)

    def refresh(self):
        current_scope = self.scope_combo.currentText()
        assets = list(self.db.get_assets(only_portfolio=True))

        self.scope_combo.blockSignals(True)
        self.scope_combo.clear()
        self.scope_combo.addItem("Gesamtes Portfolio")
        for a in assets:
            self.scope_combo.addItem(f"{a['ticker']} – {a['name']}")
        if current_scope and self.scope_combo.findText(current_scope) >= 0:
            self.scope_combo.setCurrentIndex(self.scope_combo.findText(current_scope))
        self.scope_combo.blockSignals(False)

        sel = self.scope_combo.currentText()
        if sel and sel != "Gesamtes Portfolio":
            ticker = sel.split("–")[0].strip()
            selected_assets = [a for a in assets if a["ticker"] == ticker]
        else:
            selected_assets = assets

        port_eur = sum(
            to_eur(float(a["shares"]) * float(a["price"]), a["currency"]) for a in selected_assets
        )
        annual_div_eur = sum(
            to_eur(float(a["shares"]) * float(a["price"]), a["currency"])
            * (float(a["yield_pct"]) / 100.0)
            for a in selected_assets
        )

        rows = project_horizons(
            current_portfolio_eur=port_eur,
            annual_dividend_eur=annual_div_eur,
            div_growth_pct=float(self.div_growth.value()),
            price_growth_pct=float(self.px_growth.value()),
            monthly_add_eur=float(self.monthly_add.value()),
            reinvest_dividends=self.reinvest_cb.isChecked(),
        )

        self.proj_table.setRowCount(0)
        h_labels, w_vals = [], []
        for item in rows:
            r_idx = self.proj_table.rowCount()
            self.proj_table.insertRow(r_idx)
            vals = [
                item["horizon"],
                f"{item['period_div_eur']:,.2f} EUR",
                f"{item['cum_div_eur']:,.2f} EUR",
                f"{item['est_wealth_eur']:,.2f} EUR",
            ]
            for c, v in enumerate(vals):
                self.proj_table.setItem(r_idx, c, QTableWidgetItem(str(v)))
            h_labels.append(item["horizon"])
            w_vals.append(item["est_wealth_eur"])

        self.wealth_chart.plot_bar("Geschätztes Vermögen im Zeitverlauf (EUR)", h_labels, w_vals, "EUR")

        by_sec: dict[str, float] = {}
        for a in assets:
            by_sec[a["sector"]] = by_sec.get(a["sector"], 0.0) + to_eur(
                float(a["shares"]) * float(a["price"]), a["currency"]
            )
        self.sector_chart.plot_pie("Portfolio nach Sektor (EUR)", list(by_sec.keys()), list(by_sec.values()))
