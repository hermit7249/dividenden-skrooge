from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QHeaderView,
    QLabel,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from core.finance import FX_TO_EUR, WITHHOLDING_TAX_BY_COUNTRY, to_eur


class SidebarInfoDock(QWidget):
    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        layout = QVBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)

        tabs = QTabWidget()
        layout.addWidget(tabs)

        w_curr = QWidget()
        fc = QFormLayout(w_curr)
        self.amount_spin = QDoubleSpinBox()
        self.amount_spin.setRange(0.0, 10_000_000.0)
        self.amount_spin.setValue(100.0)
        self.curr_combo = QComboBox()
        self.curr_combo.addItems(["USD", "CHF", "GBP", "DKK", "EUR"])
        self.conv_label = QLabel("92.00 EUR")
        self.amount_spin.valueChanged.connect(self._update_conv)
        self.curr_combo.currentTextChanged.connect(self._update_conv)
        fc.addRow("Betrag:", self.amount_spin)
        fc.addRow("Währung:", self.curr_combo)
        fc.addRow("In EUR:", self.conv_label)

        self.fx_table = QTableWidget(0, 2)
        self.fx_table.setHorizontalHeaderLabels(["Währung", "Kurs -> EUR"])
        self.fx_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.fx_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        fc.addRow(self.fx_table)
        tabs.addTab(w_curr, "Währungen")

        w_cty = QWidget()
        lc = QVBoxLayout(w_cty)
        self.country_table = QTableWidget(0, 3)
        self.country_table.setHorizontalHeaderLabels(["Land", "Quellen %", "Wert EUR"])
        self.country_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.country_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        lc.addWidget(self.country_table)
        tabs.addTab(w_cty, "Länder")

        self.refresh()

    def _update_conv(self):
        val_eur = to_eur(self.amount_spin.value(), self.curr_combo.currentText())
        self.conv_label.setText(f"<b>{val_eur:,.2f} EUR</b>")

    def refresh(self):
        self._update_conv()
        self.fx_table.setRowCount(0)
        for cur, rate in FX_TO_EUR.items():
            r = self.fx_table.rowCount()
            self.fx_table.insertRow(r)
            self.fx_table.setItem(r, 0, QTableWidgetItem(cur))
            self.fx_table.setItem(r, 1, QTableWidgetItem(f"{rate:.4f}"))

        by_country: dict[str, float] = {}
        for a in self.db.get_assets(only_portfolio=True):
            c = a["country"]
            by_country[c] = by_country.get(c, 0.0) + to_eur(
                float(a["shares"]) * float(a["price"]), a["currency"]
            )

        self.country_table.setRowCount(0)
        for cty, eur_val in sorted(by_country.items(), key=lambda x: -x[1]):
            r = self.country_table.rowCount()
            self.country_table.insertRow(r)
            wh = WITHHOLDING_TAX_BY_COUNTRY.get(cty, 15.0)
            self.country_table.setItem(r, 0, QTableWidgetItem(cty))
            self.country_table.setItem(r, 1, QTableWidgetItem(f"{wh:.0f}%"))
            self.country_table.setItem(r, 2, QTableWidgetItem(f"{eur_val:,.2f}"))
