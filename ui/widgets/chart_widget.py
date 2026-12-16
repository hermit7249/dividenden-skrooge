from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from matplotlib.patches import Patch
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QVBoxLayout, QWidget


class ThemeChartWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.figure = Figure(figsize=(6, 3.0), dpi=100)
        self.canvas = FigureCanvas(self.figure)
        self.canvas.setStyleSheet("background: transparent;")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.canvas)

    def _palette_colors(self) -> dict:
        pal = self.palette()
        bg_col = pal.color(QPalette.ColorRole.Window)
        panel_col = pal.color(QPalette.ColorRole.Base)
        fg_col = pal.color(QPalette.ColorRole.WindowText)
        accent_col = pal.color(QPalette.ColorRole.Highlight)
        grid_col = pal.color(QPalette.ColorRole.Mid)

        # Falls der Hintergrund dunkel ist, aber WindowText zufällig dunkel ausfällt, auf hellen Text wechseln
        if bg_col.lightness() < 128 and fg_col.lightness() < 128:
            fg_col = QColor("#EAEAEA")

        return {
            "bg": bg_col.name(),
            "panel": panel_col.name(),
            "fg": fg_col.name(),
            "accent": accent_col.name(),
            "grid": grid_col.name(),
        }

    def plot_bar(
        self,
        title: str,
        labels: list[str],
        values: list[float],
        y_label: str = "EUR",
        statuses: list[str] | None = None,
    ):
        c = self._palette_colors()
        self.figure.clear()
        self.figure.patch.set_facecolor(c["bg"])
        ax = self.figure.add_subplot(111)
        ax.set_facecolor(c["panel"])

        green_col = "#2e7d32"
        blue_col = "#42a5f5"

        if statuses and len(statuses) == len(values):
            colors = [
                green_col if str(s).lower().startswith("erh") else blue_col
                for s in statuses
            ]
        else:
            colors = [green_col if v > 0 else blue_col for v in values]

        ax.bar(labels, values, color=colors, alpha=0.9)
        ax.set_title(title, color=c["fg"], fontsize=10, fontweight="bold")
        ax.set_ylabel(y_label, color=c["fg"], fontsize=9)
        ax.tick_params(colors=c["fg"], labelsize=8)
        ax.grid(axis="y", color=c["grid"], linestyle="--", alpha=0.45)

        legend_handles = [
            Patch(facecolor=green_col, label="Grün: Erhalten"),
            Patch(facecolor=blue_col, label="Blau: Geplant"),
        ]
        leg = ax.legend(
            handles=legend_handles,
            loc="upper right",
            fontsize=8,
            facecolor=c["bg"],
            edgecolor=c["grid"],
            framealpha=0.9,
        )
        for txt in leg.get_texts():
            txt.set_color(c["fg"])

        for spine in ax.spines.values():
            spine.set_color(c["grid"])
        self.figure.tight_layout()
        self.canvas.draw()

    def plot_line(self, title: str, labels: list[str], values: list[float], y_label: str = "EUR"):
        c = self._palette_colors()
        self.figure.clear()
        self.figure.patch.set_facecolor(c["bg"])
        ax = self.figure.add_subplot(111)
        ax.set_facecolor(c["panel"])
        ax.plot(labels, values, marker="o", linewidth=2.0, color=c["accent"])
        ax.set_title(title, color=c["fg"], fontsize=10, fontweight="bold")
        ax.set_ylabel(y_label, color=c["fg"], fontsize=9)
        ax.tick_params(colors=c["fg"], labelsize=8)
        ax.grid(True, color=c["grid"], linestyle="--", alpha=0.45)
        for spine in ax.spines.values():
            spine.set_color(c["grid"])
        self.figure.tight_layout()
        self.canvas.draw()

    def plot_pie(self, title: str, labels: list[str], values: list[float]):
        c = self._palette_colors()
        self.figure.clear()
        self.figure.patch.set_facecolor(c["bg"])
        ax = self.figure.add_subplot(111)
        ax.set_facecolor(c["bg"])
        if not values or sum(values) <= 0:
            ax.text(0.5, 0.5, "Keine Daten", ha="center", va="center", color=c["fg"])
        else:
            _, _, autotexts = ax.pie(
                values,
                labels=labels,
                autopct="%1.1f%%",
                startangle=140,
                textprops={"color": c["fg"], "fontsize": 8},
            )
            for at in autotexts:
                at.set_color(c["fg"])
                at.set_fontsize(8)
        ax.set_title(title, color=c["fg"], fontsize=10, fontweight="bold")
        self.figure.tight_layout()
        self.canvas.draw()
