from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from app.context import AppContext

from .. import theme
from ..format import local, ny
from ..widgets import Card, MutedLabel, SectionTitle
from .base import BasePage


class HistoryPage(BasePage):
    title = "HISTORY"
    subtitle = "COMPLETED WEEKS · PERMANENT RECORDS"

    def __init__(self, ctx: AppContext, parent=None):
        super().__init__(ctx, parent)
        self._challenges: list[dict] = []
        self._selected: dict | None = None
        self._loading = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 16, 24, 20)
        layout.setSpacing(10)

        splitter = QSplitter(Qt.Horizontal)
        layout.addWidget(splitter, 1)

        left = Card()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(14, 12, 14, 14)
        left_layout.addWidget(SectionTitle("Completed challenges"))
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["WEEK", "TITLE", "DIFFICULTY"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.table.itemSelectionChanged.connect(self._select)
        left_layout.addWidget(self.table)
        splitter.addWidget(left)

        right = Card()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(16, 12, 16, 14)
        right_layout.setSpacing(6)
        self.title_label = QLabel("Select a week")
        self.title_label.setStyleSheet(f"color: {theme.TEXT}; font-size: 16px; font-weight: 700;")
        right_layout.addWidget(self.title_label)
        self.meta = MutedLabel("")
        right_layout.addWidget(self.meta)
        self.stats_label = MutedLabel("")
        right_layout.addWidget(self.stats_label)

        self.subs = QTableWidget(0, 4)
        self.subs.setHorizontalHeaderLabels(["TIME", "PLAYER", "STATUS", "WARN"])
        self.subs.verticalHeader().setVisible(False)
        self.subs.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.subs.setShowGrid(False)
        self.subs.setAlternatingRowColors(True)
        header2 = self.subs.horizontalHeader()
        header2.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header2.setSectionResizeMode(1, QHeaderView.Stretch)
        header2.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        header2.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        right_layout.addWidget(self.subs, 1)

        open_button = QPushButton("OPEN IN SUBMISSIONS")
        open_button.setObjectName("Ghost")
        open_button.clicked.connect(self._open)
        right_layout.addWidget(open_button, alignment=Qt.AlignLeft)
        splitter.addWidget(right)
        splitter.setSizes([640, 620])

    # ------------------------------------------------------------------ #
    def on_show(self) -> None:
        self.refresh()

    def refresh(self) -> None:
        if self._loading:
            return
        self._loading = True
        self.run(lambda: self.ctx.api.challenges("completed"), self._apply, self._failed)

    def _failed(self, message: str) -> None:
        self._loading = False
        self.error.emit(message)

    def _apply(self, items: list[dict]) -> None:
        self._loading = False
        items.sort(key=lambda item: item.get("starts_at") or "", reverse=True)
        self._challenges = items
        self.table.setRowCount(len(items))
        for row, item in enumerate(items):
            values = [
                ny(item.get("starts_at"), "%d %b %Y"),
                item.get("title", ""),
                (item.get("difficulty") or "").upper(),
            ]
            for column, value in enumerate(values):
                cell = QTableWidgetItem(value)
                if column != 1:
                    cell.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(row, column, cell)

    def _select(self) -> None:
        row = self.table.currentRow()
        if row < 0 or row >= len(self._challenges):
            return
        challenge = self._challenges[row]
        self._selected = challenge
        self.title_label.setText(challenge.get("title", ""))
        self.meta.setText(
            f"{ny(challenge.get('starts_at'))} → {ny(challenge.get('ends_at'))}  ·  "
            f"{(challenge.get('difficulty') or '').upper()}"
        )
        stats = challenge.get("stats") or {}
        self.stats_label.setText(
            f"Participants {stats.get('participants', 0)} · attempts {stats.get('attempts', 0)} · "
            f"submissions {stats.get('submissions', 0)} · approved {stats.get('approved', 0)} · "
            f"rejected {stats.get('rejected', 0)}"
        )
        challenge_id = challenge.get("id")
        self.run(
            lambda: self.ctx.api.submissions(challenge_id=challenge_id),
            self._apply_subs,
            self.error.emit,
        )

    def _apply_subs(self, items: list[dict]) -> None:
        self.subs.setRowCount(len(items))
        for row, item in enumerate(items):
            values = [
                local(item.get("submitted_at"), "%d %b %H:%M"),
                item.get("player_name", ""),
                (item.get("status") or "").replace("_", " ").upper(),
                str(item.get("violations", 0)),
            ]
            for column, value in enumerate(values):
                cell = QTableWidgetItem(value)
                if column != 1:
                    cell.setTextAlignment(Qt.AlignCenter)
                self.subs.setItem(row, column, cell)

    def _open(self) -> None:
        if self._selected:
            self.ctx.filterSubmissions.emit(self._selected.get("id", ""))
