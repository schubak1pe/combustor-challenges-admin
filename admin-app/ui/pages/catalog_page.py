from __future__ import annotations

import json

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
)

from app.context import AppContext

from .. import theme
from ..format import local
from ..widgets import Card, MutedLabel, SectionTitle
from .base import BasePage


class CatalogPage(BasePage):
    title = "GAME CATALOG"
    subtitle = "EXPORTED BY THE MOD · STABLE IDS · VERSION DIFFS"

    def __init__(self, ctx: AppContext, parent=None):
        super().__init__(ctx, parent)
        self._versions: list[dict] = []
        self._loading = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 16, 24, 20)
        layout.setSpacing(10)

        head = Card()
        head_layout = QVBoxLayout(head)
        head_layout.setContentsMargins(18, 14, 18, 16)
        head_layout.setSpacing(6)
        top = QHBoxLayout()
        top.addWidget(SectionTitle("Current catalog"))
        top.addStretch(1)
        import_button = QPushButton("IMPORT CATALOG JSON…")
        import_button.clicked.connect(self._import)
        top.addWidget(import_button)
        refresh = QPushButton("REFRESH")
        refresh.setObjectName("Ghost")
        refresh.clicked.connect(self.refresh)
        top.addWidget(refresh)
        head_layout.addLayout(top)
        self.current = QLabel("No catalog yet")
        self.current.setStyleSheet(f"color: {theme.TEXT}; font-size: 15px; font-weight: 600;")
        head_layout.addWidget(self.current)
        self.current_meta = MutedLabel("")
        head_layout.addWidget(self.current_meta)
        self.change_banner = QLabel("")
        self.change_banner.setWordWrap(True)
        self.change_banner.setStyleSheet(f"color: {theme.AMBER}; font-size: 10px;")
        head_layout.addWidget(self.change_banner)
        layout.addWidget(head)

        splitter = QSplitter(Qt.Horizontal)
        layout.addWidget(splitter, 1)

        left = Card()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(14, 12, 14, 14)
        left_layout.addWidget(SectionTitle("Versions"))
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["ID", "GAME", "CREATED", "CHANGES"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.table.itemSelectionChanged.connect(self._select)
        left_layout.addWidget(self.table)
        splitter.addWidget(left)

        right = Card()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(14, 12, 14, 14)
        right_layout.setSpacing(6)
        right_layout.addWidget(SectionTitle("Details / diff"))
        self.details = QTextEdit()
        self.details.setReadOnly(True)
        self.details.setStyleSheet(
            f"background: {theme.BG_ALT}; border: 1px solid {theme.BORDER};"
            f"color: {theme.TEXT}; font-family: '{theme.MONO}'; font-size: 9px;"
        )
        right_layout.addWidget(self.details, 1)
        splitter.addWidget(right)
        splitter.setSizes([700, 560])

    # ------------------------------------------------------------------ #
    def on_show(self) -> None:
        self.refresh()

    def refresh(self) -> None:
        if self._loading:
            return
        self._loading = True
        self.run(self._work, self._apply, self._failed)

    def _work(self):
        try:
            latest = self.ctx.api.catalog_latest()
        except Exception as exc:  # noqa: BLE001
            if getattr(exc, "status", None) == 404:
                return None, []
            raise
        versions = self.ctx.api.catalog_versions()
        return latest, versions

    def _failed(self, message: str) -> None:
        self._loading = False
        self.error.emit(message)

    def _apply(self, result) -> None:
        self._loading = False
        latest, versions = result
        self._versions = versions
        self.table.setRowCount(len(versions))
        for row, item in enumerate(versions):
            counts = (item.get("summary") or {}).get("counts") or {}
            changes = sum(int(value or 0) for value in counts.values())
            values = [
                str(item.get("id")),
                item.get("game_version") or "unknown",
                local(item.get("created_at"), "%d %b %H:%M"),
                str(changes),
            ]
            for column, value in enumerate(values):
                cell = QTableWidgetItem(value)
                if column != 1:
                    cell.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(row, column, cell)

        if not latest:
            self.current.setText("No catalog yet")
            self.current_meta.setText(
                "Launch Combustor with the mod, or import a catalog.json exported by the mod."
            )
            self.change_banner.setText("")
            return

        summary = latest.get("summary") or {}
        self.current.setText(
            f"CATALOG v{latest.get('id')} · {latest.get('game_version') or 'unknown build'}"
        )
        self.current_meta.setText(
            f"game hash {latest.get('game_hash') or '—'} · "
            f"content {latest.get('content_hash', '')[:16]}… · "
            f"uploaded {local(latest.get('created_at'))}"
        )
        counts = summary.get("counts") or {}
        if summary.get("has_changes"):
            parts = ", ".join(f"{key} {value}" for key, value in counts.items() if value)
            self.change_banner.setText(
                "CATALOG CHANGED SINCE THE PREVIOUS VERSION · " + parts
            )
        else:
            self.change_banner.setText("")

    def _select(self) -> None:
        row = self.table.currentRow()
        if row < 0 or row >= len(self._versions):
            return
        version = self._versions[row]
        version_id = int(version["id"])
        self.details.setText("Loading…")
        self.run(
            lambda: (self.ctx.api.catalog_detail(version_id), self.ctx.api.catalog_diff(version_id)),
            lambda result: self._show_details(*result),
            lambda message: self.details.setText("Could not load: " + message),
        )

    def _show_details(self, detail: dict, diff: dict) -> None:
        payload = detail.get("payload") or {}
        lines = [
            f"VERSION {detail.get('id')}",
            f"game       {detail.get('game_version') or '—'}",
            f"hash       {detail.get('game_hash') or '—'}",
            f"content    {detail.get('content_hash', '')}",
            "",
        ]
        for section in ("tools", "materials", "gases", "reactions", "components", "metrics"):
            lines.append(f"{section.upper():<11}{len(payload.get(section) or [])}")
        lines.append("")
        lines.append("DIFF")
        for key in ("added", "removed", "changed"):
            sections = diff.get(key) or {}
            if not sections:
                continue
            lines.append(key.upper())
            for section, values in sections.items():
                lines.append(f"  {section}: {', '.join(values)}")
        self.details.setText("\n".join(lines))

    def _import(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Import game catalog", "", "JSON (*.json)")
        if not path:
            return
        try:
            payload = json.loads(open(path, "r", encoding="utf-8").read())
        except Exception as exc:  # noqa: BLE001
            self.error.emit(f"Could not read the file: {exc}")
            return
        self.run(
            lambda: self.ctx.api.upload_catalog(payload),
            self._imported,
            self.error.emit,
        )

    def _imported(self, result: dict) -> None:
        self.note(
            "Catalog uploaded." if result.get("created") else "Catalog already up to date."
        )
        try:
            self.ctx.fetch_catalog()
        except Exception:
            pass
        self.refresh()
