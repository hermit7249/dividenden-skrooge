from PySide6.QtCore import QDate, Qt
from PySide6.QtGui import QColor, QTextCharFormat
from PySide6.QtWidgets import (
    QCalendarWidget,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QSplitter,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from ui.widgets.table_manager import create_managed_table


class CalendarView(QWidget):
    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self._build_ui()
        self.refresh()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        layout.addWidget(splitter, stretch=1)

        cal_box = QGroupBox("Kalender (Zahltag-Markierungen)")
        cl = QVBoxLayout(cal_box)
        self.calendar = QCalendarWidget(self)
        self.calendar.setGridVisible(True)
        self.calendar.selectionChanged.connect(self._show_selected_day)
        cl.addWidget(self.calendar)

        self.day_info = QLabel("Klicke auf einen markierten Tag, um die Dividenden zu sehen.")
        self.day_info.setWordWrap(True)
        cl.addWidget(self.day_info)
        splitter.addWidget(cal_box)

        mat_box = QGroupBox(
            "Ausschüttungs-Matrix (Monatlich / Quartalsweise / Halbjährlich / Jährlich)"
        )
        ml = QVBoxLayout(mat_box)
        self.matrix_table = create_managed_table(
            ["Ticker", "Name", "Rhythmus"] + [f"{m:02d}" for m in range(1, 13)]
        )
        ml.addWidget(self.matrix_table)
        splitter.addWidget(mat_box)
        splitter.setSizes([420, 860])

    def refresh(self):
        self.calendar.setDateTextFormat(QDate(), QTextCharFormat())
        pay_dates_map: dict[str, list[str]] = {}

        for d in self.db.get_dividends():
            pdate = str(d["pay_date"])
            parts = pdate.split("-")
            if len(parts) == 3 and all(p.isdigit() for p in parts):
                qdate = QDate(int(parts[0]), int(parts[1]), int(parts[2]))
                fmt = QTextCharFormat()
                if d["status"] == "Erhalten":
                    fmt.setBackground(QColor("#2e7d32"))
                    fmt.setForeground(QColor("#ffffff"))
                else:
                    fmt.setBackground(QColor("#1565c0"))
                    fmt.setForeground(QColor("#ffffff"))
                self.calendar.setDateTextFormat(qdate, fmt)
                pay_dates_map.setdefault(pdate, []).append(
                    f"{d['ticker']} ({float(d['net_eur']):.2f} EUR, {d['status']})"
                )

        self._pay_dates_map = pay_dates_map
        self._show_selected_day()

        self.matrix_table.setRowCount(0)
        for a in self.db.get_assets(only_portfolio=True):
            idx = self.matrix_table.rowCount()
            self.matrix_table.insertRow(idx)
            active = {m.strip() for m in str(a["pay_months"]).split(",") if m.strip()}
            vals = [a["ticker"], a["name"], a["frequency"]] + [
                "● Zahltag" if f"{m:02d}" in active else "–" for m in range(1, 13)
            ]
            for c, v in enumerate(vals):
                item = QTableWidgetItem(v)
                if v == "● Zahltag":
                    item.setForeground(QColor("#2e7d32"))
                self.matrix_table.setItem(idx, c, item)

    def _show_selected_day(self):
        iso = self.calendar.selectedDate().toString("yyyy-MM-dd")
        entries = getattr(self, "_pay_dates_map", {}).get(iso, [])
        if entries:
            self.day_info.setText(f"<b>{iso}:</b> " + "  |  ".join(entries))
        else:
            self.day_info.setText(f"<b>{iso}:</b> Keine Dividendenbuchung an diesem Datum.")
