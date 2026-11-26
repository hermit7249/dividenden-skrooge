import ast
import operator
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)
from core.finance import (
    calc_averaging_down,
    calc_compound_savings,
    calc_dividend_yield_pct,
    calc_net_dividend_eur,
)

_SAFE_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}


def _eval_math_expr(expr: str) -> float:
    cleaned = expr.strip().replace(",", ".")
    if not cleaned:
        return 0.0
    node = ast.parse(cleaned, mode="eval")

    def _visit(n):
        if isinstance(n, ast.Expression):
            return _visit(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return float(n.value)
        if isinstance(n, ast.BinOp) and type(n.op) in _SAFE_OPS:
            return _SAFE_OPS[type(n.op)](_visit(n.left), _visit(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in _SAFE_OPS:
            return _SAFE_OPS[type(n.op)](_visit(n.operand))
        raise ValueError("Ungültiger Ausdruck")

    return float(_visit(node))


class CalculatorWindow(QDialog):
    """Kleines KCalc-ähnliches Taschenrechner-Fenster mit Tab 'Formeln'."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Wirtschafts-Rechner & Formeln")
        self.setWindowFlags(Qt.WindowType.Window)
        self.resize(420, 480)
        self._build_ui()

    def _build_ui(self):
        root = QVBoxLayout(self)
        tabs = QTabWidget()
        root.addWidget(tabs)

        tabs.addTab(self._build_kcalc_tab(), "Taschenrechner")
        tabs.addTab(self._build_formulas_tab(), "Formeln")

    def _build_kcalc_tab(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)

        self.display = QLineEdit("0")
        self.display.setAlignment(Qt.AlignmentFlag.AlignRight)
        font = QFont()
        font.setPointSize(16)
        font.setBold(True)
        self.display.setFont(font)
        self.display.setMinimumHeight(44)
        self.display.returnPressed.connect(self._calc_equals)
        lay.addWidget(self.display)

        self.status_lbl = QLabel("Tastatur oder Tasten nutzen – Enter berechnet")
        lay.addWidget(self.status_lbl)

        grid = QGridLayout()
        buttons = [
            ("C", 0, 0),
            ("⌫", 0, 1),
            ("(", 0, 2),
            (")", 0, 3),
            ("7", 1, 0),
            ("8", 1, 1),
            ("9", 1, 2),
            ("/", 1, 3),
            ("4", 2, 0),
            ("5", 2, 1),
            ("6", 2, 2),
            ("*", 2, 3),
            ("1", 3, 0),
            ("2", 3, 1),
            ("3", 3, 2),
            ("-", 3, 3),
            ("0", 4, 0),
            (",", 4, 1),
            ("=", 4, 2),
            ("+", 4, 3),
        ]
        for label, r, c in buttons:
            btn = QPushButton(label)
            btn.setMinimumHeight(40)
            if label == "C":
                btn.clicked.connect(self._clear_display)
            elif label == "⌫":
                btn.clicked.connect(self._backspace)
            elif label == "=":
                btn.clicked.connect(self._calc_equals)
            else:
                btn.clicked.connect(lambda checked=False, ch=label: self._append_token(ch))
            grid.addWidget(btn, r, c)

        lay.addLayout(grid)

        fin_row = QHBoxLayout()
        btn_tax = QPushButton("-26,375% Steuer")
        btn_tax.clicked.connect(self._apply_tax_deduction)
        btn_vat = QPushButton("+19% MwSt.")
        btn_vat.clicked.connect(lambda: self._apply_pct_factor(1.19))
        fin_row.addWidget(btn_tax)
        fin_row.addWidget(btn_vat)
        lay.addLayout(fin_row)

        return page

    def _build_formulas_tab(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)

        # Formel 1: Dividendenrendite
        g1 = QGroupBox("Dividendenrendite (%)")
        f1 = QFormLayout(g1)
        self.f_div_yr = QDoubleSpinBox()
        self.f_div_yr.setRange(0.0, 1_000_000.0)
        self.f_div_yr.setValue(4.80)
        self.f_price = QDoubleSpinBox()
        self.f_price.setRange(0.01, 1_000_000.0)
        self.f_price.setValue(100.0)
        self.res_yld = QLabel("4.80 %")
        btn_use_yld = QPushButton("In Rechner übernehmen")
        btn_use_yld.clicked.connect(lambda: self._send_to_calc(self._current_yield()))
        f1.addRow("Dividende / Jahr:", self.f_div_yr)
        f1.addRow("Kurs / Einstand:", self.f_price)
        f1.addRow("Rendite:", self.res_yld)
        f1.addRow("", btn_use_yld)
        lay.addWidget(g1)

        # Formel 2: Netto-Dividende (FX + Steuer)
        g2 = QGroupBox("Netto-Dividende (EUR)")
        f2 = QFormLayout(g2)
        self.f_gross = QDoubleSpinBox()
        self.f_gross.setRange(0.0, 1_000_000.0)
        self.f_gross.setValue(100.0)
        self.f_fx = QDoubleSpinBox()
        self.f_fx.setDecimals(4)
        self.f_fx.setRange(0.0001, 100.0)
        self.f_fx.setValue(0.92)
        self.f_tax = QDoubleSpinBox()
        self.f_tax.setDecimals(3)
        self.f_tax.setRange(0.0, 100.0)
        self.f_tax.setValue(26.375)
        self.res_net = QLabel("67.74 EUR")
        btn_use_net = QPushButton("In Rechner übernehmen")
        btn_use_net.clicked.connect(lambda: self._send_to_calc(self._current_net()["net_eur"]))
        f2.addRow("Brutto:", self.f_gross)
        f2.addRow("FX -> EUR:", self.f_fx)
        f2.addRow("Steuer (%):", self.f_tax)
        f2.addRow("Netto EUR:", self.res_net)
        f2.addRow("", btn_use_net)
        lay.addWidget(g2)

        # Formel 3: Sparplan
        g3 = QGroupBox("Sparplan-Endwert (EUR)")
        f3 = QFormLayout(g3)
        self.f_start = QDoubleSpinBox()
        self.f_start.setRange(0.0, 10_000_000.0)
        self.f_start.setValue(2000.0)
        self.f_monthly = QDoubleSpinBox()
        self.f_monthly.setRange(0.0, 100_000.0)
        self.f_monthly.setValue(200.0)
        self.f_rate = QDoubleSpinBox()
        self.f_rate.setRange(0.0, 100.0)
        self.f_rate.setValue(6.0)
        self.f_years = QSpinBox()
        self.f_years.setRange(1, 60)
        self.f_years.setValue(10)
        self.res_sav = QLabel("0.00 EUR")
        btn_use_sav = QPushButton("In Rechner übernehmen")
        btn_use_sav.clicked.connect(lambda: self._send_to_calc(self._current_sav()["final_value"]))
        f3.addRow("Startkapital:", self.f_start)
        f3.addRow("Sparrate / Monat:", self.f_monthly)
        f3.addRow("Zins / Rendite (%):", self.f_rate)
        f3.addRow("Jahre:", self.f_years)
        f3.addRow("Endwert:", self.res_sav)
        f3.addRow("", btn_use_sav)
        lay.addWidget(g3)

        # Formel 4: Nachkauf Ø-Kurs
        g4 = QGroupBox("Nachkauf Durchschnittskurs (EUR)")
        f4 = QFormLayout(g4)
        self.f_s1 = QDoubleSpinBox()
        self.f_s1.setRange(0.0, 1_000_000.0)
        self.f_s1.setValue(20.0)
        self.f_p1 = QDoubleSpinBox()
        self.f_p1.setRange(0.0, 1_000_000.0)
        self.f_p1.setValue(50.0)
        self.f_s2 = QDoubleSpinBox()
        self.f_s2.setRange(0.0, 1_000_000.0)
        self.f_s2.setValue(10.0)
        self.f_p2 = QDoubleSpinBox()
        self.f_p2.setRange(0.0, 1_000_000.0)
        self.f_p2.setValue(44.0)
        self.res_avg = QLabel("48.00 EUR")
        btn_use_avg = QPushButton("In Rechner übernehmen")
        btn_use_avg.clicked.connect(lambda: self._send_to_calc(self._current_avg()["avg_price"]))
        f4.addRow("Alt-Stück:", self.f_s1)
        f4.addRow("Alt-Kurs:", self.f_p1)
        f4.addRow("Neu-Stück:", self.f_s2)
        f4.addRow("Neu-Kurs:", self.f_p2)
        f4.addRow("Neuer Ø-Kurs:", self.res_avg)
        f4.addRow("", btn_use_avg)
        lay.addWidget(g4)

        for sb in (
            self.f_div_yr,
            self.f_price,
            self.f_gross,
            self.f_fx,
            self.f_tax,
            self.f_start,
            self.f_monthly,
            self.f_rate,
            self.f_s1,
            self.f_p1,
            self.f_s2,
            self.f_p2,
        ):
            sb.valueChanged.connect(self._update_formulas)
        self.f_years.valueChanged.connect(self._update_formulas)
        self._update_formulas()
        return page

    def _current_yield(self) -> float:
        return calc_dividend_yield_pct(self.f_div_yr.value(), self.f_price.value())

    def _current_net(self) -> dict[str, float]:
        return calc_net_dividend_eur(self.f_gross.value(), self.f_fx.value(), self.f_tax.value())

    def _current_sav(self) -> dict[str, float]:
        return calc_compound_savings(
            self.f_start.value(), self.f_monthly.value(), self.f_rate.value(), self.f_years.value()
        )

    def _current_avg(self) -> dict[str, float]:
        return calc_averaging_down(
            self.f_s1.value(), self.f_p1.value(), self.f_s2.value(), self.f_p2.value()
        )

    def _update_formulas(self):
        self.res_yld.setText(f"<b>{self._current_yield():.2f} %</b>")
        net = self._current_net()
        self.res_net.setText(f"<b>{net['net_eur']:.2f} EUR</b> (Brutto: {net['gross_eur']:.2f} EUR)")
        sav = self._current_sav()
        self.res_sav.setText(f"<b>{sav['final_value']:,.2f} EUR</b> (Gewinn: +{sav['gain']:,.2f} EUR)")
        avg = self._current_avg()
        self.res_avg.setText(f"<b>{avg['avg_price']:.2f} EUR</b> ({avg['total_shares']:.3f} Stk.)")

    def _send_to_calc(self, value: float):
        self.display.setText(f"{value:.4f}".rstrip("0").rstrip("."))
        self.status_lbl.setText("Wert aus Formeln übernommen")

    def _clear_display(self):
        self.display.setText("0")
        self.status_lbl.setText("Gelöscht")

    def _backspace(self):
        cur = self.display.text()
        self.display.setText(cur[:-1] if len(cur) > 1 else "0")

    def _append_token(self, token: str):
        cur = self.display.text()
        if cur == "0" and token not in (".", ",", ")", "+", "-", "*", "/"):
            self.display.setText(token)
        else:
            self.display.setText(cur + token)

    def _calc_equals(self):
        try:
            val = _eval_math_expr(self.display.text())
            self.display.setText(f"{val:.4f}".rstrip("0").rstrip("."))
            self.status_lbl.setText("Berechnet")
        except Exception:
            self.status_lbl.setText("Ausdruck konnte nicht berechnet werden")

    def _apply_pct_factor(self, factor: float):
        try:
            val = _eval_math_expr(self.display.text()) * factor
            self.display.setText(f"{val:.4f}".rstrip("0").rstrip("."))
        except Exception:
            self.status_lbl.setText("Ungültiger Wert")

    def _apply_tax_deduction(self):
        self._apply_pct_factor(1.0 - 0.26375)
