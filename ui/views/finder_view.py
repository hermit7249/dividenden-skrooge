from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from core.data_feeds import fetch_yahoo_quote, search_exchange_matches
from ui.widgets.table_manager import TableManagerBar, create_managed_table


class ExchangePickerDialog(QDialog):
    def __init__(self, query_text: str, matches: list[dict], parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Börsenplätze für: {query_text}")
        self.resize(760, 360)
        self.selected_match: dict | None = None
        self.park_directly: bool = False

        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Börsenplatz anklicken und in die Liste übernehmen:"))

        self.tbl = create_managed_table(["Ticker", "Börsenplatz", "Name", "Typ", "Währung"])
        lay.addWidget(self.tbl, stretch=1)

        self._matches = matches
        for m in matches:
            r = self.tbl.rowCount()
            self.tbl.insertRow(r)
            vals = [m["ticker"], m["exchange"], m["name"], m["asset_type"], m["currency"]]
            for c, v in enumerate(vals):
                self.tbl.setItem(r, c, QTableWidgetItem(str(v)))
        if matches:
            self.tbl.selectRow(0)

        self.tbl.cellDoubleClicked.connect(lambda _r, _c: self._choose(park=False))

        btns = QHBoxLayout()
        btn_list = QPushButton("In Liste einfügen")
        btn_park = QPushButton("In Liste & Portfolio")
        btn_cancel = QPushButton("Abbrechen")
        btn_list.clicked.connect(lambda: self._choose(park=False))
        btn_park.clicked.connect(lambda: self._choose(park=True))
        btn_cancel.clicked.connect(self.reject)
        btns.addStretch()
        btns.addWidget(btn_list)
        btns.addWidget(btn_park)
        btns.addWidget(btn_cancel)
        lay.addLayout(btns)

    def _choose(self, park: bool):
        row = self.tbl.currentRow()
        if row < 0 or row >= len(self._matches):
            return
        self.selected_match = self._matches[row]
        self.park_directly = park
        self.accept()


class FinderView(QWidget):
    data_changed = Signal()

    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self._market_matches: list[dict] = []
        self._build_ui()
        self.refresh()

    def _build_ui(self):
        layout = QVBoxLayout(self)

        top_bar = QHBoxLayout()
        self.shares_spin = QDoubleSpinBox()
        self.shares_spin.setRange(0.001, 100000.0)
        self.shares_spin.setValue(10.0)
        self.shares_spin.setPrefix("Stück: ")

        self.park_btn = QPushButton("Ins Portfolio parken")
        self.park_btn.clicked.connect(self._park_selected)

        top_bar.addWidget(QLabel("<b>Aktien & ETFs finden:</b>"))
        top_bar.addStretch()
        top_bar.addWidget(self.shares_spin)
        top_bar.addWidget(self.park_btn)
        layout.addLayout(top_bar)

        splitter = QSplitter(Qt.Orientation.Vertical)
        layout.addWidget(splitter, stretch=1)

        # Oberer Bereich: Gespeicherte / lokale Wertpapierliste
        top_widget = QWidget()
        top_lay = QVBoxLayout(top_widget)
        top_lay.setContentsMargins(0, 0, 0, 0)

        self.table = create_managed_table(
            [
                "ID",
                "Ticker",
                "ISIN",
                "Name",
                "Typ",
                "Sektor",
                "Land",
                "Währung",
                "Kurs",
                "Rendite %",
                "Rhythmus",
                "TER %",
                "Broker",
                "Im Portfolio",
            ]
        )
        top_lay.addWidget(self.table)

        self.mgr_bar = TableManagerBar(
            self.table,
            transfer_label="In Portfolio verschieben",
            show_transfer=True,
            parent=self,
        )
        self.mgr_bar.delete_requested.connect(self._delete_selected)
        self.mgr_bar.move_up_requested.connect(lambda: self._move_row(-1))
        self.mgr_bar.move_down_requested.connect(lambda: self._move_row(1))
        self.mgr_bar.move_transfer_requested.connect(self._park_selected)
        self.mgr_bar.edit_requested.connect(self._park_selected)
        top_lay.addWidget(self.mgr_bar)
        splitter.addWidget(top_widget)

        # Unterer Bereich: Filter, Börsenplatz-Übersicht & Manuelles Einfügen
        bottom_box = QGroupBox(
            "Suche, Börsenplätze & Neues Wertpapier / ETF einfügen (Bereich per Trennlinie ziehbar)"
        )
        bot_lay = QVBoxLayout(bottom_box)

        search_row = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText(
            "Suche oder Ticker/Name eingeben (z.B. AAPL, Apple, O, VWCE)..."
        )
        self.search_input.textChanged.connect(self.refresh)
        self.search_input.returnPressed.connect(self._search_exchanges)

        self.type_filter = QComboBox()
        self.type_filter.addItems(["Alle", "Aktie", "ETF"])
        self.type_filter.currentTextChanged.connect(self.refresh)

        self.btn_find_exch = QPushButton("Börsenplätze suchen")
        self.btn_find_exch.clicked.connect(self._search_exchanges)

        self.btn_popup_exch = QPushButton("Als kleines Fenster")
        self.btn_popup_exch.clicked.connect(self._open_exchange_popup)

        search_row.addWidget(self.search_input, stretch=3)
        search_row.addWidget(self.type_filter, stretch=1)
        search_row.addWidget(self.btn_find_exch)
        search_row.addWidget(self.btn_popup_exch)
        bot_lay.addLayout(search_row)

        # Untere Übersicht der gefundenen Börsenplätze zum Anklicken & Einfügen
        exch_box = QGroupBox("Gefundene Börsenplätze (anklicken und in Liste einfügen)")
        exch_lay = QVBoxLayout(exch_box)
        self.exch_table = create_managed_table(["Ticker", "Börsenplatz", "Name", "Typ", "Währung", "Kurs"])
        self.exch_table.setMaximumHeight(140)
        self.exch_table.cellClicked.connect(self._on_exchange_clicked)
        self.exch_table.cellDoubleClicked.connect(lambda _r, _c: self._insert_selected_exchange(park=False))
        exch_lay.addWidget(self.exch_table)

        exch_btn_row = QHBoxLayout()
        self.btn_add_from_exch = QPushButton("In Liste einfügen")
        self.btn_add_from_exch.clicked.connect(lambda: self._insert_selected_exchange(park=False))
        self.btn_add_park_exch = QPushButton("In Liste & Portfolio einfügen")
        self.btn_add_park_exch.clicked.connect(lambda: self._insert_selected_exchange(park=True))
        exch_btn_row.addStretch()
        exch_btn_row.addWidget(self.btn_add_from_exch)
        exch_btn_row.addWidget(self.btn_add_park_exch)
        exch_lay.addLayout(exch_btn_row)
        bot_lay.addWidget(exch_box)

        # Manuelles Einfügen / Übernahmeformular
        form = QFormLayout()
        row1 = QHBoxLayout()
        self.new_ticker = QLineEdit(); self.new_ticker.setPlaceholderText("Ticker (z.B. AAPL)")
        self.new_isin = QLineEdit(); self.new_isin.setPlaceholderText("ISIN")
        self.new_name = QLineEdit(); self.new_name.setPlaceholderText("Name (z.B. Apple Inc.)")
        self.new_type = QComboBox(); self.new_type.addItems(["Aktie", "ETF"])
        self.new_sector = QLineEdit("Technologie")
        self.new_country = QLineEdit("USA")
        for w in (
            self.new_ticker,
            self.new_isin,
            self.new_name,
            self.new_type,
            self.new_sector,
            self.new_country,
        ):
            row1.addWidget(w)
        form.addRow("Stammdaten:", row1)

        row2 = QHBoxLayout()
        self.new_curr = QComboBox(); self.new_curr.addItems(["EUR", "USD", "CHF", "GBP", "DKK"])
        self.new_price = QDoubleSpinBox()
        self.new_price.setRange(0.01, 999999)
        self.new_price.setValue(60.0)
        self.new_price.setPrefix("Kurs: ")
        self.new_yield = QDoubleSpinBox()
        self.new_yield.setRange(0.0, 50.0)
        self.new_yield.setValue(0.5)
        self.new_yield.setSuffix(" %")
        self.new_freq = QComboBox()
        self.new_freq.addItems(["Monatlich", "Quartalsweise", "Halbjährlich", "Jährlich"])
        self.new_months = QLineEdit("02,05,08,11")
        self.new_months.setPlaceholderText("Monate z.B. 02,05,08,11")
        self.new_ter = QDoubleSpinBox()
        self.new_ter.setRange(0.0, 5.0)
        self.new_ter.setValue(0.20)
        self.new_ter.setPrefix("TER: ")
        self.new_ter.setSuffix(" %")
        self.new_broker = QComboBox()
        for b in self.db.get_brokers():
            self.new_broker.addItem(b["name"])
        self.add_btn = QPushButton("In Liste & Portfolio einfügen")
        self.add_btn.clicked.connect(self._add_custom)
        for w in (
            self.new_curr,
            self.new_price,
            self.new_yield,
            self.new_freq,
            self.new_months,
            self.new_ter,
            self.new_broker,
            self.add_btn,
        ):
            row2.addWidget(w)
        form.addRow("Konditionen:", row2)
        bot_lay.addLayout(form)

        splitter.addWidget(bottom_box)
        splitter.setSizes([340, 380])

    def _search_exchanges(self):
        q = self.search_input.text().strip()
        if not q:
            QMessageBox.information(self, "Suche", "Bitte z. B. 'AAPL' oder 'Apple' eingeben.")
            return
        matches = search_exchange_matches(q)
        if not matches:
            QMessageBox.information(
                self,
                "Keine Börsenplätze gefunden",
                f"Für '{q}' wurden aktuell keine Börsenplätze gefunden.",
            )
            return

        enriched: list[dict] = []
        for m in matches:
            quote_res = fetch_yahoo_quote(m["ticker"])
            price_val = float(quote_res["price"]) if quote_res and quote_res.get("price") else 0.0
            curr_val = str(quote_res["currency"]) if quote_res and quote_res.get("currency") else m["currency"]
            entry = dict(m)
            entry["price"] = price_val
            entry["currency"] = curr_val
            enriched.append(entry)

        self._market_matches = enriched
        self.exch_table.setRowCount(0)
        for m in enriched:
            r = self.exch_table.rowCount()
            self.exch_table.insertRow(r)
            price_str = f"{m['price']:.2f}" if m["price"] > 0 else "–"
            vals = [m["ticker"], m["exchange"], m["name"], m["asset_type"], m["currency"], price_str]
            for c, v in enumerate(vals):
                self.exch_table.setItem(r, c, QTableWidgetItem(str(v)))
        if enriched:
            self.exch_table.selectRow(0)
            self._on_exchange_clicked(0, 0)

    def _on_exchange_clicked(self, row: int, _col: int):
        if 0 <= row < len(self._market_matches):
            m = self._market_matches[row]
            self.new_ticker.setText(m["ticker"])
            self.new_name.setText(m["name"])
            self.new_type.setCurrentText(m["asset_type"])
            if m["currency"] in ["EUR", "USD", "CHF", "GBP", "DKK"]:
                self.new_curr.setCurrentText(m["currency"])
            if float(m.get("price", 0.0)) > 0:
                self.new_price.setValue(float(m["price"]))

    def _insert_selected_exchange(self, park: bool):
        row = self.exch_table.currentRow()
        if row < 0 or row >= len(self._market_matches):
            QMessageBox.information(self, "Auswahl", "Bitte zuerst einen Börsenplatz anklicken.")
            return
        m = self._market_matches[row]
        self._save_match_to_db(m, in_portfolio=1 if park else 0)

    def _open_exchange_popup(self):
        q = self.search_input.text().strip()
        if not q:
            QMessageBox.information(self, "Suche", "Bitte z. B. 'AAPL' oder 'Apple' eingeben.")
            return
        if not self._market_matches:
            self._search_exchanges()
        if not self._market_matches:
            return
        dlg = ExchangePickerDialog(q, self._market_matches, self)
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.selected_match:
            self._save_match_to_db(
                dlg.selected_match, in_portfolio=1 if dlg.park_directly else 0
            )

    def _save_match_to_db(self, m: dict, in_portfolio: int):
        price_val = float(m.get("price") or 0.0)
        if price_val <= 0:
            q_res = fetch_yahoo_quote(m["ticker"])
            if q_res and float(q_res.get("price") or 0.0) > 0:
                price_val = float(q_res["price"])
        if price_val <= 0:
            price_val = float(self.new_price.value())

        self.db.add_custom_asset(
            {
                "ticker": m["ticker"],
                "isin": self.new_isin.text().strip() or "N/A",
                "name": m["name"],
                "asset_type": m["asset_type"],
                "sector": self.new_sector.text().strip() or "Allgemein",
                "country": self.new_country.text().strip() or "Global",
                "currency": m["currency"] if m["currency"] in ["EUR", "USD", "CHF", "GBP", "DKK"] else "USD",
                "price": price_val,
                "yield_pct": float(self.new_yield.value()),
                "frequency": self.new_freq.currentText(),
                "pay_months": self.new_months.text().strip() or "03,06,09,12",
                "ter_pct": float(self.new_ter.value()) if m["asset_type"] == "ETF" else 0.0,
                "broker": self.new_broker.currentText() or "Scalable Capital",
                "in_portfolio": in_portfolio,
                "shares": float(self.shares_spin.value()) if in_portfolio else 0.0,
                "avg_buy_price": price_val,
                "next_pay_date": "2026-12-20",
                "description": f"Börsenplatz: {m['exchange']}",
            }
        )
        self.data_changed.emit()

    def _selected_id_and_row(self):
        row = self.table.currentRow()
        if row < 0:
            return None, -1
        return int(self.table.item(row, 0).text()), row

    def refresh(self):
        q = self.search_input.text().strip().lower()
        t_filter = self.type_filter.currentText()
        self.table.setRowCount(0)

        for r in self.db.get_assets(only_portfolio=False):
            if t_filter != "Alle" and r["asset_type"] != t_filter:
                continue
            hay = f"{r['ticker']} {r['isin']} {r['name']} {r['sector']} {r['country']}".lower()
            if q and q not in hay:
                continue
            idx = self.table.rowCount()
            self.table.insertRow(idx)
            vals = [
                r["id"],
                r["ticker"],
                r["isin"],
                r["name"],
                r["asset_type"],
                r["sector"],
                r["country"],
                r["currency"],
                f"{float(r['price']):.2f}",
                f"{float(r['yield_pct']):.1f}%",
                r["frequency"],
                f"{float(r['ter_pct']):.2f}%",
                r["broker"],
                "Ja" if r["in_portfolio"] else "Nein",
            ]
            for c, v in enumerate(vals):
                self.table.setItem(idx, c, QTableWidgetItem(str(v)))

    def _park_selected(self):
        asset_id, _ = self._selected_id_and_row()
        if asset_id is None:
            QMessageBox.information(
                self, "Auswahl", "Bitte zuerst eine Aktie oder einen ETF auswählen."
            )
            return
        self.db.park_in_portfolio(asset_id, shares=float(self.shares_spin.value()))
        self.data_changed.emit()

    def _move_row(self, delta: int):
        cur_id, cur_row = self._selected_id_and_row()
        target_row = cur_row + delta
        if cur_id is None or target_row < 0 or target_row >= self.table.rowCount():
            return
        target_id = int(self.table.item(target_row, 0).text())
        self.db.swap_order("assets", cur_id, target_id)
        self.refresh()
        self.table.selectRow(target_row)

    def _delete_selected(self):
        asset_id, _ = self._selected_id_and_row()
        if asset_id is None:
            return
        if (
            QMessageBox.question(
                self, "Löschen", "Ausgewähltes Wertpapier wirklich löschen?"
            )
            == QMessageBox.StandardButton.Yes
        ):
            self.db.delete_asset(asset_id)
            self.data_changed.emit()

    def _add_custom(self):
        t = self.new_ticker.text().strip().upper()
        n = self.new_name.text().strip()
        if not t or not n:
            QMessageBox.warning(
                self, "Fehlende Angabe", "Bitte mindestens Ticker und Name angeben."
            )
            return
        self.db.add_custom_asset(
            {
                "ticker": t,
                "isin": self.new_isin.text().strip() or "N/A",
                "name": n,
                "asset_type": self.new_type.currentText(),
                "sector": self.new_sector.text().strip() or "Allgemein",
                "country": self.new_country.text().strip() or "Global",
                "currency": self.new_curr.currentText(),
                "price": float(self.new_price.value()),
                "yield_pct": float(self.new_yield.value()),
                "frequency": self.new_freq.currentText(),
                "pay_months": self.new_months.text().strip() or "03,06,09,12",
                "ter_pct": float(self.new_ter.value())
                if self.new_type.currentText() == "ETF"
                else 0.0,
                "broker": self.new_broker.currentText() or "Scalable Capital",
                "in_portfolio": 1,
                "shares": float(self.shares_spin.value()),
                "avg_buy_price": float(self.new_price.value()),
                "next_pay_date": "2026-12-20",
                "description": f"Manuell angelegter {self.new_type.currentText()}.",
            }
        )
        self.new_ticker.clear()
        self.new_isin.clear()
        self.new_name.clear()
        self.data_changed.emit()
