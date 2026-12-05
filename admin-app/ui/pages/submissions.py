from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.context import AppContext

from .. import theme
from ..format import local, num
from ..widgets import Card, MonoLabel, MutedLabel, Pill, SectionTitle
from .base import BasePage


class SubmissionsPage(BasePage):
    title = "SUBMISSIONS"
    subtitle = "SCREENSHOT · ENGINE SNAPSHOT · RULE REPORT · REVIEW"

    def __init__(self, ctx: AppContext, parent=None):
        super().__init__(ctx, parent)
        self._items: list[dict] = []
        self._detail: dict | None = None
        self._pixmap: QPixmap | None = None
        self._loading = False
        self._signature = ""
        self._challenge_filter = ""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 16, 24, 20)
        layout.setSpacing(10)

        bar = QHBoxLayout()
        self.status_filter = QComboBox()
        self.status_filter.addItem("ALL STATUSES", "")
        self.status_filter.addItem("PENDING REVIEW", "pending_review")
        self.status_filter.addItem("APPROVED", "approved")
        self.status_filter.addItem("REJECTED", "rejected")
        self.status_filter.currentIndexChanged.connect(lambda *_: self.refresh())
        bar.addWidget(self.status_filter)

        self.challenge_filter = QComboBox()
        self.challenge_filter.addItem("ALL CHALLENGES", "")
        self.challenge_filter.currentIndexChanged.connect(lambda *_: self.refresh())
        self.challenge_filter.setMinimumWidth(260)
        bar.addWidget(self.challenge_filter)
        bar.addStretch(1)
        self.count_label = QLabel("")
        self.count_label.setStyleSheet(f"color: {theme.MUTED}; font-size: 9px;")
        bar.addWidget(self.count_label)
        refresh = QPushButton("REFRESH")
        refresh.setObjectName("Ghost")
        refresh.clicked.connect(self.refresh)
        bar.addWidget(refresh)
        layout.addLayout(bar)

        splitter = QSplitter(Qt.Horizontal)
        layout.addWidget(splitter, 1)

        left = Card()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(14, 12, 14, 14)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["TIME", "PLAYER", "CHALLENGE", "STATUS", "WARN"])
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
        self.table.itemSelectionChanged.connect(self._select)
        left_layout.addWidget(self.table, 1)
        splitter.addWidget(left)

        right = Card()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(16, 12, 16, 14)
        right_layout.setSpacing(6)
        head = QHBoxLayout()
        self.detail_title = QLabel("Select a submission")
        self.detail_title.setStyleSheet(
            f"color: {theme.TEXT}; font-size: 16px; font-weight: 700;"
        )
        head.addWidget(self.detail_title)
        head.addStretch(1)
        self.detail_status = Pill("—", "pending_review")
        head.addWidget(self.detail_status)
        right_layout.addLayout(head)
        self.detail_meta = MutedLabel("")
        right_layout.addWidget(self.detail_meta)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        right_layout.addWidget(scroll, 1)
        body = QWidget()
        scroll.setWidget(body)
        self.detail_layout = QVBoxLayout(body)
        self.detail_layout.setContentsMargins(0, 0, 0, 0)
        self.detail_layout.setSpacing(8)

        self.shot = QLabel("No screenshot")
        self.shot.setAlignment(Qt.AlignCenter)
        self.shot.setMinimumHeight(160)
        self.shot.setMaximumHeight(220)
        self.shot.setStyleSheet(
            f"background: {theme.BG_ALT}; border: 1px solid {theme.BORDER};"
            f"color: {theme.DIM}; font-size: 9px;"
        )
        self.detail_layout.addWidget(self.shot)

        self.report_label = QLabel("")
        self.report_label.setWordWrap(True)
        self.report_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.report_label.setStyleSheet(f"color: {theme.TEXT}; font-size: 9px;")
        self.detail_layout.addWidget(self.report_label)

        self.metrics_table = QTableWidget(0, 2)
        self.metrics_table.setHorizontalHeaderLabels(["METRIC", "VALUE"])
        self.metrics_table.verticalHeader().setVisible(False)
        self.metrics_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.metrics_table.setShowGrid(False)
        self.metrics_table.setMaximumHeight(220)
        self.metrics_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.metrics_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.detail_layout.addWidget(self.metrics_table)

        self.comment = QTextEdit()
        self.comment.setPlaceholderText("Review comment (visible to other administrators)")
        self.comment.setFixedHeight(70)
        self.detail_layout.addWidget(self.comment)

        actions = QHBoxLayout()
        self.approve = QPushButton("APPROVE")
        self.approve.setObjectName("Primary")
        self.approve.clicked.connect(lambda: self._review("approved"))
        self.reject = QPushButton("REJECT")
        self.reject.setObjectName("Danger")
        self.reject.clicked.connect(lambda: self._review("rejected"))
        actions.addWidget(self.approve)
        actions.addWidget(self.reject)
        actions.addStretch(1)
        self.detail_layout.addLayout(actions)
        splitter.addWidget(right)
        splitter.setSizes([720, 560])
        self._set_actions(False)

    # ------------------------------------------------------------------ #
    def on_show(self) -> None:
        self._load_filters()
        self.refresh()

    def on_tick(self) -> None:
        if not self._loading:
            self.refresh(silent=True)

    def focus_challenge(self, challenge_id: str) -> None:
        self._challenge_filter = challenge_id
        self._load_filters()
        self.refresh()

    def _load_filters(self) -> None:
        def work():
            return self.ctx.api.challenges()

        def apply(items):
            current = self._challenge_filter or self.challenge_filter.currentData() or ""
            self.challenge_filter.blockSignals(True)
            self.challenge_filter.clear()
            self.challenge_filter.addItem("ALL CHALLENGES", "")
            for item in items:
                label = f"{item.get('title', '')} · {item.get('status', '').upper()}"
                self.challenge_filter.addItem(label, item.get("id"))
            index = self.challenge_filter.findData(current)
            self.challenge_filter.setCurrentIndex(max(0, index))
            self.challenge_filter.blockSignals(False)

        self.run(work, apply, self.error.emit)

    def refresh(self, silent: bool = False) -> None:
        if self._loading:
            return
        self._loading = True
        state = self.status_filter.currentData() or None
        challenge_id = self.challenge_filter.currentData() or None
        self.run(
            lambda: self.ctx.api.submissions(state=state, challenge_id=challenge_id),
            lambda items: self._apply(items, silent),
            self._failed,
        )

    def _failed(self, message: str) -> None:
        self._loading = False
        self.error.emit(message)

    def _apply(self, items: list[dict], silent: bool) -> None:
        self._loading = False
        signature = "|".join(f"{item['id']}:{item['status']}" for item in items)
        if silent and signature == self._signature:
            return
        self._signature = signature
        self._items = items
        self.count_label.setText(f"{len(items)} submission(s)")
        selected = self._detail.get("id") if self._detail else None
        self.table.blockSignals(True)
        self.table.setRowCount(len(items))
        for row, item in enumerate(items):
            values = [
                local(item.get("submitted_at"), "%d %b %H:%M"),
                item.get("player_name", ""),
                item.get("challenge_title", ""),
                (item.get("status", "") or "").replace("_", " ").upper(),
                str(item.get("violations", 0)),
            ]
            for column, value in enumerate(values):
                cell = QTableWidgetItem(value)
                if column in (0, 3, 4):
                    cell.setTextAlignment(Qt.AlignCenter)
                if column == 0:
                    cell.setData(Qt.UserRole, item.get("id"))
                self.table.setItem(row, column, cell)
        self.table.blockSignals(False)

        if selected:
            for row, item in enumerate(items):
                if item.get("id") == selected:
                    self.table.selectRow(row)
                    break

    # ------------------------------------------------------------------ #
    def _select(self) -> None:
        row = self.table.currentRow()
        if row < 0 or row >= len(self._items):
            return
        submission_id = self._items[row].get("id")
        if not submission_id:
            return
        self._pixmap = None
        self.shot.setPixmap(QPixmap())
        self.shot.setText("Loading screenshot…")
        self.run(
            lambda: self.ctx.api.submission(submission_id),
            self._apply_detail,
            self.error.emit,
        )
        self.run(
            lambda: self.ctx.api.screenshot(submission_id),
            self._apply_screenshot,
            lambda message: self.shot.setText("Screenshot unavailable: " + message),
        )

    def _apply_screenshot(self, data: bytes) -> None:
        pixmap = QPixmap()
        if not pixmap.loadFromData(data):
            self.shot.setText("Screenshot could not be decoded")
            return
        self._pixmap = pixmap
        scaled = pixmap.scaled(
            600, 240, Qt.KeepAspectRatio, Qt.SmoothTransformation
        )
        self.shot.setPixmap(scaled)
        self.shot.setText("")

    def _apply_detail(self, detail: dict) -> None:
        self._detail = detail
        self.detail_title.setText(detail.get("challenge_title") or "Submission")
        status = detail.get("status", "")
        self.detail_status.setText(status.replace("_", " "))
        self.detail_status.set_kind(status)
        player = (detail.get("player") or {}).get("display_name", "?")
        self.detail_meta.setText(
            f"{player} · submitted {local(detail.get('submitted_at'))} · "
            f"mod {detail.get('mod_version') or '?'} · game {detail.get('game_version') or '?'}"
        )
        self.report_label.setText(_render_report(detail))

        metrics = detail.get("metrics") or {}
        rows = sorted((key, value) for key, value in metrics.items())
        self.metrics_table.setRowCount(len(rows))
        for row, (key, value) in enumerate(rows):
            self.metrics_table.setItem(row, 0, QTableWidgetItem(str(key)))
            item = QTableWidgetItem(num(value))
            item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.metrics_table.setItem(row, 1, item)

        reviewable = status == "pending_review" and self.ctx.can("submissions:review")
        self._set_actions(reviewable)
        self.comment.setPlainText(detail.get("review_comment") or "")

    def _set_actions(self, enabled: bool) -> None:
        self.approve.setEnabled(enabled)
        self.reject.setEnabled(enabled)

    def _review(self, decision: str) -> None:
        if not self._detail:
            return
        label = "approve" if decision == "approved" else "reject"
        if QMessageBox.question(
            self,
            f"{label.title()} submission",
            f"{label.title()} this submission? Other administrators will see the decision immediately.",
        ) != QMessageBox.Yes:
            return
        submission_id = self._detail["id"]
        comment = self.comment.toPlainText().strip()
        self.run(
            lambda: self.ctx.api.review(submission_id, decision, comment),
            lambda _: (self.note(f"Submission {decision}."), self.refresh()),
            self.error.emit,
        )


def _render_report(detail: dict) -> str:
    report = detail.get("report") or {}
    lines = []
    summary = report.get("summary")
    if summary:
        lines.append("SUMMARY  " + summary)
    passed = report.get("passed") or []
    if passed:
        lines.append("PASSED   " + ", ".join(passed))
    violations = report.get("violations") or []
    lines.append(f"VIOLATIONS  {len(violations)}")
    for violation in violations[:14]:
        lines.append(
            f"  · [{violation.get('severity', 'warning').upper()}] {violation.get('message', '')}"
        )
    if len(violations) > 14:
        lines.append(f"  · +{len(violations) - 14} more")
    objectives = report.get("objectives") or []
    if objectives:
        lines.append("OBJECTIVES")
        for objective in objectives:
            mark = "x" if objective.get("completed") else " "
            detail_text = objective.get("detail") or ""
            lines.append(f"  [{mark}] {objective.get('title', '')}  {detail_text}")
    comments = detail.get("review_comment")
    if comments:
        lines.append("REVIEW NOTE  " + comments)
    return "\n".join(lines)
