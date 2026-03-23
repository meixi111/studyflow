import sys
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import QTimer

import db
from midnight import recover_open_sessions, settle_missing_summaries, settle_today
from timer_engine import TimerEngine
from widget import FloatingWidget
from tray import TrayIcon

_MUTEX_NAME = "StudyFlow_SingleInstance_Mutex"


def _acquire_single_instance():
    """尝试创建命名 Mutex，返回句柄；若已存在则返回 None。"""
    import ctypes
    handle = ctypes.windll.kernel32.CreateMutexW(None, True, _MUTEX_NAME)
    if ctypes.windll.kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        ctypes.windll.kernel32.CloseHandle(handle)
        return None
    return handle


def _next_midnight_ms() -> int:
    """距下一个 00:00:00 的毫秒数。"""
    from datetime import datetime, timedelta
    now = datetime.now()
    midnight = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return int((midnight - now).total_seconds() * 1000)


def main():
    mutex = _acquire_single_instance()
    if mutex is None:
        sys.exit(0)  # 已有实例在运行，静默退出

    db.init_db()
    recover_open_sessions()
    settle_missing_summaries()
    settle_today()

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    engine = TimerEngine()
    widget = FloatingWidget(engine=engine)
    widget.show()

    tray = TrayIcon(widget=widget)
    tray.show()

    # 零点强制拆分定时器
    def _schedule_midnight():
        def _on_midnight():
            engine.force_split()
            settle_missing_summaries()
            # 重新调度下一个零点
            _schedule_midnight()

        ms = _next_midnight_ms()
        QTimer.singleShot(ms, _on_midnight)

    _schedule_midnight()

    sys.exit(app.exec())


if __name__ == '__main__':
    main()
