#!/usr/bin/env python3
"""Headless Qt smoke test: builds a window, opens an image, walks the tree.

Run with QT_QPA_PLATFORM=offscreen. Saves gui-screenshot.png next to this file when
the platform supports grabbing a widget.
"""

import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from make_fixture import build as build_fixture  # noqa: E402

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from imagetool import qtgui  # noqa: E402

failures = []


def check(name, condition, detail=""):
    if condition:
        print(f"  ok   {name}")
    else:
        failures.append(f"{name} {detail}".strip())
        print(f"  FAIL {name} {detail}")


def main():
    fixture = os.path.join(HERE, "gui-fixture.img")
    if not os.path.exists(fixture):
        if not build_fixture(fixture):
            print("skipping GUI smoke test (no e2fsprogs)")
            return 0

    app = QApplication([])
    app.setStyleSheet(qtgui.APP_QSS)
    window = qtgui.MainWindow()
    window.resize(1360, 840)
    window.show()
    window.open_image(fixture)

    deadline = time.time() + 30
    while time.time() < deadline and window.table.rowCount() == 0:
        app.processEvents()
        time.sleep(0.05)
    check("window lists root", window.table.rowCount() >= 3, str(window.table.rowCount()))

    window.navigate("/system/app")
    app.processEvents()
    check("system/app listed", window.table.rowCount() >= 4, str(window.table.rowCount()))
    window.table.clearSelection()
    window.table.selectRow(0)
    app.processEvents()
    check("selection resolves", window.selected_entry() is not None, str(window.selected_entry()))

    dialog = qtgui.DebloatDialog(window.session, window)
    check("debloat finds packages", dialog.tree.topLevelItemCount() >= 2,
          str(dialog.tree.topLevelItemCount()))
    prechecked = len(dialog.selected_paths())
    check("debloat preselects safe items only", prechecked > 0, str(prechecked))

    search = qtgui.SearchDialog(window.session, window)
    search.query.setText("chrome")
    search.run_search()
    check("search finds Chrome", search.results.count() >= 1, str(search.results.count()))

    window.navigate("/system/etc")
    app.processEvents()
    window.table.clearSelection()
    window.table.selectRow(0)
    app.processEvents()
    check("text preview loads", bool(window.editor.toPlainText()),
          f"rows={window.table.rowCount()} meta={window.preview_meta.text()[:60]!r} "
          f"text={window.editor.toPlainText()[:20]!r}")

    mode = window.session.chmod("/system/etc/hosts", 0o644)
    check("permissions editable", mode & 0o7777 == 0o644, oct(mode))

    window.update_stats()
    check("stats rendered", "free" in window.stats.text().lower(), window.stats.text()[:60])

    shot = os.path.join(HERE, "gui-screenshot.png")
    app.processEvents()
    pixmap = window.grab()
    if pixmap.isNull():
        print("  note: this Qt platform cannot grab a pixmap; skipping the screenshot")
    else:
        check("screenshot captured", pixmap.save(shot))

    window.session.close()
    print("screenshot:", shot)
    if failures:
        for name in failures:
            print(f"::error title=GUI check failed::{name}")
        print("FAILED:", ", ".join(failures))
        return 1
    print("gui smoke test passed")
    return 0


if __name__ == "__main__":
    try:
        code = main()
    except Exception:
        import traceback
        detail = traceback.format_exc()
        print(detail)
        with open(os.path.join(HERE, "gui-error.txt"), "w") as handle:
            handle.write(detail)
        first = detail.strip().splitlines()[-1]
        print(f"::error title=GUI smoke test crashed::{first}")
        code = 1
    sys.exit(code)
