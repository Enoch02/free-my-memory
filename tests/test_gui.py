import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PyQt6")

from PyQt6.QtWidgets import QApplication

from fmm_cli.gui import MainWindow


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_logs_are_appended_to_the_ui(app):
    window = MainWindow()

    window._append_log("first line\n")
    window._append_log("second line")

    assert window.log_view.isReadOnly()
    assert window.log_view.toPlainText() == "first line\nsecond line"
    window.close()
