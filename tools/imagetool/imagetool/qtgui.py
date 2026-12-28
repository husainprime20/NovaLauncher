"""Native desktop interface (PySide6/Qt) for the image tool.

This is the primary front end: a real window, native file dialogs, no browser.
Every operation goes through the same `Session`/`Ext4` core as the CLI, so the
image-validity guarantees are identical.
"""

from __future__ import annotations

import os
import sys

from PySide6.QtCore import QSize, Qt, QThread, Signal
from PySide6.QtGui import QAction, QFont, QKeySequence, QPalette, QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
    QFileDialog, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QProgressBar,
    QPushButton, QSizePolicy, QSplitter, QTableWidget, QTableWidgetItem, QToolBar,
    QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from .container import ImageError
from .ext4 import Ext4Error
from .session import Session

APP_QSS = """
QWidget { background: #0B0D14; color: #E8EDF6; font-size: 12.5px; }
QMainWindow::separator { background: #171C2A; width: 1px; height: 1px; }
QToolBar { background: #0E1220; border: none; border-bottom: 1px solid #1B2234; padding: 6px; spacing: 4px; }
QToolButton { background: transparent; border: 1px solid transparent; border-radius: 8px;
              padding: 6px 10px; color: #C9D4E6; }
QToolButton:hover { background: #151B2B; border-color: #24304A; color: #FFF; }
QToolButton:pressed { background: #1B2333; }
QPushButton { background: #141A28; border: 1px solid #222C42; border-radius: 9px; padding: 7px 13px; }
QPushButton:hover { background: #1A2234; border-color: #34456A; }
QPushButton:disabled { color: #55627A; }
QPushButton#primary { background: #DCE6F7; color: #06080E; border: none; font-weight: 600; }
QPushButton#primary:hover { background: #FFFFFF; }
QPushButton#danger { color: #FF9E9E; border-color: #4A2630; }
QLineEdit, QPlainTextEdit, QComboBox {
    background: #0A0E19; border: 1px solid #1E2739; border-radius: 9px; padding: 6px 9px;
    selection-background-color: #2F4472; color: #E8EDF6;
}
QLineEdit:focus, QPlainTextEdit:focus { border-color: #4E6A9E; }
QPlainTextEdit { font-family: Consolas, "Cascadia Mono", Menlo, monospace; font-size: 12px; }
QTableWidget, QTreeWidget, QListWidget {
    background: #080B13; border: 1px solid #161D2B; border-radius: 12px;
    gridline-color: transparent; outline: none;
}
QHeaderView::section {
    background: #0D1220; color: #7E8CA6; border: none; border-bottom: 1px solid #1B2234;
    padding: 7px 10px; font-size: 10.5px; letter-spacing: 1px;
}
QTableWidget::item { padding: 5px 8px; border-bottom: 1px solid #101623; }
QTableWidget::item:selected { background: #1D2942; }
QTreeWidget::item { padding: 4px 2px; }
QTreeWidget::item:selected { background: #1D2942; border-radius: 6px; }
QCheckBox { spacing: 8px; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: #26314A; border-radius: 5px; min-height: 28px; }
QScrollBar::handle:vertical:hover { background: #37486B; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; }
QStatusBar { background: #0A0E19; color: #7E8CA6; border-top: 1px solid #161D2B; }
QSplitter::handle { background: #121826; }
QMenu { background: #0D1220; border: 1px solid #1E2739; border-radius: 10px; padding: 6px; }
QMenu::item { padding: 6px 22px 6px 14px; border-radius: 7px; }
QMenu::item:selected { background: #1D2942; }
QLabel#title { font-size: 15px; font-weight: 600; letter-spacing: 2px; color: #F4F7FF; }
QLabel#subtle { color: #7E8CA6; }
QLabel#pill { background: #101725; border: 1px solid #1E2739; border-radius: 8px; padding: 3px 8px;
              color: #9FB6D6; font-family: Consolas, monospace; font-size: 10.5px; }
"""

IMAGE_FILTER = (
    "Disk images (*.vhd *.vhdx *.vdi *.img *.iso *.raw *.bin);;"
    "Virtual disks (*.vhd *.vhdx *.vdi);;"
    "Android images (*.img *.iso);;All files (*)"
)


def human(size: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"


class Worker(QThread):
    """Runs one blocking operation off the UI thread."""

    done = Signal(object)
    failed = Signal(str)

    def __init__(self, fn, *args, **kwargs):
        super().__init__()
        self._fn, self._args, self._kwargs = fn, args, kwargs

    def run(self):
        try:
            self.done.emit(self._fn(*self._args, **self._kwargs))
        except Exception as exc:  # surfaced in the status bar / dialog
            self.failed.emit(str(exc))


class DebloatDialog(QDialog):
    def __init__(self, session: Session, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Debloat — what do you want gone?")
        self.resize(720, 620)
        self.session = session
        self.chosen: list = []

        layout = QVBoxLayout(self)
        header = QLabel("Every entry is a real path on this image. Risk levels are conservative; "
                        "core system packages are never preselected.")
        header.setObjectName("subtle")
        header.setWordWrap(True)
        layout.addWidget(header)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Item", "Risk", "Size"])
        self.tree.setColumnWidth(0, 380)
        self.tree.setColumnWidth(1, 90)
        self.tree.header().setStretchLastSection(True)
        layout.addWidget(self.tree, 1)

        total = QLabel("")
        total.setObjectName("pill")
        layout.addWidget(total)

        buttons = QDialogButtonBox()
        self.apply_btn = buttons.addButton("Apply selection", QDialogButtonBox.AcceptRole)
        self.apply_btn.setObjectName("primary")
        buttons.addButton("Cancel", QDialogButtonBox.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        data = session.scan()
        by_category: dict = {}
        for item in data["items"]:
            by_category.setdefault(item["category"], []).append(item)
        for category, items in by_category.items():
            group = QTreeWidgetItem([data["categories"].get(category, category), "", ""])
            group.setFlags(group.flags() & ~Qt.ItemIsSelectable)
            font = group.font(0)
            font.setBold(True)
            group.setFont(0, font)
            self.tree.addTopLevelItem(group)
            for item in items:
                child = QTreeWidgetItem([item["title"], item["risk"].upper(), human(item["size"])])
                child.setToolTip(0, f"{item['key']}\n{item['note']}")
                child.setData(0, Qt.UserRole, item["key"])
                child.setData(0, Qt.UserRole + 1, item["risk"])
                flags = child.flags() | Qt.ItemIsUserCheckable
                if item["risk"] != "risky":
                    child.setCheckState(0, Qt.Checked)
                else:
                    child.setCheckState(0, Qt.Unchecked)
                child.setFlags(flags)
                group.addChild(child)
            group.setExpanded(True)
        total.setText(f"Reclaimable if you apply the selection: {human(data['total'])}")

    def selected_paths(self):
        paths = []
        for index in range(self.tree.topLevelItemCount()):
            group = self.tree.topLevelItem(index)
            for child_index in range(group.childCount()):
                child = group.child(child_index)
                if child.checkState(0) == Qt.Checked:
                    paths.append(child.data(0, Qt.UserRole))
        return paths


class SearchDialog(QDialog):
    def __init__(self, session: Session, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Search everywhere")
        self.resize(620, 460)
        self.session = session
        self.result_path = None
        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        self.query = QLineEdit()
        self.query.setPlaceholderText("part of a file or folder name, e.g. Chrome")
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


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Armora Image Tool")
        self.resize(1320, 820)
        self.session = Session()
        self.session.allow_write = True
        self.cwd = "/"
        self.current_file = None
        self.current_is_text = False
        self._workers = []

        self._build_actions()
        self._build_ui()
        self._set_enabled(False)
        self.status("Open a disk image to begin — .vhd, .vhdx, .vdi, .img (raw or sparse) or .iso.")

    # ------------------------------------------------------------------ chrome

    def _build_actions(self):
        def act(text, slot, shortcut=None, tip=None):
            action = QAction(text, self)
            action.triggered.connect(slot)
            if shortcut:
                action.setShortcut(QKeySequence(shortcut))
            if tip:
                action.setToolTip(tip)
                action.setStatusTip(tip)
            return action

        self.a_open = act("Open image…", self.open_dialog, "Ctrl+O")
        self.a_backup = act("Backup", self.make_backup, "Ctrl+B", "Copy the image before changing it")
        self.a_add = act("Add file…", self.add_file, "Ctrl+N", "Add a file from your computer into this image")
        self.a_replace = act("Replace file…", self.replace_file, None, "Replace the selected file with one from your computer")
        self.a_mkdir = act("New folder…", self.make_folder, "Ctrl+Shift+N")
        self.a_extract = act("Extract…", self.extract_file, "Ctrl+E", "Save the selected file to your computer")
        self.a_rename = act("Rename…", self.rename_entry, "F2")
        self.a_perm = act("Permissions…", self.set_permissions, "Ctrl+P",
                          "Change the octal permission bits (e.g. 644 for files, 755 for scripts)")
        self.a_delete = act("Delete", self.delete_entry, "Del", "Remove the selection from the image")
        self.a_debloat = act("Debloat…", self.debloat, "Ctrl+D")
        self.a_simplify = act("Simplify folder index", self.simplify, None,
                              "Turn a hash-indexed folder into a simple one so files can be added")
        self.a_search = act("Search everywhere…", self.search, "Ctrl+F")
        self.a_export = act("Export / convert…", self.export_dialog, "Ctrl+Shift+E")
        self.a_refresh = act("Refresh", self.refresh, "F5")
        self.a_quit = act("Quit", self.close, "Ctrl+Q")
        self.a_about = act("Limits & formats", self.about)
        self.a_readonly = act("Read-only mode", self.toggle_readonly)
        self.a_readonly.setCheckable(True)
        self.a_readonly.setChecked(False)

        menu = self.menuBar()
        file_menu = menu.addMenu("&File")
        for action in (self.a_open, self.a_backup, None, self.a_extract, self.a_export,
                       None, self.a_quit):
            file_menu.addSeparator() if action is None else file_menu.addAction(action)

        edit_menu = menu.addMenu("&Edit")
        for action in (self.a_add, self.a_mkdir, None, self.a_replace, self.a_rename,
                       self.a_perm, self.a_delete, None, self.a_search, self.a_refresh):
            edit_menu.addSeparator() if action is None else edit_menu.addAction(action)

        tools_menu = menu.addMenu("&Tools")
        for action in (self.a_debloat, self.a_simplify, None, self.a_readonly, self.a_about):
            tools_menu.addSeparator() if action is None else tools_menu.addAction(action)

    def _build_ui(self):
        bar = QToolBar("Main")
        bar.setIconSize(QSize(16, 16))
        bar.setMovable(False)
        bar.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.addToolBar(bar)
        for action in (self.a_open, self.a_backup, self.a_add, self.a_mkdir, self.a_extract,
                       self.a_replace, self.a_rename, self.a_perm, self.a_delete, self.a_debloat,
                       self.a_search, self.a_export):
            bar.addAction(action)

        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        bar.addWidget(spacer)
        self.pill = QLabel("no image")
        self.pill.setObjectName("pill")
        bar.addWidget(self.pill)

        splitter = QSplitter(Qt.Horizontal)

        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(10, 10, 6, 10)
        title = QLabel("IMAGE")
        title.setObjectName("subtle")
        left_layout.addWidget(title)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.itemExpanded.connect(self._tree_expanded)
        self.tree.itemClicked.connect(self._tree_clicked)
        left_layout.addWidget(self.tree, 1)
        self.stats = QLabel("")
        self.stats.setObjectName("subtle")
        self.stats.setWordWrap(True)
        left_layout.addWidget(self.stats)
        self.used = QProgressBar()
        self.used.setMaximum(100)
        self.used.setTextVisible(False)
        self.used.setFixedHeight(6)
        left_layout.addWidget(self.used)
        splitter.addWidget(left)

        centre = QWidget()
        centre_layout = QVBoxLayout(centre)
        centre_layout.setContentsMargins(6, 10, 6, 10)
        crumbs_row = QHBoxLayout()
        self.up = QPushButton("↑")
        self.up.setFixedWidth(38)
        self.up.clicked.connect(self.go_up)
        self.crumbs = QLineEdit()
        self.crumbs.setReadOnly(True)
        crumbs_row.addWidget(self.up)
        crumbs_row.addWidget(self.crumbs, 1)
        centre_layout.addLayout(crumbs_row)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Name", "Type", "Size"])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Fixed)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Fixed)
        self.table.setColumnWidth(1, 90)
        self.table.setColumnWidth(2, 110)
        self.table.itemDoubleClicked.connect(self.table_activated)
        self.table.itemSelectionChanged.connect(self.table_selection_changed)
        centre_layout.addWidget(self.table, 1)
        splitter.addWidget(centre)

        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(6, 10, 10, 10)
        self.preview_title = QLabel("FILE")
        self.preview_title.setObjectName("subtle")
        right_layout.addWidget(self.preview_title)
        self.preview_meta = QLabel("Select a file to preview it.")
        self.preview_meta.setObjectName("subtle")
        self.preview_meta.setWordWrap(True)
        right_layout.addWidget(self.preview_meta)
        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText("Text files open here and can be saved in place.")
        right_layout.addWidget(self.editor, 1)
        row = QHBoxLayout()
        self.save_btn = QPushButton("Save in place")
        self.save_btn.setObjectName("primary")
        self.save_btn.clicked.connect(self.save_inplace)
        self.replace_btn = QPushButton("Replace with file…")
        self.replace_btn.clicked.connect(self.replace_file)
        self.extract_btn = QPushButton("Extract…")
        self.extract_btn.clicked.connect(self.extract_file)
        row.addWidget(self.save_btn)
        row.addWidget(self.replace_btn)
        row.addWidget(self.extract_btn)
        right_layout.addLayout(row)
        splitter.addWidget(right)

        splitter.setSizes([260, 620, 420])
        self.setCentralWidget(splitter)

        self.log = QListWidget()
        self.log.setMaximumHeight(130)
        holder = QWidget()
        holder_layout = QVBoxLayout(holder)
        holder_layout.setContentsMargins(10, 0, 10, 6)
        label = QLabel("ACTIVITY")
        label.setObjectName("subtle")
        holder_layout.addWidget(label)
        holder_layout.addWidget(self.log)
        self.addDockWidget(Qt.BottomDockWidgetArea, self._dock(holder))

        self.progress = QProgressBar()
        self.progress.setMaximumWidth(140)
        self.progress.setVisible(False)
        self.statusBar().addPermanentWidget(self.progress)

    def _dock(self, widget):
        from PySide6.QtWidgets import QDockWidget
        dock = QDockWidget("Activity", self)
        dock.setTitleBarWidget(QWidget())
        dock.setWidget(widget)
        dock.setFeatures(QDockWidget.NoDockWidgetFeatures)
        return dock

    # ------------------------------------------------------------------ helpers

    def status(self, message: str):
        self.statusBar().showMessage(message)

    def log_line(self, message: str):
        self.log.insertItem(0, message)
        while self.log.count() > 200:
            self.log.takeItem(self.log.count() - 1)

    def _set_enabled(self, on: bool):
        for action in (self.a_backup, self.a_add, self.a_mkdir, self.a_extract, self.a_replace,
                       self.a_rename, self.a_perm, self.a_delete, self.a_debloat, self.a_simplify,
                       self.a_search, self.a_export, self.a_refresh):
            action.setEnabled(on)

    def _run(self, fn, on_done, label="Working…", *args, **kwargs):
        self.progress.setVisible(True)
        self.progress.setRange(0, 0)
        self.status(label)
        worker = Worker(fn, *args, **kwargs)
        worker.done.connect(lambda result: (self._finish(), on_done(result)))
        worker.failed.connect(lambda message: (self._finish(), self.fail(message)))
        worker.finished.connect(lambda: self._workers.remove(worker) if worker in self._workers else None)
        self._workers.append(worker)
        worker.start()

    def _finish(self):
        self.progress.setVisible(False)
        self.status("Ready.")

    def fail(self, message: str):
        self.status("Failed: " + message)
        self.log_line("✗ " + message)
        QMessageBox.warning(self, "That did not work", message)

    # --------------------------------------------------------------------- open

    def open_dialog(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open a disk image", "",
                                              IMAGE_FILTER)
        if path:
            self.open_image(path)

    def open_image(self, path: str):
        self._run(self._open_worker, self._opened, f"Opening {os.path.basename(path)}…", path)

    def _open_worker(self, path):
        self.session.open(path, writable=True)
        return self.session.state()

    def _opened(self, state):
        self._set_enabled(True)
        self.add_file_enabled = True
        self.cwd = "/"
        self.populate_tree()
        self.navigate("/")
        self.update_stats()
        self.log_line(f"Opened {state['name']} ({state['container']})")
        self.status(f"{state['name']} · {state['container']} · "
                    f"{'read/write' if state.get('writable') else 'read-only'}")

    def update_stats(self):
        state = self.session.state()
        if not state.get("opened"):
            return
        stats = state["stats"]
        used = stats.get("used_bytes", 0)
        total = stats.get("total_bytes", 0) or 1
        self.pill.setText(f"{state['container']} · {os.path.basename(state['path'])}")
        if self.session.iso is not None:
            self.stats.setText(f"ISO9660\n{human(total)} total\nlabel {stats.get('label') or '—'}")
        else:
            self.stats.setText(
                f"{human(used)} used · {human(stats.get('free_bytes', 0))} free\n"
                f"{stats.get('inodes', 0) - stats.get('free_inodes', 0)} of {stats.get('inodes', 0)} inodes\n"
                f"block {human(stats.get('block_size', 0))}"
            )
        self.used.setValue(int(used / total * 100))

    # --------------------------------------------------------------------- tree

    def populate_tree(self):
        self.tree.clear()
        root = QTreeWidgetItem(["/"])
        root.setData(0, Qt.UserRole, "/")
        self.tree.addTopLevelItem(root)
        self._fill_tree_item(root, "/")
        root.setExpanded(True)

    def _fill_tree_item(self, item, path):
        if item.childCount():
            return
        try:
            entries = [e for e in self.session.list_dir(path) if e["type"] == "dir"]
        except Exception:
            return
        for entry in entries[:400]:
            child = QTreeWidgetItem([entry["name"]])
            child.setData(0, Qt.UserRole, entry["path"])
            child.setData(0, Qt.UserRole + 1, False)
            item.addChild(child)

    def _tree_expanded(self, item):
        path = item.data(0, Qt.UserRole)
        if path and not item.data(0, Qt.UserRole + 1):
            self._fill_tree_item(item, path)
            item.setData(0, Qt.UserRole + 1, True)

    def _tree_clicked(self, item, _column):
        path = item.data(0, Qt.UserRole)
        if path:
            self.navigate(path)

    # ------------------------------------------------------------------- table

    def navigate(self, path: str):
        try:
            entries = self.session.list_dir(path)
        except Exception as exc:
            self.fail(str(exc))
            return
        self.cwd = path
        self.crumbs.setText(path)
        self.table.setRowCount(len(entries))
        for row, entry in enumerate(entries):
            name_item = QTableWidgetItem(("▸ " if entry["type"] == "dir" else "· ") + entry["name"])
            name_item.setData(Qt.UserRole, entry["path"])
            name_item.setData(Qt.UserRole + 1, entry["type"])
            self.table.setItem(row, 0, name_item)
            self.table.setItem(row, 1, QTableWidgetItem(entry["type"]))
            size_item = QTableWidgetItem("—" if entry["type"] == "dir" else human(entry["size"]))
            size_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.table.setItem(row, 2, size_item)
        self.table.clearSelection()
        self.current_file = None
        self.editor.setPlainText("")
        self.preview_title.setText("FILE")
        self.preview_meta.setText("Select a file to preview it.")
        self.status(f"{len(entries)} items in {path}")

    def go_up(self):
        parts = [p for p in self.cwd.split("/") if p]
        if not parts:
            return
        self.navigate("/" + "/".join(parts[:-1]))

    def selected_entry(self):
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        return {"path": item.data(Qt.UserRole), "type": item.data(Qt.UserRole + 1)}

    def selected_entries(self):
        out = []
        for index in self.table.selectionModel().selectedRows():
            item = self.table.item(index.row(), 0)
            out.append({"path": item.data(Qt.UserRole), "type": item.data(Qt.UserRole + 1)})
        return out

    def table_activated(self, item):
        entry = self.selected_entry()
        if entry and entry["type"] == "dir":
            self.navigate(entry["path"])
        elif entry:
            self.preview(entry["path"])

    def table_selection_changed(self):
        entry = self.selected_entry()
        if entry and entry["type"] != "dir":
            self.preview(entry["path"])
        else:
            self.current_file = None
            self.editor.setPlainText("")
            self.preview_title.setText("FILE")
            self.preview_meta.setText("Select a file to preview it.")

    # ----------------------------------------------------------------- preview

    def preview(self, path: str):
        try:
            data = self.session.read_text(path)
        except Exception as exc:
            self.preview_meta.setText(str(exc))
            return
        self.current_file = path
        self.preview_title.setText(path)
        writable = self.session.allow_write and self.session.iso is None
        mode_text = ""
        try:
            info = self.session.fs.stat(path) if self.session.iso is None else None
            if info:
                mode_text = " · mode " + oct(info["mode"] & 0o7777)[2:]
        except Exception:
            mode_text = ""
        if data["text"] is None:
            self.current_is_text = False
            self.editor.setPlainText("")
            self.preview_meta.setText(
                f"{human(data['size'])}{mode_text} · binary file — use Extract to save it")
            self.save_btn.setVisible(False)
        else:
            self.current_is_text = True
            self.editor.setPlainText(data["text"])
            capacity = data.get("capacity") or data["size"]
            self.preview_meta.setText(
                f"{human(data['size'])}{mode_text} · fits {human(capacity)} in place, grows if longer · "
                + ("writable" if writable else "read-only")
            )
            self.save_btn.setVisible(writable)
        self.replace_btn.setVisible(writable)

    def save_inplace(self):
        if not self.current_file or not self.current_is_text:
            return
        try:
            self.session.write_text(self.current_file, self.editor.toPlainText())
            self.log_line(f"Saved {self.current_file}")
            self.status("Saved in place.")
            self.refresh()
        except Exception as exc:
            self.fail(str(exc))

    def refresh(self):
        if self.session.path:
            self.navigate(self.cwd)
            self.update_stats()
            self.populate_tree()

    # ------------------------------------------------------------------ actions

    def make_backup(self):
        try:
            path = self.session.backup()
            self.log_line(f"Backup → {os.path.basename(path)}")
            self.status("Backup written next to the image.")
        except Exception as exc:
            self.fail(str(exc))

    def _target_name(self, local_file):
        return os.path.basename(local_file).replace("\\", "/")

    def add_file(self):
        entry = self.selected_entry()
        base = entry["path"] if entry and entry["type"] == "dir" else self.cwd
        path, _ = QFileDialog.getOpenFileName(self, f"Add a file to {base}", "")
        if not path:
            return
        target = base.rstrip("/") + "/" + self._target_name(path)
        self._run(self.session.add_local_file, self._added, f"Adding {os.path.basename(path)}…",
                  target, path)

    def _added(self, ino):
        self.log_line(f"Added file (inode {ino})")
        self.refresh()
        self.status("File added.")

    def make_folder(self):
        from PySide6.QtWidgets import QInputDialog
        name, ok = QInputDialog.getText(self, "New folder", "Folder name:")
        if not ok or not name.strip():
            return
        target = self.cwd.rstrip("/") + "/" + name.strip()
        try:
            self.session.make_dir(target)
            self.log_line(f"Created folder {target}")
            self.refresh()
        except Exception as exc:
            if "hash-indexed" in str(exc):
                self.offer_simplify(exc)
            else:
                self.fail(str(exc))

    def replace_file(self):
        entry = self.selected_entry()
        if not entry or entry["type"] == "dir":
            return
        path, _ = QFileDialog.getOpenFileName(self, f"Replace {entry['path']} with…", "")
        if not path:
            return
        self._run(self.session.replace_with_local_file, lambda _: (self.log_line("Replaced file"),
                                                                  self.refresh(), self.status("File replaced.")),
                  "Replacing…", entry["path"], path)

    def extract_file(self):
        entry = self.selected_entry()
        if not entry or entry["type"] == "dir":
            return
        target, _ = QFileDialog.getSaveFileName(self, "Extract to…", os.path.basename(entry["path"]))
        if not target:
            return
        try:
            size = self.session.extract(entry["path"], target)
            self.log_line(f"Extracted {entry['path']} ({human(size)})")
            self.status(f"Saved to {target}")
        except Exception as exc:
            self.fail(str(exc))

    def set_permissions(self):
        from PySide6.QtWidgets import QInputDialog
        entry = self.selected_entry()
        if not entry:
            return
        if self.session.iso is not None:
            self.fail("ISO images are read-only")
            return
        try:
            info = self.session.fs.stat(entry["path"])
        except Exception as exc:
            self.fail(str(exc))
            return
        if info is None:
            self.fail("nothing selected")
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
            self.fail("that is not an octal number (try 644 or 755)")
            return
        try:
            result = self.session.chmod(entry["path"], mode)
            self.log_line(f"chmod {oct(result & 0o7777)[2:]} {entry['path']}")
            self.refresh()
            self.preview(entry["path"]) if entry["type"] != "dir" else None
        except Exception as exc:
            self.fail(str(exc))

    def rename_entry(self):
        from PySide6.QtWidgets import QInputDialog
        entry = self.selected_entry()
        if not entry:
            return
        name, ok = QInputDialog.getText(self, "Rename", "New name:", text=os.path.basename(entry["path"]))
        if not ok or not name.strip():
            return
        try:
            self.session.rename(entry["path"], name.strip())
            self.log_line(f"Renamed to {name.strip()}")
            self.refresh()
        except Exception as exc:
            if "hash-indexed" in str(exc):
                self.offer_simplify(exc)
            else:
                self.fail(str(exc))

    def delete_entry(self):
        entries = self.selected_entries()
        if not entries:
            return
        names = ", ".join(os.path.basename(e["path"]) for e in entries[:6])
        if QMessageBox.question(
                self, "Delete from image",
                f"Delete {len(entries)} item(s) from this image?\n\n{names}\n\n"
                "A backup is written before the first change.",
        ) != QMessageBox.Yes:
            return
        paths = [e["path"] for e in entries]
        self._run(self.session.apply, self._deleted, "Deleting…", paths, True)

    def _deleted(self, result):
        for path in result["removed"]:
            self.log_line(f"Deleted {path}")
        for error in result["errors"]:
            self.log_line("✗ " + error)
        self.update_stats()
        self.refresh()
        self.status(f"Removed {len(result['removed'])} item(s), freed {human(result['freed_bytes'])}")
        if result["errors"]:
            self.fail("\n".join(result["errors"]))

    def debloat(self):
        dialog = DebloatDialog(self.session, self)
        if dialog.exec() != QDialog.Accepted:
            return
        paths = dialog.selected_paths()
        if not paths:
            self.status("Nothing selected.")
            return
        self._run(self.session.apply, self._deleted, f"Removing {len(paths)} item(s)…", paths, True)

    def simplify(self):
        entry = self.selected_entry()
        path = entry["path"] if entry and entry["type"] == "dir" else self.cwd
        if QMessageBox.question(
                self, "Simplify folder index",
                f"Rebuild {path} as a simple (non-indexed) directory?\n\n"
                "This is what makes it possible to add files there. The entries are kept; "
                "only the hash index is dropped. A backup is written first.",
        ) != QMessageBox.Yes:
            return
        self._run(self.session.simplify_index, lambda count: (self.log_line(f"Simplified {path}"),
                                                              self.refresh(),
                                                              self.status(f"{count} entries rebuilt")),
                  "Rebuilding directory…", path)

    def offer_simplify(self, exc):
        entry = self.selected_entry()
        path = entry["path"] if entry and entry["type"] == "dir" else self.cwd
        if QMessageBox.question(
                self, "This folder is hash-indexed",
                f"{exc}\n\nRebuild {path} as a simple directory now? Every entry is preserved "
                "and a backup is written first.",
        ) == QMessageBox.Yes:
            self._run(self.session.simplify_index, lambda count: (self.log_line(f"Simplified {path}"),
                                                                  self.refresh(),
                                                                  self.status(f"{count} entries rebuilt")),
                      "Rebuilding directory…", path)

    def search(self):
        dialog = SearchDialog(self.session, self)
        if dialog.exec() == QDialog.Accepted and dialog.result_path:
            path = dialog.result_path
            parent = "/" + "/".join([p for p in path.split("/") if p][:-1])
            self.navigate(parent)
            for row in range(self.table.rowCount()):
                item = self.table.item(row, 0)
                if item and item.data(Qt.UserRole) == path:
                    self.table.selectRow(row)
                    self.preview(path)
                    break

    def export_dialog(self):
        from PySide6.QtWidgets import QInputDialog
        formats = ["vhd (dynamic)", "vhdx", "vdi (VirtualBox)", "sparse img (Android)", "raw img"]
        choice, ok = QInputDialog.getItem(self, "Export / convert",
                                          "Write this image as:", formats, 0, False)
        if not ok:
            return
        fmt = choice.split(" ")[0]
        self._run(self.session.export, lambda path: (self.log_line(f"Exported {os.path.basename(path)}"),
                                                     self.status(f"Wrote {path}")),
                  f"Converting to {fmt}…", fmt)

    def toggle_readonly(self):
        readonly = self.a_readonly.isChecked()
        self.session.allow_write = not readonly
        if self.session.image is not None:
            self.session.image.writable = not readonly
        if self.session.fs is not None:
            self.session.fs.writable = not readonly
        self.log_line("Read-only mode ON" if readonly else "Read-only mode OFF")
        self.status("Changes are disabled." if readonly else "Changes are enabled.")

    def about(self):
        QMessageBox.information(
            self, "Armora Image Tool — what it can and cannot do",
            "READS and WRITES\n"
            "  • ext4 inside raw .img, Android sparse .img, VHD (fixed + dynamic),\n"
            "    VHDX (dynamic, no differencing), VDI, and MBR/GPT partition tables\n"
            "  • operations: browse, add file, new folder, replace, rename, delete,\n"
            "    edit text in place, extract, debloat, simplify folder index, convert\n\n"
            "READ-ONLY\n"
            "  • ISO9660 / Joliet images (browse + extract)\n\n"
            "NOT SUPPORTED\n"
            "  • erofs, f2fs, cramfs, QCOW2, VHDX with a parent disk\n"
            "  • repacking inside APKs; growing a file without free blocks\n\n"
            "SAFETY\n"
            "  • a .bak copy is written before the first change\n"
            "  • close BlueStacks/emulators before editing their disks\n"
            "  • every write is checked against e2fsck in the tool's self-test",
        )


def main(argv=None) -> int:
    argv = list(sys.argv if argv is None else argv)
    app = QApplication(argv)
    app.setApplicationName("Armora Image Tool")
    app.setStyleSheet(APP_QSS)
    palette = app.palette()
    palette.setColor(QPalette.Window, QColor("#0B0D14"))
    palette.setColor(QPalette.WindowText, QColor("#E8EDF6"))
    palette.setColor(QPalette.Base, QColor("#080B13"))
    palette.setColor(QPalette.Text, QColor("#E8EDF6"))
    palette.setColor(QPalette.Highlight, QColor("#1D2942"))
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
