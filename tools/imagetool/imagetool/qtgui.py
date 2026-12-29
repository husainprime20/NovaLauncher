"""Native desktop interface (PySide6/Qt) for the image tool.

Design notes
------------
* **Nothing blocks the window.** Every filesystem call runs on a single background
  worker (a serialised thread pool), so listings, debloat scans, backups and
  conversions never freeze the UI. Directory sizes are never computed implicitly:
  a listing reads one inode per entry, which is what keeps big `/system/app`
  trees instant.
* **Pages, not dialogs.** Browse / Debloat / Convert / Activity share one window;
  the sidebar switches between them.
* **Results are toasts, confirmations are dialogs.** Only destructive operations
  ask a question.
"""

from __future__ import annotations

import os
import sys

from PySide6.QtCore import QObject, QRunnable, QSize, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QFont, QKeySequence, QPalette
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QDialog, QFileDialog, QFrame, QGridLayout,
    QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QScrollArea,
    QSizePolicy, QStackedWidget, QTableWidget, QTableWidgetItem, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget,
)

from .container import ImageError
from .ext4 import Ext4Error
from .session import Session

IMAGE_FILTER = (
    "Disk images (*.vhd *.vhdx *.vdi *.img *.iso *.raw *.bin);;"
    "Virtual disks (*.vhd *.vhdx *.vdi);;"
    "Android images (*.img *.iso);;All files (*)"
)

APP_QSS = """
QWidget { background: #0A0C13; color: #E9EEF7; font-size: 13px;
          font-family: "Segoe UI", "Inter", system-ui, sans-serif; }
QMainWindow { background: #0A0C13; }
#header { background: #0C0F19; border-bottom: 1px solid #171D2B; }
#brand { font-size: 12px; font-weight: 700; letter-spacing: 6px; color: #F4F7FF; }
#brandSub { font-size: 10px; letter-spacing: 3px; color: #6C7A93; }
#card { background: #0E121D; border: 1px solid #19202F; border-radius: 14px; }
#cardTitle { color: #7C8AA3; font-size: 10px; letter-spacing: 2px; }
#pill { background: #101725; border: 1px solid #1E2739; border-radius: 9px;
        padding: 4px 10px; color: #9FB6D6; font-family: "Cascadia Mono", Consolas, monospace;
        font-size: 11px; }
#headline { font-size: 19px; font-weight: 600; color: #F4F7FF; }
#subtle { color: #7C8AA3; }
#metric { font-size: 17px; font-weight: 600; }
#empty { color: #55627A; font-size: 14px; }
QToolBar { background: #0C0F19; border: none; }
QToolButton { background: transparent; border: 1px solid transparent; border-radius: 9px;
              padding: 7px 12px; color: #C6D2E6; }
QToolButton:hover { background: #141B2B; border-color: #24304A; color: #FFFFFF; }
QToolButton:checked { background: #16203300; }
QPushButton { background: #131A28; border: 1px solid #212B40; border-radius: 10px;
              padding: 8px 14px; color: #DCE5F3; }
QPushButton:hover { background: #1A2233; border-color: #34456A; }
QPushButton:pressed { background: #0F1522; }
QPushButton:disabled { color: #4C5770; background: #0E131E; border-color: #171E2C; }
QPushButton#primary { background: #E4ECFA; border: none; color: #06080E; font-weight: 600; }
QPushButton#primary:hover { background: #FFFFFF; }
QPushButton#primary:disabled { background: #202839; color: #6C7A93; }
QPushButton#ghost { background: transparent; border-color: transparent; color: #9FB6D6; }
QPushButton#ghost:hover { background: #141B2B; border-color: #24304A; }
QPushButton#danger { color: #FF9E9E; border-color: #43222C; }
QPushButton#danger:hover { background: #241118; }
QLineEdit, QPlainTextEdit, QComboBox {
    background: #070A11; border: 1px solid #1B2334; border-radius: 10px; padding: 7px 10px;
    selection-background-color: #2C4270; color: #E9EEF7;
}
QLineEdit:focus, QPlainTextEdit:focus { border-color: #4B6BA3; }
QLineEdit#search { background: #0B0F19; }
QPlainTextEdit { font-family: "Cascadia Mono", Consolas, Menlo, monospace; font-size: 12px; }
QTableWidget, QTreeWidget, QListWidget {
    background: #070A11; border: 1px solid #151C29; border-radius: 12px;
    gridline-color: transparent; outline: none; alternate-background-color: #090D16;
}
QHeaderView::section { background: #0B0F19; color: #6C7A93; border: none;
    border-bottom: 1px solid #171E2C; padding: 8px 10px; font-size: 10px; letter-spacing: 1.5px; }
QTableWidget::item { padding: 6px 8px; border-bottom: 1px solid #0D131F; }
QTableWidget::item:selected { background: #1B2740; color: #FFFFFF; }
QTreeWidget::item { padding: 5px 3px; }
QTreeWidget::item:selected { background: #1B2740; border-radius: 7px; }
QListWidget::item { padding: 6px 8px; border-bottom: 1px solid #0D131F; }
QCheckBox { spacing: 9px; color: #C6D2E6; }
QCheckBox::indicator { width: 16px; height: 16px; border-radius: 5px;
    border: 1px solid #2A3550; background: #0B0F19; }
QCheckBox::indicator:checked { background: #9FB6D6; border-color: #9FB6D6; }
QScrollArea { border: none; background: transparent; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: #242F47; border-radius: 5px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: #35486E; }
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {
    height: 0; background: transparent; }
QStatusBar { background: #0C0F19; color: #7C8AA3; border-top: 1px solid #171D2B; }
QSplitter::handle { background: #10151F; width: 1px; }
QMenu { background: #0D121D; border: 1px solid #1E2739; border-radius: 10px; padding: 6px; }
QMenu::item { padding: 7px 22px 7px 14px; border-radius: 7px; }
QMenu::item:selected { background: #1B2740; }
QProgressBar { background: #101725; border: none; border-radius: 3px; height: 4px; }
QProgressBar::chunk { background: #9FB6D6; border-radius: 3px; }
"""


def human(size: float) -> str:
    if size is None:
        return "—"
    value = float(size)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} TB"


# --------------------------------------------------------------------- worker


class JobSignals(QObject):
    done = Signal(object)
    failed = Signal(str)


class Job(QRunnable):
    """One serialised background task. The pool has a single thread, so no two
    filesystem operations can ever touch the image at the same time."""

    def __init__(self, fn, *args, **kwargs):
        super().__init__()
        self.signals = JobSignals()
        self._fn, self._args, self._kwargs = fn, args, kwargs

    def run(self):
        try:
            self.signals.done.emit(self._fn(*self._args, **self._kwargs))
        except Exception as exc:  # shown as a toast, never a traceback
            self.signals.failed.emit(str(exc))


# ------------------------------------------------------------------- widgets


class Card(QFrame):
    def __init__(self, title: str = "", parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(16, 14, 16, 16)
        self.body.setSpacing(10)
        if title:
            label = QLabel(title.upper())
            label.setObjectName("cardTitle")
            self.body.addWidget(label)


class Breadcrumbs(QWidget):
    navigate = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(0, 0, 0, 0)
        self.row.setSpacing(2)
        self.set_path("/")

    def set_path(self, path: str):
        while self.row.count():
            item = self.row.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()
        parts = [p for p in path.split("/") if p]
        button = QPushButton("/")
        button.setObjectName("ghost")
        button.setCursor(Qt.PointingHandCursor)
        button.clicked.connect(lambda: self.navigate.emit("/"))
        self.row.addWidget(button)
        trail = ""
        for part in parts:
            trail += "/" + part
            separator = QLabel("›")
            separator.setObjectName("subtle")
            self.row.addWidget(separator)
            button = QPushButton(part)
            button.setObjectName("ghost")
            button.setCursor(Qt.PointingHandCursor)
            target = trail
            button.clicked.connect(lambda _=False, p=target: self.navigate.emit(p))
            self.row.addWidget(button)
        self.row.addStretch(1)


class SidebarButton(QPushButton):
    def __init__(self, text: str, parent=None):
        super().__init__(text, parent)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(40)
        self.setStyleSheet(
            "QPushButton { text-align: left; padding: 10px 14px; border-radius: 10px;"
            " background: transparent; border: 1px solid transparent; color: #93A0B8; }"
            "QPushButton:hover { background: #121A28; color: #DCE5F3; }"
            "QPushButton:checked { background: #16203A; border-color: #24314D; color: #FFFFFF;"
            " font-weight: 600; }"
        )


# ---------------------------------------------------------------- search box


class SearchDialog(QDialog):
    def __init__(self, session: Session, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Search everywhere")
        self.resize(660, 480)
        self.session = session
        self.result_path = None
        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        self.query = QLineEdit()
        self.query.setObjectName("search")
        self.query.setPlaceholderText("part of a file or folder name — e.g. Chrome")
        self.find = QPushButton("Search")
        self.find.setObjectName("primary")
        row.addWidget(self.query, 1)
        row.addWidget(self.find)
        layout.addLayout(row)
        self.results = QListWidget()
        layout.addWidget(self.results, 1)
        self.info = QLabel("")
        self.info.setObjectName("subtle")
        layout.addWidget(self.info)
        self.find.clicked.connect(self.run_search)
        self.query.returnPressed.connect(self.run_search)
        self.results.itemDoubleClicked.connect(self.choose)

    def run_search(self):
        needle = self.query.text().strip().lower()
        if not needle:
            return
        self.results.clear()
        if self.session.iso is not None:
            found = self._search_iso("/", needle)
        else:
            found = [entry["path"] for entry in self.session.fs.walk("/", limit=60000)
                     if needle in entry["path"].lower()]
        for path in found[:400]:
            QListWidgetItem(path, self.results)
        self.info.setText(f"{len(found)} match(es)" + (" — first 400 shown" if len(found) > 400 else ""))

    def _search_iso(self, path, needle):
        out = []
        try:
            entries = self.session.list_dir(path)
        except Exception:
            return out
        for entry in entries:
            if needle in entry["name"].lower():
                out.append(entry["path"])
            if entry["type"] == "dir":
                out.extend(self._search_iso(entry["path"], needle))
        return out

    def choose(self, item):
        self.result_path = item.text()
        self.accept()


# -------------------------------------------------------------------- window


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Armora Image Tool")
        self.resize(1420, 880)
        self.setMinimumSize(1120, 700)

        self.session = Session()
        self.session.allow_write = True
        self.cwd = "/"
        self.history: list = []
        self.ahead: list = []
        self.current_file = None
        self.current_is_text = False
        self.pending = 0
        self.jobs: list = []
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(1)

        self._build_actions()
        self._build_menu()
        self._build_shell()
        self._set_image_actions(False)
        self.show_toast("Open a disk image to start — .vhd, .vhdx, .vdi, .img or .iso")

    # ------------------------------------------------------------------ setup

    def _act(self, text, slot, shortcut=None, tip=None):
        action = QAction(text, self)
        action.triggered.connect(slot)
        if shortcut:
            action.setShortcut(QKeySequence(shortcut))
        action.setToolTip(tip or text)
        return action

    def _build_actions(self):
        self.a_open = self._act("Open image…", self.open_dialog, "Ctrl+O")
        self.a_backup = self._act("Backup", self.make_backup, "Ctrl+B")
        self.a_add = self._act("Add file…", self.add_file, "Ctrl+N")
        self.a_replace = self._act("Replace…", self.replace_file, "Ctrl+R")
        self.a_mkdir = self._act("New folder…", self.make_folder, "Ctrl+Shift+N")
        self.a_extract = self._act("Extract…", self.extract_file, "Ctrl+E")
        self.a_rename = self._act("Rename…", self.rename_entry, "F2")
        self.a_perm = self._act("Permissions…", self.set_permissions, "Ctrl+P")
        self.a_delete = self._act("Delete", self.delete_entry, "Del")
        self.a_search = self._act("Search everywhere…", self.search, "Ctrl+F")
        self.a_debloat = self._act("Debloat", lambda: self.show_page(1), "Ctrl+D")
        self.a_convert = self._act("Convert", lambda: self.show_page(2), "Ctrl+Shift+E")
        self.a_refresh = self._act("Refresh", self.refresh, "F5")
        self.a_simplify = self._act("Simplify folder index", self.simplify, None)
        self.a_report = self._act("Image report…", self.show_report, "Ctrl+I",
                                  "What is inside this image and what can be changed")
        self.a_readonly = self._act("Read-only mode", self.toggle_readonly)
        self.a_readonly.setCheckable(True)
        self.a_about = self._act("Limits & formats", self.about)
        self.a_quit = self._act("Quit", self.close, "Ctrl+Q")

    def _build_menu(self):
        bar = self.menuBar()
        file_menu = bar.addMenu("File")
        file_menu.addAction(self.a_open)
        file_menu.addAction(self.a_backup)
        file_menu.addSeparator()
        file_menu.addAction(self.a_extract)
        file_menu.addAction(self.a_convert)
        file_menu.addSeparator()
        file_menu.addAction(self.a_quit)
        edit_menu = bar.addMenu("Edit")
        for action in (self.a_add, self.a_mkdir, self.a_replace, self.a_rename, self.a_perm,
                       self.a_delete, self.a_search, self.a_refresh):
            edit_menu.addAction(action)
        tools_menu = bar.addMenu("Tools")
        for action in (self.a_debloat, self.a_simplify, self.a_report, self.a_readonly,
                       self.a_about):
            tools_menu.addAction(action)

    def _build_shell(self):
        central = QWidget()
        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._build_header())

        body = QWidget()
        body_layout = QHBoxLayout(body)
        body_layout.setContentsMargins(14, 14, 14, 6)
        body_layout.setSpacing(14)
        body_layout.addWidget(self._build_sidebar())
        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_browse())
        self.stack.addWidget(self._build_debloat())
        self.stack.addWidget(self._build_convert())
        self.stack.addWidget(self._build_log())
        body_layout.addWidget(self.stack, 1)
        outer.addWidget(body, 1)
        self.setCentralWidget(central)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setFixedWidth(120)
        self.progress.setFixedHeight(4)
        self.progress.setVisible(False)
        self.statusBar().addPermanentWidget(self.progress)
        self.space_label = QLabel("")
        self.space_label.setObjectName("subtle")
        self.statusBar().addPermanentWidget(self.space_label)
        self.statusBar().showMessage("Ready.")

        self.toast = QLabel(self)
        self.toast.setStyleSheet(
            "background: #131A2A; border: 1px solid #26314A; border-radius: 12px;"
            " padding: 10px 16px; color: #E9EEF7;")
        self.toast.setVisible(False)
        self.toast_timer = QTimer(self)
        self.toast_timer.setSingleShot(True)
        self.toast_timer.timeout.connect(lambda: self.toast.setVisible(False))

    def _build_header(self):
        header = QWidget()
        header.setObjectName("header")
        header.setFixedHeight(76)
        row = QHBoxLayout(header)
        row.setContentsMargins(20, 0, 20, 0)
        row.setSpacing(16)

        brand = QVBoxLayout()
        brand.setSpacing(0)
        title = QLabel("ARMORA")
        title.setObjectName("brand")
        subtitle = QLabel("IMAGE TOOL")
        subtitle.setObjectName("brandSub")
        brand.addWidget(title)
        brand.addWidget(subtitle)
        row.addLayout(brand)

        self.image_pill = QLabel("no image open")
        self.image_pill.setObjectName("pill")
        row.addWidget(self.image_pill)
        row.addStretch(1)

        self.btn_open = QPushButton("Open image")
        self.btn_open.setObjectName("primary")
        self.btn_open.setCursor(Qt.PointingHandCursor)
        self.btn_open.clicked.connect(self.open_dialog)
        row.addWidget(self.btn_open)

        self.btn_backup = QPushButton("Backup")
        self.btn_backup.setCursor(Qt.PointingHandCursor)
        self.btn_backup.clicked.connect(self.make_backup)
        row.addWidget(self.btn_backup)
        return header

    def _build_sidebar(self):
        panel = QWidget()
        panel.setFixedWidth(196)
        column = QVBoxLayout(panel)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(4)

        self.nav_buttons = []
        for index, label in enumerate(("Browse", "Debloat", "Convert", "Activity")):
            button = SidebarButton(label)
            button.clicked.connect(lambda _=False, i=index: self.show_page(i))
            column.addWidget(button)
            self.nav_buttons.append(button)
        self.nav_buttons[0].setChecked(True)

        column.addSpacing(12)
        stats_card = Card("IMAGE")
        self.stats = QLabel("No image open")
        self.stats.setObjectName("subtle")
        self.stats.setWordWrap(True)
        stats_card.body.addWidget(self.stats)
        self.used = QProgressBar()
        self.used.setRange(0, 100)
        self.used.setTextVisible(False)
        self.used.setFixedHeight(4)
        stats_card.body.addWidget(self.used)
        self.report_btn = QPushButton("Image report…")
        self.report_btn.setObjectName("ghost")
        self.report_btn.clicked.connect(self.show_report)
        self.report_btn.setEnabled(False)
        stats_card.body.addWidget(self.report_btn)
        column.addWidget(stats_card)

        column.addSpacing(8)
        tips_card = Card("TIPS")
        for tip in ("Double-click a folder to enter it.",
                    "Delete/Rename/Permissions work on the selection.",
                    "Every change is logged; a .bak is written first."):
            label = QLabel("· " + tip)
            label.setObjectName("subtle")
            label.setWordWrap(True)
            tips_card.body.addWidget(label)
        column.addWidget(tips_card)
        column.addStretch(1)
        return panel

    # ------------------------------------------------------------------ browse

    def _build_browse(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        bar = QWidget()
        bar_row = QHBoxLayout(bar)
        bar_row.setContentsMargins(0, 0, 0, 0)
        bar_row.setSpacing(6)
        for text, slot, tip in (("‹", self.go_back, "Back"),
                                ("›", self.go_forward, "Forward"),
                                ("↑", self.go_up, "Up"),
                                ("⌂", lambda: self.navigate("/"), "Root")):
            button = QPushButton(text)
            button.setObjectName("ghost")
            button.setFixedWidth(38)
            button.setToolTip(tip)
            button.clicked.connect(slot)
            bar_row.addWidget(button)
        self.crumbs = Breadcrumbs()
        self.crumbs.navigate.connect(self.navigate)
        bar_row.addWidget(self.crumbs, 1)
        self.filter = QLineEdit()
        self.filter.setObjectName("search")
        self.filter.setPlaceholderText("Filter this folder…")
        self.filter.setFixedWidth(220)
        self.filter.textChanged.connect(self.apply_filter)
        bar_row.addWidget(self.filter)
        refresh = QPushButton("⟳")
        refresh.setObjectName("ghost")
        refresh.setFixedWidth(38)
        refresh.setToolTip("Refresh (F5)")
        refresh.clicked.connect(self.refresh)
        bar_row.addWidget(refresh)
        layout.addWidget(bar)

        split = QHBoxLayout()
        split.setSpacing(12)

        tree_card = Card()
        tree_card.setFixedWidth(248)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.itemExpanded.connect(self._tree_expanded)
        self.tree.itemClicked.connect(lambda item, _c: self.navigate(item.data(0, Qt.UserRole)))
        tree_card.body.addWidget(self.tree)
        split.addWidget(tree_card)

        centre = Card()
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["NAME", "TYPE", "SIZE", "MODE"])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        for column, width in ((1, 78), (2, 96), (3, 74)):
            self.table.horizontalHeader().setSectionResizeMode(column, QHeaderView.Fixed)
            self.table.setColumnWidth(column, width)
        self.table.itemDoubleClicked.connect(self.table_activated)
        self.table.itemSelectionChanged.connect(self.table_selection_changed)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.context_menu)
        self.table.setSortingEnabled(True)
        centre.body.addWidget(self.table, 1)
        self.empty_hint = QLabel("No image open — press “Open image” and pick a .vhd, .vhdx, "
                                 ".vdi, .img or .iso file.")
        self.empty_hint.setObjectName("empty")
        self.empty_hint.setAlignment(Qt.AlignCenter)
        centre.body.addWidget(self.empty_hint)
        split.addWidget(centre, 1)

        preview_card = Card()
        preview_card.setFixedWidth(390)
        self.preview_title = QLabel("PREVIEW")
        self.preview_title.setObjectName("cardTitle")
        preview_card.body.addWidget(self.preview_title)
        self.preview_meta = QLabel("Select a file to inspect it.")
        self.preview_meta.setObjectName("subtle")
        self.preview_meta.setWordWrap(True)
        preview_card.body.addWidget(self.preview_meta)
        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText("Text files open here and can be edited, then saved.")
        preview_card.body.addWidget(self.editor, 1)
        actions = QHBoxLayout()
        self.save_btn = QPushButton("Save")
        self.save_btn.setObjectName("primary")
        self.save_btn.clicked.connect(self.save_inplace)
        self.replace_btn = QPushButton("Replace…")
        self.replace_btn.clicked.connect(self.replace_file)
        self.extract_btn = QPushButton("Extract…")
        self.extract_btn.clicked.connect(self.extract_file)
        for widget in (self.save_btn, self.replace_btn, self.extract_btn):
            actions.addWidget(widget)
        preview_card.body.addLayout(actions)
        split.addWidget(preview_card)

        layout.addLayout(split, 1)
        return page

    # ----------------------------------------------------------------- debloat

    def _build_debloat(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        head = Card()
        head_row = QHBoxLayout()
        title_column = QVBoxLayout()
        title = QLabel("Debloat")
        title.setObjectName("headline")
        subtitle = QLabel("Curated rules, grouped by category. Core packages are never preselected.")
        subtitle.setObjectName("subtle")
        title_column.addWidget(title)
        title_column.addWidget(subtitle)
        head_row.addLayout(title_column)
        head_row.addStretch(1)
        self.reclaim_label = QLabel("—")
        self.reclaim_label.setObjectName("metric")
        head_row.addWidget(self.reclaim_label)
        head.body.addLayout(head_row)

        buttons = QHBoxLayout()
        self.scan_btn = QPushButton("Rescan")
        self.scan_btn.clicked.connect(self.load_debloat)
        select_safe = QPushButton("Select safe only")
        select_safe.clicked.connect(lambda: self.select_debloat("safe"))
        clear = QPushButton("Clear")
        clear.clicked.connect(lambda: self.select_debloat(None))
        self.apply_btn = QPushButton("Apply selection")
        self.apply_btn.setObjectName("primary")
        self.apply_btn.clicked.connect(self.apply_debloat)
        self.apply_btn.setEnabled(False)
        for widget in (self.scan_btn, select_safe, clear):
            buttons.addWidget(widget)
        buttons.addStretch(1)
        buttons.addWidget(self.apply_btn)
        head.body.addLayout(buttons)
        layout.addWidget(head)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self.debloat_host = QWidget()
        self.debloat_layout = QVBoxLayout(self.debloat_host)
        self.debloat_layout.setContentsMargins(0, 0, 0, 0)
        self.debloat_layout.setSpacing(12)
        self.debloat_layout.addWidget(self._hint("Open an image, then this page lists what can go."))
        self.debloat_layout.addStretch(1)
        scroll.setWidget(self.debloat_host)
        layout.addWidget(scroll, 1)
        self.debloat_checks = []
        return page

    def _hint(self, text):
        label = QLabel(text)
        label.setObjectName("subtle")
        label.setWordWrap(True)
        return label

    # ----------------------------------------------------------------- convert

    def _build_convert(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        head = Card()
        title = QLabel("Convert & export")
        title.setObjectName("headline")
        subtitle = QLabel("Writes a copy next to the open image. The original is never touched.")
        subtitle.setObjectName("subtle")
        head.body.addWidget(title)
        head.body.addWidget(subtitle)
        layout.addWidget(head)

        grid = QGridLayout()
        grid.setSpacing(12)
        formats = [
            ("VHD (dynamic)", "BlueStacks 5 / Virtual PC", "vhd"),
            ("VHDX", "Hyper-V, Windows sandbox", "vhdx"),
            ("VDI", "VirtualBox, BlueStacks 4", "vdi"),
            ("Sparse image", "Android simg2img / fastboot", "sparse"),
            ("Raw image", "Plain .img for any tool", "raw"),
        ]
        for index, (name, description, key) in enumerate(formats):
            card = Card()
            name_label = QLabel(name)
            name_label.setStyleSheet("font-size: 15px; font-weight: 600;")
            card.body.addWidget(name_label)
            desc = QLabel(description)
            desc.setObjectName("subtle")
            card.body.addWidget(desc)
            button = QPushButton("Export")
            button.clicked.connect(lambda _=False, k=key: self.export(k))
            card.body.addWidget(button)
            grid.addWidget(card, index // 3, index % 3)
        layout.addLayout(grid)
        self.export_status = QLabel("")
        self.export_status.setObjectName("subtle")
        layout.addWidget(self.export_status)
        layout.addStretch(1)
        return page

    # --------------------------------------------------------------------- log

    def _build_log(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        head = Card()
        title = QLabel("Activity")
        title.setObjectName("headline")
        subtitle = QLabel("Everything this session changed, newest first.")
        subtitle.setObjectName("subtle")
        head.body.addWidget(title)
        head.body.addWidget(subtitle)
        layout.addWidget(head)
        card = Card()
        self.log = QListWidget()
        card.body.addWidget(self.log, 1)
        layout.addWidget(card, 1)
        return page

    # ------------------------------------------------------------------ helpers

    def show_page(self, index: int):
        self.stack.setCurrentIndex(index)
        for position, button in enumerate(self.nav_buttons):
            button.setChecked(position == index)
        if index == 1 and not self.debloat_checks and self.session.path:
            self.load_debloat()

    def show_toast(self, message: str, error: bool = False):
        self.toast.setText(("⚠  " if error else "✓  ") + message)
        self.toast.setStyleSheet(
            "background: #1A1116; border: 1px solid #4A2630; border-radius: 12px;"
            " padding: 10px 16px; color: #FFB4B4;" if error else
            "background: #131A2A; border: 1px solid #26314A; border-radius: 12px;"
            " padding: 10px 16px; color: #E9EEF7;")
        self.toast.adjustSize()
        self.toast.move((self.width() - self.toast.width()) // 2,
                        self.height() - self.toast.height() - 46)
        self.toast.setVisible(True)
        self.toast.raise_()
        self.toast_timer.start(3600)

    def log_line(self, message: str):
        item = QListWidgetItem("  " + message)
        item.setToolTip(message)
        self.log.insertItem(0, item)
        while self.log.count() > 300:
            self.log.takeItem(self.log.count() - 1)
        self.session.note(message)

    def status(self, message: str):
        self.statusBar().showMessage(message)

    def _set_image_actions(self, enabled: bool):
        for action in (self.a_backup, self.a_add, self.a_mkdir, self.a_extract, self.a_replace,
                       self.a_rename, self.a_perm, self.a_delete, self.a_search,
                       self.a_refresh, self.a_simplify, self.a_report):
            action.setEnabled(enabled)
        self.btn_backup.setEnabled(enabled)
        self.report_btn.setEnabled(enabled)
        self.save_btn.setEnabled(enabled)

    def run_bg(self, fn, on_done, label="Working…", error=None, *args, **kwargs):
        self.pending += 1
        self.progress.setVisible(True)
        self.status(label)
        job = Job(fn, *args, **kwargs)

        def finished(_result=None):
            self.pending = max(0, self.pending - 1)
            if self.pending == 0:
                self.progress.setVisible(False)
                self.status("Ready.")

        job.signals.done.connect(lambda result: (finished(), on_done(result)))
        job.signals.failed.connect(
            lambda message: (finished(), error(message) if error else self.fail(message)))

        def release(_result=None):
            if job in self.jobs:
                self.jobs.remove(job)

        job.signals.done.connect(release)
        job.signals.failed.connect(release)
        self.jobs.append(job)
        self.pool.start(job)

    def fail(self, message: str):
        self.status("Failed: " + message)
        self.log_line("✗ " + message)
        self.show_toast(message, error=True)

    # --------------------------------------------------------------------- open

    def open_dialog(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open a disk image", "", IMAGE_FILTER)
        if path:
            self.open_image(path)

    def open_image(self, path: str):
        self.run_bg(self._open_worker, self._opened, f"Opening {os.path.basename(path)}…", None, path)

    def _open_worker(self, path):
        self.session.open(path, writable=True)
        return self.session.state()

    def _opened(self, state):
        self._set_image_actions(True)
        self.empty_hint.setVisible(False)
        self.debloat_checks = []
        self.build_tree()
        self.update_stats()
        self.navigate("/", remember=False)
        self.log_line(f"Opened {state['name']} ({state['container']})")
        self.show_toast(f"Opened {state['name']} · {state['container']}")

    def update_stats(self):
        state = self.session.state()
        if not state.get("opened"):
            self.stats.setText("No image open")
            self.image_pill.setText("no image open")
            self.space_label.setText("")
            return
        stats = state["stats"]
        used = stats.get("used_bytes", 0)
        total = stats.get("total_bytes", 0) or 1
        prefix = getattr(self.session, "system_prefix", "") or ""
        where = f" · system {prefix}/system" if prefix else ""
        self.image_pill.setText(f"{state['container']} · {os.path.basename(state['path'])}{where}")
        if self.session.iso is not None:
            self.stats.setText(f"ISO9660\n{human(total)}\nlabel {stats.get('label') or '—'}")
            self.space_label.setText("read-only")
        else:
            self.stats.setText(
                f"{human(used)} used\n{human(stats.get('free_bytes', 0))} free\n"
                f"{stats.get('inodes', 0) - stats.get('free_inodes', 0)} / {stats.get('inodes', 0)} inodes"
            )
            self.space_label.setText(f"{human(stats.get('free_bytes', 0))} free · "
                                     f"{human(stats.get('block_size', 0))} blocks")
        self.used.setValue(int(used / total * 100))

    # --------------------------------------------------------------------- tree

    def build_tree(self):
        self.tree.clear()
        root = QTreeWidgetItem(["/"])
        root.setData(0, Qt.UserRole, "/")
        root.setData(0, Qt.UserRole + 1, False)
        self.tree.addTopLevelItem(root)
        root.setExpanded(True)
        self._fill_tree(root, "/")

    def _fill_tree(self, item, path):
        def fill(entries):
            item.takeChildren()
            for entry in entries:
                if entry["type"] != "dir":
                    continue
                child = QTreeWidgetItem([entry["name"]])
                child.setData(0, Qt.UserRole, entry["path"])
                child.setData(0, Qt.UserRole + 1, False)
                item.addChild(child)

        self.run_bg(lambda: [e for e in self.session.list_dir(path) if e["type"] == "dir"],
                    fill, "Reading folders…", lambda _m: None)

    def _tree_expanded(self, item):
        path = item.data(0, Qt.UserRole)
        if path and not item.data(0, Qt.UserRole + 1):
            item.setData(0, Qt.UserRole + 1, True)
            self._fill_tree(item, path)

    # -------------------------------------------------------------------- table

    def navigate(self, path: str, remember: bool = True):
        if not self.session.path:
            return
        if remember and self.cwd != path:
            self.history.append(self.cwd)
            self.ahead.clear()
        self.run_bg(self.session.list_dir, lambda entries: self._fill_table(path, entries),
                    f"Listing {path}…", None, path)

    def _fill_table(self, path, entries):
        self.cwd = path
        self.crumbs.set_path(path)
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(entries))
        for row, entry in enumerate(entries):
            name = QTableWidgetItem(("▸  " if entry["type"] == "dir" else "·  ") + entry["name"])
            name.setData(Qt.UserRole, entry["path"])
            name.setData(Qt.UserRole + 1, entry["type"])
            self.table.setItem(row, 0, name)
            kind = QTableWidgetItem(entry["type"])
            kind.setForeground(QColor("#7C8AA3"))
            self.table.setItem(row, 1, kind)
            size = QTableWidgetItem("—" if entry["type"] == "dir" else human(entry.get("size")))
            size.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.table.setItem(row, 2, size)
            mode = entry.get("mode")
            mode_text = "" if mode is None else oct(mode & 0o7777)[2:]
            mode_item = QTableWidgetItem(mode_text)
            mode_item.setForeground(QColor("#6C7A93"))
            mode_item.setFont(QFont("Consolas", 9))
            self.table.setItem(row, 3, mode_item)
        self.table.setSortingEnabled(True)
        self.table.clearSelection()
        self.current_file = None
        self.editor.setPlainText("")
        self.preview_title.setText("PREVIEW")
        self.preview_meta.setText("Select a file to inspect it.")
        self.apply_filter()
        self.status(f"{len(entries)} items in {path}")

    def apply_filter(self):
        needle = self.filter.text().strip().lower()
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            visible = not needle or (item and needle in item.text().lower())
            self.table.setRowHidden(row, not visible)

    def go_back(self):
        if not self.history:
            return
        self.ahead.append(self.cwd)
        self.navigate(self.history.pop(), remember=False)

    def go_forward(self):
        if not self.ahead:
            return
        self.history.append(self.cwd)
        self.navigate(self.ahead.pop(), remember=False)

    def go_up(self):
        parts = [p for p in self.cwd.split("/") if p]
        if parts:
            self.navigate("/" + "/".join(parts[:-1]))

    def selected_entry(self):
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        if item is None:
            return None
        return {"path": item.data(Qt.UserRole), "type": item.data(Qt.UserRole + 1)}

    def selected_entries(self):
        out = []
        for index in self.table.selectionModel().selectedRows():
            item = self.table.item(index.row(), 0)
            if item:
                out.append({"path": item.data(Qt.UserRole), "type": item.data(Qt.UserRole + 1)})
        return out

    def table_activated(self, item):
        entry = self.selected_entry()
        if not entry:
            return
        if entry["type"] == "dir":
            self.navigate(entry["path"])
        else:
            self.preview(entry["path"])

    def table_selection_changed(self):
        entry = self.selected_entry()
        if entry and entry["type"] != "dir":
            self.preview(entry["path"])
        else:
            self.current_file = None
            self.editor.setPlainText("")
            self.preview_title.setText("PREVIEW")
            self.preview_meta.setText("Select a file to inspect it.")

    def context_menu(self, position):
        entry = self.selected_entry()
        if not entry:
            return
        from PySide6.QtWidgets import QMenu
        menu = QMenu(self)
        if entry["type"] == "dir":
            menu.addAction("Open", lambda: self.navigate(entry["path"]))
            menu.addAction("Simplify index", self.simplify)
        else:
            menu.addAction("Extract…", self.extract_file)
            menu.addAction("Replace…", self.replace_file)
        menu.addSeparator()
        menu.addAction("Rename…", self.rename_entry)
        menu.addAction("Permissions…", self.set_permissions)
        menu.addSeparator()
        menu.addAction("Delete", self.delete_entry)
        menu.exec(self.table.viewport().mapToGlobal(position))

    # ------------------------------------------------------------------ preview

    def preview(self, path: str):
        self.run_bg(self.session.read_text, lambda data: self._show_preview(path, data),
                    "Reading file…", None, path)

    def _show_preview(self, path, data):
        self.current_file = path
        self.preview_title.setText(path)
        writable = self.session.allow_write and self.session.iso is None
        mode_text = ""
        try:
            if self.session.iso is None:
                info = self.session.fs.stat(path)
                if info:
                    mode_text = " · mode " + oct(info["mode"] & 0o7777)[2:]
        except Exception:
            mode_text = ""
        if data["text"] is None:
            self.current_is_text = False
            self.editor.setPlainText("")
            self.preview_meta.setText(f"{human(data['size'])}{mode_text} · binary — use Extract")
            self.save_btn.setVisible(False)
        else:
            self.current_is_text = True
            self.editor.setPlainText(data["text"])
            capacity = data.get("capacity") or data["size"]
            self.preview_meta.setText(
                f"{human(data['size'])}{mode_text} · {human(capacity)} allocated · "
                + ("editable" if writable else "read-only"))
            self.save_btn.setVisible(writable)
        self.replace_btn.setVisible(writable)

    def save_inplace(self):
        if not self.current_file or not self.current_is_text:
            return
        path, text = self.current_file, self.editor.toPlainText()
        self.run_bg(self.session.write_text, lambda _s: (self.log_line(f"Saved {path}"),
                                                         self.show_toast("Saved in place"),
                                                         self.refresh()),
                    "Saving…", None, path, text)

    # ------------------------------------------------------------------ actions

    def refresh(self):
        if not self.session.path:
            return
        self.navigate(self.cwd, remember=False)
        self.update_stats()

    def make_backup(self):
        self.run_bg(self.session.backup, lambda path: (
            self.log_line(f"Backup → {os.path.basename(path)}"),
            self.show_toast("Backup written next to the image")),
            "Copying image (this can take a while)…")

    def add_file(self):
        entry = self.selected_entry()
        base = entry["path"] if entry and entry["type"] == "dir" else self.cwd
        path, _ = QFileDialog.getOpenFileName(self, f"Add a file to {base}", "")
        if not path:
            return
        target = base.rstrip("/") + "/" + os.path.basename(path).replace("\\", "/")
        self.run_bg(self.session.add_local_file,
                    lambda _ino: (self.log_line(f"Added {target}"),
                                  self.show_toast("File added"), self.refresh()),
                    "Adding file…", self._add_failed, target, path)

    def _add_failed(self, message):
        if "hash-indexed" in message:
            self.offer_simplify(message)
        else:
            self.fail(message)

    def make_folder(self):
        name, ok = QInputDialog.getText(self, "New folder", "Folder name:")
        if not ok or not name.strip():
            return
        target = self.cwd.rstrip("/") + "/" + name.strip()
        self.run_bg(self.session.make_dir,
                    lambda _ino: (self.log_line(f"Created {target}"),
                                  self.show_toast("Folder created"), self.refresh()),
                    "Creating folder…", self._add_failed, target)

    def replace_file(self):
        entry = self.selected_entry()
        if not entry or entry["type"] == "dir":
            self.show_toast("Select a file first", error=True)
            return
        path, _ = QFileDialog.getOpenFileName(self, f"Replace {entry['path']} with…", "")
        if not path:
            return
        self.run_bg(self.session.replace_with_local_file,
                    lambda _ino: (self.log_line(f"Replaced {entry['path']}"),
                                  self.show_toast("File replaced"), self.refresh()),
                    "Replacing…", None, entry["path"], path)

    def extract_file(self):
        entry = self.selected_entry()
        if not entry or entry["type"] == "dir":
            self.show_toast("Select a file first", error=True)
            return
        target, _ = QFileDialog.getSaveFileName(self, "Extract to…", os.path.basename(entry["path"]))
        if not target:
            return
        self.run_bg(self.session.extract,
                    lambda size: (self.log_line(f"Extracted {entry['path']}"),
                                  self.show_toast(f"Saved {human(size)} to {os.path.basename(target)}")),
                    "Extracting…", None, entry["path"], target)

    def rename_entry(self):
        entry = self.selected_entry()
        if not entry:
            return
        name, ok = QInputDialog.getText(self, "Rename", "New name:",
                                        text=os.path.basename(entry["path"]))
        if not ok or not name.strip():
            return
        self.run_bg(self.session.rename,
                    lambda _ino: (self.log_line(f"Renamed to {name.strip()}"),
                                  self.show_toast("Renamed"), self.refresh()),
                    "Renaming…", self._add_failed, entry["path"], name.strip())

    def set_permissions(self):
        entry = self.selected_entry()
        if not entry:
            return
        if self.session.iso is not None:
            self.show_toast("ISO images are read-only", error=True)
            return
        try:
            info = self.session.fs.stat(entry["path"])
        except Exception as exc:
            self.fail(str(exc))
            return
        if not info:
            self.show_toast("Select something first", error=True)
            return
        current = oct(info["mode"] & 0o7777)[2:]
        text, ok = QInputDialog.getText(
            self, "Permissions",
            f"Octal mode for {os.path.basename(entry['path'])} (current {current}):",
            text=current)
        if not ok or not text.strip():
            return
        try:
            mode = int(text.strip().lstrip("0o"), 8)
        except ValueError:
            self.show_toast("That is not an octal number — try 644 or 755", error=True)
            return
        self.run_bg(self.session.chmod,
                    lambda result: (self.log_line(f"chmod {oct(result & 0o7777)[2:]} {entry['path']}"),
                                    self.show_toast("Permissions updated"), self.refresh()),
                    "Changing permissions…", None, entry["path"], mode)

    def delete_entry(self):
        entries = self.selected_entries()
        if not entries:
            self.show_toast("Select something to delete", error=True)
            return
        names = ", ".join(os.path.basename(e["path"]) for e in entries[:6])
        question = QMessageBox(self)
        question.setWindowTitle("Delete from image")
        question.setText(f"Delete {len(entries)} item(s)?")
        question.setInformativeText(f"{names}\n\nA backup is written before the first change.")
        question.setStandardButtons(QMessageBox.Yes | QMessageBox.Cancel)
        question.setDefaultButton(QMessageBox.Cancel)
        if question.exec() != QMessageBox.Yes:
            return
        paths = [e["path"] for e in entries]
        self.run_bg(self.session.apply, self._deleted, "Deleting…", None, paths, True)

    def _deleted(self, result):
        for path in result["removed"]:
            self.log_line(f"Deleted {path}")
        for error in result["errors"]:
            self.log_line("✗ " + error)
        self.update_stats()
        self.refresh()
        self.show_toast(f"Removed {len(result['removed'])} item(s) · freed {human(result['freed_bytes'])}")
        if result["errors"]:
            self.fail("\n".join(result["errors"]))

    def simplify(self):
        entry = self.selected_entry()
        path = entry["path"] if entry and entry["type"] == "dir" else self.cwd
        self.run_bg(self.session.simplify_index,
                    lambda count: (self.log_line(f"Simplified {path}"),
                                    self.show_toast(f"{count} entries rebuilt"),
                                    self.refresh()),
                    "Rebuilding folder…", self._add_failed, path)

    def offer_simplify(self, message):
        entry = self.selected_entry()
        path = entry["path"] if entry and entry["type"] == "dir" else self.cwd
        box = QMessageBox(self)
        box.setWindowTitle("This folder is hash-indexed")
        box.setText("Adding files here needs a simple directory.")
        box.setInformativeText(f"{message}\n\nRebuild {path} now? Every entry is preserved "
                               "and a backup is written first.")
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.Cancel)
        if box.exec() == QMessageBox.Yes:
            self.simplify()

    def show_report(self):
        if not self.session.path:
            self.show_toast("Open an image first", error=True)
            return

        def build():
            from .audit import audit, format_report
            return format_report(audit(self.session))

        self.run_bg(build, self._show_report_text, "Inspecting image…", None)

    def _show_report_text(self, text: str):
        dialog = QDialog(self)
        dialog.setWindowTitle("Image report — " + os.path.basename(self.session.path or ""))
        dialog.resize(760, 620)
        layout = QVBoxLayout(dialog)
        header = QLabel("Everything this tool found inside the image, and what it can change.")
        header.setObjectName("subtle")
        layout.addWidget(header)
        view = QPlainTextEdit()
        view.setReadOnly(True)
        view.setPlainText(text)
        layout.addWidget(view, 1)
        buttons = QHBoxLayout()
        copy = QPushButton("Copy")
        copy.clicked.connect(lambda: QApplication.clipboard().setText(text))
        close = QPushButton("Close")
        close.setObjectName("primary")
        close.clicked.connect(dialog.accept)
        buttons.addStretch(1)
        buttons.addWidget(copy)
        buttons.addWidget(close)
        layout.addLayout(buttons)
        dialog.exec()

    def search(self):
        dialog = SearchDialog(self.session, self)
        if dialog.exec() == QDialog.Accepted and dialog.result_path:
            path = dialog.result_path
            parent = "/" + "/".join([p for p in path.split("/") if p][:-1])
            self.navigate(parent)
            self.filter.setText(os.path.basename(path))
            self.show_toast(path)

    # ------------------------------------------------------------------ debloat

    def load_debloat(self):
        if not self.session.path:
            self.show_toast("Open an image first", error=True)
            return
        self.scan_btn.setEnabled(False)
        self.run_bg(self.session.scan, self._debloat_loaded, "Scanning for bloat…", None)

    def _clear_debloat(self):
        while self.debloat_layout.count():
            item = self.debloat_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()
        self.debloat_checks = []

    def _debloat_loaded(self, data):
        self.scan_btn.setEnabled(True)
        self._clear_debloat()
        items = data.get("items", [])
        self.reclaim_label.setText(human(data.get("total", 0)))
        if not items:
            self.debloat_layout.addWidget(self._hint("Nothing matched on this image."))
            self.debloat_layout.addStretch(1)
            self.apply_btn.setEnabled(False)
            return
        by_category: dict = {}
        for item in items:
            by_category.setdefault(item["category"], []).append(item)
        for category, group in by_category.items():
            card = Card(data["categories"].get(category, category))
            for item in group:
                row = QWidget()
                row_layout = QHBoxLayout(row)
                row_layout.setContentsMargins(0, 2, 0, 2)
                check = QCheckBox(item["title"])
                check.setToolTip(f"{item['key']}\n{item['note']}")
                check.setChecked(item["risk"] != "risky")
                check.setProperty("key", item["key"])
                check.setProperty("risk", item["risk"])
                check.stateChanged.connect(self._update_apply_state)
                row_layout.addWidget(check, 1)
                risk = QLabel(item["risk"].upper())
                risk.setStyleSheet({
                    "safe": "color:#8EE6B4;", "caution": "color:#F2D48E;",
                    "risky": "color:#FF9E9E;"}.get(item["risk"], "color:#9FB6D6;"))
                row_layout.addWidget(risk)
                size = QLabel(human(item["size"]))
                size.setObjectName("subtle")
                size.setFixedWidth(84)
                size.setAlignment(Qt.AlignRight)
                row_layout.addWidget(size)
                card.body.addWidget(row)
                self.debloat_checks.append(check)
            self.debloat_layout.addWidget(card)
        self.debloat_layout.addStretch(1)
        self._update_apply_state()
        self.show_toast(f"{len(items)} candidate(s) · {human(data.get('total', 0))} reclaimable")

    def _update_apply_state(self):
        self.apply_btn.setEnabled(any(c.isChecked() for c in self.debloat_checks)
                                  and self.session.path is not None)

    def select_debloat(self, risk):
        for check in self.debloat_checks:
            check.setChecked(False if risk is None else check.property("risk") == risk)
        self._update_apply_state()

    def apply_debloat(self):
        paths = [check.property("key") for check in self.debloat_checks if check.isChecked()]
        if not paths:
            return
        self.run_bg(self.session.apply, lambda result: (self._debloat_loaded_after(result)),
                    f"Removing {len(paths)} item(s)…", None, paths, True)

    def _debloat_loaded_after(self, result):
        for path in result["removed"]:
            self.log_line(f"Deleted {path}")
        for error in result["errors"]:
            self.log_line("✗ " + error)
        self.update_stats()
        self.show_toast(f"Removed {len(result['removed'])} · freed {human(result['freed_bytes'])}")
        self.refresh()
        self.load_debloat()

    # ------------------------------------------------------------------ convert

    def export(self, fmt: str):
        if not self.session.path:
            self.show_toast("Open an image first", error=True)
            return
        self.export_status.setText(f"Writing {fmt} copy…")
        self.run_bg(self.session.export,
                    lambda path: (self.export_status.setText(path),
                                   self.log_line(f"Exported {os.path.basename(path)}"),
                                   self.show_toast(f"Wrote {os.path.basename(path)}")),
                    f"Converting to {fmt}…", None, fmt)

    # -------------------------------------------------------------------- misc

    def toggle_readonly(self):
        readonly = self.a_readonly.isChecked()
        self.session.allow_write = not readonly
        if self.session.image is not None:
            self.session.image.writable = not readonly
        if self.session.fs is not None:
            self.session.fs.writable = not readonly
        self.log_line("Read-only mode ON" if readonly else "Read-only mode OFF")
        self.show_toast("Changes disabled" if readonly else "Changes enabled")

    def about(self):
        QMessageBox.information(
            self, "Armora Image Tool",
            "READS + WRITES\n"
            "  ext4 in raw .img, Android sparse .img, VHD (fixed/dynamic), VHDX (dynamic),\n"
            "  VDI, and disk images with an MBR/GPT table.\n"
            "  Browse · add · new folder · replace · rename · permissions · delete ·\n"
            "  edit text · extract · debloat · simplify folder index · convert.\n\n"
            "READ-ONLY\n  ISO9660 / Joliet images.\n\n"
            "NOT SUPPORTED\n  erofs, f2fs, cramfs, QCOW2, VHDX with a parent disk,\n"
            "  repacking inside APKs.\n\n"
            "SAFETY\n  a .bak copy is written before the first change; close the emulator\n"
            "  before editing its disk; every write is verified with e2fsck in the self-test.")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.toast.isVisible():
            self.toast.move((self.width() - self.toast.width()) // 2,
                            self.height() - self.toast.height() - 46)


def main(argv=None) -> int:
    argv = list(sys.argv if argv is None else argv)
    # Background work is Python-heavy; a short switch interval keeps the window
    # responsive while the worker thread chews through an image.
    try:
        sys.setswitchinterval(0.001)
    except Exception:
        pass
    app = QApplication(argv)
    app.setApplicationName("Armora Image Tool")
    app.setStyleSheet(APP_QSS)
    palette = app.palette()
    palette.setColor(QPalette.Window, QColor("#0A0C13"))
    palette.setColor(QPalette.WindowText, QColor("#E9EEF7"))
    palette.setColor(QPalette.Base, QColor("#070A11"))
    palette.setColor(QPalette.Text, QColor("#E9EEF7"))
    palette.setColor(QPalette.Highlight, QColor("#1B2740"))
    palette.setColor(QPalette.ToolTipBase, QColor("#131A2A"))
    palette.setColor(QPalette.ToolTipText, QColor("#E9EEF7"))
    app.setPalette(palette)
    window = MainWindow()
    for argument in argv[1:]:
        if os.path.exists(argument):
            window.open_image(os.path.abspath(argument))
            break
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
