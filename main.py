import os
import sys
from pathlib import Path

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QAction, QIcon, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QDockWidget,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QScrollBar,
    QSizePolicy,
    QStatusBar,
    QTabWidget,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from core.data_feeds import fetch_quote_from_source
from core.theme import detect_theme_info
from db.database import Database
from ui.views.analytics_view import AnalyticsView
from ui.views.calendar_view import CalendarView
from ui.views.dashboard_view import DashboardView
from ui.views.dividends_view import DividendsView
from ui.views.finder_view import FinderView
from ui.views.news_view import NewsView
from ui.views.portfolio_view import PortfolioView
from ui.views.settings_view import SettingsView
from ui.widgets.calc_dialog import CalculatorWindow
from ui.widgets.sidebar_info_dock import SidebarInfoDock


def _apply_app_icon(app: QApplication) -> None:
    base_dir = Path(__file__).resolve().parent
    local_icon = base_dir / "assets/icons/de.nbxhome.divipulse.svg"
    flatpak_icon = Path("/app/share/icons/hicolor/scalable/apps/de.nbxhome.divipulse.svg")

    icon_path = local_icon if local_icon.exists() else flatpak_icon
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))


def _sync_portfolio_quotes_now(db, on_done=None) -> int:
    settings = db.get_settings() if hasattr(db, "get_settings") else {}
    source = str(settings.get("data_source") or "Yahoo Finance").strip()
    eodhd_key = str(settings.get("eodhd_api_key") or "").strip()

    if source == "Manuell / CSV":
        return 0
    if source == "eodhd.com" and not eodhd_key:
        return 0

    updated = 0
    for row in db.get_assets(only_portfolio=True):
        quote_res = fetch_quote_from_source(source, row["ticker"], eodhd_key=eodhd_key)
        if quote_res and float(quote_res.get("price") or 0.0) > 0:
            data = dict(row)
            data["price"] = float(quote_res["price"])
            db.update_asset(int(row["id"]), data)
            updated += 1

    if updated > 0 and callable(on_done):
        on_done()
    return updated


def _setup_auto_sync(app, db, on_done=None) -> QTimer | None:
    settings = db.get_settings() if hasattr(db, "get_settings") else {}
    mode = str(settings.get("auto_sync") or "Manuell").strip()

    def _run_sync():
        _sync_portfolio_quotes_now(db, on_done=on_done)

    timer: QTimer | None = None

    if mode == "Beim Start":
        QTimer.singleShot(800, _run_sync)
    elif mode == "Alle 6 Stunden":
        QTimer.singleShot(800, _run_sync)
        timer = QTimer(app)
        timer.setInterval(6 * 60 * 60 * 1000)  # 6 Stunden in Millisekunden
        timer.timeout.connect(_run_sync)
        timer.start()

    return timer


def _configure_kde_environment():
    if not os.environ.get("XDG_CURRENT_DESKTOP"):
        os.environ["XDG_CURRENT_DESKTOP"] = "KDE"
    if not QIcon.themeName() or QIcon.themeName().lower() == "gnome":
        for candidate in ("breeze-dark", "breeze", "Adwaita", "hicolor"):
            QIcon.setThemeName(candidate)
            if QIcon.hasThemeIcon("view-refresh"):
                break


class DividendSkroogeWindow(QMainWindow):
    def __init__(self, db: Database, theme_info: dict):
        super().__init__()
        self.db = db
        self.theme_info = theme_info
        self._calc_window: CalculatorWindow | None = None
        self._filtered_widgets: set[int] = set()
        self.setWindowTitle("Dividendenmanager (Skrooge-Stil / Fedora KDE + Kvantum)")
        self.resize(1380, 880)

        self._setup_top_menu_bar()
        self.addToolBarBreak()
        self._setup_toolbar()
        self._setup_nav_dock()
        self._setup_sidebar_info_dock()
        self._setup_central_tabs()
        self._setup_statusbar()

        self._suppress_stray_hcontainers()
        QTimer.singleShot(0, self._suppress_stray_hcontainers)
        QTimer.singleShot(150, self._suppress_stray_hcontainers)

    def _is_stray_widget(self, w) -> bool:
        if isinstance(w, QScrollBar):
            parent = w.parentWidget()
            if parent is not None and parent.objectName() == "qt_scrollarea_hcontainer":
                if parent.width() < 80 or parent.y() < 0:
                    return True
            if w.x() < 20 and w.y() < 20 and w.width() < 80:
                return True
        if isinstance(w, QListWidget) and w is not getattr(self, "nav_list", None):
            if not w.isVisible() or (w.width() < 30 or w.height() < 30):
                if not w.hasFocus():
                    return True
        return False

    def _hide_stray_widget(self, w):
        if w is None:
            return
        w.hide()
        w.setVisible(False)
        w.resize(0, 0)
        w.setMaximumSize(0, 0)
        wid = id(w)
        if wid not in self._filtered_widgets:
            self._filtered_widgets.add(wid)
            w.installEventFilter(self)

    def _suppress_stray_hcontainers(self):
        for sb in self.findChildren(QScrollBar):
            if self._is_stray_widget(sb):
                parent = sb.parentWidget()
                self._hide_stray_widget(sb)
                if parent is not None and parent.objectName() == "qt_scrollarea_hcontainer":
                    self._hide_stray_widget(parent)

        for lw in self.findChildren(QListWidget):
            if self._is_stray_widget(lw):
                self._hide_stray_widget(lw)

        for _, view in getattr(self, "pages", []):
            in_tab_widget = any(self.tabs.widget(i) is view for i in range(self.tabs.count()))
            if not in_tab_widget and view.parentWidget() is self:
                view.hide()

    def eventFilter(self, watched, event):
        if event.type() in (
            QEvent.Type.Show,
            QEvent.Type.Resize,
            QEvent.Type.Move,
            QEvent.Type.LayoutRequest,
        ):
            if isinstance(watched, QScrollBar) and self._is_stray_widget(watched):
                self._hide_stray_widget(watched)
                parent = watched.parentWidget()
                if parent is not None and parent.objectName() == "qt_scrollarea_hcontainer":
                    self._hide_stray_widget(parent)
                return True

            if (
                isinstance(watched, QWidget)
                and watched.objectName() == "qt_scrollarea_hcontainer"
                and (watched.width() < 80 or watched.y() < 0)
            ):
                self._hide_stray_widget(watched)
                return True

            if isinstance(watched, QListWidget) and self._is_stray_widget(watched):
                self._hide_stray_widget(watched)
                return True

        return super().eventFilter(watched, event)

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self._suppress_stray_hcontainers)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        QTimer.singleShot(0, self._suppress_stray_hcontainers)

    def _create_calc_action(self) -> QAction:
        action = QAction(QIcon.fromTheme("accessories-calculator"), "Rechner", self)
        action.setShortcut(QKeySequence("Ctrl+K"))
        action.setToolTip("Wirtschafts-Rechner & Formeln öffnen (Strg+K)")
        action.triggered.connect(self._open_calculator)
        return action

    def _open_calculator(self):
        if self._calc_window is None:
            self._calc_window = CalculatorWindow(self)
        self._calc_window.show()
        self._calc_window.raise_()
        self._calc_window.activateWindow()

    def _setup_top_menu_bar(self):
        menu_tb = QToolBar("Menüleiste", self)
        menu_tb.setObjectName("TopMenuToolBar")
        menu_tb.setMovable(False)
        menu_tb.setFloatable(False)
        menu_tb.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, menu_tb)

        def _make_menu_button(text: str, menu: QMenu) -> QToolButton:
            btn = QToolButton(menu_tb)
            btn.setText(text)
            btn.setMenu(menu)
            btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
            btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)
            btn.setMinimumWidth(85)
            return btn

        # 1. Datei
        m_file = QMenu(self)
        act_reload = QAction(QIcon.fromTheme("view-refresh"), "Alle Ansichten aktualisieren", self)
        act_reload.triggered.connect(self.refresh_all)
        m_file.addAction(act_reload)

        act_quit = QAction(QIcon.fromTheme("application-exit"), "Beenden", self)
        act_quit.triggered.connect(self.close)
        m_file.addAction(act_quit)
        menu_tb.addWidget(_make_menu_button("Datei", m_file))

        # 2. Ansicht
        m_view = QMenu(self)
        titles = [
            "Dashboard",
            "Aktien & ETFs finden",
            "Portfolio",
            "Dividenden",
            "News",
            "Kalender",
            "Analyse",
            "Einstellungen",
        ]
        for idx, t in enumerate(titles):
            act = QAction(t, self)
            act.triggered.connect(lambda _=False, i=idx: self.open_or_focus_tab(i))
            m_view.addAction(act)
        menu_tb.addWidget(_make_menu_button("Ansicht", m_view))

        # 3. Werkzeuge
        m_tools = QMenu(self)
        if not hasattr(self, "calc_action"):
            self.calc_action = self._create_calc_action()
        m_tools.addAction(self.calc_action)
        menu_tb.addWidget(_make_menu_button("Werkzeuge", m_tools))

    def _setup_toolbar(self):
        tb = QToolBar("Hauptwerkzeugleiste", self)
        tb.setObjectName("MainToolbar")
        tb.setMovable(True)
        tb.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, tb)

        for label, icon_name, tab_idx in [
            ("Aktien & ETFs suchen", "edit-find", 1),
            ("Dividenden", "view-bank-account", 3),
            ("News", "internet-news-reader", 4),
            ("Kalender", "view-calendar", 5),
            ("Analyse", "office-chart-bar", 6),
        ]:
            act = QAction(QIcon.fromTheme(icon_name), label, self)
            act.triggered.connect(lambda _=False, i=tab_idx: self.open_or_focus_tab(i))
            tb.addAction(act)

        tb.addSeparator()
        if not hasattr(self, "calc_action"):
            self.calc_action = self._create_calc_action()
        tb.addAction(self.calc_action)

        act_refresh = QAction(QIcon.fromTheme("view-refresh"), "Aktualisieren", self)
        act_refresh.triggered.connect(self.refresh_all)
        tb.addAction(act_refresh)

        tb.addSeparator()
        act_settings = QAction(QIcon.fromTheme("configure"), "Einstellungen", self)
        act_settings.triggered.connect(lambda: self.open_or_focus_tab(7))
        tb.addAction(act_settings)

    def _setup_nav_dock(self):
        self.nav_dock = QDockWidget("Navigation", self)
        self.nav_dock.setObjectName("NavDock")
        self.nav_dock.setAllowedAreas(
            Qt.DockWidgetArea.LeftDockWidgetArea | Qt.DockWidgetArea.RightDockWidgetArea
        )
        self.nav_dock.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetMovable
            | QDockWidget.DockWidgetFeature.DockWidgetClosable
        )

        nav_container = QWidget()
        nav_layout = QVBoxLayout(nav_container)
        nav_layout.setContentsMargins(4, 4, 4, 4)

        self.nav_list = QListWidget()
        nav_items = [
            ("Dashboard", "dashboard-show"),
            ("Aktien & ETFs finden", "edit-find"),
            ("Portfolio", "folder-favorites"),
            ("Dividenden", "view-financial-list"),
            ("News", "internet-news-reader"),
            ("Kalender", "view-calendar"),
            ("Analyse", "office-chart-area"),
            ("Einstellungen", "configure"),
        ]
        for title, icon_name in nav_items:
            item = QListWidgetItem(title)
            icon = QIcon.fromTheme(icon_name)
            if not icon.isNull():
                item.setIcon(icon)
            self.nav_list.addItem(item)

        self.nav_list.setCurrentRow(0)
        self.nav_list.itemClicked.connect(
            lambda item: self.open_or_focus_tab(self.nav_list.row(item))
        )

        nav_layout.addWidget(self.nav_list)
        self.nav_dock.setWidget(nav_container)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.nav_dock)

    def _setup_sidebar_info_dock(self):
        self.info_dock = QDockWidget("Währungen & Länder", self)
        self.info_dock.setObjectName("SidebarInfoDock")
        self.info_dock.setAllowedAreas(
            Qt.DockWidgetArea.LeftDockWidgetArea
            | Qt.DockWidgetArea.RightDockWidgetArea
            | Qt.DockWidgetArea.BottomDockWidgetArea
        )
        self.info_dock.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetMovable
            | QDockWidget.DockWidgetFeature.DockWidgetClosable
            | QDockWidget.DockWidgetFeature.DockWidgetFloatable
        )
        self.sidebar_info = SidebarInfoDock(self.db, self)
        self.info_dock.setWidget(self.sidebar_info)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.info_dock)
        self.splitDockWidget(self.nav_dock, self.info_dock, Qt.Orientation.Vertical)

    def _setup_central_tabs(self):
        self.tabs = QTabWidget()
        self.tabs.setTabsClosable(True)
        self.tabs.setMovable(True)
        self.tabs.tabCloseRequested.connect(self._close_tab)
        self.setCentralWidget(self.tabs)

        self.dashboard_view = DashboardView(self.db, None)
        self.finder_view = FinderView(self.db, None)
        self.portfolio_view = PortfolioView(self.db, None)
        self.dividends_view = DividendsView(self.db, None)
        self.news_view = NewsView(self.db, None)
        self.calendar_view = CalendarView(self.db, None)
        self.analytics_view = AnalyticsView(self.db, None)
        self.settings_view = SettingsView(self.db, self.theme_info, None)

        for view in (
            self.finder_view,
            self.portfolio_view,
            self.dividends_view,
            self.news_view,
            self.settings_view,
        ):
            view.data_changed.connect(self.refresh_all)

        self.pages = [
            ("Dashboard", self.dashboard_view),
            ("Aktien & ETFs finden", self.finder_view),
            ("Portfolio", self.portfolio_view),
            ("Dividenden", self.dividends_view),
            ("News", self.news_view),
            ("Kalender", self.calendar_view),
            ("Analyse", self.analytics_view),
            ("Einstellungen", self.settings_view),
        ]

        self.open_or_focus_tab(0)
        self.open_or_focus_tab(3)

    def _setup_statusbar(self):
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self._update_status_text()

    def _update_status_text(self):
        kv_text = (
            "Kvantum erkannt"
            if self.theme_info["is_kvantum"]
            else f"Style: {self.theme_info['style_name']}"
        )
        net_sum = sum(
            float(d["net_eur"]) for d in self.db.get_dividends() if d["status"] == "Erhalten"
        )
        self.status_bar.showMessage(
            f"DB: {self.db.db_path}  |  Erhalten (Netto): {net_sum:,.2f} EUR  |  Design: {kv_text}"
        )

    def open_or_focus_tab(self, page_index: int):
        if page_index < 0 or page_index >= len(self.pages):
            return
        title, widget = self.pages[page_index]
        for i in range(self.tabs.count()):
            if self.tabs.widget(i) is widget:
                self.tabs.setCurrentIndex(i)
                self.nav_list.setCurrentRow(page_index)
                return
        widget.setParent(self.tabs)
        widget.show()
        idx = self.tabs.addTab(widget, title)
        self.tabs.setCurrentIndex(idx)
        self.nav_list.setCurrentRow(page_index)

    def _close_tab(self, index: int):
        if self.tabs.count() > 1:
            self.tabs.removeTab(index)

    def refresh_all(self):
        self.dashboard_view.refresh()
        self.finder_view.refresh()
        self.portfolio_view.refresh()
        self.dividends_view.refresh()
        self.news_view.refresh()
        self.calendar_view.refresh()
        self.analytics_view.refresh()
        self.sidebar_info.refresh()
        self._update_status_text()
        self._suppress_stray_hcontainers()


def main():
    app = QApplication(sys.argv)
    _apply_app_icon(app)
    app.setApplicationName("Dividendenmanager")
    _configure_kde_environment()
    theme_info = detect_theme_info(app)
    db = Database()
    win = DividendSkroogeWindow(db, theme_info)
    win.show()

    auto_sync_timer = _setup_auto_sync(app, db, on_done=win.refresh_all)

    exit_code = app.exec()
    if auto_sync_timer is not None:
        auto_sync_timer.stop()
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
