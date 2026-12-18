"""托盘常驻 + 会议队列徽标 + 单实例。

运营部统计员的常态是「开着，随时丢一场会进来」：启动即入托盘（不弹主窗口），
托盘菜单含打开主窗口 / 开始处理队列 / 退出；关闭主窗口不退出，退出只走托盘菜单。

单实例：用 QLocalServer/QLocalSocket 占一个固定名字，第二次启动只激活已有窗口，
不起第二份进程。离屏（CI / 截图）没有系统托盘时，逻辑层照常可测：

* :func:`format_badge` / :func:`should_activate_existing` 是纯函数；
* :class:`TrayManager` 的 ``watch/activate`` 在 ``isSystemTrayAvailable()==False``
  时降级为「无托盘但逻辑生效」，不报错、不阻塞界面。
"""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from .icons import load_icon

#: 单实例服务名（与产品标识绑定，避免和别的工具撞名）
SOCKET_NAME = "ops-metric-recalc.single-instance"


def format_badge(pending_meetings: int, pending_review: int) -> str:
    """托盘提示文案：待处理会议数 + 待复核条目数（数字永远可见，不只靠图标）。"""
    return f"待处理 {max(0, pending_meetings)} 场 · 待复核 {max(0, pending_review)} 条"


def should_activate_existing(server_listening: bool) -> bool:
    """单实例判定：服务已被占用 → 本次启动应激活已有窗口后退出。"""
    return bool(server_listening)


class SingleInstanceGuard(QObject):
    """QLocalServer 单实例守卫。

    ``acquire()`` 返回 True 表示本进程是主实例（占住了 socket）；False 表示已有一份
    在运行，调用方应激活已有窗口并退出。socket 名冲突（残留）时主动清理重占。
    """

    def __init__(self, name: str = SOCKET_NAME, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._name = name
        self._server = QLocalServer(self)
        self._is_primary = False

    def acquire(self) -> bool:
        probe = QLocalSocket(self)
        probe.connectToServer(self._name)
        connected = probe.waitForConnected(200)
        probe.disconnectFromServer()
        if should_activate_existing(connected):
            self._is_primary = False
            return False
        QLocalServer.removeServer(self._name)  # 清残留，避免上次崩溃占名
        self._is_primary = self._server.listen(self._name)
        return self._is_primary

    @property
    def is_primary(self) -> bool:
        return self._is_primary

    def release(self) -> None:
        if self._is_primary:
            self._server.close()
            QLocalServer.removeServer(self._name)
            self._is_primary = False


class TrayManager(QObject):
    """托盘管理器：把主窗口接进托盘菜单与徽标。"""

    activated_window = Signal()
    quit_requested = Signal()

    def __init__(self, window, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._window = window
        self._guard = SingleInstanceGuard(parent=self)
        self._tray: QSystemTrayIcon | None = None
        self._badge = ""
        self._notify_enabled = True

    @property
    def available(self) -> bool:
        return QSystemTrayIcon.isSystemTrayAvailable() and QApplication.instance() is not None

    def acquire_instance(self) -> bool:
        """占用单实例槽；False 表示应激活已有窗口退出。"""
        return self._guard.acquire()

    def activate_existing(self) -> None:
        """第二实例：连上已有进程触发激活（此处发信号，真机由 IPC 消息驱动）。"""
        self.activated_window.emit()

    def install(self) -> bool:
        """有系统托盘时装托盘图标与菜单；无托盘返回 False 但不报错。"""
        if not self.available:
            return False
        self._tray = QSystemTrayIcon(self._icon(), self)
        self._tray.setToolTip("经营分析指标复算")
        menu = QMenu()
        open_action = menu.addAction("打开主窗口")
        open_action.triggered.connect(self.show_window)
        queue_action = menu.addAction("开始处理队列")
        queue_action.triggered.connect(self.activated_window.emit)
        menu.addSeparator()
        quit_action = menu.addAction("退出")
        quit_action.triggered.connect(self.quit_requested.emit)
        self._tray.setContextMenu(menu)
        self._tray.activated.connect(self._on_tray_activated)
        self._tray.show()
        return True

    def show_window(self) -> None:
        self._window.showNormal()
        self._window.raise_()
        self._window.activateWindow()
        self.activated_window.emit()

    def set_badge(self, pending_meetings: int, pending_review: int) -> str:
        """更新徽标：主窗口与托盘 tooltip 同文案。"""
        self._badge = format_badge(pending_meetings, pending_review)
        self._window.set_queue_badge(pending_meetings, pending_review)
        if self._tray is not None:
            self._tray.setToolTip(f"经营分析指标复算 · {self._badge}")
        return self._badge

    def notify_done(self, meeting: str) -> bool:
        """一场会处理完成的提醒（可关）；无托盘返回 False。"""
        if self._tray is None or not self._notify_enabled:
            return False
        self._tray.showMessage("处理完成", f"{meeting} 的差异清单已生成", QIcon(), 4000)
        return True

    @property
    def badge(self) -> str:
        return self._badge

    @property
    def notify_enabled(self) -> bool:
        return self._notify_enabled

    @notify_enabled.setter
    def notify_enabled(self, value: bool) -> None:
        self._notify_enabled = bool(value)

    def _on_tray_activated(self, reason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.show_window()

    @staticmethod
    def _icon() -> QIcon:
        return load_icon("recording", size=20)

    def close_event_ignores_quit(self) -> bool:
        """关主窗不退出：由 main 把 closeEvent 转为 hide 实现，这里给判定入口。"""
        return self._guard.is_primary and self.available
