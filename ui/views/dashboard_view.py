from datetime import date, datetime
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QSlider,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from core.finance import analyze_portfolio_vs_broker, calc_asset_projected_annual_gross, to_eur
from ui.widgets.table_manager import create_managed_table

MONTH_NAMES = {
    "01": "Jan",
    "02": "Feb",
    "03": "Mär",
    "04": "Apr",
    "05": "Mai",
    "06": "Jun",
    "07": "Jul",
    "08": "Aug",
    "09": "Sep",
    "10": "Okt",
    "11": "Nov",
    "12": "Dez",
}


def _safe_get(row, key, default=None):
    if row is None:
        return default
    if isinstance(row, dict):
        return row.get(key, default)
    if hasattr(row, "keys") and key in row.keys():
        return row[key]
    return default


def _normalize_depot_key(depot_name: str, broker: str) -> str:
    d = str(depot_name or "").strip()
    b = str(broker or "").strip()
    if d:
        base = d.lower()
    elif "donovia" in b.lower() or "intern" in b.lower():
        base = "interne box"
    elif b:
        base = f"{b.lower()} depot"
    else:
        base = "interne box"
    for tok in (" depot", " broker"):
        base = base.replace(tok, "")
    return " ".join(base.split())


def _resolve_depot_display(depot_name: str, broker: str) -> tuple[str, str]:
    b = str(broker or "").strip() or "Interne Box"
    d = str(depot_name or "").strip()
    if not d:
        d = "Interne Box" if "donovia" in b.lower() or "intern" in b.lower() else f"{b} Depot"
    return d, b


def _extract_ym(date_str: str) -> tuple[str, str]:
    s = str(date_str or "").strip()
    if len(s) >= 7 and s[4] in ("-", "/", "."):
        return s[:4], s[5:7]
    for fmt in ("%d.%m.%Y", "%Y-%m-%d", "%Y/%m/%d"):
        try:
            dt = datetime.strptime(s[:10], fmt)
            return f"{dt.year:04d}", f"{dt.month:02d}"
        except ValueError:
            continue
    return "", ""


def _asset_buy_price(asset) -> float:
    for col in ("avg_buy_price", "buy_price", "avg_price", "purchase_price", "cost_price"):
        val = _safe_get(asset, col, None)
        if val is not None and float(val or 0.0) > 0:
            return float(val)
    return 0.0


class MonthlyDividendChart(QWidget):
    """Leichtgewichtiges Balkendiagramm für Dividenden pro Monat (ohne Scrollbar-Artefakte)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.values: list[float] = [0.0] * 12
        self.forecast_monthly: float = 0.0
        self.title: str = "Dividenden pro Monat (EUR)"
        self.setMinimumHeight(220)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

    def set_data(self, values: list[float], forecast_monthly: float, title: str):
        self.values = (values + [0.0] * 12)[:12]
        self.forecast_monthly = max(0.0, float(forecast_monthly or 0.0))
        self.title = title
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = self.rect()
        bg = self.palette().base().color()
        fg = self.palette().text().color()
        muted = QColor(fg)
        muted.setAlpha(150)
        grid_col = QColor(fg)
        grid_col.setAlpha(35)
        bar_col = QColor("#2e7d32")
        line_col = QColor("#d97706")

        painter.fillRect(rect, bg)

        title_font = QFont(self.font())
        title_font.setBold(True)
        painter.setFont(title_font)
        painter.setPen(fg)
        painter.drawText(12, 22, self.title)

        left_pad = 54
        right_pad = 16
        top_pad = 36
        bottom_pad = 36
        plot_w = max(40, rect.width() - left_pad - right_pad)
        plot_h = max(40, rect.height() - top_pad - bottom_pad)

        max_val = max(self.values + [self.forecast_monthly, 1.0]) * 1.15

        small_font = QFont(self.font())
        small_font.setPointSize(max(8, small_font.pointSize() - 1))
        painter.setFont(small_font)

        for step in range(4):
            frac = step / 3.0
            y = top_pad + plot_h - int(frac * plot_h)
            val = frac * max_val
            painter.setPen(QPen(grid_col, 1, Qt.PenStyle.DashLine))
            painter.drawLine(left_pad, y, left_pad + plot_w, y)
            painter.setPen(muted)
            painter.drawText(4, y + 4, f"{val:.0f}€")

        months = list(MONTH_NAMES.values())
        slot_w = plot_w / 12.0
        bar_w = max(8.0, slot_w * 0.56)

        for i, m_label in enumerate(months):
            v = float(self.values[i] or 0.0)
            bh = int((v / max_val) * plot_h) if max_val > 0 else 0
            bx = left_pad + int(i * slot_w + (slot_w - bar_w) / 2.0)
            by = top_pad + plot_h - bh

            if bh > 0:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(bar_col)
                painter.drawRoundedRect(bx, by, int(bar_w), bh, 3, 3)

                painter.setPen(fg)
                if v >= 1.0:
                    painter.drawText(bx - 4, max(top_pad + 10, by - 3), f"{v:.0f}")

            painter.setPen(muted)
            painter.drawText(
                left_pad + int(i * slot_w),
                top_pad + plot_h + 8,
                int(slot_w),
                22,
                Qt.AlignmentFlag.AlignCenter,
                m_label,
            )

        if self.forecast_monthly > 0:
            fy = top_pad + plot_h - int((self.forecast_monthly / max_val) * plot_h)
            painter.setPen(QPen(line_col, 2, Qt.PenStyle.SolidLine))
            painter.drawLine(left_pad, fy, left_pad + plot_w, fy)
            painter.drawText(
                left_pad + plot_w - 135,
                max(top_pad + 12, fy - 5),
                f"Prognose/M: {self.forecast_monthly:.2f}€",
            )

        painter.end()


class AllocationChart(QWidget):
    """Horizontale Balkenübersicht der eigenen Portfolio-Positionen (Wert & Kursgewinn)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.items: list[tuple[str, float, float]] = []
        self.setMinimumHeight(220)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

    def set_items(self, items: list[tuple[str, float, float]]):
        self.items = items[:7]
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = self.rect()
        bg = self.palette().base().color()
        fg = self.palette().text().color()
        muted = QColor(fg)
        muted.setAlpha(150)

        painter.fillRect(rect, bg)

        title_font = QFont(self.font())
        title_font.setBold(True)
        painter.setFont(title_font)
        painter.setPen(fg)
        painter.drawText(12, 22, "Portfolio-Positionen (Wert EUR & Kursgewinn)")

        if not self.items:
            painter.setPen(muted)
            painter.drawText(12, 55, "Noch keine Portfolio-Positionen vorhanden.")
            painter.end()
            return

        max_val = max(max((v for _, v, _ in self.items), default=1.0), 1.0)
        row_h = max(24, (rect.height() - 42) // len(self.items))
        label_w = 115
        bar_area_w = max(80, rect.width() - label_w - 145)

        small_font = QFont(self.font())
        small_font.setPointSize(max(8, small_font.pointSize() - 1))
        painter.setFont(small_font)

        for idx, (ticker, val_eur, gain_eur) in enumerate(self.items):
            y = 36 + idx * row_h
            bw = int((val_eur / max_val) * bar_area_w)
            gain_col = QColor("#2e7d32") if gain_eur >= 0 else QColor("#c62828")

            painter.setPen(fg)
            painter.drawText(12, y + 14, ticker[:14])

            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#2563eb"))
            painter.drawRoundedRect(label_w, y + 3, max(4, bw), 13, 3, 3)

            painter.setPen(fg)
            painter.drawText(label_w + bar_area_w + 8, y + 14, f"{val_eur:,.0f}€")

            painter.setPen(gain_col)
            painter.drawText(label_w + bar_area_w + 68, y + 14, f"({gain_eur:+,.0f}€)")

        painter.end()


class DashboardView(QWidget):
    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self._build_ui()
        self._connect_signals()
        self.refresh()

    def refresh_all(self):
        self.refresh()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        filter_box = QGroupBox("Ansicht, Zeitraum & Diagramm-Größe einstellen")
        filter_lay = QHBoxLayout(filter_box)
        filter_lay.setContentsMargins(8, 6, 8, 6)

        filter_lay.addWidget(QLabel("Jahr:"))
        self.year_combo = QComboBox()
        self.year_combo.addItem("Alle Jahre", "ALL")
        filter_lay.addWidget(self.year_combo)

        filter_lay.addWidget(QLabel("Monat:"))
        self.month_combo = QComboBox()
        self.month_combo.addItem("Alle Monate", "ALL")
        for m_code, m_name in MONTH_NAMES.items():
            self.month_combo.addItem(f"{m_code} ({m_name})", m_code)
        filter_lay.addWidget(self.month_combo)

        filter_lay.addWidget(QLabel("Datum-Basis:"))
        self.date_basis_combo = QComboBox()
        self.date_basis_combo.addItem("Zahltag (pay_date)", "pay_date")
        self.date_basis_combo.addItem("Ex-Datum (ex_date)", "ex_date")
        filter_lay.addWidget(self.date_basis_combo)

        filter_lay.addWidget(QLabel("Pro Monat:"))
        self.monthly_mode_combo = QComboBox()
        self.monthly_mode_combo.addItem("Jahresprognose / 12", "forecast_12")
        self.monthly_mode_combo.addItem("Gebucht (Auswahl / Ø)", "booked_avg")
        filter_lay.addWidget(self.monthly_mode_combo)

        filter_lay.addWidget(QLabel("Diagramme:"))
        self.chart_layout_combo = QComboBox()
        self.chart_layout_combo.addItem("Nebeneinander", "side_by_side")
        self.chart_layout_combo.addItem("Ganze Breite (Gestapelt)", "stacked")
        filter_lay.addWidget(self.chart_layout_combo)

        filter_lay.addWidget(QLabel("Höhe-Hebel:"))
        self.height_slider = QSlider(Qt.Orientation.Horizontal)
        self.height_slider.setRange(180, 520)
        self.height_slider.setValue(220)
        self.height_slider.setFixedWidth(120)
        self.height_slider.setToolTip("Diagrammhöhe flexibel anpassen")
        filter_lay.addWidget(self.height_slider)

        self.height_lbl = QLabel("220px")
        filter_lay.addWidget(self.height_lbl)

        filter_lay.addStretch()
        layout.addWidget(filter_box)

        kpi_grid = QGridLayout()
        kpi_grid.setSpacing(8)

        self.monthly_card = self._make_kpi_card("Pro Monat (Prio 1)")
        self.gain_card = self._make_kpi_card("Kursgewinne / -verluste")
        self.portfolio_card = self._make_kpi_card("Eigenes Portfolio & Preise")
        self.dividend_card = self._make_kpi_card("Dividenden (Brutto / Steuer / Netto)")

        kpi_grid.addWidget(self.monthly_card, 0, 0)
        kpi_grid.addWidget(self.gain_card, 0, 1)
        kpi_grid.addWidget(self.portfolio_card, 0, 2)
        kpi_grid.addWidget(self.dividend_card, 0, 3)
        layout.addLayout(kpi_grid)

        self.charts_container = QWidget()
        self.charts_lay = QHBoxLayout(self.charts_container)
        self.charts_lay.setContentsMargins(0, 0, 0, 0)
        self.charts_lay.setSpacing(8)

        self.monthly_chart = MonthlyDividendChart()
        self.allocation_chart = AllocationChart()

        self.c1_box = QGroupBox("Monatsübersicht & Prognose")
        c1_lay = QVBoxLayout(self.c1_box)
        c1_lay.setContentsMargins(4, 4, 4, 4)
        c1_lay.addWidget(self.monthly_chart)

        self.c2_box = QGroupBox("Portfolio-Gewichtung & Kursentwicklung")
        c2_lay = QVBoxLayout(self.c2_box)
        c2_lay.setContentsMargins(4, 4, 4, 4)
        c2_lay.addWidget(self.allocation_chart)

        self.charts_lay.addWidget(self.c1_box, stretch=3)
        self.charts_lay.addWidget(self.c2_box, stretch=2)
        layout.addWidget(self.charts_container)

        tables_lay = QHBoxLayout()
        tables_lay.setSpacing(8)

        pf_box = QGroupBox("Eigenes Portfolio (Positionen, Preise & Kursgewinne)")
        pf_lay = QVBoxLayout(pf_box)
        self.portfolio_table = create_managed_table(
            [
                "Ticker",
                "Wertpapier",
                "Stück",
                "Kurs (EUR)",
                "Wert (EUR)",
                "Kursgewinn (EUR)",
                "Prognose/J (EUR)",
            ]
        )
        pf_lay.addWidget(self.portfolio_table)

        depot_box = QGroupBox("Depot-Übersicht (Prognose vs. Gebucht)")
        depot_lay = QVBoxLayout(depot_box)
        self.depot_table = create_managed_table(
            [
                "Depot",
                "Broker",
                "Depotwert (EUR)",
                "Prognose/J (EUR)",
                "Gebucht Netto (EUR)",
            ]
        )
        depot_lay.addWidget(self.depot_table)

        tables_lay.addWidget(pf_box, stretch=3)
        tables_lay.addWidget(depot_box, stretch=2)
        layout.addLayout(tables_lay, stretch=1)

        self._apply_chart_height(self.height_slider.value())

    def _connect_signals(self):
        self.year_combo.currentIndexChanged.connect(self.refresh)
        self.month_combo.currentIndexChanged.connect(self.refresh)
        self.date_basis_combo.currentIndexChanged.connect(self.refresh)
        self.monthly_mode_combo.currentIndexChanged.connect(self.refresh)
        self.chart_layout_combo.currentIndexChanged.connect(self._apply_chart_layout)
        self.height_slider.valueChanged.connect(self._apply_chart_height)

    def _apply_chart_height(self, px: int):
        self.height_lbl.setText(f"{px}px")
        self.monthly_chart.setMinimumHeight(px)
        self.monthly_chart.setMaximumHeight(px)
        self.allocation_chart.setMinimumHeight(px)
        self.allocation_chart.setMaximumHeight(px)
        self.monthly_chart.update()
        self.allocation_chart.update()

    def _apply_chart_layout(self):
        mode = self.chart_layout_combo.currentData() or "side_by_side"
        old_lay = self.charts_container.layout()
        if old_lay is not None:
            old_lay.removeWidget(self.c1_box)
            old_lay.removeWidget(self.c2_box)
            QWidget().setLayout(old_lay)

        if mode == "stacked":
            new_lay = QVBoxLayout(self.charts_container)
            new_lay.setContentsMargins(0, 0, 0, 0)
            new_lay.setSpacing(8)
            new_lay.addWidget(self.c1_box)
            new_lay.addWidget(self.c2_box)
        else:
            new_lay = QHBoxLayout(self.charts_container)
            new_lay.setContentsMargins(0, 0, 0, 0)
            new_lay.setSpacing(8)
            new_lay.addWidget(self.c1_box, stretch=3)
            new_lay.addWidget(self.c2_box, stretch=2)

        self.charts_lay = new_lay
        self.charts_container.updateGeometry()

    def _make_kpi_card(self, title: str) -> QFrame:
        frame = QFrame()
        frame.setFrameShape(QFrame.Shape.StyledPanel)
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(2)

        lbl_title = QLabel(f"<b>{title}</b>")
        lbl_val = QLabel("0,00 EUR")
        val_font = QFont(lbl_val.font())
        val_font.setPointSize(max(12, val_font.pointSize() + 3))
        val_font.setBold(True)
        lbl_val.setFont(val_font)

        lbl_sub = QLabel("")
        lbl_sub.setWordWrap(True)

        lay.addWidget(lbl_title)
        lay.addWidget(lbl_val)
        lay.addWidget(lbl_sub)

        frame._val_label = lbl_val  # type: ignore[attr-defined]
        frame._sub_label = lbl_sub  # type: ignore[attr-defined]
        return frame

    def _set_card(self, card: QFrame, main_text: str, sub_text: str):
        card._val_label.setText(main_text)  # type: ignore[attr-defined]
        card._sub_label.setText(sub_text)  # type: ignore[attr-defined]

    def _sync_years(self, all_divs: list):
        current_sel = self.year_combo.currentData() or "ALL"
        years = set()
        for d in all_divs:
            for field in ("pay_date", "ex_date"):
                y, _ = _extract_ym(_safe_get(d, field, ""))
                if y:
                    years.add(y)
        sorted_years = sorted(years, reverse=True)

        self.year_combo.blockSignals(True)
        self.year_combo.clear()
        self.year_combo.addItem("Alle Jahre", "ALL")
        for y in sorted_years:
            self.year_combo.addItem(y, y)
        idx = self.year_combo.findData(current_sel)
        self.year_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.year_combo.blockSignals(False)

    def refresh(self):
        portfolio_assets = list(self.db.get_assets(only_portfolio=True))
        all_divs = list(self.db.get_dividends())
        self._sync_years(all_divs)

        sel_year = self.year_combo.currentData() or "ALL"
        sel_month = self.month_combo.currentData() or "ALL"
        date_basis = self.date_basis_combo.currentData() or "pay_date"
        monthly_mode = self.monthly_mode_combo.currentData() or "forecast_12"

        analysis = analyze_portfolio_vs_broker(portfolio_assets, all_divs)
        forecast_annual_eur = float(analysis.get("total_forecast_eur") or 0.0)
        forecast_monthly_eur = forecast_annual_eur / 12.0

        total_value_eur = 0.0
        total_cost_eur = 0.0
        pf_rows = []
        chart_items = []
        next_pay_candidates = []
        today_str = date.today().isoformat()

        for a in portfolio_assets:
            ticker = str(_safe_get(a, "ticker", "") or "")
            name = str(_safe_get(a, "name", "") or "")
            shares = float(_safe_get(a, "shares", 0.0) or 0.0)
            price = float(_safe_get(a, "price", 0.0) or 0.0)
            currency = str(_safe_get(a, "currency", "EUR") or "EUR")

            price_eur = to_eur(price, currency)
            val_eur = to_eur(shares * price, currency)
            buy_p = _asset_buy_price(a)
            cost_eur = to_eur(shares * buy_p, currency) if buy_p > 0 else val_eur
            gain_eur = (val_eur - cost_eur) if buy_p > 0 else 0.0
            ann_eur = to_eur(calc_asset_projected_annual_gross(a), currency)

            total_value_eur += val_eur
            total_cost_eur += cost_eur

            pf_rows.append((ticker, name, shares, price_eur, val_eur, gain_eur, ann_eur))
            chart_items.append((ticker or name, val_eur, gain_eur))

            nxt = str(_safe_get(a, "next_pay_date", "") or "").strip()
            if nxt and nxt >= today_str:
                next_pay_candidates.append((nxt, ticker, "Prognose"))

        total_gain_eur = total_value_eur - total_cost_eur if total_cost_eur > 0 else 0.0
        gain_pct = (total_gain_eur / total_cost_eur * 100.0) if total_cost_eur > 0 else 0.0

        month_sums = [0.0] * 12
        filtered_net_eur = 0.0
        filtered_gross_eur = 0.0
        filtered_tax_eur = 0.0

        all_years_count = max(
            1,
            len({
                y
                for d in all_divs
                for y in [_extract_ym(_safe_get(d, date_basis, ""))[0]]
                if y
            }),
        )

        for d in all_divs:
            dt_val = (
                _safe_get(d, date_basis, "")
                or _safe_get(d, "pay_date", "")
                or _safe_get(d, "ex_date", "")
            )
            y, m = _extract_ym(dt_val)
            net_eur = float(_safe_get(d, "net_eur", 0.0) or 0.0)
            gross_eur = float(_safe_get(d, "gross_amount", 0.0) or 0.0) * float(
                _safe_get(d, "fx_to_eur", 1.0) or 1.0
            )
            tax_eur = float(_safe_get(d, "tax_total", 0.0) or 0.0)

            pay_dt = str(_safe_get(d, "pay_date", "") or "").strip()
            if pay_dt and pay_dt >= today_str:
                next_pay_candidates.append(
                    (pay_dt, str(_safe_get(d, "ticker", "") or ""), str(_safe_get(d, "status", "Geplant")))
                )

            if sel_year != "ALL" and y != sel_year:
                continue

            if m and m in MONTH_NAMES:
                m_idx = int(m) - 1
                month_sums[m_idx] += net_eur

            if sel_month != "ALL" and m != sel_month:
                continue

            filtered_net_eur += net_eur
            filtered_gross_eur += gross_eur
            filtered_tax_eur += tax_eur

        if monthly_mode == "booked_avg":
            if sel_month != "ALL":
                pro_monat_eur = filtered_net_eur
                pro_monat_sub = (
                    f"Monat {sel_month} ({'Ex-Datum' if date_basis == 'ex_date' else 'Zahltag'})"
                )
            else:
                divisor = 12.0 if sel_year != "ALL" else float(all_years_count * 12)
                pro_monat_eur = filtered_net_eur / divisor
                pro_monat_sub = (
                    f"Gebucht Ø/Monat · Prognose/M: {forecast_monthly_eur:,.2f} EUR"
                )
        else:
            pro_monat_eur = forecast_monthly_eur
            pro_monat_sub = (
                f"Jahresprognose: {forecast_annual_eur:,.2f} EUR/J · "
                f"Gebucht: {filtered_net_eur:,.2f} EUR"
            )

        next_pay_candidates.sort(key=lambda x: x[0])
        next_info = (
            f" · Nächster Zahltag: {next_pay_candidates[0][1]} ({next_pay_candidates[0][0]})"
            if next_pay_candidates
            else ""
        )

        basis_label = "Ex-Datum" if date_basis == "ex_date" else "Zahltag"
        self._set_card(
            self.monthly_card,
            f"{pro_monat_eur:,.2f} EUR / Monat",
            pro_monat_sub,
        )
        self._set_card(
            self.gain_card,
            f"{total_gain_eur:+,.2f} EUR ({gain_pct:+.1f}%)",
            f"Einstand: {total_cost_eur:,.2f} EUR → Aktuell: {total_value_eur:,.2f} EUR",
        )
        self._set_card(
            self.portfolio_card,
            f"{total_value_eur:,.2f} EUR",
            f"{len(portfolio_assets)} Positionen im Portfolio{next_info}",
        )
        self._set_card(
            self.dividend_card,
            f"{filtered_net_eur:,.2f} EUR Netto",
            f"Brutto: {filtered_gross_eur:,.2f} € · Steuer: {filtered_tax_eur:,.2f} € ({basis_label})",
        )

        chart_title = f"Dividenden pro Monat ({basis_label}, Jahr: {sel_year})"
        self.monthly_chart.set_data(month_sums, forecast_monthly_eur, chart_title)
        chart_items.sort(key=lambda x: x[1], reverse=True)
        self.allocation_chart.set_items(chart_items)

        self.portfolio_table.setRowCount(0)
        for ticker, name, shares, price_eur, val_eur, gain_eur, ann_eur in pf_rows:
            idx = self.portfolio_table.rowCount()
            self.portfolio_table.insertRow(idx)
            vals = [
                ticker,
                name,
                f"{shares:g}",
                f"{price_eur:,.2f}",
                f"{val_eur:,.2f}",
                f"{gain_eur:+,.2f}",
                f"{ann_eur:,.2f}",
            ]
            for c, v in enumerate(vals):
                self.portfolio_table.setItem(idx, c, QTableWidgetItem(v))

        depots_meta: dict[str, dict] = {}
        if hasattr(self.db, "get_depots"):
            for dep in self.db.get_depots():
                d_disp, b_disp = _resolve_depot_display(
                    _safe_get(dep, "name", ""), _safe_get(dep, "broker", "")
                )
                key = _normalize_depot_key(d_disp, b_disp)
                depots_meta[key] = {
                    "depot": d_disp,
                    "broker": b_disp,
                    "value_eur": 0.0,
                    "forecast_eur": 0.0,
                    "booked_eur": 0.0,
                }

        for a in portfolio_assets:
            d_disp, b_disp = _resolve_depot_display(
                _safe_get(a, "depot_name", ""), _safe_get(a, "broker", "")
            )
            key = _normalize_depot_key(d_disp, b_disp)
            entry = depots_meta.setdefault(
                key,
                {
                    "depot": d_disp,
                    "broker": b_disp,
                    "value_eur": 0.0,
                    "forecast_eur": 0.0,
                    "booked_eur": 0.0,
                },
            )
            entry["value_eur"] += to_eur(
                float(_safe_get(a, "shares", 0.0) or 0.0)
                * float(_safe_get(a, "price", 0.0) or 0.0),
                str(_safe_get(a, "currency", "EUR") or "EUR"),
            )
            entry["forecast_eur"] += to_eur(
                calc_asset_projected_annual_gross(a),
                str(_safe_get(a, "currency", "EUR") or "EUR"),
            )

        for d in all_divs:
            dt_val = (
                _safe_get(d, date_basis, "")
                or _safe_get(d, "pay_date", "")
                or _safe_get(d, "ex_date", "")
            )
            y, m = _extract_ym(dt_val)
            if sel_year != "ALL" and y != sel_year:
                continue
            if sel_month != "ALL" and m != sel_month:
                continue
            d_disp, b_disp = _resolve_depot_display(
                _safe_get(d, "depot_name", ""), _safe_get(d, "broker", "")
            )
            key = _normalize_depot_key(d_disp, b_disp)
            entry = depots_meta.setdefault(
                key,
                {
                    "depot": d_disp,
                    "broker": b_disp,
                    "value_eur": 0.0,
                    "forecast_eur": 0.0,
                    "booked_eur": 0.0,
                },
            )
            entry["booked_eur"] += float(_safe_get(d, "net_eur", 0.0) or 0.0)

        self.depot_table.setRowCount(0)
        for item in depots_meta.values():
            idx = self.depot_table.rowCount()
            self.depot_table.insertRow(idx)
            vals = [
                item["depot"],
                item["broker"],
                f"{item['value_eur']:,.2f}",
                f"{item['forecast_eur']:,.2f}",
                f"{item['booked_eur']:,.2f}",
            ]
            for c, v in enumerate(vals):
                self.depot_table.setItem(idx, c, QTableWidgetItem(v))
