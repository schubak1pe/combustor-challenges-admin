from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.context import AppContext
from services.api import Api, ApiError, load_server_url, save_server_url

from . import theme
from .async_utils import run_task
from .main_window import MainWindow
from .widgets import GridPanel, MutedLabel


class LoginWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Combustor Challenges — Administrator")
        self.resize(960, 580)
        self.setMinimumSize(880, 540)
        self._main: MainWindow | None = None

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        root.addWidget(self._build_brand(), 5)
        root.addWidget(self._build_form(), 4)

    # ------------------------------------------------------------------ #
    def _build_brand(self) -> QWidget:
        panel = GridPanel()
        panel.setStyleSheet(
            f"QFrame#Card {{ background: {theme.BG_ALT}; border: none; border-right: 1px solid {theme.BORDER}; }}"
        )
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(46, 44, 46, 34)
        layout.setSpacing(0)

        tag = QLabel("WEEKLY ENGINE CAMPAIGN")
        tag.setStyleSheet(
            f"color: {theme.ACCENT}; font-size: 10px; font-weight: 700; letter-spacing: 3px;"
        )
        layout.addWidget(tag)
        layout.addSpacing(18)

        title = QLabel("COMBUSTOR")
        title.setStyleSheet(
            f"color: {theme.TEXT}; font-size: 42px; font-weight: 800; letter-spacing: 2px;"
        )
        layout.addWidget(title)

        subtitle = QLabel("CHALLENGES")
        subtitle.setStyleSheet(
            f"color: {theme.ACCENT}; font-size: 30px; font-weight: 300; letter-spacing: 10px;"
        )
        layout.addWidget(subtitle)

        layout.addSpacing(26)
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet(f"background: {theme.BORDER_LIGHT};")
        layout.addWidget(line)
        layout.addSpacing(18)

        body = MutedLabel(
            "Operations console for the weekly Combustor campaign.\n"
            "Publish challenges, watch submissions and review engines."
        )
        body.setStyleSheet(f"color: {theme.MUTED}; font-size: 11px; line-height: 1.5;")
        layout.addWidget(body)

        layout.addStretch(1)
        footer = QLabel("AUTHORIZED ADMINISTRATORS ONLY")
        footer.setStyleSheet(
            f"color: {theme.DIM}; font-size: 8px; font-weight: 700; letter-spacing: 2px;"
        )
        layout.addWidget(footer)
        version = QLabel("ADMIN CONSOLE 1.0 · EST/EDT WEEKLY CYCLE")
        version.setStyleSheet(f"color: {theme.DIM}; font-size: 8px; letter-spacing: 1px;")
        layout.addWidget(version)
        return panel

    def _build_form(self) -> QWidget:
        panel = QWidget()
        panel.setObjectName("LoginForm")
        panel.setStyleSheet(f"QWidget#LoginForm {{ background: {theme.BG}; }}")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(52, 54, 52, 36)
        layout.setSpacing(0)

        heading = QLabel("SIGN IN")
        heading.setObjectName("PageTitle")
        layout.addWidget(heading)

        caption = MutedLabel("Connect to the campaign backend with an administrator account.")
        layout.addWidget(caption)
        layout.addSpacing(26)

        layout.addWidget(self._field_label("BACKEND URL"))
        self.server = QLineEdit(load_server_url())
        self.server.setPlaceholderText("https://challenges.example.com")
        layout.addWidget(self.server)
        layout.addSpacing(14)

        layout.addWidget(self._field_label("USERNAME"))
        self.username = QLineEdit()
        self.username.setPlaceholderText("owner")
        layout.addWidget(self.username)
        layout.addSpacing(14)

        layout.addWidget(self._field_label("PASSWORD"))
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        self.password.setPlaceholderText("••••••••")
        self.password.returnPressed.connect(self._login)
        layout.addWidget(self.password)
        layout.addSpacing(12)

        row = QHBoxLayout()
        self.remember = QCheckBox("Remember server")
        self.remember.setChecked(True)
        row.addWidget(self.remember)
        row.addStretch(1)
        self.test_button = QPushButton("TEST")
        self.test_button.setObjectName("Ghost")
        self.test_button.clicked.connect(self._test)
        row.addWidget(self.test_button)
        layout.addLayout(row)

        layout.addSpacing(18)
        self.button = QPushButton("CONNECT")
        self.button.setObjectName("Primary")
        self.button.setMinimumHeight(40)
        self.button.clicked.connect(self._login)
        layout.addWidget(self.button)

        self.status = QLabel("")
        self.status.setWordWrap(True)
        self.status.setStyleSheet(f"color: {theme.RED}; font-size: 10px;")
        layout.addWidget(self.status)

        layout.addStretch(1)
        hint = QLabel("Press Enter to connect · HTTPS recommended")
        hint.setStyleSheet(f"color: {theme.DIM}; font-size: 9px;")
        layout.addWidget(hint)
        return panel

    @staticmethod
    def _field_label(text: str) -> QLabel:
        label = QLabel(text)
        label.setStyleSheet(
            f"color: {theme.MUTED}; font-size: 9px; font-weight: 700; letter-spacing: 1px;"
        )
        return label

    # ------------------------------------------------------------------ #
    def _test(self) -> None:
        url = self.server.text().strip().rstrip("/")
        api = Api(url, timeout=8)
        self.status.setStyleSheet(f"color: {theme.MUTED}; font-size: 10px;")
        self.status.setText("Contacting backend…")
        run_task(
            api.health,
            lambda data: self.status.setText(
                f"Backend OK · server time {data.get('server_time', '?')}"
            ),
            lambda error: self._show_error(error),
            owner=self,
        )

    def _login(self) -> None:
        url = self.server.text().strip().rstrip("/")
        username = self.username.text().strip()
        password = self.password.text()
        if not url.startswith(("http://", "https://")):
            self._show_error("The backend URL must start with http:// or https://")
            return
        if not username or not password:
            self._show_error("Enter the administrator username and password.")
            return

        self.button.setEnabled(False)
        self.button.setText("CONNECTING…")
        self.status.setStyleSheet(f"color: {theme.MUTED}; font-size: 10px;")
        self.status.setText("Authenticating…")

        api = Api(url)

        def work():
            token = api.login(username, password)
            me = api.me()
            try:
                api.catalog_latest()
            except ApiError:
                pass
            return token, me, api

        run_task(work, self._success, self._failure, owner=self)

    def _failure(self, error: str) -> None:
        self.button.setEnabled(True)
        self.button.setText("CONNECT")
        self._show_error(error)

    def _success(self, result) -> None:
        token, me, api = result
        if self.remember.isChecked():
            save_server_url(self.server.text().strip())
        ctx = AppContext(api, me)
        self._main = MainWindow(ctx)
        self._main.show()
        run_task(ctx.fetch_catalog, lambda _: None, lambda _: None, owner=self)
        self.close()

    def _show_error(self, message: str) -> None:
        self.status.setStyleSheet(f"color: {theme.RED}; font-size: 10px;")
        self.status.setText(message)

    def closeEvent(self, event):  # noqa: N802
        if self._main is None or not self._main.isVisible():
            QApplication.instance().quit()
        super().closeEvent(event)
