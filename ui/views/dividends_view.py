from datetime import date
from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPalette, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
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


def _safe_get(row, key, default=None):
    if row is None:
        return default
    if isinstance(row, dict):
        return row.get(key, default)
    if hasattr(row, "keys") and key in row.keys():
        return row[key]
    return default


def _normalize_label(text: str) -> str:
    s = str(text or "").strip().lower()
    for token in (" depot", " broker", " interne box"):
        s = s.replace(token, "")
    return " ".join(s.split())


def _resolve_depot_pair(row) -> tuple[str, str]:
    broker = str(_safe_get(row, "broker", "") or "").strip() or "Unbekannt"
    raw_depot = str(_safe_get(row, "depot_name", "") or "").strip()
    if raw_depot:
        return raw_depot, broker
    if "donovia" in broker.lower() or "intern" in broker.lower():
        return "Interne Box", broker
    return f"{broker} Depot", broker


def _has_dividend_capability(asset: dict) -> bool:
    yld = float(_safe_get(asset, "yield_pct", 0.0) or 0.0)
    freq = str(_safe_get(asset, "frequency", "") or "").strip()
    pay_months = str(_safe_get(asset, "pay_months", "") or "").strip()
    return yld > 0.0 or bool(freq) or bool(pay_months)


class DividendMonthlyChart(QWidget):
    """Flackerfreie QPainter-Grafik: Monatliche Dividenden (Erhalten vs. Geplant)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(185)
        self.received_by_month = [0.0] * 12
        self.planned_by_month = [0.0] * 12

    def _fg_color(self) -> QColor:
        pal = self.palette()
        bg = pal.color(QPalette.ColorRole.Window)
        fg = pal.color(QPalette.ColorRole.WindowText)
        if bg.lightness() < 128 and fg.lightness() < 128:
            return QColor("#EAEAEA")
        return fg

    def _muted_fg_color(self) -> QColor:
        fg = self._fg_color()
        c = QColor(fg)
        c.setAlpha(210)
        return c

    def set_data(self, received: list[float], planned: list[float]):
        self.received_by_month = [float(x or 0.0) for x in (received + [0.0] * 12)[:12]]
        self.planned_by_month = [float(x or 0.0) for x in (planned + [0.0] * 12)[:12]]
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = float(self.width()), float(self.height())
        if w < 120 or h < 90:
            painter.end()
            return

        fg = self._fg_color()
        muted = self._muted_fg_color()
        green_col = QColor("#2e7d32")
        blue_col = QColor("#42a5f5")

        months = ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"]
        totals = [self.received_by_month[i] + self.planned_by_month[i] for i in range(12)]
        max_val = max(totals + [10.0]) * 1.18

        left_pad, right_pad, top_pad, bottom_pad = 44.0, 14.0, 28.0, 26.0
        plot_w = max(40.0, w - left_pad - right_pad)
        plot_h = max(30.0, h - top_pad - bottom_pad)
        base_y = top_pad + plot_h

        font_title = QFont(self.font())
        font_title.setBold(True)
        font_title.setPointSize(9)
        painter.setFont(font_title)
        painter.setPen(fg)
        painter.drawText(
            QRectF(left_pad, 4.0, plot_w * 0.45, 18.0),
            Qt.AlignmentFlag.AlignLeft,
            "Monatsverlauf (Netto EUR)",
        )

        font_small = QFont(self.font())
        font_small.setPointSize(8)
        painter.setFont(font_small)

        leg_box_w = 148.0
        leg_x = max(left_pad + plot_w * 0.48, left_pad + plot_w - leg_box_w)
        painter.setPen(QPen(QColor("#88888866"), 1.0))
        painter.setBrush(QColor("#00000033"))
        painter.drawRoundedRect(QRectF(leg_x - 4.0, 3.0, leg_box_w, 19.0), 4.0, 4.0)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(green_col)
        painter.drawRect(QRectF(leg_x + 2.0, 8.0, 10.0, 10.0))
        painter.setPen(fg)
        painter.drawText(
            QRectF(leg_x + 15.0, 4.0, 56.0, 18.0),
            Qt.AlignmentFlag.AlignLeft,
            "Erhalten",
        )

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(blue_col)
        painter.drawRect(QRectF(leg_x + 74.0, 8.0, 10.0, 10.0))
        painter.setPen(fg)
        painter.drawText(
            QRectF(leg_x + 87.0, 4.0, 56.0, 18.0),
            Qt.AlignmentFlag.AlignLeft,
            "Geplant",
        )

        painter.setPen(QPen(QColor("#88888866"), 1.0))
        painter.drawLine(int(left_pad), int(base_y), int(left_pad + plot_w), int(base_y))
        painter.drawLine(int(left_pad), int(top_pad), int(left_pad + plot_w), int(top_pad))

        painter.setPen(muted)
        painter.drawText(
            QRectF(2.0, top_pad - 7.0, left_pad - 6.0, 14.0),
            Qt.AlignmentFlag.AlignRight,
            f"{max_val:.0f}€",
        )
        painter.drawText(
            QRectF(2.0, base_y - 7.0, left_pad - 6.0, 14.0),
            Qt.AlignmentFlag.AlignRight,
            "0€",
        )

        step = plot_w / 12.0
        bar_w = max(8.0, min(28.0, step * 0.55))

        for i in range(12):
            cx = left_pad + i * step + step * 0.5
            bx = cx - bar_w * 0.5

            rec_v = self.received_by_month[i]
            pln_v = self.planned_by_month[i]

            rec_h = (rec_v / max_val) * plot_h if rec_v > 0 else 0.0
            pln_h = (pln_v / max_val) * plot_h if pln_v > 0 else 0.0

            painter.setPen(Qt.PenStyle.NoPen)
            if rec_h > 0:
                painter.setBrush(green_col)
                painter.drawRect(QRectF(bx, base_y - rec_h, bar_w, rec_h))
            if pln_h > 0:
                painter.setBrush(blue_col)
                painter.drawRect(QRectF(bx, base_y - rec_h - pln_h, bar_w, pln_h))

            sum_v = rec_v + pln_v
            if sum_v > 0:
                painter.setPen(fg)
                top_y = base_y - rec_h - pln_h - 14.0
                painter.drawText(
                    QRectF(cx - step * 0.5, max(top_pad - 12.0, top_y), step, 13.0),
                    Qt.AlignmentFlag.AlignCenter,
                    f"{sum_v:.0f}€",
                )

            painter.setPen(muted)
            painter.drawText(
                QRectF(cx - step * 0.5, base_y + 4.0, step, 18.0),
                Qt.AlignmentFlag.AlignCenter,
                months[i],
            )


class DividendBreakdownChart(QWidget):
    """Flackerfreie QPainter-Grafik: Top-Werte nach Aktie/ETF oder Depot."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(185)
        self.items: list[tuple[str, float]] = []
        self.title = "Auswertung nach Wertpapier (Netto EUR)"

    def _fg_color(self) -> QColor:
        pal = self.palette()
        bg = pal.color(QPalette.ColorRole.Window)
        fg = pal.color(QPalette.ColorRole.WindowText)
        if bg.lightness() < 128 and fg.lightness() < 128:
            return QColor("#EAEAEA")
        return fg

    def set_items(self, title: str, items: list[tuple[str, float]]):
        self.title = title
        self.items = sorted(
            [(str(k), float(v or 0.0)) for k, v in items if float(v or 0.0) > 0],
            key=lambda x: x[1],
            reverse=True,
        )[:6]
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = float(self.width()), float(self.height())
        if w < 120 or h < 90:
            painter.end()
            return

        fg = self._fg_color()

        font_title = QFont(self.font())
        font_title.setBold(True)
        font_title.setPointSize(9)
        painter.setFont(font_title)
        painter.setPen(fg)
        painter.drawText(QRectF(8.0, 4.0, w - 16.0, 18.0), Qt.AlignmentFlag.AlignLeft, self.title)

        if not self.items:
            font_empty = QFont(self.font())
            font_empty.setItalic(True)
            painter.setFont(font_empty)
            painter.setPen(fg)
            painter.drawText(
                QRectF(8.0, 32.0, w - 16.0, h - 40.0),
                Qt.AlignmentFlag.AlignCenter,
                "Keine gebuchten Ausschüttungsdaten für den aktuellen Filter.",
            )
            painter.end()
            return

        max_val = max(val for _, val in self.items) * 1.15
        total_val = sum(val for _, val in self.items) or 1.0
        palette = ["#2e7d32", "#42a5f5", "#ef6c00", "#ab47bc", "#26c6da", "#8d6e63"]

        top_y = 28.0
        avail_h = max(40.0, h - top_y - 10.0)
        row_h = avail_h / len(self.items)
        bar_h = max(10.0, min(20.0, row_h * 0.56))

        label_w = min(130.0, w * 0.34)
        val_w = 88.0
        bar_area_w = max(30.0, w - label_w - val_w - 22.0)

        font_row = QFont(self.font())
        font_row.setPointSize(8)
        painter.setFont(font_row)

        for idx, (label, val) in enumerate(self.items):
            ry = top_y + idx * row_h
            by = ry + (row_h - bar_h) * 0.5
            bw = (val / max_val) * bar_area_w
            pct = (val / total_val) * 100.0

            painter.setPen(fg)
            painter.drawText(
                QRectF(8.0, ry, label_w - 6.0, row_h),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                label,
            )

            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(palette[idx % len(palette)]))
            painter.drawRect(QRectF(label_w, by, bw, bar_h))

            painter.setPen(fg)
            painter.drawText(
                QRectF(label_w + bar_area_w + 6.0, ry, val_w, row_h),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                f"{val:,.2f}€ ({pct:.0f}%)",
            )


class DividendsView(QWidget):
    data_changed = Signal()

    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self._div_cache: list[dict] = []
        self._build_ui()
        self.refresh()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        top_bar = QHBoxLayout()
        self.summary_label = QLabel()
        self.summary_label.setTextFormat(Qt.TextFormat.RichText)

        self.status_filter = QComboBox()
        self.status_filter.addItems(
            ["Alle Status", "Erhalten", "Geplant", "Dividende erkannt", "Keine Dividende"]
        )
        self.status_filter.currentTextChanged.connect(self.refresh)

        self.year_filter = QComboBox()
        self.year_filter.addItem("Alle Jahre")
        self.year_filter.currentTextChanged.connect(self.refresh)

        self.depot_filter = QComboBox()
        self.depot_filter.currentTextChanged.connect(self.refresh)

        top_bar.addWidget(self.summary_label, stretch=1)
        top_bar.addWidget(QLabel("Status:"))
        top_bar.addWidget(self.status_filter)
        top_bar.addWidget(QLabel("Jahr:"))
        top_bar.addWidget(self.year_filter)
        top_bar.addWidget(QLabel("Depot / Broker:"))
        top_bar.addWidget(self.depot_filter)
        layout.addLayout(top_bar)

        analytics_box = QGroupBox("Dividenden-Auswertung, Grafiken & nächste Termine")
        analytics_lay = QHBoxLayout(analytics_box)
        analytics_lay.setContentsMargins(8, 6, 8, 6)
        analytics_lay.setSpacing(8)

        self.monthly_chart = DividendMonthlyChart()
        self.breakdown_chart = DividendBreakdownChart()

        self.detail_frame = QFrame()
        self.detail_frame.setFrameShape(QFrame.Shape.StyledPanel)
        self.detail_frame.setMinimumWidth(290)
        self.detail_frame.setMaximumWidth(390)
        detail_lay = QVBoxLayout(self.detail_frame)
        detail_lay.setContentsMargins(8, 6, 8, 6)
        self.detail_label = QLabel()
        self.detail_label.setTextFormat(Qt.TextFormat.RichText)
        self.detail_label.setWordWrap(True)
        detail_lay.addWidget(self.detail_label)

        analytics_lay.addWidget(self.monthly_chart, stretch=2)
        analytics_lay.addWidget(self.breakdown_chart, stretch=2)
        analytics_lay.addWidget(self.detail_frame, stretch=1)
        layout.addWidget(analytics_box)

        action_bar = QHBoxLayout()
        self.quick_book_btn = QPushButton("Auswahl ins Formular / Buchen")
        self.quick_book_btn.setMinimumHeight(30)
        self.quick_book_btn.clicked.connect(self._load_selected_into_form)
        action_bar.addWidget(self.quick_book_btn)

        self.legend_label = QLabel(
            "<b>Farben:</b> "
            "<span style='background-color:#e8f5e9; color:#1b5e20; padding:2px 6px; border-radius:3px;'>■ Grün = Erhalten (gebucht)</span>  "
            "<span style='background-color:#e3f2fd; color:#0d47a1; padding:2px 6px; border-radius:3px;'>■ Blau = Geplant</span>  "
            "<span style='background-color:#fff8e1; color:#795548; padding:2px 6px; border-radius:3px;'>■ Gold = Dividende erkannt (offen)</span>  "
            "<span style='background-color:#f3f4f6; color:#374151; padding:2px 6px; border-radius:3px;'>■ Grau = Keine Dividende</span>"
        )
        self.legend_label.setTextFormat(Qt.TextFormat.RichText)
        action_bar.addWidget(self.legend_label)
        action_bar.addStretch()
        layout.addLayout(action_bar)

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
        self.table.currentCellChanged.connect(lambda *_: self._update_detail_card())
        self.table.cellClicked.connect(self._on_table_cell_clicked)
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
        self.curr_in.addItems(["EUR", "USD", "CHF", "GBP", "DKK"])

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
        self.broker_in.setEditable(True)
        for b in self.db.get_brokers():
            self.broker_in.addItem(b["name"])
        for extra in ("Interne Box", "Donovia Broker"):
            if self.broker_in.findText(extra) < 0:
                self.broker_in.addItem(extra)

        self.depot_in = QComboBox()
        self.depot_in.setEditable(True)

        load_btn = QPushButton("Auswahl ins Formular")
        load_btn.clicked.connect(self._load_selected_into_form)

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
            load_btn,
            add_btn,
        ):
            r2.addWidget(w)
        form.addRow("Beträge & Depot:", r2)
        layout.addWidget(add_box)

    def _row_background(self, item: dict) -> QColor | None:
        if item.get("_is_non_dividend"):
            return QColor("#f3f4f6")
        if item.get("_is_unbooked_detected"):
            return QColor("#fff8e1")
        status = str(item.get("status") or "").strip()
        if status == "Erhalten":
            return QColor("#e8f5e9")
        if status == "Geplant":
            return QColor("#e3f2fd")
        return None

    def _set_table_row(self, idx: int, vals: list, bg: QColor | None):
        fg = QColor("#111827") if bg is not None else None
        for c, v in enumerate(vals):
            cell = QTableWidgetItem(str(v))
            if bg is not None:
                cell.setBackground(bg)
            if fg is not None:
                cell.setForeground(fg)
            self.table.setItem(idx, c, cell)

    def _set_combo_text(self, combo: QComboBox, text: str):
        val = str(text or "").strip()
        if not val:
            return
        idx = combo.findText(val)
        if idx >= 0:
            combo.setCurrentIndex(idx)
        elif combo.isEditable():
            combo.setEditText(val)

    def _on_table_cell_clicked(self, row: int, _col: int):
        if 0 <= row < len(self._div_cache):
            self._load_row_into_form(self._div_cache[row])

    def _load_selected_into_form(self):
        row = self.table.currentRow()
        if 0 <= row < len(self._div_cache):
            self._load_row_into_form(self._div_cache[row])

    def _load_row_into_form(self, item: dict):
        self.ticker_in.setText(str(item.get("ticker") or "").upper())
        self.name_in.setText(str(item.get("asset_name") or ""))
        if not item.get("_is_non_dividend"):
            self._set_combo_text(self.freq_in, item.get("frequency") or "Quartalsweise")

        pay_dt = str(item.get("pay_date") or "").strip()
        if len(pay_dt) == 10:
            self.pay_in.setText(pay_dt)
        ex_dt = str(item.get("ex_date") or "").strip()
        if len(ex_dt) == 10:
            self.ex_in.setText(ex_dt)

        is_detected = bool(item.get("_is_unbooked_detected"))
        is_non_div = bool(item.get("_is_non_dividend"))
        if is_detected:
            self._set_combo_text(self.status_in, "Geplant")
        elif not is_non_div:
            self._set_combo_text(self.status_in, item.get("status") or "Erhalten")

        shares = float(item.get("shares") or 0.0)
        if shares > 0:
            self.shares_in.setValue(shares)

        curr = str(item.get("currency") or "EUR").upper()
        self._set_combo_text(self.curr_in, curr)

        fx_val = item.get("fx_to_eur")
        if fx_val is not None and float(fx_val or 0.0) > 0:
            self.fx_in.setValue(float(fx_val))
        else:
            self.fx_in.setValue(1.0 if curr == "EUR" else 0.92)

        if not is_detected and not is_non_div:
            gross_val = float(item.get("gross_amount") or 0.0)
            tax_val = float(item.get("tax_total") or 0.0)
            if gross_val > 0:
                self.gross_in.setValue(gross_val)
            self.tax_in.setValue(tax_val)

        depot_name = str(item.get("_resolved_depot") or item.get("depot_name") or "Interne Box")
        broker_name = str(item.get("_resolved_broker") or item.get("broker") or "Interne Box")
        self._set_combo_text(self.depot_in, depot_name)
        self._set_combo_text(self.broker_in, broker_name)

    def _reload_depots_ui(self, all_rows: list[dict], assets_rows: list[dict]):
        cur_filter = self.depot_filter.currentText()
        filter_opts = ["Alle Depots"]
        seen_filter = set(filter_opts)

        depot_names = ["Interne Box", "Donovia Depot", "Scalable Depot", "ING Depot"]
        seen_names = set(depot_names)

        if hasattr(self.db, "get_depots"):
            for d in self.db.get_depots():
                d_name = str(_safe_get(d, "name", "") or "").strip()
                b_name = str(_safe_get(d, "broker", "") or "").strip()
                if d_name and d_name not in seen_names:
                    seen_names.add(d_name)
                    depot_names.append(d_name)
                label = f"{d_name} ({b_name})" if b_name else d_name
                if label and label not in seen_filter:
                    seen_filter.add(label)
                    filter_opts.append(label)

        for r in list(assets_rows) + list(all_rows):
            d_name, b_name = _resolve_depot_pair(r)
            if d_name and d_name not in seen_names:
                seen_names.add(d_name)
                depot_names.append(d_name)
            label = f"{d_name} ({b_name})" if b_name else d_name
            if label and label not in seen_filter:
                seen_filter.add(label)
                filter_opts.append(label)

        self.depot_filter.blockSignals(True)
        self.depot_filter.clear()
        self.depot_filter.addItems(filter_opts)
        if cur_filter in filter_opts:
            self.depot_filter.setCurrentText(cur_filter)
        else:
            norm_cur = _normalize_label(cur_filter)
            for opt in filter_opts:
                if _normalize_label(opt) == norm_cur:
                    self.depot_filter.setCurrentText(opt)
                    break
        self.depot_filter.blockSignals(False)

        cur_depot = self.depot_in.currentText()
        self.depot_in.clear()
        self.depot_in.addItems(depot_names)
        if cur_depot in depot_names:
            self.depot_in.setCurrentText(cur_depot)

    def _reload_year_filter(self, all_rows: list[dict]):
        cur_year = self.year_filter.currentText()
        years = set()
        for r in all_rows:
            dt = str(_safe_get(r, "pay_date", "") or _safe_get(r, "ex_date", "") or "").strip()
            if len(dt) >= 4 and dt[:4].isdigit():
                years.add(dt[:4])
        opts = ["Alle Jahre"] + sorted(years, reverse=True)

        self.year_filter.blockSignals(True)
        self.year_filter.clear()
        self.year_filter.addItems(opts)
        if cur_year in opts:
            self.year_filter.setCurrentText(cur_year)
        self.year_filter.blockSignals(False)

    def _matches_depot_filter(self, row, selected_filter: str) -> bool:
        if not selected_filter or selected_filter == "Alle Depots":
            return True
        depot_name, broker = _resolve_depot_pair(row)
        pair = f"{depot_name} ({broker})"
        norm_sel = _normalize_label(selected_filter)
        return norm_sel in (
            _normalize_label(pair),
            _normalize_label(depot_name),
            _normalize_label(broker),
        )

    def _matches_year_filter(self, row, selected_year: str) -> bool:
        if not selected_year or selected_year == "Alle Jahre":
            return True
        dt = str(_safe_get(row, "pay_date", "") or _safe_get(row, "ex_date", "") or "").strip()
        return dt.startswith(selected_year)

    def _build_detected_dividend_rows(
        self, portfolio_assets: list[dict], selected_filter: str, booked_tickers: set[str]
    ) -> list[dict]:
        """Schritt 1: Erkennt dividendenfähige Portfolio-Aktien ohne Beträge (noch nicht gebucht)."""
        detected = []
        for a in portfolio_assets:
            if not self._matches_depot_filter(a, selected_filter):
                continue
            ticker = str(_safe_get(a, "ticker", "") or "").strip().upper()
            if not ticker or ticker in booked_tickers:
                continue
            if not _has_dividend_capability(a):
                continue

            depot_name, broker = _resolve_depot_pair(a)
            yld = float(_safe_get(a, "yield_pct", 0.0) or 0.0)
            freq = str(_safe_get(a, "frequency", "") or "Dividende erkannt").strip()
            next_pay = str(_safe_get(a, "next_pay_date", "") or "").strip() or "Offen"

            detected.append(
                {
                    "id": f"DET-{_safe_get(a, 'id', '')}",
                    "ticker": ticker,
                    "asset_name": str(_safe_get(a, "name", "") or ticker),
                    "frequency": freq,
                    "ex_date": "–",
                    "pay_date": next_pay,
                    "status": f"Dividende erkannt ({yld:.1f}%)" if yld > 0 else "Dividende erkannt",
                    "shares": float(_safe_get(a, "shares", 0.0) or 0.0),
                    "gross_amount": None,
                    "currency": str(_safe_get(a, "currency", "EUR") or "EUR"),
                    "tax_total": None,
                    "net_eur": None,
                    "broker": broker,
                    "depot_name": depot_name,
                    "_is_unbooked_detected": True,
                    "_is_non_dividend": False,
                }
            )
        return detected

    def _build_non_dividend_rows(
        self, portfolio_assets: list[dict], selected_filter: str, booked_tickers: set[str]
    ) -> list[dict]:
        """Schritt 3: Grenzt Portfolio-Positionen ohne bekannte Dividende (z. B. Thesaurierer/Wachstum) ab."""
        non_div = []
        for a in portfolio_assets:
            if not self._matches_depot_filter(a, selected_filter):
                continue
            ticker = str(_safe_get(a, "ticker", "") or "").strip().upper()
            if not ticker or ticker in booked_tickers:
                continue
            if _has_dividend_capability(a):
                continue

            depot_name, broker = _resolve_depot_pair(a)
            asset_type = str(_safe_get(a, "asset_type", "") or "").strip()
            freq_label = "Thesaurierend / Ohne Div." if "etf" in asset_type.lower() else "Ohne Dividende"

            non_div.append(
                {
                    "id": f"NODIV-{_safe_get(a, 'id', '')}",
                    "ticker": ticker,
                    "asset_name": str(_safe_get(a, "name", "") or ticker),
                    "frequency": freq_label,
                    "ex_date": "–",
                    "pay_date": "–",
                    "status": "Keine Dividende",
                    "shares": float(_safe_get(a, "shares", 0.0) or 0.0),
                    "gross_amount": None,
                    "currency": str(_safe_get(a, "currency", "EUR") or "EUR"),
                    "tax_total": None,
                    "net_eur": None,
                    "broker": broker,
                    "depot_name": depot_name,
                    "_is_unbooked_detected": False,
                    "_is_non_dividend": True,
                }
            )
        return non_div

    def refresh(self):
        all_divs = [dict(r) for r in self.db.get_dividends()]
        portfolio_assets = [dict(r) for r in self.db.get_assets(only_portfolio=True)]

        self._reload_year_filter(all_divs)
        self._reload_depots_ui(all_divs, portfolio_assets)

        selected_filter = self.depot_filter.currentText()
        selected_status = self.status_filter.currentText()
        selected_year = self.year_filter.currentText()

        booked_tickers = {
            str(_safe_get(d, "ticker", "") or "").strip().upper()
            for d in all_divs
            if str(_safe_get(d, "ticker", "") or "").strip()
        }

        detected_rows = self._build_detected_dividend_rows(
            portfolio_assets=portfolio_assets,
            selected_filter=selected_filter,
            booked_tickers=booked_tickers,
        )
        non_dividend_rows = self._build_non_dividend_rows(
            portfolio_assets=portfolio_assets,
            selected_filter=selected_filter,
            booked_tickers=booked_tickers,
        )

        forecast_eur = 0.0
        for a in portfolio_assets:
            if self._matches_depot_filter(a, selected_filter):
                ann_native = calc_asset_projected_annual_gross(a)
                forecast_eur += to_eur(ann_native, _safe_get(a, "currency", "EUR") or "EUR")

        self.table.setRowCount(0)
        self._div_cache = []

        received_net = 0.0
        planned_net = 0.0
        gross_eur_sum = 0.0
        tax_eur_sum = 0.0
        detected_count = 0
        non_dividend_count = 0

        rec_by_month = [0.0] * 12
        pln_by_month = [0.0] * 12
        by_ticker: dict[str, float] = {}
        by_depot: dict[str, float] = {}

        for d in all_divs:
            if not self._matches_depot_filter(d, selected_filter):
                continue
            if not self._matches_year_filter(d, selected_year):
                continue

            status = str(_safe_get(d, "status", "Erhalten") or "Erhalten")
            if selected_status != "Alle Status" and status != selected_status:
                continue

            depot_name, broker = _resolve_depot_pair(d)
            net_val = float(_safe_get(d, "net_eur", 0.0) or 0.0)
            gross_native = float(_safe_get(d, "gross_amount", 0.0) or 0.0)
            fx = float(_safe_get(d, "fx_to_eur", 1.0) or 1.0)
            tax_val = float(_safe_get(d, "tax_total", 0.0) or 0.0)
            gross_eur = gross_native * fx

            gross_eur_sum += gross_eur
            tax_eur_sum += tax_val

            if status == "Erhalten":
                received_net += net_val
            else:
                planned_net += net_val

            pay_dt = str(_safe_get(d, "pay_date", "") or "")
            if len(pay_dt) >= 7 and pay_dt[5:7].isdigit():
                m_idx = int(pay_dt[5:7]) - 1
                if 0 <= m_idx < 12:
                    if status == "Erhalten":
                        rec_by_month[m_idx] += net_val
                    else:
                        pln_by_month[m_idx] += net_val

            tkr = str(_safe_get(d, "ticker", "") or "").upper()
            if tkr:
                by_ticker[tkr] = by_ticker.get(tkr, 0.0) + net_val
            by_depot[depot_name] = by_depot.get(depot_name, 0.0) + net_val

            enriched = dict(d)
            enriched["_resolved_depot"] = depot_name
            enriched["_resolved_broker"] = broker
            enriched["_gross_eur"] = gross_eur
            enriched["_is_unbooked_detected"] = False
            enriched["_is_non_dividend"] = False
            self._div_cache.append(enriched)

            idx = self.table.rowCount()
            self.table.insertRow(idx)
            vals = [
                _safe_get(d, "id", ""),
                tkr,
                _safe_get(d, "asset_name", ""),
                _safe_get(d, "frequency", ""),
                _safe_get(d, "ex_date", ""),
                pay_dt,
                status,
                f"{float(_safe_get(d, 'shares', 0.0) or 0.0):.2f}",
                f"{gross_native:.2f}",
                _safe_get(d, "currency", "EUR"),
                f"{tax_val:.2f}",
                f"{net_val:.2f}",
                broker,
                depot_name,
            ]
            self._set_table_row(idx, vals, self._row_background(enriched))

        for det in detected_rows:
            if selected_status not in ("Alle Status", "Dividende erkannt"):
                continue
            if not self._matches_year_filter(det, selected_year):
                continue

            detected_count += 1
            enriched = dict(det)
            enriched["_resolved_depot"] = det["depot_name"]
            enriched["_resolved_broker"] = det["broker"]
            enriched["_gross_eur"] = None
            self._div_cache.append(enriched)

            idx = self.table.rowCount()
            self.table.insertRow(idx)
            vals = [
                det["id"],
                det["ticker"],
                det["asset_name"],
                det["frequency"],
                det["ex_date"],
                det["pay_date"],
                det["status"],
                f"{float(det['shares'] or 0.0):.2f}",
                "–",
                det["currency"],
                "–",
                "–",
                det["broker"],
                det["depot_name"],
            ]
            self._set_table_row(idx, vals, self._row_background(enriched))

        for nd in non_dividend_rows:
            if selected_status not in ("Alle Status", "Keine Dividende"):
                continue

            non_dividend_count += 1
            enriched = dict(nd)
            enriched["_resolved_depot"] = nd["depot_name"]
            enriched["_resolved_broker"] = nd["broker"]
            enriched["_gross_eur"] = None
            self._div_cache.append(enriched)

            idx = self.table.rowCount()
            self.table.insertRow(idx)
            vals = [
                nd["id"],
                nd["ticker"],
                nd["asset_name"],
                nd["frequency"],
                nd["ex_date"],
                nd["pay_date"],
                nd["status"],
                f"{float(nd['shares'] or 0.0):.2f}",
                "–",
                nd["currency"],
                "–",
                "–",
                nd["broker"],
                nd["depot_name"],
            ]
            self._set_table_row(idx, vals, self._row_background(enriched))

        total_booked = received_net + planned_net
        tax_rate_pct = (tax_eur_sum / gross_eur_sum * 100.0) if gross_eur_sum > 0 else 0.0

        self.summary_label.setText(
            f"<b>Erkannt:</b> {detected_count}   |   "
            f"<b>Ohne Dividende:</b> {non_dividend_count}   |   "
            f"<b>Erhalten (Netto):</b> {received_net:,.2f} EUR   |   "
            f"<b>Geplant (Netto):</b> {planned_net:,.2f} EUR   |   "
            f"<b>Brutto:</b> {gross_eur_sum:,.2f} EUR · <b>Steuern:</b> {tax_eur_sum:,.2f} EUR ({tax_rate_pct:.1f}%)   |   "
            f"<b>Gebucht gesamt:</b> {total_booked:,.2f} EUR"
        )

        self.monthly_chart.set_data(rec_by_month, pln_by_month)
        if selected_filter == "Alle Depots" and len(by_depot) > 1:
            self.breakdown_chart.set_items(
                "Auswertung nach Depot / Box (Netto EUR)",
                list(by_depot.items()),
            )
        else:
            self.breakdown_chart.set_items(
                "Auswertung nach Wertpapier (Netto EUR)",
                list(by_ticker.items()),
            )

        if self.table.rowCount() > 0 and self.table.currentRow() < 0:
            self.table.selectRow(0)
        self._update_detail_card(
            forecast_eur, total_booked, tax_rate_pct, detected_count, non_dividend_count
        )

    def _update_detail_card(
        self,
        forecast_eur: float | None = None,
        total_booked: float | None = None,
        tax_rate_pct: float | None = None,
        detected_count: int | None = None,
        non_dividend_count: int | None = None,
    ):
        today_str = date.today().isoformat()
        upcoming = []
        for item in self._div_cache:
            if item.get("_is_non_dividend"):
                continue
            dt = str(item.get("pay_date") or item.get("ex_date") or "")
            if len(dt) == 10 and dt >= today_str:
                upcoming.append((dt, item))
        upcoming.sort(key=lambda x: x[0])

        if upcoming:
            next_dt, next_item = upcoming[0]
            if next_item.get("_is_unbooked_detected"):
                betrag_txt = "ohne Betrag (noch nicht gebucht)"
            else:
                betrag_txt = f"{float(next_item.get('net_eur') or 0.0):.2f} EUR"
            next_html = (
                f"<b>{next_item.get('ticker')}</b> am <b>{next_dt}</b> "
                f"({betrag_txt}, {next_item.get('status')}, {next_item.get('_resolved_depot')})"
            )
        else:
            next_html = "<i>Keine anstehenden Termine ab heute im aktuellen Filter.</i>"

        row_idx = self.table.currentRow()
        if 0 <= row_idx < len(self._div_cache):
            cur = self._div_cache[row_idx]
            if cur.get("_is_non_dividend"):
                sel_html = (
                    f"<div><b>Auswahl:</b> {cur.get('ticker')} — {cur.get('asset_name')}</div>"
                    f"<div><b>Depot / Broker:</b> {cur.get('_resolved_depot')} ({cur.get('_resolved_broker')})</div>"
                    f"<div><b>Status:</b> {cur.get('status')} · <b>Einordnung:</b> {cur.get('frequency')}</div>"
                    f"<div><b>Hinweis:</b> <i>Keine Ausschüttung / Rendite hinterlegt (keine Beträge).</i></div>"
                )
            elif cur.get("_is_unbooked_detected"):
                sel_html = (
                    f"<div><b>Auswahl:</b> {cur.get('ticker')} — {cur.get('asset_name')}</div>"
                    f"<div><b>Depot / Broker:</b> {cur.get('_resolved_depot')} ({cur.get('_resolved_broker')})</div>"
                    f"<div><b>Status:</b> {cur.get('status')} · <b>Rhythmus:</b> {cur.get('frequency')}</div>"
                    f"<div><b>Beträge:</b> <i>Noch keine Buchung erfasst (keine Beträge angezeigt).</i></div>"
                )
            else:
                gross_eur = float(cur.get("_gross_eur") or 0.0)
                tax_eur = float(cur.get("tax_total") or 0.0)
                net_eur = float(cur.get("net_eur") or 0.0)
                rate = (tax_eur / gross_eur * 100.0) if gross_eur > 0 else 0.0
                sel_html = (
                    f"<div><b>Auswahl:</b> {cur.get('ticker')} — {cur.get('asset_name')}</div>"
                    f"<div><b>Depot / Broker:</b> {cur.get('_resolved_depot')} ({cur.get('_resolved_broker')})</div>"
                    f"<div><b>Ex-Tag:</b> {cur.get('ex_date')} · <b>Zahltag:</b> {cur.get('pay_date')} · <b>{cur.get('status')}</b></div>"
                    f"<div><b>Beträge:</b> Brutto {gross_eur:.2f} EUR · Steuer {tax_eur:.2f} EUR ({rate:.1f}%) · <b>Netto {net_eur:.2f} EUR</b></div>"
                )
        else:
            sel_html = "<i>Wähle eine Zeile für Einzelheiten zur Buchung oder Erkennung.</i>"

        extra_html = ""
        if forecast_eur is not None and total_booked is not None and tax_rate_pct is not None:
            det_txt = f" · Erkannt: {detected_count}" if detected_count is not None else ""
            nd_txt = f" · Ohne Dividende: {non_dividend_count}" if non_dividend_count is not None else ""
            extra_html = (
                f"<div style='margin-top:4px;'><b>Jahresprognose (Portfolio):</b> {forecast_eur:,.2f} EUR/J "
                f"({forecast_eur / 12.0:,.2f} EUR/M){det_txt}{nd_txt}</div>"
            )

        self.detail_label.setText(
            f"<div style='margin-bottom:6px;'><b>Nächster Termin:</b><br>{next_html}</div>"
            f"<div style='border-top:1px solid #88888833; padding-top:6px;'>{sel_html}</div>"
            f"{extra_html}"
        )

    def _selected_id_and_row(self):
        row = self.table.currentRow()
        if row < 0:
            return None, -1
        item = self.table.item(row, 0)
        if not item:
            return None, -1
        raw_id = item.text().strip()
        if not raw_id.isdigit():
            return None, row
        return int(raw_id), row

    def _add_dividend(self):
        t = self.ticker_in.text().strip().upper()
        if not t:
            QMessageBox.warning(self, "Fehlende Angabe", "Bitte einen Ticker eingeben.")
            return
        name = self.name_in.text().strip() or t
        fx = 1.0 if self.curr_in.currentText() == "EUR" else float(self.fx_in.value())
        gross_eur = float(self.gross_in.value()) * fx
        net_eur = max(0.0, gross_eur - float(self.tax_in.value()))

        chosen_broker = self.broker_in.currentText().strip() or "Interne Box"
        chosen_depot = self.depot_in.currentText().strip() or "Interne Box"
        if hasattr(self.db, "ensure_depot_and_broker"):
            chosen_depot, chosen_broker = self.db.ensure_depot_and_broker(
                chosen_depot, chosen_broker, depot_type="Interne Box"
            )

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
                "broker": chosen_broker,
                "depot_name": chosen_depot,
            }
        )
        self.ticker_in.clear()
        self.name_in.clear()
        self.refresh()
        self.data_changed.emit()

    def _move_row(self, delta: int):
        cur_id, cur_row = self._selected_id_and_row()
        target_row = cur_row + delta
        if cur_id is None or target_row < 0 or target_row >= self.table.rowCount():
            return
        target_id_txt = self.table.item(target_row, 0).text().strip()
        if not target_id_txt.isdigit():
            return
        self.db.swap_order("dividends", cur_id, int(target_id_txt))
        self.refresh()
        self.table.selectRow(target_row)

    def _delete_selected(self):
        div_id, _ = self._selected_id_and_row()
        if div_id is None:
            return
        self.db.delete_dividend(div_id)
        self.refresh()
        self.data_changed.emit()
