import os
from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

IS_FLATPAK = bool(os.environ.get("FLATPAK_ID")) or os.path.exists("/.flatpak-info")

try:
    if IS_FLATPAK:
        raise ImportError("Deaktiviert im Flatpak-Betrieb")
    from PySide6.QtWebEngineWidgets import QWebEngineView
    HAS_WEBENGINE = True
except ImportError:
    QWebEngineView = None
    HAS_WEBENGINE = False


class NewsView(QWidget):
    data_changed = Signal()

    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self._sources = []
        self.web_view = None
        self._build_ui()
        self.refresh()

    def _build_ui(self):
        layout = QVBoxLayout(self)

        top_bar = QHBoxLayout()
        self.url_bar = QLineEdit()
        self.url_bar.setPlaceholderText("URL der ausgewählten News-Seite...")
        self.url_bar.returnPressed.connect(self._open_current_url)

        self.btn_open_ext = QPushButton("Im Browser öffnen")
        self.btn_open_ext.clicked.connect(self._open_external_browser)

        self.btn_load_emb = QPushButton(
            "Hier laden" if HAS_WEBENGINE else "Im Browser laden"
        )
        self.btn_load_emb.clicked.connect(self._open_current_url)

        top_bar.addWidget(QLabel("<b>News-Seiten:</b>"))
        top_bar.addWidget(self.url_bar, stretch=1)
        top_bar.addWidget(self.btn_load_emb)
        top_bar.addWidget(self.btn_open_ext)
        layout.addLayout(top_bar)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        layout.addWidget(splitter, stretch=1)

        left_w = QWidget()
        left_lay = QVBoxLayout(left_w)
        left_lay.setContentsMargins(0, 0, 0, 0)

        self.source_list = QListWidget()
        self.source_list.currentRowChanged.connect(self._on_source_selected)
        self.source_list.itemDoubleClicked.connect(
            lambda _item: self._open_current_url()
        )
        left_lay.addWidget(self.source_list, stretch=1)

        btn_row = QHBoxLayout()
        btn_up = QPushButton("▲ Hoch")
        btn_down = QPushButton("▼ Runter")
        btn_del = QPushButton("Löschen")

        btn_up.clicked.connect(lambda: self._move_source(-1))
        btn_down.clicked.connect(lambda: self._move_source(1))
        btn_del.clicked.connect(self._delete_source)

        btn_row.addWidget(btn_up)
        btn_row.addWidget(btn_down)
        btn_row.addWidget(btn_del)
        left_lay.addLayout(btn_row)

        self.name_in = QLineEdit()
        self.name_in.setPlaceholderText("Name (z.B. onvista / Börse Online)")

        self.url_in = QLineEdit()
        self.url_in.setPlaceholderText("https://...")

        btn_add = QPushButton("News-Seite einfügen")
        btn_add.clicked.connect(self._add_source)

        left_lay.addWidget(self.name_in)
        left_lay.addWidget(self.url_in)
        left_lay.addWidget(btn_add)

        splitter.addWidget(left_w)

        if HAS_WEBENGINE:
            self.web_view = QWebEngineView()
            self.web_view.urlChanged.connect(
                lambda qurl: self.url_bar.setText(qurl.toString())
            )
            splitter.addWidget(self.web_view)
        else:
            info_w = QWidget()
            info_lay = QVBoxLayout(info_w)
            reason = (
                "Die eingebettete Webansicht ist für einen stabilen Flatpak-Betrieb deaktiviert."
                if IS_FLATPAK
                else "PySide6-WebEngine ist nicht installiert (Fallback auf externen Browser)."
            )
            lbl = QLabel(
                "<b>News-Seiten werden im externen Browser geöffnet</b><br><br>"
                "Wähle links eine News-Seite und klicke auf "
                f"<b>Im Browser öffnen</b>.<br><br>{reason}"
            )
            lbl.setWordWrap(True)
            lbl.setAlignment(
                Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft
            )
            info_lay.addWidget(lbl)
            splitter.addWidget(info_w)

        splitter.setSizes([320, 960])

    def refresh(self):
        cur_row = self.source_list.currentRow()
        self._sources = list(self.db.get_news_sources())

        self.source_list.blockSignals(True)
        self.source_list.clear()

        for source in self._sources:
            self.source_list.addItem(
                f"{source['name']}  ({source['url']})"
            )

        self.source_list.blockSignals(False)

        if self._sources:
            target = (
                cur_row
                if 0 <= cur_row < len(self._sources)
                else 0
            )
            self.source_list.setCurrentRow(target)
            self._on_source_selected(target)

    def _on_source_selected(self, row: int):
        if 0 <= row < len(self._sources):
            url = self._sources[row]["url"]
            self.url_bar.setText(url)
            if self.web_view is not None:
                self.web_view.setUrl(QUrl(url))

    def _add_source(self):
        name = self.name_in.text().strip()
        url = self.url_in.text().strip()

        if not name or not url:
            QMessageBox.information(
                self,
                "Hinweis",
                "Bitte Name und URL angeben."
            )
            return

        if not url.startswith(("http://", "https://")):
            url = "https://" + url

        self.db.add_news_source(name, url)
        self.name_in.clear()
        self.url_in.clear()
        self.refresh()
        self.source_list.setCurrentRow(len(self._sources) - 1)

    def _move_source(self, delta: int):
        row = self.source_list.currentRow()
        target = row + delta

        if row < 0 or target < 0 or target >= len(self._sources):
            return

        id_a = int(self._sources[row]["id"])
        id_b = int(self._sources[target]["id"])

        self.db.swap_order("news_sources", id_a, id_b)
        self.refresh()
        self.source_list.setCurrentRow(target)

    def _delete_source(self):
        row = self.source_list.currentRow()

        if row < 0 or row >= len(self._sources):
            return

        src_id = int(self._sources[row]["id"])
        self.db.delete_news_source(src_id)
        self.refresh()

    def _open_current_url(self):
        url = self.url_bar.text().strip()

        if not url:
            return

        if not url.startswith(("http://", "https://")):
            url = "https://" + url
            self.url_bar.setText(url)

        if self.web_view is not None:
            self.web_view.setUrl(QUrl(url))
        else:
            self._open_external_browser()

    def _open_external_browser(self):
        url = self.url_bar.text().strip()

        if not url:
            return

        if not url.startswith(("http://", "https://")):
            url = "https://" + url

        QDesktopServices.openUrl(QUrl(url))
