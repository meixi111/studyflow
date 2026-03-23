import sqlite3
import os
from pathlib import Path
from datetime import date

if getattr(__import__('sys'), 'frozen', False):
    _BASE = Path(os.environ['APPDATA']) / 'StudyFlow'
else:
    _BASE = Path(__file__).parent
DB_PATH = _BASE / 'data' / 'studytime.db'


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, detect_types=sqlite3.PARSE_DECLTYPES | sqlite3.PARSE_COLNAMES)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA journal_mode=WAL')
    return conn


def init_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with get_conn() as conn:
        conn.executescript('''
            CREATE TABLE IF NOT EXISTS settings (
                key   TEXT PRIMARY KEY,
                value TEXT
            );

            INSERT OR IGNORE INTO settings (key, value) VALUES ('daily_goal_minutes', '300');
            INSERT OR IGNORE INTO settings (key, value) VALUES ('widget_x', '100');
            INSERT OR IGNORE INTO settings (key, value) VALUES ('widget_y', '100');

            CREATE TABLE IF NOT EXISTS sessions (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                start_time   DATETIME NOT NULL,
                end_time     DATETIME,
                duration_sec INTEGER  DEFAULT 0,
                is_settled   INTEGER  DEFAULT 0,
                status       INTEGER  DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS daily_summaries (
                log_date          DATE    PRIMARY KEY,
                total_minutes     INTEGER DEFAULT 0,
                target_minutes    INTEGER,
                peak_hour         INTEGER,
                max_streak_minutes INTEGER DEFAULT 0,
                median_minutes    INTEGER DEFAULT 0
            );
        ''')


# ---------- sessions ----------

def session_start(start_time: str) -> int:
    """新建一条 running session，返回 id。"""
    with get_conn() as conn:
        cur = conn.execute(
            'INSERT INTO sessions (start_time, status) VALUES (?, 0)',
            (start_time,)
        )
        return cur.lastrowid


def session_heartbeat(session_id: int, duration_sec: int):
    """更新心跳：持久化当前已计时秒数。"""
    with get_conn() as conn:
        conn.execute(
            'UPDATE sessions SET duration_sec = ? WHERE id = ?',
            (duration_sec, session_id)
        )


def session_close(session_id: int, end_time: str, duration_sec: int):
    """封存 session：写入 end_time、duration_sec，标记 is_settled=1。"""
    with get_conn() as conn:
        conn.execute(
            '''
            UPDATE sessions
               SET end_time = ?, duration_sec = ?, is_settled = 1
             WHERE id = ?
            ''',
            (end_time, duration_sec, session_id)
        )


def get_open_sessions():
    """返回所有未闭合（is_settled=0）的 session 列表。"""
    with get_conn() as conn:
        return conn.execute(
            'SELECT * FROM sessions WHERE is_settled = 0 ORDER BY id'
        ).fetchall()


def get_sessions_for_date(log_date: str):
    """返回某日（YYYY-MM-DD）内所有已闭合 session。"""
    with get_conn() as conn:
        return conn.execute(
            '''
            SELECT * FROM sessions
             WHERE is_settled = 1
               AND date(start_time) = ?
            ''',
            (log_date,)
        ).fetchall()


# ---------- settings ----------

def get_setting(key: str, default=None) -> str | None:
    with get_conn() as conn:
        row = conn.execute('SELECT value FROM settings WHERE key = ?', (key,)).fetchone()
        return row['value'] if row else default


def set_setting(key: str, value: str):
    with get_conn() as conn:
        conn.execute(
            'INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',
            (key, value)
        )


# ---------- daily_summaries ----------

def upsert_daily_summary(log_date: str, total_minutes: int, target_minutes: int,
                         peak_hour: int | None, max_streak_minutes: int, median_minutes: int):
    with get_conn() as conn:
        conn.execute(
            '''
            INSERT INTO daily_summaries
                (log_date, total_minutes, target_minutes, peak_hour, max_streak_minutes, median_minutes)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(log_date) DO UPDATE SET
                total_minutes      = excluded.total_minutes,
                target_minutes     = excluded.target_minutes,
                peak_hour          = excluded.peak_hour,
                max_streak_minutes = excluded.max_streak_minutes,
                median_minutes     = excluded.median_minutes
            ''',
            (log_date, total_minutes, target_minutes, peak_hour, max_streak_minutes, median_minutes)
        )


def get_daily_summary(log_date: str):
    with get_conn() as conn:
        return conn.execute(
            'SELECT * FROM daily_summaries WHERE log_date = ?', (log_date,)
        ).fetchone()


def get_summaries_range(start_date: str, end_date: str):
    """返回 [start_date, end_date] 区间内所有 daily_summaries 行。"""
    with get_conn() as conn:
        return conn.execute(
            '''
            SELECT * FROM daily_summaries
             WHERE log_date BETWEEN ? AND ?
             ORDER BY log_date
            ''',
            (start_date, end_date)
        ).fetchall()


def get_total_minutes() -> int:
    """返回累计学习总分钟数。

    优先从 daily_summaries 汇总（与逐日展示口径一致），
    再加上今日尚未结算到 summary 中的已闭合 session。
    """
    today = date.today().isoformat()
    with get_conn() as conn:
        # 历史 daily_summaries 汇总
        row = conn.execute(
            'SELECT COALESCE(SUM(total_minutes), 0) AS total FROM daily_summaries'
        ).fetchone()
        summary_total = int(row['total'])

        # 今日已闭合 session（可能尚未 settle 到 daily_summaries）
        row2 = conn.execute(
            'SELECT COALESCE(SUM(duration_sec), 0) AS total FROM sessions'
            ' WHERE is_settled = 1 AND date(start_time) = ?',
            (today,)
        ).fetchone()
        today_session_min = int(row2['total']) // 60

        # 今日 daily_summary 中已记录的分钟数（避免重复）
        row3 = conn.execute(
            'SELECT total_minutes FROM daily_summaries WHERE log_date = ?',
            (today,)
        ).fetchone()
        today_summary_min = int(row3['total_minutes']) if row3 else 0

        return summary_total + max(0, today_session_min - today_summary_min)


def get_streak_days() -> int:
    """返回从今日往前连续有学习记录的天数。"""
    with get_conn() as conn:
        rows = conn.execute(
            '''
            SELECT log_date FROM daily_summaries
             WHERE total_minutes > 0
             ORDER BY log_date DESC
            '''
        ).fetchall()
    if not rows:
        return 0
    from datetime import date, timedelta
    streak = 0
    today = date.today()
    for i, row in enumerate(rows):
        expected = today - timedelta(days=i)
        log_date = row['log_date']
        # sqlite3 可能返回 date 对象或字符串，统一转为 date
        if isinstance(log_date, str):
            from datetime import date as _date
            log_date = _date.fromisoformat(log_date)
        if log_date == expected:
            streak += 1
        else:
            break
    return streak
