"""零点拆分 & 断电自愈

职责：
1. MidnightScheduler — 在每天 00:00:00 触发 engine.force_split()
2. recover_open_sessions() — 启动时扫描未闭合 session，强制以最后心跳时间闭合
3. settle_missing_summaries() — 补算历史未结算的 daily_summaries
"""

import threading
from datetime import datetime, timedelta, date
from typing import TYPE_CHECKING
import db

if TYPE_CHECKING:
    from timer_engine import TimerEngine

# 若最后心跳距今超过此秒数，视为断电，以心跳时间为准闭合
MAX_GAP_SEC = 3600


# ------------------------------------------------------------------ #
#  1. 断电自愈
# ------------------------------------------------------------------ #

def recover_open_sessions():
    """启动时调用：扫描未闭合 session，按最后心跳时间强制闭合。"""
    open_sessions = db.get_open_sessions()
    if not open_sessions:
        return

    now = datetime.now()
    for row in open_sessions:
        session_id = row['id']
        start_time = datetime.fromisoformat(row['start_time'])
        duration_sec = row['duration_sec'] or 0

        # 估算最后心跳时刻
        last_heartbeat = start_time + timedelta(seconds=duration_sec)
        gap = (now - last_heartbeat).total_seconds()

        if gap > MAX_GAP_SEC:
            # 断电：以最后心跳为 end_time
            end_str = last_heartbeat.strftime('%Y-%m-%d %H:%M:%S')
        else:
            # 正常退出未闭合（如 kill -9）：以当前时间为准
            elapsed = int((now - start_time).total_seconds())
            duration_sec = elapsed
            end_str = now.strftime('%Y-%m-%d %H:%M:%S')

        db.session_close(session_id, end_str, duration_sec)


# ------------------------------------------------------------------ #
#  2. 离线补偿 — 补算 daily_summaries
# ------------------------------------------------------------------ #

def settle_missing_summaries():
    """补算昨日及之前所有未结算的 daily_summaries。"""
    today = date.today().isoformat()
    # 取所有已闭合、未结算的 session（is_settled=1 但 daily_summaries 无对应行）
    with db.get_conn() as conn:
        rows = conn.execute(
            '''
            SELECT date(start_time) AS log_date
              FROM sessions
             WHERE is_settled = 1
               AND date(start_time) < ?
               AND date(start_time) NOT IN (SELECT log_date FROM daily_summaries)
             GROUP BY date(start_time)
            ''',
            (today,)
        ).fetchall()

    for row in rows:
        _settle_date(row['log_date'])


def settle_today():
    """结算今日 daily_summary（Dashboard 打开或零点触发时调用）。"""
    _settle_date(date.today().isoformat())


def _clip_session_to_date(session, log_date: str):
    """将 session 的起止时间裁剪到 log_date 当日 [00:00, 次日00:00) 内。

    返回 (clipped_start, clipped_end, clipped_duration_sec)；
    若 session 与当日无交集，返回 None。
    """
    target = date.fromisoformat(log_date)
    day_start = datetime(target.year, target.month, target.day)
    day_end = day_start + timedelta(days=1)

    start = datetime.fromisoformat(session['start_time'])
    end = datetime.fromisoformat(session['end_time'])

    clipped_start = max(start, day_start)
    clipped_end = min(end, day_end)
    if clipped_start >= clipped_end:
        return None
    duration = int((clipped_end - clipped_start).total_seconds())
    return clipped_start, clipped_end, duration


def _settle_date(log_date: str):
    """聚合某日所有闭合 session，写入 daily_summaries。

    跨天保护：将每个 session 裁剪到 log_date 当日边界再统计。
    """
    sessions = db.get_sessions_for_date(log_date)
    if not sessions:
        return

    target_minutes = int(db.get_setting('daily_goal_minutes', '300'))

    # 裁剪后的有效秒数列表
    clipped_durations = []
    for s in sessions:
        clip = _clip_session_to_date(s, log_date)
        if clip:
            clipped_durations.append(clip[2])
        else:
            clipped_durations.append(0)

    # 总分钟数
    total_sec = sum(clipped_durations)
    total_minutes = total_sec // 60

    # peak_hour：投入秒数最高的小时段（以秒累积，避免截断丢精度）
    hour_seconds: dict[int, int] = {}
    for s in sessions:
        _accumulate_hours(s, hour_seconds, log_date)
    peak_hour = max(hour_seconds, key=hour_seconds.get) if hour_seconds else None

    # max_streak_minutes：单次最长连续学习分钟数（使用裁剪后的秒数）
    max_streak_minutes = max(clipped_durations) // 60 if clipped_durations else 0

    # median_minutes：各 session 时长（分钟）中位数
    durations = sorted(d // 60 for d in clipped_durations if d > 0)
    if not durations:
        return
    n = len(durations)
    if n % 2 == 1:
        median_minutes = durations[n // 2]
    else:
        median_minutes = (durations[n // 2 - 1] + durations[n // 2]) // 2

    db.upsert_daily_summary(
        log_date, total_minutes, target_minutes,
        peak_hour, max_streak_minutes, median_minutes
    )


def _accumulate_hours(session, hour_seconds: dict, log_date: str | None = None):
    """将一个 session 的时长按小时段拆分，以秒为单位累加到 hour_seconds。

    调用方在最终使用时再转换为分钟，避免逐段截断丢精度。
    若提供 log_date，先裁剪到当日边界。
    """
    start = datetime.fromisoformat(session['start_time'])
    end = datetime.fromisoformat(session['end_time'])

    if log_date:
        target = date.fromisoformat(log_date)
        day_start = datetime(target.year, target.month, target.day)
        day_end = day_start + timedelta(days=1)
        start = max(start, day_start)
        end = min(end, day_end)
        if start >= end:
            return

    cur = start
    while cur < end:
        hour_end = cur.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
        seg_end = min(hour_end, end)
        seconds = int((seg_end - cur).total_seconds())
        if seconds > 0:
            hour_seconds[cur.hour] = hour_seconds.get(cur.hour, 0) + seconds
        cur = seg_end


# ------------------------------------------------------------------ #
#  3. 零点调度器
# ------------------------------------------------------------------ #

class MidnightScheduler:
    """后台线程，在每天 00:00:00 触发 engine.force_split() 和每日结算。"""

    def __init__(self, engine: 'TimerEngine'):
        self._engine = engine
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self):
        while True:
            seconds_until_midnight = _seconds_until_midnight()
            threading.Event().wait(seconds_until_midnight + 0.5)  # 等到 00:00:00
            self._engine.force_split()
            settle_today()


def _seconds_until_midnight() -> float:
    now = datetime.now()
    tomorrow = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return (tomorrow - now).total_seconds()
