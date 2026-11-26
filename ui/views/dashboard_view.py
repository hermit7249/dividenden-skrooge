from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from core.finance import to_eur
from ui.widgets.chart_widget import ThemeChartWidget
from ui.widgets.table_manager import create_managed_table


class DashboardView(QWidget):
    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self._build_ui()
        self.refresh()

    def _build_ui(self):
        layout = QVBoxLayout(self)

        cfg_box = QGroupBox("Dashboard individuell zusammenstellen")
        cfg_lay = QHBoxLayout(cfg_box)
        self.cb_kpis = QCheckBox("Kennzahlen-Kacheln")
        self.cb_chart = QCheckBox("Monats-Balkendiagramm")
        self.cb_table = QCheckBox("Aktuelle / Geplante Dividenden-Tabelle")
        self.btn_apply = QPushButton("Layout speichern")
        self.btn_apply.clicked.connect(self._save_layout_prefs)

        for cb in (self.cb_kpis, self.cb_chart, self.cb_table):
            cb.stateChanged.connect(self._apply_visibility)
            cfg_lay.addWidget(cb)
        cfg_lay.addStretch()
        cfg_lay.addWidget(self.btn_apply)
        layout.addWidget(cfg_box)

        self.kpi_box = QGroupBox("Übersicht & Kennzahlen")
        kpi_lay = QHBoxLayout(self.kpi_box)
        self.kpi_label = QLabel()
        self.kpi_label.setWordWrap(True)
        kpi_lay.addWidget(self.kpi_label)
        layout.addWidget(self.kpi_box)

        self.chart_box = QGroupBox("Dividendenentwicklung nach Monat (Netto EUR)")
        chart_lay = QVBoxLayout(self.chart_box)
        self.chart = ThemeChartWidget(self)
        chart_lay.addWidget(self.chart)
        layout.addWidget(self.chart_box, stretch=2)

        self.table_box = QGroupBox("Aktuelle & Geplante Dividendenbuchungen")
        tbl_lay = QVBoxLayout(self.table_box)
        self.table = create_managed_table(
            ["Ticker", "Name", "Turnus", "Zahltag", "Status", "Netto (EUR)", "Broker"]
        )
        tbl_lay.addWidget(self.table)
        layout.addWidget(self.table_box, stretch=1)

        s = self.db.get_settings()
        self.cb_kpis.setChecked(s.get("dash_show_kpis", "1") == "1")
        self.cb_chart.setChecked(s.get("dash_show_chart", "1") == "1")
        self.cb_table.setChecked(s.get("dash_show_table", "1") == "1")
        self._apply_visibility()

    def _apply_visibility(self):
        self.kpi_box.setVisible(self.cb_kpis.isChecked())
        self.chart_box.setVisible(self.cb_chart.isChecked())
        self.table_box.setVisible(self.cb_table.isChecked())

    def _save_layout_prefs(self):
        self.db.save_settings(
            {
                "dash_show_kpis": "1" if self.cb_kpis.isChecked() else "0",
                "dash_show_chart": "1" if self.cb_chart.isChecked() else "0",
                "dash_show_table": "1" if self.cb_table.isChecked() else "0",
            }
        )

    def refresh(self):
        portfolio = self.db.get_assets(only_portfolio=True)
        divs = self.db.get_dividends()

        est_annual = sum(
            to_eur(float(a["shares"]) * float(a["price"]), a["currency"])
            * (float(a["yield_pct"]) / 100.0)
            for a in portfolio
        )
        received_net = sum(float(d["net_eur"]) for d in divs if d["status"] == "Erhalten")
        planned_net = sum(float(d["net_eur"]) for d in divs if d["status"] == "Geplant")

        self.kpi_label.setText(
            f"<b>Jahresprognose (Brutto ca.):</b> {est_annual:,.2f} EUR   |   "
            f"<b>Monatsschnitt (ca.):</b> {est_annual / 12:,.2f} EUR   |   "
            f"<b>Erhalten (Netto):</b> <span style='color:#2e7d32;'><b>{received_net:,.2f} EUR</b></span>   |   "
            f"<b>Geplant (Netto):</b> <span style='color:#1565c0;'><b>{planned_net:,.2f} EUR</b></span>   |   "
            f"<b>Positionen:</b> {len(portfolio)}"
        )

        m_vals = [0.0] * 12
        for d in divs:
            parts = str(d["pay_date"]).split("-")
            if len(parts) >= 2 and parts[1].isdigit():
                idx = int(parts[1]) - 1
                if 0 <= idx < 12:
                    m_vals[idx] += float(d["net_eur"])
        self.chart.plot_bar("Dividenden nach Monat (Netto EUR)", [f"{m:02d}" for m in range(1, 13)], m_vals)

        self.table.setRowCount(0)
        for d in divs[:8]:
            r = self.table.rowCount()
            self.table.insertRow(r)
            vals = [
                d["ticker"],
                d["asset_name"],
                d["frequency"] if "frequency" in d.keys() else "Quartalsweise",
                d["pay_date"],
                d["status"],
                f"{float(d['net_eur']):.2f}",
                d["broker"],
            ]
            for c, val in enumerate(vals):
                item = QTableWidgetItem(str(val))
                if d["status"] == "Erhalten":
                    item.setForeground(QColor("#2e7d32"))
                elif d["status"] == "Geplant":
                    item.setForeground(QColor("#1565c0"))
                self.table.setItem(r, c, item)
