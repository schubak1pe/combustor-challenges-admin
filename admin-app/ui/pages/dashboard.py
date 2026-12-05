from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.context import AppContext

from .. import theme
from ..format import countdown, local, ny, parse_iso
from ..widgets import (
    ArcGauge,
    Card,
    MonoLabel,
    MutedLabel,
    Pill,
    SectionTitle,
    StatCard,
)
from .base import BasePage


class DashboardPage(BasePage):
    title = "DASHBOARD"
    subtitle = "WEEKLY CAMPAIGN OVERVIEW · AMERICA/NEW_YORK"

    def __init__(self, ctx: AppContext, parent=None):
        super().__init__(ctx, parent)
        self._loading = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        outer.addWidget(scroll)

        body = QWidget()
        scroll.setWidget(body)
        layout = QVBoxLayout(body)
        layout.setContentsMargins(24, 20, 24, 24)
        layout.setSpacing(16)

        # stat cards ---------------------------------------------------- #
        cards = QGridLayout()
        cards.setSpacing(12)
        self.cards: dict[str, StatCard] = {}
        definitions = [
            ("players", "Participants", theme.CYAN, "unique players"),
            ("pending", "Pending review", theme.AMBER, "waiting for an admin"),
            ("approved", "Approved", theme.GREEN, "accepted submissions"),
            ("rejected", "Rejected", theme.RED, "needs a new attempt"),
            ("open_attempts", "Open attempts", theme.ACCENT, "being built now"),
            ("scheduled", "Scheduled", theme.PURPLE, "future challenges"),
        ]
        for index, (key, caption, accent, sub) in enumerate(definitions):
            card = StatCard(caption, accent)
            card.set_value("—", sub)
            cards.addWidget(card, index // 3, index % 3)
            self.cards[key] = card
        layout.addLayout(cards)

        # active + side ------------------------------------------------- #
        middle = QHBoxLayout()
        middle.setSpacing(16)

        self.active_card = Card()
        active_layout = QVBoxLayout(self.active_card)
        active_layout.setContentsMargins(20, 16, 20, 18)
        active_layout.setSpacing(8)
        active_layout.addWidget(SectionTitle("Active challenge"))
        self.active_title = QLabel("No active challenge")
        self.active_title.setStyleSheet(
            f"color: {theme.TEXT}; font-size: 20px; font-weight: 700;"
        )
        active_layout.addWidget(self.active_title)
        self.active_meta = MutedLabel("")
        active_layout.addWidget(self.active_meta)

        gauge_row = QHBoxLayout()
        self.gauge = ArcGauge(caption="TIME LEFT")
        gauge_row.addWidget(self.gauge)
        details = QVBoxLayout()
        details.setSpacing(6)
        self.active_status = Pill("—", "draft")
        details.addWidget(self.active_status, alignment=Qt.AlignLeft)
        self.active_dates = MonoLabel("")
        self.active_dates.setWordWrap(True)
        details.addWidget(self.active_dates)
        self.active_rules = MutedLabel("")
        details.addWidget(self.active_rules)
        details.addStretch(1)
        gauge_row.addLayout(details, 1)
        active_layout.addLayout(gauge_row)
        middle.addWidget(self.active_card, 3)

        side = QVBoxLayout()
        side.setSpacing(16)
        next_card = Card()
        next_layout = QVBoxLayout(next_card)
        next_layout.setContentsMargins(18, 14, 18, 16)
        next_layout.addWidget(SectionTitle("Next challenge"))
        self.next_title = QLabel("Nothing scheduled")
        self.next_title.setStyleSheet(f"color: {theme.TEXT}; font-size: 14px; font-weight: 600;")
        self.next_title.setWordWrap(True)
        next_layout.addWidget(self.next_title)
        self.next_meta = MutedLabel("")
        next_layout.addWidget(self.next_meta)
        side.addWidget(next_card)

        activity_card = Card()
        activity_layout = QVBoxLayout(activity_card)
        activity_layout.setContentsMargins(18, 14, 18, 16)
        activity_layout.setSpacing(4)
        activity_layout.addWidget(SectionTitle("Recent activity"))
        self.activity_box = QVBoxLayout()
        self.activity_box.setSpacing(3)
        activity_layout.addLayout(self.activity_box)
        side.addWidget(activity_card, 1)
        middle.addLayout(side, 2)
        layout.addLayout(middle)

        # recent submissions ------------------------------------------- #
        recent_card = Card()
        recent_layout = QVBoxLayout(recent_card)
        recent_layout.setContentsMargins(18, 14, 18, 16)
        recent_layout.setSpacing(8)
        recent_layout.addWidget(SectionTitle("Latest submissions"))
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["TIME", "PLAYER", "CHALLENGE", "STATUS", "WARN"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        header.setSectionResizeMode(2, QHeaderView.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.table.setMinimumHeight(180)
        recent_layout.addWidget(self.table)
        layout.addWidget(recent_card)
        layout.addStretch(1)

    # ------------------------------------------------------------------ #
    def on_show(self) -> None:
        self.refresh()

    def on_tick(self) -> None:
        self.refresh()

    def refresh(self) -> None:
        if self._loading:
            return
        self._loading = True
        self.run(self.ctx.api.dashboard, self._apply, self._failed)

    def _failed(self, message: str) -> None:
        self._loading = False
        self.error.emit(message)

    def _apply(self, data: dict) -> None:
        self._loading = False
        counts = data.get("counts") or {}
        for key, card in self.cards.items():
            card.set_value(counts.get(key, 0))

        active = data.get("active")
        if not active:
            self.active_title.setText("No active challenge")
            self.active_meta.setText("The campaign is between weeks.")
            self.active_status.setText("NONE")
            self.active_status.set_kind("draft")
            self.active_dates.setText("")
            self.active_rules.setText("")
            self.gauge.set_data(0, "--:--:--", "")
        else:
            self.active_title.setText(active.get("title", ""))
            self.active_meta.setText(
                f"{active.get('difficulty', '').upper()}  ·  {ny(active.get('starts_at'))} → "
                f"{ny(active.get('ends_at'))}"
            )
            self.active_status.setText(active.get("status", ""))
            self.active_status.set_kind(active.get("status", ""))
            rules = active.get("rules") or {}
            self.active_rules.setText(_rules_summary(rules))
            start = parse_iso(active.get("starts_at"))
            end = parse_iso(active.get("ends_at"))
            server = parse_iso(data.get("server_time")) or datetime.now().astimezone()
            if start and end and end > start:
                total = (end - start).total_seconds()
                left = max(0.0, (end - server).total_seconds())
                self.gauge.set_data(left / total, countdown(left), "SERVER TIME")
            self.active_dates.setText(
                f"START  {ny(active.get('starts_at'))}\nEND    {ny(active.get('ends_at'))}"
            )

        upcoming = data.get("next")
        if upcoming:
            self.next_title.setText(upcoming.get("title", ""))
            self.next_meta.setText(
                f"{upcoming.get('difficulty', '').upper()} · starts {ny(upcoming.get('starts_at'))}"
            )
        else:
            self.next_title.setText("Nothing scheduled")
            self.next_meta.setText("Create and schedule the next challenge.")

        recent = data.get("recent_submissions") or []
        self.table.setRowCount(len(recent))
        for row, item in enumerate(recent):
            values = [
                local(item.get("submitted_at"), "%d %b %H:%M"),
                item.get("player_name", ""),
                item.get("challenge_title", ""),
                (item.get("status", "") or "").replace("_", " ").upper(),
                str(item.get("violations", 0)),
            ]
            for column, value in enumerate(values):
                cell = QTableWidgetItem(value)
                if column in (3, 4):
                    cell.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(row, column, cell)

        while self.activity_box.count():
            child = self.activity_box.takeAt(0)
            widget = child.widget()
            if widget is not None:
                widget.deleteLater()
        for entry in (data.get("recent_activity") or [])[:8]:
            text = (
                f"{local(entry.get('created_at'), '%d %b %H:%M')}  "
                f"{entry.get('actor_name', 'system')}  ·  {entry.get('action', '')}"
            )
            label = QLabel(text)
            label.setStyleSheet(f"color: {theme.MUTED}; font-size: 9px;")
            label.setWordWrap(True)
            self.activity_box.addWidget(label)


def _rules_summary(rules: dict) -> str:
    parts = []
    for key, label in (
        ("allowed_tools", "allowed tools"),
        ("forbidden_tools", "forbidden tools"),
        ("allowed_materials", "allowed materials"),
        ("forbidden_materials", "forbidden materials"),
        ("allowed_gases", "allowed gases"),
        ("forbidden_gases", "forbidden gases"),
    ):
        values = rules.get(key) or []
        if values:
            shown = ", ".join(values[:5])
            if len(values) > 5:
                shown += f" +{len(values) - 5}"
            parts.append(f"{label}: {shown}")
    return " · ".join(parts)
