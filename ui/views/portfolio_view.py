from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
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
    QTextBrowser,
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


class PortfolioView(QWidget):
    data_changed = Signal()

    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self._portfolio_cache: list[dict] = []
        self._build_ui()
        self._connect_signals()
        self.refresh()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        # Kopfzeile: Kennzahlen, Depot-Filter, Neues Depot/Box & Detailfenster-Layout
        top_row = QHBoxLayout()
        self.summary_label = QLabel()
        self.summary_label.setTextFormat(Qt.TextFormat.RichText)

        self.depot_filter = QComboBox()
        self.depot_filter.addItem("Alle Depots")

        self.new_depot_btn = QPushButton("+ Depot / Interne Box")
        self.new_depot_btn.setToolTip("Neues Depot oder eine Interne Box anlegen und sofort filtern")

        self.detail_pos_combo = QComboBox()
        self.detail_pos_combo.addItem("Detailfenster: Rechts", "right")
        self.detail_pos_combo.addItem("Detailfenster: Unten", "bottom")

        top_row.addWidget(self.summary_label, stretch=1)
        top_row.addWidget(QLabel("Depot / Broker:"))
        top_row.addWidget(self.depot_filter)
        top_row.addWidget(self.new_depot_btn)
        top_row.addWidget(QLabel("Detailfenster:"))
        top_row.addWidget(self.detail_pos_combo)
        layout.addLayout(top_row)

        # Hauptbereich: Arbeitsplatz-Tabelle + Übersichts-Detailfenster
        self.work_container = QWidget()
        self.work_lay = QHBoxLayout(self.work_container)
        self.work_lay.setContentsMargins(0, 0, 0, 0)
        self.work_lay.setSpacing(8)

        left_box = QGroupBox("Portfolio-Arbeitsplatz (Positionen & Zuordnung)")
        left_lay = QVBoxLayout(left_box)
        left_lay.setContentsMargins(6, 6, 6, 6)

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
        left_lay.addWidget(self.table, stretch=1)

        self.mgr_bar = TableManagerBar(
            self.table,
            transfer_label="Aus Portfolio entfernen",
            show_transfer=True,
            parent=self,
        )
        left_lay.addWidget(self.mgr_bar)

        # Übersichts-Detailfenster: Wo liegt welche Aktie + Positionsdetails
        self.detail_box = QGroupBox("Übersichts-Details (Wo liegt welche Aktie?)")
        self.detail_box.setMinimumWidth(310)
        self.detail_box.setMaximumWidth(440)
        detail_lay = QVBoxLayout(self.detail_box)
        detail_lay.setContentsMargins(8, 8, 8, 8)
        detail_lay.setSpacing(6)

        self.selected_asset_card = QFrame()
        self.selected_asset_card.setFrameShape(QFrame.Shape.StyledPanel)
        card_lay = QVBoxLayout(self.selected_asset_card)
        card_lay.setContentsMargins(8, 6, 8, 6)
        self.selected_asset_lbl = QLabel(
            "<i>Wähle links eine Position aus, um Details zu sehen.</i>"
        )
        self.selected_asset_lbl.setTextFormat(Qt.TextFormat.RichText)
        self.selected_asset_lbl.setWordWrap(True)
        card_lay.addWidget(self.selected_asset_lbl)
        detail_lay.addWidget(self.selected_asset_card)

        detail_lay.addWidget(QLabel("<b>Depot-Zuordnung (Alle Positionen):</b>"))
        self.depot_overview_browser = QTextBrowser()
        self.depot_overview_browser.setOpenExternalLinks(False)
        self.depot_overview_browser.setMinimumHeight(200)
        detail_lay.addWidget(self.depot_overview_browser, stretch=1)

        self.work_lay.addWidget(left_box, stretch=3)
        self.work_lay.addWidget(self.detail_box, stretch=1)
        layout.addWidget(self.work_container, stretch=1)

    def _connect_signals(self):
        self.depot_filter.currentTextChanged.connect(self.refresh)
        self.new_depot_btn.clicked.connect(self._create_depot_dialog)
        self.detail_pos_combo.currentIndexChanged.connect(self._apply_detail_position)
        self.table.currentCellChanged.connect(lambda *_: self._update_selected_asset_card())

        self.mgr_bar.edit_requested.connect(self._edit_selected)
        self.mgr_bar.delete_requested.connect(self._delete_selected)
        self.mgr_bar.move_up_requested.connect(lambda: self._move_row(-1))
        self.mgr_bar.move_down_requested.connect(lambda: self._move_row(1))
        self.mgr_bar.move_transfer_requested.connect(self._remove_from_portfolio)

    def _apply_detail_position(self):
        mode = self.detail_pos_combo.currentData() or "right"
        left_widget = self.work_lay.itemAt(0).widget() if self.work_lay.count() >= 1 else None
        if left_widget is None:
            return

        old_lay = self.work_container.layout()
        if old_lay is not None:
            old_lay.removeWidget(left_widget)
            old_lay.removeWidget(self.detail_box)
            QWidget().setLayout(old_lay)

        if mode == "bottom":
            self.detail_box.setMinimumWidth(0)
            self.detail_box.setMaximumWidth(16777215)
            self.detail_box.setMaximumHeight(260)
            new_lay = QVBoxLayout(self.work_container)
            new_lay.setContentsMargins(0, 0, 0, 0)
            new_lay.setSpacing(8)
            new_lay.addWidget(left_widget, stretch=3)
            new_lay.addWidget(self.detail_box, stretch=1)
        else:
            self.detail_box.setMaximumHeight(16777215)
            self.detail_box.setMinimumWidth(310)
            self.detail_box.setMaximumWidth(440)
            new_lay = QHBoxLayout(self.work_container)
            new_lay.setContentsMargins(0, 0, 0, 0)
            new_lay.setSpacing(8)
            new_lay.addWidget(left_widget, stretch=3)
            new_lay.addWidget(self.detail_box, stretch=1)

        self.work_lay = new_lay
        self.work_container.updateGeometry()

    def _selected_id_and_row(self):
        row = self.table.currentRow()
        if row < 0:
            return None, -1
        item = self.table.item(row, 0)
        if not item:
            return None, -1
        return int(item.text()), row

    def _select_depot_in_filter(self, depot_name: str, broker_name: str = ""):
        target = f"{depot_name} ({broker_name})" if broker_name else depot_name
        idx = self.depot_filter.findText(target)
        if idx >= 0:
            self.depot_filter.setCurrentIndex(idx)
            return True
        norm_target = _normalize_label(target)
        for i in range(self.depot_filter.count()):
            if _normalize_label(self.depot_filter.itemText(i)) == norm_target:
                self.depot_filter.setCurrentIndex(i)
                return True
        return False

    def _reload_depot_filter(self):
        cur = self.depot_filter.currentText()
        options = ["Alle Depots"]
        seen = set(options)

        if hasattr(self.db, "get_depots"):
            for d in self.db.get_depots():
                d_name = str(_safe_get(d, "name", "") or "").strip()
                b_name = str(_safe_get(d, "broker", "") or "").strip()
                label = f"{d_name} ({b_name})" if b_name else d_name
                if label and label not in seen:
                    seen.add(label)
                    options.append(label)

        for r in self._portfolio_cache:
            d_name, b_name = _resolve_depot_pair(r)
            label = f"{d_name} ({b_name})" if b_name else d_name
            if label and label not in seen:
                seen.add(label)
                options.append(label)

        self.depot_filter.blockSignals(True)
        self.depot_filter.clear()
        self.depot_filter.addItems(options)
        if cur in options:
            self.depot_filter.setCurrentText(cur)
        else:
            norm_cur = _normalize_label(cur)
            for opt in options:
                if _normalize_label(opt) == norm_cur:
                    self.depot_filter.setCurrentText(opt)
                    break
        self.depot_filter.blockSignals(False)

    def _create_depot_dialog(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("Neues Depot / Interne Box anlegen")
        form = QFormLayout(dlg)

        name_in = QLineEdit("Interne Box")
        broker_in = QComboBox()
        broker_in.setEditable(True)
        for b in self.db.get_brokers():
            broker_in.addItem(b["name"])
        for extra in ("Interne Box", "Donovia Broker"):
            if broker_in.findText(extra) < 0:
                broker_in.addItem(extra)
        broker_in.setCurrentText("Interne Box")

        type_in = QComboBox()
        type_in.addItems(["Interne Box", "Analyse / Beobachtung", "Echt-Depot"])

        note_in = QLineEdit("Flexibler Bereich zum Sammeln und Zuordnen")

        form.addRow("Depot / Box Name:", name_in)
        form.addRow("Broker / Bereich:", broker_in)
        form.addRow("Typ:", type_in)
        form.addRow("Notiz:", note_in)

        btns = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        btns.accepted.connect(dlg.accept)
        btns.rejected.connect(dlg.reject)
        form.addRow(btns)

        if dlg.exec() == QDialog.DialogCode.Accepted:
            if hasattr(self.db, "ensure_depot_and_broker"):
                d_name, b_name = self.db.ensure_depot_and_broker(
                    depot_name=name_in.text(),
                    broker_name=broker_in.currentText(),
                    depot_type=type_in.currentText(),
                    note=note_in.text(),
                )
            else:
                d_name = (name_in.text() or "Interne Box").strip()
                b_name = (broker_in.currentText() or d_name).strip()
                self.db.add_broker(b_name)
                self.db.add_depot(d_name, b_name, type_in.currentText(), "EUR", note_in.text())

            self.refresh()
            self._select_depot_in_filter(d_name, b_name)
            self.refresh()
            self.data_changed.emit()

    def refresh(self):
        all_rows = [dict(r) for r in self.db.get_assets(only_portfolio=True)]
        self._portfolio_cache = all_rows
        self._reload_depot_filter()
        selected_filter = self.depot_filter.currentText()
        self._refresh_depot_overview(all_rows)

        self.table.setRowCount(0)
        total_eur = 0.0
        total_cost_eur = 0.0
        shown_count = 0

        for r in all_rows:
            depot_name, broker = _resolve_depot_pair(r)
            label_pair = f"{depot_name} ({broker})"

            if selected_filter and selected_filter != "Alle Depots":
                norm_sel = _normalize_label(selected_filter)
                norm_pair = _normalize_label(label_pair)
                norm_depot = _normalize_label(depot_name)
                norm_broker = _normalize_label(broker)
                if norm_sel not in (norm_pair, norm_depot, norm_broker):
                    continue

            shown_count += 1
            shares = float(_safe_get(r, "shares", 0.0) or 0.0)
            price = float(_safe_get(r, "price", 0.0) or 0.0)
            avg_buy = float(_safe_get(r, "avg_buy_price", 0.0) or price)
            currency = str(_safe_get(r, "currency", "EUR") or "EUR")
            yld = float(_safe_get(r, "yield_pct", 0.0) or 0.0)
            yoc = yld * (price / avg_buy) if avg_buy > 0 else yld

            total_eur += to_eur(shares * price, currency)
            total_cost_eur += to_eur(shares * avg_buy, currency)

            idx = self.table.rowCount()
            self.table.insertRow(idx)
            vals = [
                _safe_get(r, "id", ""),
                _safe_get(r, "ticker", ""),
                _safe_get(r, "name", ""),
                _safe_get(r, "asset_type", ""),
                _safe_get(r, "sector", ""),
                _safe_get(r, "country", ""),
                f"{shares:.2f}",
                f"{avg_buy:.2f} {currency}",
                f"{price:.2f} {currency}",
                f"{yld:.1f}%",
                f"{yoc:.1f}%",
                _safe_get(r, "frequency", ""),
                f"{float(_safe_get(r, 'ter_pct', 0.0) or 0.0):.2f}%",
                broker,
                depot_name,
                _safe_get(r, "next_pay_date", ""),
            ]
            for c, v in enumerate(vals):
                self.table.setItem(idx, c, QTableWidgetItem(str(v)))

        gain_eur = total_eur - total_cost_eur
        self.summary_label.setText(
            f"<b>Positionen ({selected_filter or 'Alle Depots'}):</b> {shown_count}   |   "
            f"<b>Depotwert (ca.):</b> {total_eur:,.2f} EUR   |   "
            f"<b>Kursgewinn (ca.):</b> {gain_eur:+,.2f} EUR"
        )

        if self.table.rowCount() > 0 and self.table.currentRow() < 0:
            self.table.selectRow(0)
        self._update_selected_asset_card()

    def _refresh_depot_overview(self, all_rows: list[dict]):
        grouped: dict[tuple[str, str], dict] = {}
        for r in all_rows:
            depot_name, broker = _resolve_depot_pair(r)
            key = (depot_name, broker)
            entry = grouped.setdefault(
                key,
                {
                    "depot": depot_name,
                    "broker": broker,
                    "value_eur": 0.0,
                    "gain_eur": 0.0,
                    "tickers": [],
                },
            )
            shares = float(_safe_get(r, "shares", 0.0) or 0.0)
            price = float(_safe_get(r, "price", 0.0) or 0.0)
            avg_buy = float(_safe_get(r, "avg_buy_price", 0.0) or price)
            currency = str(_safe_get(r, "currency", "EUR") or "EUR")

            val_eur = to_eur(shares * price, currency)
            cost_eur = to_eur(shares * avg_buy, currency)
            entry["value_eur"] += val_eur
            entry["gain_eur"] += val_eur - cost_eur

            tkr = str(_safe_get(r, "ticker", "") or _safe_get(r, "name", "") or "").strip()
            if tkr:
                entry["tickers"].append(f"{tkr} ({shares:g})")

        if not grouped:
            self.depot_overview_browser.setHtml(
                "<p><i>Noch keine Positionen im Portfolio zugeordnet.</i></p>"
            )
            return

        html_parts = []
        for (depot_name, broker), info in sorted(
            grouped.items(), key=lambda item: item[1]["value_eur"], reverse=True
        ):
            tickers_str = ", ".join(info["tickers"]) if info["tickers"] else "–"
            gain_col = "#2e7d32" if info["gain_eur"] >= 0 else "#c62828"
            html_parts.append(
                f"<div style='margin-bottom:8px; padding-bottom:6px; border-bottom:1px solid #88888833;'>"
                f"<b>{depot_name}</b> <span style='opacity:0.75;'>({broker})</span><br>"
                f"Wert: <b>{info['value_eur']:,.2f} EUR</b> · "
                f"<span style='color:{gain_col};'>Kurs: {info['gain_eur']:+,.2f} EUR</span><br>"
                f"<span>Aktien: <b>{tickers_str}</b></span>"
                f"</div>"
            )

        self.depot_overview_browser.setHtml("".join(html_parts))

    def _update_selected_asset_card(self):
        asset_id, _ = self._selected_id_and_row()
        if asset_id is None:
            self.selected_asset_lbl.setText(
                "<i>Wähle links eine Position aus, um Depot-Ort, Kurs und Dividende zu sehen.</i>"
            )
            return

        row = next(
            (r for r in self._portfolio_cache if int(_safe_get(r, "id", -1)) == asset_id),
            None,
        )
        if not row:
            return

        depot_name, broker = _resolve_depot_pair(row)
        ticker = str(_safe_get(row, "ticker", "") or "")
        name = str(_safe_get(row, "name", "") or "")
        shares = float(_safe_get(row, "shares", 0.0) or 0.0)
        price = float(_safe_get(row, "price", 0.0) or 0.0)
        avg_buy = float(_safe_get(row, "avg_buy_price", 0.0) or price)
        currency = str(_safe_get(row, "currency", "EUR") or "EUR")
        freq = str(_safe_get(row, "frequency", "") or "–")
        next_pay = str(_safe_get(row, "next_pay_date", "") or "–")

        val_eur = to_eur(shares * price, currency)
        cost_eur = to_eur(shares * avg_buy, currency)
        gain_eur = val_eur - cost_eur
        gain_pct = (gain_eur / cost_eur * 100.0) if cost_eur > 0 else 0.0
        ann_gross_eur = to_eur(calc_asset_projected_annual_gross(row), currency)
        mon_gross_eur = ann_gross_eur / 12.0
        gain_col = "#2e7d32" if gain_eur >= 0 else "#c62828"

        self.selected_asset_lbl.setText(
            f"<div style='font-size:11pt;'><b>{ticker}</b> — {name}</div>"
            f"<div><b>Liegt in:</b> {depot_name} ({broker})</div>"
            f"<div><b>Bestand:</b> {shares:g} Stk. · <b>Kauf:</b> {avg_buy:.2f} {currency} · <b>Akt.:</b> {price:.2f} {currency}</div>"
            f"<div><b>Wert:</b> {val_eur:,.2f} EUR · "
            f"<span style='color:{gain_col};'><b>Kurs: {gain_eur:+,.2f} EUR ({gain_pct:+.1f}%)</b></span></div>"
            f"<div><b>Prognose:</b> {mon_gross_eur:,.2f} EUR/M ({ann_gross_eur:,.2f} EUR/J) · {freq}</div>"
            f"<div><b>Nächster Zahltag:</b> {next_pay}</div>"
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
        broker_in.setEditable(True)
        for b in self.db.get_brokers():
            broker_in.addItem(b["name"])
        for extra_broker in ("Interne Box", "Donovia Broker"):
            if broker_in.findText(extra_broker) < 0:
                broker_in.addItem(extra_broker)
        broker_in.setCurrentText(row["broker"])

        depot_in = QComboBox()
        depot_in.setEditable(True)
        depot_names = ["Interne Box", "Donovia Depot", "Scalable Depot", "ING Depot"]
        if hasattr(self.db, "get_depots"):
            for d in self.db.get_depots():
                d_name = str(_safe_get(d, "name", "") or "").strip()
                if d_name and d_name not in depot_names:
                    depot_names.append(d_name)
        depot_in.addItems(depot_names)

        cur_depot, _ = _resolve_depot_pair(row)
        if cur_depot:
            depot_in.setCurrentText(cur_depot)

        desc_in = QLineEdit(row["description"] or "")

        form.addRow("Stückzahl:", shares_in)
        form.addRow("Kaufkurs:", buy_in)
        form.addRow("Akt. Kurs:", price_in)
        form.addRow("Rendite %:", yield_in)
        form.addRow("Rhythmus:", freq_in)
        form.addRow("Broker / Bereich:", broker_in)
        form.addRow("Depot / Box:", depot_in)
        form.addRow("Info / Notiz:", desc_in)

        btns = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        btns.accepted.connect(dlg.accept)
        btns.rejected.connect(dlg.reject)
        form.addRow(btns)

        if dlg.exec() == QDialog.DialogCode.Accepted:
            chosen_broker = broker_in.currentText().strip() or "Interne Box"
            chosen_depot = depot_in.currentText().strip() or "Interne Box"
            if hasattr(self.db, "ensure_depot_and_broker"):
                chosen_depot, chosen_broker = self.db.ensure_depot_and_broker(
                    chosen_depot, chosen_broker, depot_type="Interne Box"
                )

            data = dict(row)
            data.update(
                {
                    "shares": float(shares_in.value()),
                    "avg_buy_price": float(buy_in.value()),
                    "price": float(price_in.value()),
                    "yield_pct": float(yield_in.value()),
                    "frequency": freq_in.currentText(),
                    "broker": chosen_broker,
                    "depot_name": chosen_depot,
                    "description": desc_in.text().strip(),
                    "in_portfolio": 1,
                }
            )
            self.db.update_asset(asset_id, data)
            self.refresh()
            self._select_depot_in_filter(chosen_depot, chosen_broker)
            self.refresh()
            self.data_changed.emit()

    def _remove_from_portfolio(self):
        asset_id, _ = self._selected_id_and_row()
        if asset_id is None:
            return
        self.db.set_portfolio_status(asset_id, 0)
        self.refresh()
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
            self.refresh()
            self.data_changed.emit()
