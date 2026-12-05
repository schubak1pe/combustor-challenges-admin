from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.context import AppContext

from .. import theme
from ..format import parse_iso
from ..widgets import Card, MutedLabel, Pill, SectionTitle
from .base import BasePage

NY = ZoneInfo("America/New_York")
DIFFICULTIES = ["easy", "normal", "hard", "expert", "brutal"]
DEFAULT_METRICS = [
    "Thrust", "ChamberPressure", "ChamberTemperature", "MassFlow", "ExitMach",
    "ExhaustVelocity", "CharacteristicVelocity", "ThrustCoefficient",
    "SpecificImpulse", "Efficiency",
]


class OptionalNumber(QWidget):
    def __init__(self, decimals: int = 0, maximum: float = 1_000_000, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self.enabled = QCheckBox()
        self.spin = QDoubleSpinBox()
        self.spin.setDecimals(decimals)
        self.spin.setRange(0, maximum)
        self.spin.setSingleStep(1 if decimals == 0 else 0.5)
        self.spin.setEnabled(False)
        self.enabled.toggled.connect(self.spin.setEnabled)
        layout.addWidget(self.enabled)
        layout.addWidget(self.spin, 1)

    def value(self) -> float | None:
        return self.spin.value() if self.enabled.isChecked() else None

    def set_value(self, value) -> None:
        if value is None:
            self.enabled.setChecked(False)
            return
        self.enabled.setChecked(True)
        self.spin.setValue(float(value))


class RuleTab(QWidget):
    def __init__(self, entries: list[str], parent=None):
        super().__init__(parent)
        self.entries = entries
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Filter…")
        self.search.textChanged.connect(self._filter)
        layout.addWidget(self.search)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["NAME", "ALLOW", "FORBID"])
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setDefaultSectionSize(30)
        self._allowed_boxes: list[QCheckBox] = []
        self._forbidden_boxes: list[QCheckBox] = []
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        layout.addWidget(self.table)
        self.rebuild(entries)

    def rebuild(self, entries: list[str]) -> None:
        self.entries = entries
        self.table.setRowCount(len(entries))
        self._allowed_boxes = []
        self._forbidden_boxes = []
        for row, name in enumerate(entries):
            item = QTableWidgetItem(name)
            item.setFlags(item.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(row, 0, item)

            allow = QCheckBox()
            forbid = QCheckBox()
            allow.toggled.connect(lambda checked, r=row: self._mutual(r, 1, checked))
            forbid.toggled.connect(lambda checked, r=row: self._mutual(r, 2, checked))
            self._allowed_boxes.append(allow)
            self._forbidden_boxes.append(forbid)
            self.table.setCellWidget(row, 1, _centered(allow))
            self.table.setCellWidget(row, 2, _centered(forbid))

    def _filter(self, text: str) -> None:
        needle = text.strip().lower()
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            hidden = bool(needle) and needle not in (item.text().lower() if item else "")
            self.table.setRowHidden(row, hidden)

    def _mutual(self, row: int, column: int, checked: bool) -> None:
        if not checked:
            return
        sibling = self._forbidden_boxes[row] if column == 1 else self._allowed_boxes[row]
        if sibling.isChecked():
            sibling.setChecked(False)

    def values(self) -> tuple[list[str], list[str]]:
        allowed, forbidden = [], []
        for row in range(self.table.rowCount()):
            name_item = self.table.item(row, 0)
            if name_item is None:
                continue
            if self._allowed_boxes[row].isChecked():
                allowed.append(name_item.text())
            if self._forbidden_boxes[row].isChecked():
                forbidden.append(name_item.text())
        return allowed, forbidden

    def set_values(self, allowed: list[str], forbidden: list[str]) -> None:
        allowed_set = set(allowed or [])
        forbidden_set = set(forbidden or [])
        for row in range(self.table.rowCount()):
            name = self.table.item(row, 0).text()
            self._allowed_boxes[row].setChecked(name in allowed_set)
            self._forbidden_boxes[row].setChecked(name in forbidden_set)


class RuleMatrix(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.tabs = QTabWidget()
        self.tools = RuleTab([])
        self.materials = RuleTab([])
        self.gases = RuleTab([])
        self.tabs.addTab(self.tools, "TOOLS")
        self.tabs.addTab(self.materials, "MATERIALS")
        self.tabs.addTab(self.gases, "GASES")
        layout.addWidget(self.tabs)

    def rebuild(self, tools: list[str], materials: list[str], gases: list[str]) -> None:
        self.tools.rebuild(tools)
        self.materials.rebuild(materials)
        self.gases.rebuild(gases)

    def payload(self) -> dict:
        allowed_tools, forbidden_tools = self.tools.values()
        allowed_materials, forbidden_materials = self.materials.values()
        allowed_gases, forbidden_gases = self.gases.values()
        return {
            "allowed_tools": allowed_tools,
            "forbidden_tools": forbidden_tools,
            "allowed_materials": allowed_materials,
            "forbidden_materials": forbidden_materials,
            "allowed_gases": allowed_gases,
            "forbidden_gases": forbidden_gases,
        }

    def set_payload(self, rules: dict) -> None:
        self.tools.set_values(rules.get("allowed_tools") or [], rules.get("forbidden_tools") or [])
        self.materials.set_values(
            rules.get("allowed_materials") or [], rules.get("forbidden_materials") or []
        )
        self.gases.set_values(rules.get("allowed_gases") or [], rules.get("forbidden_gases") or [])


class CreatorPage(BasePage):
    title = "CHALLENGE CREATOR"
    subtitle = "BUILD THE WEEKLY BRIEF · AMERICA/NEW_YORK"

    def __init__(self, ctx: AppContext, parent=None):
        super().__init__(ctx, parent)
        self.editing_id: str | None = None
        self.editing_status: str | None = None
        self._image_path: str | None = None
        self._catalog_ready = False
        self._catalog_loading = False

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

        header = QHBoxLayout()
        self.mode_label = Pill("NEW DRAFT", "draft")
        header.addWidget(self.mode_label, alignment=Qt.AlignLeft)
        header.addStretch(1)
        self.catalog_state = QLabel("")
        self.catalog_state.setStyleSheet(f"color: {theme.MUTED}; font-size: 9px;")
        header.addWidget(self.catalog_state)
        layout.addLayout(header)

        columns = QHBoxLayout()
        columns.setSpacing(16)
        left = QVBoxLayout()
        left.setSpacing(14)
        right = QVBoxLayout()
        right.setSpacing(14)
        columns.addLayout(left, 3)
        columns.addLayout(right, 2)
        layout.addLayout(columns)

        # ------------------------------------------------------------------ #
        identity = Card()
        identity_layout = QVBoxLayout(identity)
        identity_layout.setContentsMargins(18, 14, 18, 18)
        identity_layout.setSpacing(10)
        identity_layout.addWidget(SectionTitle("Identity"))
        self.title_edit = QLineEdit()
        self.title_edit.setPlaceholderText("Week 12 — Thrust under pressure")
        identity_layout.addWidget(_field("TITLE", self.title_edit))

        row = QHBoxLayout()
        self.difficulty = QComboBox()
        self.difficulty.addItems([item.upper() for item in DIFFICULTIES])
        self.difficulty.setCurrentText("NORMAL")
        row.addWidget(_field("DIFFICULTY", self.difficulty), 1)
        self.week = QDateEdit()
        self.week.setCalendarPopup(True)
        self.week.setDisplayFormat("yyyy-MM-dd")
        self.week.setDate(_default_monday())
        self.week.dateChanged.connect(self._update_week_label)
        row.addWidget(_field("WEEK (MONDAY)", self.week), 1)
        identity_layout.addLayout(row)

        self.week_label = MutedLabel("")
        identity_layout.addWidget(self.week_label)

        self.description = QTextEdit()
        self.description.setPlaceholderText("Short brief shown in the game.")
        self.description.setFixedHeight(84)
        identity_layout.addWidget(_field("DESCRIPTION", self.description))

        self.instructions = QTextEdit()
        self.instructions.setPlaceholderText("What the player must build, run and deliver.")
        self.instructions.setFixedHeight(84)
        identity_layout.addWidget(_field("INSTRUCTIONS", self.instructions))
        left.addWidget(identity)

        limits = Card()
        limits_layout = QVBoxLayout(limits)
        limits_layout.setContentsMargins(18, 14, 18, 18)
        limits_layout.setSpacing(8)
        limits_layout.addWidget(SectionTitle("Numerical limits"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(6)
        self.limits: dict[str, OptionalNumber] = {}
        limit_defs = [
            ("max_injectors", "Max injectors", 0),
            ("max_injector_rate", "Max injector rate", 2),
            ("max_total_injector_rate", "Max total rate", 2),
            ("max_wall_cells", "Max wall cells", 0),
            ("min_thrust", "Min thrust", 2),
            ("max_thrust", "Max thrust", 2),
            ("min_efficiency", "Min efficiency", 2),
        ]
        for index, (key, label, decimals) in enumerate(limit_defs):
            widget = OptionalNumber(decimals)
            self.limits[key] = widget
            grid.addWidget(_field(label, widget), index // 2, index % 2)
        limits_layout.addLayout(grid)
        limits_layout.addWidget(
            MutedLabel("Tick a limit to include it; unticked limits are not sent.")
        )
        left.addWidget(limits)

        objectives = Card()
        objectives_layout = QVBoxLayout(objectives)
        objectives_layout.setContentsMargins(18, 14, 18, 18)
        objectives_layout.setSpacing(8)
        objectives_layout.addWidget(SectionTitle("Objectives"))
        self.objectives_box = QVBoxLayout()
        self.objectives_box.setSpacing(6)
        objectives_layout.addLayout(self.objectives_box)
        add_objective = QPushButton("+ ADD OBJECTIVE")
        add_objective.setObjectName("Ghost")
        add_objective.clicked.connect(self._add_objective)
        objectives_layout.addWidget(add_objective, alignment=Qt.AlignLeft)
        left.addWidget(objectives)
        left.addStretch(1)

        # right ------------------------------------------------------------ #
        matrix = Card()
        matrix_layout = QVBoxLayout(matrix)
        matrix_layout.setContentsMargins(16, 14, 16, 16)
        matrix_layout.setSpacing(8)
        matrix_layout.addWidget(SectionTitle("Allowed / forbidden"))
        self.matrix = RuleMatrix()
        self.matrix.setMinimumHeight(300)
        matrix_layout.addWidget(self.matrix)
        right.addWidget(matrix)

        quantities = Card()
        quantities_layout = QVBoxLayout(quantities)
        quantities_layout.setContentsMargins(16, 14, 16, 16)
        quantities_layout.setSpacing(6)
        quantities_layout.addWidget(SectionTitle("Required component quantities"))
        self.quantities = QTableWidget(0, 3)
        self.quantities.setHorizontalHeaderLabels(["COMPONENT", "MIN", "MAX"])
        self.quantities.verticalHeader().setVisible(False)
        self.quantities.setShowGrid(False)
        self.quantities.setMinimumHeight(140)
        self.quantities.verticalHeader().setDefaultSectionSize(36)
        header_view = self.quantities.horizontalHeader()
        header_view.setSectionResizeMode(0, QHeaderView.Stretch)
        header_view.setSectionResizeMode(1, QHeaderView.Fixed)
        header_view.setSectionResizeMode(2, QHeaderView.Fixed)
        self.quantities.setColumnWidth(1, 72)
        self.quantities.setColumnWidth(2, 72)
        quantities_layout.addWidget(self.quantities)
        row_buttons = QHBoxLayout()
        add_qty = QPushButton("+ ADD ROW")
        add_qty.setObjectName("Ghost")
        add_qty.clicked.connect(self._add_quantity)
        remove_qty = QPushButton("REMOVE")
        remove_qty.setObjectName("Ghost")
        remove_qty.clicked.connect(self._remove_quantity)
        row_buttons.addWidget(add_qty)
        row_buttons.addWidget(remove_qty)
        row_buttons.addStretch(1)
        quantities_layout.addLayout(row_buttons)
        quantities_layout.addWidget(MutedLabel("MAX 0 means no maximum."))
        right.addWidget(quantities)

        publish = Card()
        publish_layout = QVBoxLayout(publish)
        publish_layout.setContentsMargins(18, 14, 18, 18)
        publish_layout.setSpacing(8)
        publish_layout.addWidget(SectionTitle("Publish"))
        image_row = QHBoxLayout()
        self.image_label = QLabel("No image")
        self.image_label.setStyleSheet(f"color: {theme.MUTED}; font-size: 9px;")
        choose = QPushButton("CHOOSE IMAGE…")
        choose.setObjectName("Ghost")
        choose.clicked.connect(self._choose_image)
        image_row.addWidget(choose)
        image_row.addWidget(self.image_label, 1)
        publish_layout.addLayout(image_row)

        self.save_button = QPushButton("SAVE DRAFT")
        self.save_button.clicked.connect(lambda: self._save(False))
        self.publish_button = QPushButton("SAVE & SCHEDULE")
        self.publish_button.setObjectName("Primary")
        self.publish_button.clicked.connect(lambda: self._save(True))
        publish_layout.addWidget(self.save_button)
        publish_layout.addWidget(self.publish_button)

        self.reset_button = QPushButton("NEW CHALLENGE")
        self.reset_button.setObjectName("Ghost")
        self.reset_button.clicked.connect(self.reset_form)
        publish_layout.addWidget(self.reset_button)

        self.status = MutedLabel("")
        publish_layout.addWidget(self.status)
        right.addWidget(publish)
        right.addStretch(1)

        self._rebuild_catalog()
        ctx.catalogChanged.connect(self._rebuild_catalog)
        self._add_objective()

    # ------------------------------------------------------------------ #
    def on_show(self) -> None:
        self._rebuild_catalog()
        if not self._catalog_ready and not self._catalog_loading:
            self._catalog_loading = True

            def done(_):
                self._catalog_loading = False
                self._rebuild_catalog()

            def failed(message: str):
                self._catalog_loading = False
                self.error.emit(message)

            self.run(self.ctx.fetch_catalog, done, failed)

    def _rebuild_catalog(self) -> None:
        tools = self.ctx.names("tools")
        materials = self.ctx.names("materials")
        gases = self.ctx.names("gases")
        components = self.ctx.component_names()
        merged_tools = sorted(set(tools) | set(components), key=str.lower)
        preserve = self.matrix.payload()
        self.matrix.rebuild(merged_tools, materials, gases)
        self.matrix.set_payload(preserve)
        self._catalog_ready = bool(materials and gases)
        if self._catalog_ready:
            self.catalog_state.setText(
                f"{len(merged_tools)} components · {len(materials)} materials · {len(gases)} gases"
            )
        else:
            self.catalog_state.setText("NO GAME CATALOG — launch the game with the mod or import one")
        self._refresh_quantity_options()

    def _refresh_quantity_options(self) -> None:
        names = self.ctx.component_names() or []
        for row in range(self.quantities.rowCount()):
            combo = self.quantities.cellWidget(row, 0)
            if isinstance(combo, QComboBox):
                current = combo.currentText()
                combo.blockSignals(True)
                combo.clear()
                combo.addItems(names)
                if current in names:
                    combo.setCurrentText(current)
                combo.blockSignals(False)

    # ------------------------------------------------------------------ #
    def _update_week_label(self) -> None:
        qdate = self.week.date()
        # Snap visually to Monday.
        python_date = date(qdate.year(), qdate.month(), qdate.day())
        monday = python_date - timedelta(days=python_date.weekday())
        if python_date != monday:
            self.week.blockSignals(True)
            self.week.setDate(QDate(monday.year, monday.month, monday.day))
            self.week.blockSignals(False)
        self.week_label.setText(
            f"Starts Monday {monday:%d %b %Y} 00:00 America/New_York · ends the next Monday 00:00"
        )

    def _add_objective(self) -> None:
        self._insert_objective_row()

    def _insert_objective_row(self, title: str = "", metric: str = "", target: str = "") -> None:
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        title_edit = QLineEdit(title)
        title_edit.setPlaceholderText("Objective title")
        metric_combo = QComboBox()
        metrics = self.ctx.names("metrics") or DEFAULT_METRICS
        metric_combo.addItem("—")
        metric_combo.addItems(metrics)
        if metric and metric in metrics:
            metric_combo.setCurrentText(metric)
        target_edit = QLineEdit(target)
        target_edit.setPlaceholderText("target")
        target_edit.setFixedWidth(80)
        remove = QPushButton("×")
        remove.setObjectName("Ghost")
        remove.setFixedWidth(30)
        layout.addWidget(title_edit, 1)
        layout.addWidget(metric_combo)
        layout.addWidget(target_edit)
        layout.addWidget(remove)
        row.setProperty("title_edit", title_edit)
        row.setProperty("metric_combo", metric_combo)
        row.setProperty("target_edit", target_edit)
        remove.clicked.connect(lambda: self._remove_row(row))
        self.objectives_box.addWidget(row)

    def _remove_row(self, row: QWidget) -> None:
        self.objectives_box.removeWidget(row)
        row.deleteLater()

    def _add_quantity(self) -> None:
        row = self.quantities.rowCount()
        self.quantities.insertRow(row)
        combo = QComboBox()
        combo.addItems(self.ctx.component_names())
        combo.setMinimumHeight(30)
        combo.setStyleSheet("QComboBox { padding: 2px 6px; }")
        self.quantities.setCellWidget(row, 0, combo)
        minimum = QSpinBox()
        minimum.setRange(0, 999)
        minimum.setValue(1)
        minimum.setMinimumWidth(58)
        minimum.setMinimumHeight(30)
        minimum.setStyleSheet("QSpinBox { padding: 2px 6px; }")
        self.quantities.setCellWidget(row, 1, minimum)
        maximum = QSpinBox()
        maximum.setRange(0, 999)
        maximum.setMinimumWidth(58)
        maximum.setMinimumHeight(30)
        maximum.setStyleSheet("QSpinBox { padding: 2px 6px; }")
        self.quantities.setCellWidget(row, 2, maximum)

    def _remove_quantity(self) -> None:
        row = self.quantities.currentRow()
        if row >= 0:
            self.quantities.removeRow(row)

    def _choose_image(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Challenge image", "", "Images (*.png *.jpg *.jpeg *.webp)"
        )
        if path:
            self._image_path = path
            self.image_label.setText(path.rsplit("\\", 1)[-1].rsplit("/", 1)[-1])

    # ------------------------------------------------------------------ #
    def _payload(self) -> dict | None:
        title = self.title_edit.text().strip()
        if len(title) < 3:
            self.error.emit("The title needs at least 3 characters.")
            return None
        if not self._catalog_ready:
            self.error.emit("No game catalog is loaded. Launch the game with the mod, then refresh.")
            return None

        rules = self.matrix.payload()
        rules["required_components"] = self._required_payload()
        rules["limits"] = self._limits_payload()

        objectives = []
        for index in range(self.objectives_box.count()):
            row = self.objectives_box.itemAt(index).widget()
            if row is None:
                continue
            title_edit = row.property("title_edit")
            metric_combo = row.property("metric_combo")
            target_edit = row.property("target_edit")
            text = title_edit.text().strip()
            if not text:
                continue
            metric = metric_combo.currentText()
            if metric == "—":
                metric = None
            target = None
            raw = target_edit.text().strip()
            if raw:
                try:
                    target = float(raw)
                except ValueError:
                    self.error.emit(f"Objective '{text}' has a non-numeric target.")
                    return None
            objectives.append(
                {
                    "id": f"obj-{len(objectives) + 1}",
                    "title": text,
                    "description": "",
                    "metric": metric,
                    "target": target,
                }
            )

        qdate = self.week.date()
        return {
            "title": title,
            "description": self.description.toPlainText().strip(),
            "instructions": self.instructions.toPlainText().strip(),
            "difficulty": self.difficulty.currentText().lower(),
            "starts_on": f"{qdate.year():04d}-{qdate.month():02d}-{qdate.day():02d}",
            "rules": rules,
            "objectives": objectives,
        }

    def _required_payload(self) -> list[dict]:
        items = []
        for row in range(self.quantities.rowCount()):
            combo = self.quantities.cellWidget(row, 0)
            minimum = self.quantities.cellWidget(row, 1)
            maximum = self.quantities.cellWidget(row, 2)
            if not isinstance(combo, QComboBox) or not combo.currentText():
                continue
            max_value = maximum.value() if isinstance(maximum, QSpinBox) else 0
            items.append(
                {
                    "kind": combo.currentText(),
                    "min_count": minimum.value() if isinstance(minimum, QSpinBox) else 0,
                    "max_count": max_value if max_value > 0 else None,
                }
            )
        return items

    def _limits_payload(self) -> dict:
        payload = {}
        for key, widget in self.limits.items():
            value = widget.value()
            if value is None:
                continue
            if key in {"max_injectors", "max_wall_cells"}:
                payload[key] = int(value)
            else:
                payload[key] = float(value)
        return payload

    # ------------------------------------------------------------------ #
    def _save(self, publish: bool) -> None:
        payload = self._payload()
        if payload is None:
            return
        editing_id = self.editing_id
        image_path = self._image_path
        api = self.ctx.api

        def work():
            if editing_id:
                challenge = api.update_challenge(editing_id, payload)
            else:
                challenge = api.create_challenge(payload)
            if image_path:
                api.upload_challenge_image(challenge["id"], image_path)
            if publish:
                challenge = api.publish_challenge(challenge["id"])
            return challenge

        self._set_busy(True)
        self.run(work, self._saved, self._save_failed)

    def _set_busy(self, busy: bool) -> None:
        self.save_button.setEnabled(not busy)
        self.publish_button.setEnabled(not busy)
        self.save_button.setText("SAVING…" if busy else "SAVE DRAFT")
        self.publish_button.setText("SCHEDULING…" if busy else "SAVE & SCHEDULE")

    def _save_failed(self, message: str) -> None:
        self._set_busy(False)
        self.error.emit(message)

    def _saved(self, challenge: dict) -> None:
        self._set_busy(False)
        status = challenge.get("status", "draft")
        self.status.setText(
            f"{challenge.get('title', '')} · {status.upper()} · starts {challenge.get('starts_at_local') or '—'}"
        )
        self.note(f"Challenge saved ({status}).")
        if status == "scheduled":
            self.reset_form()
            self.ctx.navigate.emit("queue")

    def reset_form(self) -> None:
        self.editing_id = None
        self.editing_status = None
        self._image_path = None
        self.mode_label.setText("NEW DRAFT")
        self.mode_label.set_kind("draft")
        self.title_edit.clear()
        self.description.clear()
        self.instructions.clear()
        self.difficulty.setCurrentText("NORMAL")
        self.week.setDate(_default_monday())
        self.image_label.setText("No image")
        self.status.setText("")
        self.matrix.set_payload({})
        while self.objectives_box.count():
            item = self.objectives_box.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._add_objective()
        self.quantities.setRowCount(0)
        for widget in self.limits.values():
            widget.set_value(None)

    def load_challenge(self, challenge: dict) -> None:
        self.reset_form()
        self.editing_id = challenge.get("id")
        self.editing_status = challenge.get("status")
        self.mode_label.setText(f"EDITING · {(self.editing_status or '').upper()}")
        self.mode_label.set_kind(self.editing_status or "draft")
        self.title_edit.setText(challenge.get("title", ""))
        self.description.setPlainText(challenge.get("description", ""))
        self.instructions.setPlainText(challenge.get("instructions", ""))
        self.difficulty.setCurrentText((challenge.get("difficulty") or "normal").upper())

        starts = parse_iso(challenge.get("starts_at"))
        if starts:
            local_start = starts.astimezone(NY)
            self.week.setDate(QDate(local_start.year, local_start.month, local_start.day))
        self._update_week_label()

        self.matrix.set_payload(challenge.get("rules") or {})
        limits = (challenge.get("rules") or {}).get("limits") or {}
        for key, widget in self.limits.items():
            widget.set_value(limits.get(key))

        self.quantities.setRowCount(0)
        for item in (challenge.get("rules") or {}).get("required_components") or []:
            self._add_quantity()
            row = self.quantities.rowCount() - 1
            combo = self.quantities.cellWidget(row, 0)
            if isinstance(combo, QComboBox):
                combo.setCurrentText(item.get("kind", ""))
            minimum = self.quantities.cellWidget(row, 1)
            if isinstance(minimum, QSpinBox):
                minimum.setValue(int(item.get("min_count") or 0))
            maximum = self.quantities.cellWidget(row, 2)
            if isinstance(maximum, QSpinBox):
                maximum.setValue(int(item.get("max_count") or 0))

        while self.objectives_box.count():
            widget = self.objectives_box.takeAt(0).widget()
            if widget is not None:
                widget.deleteLater()
        for objective in challenge.get("objectives") or []:
            self._insert_objective_row(
                objective.get("title", ""),
                objective.get("metric") or "",
                "" if objective.get("target") is None else str(objective.get("target")),
            )
        if self.objectives_box.count() == 0:
            self._add_objective()


def _centered(widget: QWidget) -> QWidget:
    holder = QWidget()
    layout = QHBoxLayout(holder)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setAlignment(Qt.AlignCenter)
    layout.addWidget(widget)
    return holder


def _field(label: str, widget: QWidget) -> QWidget:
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


def _default_monday() -> QDate:
    today = datetime.now(NY).date()
    monday = today - timedelta(days=today.weekday())
    if monday <= today:
        monday = monday + timedelta(days=7)
    return QDate(monday.year, monday.month, monday.day)
