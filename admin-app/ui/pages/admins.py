from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from app.context import AppContext

from ..format import local
from ..widgets import Card, SectionTitle
from .base import BasePage

ROLES = ["owner", "admin", "reviewer", "viewer"]


class AdminsPage(BasePage):
    title = "ADMINISTRATORS"
    subtitle = "ACCOUNTS · ROLES · SHARED ACCESS"

    def __init__(self, ctx: AppContext, parent=None):
        super().__init__(ctx, parent)
        self._items: list[dict] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 16, 24, 20)
        layout.setSpacing(10)

        card = Card()
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(18, 14, 18, 16)
        card_layout.setSpacing(8)
        card_layout.addWidget(SectionTitle("Authorized accounts"))
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["USERNAME", "NAME", "ROLE", "ACTIVE", "LAST LOGIN"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        card_layout.addWidget(self.table)

        buttons = QHBoxLayout()
        self.new_button = QPushButton("NEW ADMIN")
        self.new_button.setObjectName("Primary")
        self.new_button.clicked.connect(self._create)
        self.role_button = QPushButton("CHANGE ROLE")
        self.role_button.clicked.connect(self._change_role)
        self.active_button = QPushButton("ACTIVATE / DEACTIVATE")
        self.active_button.clicked.connect(self._toggle)
        self.reset_button = QPushButton("RESET PASSWORD")
        self.reset_button.setObjectName("Danger")
        self.reset_button.clicked.connect(self._reset)
        buttons.addWidget(self.new_button)
        buttons.addWidget(self.role_button)
        buttons.addWidget(self.active_button)
        buttons.addWidget(self.reset_button)
        buttons.addStretch(1)
        card_layout.addLayout(buttons)
        layout.addWidget(card, 1)

    def on_show(self) -> None:
        self.refresh()

    def refresh(self) -> None:
        self.run(self.ctx.api.admins, self._apply, self.error.emit)

    def _apply(self, items: list[dict]) -> None:
        self._items = items
        self.table.setRowCount(len(items))
        for row, item in enumerate(items):
            values = [
                item.get("username", ""),
                item.get("display_name", ""),
                (item.get("role") or "").upper(),
                "YES" if item.get("active") else "NO",
                local(item.get("last_login_at"), "%d %b %H:%M") if item.get("last_login_at") else "never",
            ]
            for column, value in enumerate(values):
                cell = QTableWidgetItem(value)
                if column:
                    cell.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(row, column, cell)
        writable = self.ctx.is_owner()
        for button in (self.new_button, self.role_button, self.active_button, self.reset_button):
            button.setEnabled(writable)

    def _selected(self) -> dict | None:
        row = self.table.currentRow()
        if 0 <= row < len(self._items):
            return self._items[row]
        return None

    def _create(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("New administrator")
        layout = QVBoxLayout(dialog)
        form = QFormLayout()
        username = QLineEdit()
        name = QLineEdit()
        email = QLineEdit()
        password = QLineEdit()
        password.setEchoMode(QLineEdit.Password)
        role = QComboBox()
        role.addItems(ROLES)
        role.setCurrentText("reviewer")
        form.addRow("Username", username)
        form.addRow("Display name", name)
        form.addRow("Email", email)
        form.addRow("Role", role)
        form.addRow("Password (8+)", password)
        layout.addLayout(form)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if dialog.exec() != QDialog.Accepted:
            return
        payload = {
            "username": username.text().strip(),
            "display_name": name.text().strip(),
            "email": email.text().strip(),
            "password": password.text(),
            "role": role.currentText(),
        }
        self.run(
            lambda: self.ctx.api.create_admin(payload),
            lambda _: (self.note("Administrator created."), self.refresh()),
            self.error.emit,
        )

    def _change_role(self) -> None:
        item = self._selected()
        if not item:
            return
        role, ok = QInputDialog.getItem(
            self, "Change role", f"Role for {item.get('username')}", ROLES,
            ROLES.index(item.get("role", "viewer")), False,
        )
        if not ok:
            return
        self.run(
            lambda: self.ctx.api.patch_admin(item["id"], {"role": role}),
            lambda _: (self.note("Role updated."), self.refresh()),
            self.error.emit,
        )

    def _toggle(self) -> None:
        item = self._selected()
        if not item:
            return
        target = not item.get("active", True)
        if not target and QMessageBox.question(
            self, "Deactivate", f"Deactivate {item.get('username')}?"
        ) != QMessageBox.Yes:
            return
        self.run(
            lambda: self.ctx.api.patch_admin(item["id"], {"active": target}),
            lambda _: (self.note("Account updated."), self.refresh()),
            self.error.emit,
        )

    def _reset(self) -> None:
        item = self._selected()
        if not item:
            return
        password, ok = QInputDialog.getText(
            self,
            "Reset password",
            f"New password for {item.get('username')} (8+ characters)",
            QLineEdit.Password,
        )
        if not ok or not password:
            return
        if len(password) < 8:
            self.error.emit("The password needs at least 8 characters.")
            return
        self.run(
            lambda: self.ctx.api.reset_admin_password(item["id"], password),
            lambda _: self.note("Password reset. Existing sessions were revoked."),
            self.error.emit,
        )
