from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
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
from core.finance import calc_dividend_net_eur, fx_rate
from ui.widgets.chart_widget import ThemeChartWidget
from ui.widgets.table_manager import TableManagerBar, create_managed_table


class DividendsView(QWidget):
    data_changed = Signal()

    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self._build_ui()
        self.refresh()

    def _build_ui(self):
        layout = QVBoxLayout(self)

        main_splitter = QSplitter(Qt.Orientation.Horizontal)
        layout.addWidget(main_splitter, stretch=1)

        left_widget = QWidget()
        left_lay = QVBoxLayout(left_widget)
        left_lay.setContentsMargins(0, 0, 0, 0)

        self.table = create_managed_table(
            [
                "ID",
                "Ticker",
                "Wertpapier",
                "Turnus",
                "Stück",
                "Brutto",
                "Währung",
                "Steuern",
                "Netto (EUR)",
                "Status",
                "Broker",
            ]
        )
        self.table.currentCellChanged.connect(lambda *_: self._update_detail_panel())
        left_lay.addWidget(self.table, stretch=1)

        self.mgr_bar = TableManagerBar(
            self.table,
            transfer_label="Status wechseln",
            show_transfer=True,
            parent=self,
        )
        self.mgr_bar.edit_requested.connect(self._edit_selected)
        self.mgr_bar.delete_requested.connect(self._delete_selected)
        self.mgr_bar.move_up_requested.connect(lambda: self._move_row(-1))
        self.mgr_bar.move_down_requested.connect(lambda: self._move_row(1))
        self.mgr_bar.move_transfer_requested.connect(self._toggle_status)
        left_lay.addWidget(self.mgr_bar)
        main_splitter.addWidget(left_widget)

        right_widget = QWidget()
        right_lay = QVBoxLayout(right_widget)
        right_lay.setContentsMargins(0, 0, 0, 0)

        self.detail_box = QGroupBox("Firmen-/ETF-Detailansicht & Bester Vergleich")
        dl = QVBoxLayout(self.detail_box)
        self.detail_label = QLabel("Bitte eine Zeile auswählen.")
        self.detail_label.setWordWrap(True)
        self.compare_label = QLabel()
        self.compare_label.setWordWrap(True)
        dl.addWidget(self.detail_label)
        dl.addWidget(self.compare_label)
        right_lay.addWidget(self.detail_box)

        chart_box = QGroupBox("Zukunftsplan Dividenden (Balken / Linie)")
        cl = QVBoxLayout(chart_box)
        mode_row = QHBoxLayout()
        self.chart_mode = QComboBox()
        self.chart_mode.addItems(["Balkendiagramm", "Liniendiagramm"])
        self.chart_mode.currentTextChanged.connect(lambda _t: self._update_detail_panel())
        mode_row.addWidget(QLabel("Darstellung:"))
        mode_row.addWidget(self.chart_mode)
        mode_row.addStretch()
        cl.addLayout(mode_row)

        self.plan_chart = ThemeChartWidget(self)
        cl.addWidget(self.plan_chart)
        right_lay.addWidget(chart_box, stretch=1)

        main_splitter.addWidget(right_widget)
        main_splitter.setSizes([760, 520])

        entry_box = QGroupBox("Neue Dividende / Ausschüttung buchen")
        row = QHBoxLayout(entry_box)
        self.t_in = QLineEdit(); self.t_in.setPlaceholderText("Ticker (z.B. O)")
        self.n_in = QLineEdit(); self.n_in.setPlaceholderText("Wertpapier / Firma")
        self.freq_in = QComboBox(); self.freq_in.addItems(["Monatlich", "Quartalsweise", "Halbjährlich", "Jährlich"])
        self.sh_in = QDoubleSpinBox(); self.sh_in.setRange(0.01, 1_000_000); self.sh_in.setValue(10.0); self.sh_in.setPrefix("Stück: ")
        self.g_in = QDoubleSpinBox(); self.g_in.setRange(0.01, 1_000_000); self.g_in.setValue(25.0); self.g_in.setPrefix("Brutto: ")
        self.c_in = QComboBox(); self.c_in.addItems(["EUR", "USD", "CHF", "GBP", "DKK"])
        self.d_in = QLineEdit("2026-12-20")
        self.s_in = QComboBox(); self.s_in.addItems(["Erhalten", "Geplant"])
        self.b_in = QComboBox()
        for b in self.db.get_brokers():
            self.b_in.addItem(b["name"])
        btn_add = QPushButton("Buchen")
        btn_add.clicked.connect(self._add_dividend)

        for w in (self.t_in, self.n_in, self.freq_in, self.sh_in, self.g_in, self.c_in, self.d_in, self.s_in, self.b_in, btn_add):
            row.addWidget(w)
        layout.addWidget(entry_box)

    def _selected_id_and_row(self):
        row = self.table.currentRow()
        if row < 0:
            return None, -1
        return int(self.table.item(row, 0).text()), row

    def refresh(self):
        rows = self.db.get_dividends()
        self.table.setRowCount(0)
        for d in rows:
            idx = self.table.rowCount()
            self.table.insertRow(idx)
            freq = d["frequency"] if "frequency" in d.keys() else "Quartalsweise"
            vals = [
                d["id"],
                d["ticker"],
                d["asset_name"],
                freq,
                f"{float(d['shares']):.2f}",
                f"{float(d['gross_amount']):.2f}",
                d["currency"],
                f"{float(d['tax_total']):.2f}",
                f"{float(d['net_eur']):.2f}",
                d["status"],
                d["broker"],
            ]
            for c, v in enumerate(vals):
                item = QTableWidgetItem(str(v))
                if d["status"] == "Erhalten":
                    item.setForeground(QColor("#2e7d32"))
                elif d["status"] == "Geplant":
                    item.setForeground(QColor("#1565c0"))
                self.table.setItem(idx, c, item)

        if self.table.rowCount() > 0 and self.table.currentRow() < 0:
            self.table.selectRow(0)
        self._update_detail_panel()

    def _update_detail_panel(self):
        div_id, _ = self._selected_id_and_row()
        assets = self.db.get_assets(only_portfolio=False)
        best = max(assets, key=lambda x: float(x["yield_pct"] or 0.0)) if assets else None

        if div_id is None:
            self.detail_label.setText("Keine Buchung ausgewählt.")
            self.compare_label.setText("")
            self.plan_chart.plot_bar("Zukunftsplan (Netto EUR)", ["J1", "J2", "J3", "J4", "J5"], [0, 0, 0, 0, 0])
            return

        d = self.db.conn.execute("SELECT * FROM dividends WHERE id = ?", (div_id,)).fetchone()
        if not d:
            return
        asset = self.db.get_asset_by_ticker(d["ticker"])
        freq = d["frequency"] if "frequency" in d.keys() else "Quartalsweise"
        mult = 12.0 if freq == "Monatlich" else 4.0 if freq == "Quartalsweise" else 2.0 if freq == "Halbjährlich" else 1.0
        base_annual_net = float(d["net_eur"]) * mult

        if asset:
            desc = asset["description"] or "Keine Firmenbeschreibung hinterlegt."
            self.detail_label.setText(
                f"<b>{asset['name']} ({asset['ticker']})</b> – {asset['asset_type']} | "
                f"Sektor: <b>{asset['sector']}</b> | Land: <b>{asset['country']}</b> | "
                f"Rendite: <b>{float(asset['yield_pct']):.1f}%</b><br>{desc}"
            )
        else:
            self.detail_label.setText(
                f"<b>{d['asset_name']} ({d['ticker']})</b> | Zahltag: {d['pay_date']} | Broker: {d['broker']}"
            )

        if best:
            self.compare_label.setText(
                f"<b>Bester Vergleich / Vorschlag:</b> {best['name']} ({best['ticker']}) – "
                f"<b>{float(best['yield_pct']):.1f}%</b> ({best['frequency']}, {best['broker']})"
            )

        years = ["Jahr 1", "Jahr 2", "Jahr 3", "Jahr 4", "Jahr 5"]
        proj = [base_annual_net * ((1.05) ** i) for i in range(5)]
        if self.chart_mode.currentText() == "Liniendiagramm":
            self.plan_chart.plot_line(f"Zukunftsplan {d['ticker']} (Netto EUR/Jahr)", years, proj, "EUR/Jahr")
        else:
            self.plan_chart.plot_bar(f"Zukunftsplan {d['ticker']} (Netto EUR/Jahr)", years, proj, "EUR/Jahr")

    def _add_dividend(self):
        t = self.t_in.text().strip().upper()
        if not t:
            QMessageBox.information(self, "Hinweis", "Bitte einen Ticker eingeben.")
            return
        curr = self.c_in.currentText()
        gross = float(self.g_in.value())
        asset = self.db.get_asset_by_ticker(t)
        country = asset["country"] if asset else ("USA" if curr == "USD" else "Deutschland")
        settings = self.db.get_settings()
        _, tax_eur, net_eur = calc_dividend_net_eur(
            gross_amount=gross,
            currency=curr,
            country=country,
            abgeltungssteuer_pct=float(settings.get("abgeltungssteuer_pct", "25.0")),
            soli_pct=float(settings.get("soli_pct", "5.5")),
            freibetrag_remaining_eur=0.0,
        )
        self.db.add_dividend(
            {
                "ticker": t,
                "asset_name": self.n_in.text().strip() or t,
                "frequency": self.freq_in.currentText(),
                "ex_date": self.d_in.text().strip(),
                "pay_date": self.d_in.text().strip(),
                "status": self.s_in.currentText(),
                "shares": float(self.sh_in.value()),
                "gross_amount": gross,
                "currency": curr,
                "fx_to_eur": fx_rate(curr),
                "tax_total": tax_eur,
                "net_eur": net_eur,
                "broker": self.b_in.currentText() or "Scalable Capital",
            }
        )
        self.t_in.clear()
        self.n_in.clear()
        self.data_changed.emit()

    def _edit_selected(self):
        div_id, _ = self._selected_id_and_row()
        if div_id is None:
            return
        d = self.db.conn.execute("SELECT * FROM dividends WHERE id = ?", (div_id,)).fetchone()
        if not d:
            return
        dlg = QDialog(self)
        dlg.setWindowTitle(f"Dividende verwalten – {d['ticker']}")
        form = QFormLayout(dlg)
        gross_in = QDoubleSpinBox(); gross_in.setRange(0.0, 1_000_000); gross_in.setDecimals(2); gross_in.setValue(float(d["gross_amount"]))
        tax_in = QDoubleSpinBox(); tax_in.setRange(0.0, 1_000_000); tax_in.setDecimals(2); tax_in.setValue(float(d["tax_total"]))
        net_in = QDoubleSpinBox(); net_in.setRange(0.0, 1_000_000); net_in.setDecimals(2); net_in.setValue(float(d["net_eur"]))
        status_in = QComboBox(); status_in.addItems(["Erhalten", "Geplant"]); status_in.setCurrentText(d["status"])
        form.addRow("Brutto:", gross_in)
        form.addRow("Steuern (EUR):", tax_in)
        form.addRow("Netto (EUR):", net_in)
        form.addRow("Status:", status_in)
        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btns.accepted.connect(dlg.accept)
        btns.rejected.connect(dlg.reject)
        form.addRow(btns)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            data = dict(d)
            data.update(
                {
                    "gross_amount": float(gross_in.value()),
                    "tax_total": float(tax_in.value()),
                    "net_eur": float(net_in.value()),
                    "status": status_in.currentText(),
                }
            )
            self.db.update_dividend(div_id, data)
            self.data_changed.emit()

    def _toggle_status(self):
        div_id, _ = self._selected_id_and_row()
        if div_id is None:
            return
        d = self.db.conn.execute("SELECT * FROM dividends WHERE id = ?", (div_id,)).fetchone()
        if not d:
            return
        data = dict(d)
        data["status"] = "Geplant" if d["status"] == "Erhalten" else "Erhalten"
        self.db.update_dividend(div_id, data)
        self.data_changed.emit()

    def _move_row(self, delta: int):
        cur_id, cur_row = self._selected_id_and_row()
        target_row = cur_row + delta
        if cur_id is None or target_row < 0 or target_row >= self.table.rowCount():
            return
        target_id = int(self.table.item(target_row, 0).text())
        self.db.swap_order("dividends", cur_id, target_id)
        self.refresh()
        self.table.selectRow(target_row)

    def _delete_selected(self):
        div_id, _ = self._selected_id_and_row()
        if div_id is None:
            return
        if QMessageBox.question(self, "Löschen", "Ausgewählte Dividendenbuchung löschen?") == QMessageBox.StandardButton.Yes:
            self.db.delete_dividend(div_id)
            self.data_changed.emit()
