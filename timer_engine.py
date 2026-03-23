"""计时引擎

职责：
- 管理计时状态（运行 / 暂停 / 停止）
- 每 30 秒心跳持久化
- 程序退出 / 系统关机时自动闭合 session
- 零点（00:00:00）强制拆分由外部调度器触发 force_split()
"""

import threading
import time
from datetime import datetime
from typing import Callable
import db

HEARTBEAT_INTERVAL = 30   # 秒


class TimerEngine:
    def __init__(self, on_tick: Callable[[int], None] | None = None):
        """
        on_tick: 每秒回调，参数为当前 session 已计时秒数（含暂停前累计）。
                 用于驱动 UI 更新。
        """
        self._on_tick = on_tick
        self._session_id: int | None = None
        self._session_elapsed: int = 0   # 当前 session 已计时总秒数
        self._running = False            # True = 计时中，False = 暂停或未开始
        self._lock = threading.Lock()
        self._tick_thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._pause_count: int = 0       # 今日干扰次数（暂停次数）
        self._focus_start: float = 0.0   # 当前连续专注段开始时间（monotonic）
        self._max_focus_sec: int = 0     # 今日单次最长专注秒数

    # ------------------------------------------------------------------ #
    #  公开接口
    # ------------------------------------------------------------------ #

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def session_id(self) -> int | None:
        return self._session_id

    @property
    def elapsed(self) -> int:
        """当前 session 已计时秒数。"""
        return self._session_elapsed

    @property
    def pause_count(self) -> int:
        """今日干扰次数（暂停次数）。"""
        return self._pause_count

    @property
    def max_focus_sec(self) -> int:
        """今日单次最长专注秒数（含当前正在进行的专注段）。"""
        current = 0
        if self._running and self._focus_start > 0:
            current = int(time.monotonic() - self._focus_start)
        return max(self._max_focus_sec, current)

    def start(self):
        """开始计时（幂等：已在计时中则忽略）。"""
        with self._lock:
            if self._running:
                return
            now_str = _now_str()
            if self._session_id is None:
                # 全新 session
                self._session_elapsed = 0
                self._session_id = db.session_start(now_str)
            self._running = True
            self._last_tick_time = time.monotonic()
            self._last_heartbeat_time = time.monotonic()
            self._focus_start = time.monotonic()
        self._ensure_tick_thread()

    def pause(self):
        """暂停计时（幂等：已暂停则忽略）。"""
        with self._lock:
            if not self._running:
                return
            self._running = False
            # 结算本次专注段
            if self._focus_start > 0:
                seg = int(time.monotonic() - self._focus_start)
                if seg > self._max_focus_sec:
                    self._max_focus_sec = seg
                self._focus_start = 0.0
            self._pause_count += 1
            # 立即做一次心跳持久化
            if self._session_id is not None:
                db.session_heartbeat(self._session_id, self._session_elapsed)

    def toggle(self):
        """切换运行 / 暂停状态。"""
        if self._running:
            self.pause()
        else:
            self.start()

    def stop(self):
        """停止并封存当前 session。"""
        with self._lock:
            self._running = False
            if self._session_id is not None:
                db.session_close(self._session_id, _now_str(), self._session_elapsed)
                self._session_id = None
                self._session_elapsed = 0
        self._stop_event.set()

    def force_split(self):
        """零点强制拆分：闭合当前 session，立即以相同运行状态开启新 session。

        调用时机：外部调度器在 23:59:59 → 00:00:00 时调用。
        """
        with self._lock:
            was_running = self._running
            if self._session_id is not None:
                self._running = False
                db.session_close(self._session_id, _now_str(), self._session_elapsed)
                self._session_id = None
                self._session_elapsed = 0
        if was_running:
            self.start()

    def shutdown(self):
        """程序退出 / 系统关机时调用：闭合 session、停止线程。"""
        self.stop()

    # ------------------------------------------------------------------ #
    #  内部实现
    # ------------------------------------------------------------------ #

    def _ensure_tick_thread(self):
        if self._tick_thread is not None and self._tick_thread.is_alive():
            return
        self._stop_event.clear()
        self._tick_thread = threading.Thread(target=self._tick_loop, daemon=True)
        self._tick_thread.start()

    def _tick_loop(self):
        """每 ~1 秒执行一次：累加已计时秒数、触发心跳、回调 on_tick。"""
        while not self._stop_event.is_set():
            time.sleep(1)
            with self._lock:
                if not self._running:
                    continue
                now = time.monotonic()
                delta = int(now - self._last_tick_time)
                self._last_tick_time = now
                self._session_elapsed += delta

                # 心跳持久化
                if now - self._last_heartbeat_time >= HEARTBEAT_INTERVAL:
                    db.session_heartbeat(self._session_id, self._session_elapsed)
                    self._last_heartbeat_time = now

            if self._on_tick:
                self._on_tick(self._session_elapsed)


def _now_str() -> str:
    return datetime.now().strftime('%Y-%m-%d %H:%M:%S')
