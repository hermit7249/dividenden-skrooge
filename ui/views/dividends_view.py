from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from core.finance import calc_asset_projected_annual_gross, to_eur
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

        top_bar = QHBoxLayout()
        self.summary_label = QLabel()
        self.depot_filter = QComboBox()
        self.depot_filter.currentTextChanged.connect(self.refresh)

        top_bar.addWidget(self.summary_label, stretch=1)
        top_bar.addWidget(QLabel("Depot / Broker:"))
        top_bar.addWidget(self.depot_filter)
        layout.addLayout(top_bar)

        self.table = create_managed_table(
            [
                "ID",
                "Ticker",
                "Wertpapier",
                "Rhythmus",
                "Ex-Tag",
                "Zahltag",
                "Status",
                "Stück",
                "Brutto",
                "Währung",
                "Steuern",
                "Netto EUR",
                "Broker",
                "Depot",
            ]
        )
        layout.addWidget(self.table, stretch=1)

        self.mgr_bar = TableManagerBar(
            self.table, show_transfer=False, parent=self
        )
        self.mgr_bar.delete_requested.connect(self._delete_selected)
        self.mgr_bar.move_up_requested.connect(lambda: self._move_row(-1))
        self.mgr_bar.move_down_requested.connect(lambda: self._move_row(1))
        self.mgr_bar.edit_requested.connect(self._add_dividend)
        layout.addWidget(self.mgr_bar)

        add_box = QGroupBox("Dividendenbuchung hinzufügen (Prognose/Ist & Depot-Zuordnung)")
        form = QFormLayout(add_box)

        r1 = QHBoxLayout()
        self.ticker_in = QLineEdit()
        self.ticker_in.setPlaceholderText("Ticker (z.B. O)")
        self.name_in = QLineEdit()
        self.name_in.setPlaceholderText("Wertpapiername")
        self.freq_in = QComboBox()
        self.freq_in.addItems(["Monatlich", "Quartalsweise", "Halbjährlich", "Jährlich"])
        self.ex_in = QLineEdit("2026-12-01")
        self.pay_in = QLineEdit("2026-12-15")
        self.status_in = QComboBox()
        self.status_in.addItems(["Erhalten", "Geplant"])
        for w in (self.ticker_in, self.name_in, self.freq_in, self.ex_in, self.pay_in, self.status_in):
            r1.addWidget(w)
        form.addRow("Stammdaten:", r1)

        r2 = QHBoxLayout()
        self.shares_in = QDoubleSpinBox()
        self.shares_in.setRange(0.001, 1_000_000)
        self.shares_in.setValue(25.0)
        self.shares_in.setPrefix("Stück: ")

        self.gross_in = QDoubleSpinBox()
        self.gross_in.setRange(0.01, 1_000_000)
        self.gross_in.setValue(18.50)
        self.gross_in.setPrefix("Brutto: ")

        self.curr_in = QComboBox()
        self.curr_in.addItems(["EUR", "USD", "CHF"])

        self.fx_in = QDoubleSpinBox()
        self.fx_in.setRange(0.01, 100.0)
        self.fx_in.setDecimals(4)
        self.fx_in.setValue(0.92)
        self.fx_in.setPrefix("FX->EUR: ")

        self.tax_in = QDoubleSpinBox()
        self.tax_in.setRange(0.0, 100_000)
        self.tax_in.setValue(2.50)
        self.tax_in.setPrefix("Steuern: ")

        self.broker_in = QComboBox()
        for b in self.db.get_brokers():
            self.broker_in.addItem(b["name"])
        if "Donovia Broker" not in [self.broker_in.itemText(i) for i in range(self.broker_in.count())]:
            self.broker_in.addItem("Donovia Broker")

        self.depot_in = QComboBox()

        add_btn = QPushButton("Buchung speichern")
        add_btn.clicked.connect(self._add_dividend)

        for w in (
            self.shares_in,
            self.gross_in,
            self.curr_in,
            self.fx_in,
            self.tax_in,
            self.broker_in,
            self.depot_in,
            add_btn,
        ):
            r2.addWidget(w)
        form.addRow("Beträge & Depot:", r2)
        layout.addWidget(add_box)

    def _reload_depots_ui(self):
        cur_filter = self.depot_filter.currentText()
        filter_opts = ["Alle Depots"]
        depot_names = ["Donovia Depot", "Scalable Depot", "ING Depot"]

        if hasattr(self.db, "get_depots"):
            rows = self.db.get_depots()
            if rows:
                depot_names = [d["name"] for d in rows]
                for d in rows:
                    filter_opts.append(f"{d['name']} ({d['broker']})")

        self.depot_filter.blockSignals(True)
        self.depot_filter.clear()
        self.depot_filter.addItems(filter_opts)
        if cur_filter in filter_opts:
            self.depot_filter.setCurrentText(cur_filter)
        self.depot_filter.blockSignals(False)

        cur_depot = self.depot_in.currentText()
        self.depot_in.clear()
        self.depot_in.addItems(depot_names)
        if cur_depot in depot_names:
            self.depot_in.setCurrentText(cur_depot)

    def _matches_depot_filter(self, row, selected_filter: str) -> bool:
        if not selected_filter or selected_filter == "Alle Depots":
            return True
        keys = row.keys() if hasattr(row, "keys") else []
        broker = row["broker"] if "broker" in keys else ""
        depot_name = (
            row["depot_name"]
            if "depot_name" in keys and row["depot_name"]
            else f"{broker} Depot"
        )
        pair = f"{depot_name} ({broker})"
        return selected_filter in (pair, depot_name, broker)

    def refresh(self):
        self._reload_depots_ui()
        selected_filter = self.depot_filter.currentText()

        forecast_eur = 0.0
        for a in self.db.get_assets(only_portfolio=True):
            if self._matches_depot_filter(a, selected_filter):
                ann_native = calc_asset_projected_annual_gross(a)
                forecast_eur += to_eur(ann_native, a["currency"] or "EUR")

        self.table.setRowCount(0)
        received_net = 0.0
        planned_net = 0.0

        for d in self.db.get_dividends():
            if not self._matches_depot_filter(d, selected_filter):
                continue
            keys = d.keys() if hasattr(d, "keys") else []
            depot_name = (
                d["depot_name"]
                if "depot_name" in keys and d["depot_name"]
                else f"{d['broker']} Depot"
            )
            net_val = float(d["net_eur"] or 0.0)
            if d["status"] == "Erhalten":
                received_net += net_val
            else:
                planned_net += net_val

            idx = self.table.rowCount()
            self.table.insertRow(idx)
            vals = [
                d["id"],
                d["ticker"],
                d["asset_name"],
                d["frequency"],
                d["ex_date"],
                d["pay_date"],
                d["status"],
                f"{float(d['shares']):.2f}",
                f"{float(d['gross_amount']):.2f}",
                d["currency"],
                f"{float(d['tax_total']):.2f}",
                f"{net_val:.2f}",
                d["broker"],
                depot_name,
            ]
            for c, v in enumerate(vals):
                self.table.setItem(idx, c, QTableWidgetItem(str(v)))

        total_booked = received_net + planned_net
        self.summary_label.setText(
            f"<b>Prognose/Jahr (Portfolio):</b> {forecast_eur:,.2f} EUR   |   "
            f"<b>Erhalten (Netto):</b> {received_net:,.2f} EUR   |   "
            f"<b>Geplant (Netto):</b> {planned_net:,.2f} EUR   |   "
            f"<b>Gebucht gesamt:</b> {total_booked:,.2f} EUR"
        )

    def _selected_id_and_row(self):
        row = self.table.currentRow()
        if row < 0:
            return None, -1
        return int(self.table.item(row, 0).text()), row

    def _add_dividend(self):
        t = self.ticker_in.text().strip().upper()
        if not t:
            QMessageBox.warning(self, "Fehlende Angabe", "Bitte einen Ticker eingeben.")
            return
        name = self.name_in.text().strip() or t
        fx = 1.0 if self.curr_in.currentText() == "EUR" else float(self.fx_in.value())
        gross_eur = float(self.gross_in.value()) * fx
        net_eur = max(0.0, gross_eur - float(self.tax_in.value()))

        self.db.add_dividend(
            {
                "ticker": t,
                "asset_name": name,
                "frequency": self.freq_in.currentText(),
                "ex_date": self.ex_in.text().strip(),
                "pay_date": self.pay_in.text().strip(),
                "status": self.status_in.currentText(),
                "shares": float(self.shares_in.value()),
                "gross_amount": float(self.gross_in.value()),
                "currency": self.curr_in.currentText(),
                "fx_to_eur": fx,
                "tax_total": float(self.tax_in.value()),
                "net_eur": net_eur,
                "broker": self.broker_in.currentText() or "Donovia Broker",
                "depot_name": self.depot_in.currentText() or "Donovia Depot",
            }
        )
        self.ticker_in.clear()
        self.name_in.clear()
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
        self.db.delete_dividend(div_id)
        self.data_changed.emit()
