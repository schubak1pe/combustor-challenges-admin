from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from app.context import AppContext

from .. import theme
from ..widgets import Card, MutedLabel, SectionTitle
from .base import BasePage


class SettingsPage(BasePage):
    title = "SETTINGS"
    subtitle = "SHARED ATTEMPT RULES · ACCOUNT SECURITY"

    def __init__(self, ctx: AppContext, parent=None):
        super().__init__(ctx, parent)
        self._loading = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 16, 24, 24)
        layout.setSpacing(14)

        rules = Card()
        rules_layout = QVBoxLayout(rules)
        rules_layout.setContentsMargins(18, 14, 18, 18)
        rules_layout.setSpacing(10)
        rules_layout.addWidget(SectionTitle("Attempts and submissions"))
        self.open_attempts = QSpinBox()
        self.open_attempts.setRange(1, 10)
        rules_layout.addWidget(_field("Open attempts per player per challenge", self.open_attempts))

        self.allow_resubmit = QCheckBox("Allow a new attempt after a rejection")
        rules_layout.addWidget(self.allow_resubmit)
        self.require_screenshot = QCheckBox("Require a screenshot on every submission")
        rules_layout.addWidget(self.require_screenshot)

        self.limit_label = MutedLabel("")
        rules_layout.addWidget(self.limit_label)

        if ctx.can("settings:write"):
            save = QPushButton("SAVE SETTINGS")
            save.setObjectName("Primary")
            save.clicked.connect(self._save)
            rules_layout.addWidget(save, alignment=Qt.AlignLeft)
        layout.addWidget(rules)

        password = Card()
        password_layout = QVBoxLayout(password)
        password_layout.setContentsMargins(18, 14, 18, 18)
        password_layout.setSpacing(8)
        password_layout.addWidget(SectionTitle("Your password"))
        self.current_password = QLineEdit()
        self.current_password.setEchoMode(QLineEdit.Password)
        self.new_password = QLineEdit()
        self.new_password.setEchoMode(QLineEdit.Password)
        self.confirm_password = QLineEdit()
        self.confirm_password.setEchoMode(QLineEdit.Password)
        password_layout.addWidget(_field("Current password", self.current_password))
        password_layout.addWidget(_field("New password (8+ characters)", self.new_password))
        password_layout.addWidget(_field("Repeat new password", self.confirm_password))
        change = QPushButton("CHANGE PASSWORD")
        change.clicked.connect(self._change_password)
        password_layout.addWidget(change, alignment=Qt.AlignLeft)
        layout.addWidget(password)

        info = Card()
        info_layout = QVBoxLayout(info)
        info_layout.setContentsMargins(18, 14, 18, 18)
        info_layout.setSpacing(4)
        info_layout.addWidget(SectionTitle("Session"))
        info_layout.addWidget(
            MutedLabel(
                f"Signed in as {ctx.display_name or ctx.username} ({ctx.role}).\n"
                "Roles: owner, admin, reviewer, viewer. Passwords are stored as scrypt hashes; "
                "changing one revokes every existing session."
            )
        )
        layout.addWidget(info)
        layout.addStretch(1)

    # ------------------------------------------------------------------ #
    def on_show(self) -> None:
        self._load()

    def _load(self) -> None:
        if self._loading:
            return
        self._loading = True
        self.run(self.ctx.api.settings, self._apply, self._failed)

    def _failed(self, message: str) -> None:
        self._loading = False
        self.error.emit(message)

    def _apply(self, data: dict) -> None:
        self._loading = False
        self.open_attempts.setValue(int(data.get("open_attempts_per_challenge", 1)))
        self.allow_resubmit.setChecked(bool(data.get("allow_new_attempt_after_reject", True)))
        self.require_screenshot.setChecked(bool(data.get("require_screenshot", True)))
        limit = int(data.get("max_screenshot_bytes", 0))
        self.limit_label.setText(
            f"Server screenshot limit: {limit / (1024 * 1024):.1f} MiB"
        )
        writable = self.ctx.can("settings:write")
        self.open_attempts.setEnabled(writable)
        self.allow_resubmit.setEnabled(writable)
        self.require_screenshot.setEnabled(writable)

    def _save(self) -> None:
        payload = {
            "open_attempts_per_challenge": self.open_attempts.value(),
            "allow_new_attempt_after_reject": self.allow_resubmit.isChecked(),
            "require_screenshot": self.require_screenshot.isChecked(),
        }
        self.run(
            lambda: self.ctx.api.save_settings(payload),
            lambda _: (self.note("Settings saved."), self._load()),
            self.error.emit,
        )

    def _change_password(self) -> None:
        current = self.current_password.text()
        new = self.new_password.text()
        confirm = self.confirm_password.text()
        if len(new) < 8:
            self.error.emit("The new password needs at least 8 characters.")
            return
        if new != confirm:
            self.error.emit("The new passwords do not match.")
            return
        self.run(
            lambda: self.ctx.api.change_password(current, new),
            self._password_changed,
            self.error.emit,
        )

    def _password_changed(self, _) -> None:
        self.note("Password changed. Sign in again.")
        window = self.window()
        if hasattr(window, "_sign_out"):
            window._sign_out()


def _field(label: str, widget) -> QWidget:
    container = QWidget()
    layout = QVBoxLayout(container)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(3)
    caption = QLabel(label.upper())
    caption.setStyleSheet(
        f"color: {theme.MUTED}; font-size: 8px; font-weight: 700; letter-spacing: 1px;"
    )
    layout.addWidget(caption)
    layout.addWidget(widget)
    return container
