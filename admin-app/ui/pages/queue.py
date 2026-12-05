from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.context import AppContext

from .. import theme
from ..format import ny
from ..widgets import Card, MutedLabel, SectionTitle
from .base import BasePage


class QueuePage(BasePage):
    title = "CHALLENGE QUEUE"
    subtitle = "DRAFTS AND SCHEDULED WEEKS · ONE ACTIVE CHALLENGE AT A TIME"

    def __init__(self, ctx: AppContext, parent=None):
        super().__init__(ctx, parent)
        self._items: list[dict] = []
        self._loading = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 18, 24, 24)
        layout.setSpacing(12)

        card = Card()
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(18, 14, 18, 16)
        card_layout.setSpacing(10)
        card_layout.addWidget(SectionTitle("Future challenges"))

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["POS", "WEEK", "TITLE", "DIFFICULTY", "STATUS"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.table.itemSelectionChanged.connect(self._update_buttons)
        self.table.doubleClicked.connect(lambda *_: self._edit())
        card_layout.addWidget(self.table, 1)

        buttons = QHBoxLayout()
        self.edit_button = QPushButton("EDIT")
        self.edit_button.clicked.connect(self._edit)
        self.publish_button = QPushButton("PUBLISH")
        self.publish_button.setObjectName("Primary")
        self.publish_button.clicked.connect(self._publish)
        self.cancel_button = QPushButton("CANCEL")
        self.cancel_button.setObjectName("Danger")
        self.cancel_button.clicked.connect(self._cancel)
        self.delete_button = QPushButton("DELETE")
        self.delete_button.setObjectName("Danger")
        self.delete_button.clicked.connect(self._delete)
        self.up_button = QPushButton("↑")
        self.up_button.setFixedWidth(38)
        self.up_button.clicked.connect(lambda: self._move(-1))
        self.down_button = QPushButton("↓")
        self.down_button.setFixedWidth(38)
        self.down_button.clicked.connect(lambda: self._move(1))

        buttons.addWidget(self.edit_button)
        buttons.addWidget(self.publish_button)
        buttons.addWidget(self.cancel_button)
        buttons.addWidget(self.delete_button)
        buttons.addStretch(1)
        buttons.addWidget(self.up_button)
        buttons.addWidget(self.down_button)
        card_layout.addLayout(buttons)
        layout.addWidget(card, 1)

        layout.addWidget(
            MutedLabel(
                "Drafts can be edited freely. Publishing schedules the challenge for its Monday "
                "00:00 America/New_York window. Reordering only changes the future queue."
            )
        )

        self._update_buttons()

    # ------------------------------------------------------------------ #
    def on_show(self) -> None:
        self.refresh()

    def refresh(self) -> None:
        if self._loading:
            return
        self._loading = True
        self.run(self.ctx.api.challenges, self._apply, self._failed)

    def _failed(self, message: str) -> None:
        self._loading = False
        self.error.emit(message)

    def _apply(self, items: list[dict]) -> None:
        self._loading = False
        future = [
            item
            for item in items
            if item.get("status") in {"draft", "scheduled", "cancelled"}
        ]
        future.sort(key=lambda item: (item.get("queue_position") or 0, item.get("starts_at") or ""))
        self._items = future
        self.table.setRowCount(len(future))
        for row, item in enumerate(future):
            values = [
                str(row + 1),
                ny(item.get("starts_at"), "%d %b"),
                item.get("title", ""),
                (item.get("difficulty") or "").upper(),
                (item.get("status") or "").upper(),
            ]
            for column, value in enumerate(values):
                cell = QTableWidgetItem(value)
                if column in (0, 1, 3, 4):
                    cell.setTextAlignment(Qt.AlignCenter)
                if (item.get("status") or "") == "cancelled":
                    cell.setForeground(Qt.gray)
                self.table.setItem(row, column, cell)
        if future:
            self.table.selectRow(0)
        self._update_buttons()

    def _selected(self) -> dict | None:
        row = self.table.currentRow()
        if 0 <= row < len(self._items):
            return self._items[row]
        return None

    def _update_buttons(self) -> None:
        item = self._selected()
        status = (item or {}).get("status")
        can_edit = status in {"draft", "scheduled"}
        self.edit_button.setEnabled(can_edit)
        self.publish_button.setEnabled(status == "draft")
        self.cancel_button.setEnabled(status == "scheduled")
        self.delete_button.setEnabled(status in {"draft", "cancelled"})
        row = self.table.currentRow()
        self.up_button.setEnabled(bool(item) and row > 0)
        self.down_button.setEnabled(bool(item) and row < len(self._items) - 1)

    # ------------------------------------------------------------------ #
    def _edit(self) -> None:
        item = self._selected()
        if item:
            self.ctx.editChallenge.emit(item)

    def _publish(self) -> None:
        item = self._selected()
        if not item:
            return
        if QMessageBox.question(
            self,
            "Publish challenge",
            f"Schedule '{item.get('title')}' for its weekly window?",
        ) != QMessageBox.Yes:
            return
        challenge_id = item["id"]
        self.run(
            lambda: self.ctx.api.publish_challenge(challenge_id),
            lambda _: (self.note("Challenge scheduled."), self.refresh()),
            self.error.emit,
        )

    def _cancel(self) -> None:
        item = self._selected()
        if not item:
            return
        if QMessageBox.question(
            self,
            "Cancel challenge",
            f"Cancel the scheduled challenge '{item.get('title')}'?",
        ) != QMessageBox.Yes:
            return
        challenge_id = item["id"]
        self.run(
            lambda: self.ctx.api.cancel_challenge(challenge_id),
            lambda _: (self.note("Challenge cancelled."), self.refresh()),
            self.error.emit,
        )

    def _delete(self) -> None:
        item = self._selected()
        if not item:
            return
        if QMessageBox.question(
            self,
            "Delete draft",
            f"Delete '{item.get('title')}' permanently?",
        ) != QMessageBox.Yes:
            return
        challenge_id = item["id"]
        self.run(
            lambda: self.ctx.api.delete_challenge(challenge_id),
            lambda _: (self.note("Draft deleted."), self.refresh()),
            self.error.emit,
        )

    def _move(self, delta: int) -> None:
        row = self.table.currentRow()
        target = row + delta
        if row < 0 or target < 0 or target >= len(self._items):
            return
        item = self._items[row]
        self.run(
            lambda: self.ctx.api.reorder_challenge(item["id"], target + 1),
            lambda _: (self.note("Queue reordered."), self.refresh()),
            self.error.emit,
        )
