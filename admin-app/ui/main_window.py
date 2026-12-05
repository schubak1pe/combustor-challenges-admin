from __future__ import annotations

from datetime import datetime, timezone

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app.context import AppContext

from . import theme
from .pages.active import ActivePage
from .pages.admins import AdminsPage
from .pages.catalog_page import CatalogPage
from .pages.creator import CreatorPage
from .pages.dashboard import DashboardPage
from .pages.history import HistoryPage
from .pages.queue import QueuePage
from .pages.settings import SettingsPage
from .pages.submissions import SubmissionsPage


class MainWindow(QMainWindow):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self.setWindowTitle("Combustor Challenges — Operations")
        self.resize(1480, 900)
        self.setMinimumSize(1180, 760)

        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        root.addWidget(self._build_sidebar())

        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)
        right_layout.addWidget(self._build_topbar())

        self.stack = QStackedWidget()
        right_layout.addWidget(self.stack, 1)
        right_layout.addWidget(self._build_statusbar())
        root.addWidget(right, 1)

        self.pages = {}
        self._add_page("dashboard", DashboardPage(ctx), "DASHBOARD")
        self._add_page("creator", CreatorPage(ctx), "CHALLENGE CREATOR")
        self._add_page("queue", QueuePage(ctx), "CHALLENGE QUEUE")
        self._add_page("active", ActivePage(ctx), "ACTIVE CHALLENGE")
        self._add_page("submissions", SubmissionsPage(ctx), "SUBMISSIONS")
        self._add_page("history", HistoryPage(ctx), "HISTORY")
        self._add_page("catalog", CatalogPage(ctx), "GAME CATALOG")
        if ctx.can("admins:read"):
            self._add_page("admins", AdminsPage(ctx), "ADMINISTRATORS")
        self._add_page("settings", SettingsPage(ctx), "SETTINGS")

        self._timer = QTimer(self)
        self._timer.setInterval(10000)
        self._timer.timeout.connect(self._tick)
        self._timer.start()
        self._clock_timer = QTimer(self)
        self._clock_timer.setInterval(1000)
        self._clock_timer.timeout.connect(self._update_clock)
        self._clock_timer.start()
        self._update_clock()

        self.ctx.navigate.connect(self._navigate)
        self.ctx.editChallenge.connect(self._edit_challenge)
        self.ctx.filterSubmissions.connect(self._filter_submissions)

        self.nav.buttons()[0].setChecked(True)
        self._navigate("dashboard")

    # ------------------------------------------------------------------ #
    def _build_sidebar(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("Sidebar")
        panel.setFixedWidth(232)
        panel.setStyleSheet(
            f"QFrame#Sidebar {{ background: {theme.BG_ALT}; border-right: 1px solid {theme.BORDER}; }}"
        )
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        brand = QWidget()
        brand_layout = QVBoxLayout(brand)
        brand_layout.setContentsMargins(22, 24, 22, 22)
        brand_layout.setSpacing(0)
        name = QLabel("COMBUSTOR")
        name.setStyleSheet(
            f"color: {theme.TEXT}; font-size: 19px; font-weight: 800; letter-spacing: 1px;"
        )
        accent = QLabel("CHALLENGES")
        accent.setStyleSheet(
            f"color: {theme.ACCENT}; font-size: 11px; font-weight: 600; letter-spacing: 5px;"
        )
        brand_layout.addWidget(name)
        brand_layout.addWidget(accent)
        layout.addWidget(brand)

        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet(f"background: {theme.BORDER};")
        layout.addWidget(line)

        self.nav = QButtonGroup(self)
        self.nav.setExclusive(True)
        self._nav_buttons: dict[str, QPushButton] = {}

        def add_section(text: str) -> None:
            label = QLabel(text)
            label.setStyleSheet(
                f"color: {theme.DIM}; font-size: 8px; font-weight: 700; letter-spacing: 2px;"
                "padding: 18px 22px 6px 22px;"
            )
            layout.addWidget(label)

        def add_nav(key: str, text: str) -> None:
            button = QPushButton(text)
            button.setObjectName("Nav")
            button.setCheckable(True)
            button.clicked.connect(lambda: self._navigate(key))
            self.nav.addButton(button)
            layout.addWidget(button)
            self._nav_buttons[key] = button

        add_section("OPERATIONS")
        add_nav("dashboard", "DASHBOARD")
        add_nav("creator", "CHALLENGE CREATOR")
        add_nav("queue", "CHALLENGE QUEUE")
        add_nav("active", "ACTIVE CHALLENGE")
        add_nav("submissions", "SUBMISSIONS")
        add_section("ARCHIVE")
        add_nav("history", "HISTORY")
        add_nav("catalog", "GAME CATALOG")
        add_section("SYSTEM")
        if self.ctx.can("admins:read"):
            add_nav("admins", "ADMINISTRATORS")
        add_nav("settings", "SETTINGS")

        layout.addStretch(1)
        foot = QWidget()
        foot_layout = QVBoxLayout(foot)
        foot_layout.setContentsMargins(20, 14, 20, 18)
        foot_layout.setSpacing(3)
        user = QLabel(self.ctx.display_name or self.ctx.username)
        user.setStyleSheet(f"color: {theme.TEXT}; font-size: 11px; font-weight: 600;")
        role = QLabel(f"{self.ctx.role.upper()} · {_host(self.ctx)}")
        role.setStyleSheet(f"color: {theme.DIM}; font-size: 8px; letter-spacing: 1px;")
        signout = QPushButton("SIGN OUT")
        signout.setObjectName("Ghost")
        signout.setFixedHeight(26)
        signout.clicked.connect(self._sign_out)
        foot_layout.addWidget(user)
        foot_layout.addWidget(role)
        foot_layout.addSpacing(8)
        foot_layout.addWidget(signout)
        layout.addWidget(foot)
        return panel

    def _build_topbar(self) -> QWidget:
        bar = QFrame()
        bar.setObjectName("TopBar")
        bar.setFixedHeight(74)
        bar.setStyleSheet(
            f"QFrame#TopBar {{ background: {theme.BG}; border-bottom: 1px solid {theme.BORDER}; }}"
        )
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(26, 10, 26, 10)

        titles = QVBoxLayout()
        titles.setSpacing(0)
        self.page_title = QLabel("DASHBOARD")
        self.page_title.setObjectName("PageTitle")
        self.page_subtitle = QLabel("")
        self.page_subtitle.setStyleSheet(f"color: {theme.MUTED}; font-size: 9px;")
        titles.addWidget(self.page_title)
        titles.addWidget(self.page_subtitle)
        layout.addLayout(titles)
        layout.addStretch(1)

        self.catalog_chip = QLabel(self.ctx.catalog_label())
        self.catalog_chip.setStyleSheet(
            f"color: {theme.CYAN}; border: 1px solid {theme.BORDER}; border-radius: 3px;"
            "padding: 4px 8px; font-size: 8px; font-weight: 700; letter-spacing: 1px;"
        )
        layout.addWidget(self.catalog_chip)

        self.clock = QLabel("")
        self.clock.setStyleSheet(
            f"color: {theme.MUTED}; font-family: '{theme.MONO}'; font-size: 10px;"
        )
        layout.addWidget(self.clock)

        refresh = QPushButton("REFRESH")
        refresh.setObjectName("Ghost")
        refresh.clicked.connect(self._refresh)
        layout.addWidget(refresh)
        return bar

    def _build_statusbar(self) -> QWidget:
        bar = QFrame()
        bar.setObjectName("StatusBar")
        bar.setFixedHeight(28)
        bar.setStyleSheet(
            f"QFrame#StatusBar {{ background: {theme.BG_ALT}; border-top: 1px solid {theme.BORDER}; }}"
        )
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(16, 0, 16, 0)
        self.status = QLabel("Ready")
        self.status.setStyleSheet(f"color: {theme.MUTED}; font-size: 9px;")
        layout.addWidget(self.status)
        layout.addStretch(1)
        self.server_label = QLabel(f"{self.ctx.api.base_url}  ·  TLS {_tls(self.ctx)}")
        self.server_label.setStyleSheet(f"color: {theme.DIM}; font-size: 9px;")
        layout.addWidget(self.server_label)
        return bar

    # ------------------------------------------------------------------ #
    def _add_page(self, key: str, page, nav_text: str) -> None:
        page.error.connect(self._show_error)
        page.toast.connect(self._show_toast)
        self.pages[key] = page
        self.stack.addWidget(page)

    def _navigate(self, key: str) -> None:
        page = self.pages.get(key)
        if page is None:
            return
        self.stack.setCurrentWidget(page)
        self.page_title.setText(page.title)
        self.page_subtitle.setText(page.subtitle)
        button = self._nav_buttons.get(key)
        if button is not None:
            button.setChecked(True)
        try:
            page.on_show()
        except Exception as exc:  # noqa: BLE001
            self._show_error(str(exc))

    def _edit_challenge(self, challenge: dict) -> None:
        creator = self.pages.get("creator")
        if creator is not None:
            creator.load_challenge(challenge)
            self._navigate("creator")

    def _filter_submissions(self, challenge_id: str) -> None:
        page = self.pages.get("submissions")
        if page is not None and hasattr(page, "focus_challenge"):
            page.focus_challenge(challenge_id)
            self._navigate("submissions")

    def _refresh(self) -> None:
        page = self.stack.currentWidget()
        if page is not None:
            try:
                page.on_show()
                self._show_toast("Refreshed")
            except Exception as exc:  # noqa: BLE001
                self._show_error(str(exc))

    def _tick(self) -> None:
        page = self.stack.currentWidget()
        if page is not None:
            try:
                page.on_tick()
            except Exception:
                pass

    def _update_clock(self) -> None:
        now = datetime.now(timezone.utc)
        self.clock.setText(now.strftime("%Y-%m-%d  %H:%M:%S UTC"))
        self.catalog_chip.setText(self.ctx.catalog_label())

    def _show_error(self, message: str) -> None:
        self.status.setStyleSheet(f"color: {theme.RED}; font-size: 9px;")
        self.status.setText("ERROR · " + message)
        QTimer.singleShot(9000, self._clear_status)

    def _show_toast(self, message: str) -> None:
        self.status.setStyleSheet(f"color: {theme.GREEN}; font-size: 9px;")
        self.status.setText(message)
        QTimer.singleShot(5000, self._clear_status)

    def _clear_status(self) -> None:
        self.status.setStyleSheet(f"color: {theme.MUTED}; font-size: 9px;")
        self.status.setText("Ready")

    def _sign_out(self) -> None:
        from .login import LoginWindow

        self._login = LoginWindow()
        self._login.show()
        self.close()


def _host(ctx: AppContext) -> str:
    return ctx.api.base_url.replace("https://", "").replace("http://", "").split("/")[0]


def _tls(ctx: AppContext) -> str:
    return "ON" if ctx.api.base_url.startswith("https://") else "OFF"
