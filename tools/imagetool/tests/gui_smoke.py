#!/usr/bin/env python3
"""Headless Qt smoke test: opens a fixture, walks it, and proves the UI does not block.

Run with QT_QPA_PLATFORM=offscreen. Saves gui-screenshot.png next to this file.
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
BULK = 120  # extra app folders, so "does it freeze on a real tree?" is actually tested


def check(name, condition, detail=""):
    if condition:
        print(f"  ok   {name}")
    else:
        failures.append(f"{name} {detail}".strip())
        print(f"  FAIL {name} {detail}")


def wait_for(app, predicate, timeout=30.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.02)
    app.processEvents()
    return predicate()


def main():
    fixture = os.path.join(HERE, "gui-fixture.img")
    if not os.path.exists(fixture):
        if not build_fixture(fixture, bulk=BULK):
            print("skipping GUI smoke test (no e2fsprogs)")
            return 0

    app = QApplication([])
    app.setStyleSheet(qtgui.APP_QSS)
    window = qtgui.MainWindow()
    window.resize(1420, 880)
    window.show()

    started = time.perf_counter()
    window.open_image(fixture)
    elapsed = time.perf_counter() - started
    check("opening an image returns immediately", elapsed < 0.5, f"{elapsed:.2f}s")

    check("root listing appears", wait_for(app, lambda: window.table.rowCount() >= 3),
          str(window.table.rowCount()))

    started = time.perf_counter()
    window.navigate("/system/app")
    listed = wait_for(app, lambda: window.cwd == "/system/app" and window.table.rowCount() > BULK)
    check("large folder lists quickly", listed and (time.perf_counter() - started) < 5.0,
          f"{time.perf_counter() - started:.2f}s, rows={window.table.rowCount()}")

    entries = window.session.list_dir("/system/app")
    started = time.perf_counter()
    window.session.list_dir("/system/app")
    direct = time.perf_counter() - started
    check("one listing reads one inode per entry", direct < 0.5, f"{direct:.3f}s for {len(entries)} entries")
    check("no implicit recursive sizes", all(e["size"] == 0 for e in entries if e["type"] == "dir"))

    window.table.clearSelection()
    window.table.selectRow(0)
    wait_for(app, lambda: window.selected_entry() is not None)
    check("selection resolves", window.selected_entry() is not None)

    window.show_page(1)
    window.load_debloat()
    ok = wait_for(app, lambda: len(window.debloat_checks) >= 2, timeout=30)
    check("debloat page fills", ok, str(len(window.debloat_checks)))
    check("safe items preselected", any(c.isChecked() for c in window.debloat_checks))
    check("apply enabled with a selection", window.apply_btn.isEnabled())

    window.show_page(2)
    app.processEvents()
    check("convert page present", window.export_status is not None)

    search = qtgui.SearchDialog(window.session, window)
    search.query.setText("chrome")
    search.run_search()
    check("search finds Chrome", search.results.count() >= 1, str(search.results.count()))

    window.show_page(0)
    window.navigate("/system/etc")
    wait_for(app, lambda: window.cwd == "/system/etc")
    window.table.clearSelection()
    window.table.selectRow(0)
    ok = wait_for(app, lambda: bool(window.editor.toPlainText()))
    check("text preview loads", ok,
          f"rows={window.table.rowCount()} meta={window.preview_meta.text()[:60]!r}")

    mode = window.session.chmod("/system/etc/hosts", 0o644)
    check("permissions editable", mode & 0o7777 == 0o644, oct(mode))

    window.update_stats()
    check("stats rendered", "free" in window.stats.text().lower(), window.stats.text()[:60])

    shot = os.path.join(HERE, "gui-screenshot.png")
    app.processEvents()
    window.show_page(0)
    wait_for(app, lambda: window.table.rowCount() > 0)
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
        print(f"::error title=GUI smoke test crashed::{detail.strip().splitlines()[-1]}")
        code = 1
    sys.exit(code)
