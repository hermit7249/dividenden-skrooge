import csv
from pathlib import Path
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from ui.widgets.chart_widget import ThemeChartWidget


def _make_table(headers: list[str]) -> QTableWidget:
    tbl = QTableWidget(0, len(headers))
    tbl.setHorizontalHeaderLabels(headers)
    tbl.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    tbl.setAlternatingRowColors(True)
    tbl.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
    tbl.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    return tbl


class DashboardView(QWidget):
    def __init__(self, db, theme_info: dict, parent=None):
        super().__init__(parent)
        self.db = db
        self.theme_info = theme_info
        layout = QVBoxLayout(self)
        self.kpi_label = QLabel()
        self.kpi_label.setWordWrap(True)
        layout.addWidget(self.kpi_label)
        self.chart = ThemeChartWidget(self)
        layout.addWidget(self.chart, stretch=2)
        layout.addWidget(QLabel("<b>Aktuelle / Geplante Dividendenbuchungen</b>"))
        self.table = _make_table(["Ticker", "Name", "Zahltag", "Status", "Netto (EUR)", "Broker"])
        layout.addWidget(self.table, stretch=1)
        self.refresh()

    def refresh(self):
        portfolio = self.db.get_assets(only_portfolio=True)
        divs = self.db.get_dividends()
        est_annual = sum(
            float(a["shares"]) * float(a["price"]) * (0.92 if a["currency"] == "USD" else 1.0) * (float(a["yield_pct"]) / 100.0)
            for a in portfolio
        )
        received_net = sum(float(d["net_eur"]) for d in divs if d["status"] == "Erhalten")
        self.kpi_label.setText(
            f"<b>Jahresprognose (Brutto ca.):</b> {est_annual:,.2f} EUR  |  "
            f"<b>Monatsschnitt (ca.):</b> {est_annual / 12:,.2f} EUR  |  "
            f"<b>Erhalten (Netto):</b> {received_net:,.2f} EUR  |  "
            f"<b>Portfolio-Positionen:</b> {len(portfolio)}"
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
        for d in divs[:6]:
            r = self.table.rowCount()
            self.table.insertRow(r)
            for c, val in enumerate([d["ticker"], d["asset_name"], d["pay_date"], d["status"], f"{d['net_eur']:.2f}", d["broker"]]):
                self.table.setItem(r, c, QTableWidgetItem(str(val)))


class FinderView(QWidget):
    portfolio_changed = Signal()

    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Suche nach Ticker, ISIN, Name oder Sektor...")
        self.search_input.textChanged.connect(self.refresh)
        self.type_filter = QComboBox()
        self.type_filter.addItems(["Alle", "Aktie", "ETF"])
        self.type_filter.currentTextChanged.connect(self.refresh)
        self.shares_spin = QDoubleSpinBox()
        self.shares_spin.setRange(0.001, 100000.0)
        self.shares_spin.setValue(10.0)
        self.shares_spin.setPrefix("Stück: ")
        self.park_btn = QPushButton("Ins Portfolio parken")
        self.park_btn.clicked.connect(self.park_selected)
        for w in [self.search_input, self.type_filter, self.shares_spin, self.park_btn]:
            top.addWidget(w)
        layout.addLayout(top)
        self.table = _make_table(["ID", "Ticker", "ISIN", "Name", "Typ", "Sektor", "Währung", "Kurs", "Rendite %", "Rhythmus", "TER %", "Im Portfolio"])
        layout.addWidget(self.table, stretch=2)

        box = QGroupBox("Neues Wertpapier / ETF anlegen & ins Portfolio übernehmen")
        form = QHBoxLayout(box)
        self.new_ticker = QLineEdit(); self.new_ticker.setPlaceholderText("Ticker")
        self.new_isin = QLineEdit(); self.new_isin.setPlaceholderText("ISIN")
        self.new_name = QLineEdit(); self.new_name.setPlaceholderText("Name")
        self.new_type = QComboBox(); self.new_type.addItems(["Aktie", "ETF"])
        self.new_curr = QComboBox(); self.new_curr.addItems(["EUR", "USD", "CHF", "GBP"])
        self.new_price = QDoubleSpinBox(); self.new_price.setRange(0.01, 999999); self.new_price.setValue(50.0)
        self.new_yield = QDoubleSpinBox(); self.new_yield.setRange(0.0, 50.0); self.new_yield.setValue(3.5)
        self.add_btn = QPushButton("Anlegen & Parken")
        self.add_btn.clicked.connect(self.add_custom)
        for w in [self.new_ticker, self.new_isin, self.new_name, self.new_type, self.new_curr, self.new_price, self.new_yield, self.add_btn]:
            form.addWidget(w)
        layout.addWidget(box)
        self.refresh()

    def refresh(self):
        q = self.search_input.text().strip().lower()
        t_filter = self.type_filter.currentText()
        self.table.setRowCount(0)
        for r in self.db.get_assets(False):
            if t_filter != "Alle" and r["asset_type"] != t_filter:
                continue
            if q and q not in f"{r['ticker']} {r['isin']} {r['name']} {r['sector']}".lower():
                continue
            idx = self.table.rowCount()
            self.table.insertRow(idx)
            vals = [r["id"], r["ticker"], r["isin"], r["name"], r["asset_type"], r["sector"], r["currency"], f"{r['price']:.2f}", f"{r['yield_pct']:.1f}%", r["frequency"], f"{r['ter_pct']:.2f}%", "Ja" if r["in_portfolio"] else "Nein"]
            for c, v in enumerate(vals):
                self.table.setItem(idx, c, QTableWidgetItem(str(v)))

    def park_selected(self):
        sel = self.table.currentRow()
        if sel < 0:
            QMessageBox.information(self, "Auswahl", "Bitte zuerst eine Zeile auswählen.")
            return
        self.db.park_in_portfolio(int(self.table.item(sel, 0).text()), float(self.shares_spin.value()))
        self.refresh()
        self.portfolio_changed.emit()

    def add_custom(self):
        if not self.new_ticker.text().strip() or not self.new_name.text().strip():
            return
        self.db.add_custom_asset({
            "ticker": self.new_ticker.text().strip(),
            "isin": self.new_isin.text().strip() or "N/A",
            "name": self.new_name.text().strip(),
            "asset_type": self.new_type.currentText(),
            "sector": "Allgemein",
            "country": "Global",
            "currency": self.new_curr.currentText(),
            "price": float(self.new_price.value()),
            "yield_pct": float(self.new_yield.value()),
            "frequency": "Quartalsweise",
            "pay_months": "03,06,09,12",
            "ter_pct": 0.20 if self.new_type.currentText() == "ETF" else 0.0,
            "broker": "Scalable Capital",
            "shares": float(self.shares_spin.value()),
            "avg_buy_price": float(self.new_price.value()),
            "next_pay_date": "2026-12-20",
        })
        self.new_ticker.clear(); self.new_isin.clear(); self.new_name.clear()
        self.refresh()
        self.portfolio_changed.emit()


class PortfolioView(QWidget):
    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        layout = QVBoxLayout(self)
        self.summary_label = QLabel()
        layout.addWidget(self.summary_label)
        self.table = _make_table(["Ticker", "Name", "Typ", "Sektor", "Stück", "Kaufkurs", "Akt. Kurs", "Rendite %", "Ausschüttung", "TER %", "Broker", "Nächster Zahltag"])
        layout.addWidget(self.table)
        self.refresh()

    def refresh(self):
        rows = self.db.get_assets(True)
        self.table.setRowCount(0)
        total_eur = 0.0
        for r in rows:
            fx = 0.92 if r["currency"] == "USD" else 1.0
            total_eur += float(r["shares"]) * float(r["price"]) * fx
            idx = self.table.rowCount()
            self.table.insertRow(idx)
            vals = [r["ticker"], r["name"], r["asset_type"], r["sector"], f"{r['shares']:.2f}", f"{r['avg_buy_price']:.2f} {r['currency']}", f"{r['price']:.2f} {r['currency']}", f"{r['yield_pct']:.1f}%", r["frequency"], f"{r['ter_pct']:.2f}%", r["broker"], r["next_pay_date"]]
            for c, v in enumerate(vals):
                self.table.setItem(idx, c, QTableWidgetItem(str(v)))
        self.summary_label.setText(f"<b>Positionen im Portfolio:</b> {len(rows)}  |  <b>Wert (ca.):</b> {total_eur:,.2f} EUR")


class DividendsView(QWidget):
    data_changed = Signal()

    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        layout = QVBoxLayout(self)
        self.table = _make_table(["Ticker", "Wertpapier", "Ex-Datum", "Zahltag", "Status", "Stück", "Brutto", "Währung", "Steuern", "Netto (EUR)", "Broker"])
        layout.addWidget(self.table, stretch=2)
        box = QGroupBox("Neue Dividende / Ausschüttung buchen")
        row = QHBoxLayout(box)
        self.t_in = QLineEdit(); self.t_in.setPlaceholderText("Ticker")
        self.n_in = QLineEdit(); self.n_in.setPlaceholderText("Name")
        self.d_in = QLineEdit("2026-12-20")
        self.s_in = QComboBox(); self.s_in.addItems(["Erhalten", "Geplant"])
        self.g_in = QDoubleSpinBox(); self.g_in.setRange(0.01, 100000); self.g_in.setValue(25.0)
        self.c_in = QComboBox(); self.c_in.addItems(["EUR", "USD", "CHF"])
        self.net_in = QDoubleSpinBox(); self.net_in.setRange(0.0, 100000); self.net_in.setValue(18.5)
        btn = QPushButton("Buchen"); btn.clicked.connect(self.add_div)
        for w in [self.t_in, self.n_in, self.d_in, self.s_in, self.g_in, self.c_in, self.net_in, btn]:
            row.addWidget(w)
        layout.addWidget(box)
        self.refresh()

    def refresh(self):
        self.table.setRowCount(0)
        for d in self.db.get_dividends():
            idx = self.table.rowCount()
            self.table.insertRow(idx)
            vals = [d["ticker"], d["asset_name"], d["ex_date"], d["pay_date"], d["status"], f"{d['shares']:.2f}", f"{d['gross_amount']:.2f}", d["currency"], f"{d['tax_total']:.2f}", f"{d['net_eur']:.2f}", d["broker"]]
            for c, v in enumerate(vals):
                self.table.setItem(idx, c, QTableWidgetItem(str(v)))

    def add_div(self):
        t = self.t_in.text().strip().upper()
        if not t:
            return
        self.db.add_dividend({
            "ticker": t,
            "asset_name": self.n_in.text().strip() or t,
            "ex_date": self.d_in.text().strip(),
            "pay_date": self.d_in.text().strip(),
            "status": self.s_in.currentText(),
            "shares": 10.0,
            "gross_amount": float(self.g_in.value()),
            "currency": self.c_in.currentText(),
            "fx_to_eur": 0.92 if self.c_in.currentText() == "USD" else 1.0,
            "tax_total": max(0.0, float(self.g_in.value()) - float(self.net_in.value())),
            "net_eur": float(self.net_in.value()),
            "broker": "Scalable Capital",
        })
        self.t_in.clear(); self.n_in.clear()
        self.refresh()
        self.data_changed.emit()


class CalendarView(QWidget):
    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("<b>Ausschüttungs-Matrix (Monate 01–12)</b>"))
        self.table = _make_table(["Ticker", "Name", "Rhythmus"] + [f"{m:02d}" for m in range(1, 13)])
        layout.addWidget(self.table)
        self.refresh()

    def refresh(self):
        self.table.setRowCount(0)
        for a in self.db.get_assets(True):
            idx = self.table.rowCount()
            self.table.insertRow(idx)
            active = {m.strip() for m in str(a["pay_months"]).split(",") if m.strip()}
            vals = [a["ticker"], a["name"], a["frequency"]] + ["●" if f"{m:02d}" in active else "–" for m in range(1, 13)]
            for c, v in enumerate(vals):
                self.table.setItem(idx, c, QTableWidgetItem(v))


class AnalyticsView(QWidget):
    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        layout = QHBoxLayout(self)
        self.sector_chart = ThemeChartWidget(self)
        self.type_chart = ThemeChartWidget(self)
        layout.addWidget(self.sector_chart)
        layout.addWidget(self.type_chart)
        self.refresh()

    def refresh(self):
        by_sec, by_typ = {}, {}
        for a in self.db.get_assets(True):
            fx = 0.92 if a["currency"] == "USD" else 1.0
            val = float(a["shares"]) * float(a["price"]) * fx
            by_sec[a["sector"]] = by_sec.get(a["sector"], 0.0) + val
            by_typ[a["asset_type"]] = by_typ.get(a["asset_type"], 0.0) + val
        self.sector_chart.plot_pie("Nach Sektor (EUR)", list(by_sec.keys()), list(by_sec.values()))
        self.type_chart.plot_pie("Aktien vs. ETFs (EUR)", list(by_typ.keys()), list(by_typ.values()))


class SettingsView(QWidget):
    settings_saved = Signal()

    def __init__(self, db, theme_info: dict, parent=None):
        super().__init__(parent)
        self.db = db
        self.theme_info = theme_info
        outer = QVBoxLayout(self)
        tabs = QTabWidget()
        outer.addWidget(tabs)

        w_d = QWidget(); fd = QFormLayout(w_d)
        fd.addRow("Qt-Style:", QLabel(self.theme_info["style_name"]))
        fd.addRow("Kvantum erkannt:", QLabel("Ja" if self.theme_info["is_kvantum"] else "Nein"))
        tabs.addTab(w_d, "Design & Kvantum")

        w_src = QWidget(); fs = QFormLayout(w_src)
        self.src_combo = QComboBox(); self.src_combo.addItems(["Yahoo Finance", "Manuell / CSV"])
        self.sync_combo = QComboBox(); self.sync_combo.addItems(["Manuell", "Beim Start"])
        fs.addRow("Datenquelle:", self.src_combo)
        fs.addRow("Sync:", self.sync_combo)
        tabs.addTab(w_src, "Datenfluss")

        w_io = QWidget(); fio = QFormLayout(w_io)
        self.dir_edit = QLineEdit()
        b_dir = QPushButton("Ordner..."); b_dir.clicked.connect(self._pick_dir)
        h = QHBoxLayout(); h.addWidget(self.dir_edit); h.addWidget(b_dir)
        b_skr = QPushButton("CSV für Skrooge exportieren"); b_skr.clicked.connect(self._export_skrooge)
        fio.addRow("Export-Ordner:", h)
        fio.addRow("Skrooge:", b_skr)
        tabs.addTab(w_io, "Import/Export & Skrooge")

        save_btn = QPushButton("Speichern"); save_btn.clicked.connect(self.save_values)
        outer.addWidget(save_btn, alignment=Qt.AlignmentFlag.AlignRight)
        self.load_values()

    def _pick_dir(self):
        d = QFileDialog.getExistingDirectory(self, "Ordner wählen", self.dir_edit.text())
        if d:
            self.dir_edit.setText(d)

    def _export_skrooge(self):
        out_dir = Path(self.dir_edit.text().strip() or str(Path.home()))
        out_dir.mkdir(parents=True, exist_ok=True)
        out_file = out_dir / "dividenden_fuer_skrooge.csv"
        with out_file.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["Datum", "Broker", "Wertpapier", "Kategorie", "Betrag_EUR", "Status"])
            for d in self.db.get_dividends():
                w.writerow([d["pay_date"], d["broker"], d["asset_name"], "Dividenden", f"{d['net_eur']:.2f}", d["status"]])
        QMessageBox.information(self, "Skrooge-Export", f"Gespeichert:\n{out_file}")

    def load_values(self):
        s = self.db.get_settings()
        self.src_combo.setCurrentText(s.get("data_source", "Yahoo Finance"))
        self.sync_combo.setCurrentText(s.get("auto_sync", "Manuell"))
        self.dir_edit.setText(s.get("skrooge_export_dir", str(Path.home() / "Dokumente")))

    def save_values(self):
        self.db.save_settings({
            "data_source": self.src_combo.currentText(),
            "auto_sync": self.sync_combo.currentText(),
            "skrooge_export_dir": self.dir_edit.text().strip(),
        })
        self.settings_saved.emit()
        QMessageBox.information(self, "Gespeichert", "Einstellungen gespeichert.")
