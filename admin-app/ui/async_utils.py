"""Tiny worker-thread helper so API calls never freeze the UI."""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal


class _Signals(QObject):
    ok = Signal(object)
    err = Signal(str)


class _Task(QRunnable):
    def __init__(self, fn: Callable[[], object]):
        super().__init__()
        self.fn = fn
        self.signals = _Signals()

    def run(self) -> None:  # noqa: D401
        try:
            result = self.fn()
        except Exception as exc:  # noqa: BLE001 - surfaced in the UI
            message = getattr(exc, "message", None) or str(exc)
            try:
                self.signals.err.emit(message)
            except RuntimeError:
                pass
            return
        try:
            self.signals.ok.emit(result)
        except RuntimeError:
            pass


def run_task(
    fn: Callable[[], object],
    on_ok: Callable[[object], None],
    on_err: Callable[[str], None],
    owner: QObject | None = None,
) -> None:
    task = _Task(fn)
    task.signals.ok.connect(on_ok)
    task.signals.err.connect(on_err)
    # Keep a reference alive until the signals fire.
    if owner is not None:
        if not hasattr(owner, "_tasks"):
            owner._tasks = []  # type: ignore[attr-defined]
        owner._tasks.append(task)  # type: ignore[attr-defined]
        task.signals.ok.connect(lambda *_: owner._tasks.remove(task) if task in owner._tasks else None)  # type: ignore[attr-defined]
        task.signals.err.connect(lambda *_: owner._tasks.remove(task) if task in owner._tasks else None)  # type: ignore[attr-defined]
    QThreadPool.globalInstance().start(task)
