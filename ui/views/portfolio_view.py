from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from core.finance import to_eur
from ui.widgets.table_manager import TableManagerBar, create_managed_table


class PortfolioView(QWidget):
    data_changed = Signal()

    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self._build_ui()
        self.refresh()

    def _build_ui(self):
        layout = QVBoxLayout(self)

        top_row = QHBoxLayout()
        self.summary_label = QLabel()
        self.depot_filter = QComboBox()
        self.depot_filter.currentTextChanged.connect(self.refresh)

        top_row.addWidget(self.summary_label, stretch=1)
        top_row.addWidget(QLabel("Depot / Broker:"))
        top_row.addWidget(self.depot_filter)
        layout.addLayout(top_row)

        self.table = create_managed_table(
            [
                "ID",
                "Ticker",
                "Name",
                "Typ",
                "Sektor",
                "Land",
                "Stück",
                "Kaufkurs",
                "Akt. Kurs",
                "Rendite %",
                "YoC %",
                "Ausschüttung",
                "TER %",
                "Broker",
                "Depot",
                "Nächster Zahltag",
            ]
        )
        layout.addWidget(self.table, stretch=1)

        self.mgr_bar = TableManagerBar(
            self.table,
            transfer_label="Aus Portfolio entfernen",
            show_transfer=True,
            parent=self,
        )
        self.mgr_bar.edit_requested.connect(self._edit_selected)
        self.mgr_bar.delete_requested.connect(self._delete_selected)
        self.mgr_bar.move_up_requested.connect(lambda: self._move_row(-1))
        self.mgr_bar.move_down_requested.connect(lambda: self._move_row(1))
        self.mgr_bar.move_transfer_requested.connect(self._remove_from_portfolio)
        layout.addWidget(self.mgr_bar)

    def _selected_id_and_row(self):
        row = self.table.currentRow()
        if row < 0:
            return None, -1
        return int(self.table.item(row, 0).text()), row

    def _reload_depot_filter(self):
        cur = self.depot_filter.currentText()
        options = ["Alle Depots"]
        if hasattr(self.db, "get_depots"):
            for d in self.db.get_depots():
                options.append(f"{d['name']} ({d['broker']})")
        self.depot_filter.blockSignals(True)
        self.depot_filter.clear()
        self.depot_filter.addItems(options)
        if cur in options:
            self.depot_filter.setCurrentText(cur)
        self.depot_filter.blockSignals(False)

    def refresh(self):
        self._reload_depot_filter()
        selected_filter = self.depot_filter.currentText()

        rows = self.db.get_assets(only_portfolio=True)
        self.table.setRowCount(0)
        total_eur = 0.0
        shown_count = 0

        for r in rows:
            keys = r.keys() if hasattr(r, "keys") else []
            depot_name = r["depot_name"] if "depot_name" in keys and r["depot_name"] else f"{r['broker']} Depot"
            label_pair = f"{depot_name} ({r['broker']})"

            if selected_filter and selected_filter != "Alle Depots":
                if selected_filter != label_pair and selected_filter != depot_name and selected_filter != r["broker"]:
                    continue

            shown_count += 1
            shares = float(r["shares"] or 0.0)
            price = float(r["price"] or 0.0)
            avg_buy = float(r["avg_buy_price"] or price)
            yld = float(r["yield_pct"] or 0.0)
            yoc = yld * (price / avg_buy) if avg_buy > 0 else yld
            total_eur += to_eur(shares * price, r["currency"])

            idx = self.table.rowCount()
            self.table.insertRow(idx)
            vals = [
                r["id"],
                r["ticker"],
                r["name"],
                r["asset_type"],
                r["sector"],
                r["country"],
                f"{shares:.2f}",
                f"{avg_buy:.2f} {r['currency']}",
                f"{price:.2f} {r['currency']}",
                f"{yld:.1f}%",
                f"{yoc:.1f}%",
                r["frequency"],
                f"{float(r['ter_pct']):.2f}%",
                r["broker"],
                depot_name,
                r["next_pay_date"],
            ]
            for c, v in enumerate(vals):
                self.table.setItem(idx, c, QTableWidgetItem(str(v)))

        self.summary_label.setText(
            f"<b>Positionen ({selected_filter or 'Alle Depots'}):</b> {shown_count}   |   "
            f"<b>Depotwert (ca.):</b> {total_eur:,.2f} EUR"
        )

    def _edit_selected(self):
        asset_id, _ = self._selected_id_and_row()
        if asset_id is None:
            return
        row = self.db.conn.execute("SELECT * FROM assets WHERE id = ?", (asset_id,)).fetchone()
        if not row:
            return

        dlg = QDialog(self)
        dlg.setWindowTitle(f"Position verwalten – {row['ticker']}")
        form = QFormLayout(dlg)

        shares_in = QDoubleSpinBox()
        shares_in.setRange(0.0, 1_000_000)
        shares_in.setDecimals(3)
        shares_in.setValue(float(row["shares"] or 0.0))

        buy_in = QDoubleSpinBox()
        buy_in.setRange(0.0, 1_000_000)
        buy_in.setDecimals(2)
        buy_in.setValue(float(row["avg_buy_price"] or row["price"]))

        price_in = QDoubleSpinBox()
        price_in.setRange(0.01, 1_000_000)
        price_in.setDecimals(2)
        price_in.setValue(float(row["price"]))

        yield_in = QDoubleSpinBox()
        yield_in.setRange(0.0, 100.0)
        yield_in.setDecimals(2)
        yield_in.setValue(float(row["yield_pct"]))

        freq_in = QComboBox()
        freq_in.addItems(["Monatlich", "Quartalsweise", "Halbjährlich", "Jährlich"])
        freq_in.setCurrentText(row["frequency"])

        broker_in = QComboBox()
        for b in self.db.get_brokers():
            broker_in.addItem(b["name"])
        if not any(b["name"] == "Donovia Broker" for b in self.db.get_brokers()):
            broker_in.addItem("Donovia Broker")
        broker_in.setCurrentText(row["broker"])

        depot_in = QComboBox()
        depot_names = ["Donovia Depot", "Scalable Depot", "ING Depot"]
        if hasattr(self.db, "get_depots"):
            depot_names = [d["name"] for d in self.db.get_depots()] or depot_names
        depot_in.addItems(depot_names)
        row_keys = row.keys() if hasattr(row, "keys") else []
        if "depot_name" in row_keys and row["depot_name"]:
            depot_in.setCurrentText(row["depot_name"])

        desc_in = QLineEdit(row["description"] or "")

        form.addRow("Stückzahl:", shares_in)
        form.addRow("Kaufkurs:", buy_in)
        form.addRow("Akt. Kurs:", price_in)
        form.addRow("Rendite %:", yield_in)
        form.addRow("Rhythmus:", freq_in)
        form.addRow("Broker:", broker_in)
        form.addRow("Depot (Skrooge):", depot_in)
        form.addRow("Info / Notiz:", desc_in)

        btns = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        btns.accepted.connect(dlg.accept)
        btns.rejected.connect(dlg.reject)
        form.addRow(btns)

        if dlg.exec() == QDialog.DialogCode.Accepted:
            data = dict(row)
            data.update(
                {
                    "shares": float(shares_in.value()),
                    "avg_buy_price": float(buy_in.value()),
                    "price": float(price_in.value()),
                    "yield_pct": float(yield_in.value()),
                    "frequency": freq_in.currentText(),
                    "broker": broker_in.currentText(),
                    "depot_name": depot_in.currentText(),
                    "description": desc_in.text().strip(),
                    "in_portfolio": 1,
                }
            )
            self.db.update_asset(asset_id, data)
            self.data_changed.emit()

    def _remove_from_portfolio(self):
        asset_id, _ = self._selected_id_and_row()
        if asset_id is None:
            return
        self.db.set_portfolio_status(asset_id, 0)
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
                self, "Löschen", "Position komplett aus der Datenbank löschen?"
            )
            == QMessageBox.StandardButton.Yes
        ):
            self.db.delete_asset(asset_id)
            self.data_changed.emit()
