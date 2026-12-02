from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QMenu,
    QPushButton,
    QTableWidget,
    QWidget,
)


def create_managed_table(headers: list[str]) -> QTableWidget:
    tbl = QTableWidget(0, len(headers))
    tbl.setHorizontalHeaderLabels(headers)
    tbl.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    tbl.setAlternatingRowColors(True)
    tbl.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
    tbl.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
    tbl.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    return tbl


class TableManagerBar(QWidget):
    edit_requested = Signal()
    delete_requested = Signal()
    move_up_requested = Signal()
    move_down_requested = Signal()
    move_transfer_requested = Signal()

    def __init__(
        self,
        table: QTableWidget,
        transfer_label: str = "Verschieben...",
        show_transfer: bool = True,
        parent=None,
    ):
        super().__init__(parent)
        self.table = table
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 2)

        self.btn_edit = QPushButton("Verwalten / Bearbeiten")
        self.btn_up = QPushButton("▲ Hoch")
        self.btn_down = QPushButton("▼ Runter")
        self.btn_transfer = QPushButton(transfer_label)
        self.btn_delete = QPushButton("Löschen")

        self.btn_edit.clicked.connect(self.edit_requested.emit)
        self.btn_up.clicked.connect(self.move_up_requested.emit)
        self.btn_down.clicked.connect(self.move_down_requested.emit)
        self.btn_transfer.clicked.connect(self.move_transfer_requested.emit)
        self.btn_delete.clicked.connect(self.delete_requested.emit)

        layout.addWidget(self.btn_edit)
        layout.addWidget(self.btn_up)
        layout.addWidget(self.btn_down)
        if show_transfer:
            layout.addWidget(self.btn_transfer)
        layout.addStretch()
        layout.addWidget(self.btn_delete)

        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._open_context_menu)
        self.table.doubleClicked.connect(lambda _idx: self.edit_requested.emit())

    def _open_context_menu(self, pos):
        menu = QMenu(self)
        for text, sig in [
            ("Verwalten / Bearbeiten", self.edit_requested),
            ("Nach oben verschieben", self.move_up_requested),
            ("Nach unten verschieben", self.move_down_requested),
        ]:
            act = QAction(text, self)
            act.triggered.connect(sig.emit)
            menu.addAction(act)

        if self.btn_transfer.parent() is not None:
            act_tr = QAction(self.btn_transfer.text(), self)
            act_tr.triggered.connect(self.move_transfer_requested.emit)
            menu.addAction(act_tr)

        menu.addSeparator()
        act_del = QAction("Eintrag löschen", self)
        act_del.triggered.connect(self.delete_requested.emit)
        menu.addAction(act_del)

        menu.exec(self.table.viewport().mapToGlobal(pos))
