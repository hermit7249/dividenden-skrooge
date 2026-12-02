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
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from core.broker_sync import run_broker_online_sync
from core.data_feeds import SUPPORTED_SOURCES, fetch_quote_from_source
from ui.widgets.table_manager import TableManagerBar, create_managed_table


def _card(title: str) -> tuple[QGroupBox, QFormLayout]:
    box = QGroupBox(title)
    form = QFormLayout(box)
    return box, form


class SettingsView(QWidget):
    data_changed = Signal()

    def __init__(self, db, theme_info: dict, parent=None):
        super().__init__(parent)
        self.db = db
        self.theme_info = theme_info
        self._cards: list[QWidget] = []
        self._build_ui()
        self.load_values()

    def _build_ui(self):
        outer = QVBoxLayout(self)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        outer.addWidget(splitter, stretch=1)

        self.cat_list = QListWidget()
        self.cat_list.addItems(
            [
                "Design & Kvantum",
                "Datenfluss & Quellen",
                "Währungen & Steuern",
                "Broker-Verwaltung",
                "Depots (Skrooge)",
                "Broker abrufen / Online",
                "Import / Export & Skrooge",
            ]
        )
        self.cat_list.currentRowChanged.connect(self._scroll_to_card)
        splitter.addWidget(self.cat_list)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        cards_container = QWidget()
        cards_lay = QVBoxLayout(cards_container)

        c1, f1 = _card("Karte: Design & Kvantum-Erkennung")
        f1.addRow("Aktiver Qt-Style:", QLabel(f"<b>{self.theme_info['style_name']}</b>"))
        f1.addRow(
            "Kvantum erkannt:",
            QLabel("Ja (Kvantum)" if self.theme_info["is_kvantum"] else "Nein"),
        )
        f1.addRow(
            "Farbschema:",
            QLabel("Dunkel" if self.theme_info["is_dark"] else "Hell"),
        )
        f1.addRow("QT_QPA_PLATFORMTHEME:", QLabel(self.theme_info["platform_theme"]))
        f1.addRow("QT_STYLE_OVERRIDE:", QLabel(self.theme_info["qt_style_override"]))
        cards_lay.addWidget(c1)

        c2, f2 = _card("Karte: Datenfluss & Marktquellen")
        self.source_combo = QComboBox()
        self.source_combo.addItems(SUPPORTED_SOURCES)
        self.sync_combo = QComboBox()
        self.sync_combo.addItems(["Manuell", "Beim Start", "Alle 6 Stunden"])
        self.eodhd_key_in = QLineEdit()
        self.eodhd_key_in.setEchoMode(QLineEdit.EchoMode.Password)
        self.eodhd_key_in.setPlaceholderText("EODHD API Token (optional für eodhd.com)")

        btn_fetch_now = QPushButton("Portfolio-Kurse jetzt abrufen")
        btn_fetch_now.clicked.connect(self._sync_portfolio_quotes)

        f2.addRow("Haupt-Datenquelle:", self.source_combo)
        f2.addRow("Aktualisierung:", self.sync_combo)
        f2.addRow("EODHD API-Key:", self.eodhd_key_in)
        f2.addRow("Live-Abruf:", btn_fetch_now)
        cards_lay.addWidget(c2)

        c3, f3 = _card("Karte: Währungen & Steuern")
        self.base_curr = QComboBox()
        self.base_curr.addItems(["EUR", "CHF", "USD"])
        self.abg_spin = QDoubleSpinBox()
        self.abg_spin.setRange(0.0, 50.0)
        self.abg_spin.setSuffix(" %")
        self.soli_spin = QDoubleSpinBox()
        self.soli_spin.setRange(0.0, 20.0)
        self.soli_spin.setSuffix(" %")
        self.freibetrag = QDoubleSpinBox()
        self.freibetrag.setRange(0.0, 100000.0)
        self.freibetrag.setSuffix(" EUR")
        f3.addRow("Basiswährung:", self.base_curr)
        f3.addRow("Abgeltungsteuer:", self.abg_spin)
        f3.addRow("Solidaritätszuschlag:", self.soli_spin)
        f3.addRow("Sparer-Pauschbetrag:", self.freibetrag)
        cards_lay.addWidget(c3)

        c4_box = QGroupBox("Karte: Broker verwalten")
        c4_lay = QVBoxLayout(c4_box)
        self.broker_table = create_managed_table(["ID", "Broker", "Ordergebühr (EUR)", "Land"])
        c4_lay.addWidget(self.broker_table)

        self.broker_mgr = TableManagerBar(
            self.broker_table, show_transfer=False, parent=self
        )
        self.broker_mgr.move_up_requested.connect(lambda: self._move_broker(-1))
        self.broker_mgr.move_down_requested.connect(lambda: self._move_broker(1))
        self.broker_mgr.delete_requested.connect(self._delete_broker)
        self.broker_mgr.edit_requested.connect(self._add_broker)
        c4_lay.addWidget(self.broker_mgr)

        b_add_row = QHBoxLayout()
        self.b_name_in = QLineEdit()
        self.b_name_in.setPlaceholderText("Neuer Broker (z.B. Flatex)")
        self.b_fee_in = QDoubleSpinBox()
        self.b_fee_in.setRange(0.0, 100.0)
        self.b_fee_in.setValue(1.50)
        self.b_fee_in.setSuffix(" EUR")
        self.b_cty_in = QLineEdit("Deutschland")
        btn_b_add = QPushButton("Broker hinzufügen")
        btn_b_add.clicked.connect(self._add_broker)
        for w in (self.b_name_in, self.b_fee_in, self.b_cty_in, btn_b_add):
            b_add_row.addWidget(w)
        c4_lay.addLayout(b_add_row)
        cards_lay.addWidget(c4_box)

        c_depot_box = QGroupBox("Karte: Depots verwalten (Donovia Dividend-Skrooge)")
        c_depot_lay = QVBoxLayout(c_depot_box)
        self.depot_table = create_managed_table(
            ["ID", "Depot", "Broker", "Typ", "Währung", "Notiz"]
        )
        c_depot_lay.addWidget(self.depot_table)

        d_form_row = QHBoxLayout()
        self.d_name_in = QLineEdit()
        self.d_name_in.setPlaceholderText("Depot-Name (z.B. Donovia Depot)")
        self.d_broker_in = QLineEdit()
        self.d_broker_in.setPlaceholderText("Broker (z.B. Donovia Broker)")
        self.d_type_in = QComboBox()
        self.d_type_in.addItems(["Analyse / Beobachtung", "Echt-Depot"])
        self.d_curr_in = QComboBox()
        self.d_curr_in.addItems(["EUR", "USD", "CHF"])
        self.d_note_in = QLineEdit()
        self.d_note_in.setPlaceholderText("Notiz / Zweck")
        btn_d_add = QPushButton("Depot speichern")
        btn_d_add.clicked.connect(self._save_depot)
        btn_d_del = QPushButton("Depot löschen")
        btn_d_del.clicked.connect(self._delete_depot)

        for w in (
            self.d_name_in,
            self.d_broker_in,
            self.d_type_in,
            self.d_curr_in,
            self.d_note_in,
            btn_d_add,
            btn_d_del,
        ):
            d_form_row.addWidget(w)
        c_depot_lay.addLayout(d_form_row)
        cards_lay.addWidget(c_depot_box)

        c_online, f_online = _card("Karte: Broker abrufen / Online")
        self.online_depot_combo = QComboBox()
        self.online_csv_in = QLineEdit()
        self.online_csv_in.setPlaceholderText("Optional: Broker-Auszug / CSV-Datei wählen...")
        btn_online_file = QPushButton("Datei...")
        btn_online_file.clicked.connect(self._pick_online_csv)
        oh_file = QHBoxLayout()
        oh_file.addWidget(self.online_csv_in)
        oh_file.addWidget(btn_online_file)

        btn_online_run = QPushButton("Broker abrufen / Online")
        btn_online_run.clicked.connect(self._run_broker_online)

        self.online_status_lbl = QLabel("Bereit für Broker-Abruf, Auszugsimport oder Analyse-Depots.")
        self.online_status_lbl.setWordWrap(True)

        f_online.addRow("Ziel-Depot:", self.online_depot_combo)
        f_online.addRow("Broker-Auszug:", oh_file)
        f_online.addRow("Aktion:", btn_online_run)
        f_online.addRow("Status:", self.online_status_lbl)
        cards_lay.addWidget(c_online)

        c5, f5 = _card("Karte: Import, Export & Skrooge-Brücke")
        self.dir_edit = QLineEdit()
        btn_dir = QPushButton("Ordner...")
        btn_dir.clicked.connect(self._pick_dir)
        dh = QHBoxLayout()
        dh.addWidget(self.dir_edit)
        dh.addWidget(btn_dir)

        btn_skr = QPushButton("Dividenden-CSV für Skrooge exportieren")
        btn_skr.clicked.connect(self._export_skrooge)
        btn_csv_imp = QPushButton("Dividenden-CSV importieren")
        btn_csv_imp.clicked.connect(self._import_csv)

        io_btns = QHBoxLayout()
        io_btns.addWidget(btn_skr)
        io_btns.addWidget(btn_csv_imp)

        f5.addRow("Export-Ordner:", dh)
        f5.addRow("Aktionen:", io_btns)
        cards_lay.addWidget(c5)

        self._cards = [c1, c2, c3, c4_box, c_depot_box, c_online, c5]
        self.cat_list.setCurrentRow(0)

        self.scroll.setWidget(cards_container)
        splitter.addWidget(self.scroll)
        splitter.setSizes([220, 1020])

        save_btn = QPushButton("Einstellungen speichern")
        save_btn.clicked.connect(self.save_values)
        outer.addWidget(save_btn, alignment=Qt.AlignmentFlag.AlignRight)

        self._refresh_brokers()
        self._refresh_depots()

    def _refresh_depots(self):
        self.depot_table.setRowCount(0)
        self.online_depot_combo.clear()
        if not hasattr(self.db, "get_depots"):
            return
        for d in self.db.get_depots():
            r = self.depot_table.rowCount()
            self.depot_table.insertRow(r)
            vals = [d["id"], d["name"], d["broker"], d["depot_type"], d["currency"], d["note"]]
            for c, v in enumerate(vals):
                self.depot_table.setItem(r, c, QTableWidgetItem(str(v)))
            self.online_depot_combo.addItem(f"{d['name']} | {d['broker']} | {d['depot_type']}")

    def _save_depot(self):
        name = self.d_name_in.text().strip()
        broker = self.d_broker_in.text().strip() or "Donovia Broker"
        if not name or not hasattr(self.db, "add_depot"):
            return
        self.db.add_depot(
            name=name,
            broker=broker,
            depot_type=self.d_type_in.currentText(),
            currency=self.d_curr_in.currentText(),
            note=self.d_note_in.text().strip(),
        )
        self.d_name_in.clear()
        self.d_broker_in.clear()
        self.d_note_in.clear()
        self._refresh_depots()
        self.data_changed.emit()

    def _delete_depot(self):
        row = self.depot_table.currentRow()
        if row < 0 or not hasattr(self.db, "delete_depot"):
            return
        depot_id = int(self.depot_table.item(row, 0).text())
        self.db.delete_depot(depot_id)
        self._refresh_depots()
        self.data_changed.emit()

    def _pick_online_csv(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Broker-Auszug wählen", self.dir_edit.text(), "CSV / Text (*.csv *.txt)"
        )
        if path:
            self.online_csv_in.setText(path)

    def _run_broker_online(self):
        raw = self.online_depot_combo.currentText()
        parts = [p.strip() for p in raw.split("|")]
        depot_name = parts[0] if len(parts) > 0 and parts[0] else "Donovia Depot"
        broker_name = parts[1] if len(parts) > 1 and parts[1] else "Donovia Broker"
        depot_type = parts[2] if len(parts) > 2 and parts[2] else "Analyse / Beobachtung"

        res = run_broker_online_sync(
            broker_name=broker_name,
            depot_name=depot_name,
            depot_type=depot_type,
            csv_path=self.online_csv_in.text().strip(),
            db=self.db,
        )
        self.online_status_lbl.setText(f"<b>[{res.status}]</b> {res.message}")
        if res.imported_count > 0:
            self.data_changed.emit()

    def _scroll_to_card(self, index: int):
        if 0 <= index < len(self._cards):
            self.scroll.ensureWidgetVisible(self._cards[index], 24, 24)

    def _sync_portfolio_quotes(self):
        src = self.source_combo.currentText()
        key = self.eodhd_key_in.text().strip()
        if src == "Manuell / CSV":
            QMessageBox.information(self, "Datenfluss", "Quelle ist auf 'Manuell / CSV' gestellt.")
            return
        if src == "eodhd.com" and not key:
            QMessageBox.warning(
                self,
                "EODHD API-Key fehlt",
                "Bitte zuerst einen EODHD API-Key eingeben oder auf 'Yahoo Finance' wechseln.",
            )
            return

        updated = 0
        for row in self.db.get_assets(only_portfolio=True):
            res = fetch_quote_from_source(src, row["ticker"], eodhd_key=key)
            if res and float(res.get("price", 0.0)) > 0:
                data = dict(row)
                data["price"] = float(res["price"])
                self.db.update_asset(int(row["id"]), data)
                updated += 1

        self.data_changed.emit()
        QMessageBox.information(
            self,
            "Datenfluss abgeschlossen",
            f"Quelle: {src}\nAktualisierte Positionen: {updated}",
        )

    def _refresh_brokers(self):
        self.broker_table.setRowCount(0)
        for b in self.db.get_brokers():
            r = self.broker_table.rowCount()
            self.broker_table.insertRow(r)
            vals = [b["id"], b["name"], f"{float(b['fee_eur']):.2f}", b["country"]]
            for c, v in enumerate(vals):
                self.broker_table.setItem(r, c, QTableWidgetItem(str(v)))

    def _add_broker(self):
        name = self.b_name_in.text().strip()
        if not name:
            return
        self.db.add_broker(
            name, float(self.b_fee_in.value()), self.b_cty_in.text().strip() or "Deutschland"
        )
        self.b_name_in.clear()
        self._refresh_brokers()
        self.data_changed.emit()

    def _move_broker(self, delta: int):
        row = self.broker_table.currentRow()
        target = row + delta
        if row < 0 or target < 0 or target >= self.broker_table.rowCount():
            return
        id_a = int(self.broker_table.item(row, 0).text())
        id_b = int(self.broker_table.item(target, 0).text())
        self.db.swap_order("brokers", id_a, id_b)
        self._refresh_brokers()
        self.broker_table.selectRow(target)

    def _delete_broker(self):
        row = self.broker_table.currentRow()
        if row < 0:
            return
        b_id = int(self.broker_table.item(row, 0).text())
        self.db.delete_broker(b_id)
        self._refresh_brokers()
        self.data_changed.emit()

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
                w.writerow(
                    [
                        d["pay_date"],
                        d["broker"],
                        d["asset_name"],
                        "Dividenden",
                        f"{float(d['net_eur']):.2f}",
                        d["status"],
                    ]
                )
        QMessageBox.information(self, "Skrooge-Export", f"Gespeichert:\n{out_file}")

    def _import_csv(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "CSV importieren", self.dir_edit.text(), "CSV (*.csv)"
        )
        if not path:
            return
        imported = 0
        with Path(path).open("r", encoding="utf-8") as f:
            reader = csv.DictReader(f, delimiter=";")
            for row in reader:
                ticker = (row.get("Ticker") or row.get("Wertpapier") or "").strip().upper()
                if not ticker:
                    continue
                net_str = (row.get("Betrag_EUR") or row.get("Netto") or "0").replace(",", ".")
                try:
                    net_val = float(net_str)
                except ValueError:
                    continue
                self.db.add_dividend(
                    {
                        "ticker": ticker,
                        "asset_name": (row.get("Wertpapier") or ticker).strip(),
                        "frequency": "Quartalsweise",
                        "ex_date": (row.get("Datum") or "2026-12-01").strip(),
                        "pay_date": (row.get("Datum") or "2026-12-01").strip(),
                        "status": (row.get("Status") or "Erhalten").strip(),
                        "shares": 1.0,
                        "gross_amount": net_val,
                        "currency": "EUR",
                        "fx_to_eur": 1.0,
                        "tax_total": 0.0,
                        "net_eur": net_val,
                        "broker": (row.get("Broker") or "Scalable Capital").strip(),
                    }
                )
                imported += 1
        QMessageBox.information(self, "CSV-Import", f"{imported} Buchung(en) importiert.")
        self.data_changed.emit()

    def load_values(self):
        s = self.db.get_settings()
        self.source_combo.setCurrentText(s.get("data_source", "Yahoo Finance"))
        self.sync_combo.setCurrentText(s.get("auto_sync", "Manuell"))
        self.eodhd_key_in.setText(s.get("eodhd_api_key", ""))
        self.base_curr.setCurrentText(s.get("base_currency", "EUR"))
        self.abg_spin.setValue(float(s.get("abgeltungssteuer_pct", "25.0")))
        self.soli_spin.setValue(float(s.get("soli_pct", "5.5")))
        self.freibetrag.setValue(float(s.get("freibetrag_eur", "1000.0")))
        self.dir_edit.setText(s.get("skrooge_export_dir", str(Path.home() / "Dokumente")))

    def save_values(self):
        self.db.save_settings(
            {
                "data_source": self.source_combo.currentText(),
                "auto_sync": self.sync_combo.currentText(),
                "eodhd_api_key": self.eodhd_key_in.text().strip(),
                "base_currency": self.base_curr.currentText(),
                "abgeltungssteuer_pct": self.abg_spin.value(),
                "soli_pct": self.soli_spin.value(),
                "freibetrag_eur": self.freibetrag.value(),
                "skrooge_export_dir": self.dir_edit.text().strip(),
            }
        )
        self.data_changed.emit()
        QMessageBox.information(self, "Gespeichert", "Einstellungen wurden gespeichert.")
