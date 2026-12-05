from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.context import AppContext

from .. import theme
from ..format import countdown, local, ny, parse_iso
from ..widgets import ArcGauge, Card, MutedLabel, Pill, SectionTitle, StatCard
from .base import BasePage


class ActivePage(BasePage):
    title = "ACTIVE CHALLENGE"
    subtitle = "THE WEEK RUNNING RIGHT NOW · SERVER AUTHORITATIVE"

    def __init__(self, ctx: AppContext, parent=None):
        super().__init__(ctx, parent)
        self._loading = False
        self._challenge: dict | None = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        outer.addWidget(scroll)
        body = QWidget()
        scroll.setWidget(body)
        layout = QVBoxLayout(body)
        layout.setContentsMargins(24, 18, 24, 24)
        layout.setSpacing(14)

        top = QHBoxLayout()
        top.setSpacing(16)
        self.hero = Card()
        hero_layout = QVBoxLayout(self.hero)
        hero_layout.setContentsMargins(20, 16, 20, 18)
        hero_layout.setSpacing(6)
        hero_layout.addWidget(SectionTitle("Challenge"))
        title_row = QHBoxLayout()
        self.title_label = QLabel("No active challenge")
        self.title_label.setStyleSheet(
            f"color: {theme.TEXT}; font-size: 24px; font-weight: 700;"
        )
        title_row.addWidget(self.title_label)
        title_row.addStretch(1)
        self.status = Pill("NONE", "draft")
        title_row.addWidget(self.status)
        hero_layout.addLayout(title_row)
        self.meta = MutedLabel("")
        hero_layout.addWidget(self.meta)
        self.rules_label = MutedLabel("")
        hero_layout.addWidget(self.rules_label)
        self.objectives_label = MutedLabel("")
        hero_layout.addWidget(self.objectives_label)
        hero_layout.addStretch(1)
        actions = QHBoxLayout()
        refresh = QPushButton("REFRESH")
        refresh.setObjectName("Ghost")
        refresh.clicked.connect(self.refresh)
        open_submissions = QPushButton("OPEN SUBMISSIONS")
        open_submissions.clicked.connect(self._open_submissions)
        actions.addWidget(refresh)
        actions.addWidget(open_submissions)
        actions.addStretch(1)
        hero_layout.addLayout(actions)
        top.addWidget(self.hero, 3)

        gauge_card = Card()
        gauge_layout = QVBoxLayout(gauge_card)
        gauge_layout.setContentsMargins(18, 14, 18, 18)
        gauge_layout.addWidget(SectionTitle("Time left"))
        self.gauge = ArcGauge(caption="WEEK WINDOW")
        gauge_layout.addWidget(self.gauge)
        self.gauge_meta = MutedLabel("")
        gauge_layout.addWidget(self.gauge_meta)
        top.addWidget(gauge_card, 1)
        layout.addLayout(top)

        stats = QHBoxLayout()
        stats.setSpacing(12)
        self.stat_participants = StatCard("Participants", theme.CYAN)
        self.stat_attempts = StatCard("Attempts", theme.ACCENT)
        self.stat_pending = StatCard("Pending review", theme.AMBER)
        self.stat_approved = StatCard("Approved", theme.GREEN)
        for card in (
            self.stat_participants,
            self.stat_attempts,
            self.stat_pending,
            self.stat_approved,
        ):
            stats.addWidget(card)
        layout.addLayout(stats)

        people = Card()
        people_layout = QVBoxLayout(people)
        people_layout.setContentsMargins(18, 14, 18, 16)
        people_layout.setSpacing(8)
        people_layout.addWidget(SectionTitle("Participants"))
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["PLAYER", "ATTEMPTS", "STATUS", "SUBMITTED"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        for column in (1, 2, 3):
            header.setSectionResizeMode(column, QHeaderView.ResizeToContents)
        people_layout.addWidget(self.table)
        layout.addWidget(people, 1)

    # ------------------------------------------------------------------ #
    def on_show(self) -> None:
        self.refresh()

    def on_tick(self) -> None:
        self.refresh()

    def refresh(self) -> None:
        if self._loading:
            return
        self._loading = True
        self.run(lambda: self.ctx.api.challenges("active"), self._apply, self._failed)

    def _failed(self, message: str) -> None:
        self._loading = False
        self.error.emit(message)

    def _apply(self, items: list[dict]) -> None:
        self._loading = False
        self._challenge = items[0] if items else None
        challenge = self._challenge
        if challenge is None:
            self.title_label.setText("No active challenge")
            self.status.setText("NONE")
            self.status.set_kind("draft")
            self.meta.setText("The campaign is between weeks.")
            self.rules_label.setText("")
            self.objectives_label.setText("")
            self.gauge.set_data(0, "--:--:--", "")
            self.gauge_meta.setText("")
            self.table.setRowCount(0)
            for card in (
                self.stat_participants,
                self.stat_attempts,
                self.stat_pending,
                self.stat_approved,
            ):
                card.set_value(0)
            return

        self.title_label.setText(challenge.get("title", ""))
        self.status.setText(challenge.get("status", ""))
        self.status.set_kind(challenge.get("status", ""))
        self.meta.setText(
            f"{challenge.get('difficulty', '').upper()}  ·  "
            f"{ny(challenge.get('starts_at'))} → {ny(challenge.get('ends_at'))}  ·  "
            f"America/New_York weekly window"
        )
        rules = challenge.get("rules") or {}
        self.rules_label.setText(_rules_text(rules))
        objectives = challenge.get("objectives") or []
        if objectives:
            self.objectives_label.setText(
                "Objectives: " + " · ".join(item.get("title", "") for item in objectives)
            )
        else:
            self.objectives_label.setText("No objectives configured.")

        stats = challenge.get("stats") or {}
        self.stat_participants.set_value(stats.get("participants", 0), "unique players")
        self.stat_attempts.set_value(stats.get("attempts", 0), "opened attempts")
        self.stat_pending.set_value(stats.get("pending", 0), "waiting for review")
        self.stat_approved.set_value(stats.get("approved", 0), "accepted submissions")

        start = parse_iso(challenge.get("starts_at"))
        end = parse_iso(challenge.get("ends_at"))
        now = datetime.now().astimezone()
        if start and end and end > start:
            total = (end - start).total_seconds()
            left = max(0.0, (end - now).total_seconds())
            self.gauge.set_data(left / total, countdown(left), "NY WINDOW")
            self.gauge_meta.setText(
                f"Ends {ny(challenge.get('ends_at'))}\n"
                f"(server decides the exact boundary)"
            )
        challenge_id = challenge.get("id")
        self.run(lambda: self.ctx.api.participants(challenge_id), self._apply_people, self.error.emit)

    def _apply_people(self, items: list[dict]) -> None:
        self.table.setRowCount(len(items))
        for row, item in enumerate(items):
            values = [
                item.get("player_name") or f"player-{item.get('player_id')}",
                str(item.get("attempts", 0)),
                (item.get("status") or "").replace("_", " ").upper(),
                local(item.get("submitted_at"), "%d %b %H:%M"),
            ]
            for column, value in enumerate(values):
                cell = QTableWidgetItem(value)
                if column:
                    cell.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(row, column, cell)

    def _open_submissions(self) -> None:
        if self._challenge:
            self.ctx.filterSubmissions.emit(self._challenge.get("id", ""))


def _rules_text(rules: dict) -> str:
    parts = []
    labels = {
        "allowed_tools": "allowed components",
        "forbidden_tools": "forbidden components",
        "allowed_materials": "allowed materials",
        "forbidden_materials": "forbidden materials",
        "allowed_gases": "allowed gases",
        "forbidden_gases": "forbidden gases",
    }
    for key, label in labels.items():
        values = rules.get(key) or []
        if values:
            parts.append(f"{label}: {', '.join(values)}")
    limits = rules.get("limits") or {}
    shown = [f"{key}={value}" for key, value in limits.items() if value is not None]
    if shown:
        parts.append("limits: " + ", ".join(shown))
    return "\n".join(parts) if parts else "No allow/forbid rules configured."
