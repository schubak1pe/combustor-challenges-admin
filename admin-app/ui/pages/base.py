from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QWidget

from app.context import AppContext

from ..async_utils import run_task


class BasePage(QWidget):
    title = "PAGE"
    subtitle = ""

    error = Signal(str)
    toast = Signal(str)

    def __init__(self, ctx: AppContext, parent=None):
        super().__init__(parent)
        self.ctx = ctx

    def on_show(self) -> None:
        pass

    def on_tick(self) -> None:
        pass

    # ------------------------------------------------------------------ #
    def run(
        self,
        fn: Callable[[], object],
        on_ok: Callable[[object], None],
        on_err: Callable[[str], None] | None = None,
    ) -> None:
        run_task(fn, on_ok, on_err or self.error.emit, owner=self)

    def fail(self, message: str) -> None:
        self.error.emit(message)

    def note(self, message: str) -> None:
        self.toast.emit(message)
