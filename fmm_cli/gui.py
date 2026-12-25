import shutil
import subprocess
import sys

from PyQt6.QtCore import Qt, QProcess
from PyQt6.QtGui import QTextCursor
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QWidget,
)

from .launch_options import LaunchOptions


def send_notification(title: str, message: str) -> None:
    if sys.platform == "darwin":
        script = f'display notification "{message}" with title "{title}"'
        command = ["osascript", "-e", script]
    elif shutil.which("notify-send"):
        command = ["notify-send", title, message]
    else:
        return

    try:
        subprocess.run(command, check=False)
    except OSError:
        pass


class MainWindow(QWidget):

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Free My Memory!!")

        self._user_stopped = False

        self.process = QProcess()
        self.process.readyReadStandardOutput.connect(self.handle_output)
        self.process.readyReadStandardError.connect(self.handle_error)
        self.process.finished.connect(self.process_finished)
        self.process.errorOccurred.connect(self.process_error)

        main_form = QFormLayout()

        self.delay_edit = QLineEdit("5")
        self.idle_edit = QLineEdit("60")
        self.mem_threshold_edit = QLineEdit("15")
        self.max_kills_edit = QLineEdit("1")
        self.max_runtime_edit = QLineEdit("")
        self.max_runtime_edit.setPlaceholderText("No limit")

        self.once_checkbox = QCheckBox("Run one scan and exit")
        self.dry_run_checkbox = QCheckBox("Log victims without stopping them")
        self.verbose_checkbox = QCheckBox("Verbose logging")

        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(2000)
        self.log_view.setMinimumHeight(200)
        self.log_view.setPlaceholderText("Logs will appear here")

        buttons_row = QHBoxLayout()

        self.start_button = QPushButton("Start")
        self.start_button.clicked.connect(self.run_script)
        buttons_row.addWidget(self.start_button)

        self.stop_button = QPushButton("Stop")
        self.stop_button.setEnabled(False)
        self.stop_button.clicked.connect(self.stop_script)
        buttons_row.addWidget(self.stop_button)

        main_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        main_form.addRow("Delay (seconds)", self.delay_edit)
        main_form.addRow("Idle time before stopping (seconds)", self.idle_edit)
        main_form.addRow("Memory threshold (available %)", self.mem_threshold_edit)
        main_form.addRow("Max kills per scan", self.max_kills_edit)
        main_form.addRow("Max runtime (seconds, blank = no limit)", self.max_runtime_edit)
        main_form.addRow(self.once_checkbox)
        main_form.addRow(self.dry_run_checkbox)
        main_form.addRow(self.verbose_checkbox)
        main_form.addRow(buttons_row)
        main_form.addRow(self.log_view)

        self.setLayout(main_form)
        self.resize(560, 600)
        self.show()

    @staticmethod
    def _parse_number(label: str, text: str) -> float:
        try:
            return float(text)
        except ValueError:
            raise ValueError(f"{label} must be a number") from None

    def _parse_int(self, label: str, text: str) -> int:
        try:
            return int(text)
        except ValueError:
            raise ValueError(f"{label} must be a whole number") from None

    def _parse_optional_number(self, label: str, text: str) -> float | None:
        if not text.strip():
            return None
        return self._parse_number(label, text)

    def run_script(self):
        try:
            options = LaunchOptions(
                delay=self._parse_number("Delay", self.delay_edit.text()),
                idle_seconds=self._parse_number(
                    "Idle time", self.idle_edit.text()
                ),
                mem_threshold=self._parse_number(
                    "Memory threshold", self.mem_threshold_edit.text()
                ),
                max_kills=self._parse_int(
                    "Max kills", self.max_kills_edit.text()
                ),
                max_runtime=self._parse_optional_number(
                    "Max runtime", self.max_runtime_edit.text()
                ),
                once=self.once_checkbox.isChecked(),
                dry_run=self.dry_run_checkbox.isChecked(),
                verbose=self.verbose_checkbox.isChecked(),
            )
            cli_args = options.to_cli_args()
        except ValueError as error:
            QMessageBox.warning(self, "Invalid settings", str(error))
            return

        self._user_stopped = False
        self.log_view.clear()
        self.start_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.process.start(sys.executable, ["-m", "fmm_cli", *cli_args])

    def stop_script(self):
        self._user_stopped = True
        if self.process.state() != QProcess.ProcessState.NotRunning:
            self.process.kill()
        else:
            self.start_button.setEnabled(True)
            self.stop_button.setEnabled(False)

    def process_finished(self, exit_code: int, exit_status: QProcess.ExitStatus):
        self.handle_output()
        self.handle_error()
        user_stopped = self._user_stopped
        self._user_stopped = False
        self.start_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        if not user_stopped:
            send_notification("free-my-memory", "Script stopped")

    def process_error(self, error: QProcess.ProcessError):
        if error == QProcess.ProcessError.FailedToStart:
            self.start_button.setEnabled(True)
            self.stop_button.setEnabled(False)
            QMessageBox.warning(
                self,
                "Failed to start",
                self.process.errorString(),
            )

    def _append_log(self, text: str) -> None:
        if not text:
            return
        cursor = self.log_view.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertText(text)
        self.log_view.setTextCursor(cursor)
        self.log_view.ensureCursorVisible()

    def handle_output(self):
        data = self.process.readAllStandardOutput()
        self._append_log(bytes(data).decode("utf-8", errors="replace"))

    def handle_error(self):
        data = self.process.readAllStandardError()
        self._append_log(bytes(data).decode("utf-8", errors="replace"))


def run_gui() -> int:
    app = QApplication([sys.argv[0]])
    window = MainWindow()
    return app.exec()


if __name__ == "__main__":
    sys.exit(run_gui())
