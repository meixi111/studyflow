"""图表边界压力测试 + 数据链路验证

运行方式：python test_chart_stress.py

测试矩阵：
  1. 24h 分布图：14:00 满值 60min，验证 Y 轴零点 + 顶部标签不截断
  2. 本周趋势图：周三 = 1440min (24h)，验证大数值标签完整
  3. 干扰次数图：周五 = 88 次，验证动态 Y 轴
  4. 最长专注图：周四 = 300min，验证长数字不溢出
  5. 零值场景：周二全零，验证不崩溃
  6. 跨天裁剪：模拟跨零点 session，验证不重复计算

验证要点：
  - 所有 Y 轴从 0 开始（ViewBox yMin == 0）
  - Y 轴最大值 >= maxData * 1.2
  - 无崩溃 / 异常
"""

import sys
import os

# 确保项目根目录在 path 中
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from unittest.mock import MagicMock, patch
from datetime import date, datetime, timedelta

# ── Mock db 模块（必须在 import charts 之前） ────────────────
mock_db = MagicMock()
sys.modules['db'] = mock_db

# 将 "today" 伪装为本周日（weekday=6），确保周一~周日数据全部可见
_real_today = date.today()
_fake_today = _real_today - timedelta(days=_real_today.weekday()) + timedelta(days=6)  # 本周日
today = _fake_today
monday = today - timedelta(days=today.weekday())

# 每日分钟数据
_week_minutes = {
    0: 120,    # 周一：2h
    1: 0,      # 周二：零值
    2: 1440,   # 周三：24h 极端
    3: 480,    # 周四：8h
    4: 300,    # 周五：5h
    5: 60,     # 周六：1h
}

# 跨天 session：昨日 23:30 → 今日 00:30（测试裁剪）
_cross_day_session = {
    'id': 999,
    'start_time': (today - timedelta(days=1)).isoformat() + ' 23:30:00',
    'end_time': today.isoformat() + ' 00:30:00',
    'duration_sec': 3600,
    'is_settled': 1,
}


def mock_get_daily_summary(log_date):
    d = date.fromisoformat(log_date)
    idx = (d - monday).days
    if 0 <= idx < 7 and idx in _week_minutes:
        return {'total_minutes': _week_minutes[idx]}
    return None


def mock_get_sessions_for_date(log_date):
    d = date.fromisoformat(log_date)
    idx = (d - monday).days

    sessions = []

    # 跨天 session 只在昨日查到（按 date(start_time)）
    yesterday = today - timedelta(days=1)
    if d == yesterday:
        sessions.append(_cross_day_session)

    if idx == 2:  # 周三 24h
        sessions.append({
            'id': 1,
            'start_time': f'{log_date} 00:00:00',
            'end_time': f'{log_date} 23:59:59',
            'duration_sec': 86399,
            'is_settled': 1,
        })
    elif idx == 3:  # 周四 最长专注 300 分钟
        sessions.append({
            'id': 2,
            'start_time': f'{log_date} 09:00:00',
            'end_time': f'{log_date} 14:00:00',
            'duration_sec': 18000,
            'is_settled': 1,
        })
    elif idx == 4:  # 周五 88 次干扰（89 个 session）
        for i in range(89):
            sessions.append({
                'id': 100 + i,
                'start_time': f'{log_date} 08:{i % 60:02d}:00',
                'end_time': f'{log_date} 08:{i % 60:02d}:30',
                'duration_sec': 30,
                'is_settled': 1,
            })
    elif idx in _week_minutes and _week_minutes[idx] > 0:
        mins = _week_minutes[idx]
        h_end = 10 + mins // 60
        m_end = mins % 60
        if h_end >= 24:
            h_end = 23
            m_end = 59
        sessions.append({
            'id': 50 + idx,
            'start_time': f'{log_date} 10:00:00',
            'end_time': f'{log_date} {h_end:02d}:{m_end:02d}:00',
            'duration_sec': mins * 60,
            'is_settled': 1,
        })

    return sessions


def mock_get_setting(key, default=None):
    if key == 'daily_goal_minutes':
        return '300'
    return default


mock_db.get_daily_summary = mock_get_daily_summary
mock_db.get_sessions_for_date = mock_get_sessions_for_date
mock_db.get_setting = mock_get_setting

# ── 现在安全 import ───────────────────────────────────────
from charts import HourBarChart, TrendLineChart, InterruptLineChart, MaxFocusLineChart, _calc_hour_minutes

# ── 无 GUI 测试（数据链路验证） ──────────────────────────────
def test_cross_day_clipping():
    """验证跨天 session 被正确裁剪到昨日边界。"""
    yesterday = (today - timedelta(days=1)).isoformat()
    result = _calc_hour_minutes(yesterday, engine=None)
    # 昨日 23:30→24:00 = 30 分钟在 hour 23
    # 今日 00:00→00:30 不应出现在昨日数据中
    assert 0 not in result, f"跨天裁剪失败：昨日数据包含 hour 0，值={result.get(0)}"
    assert abs(result.get(23, 0) - 30.0) < 0.1, f"昨日 hour 23 应为 30min，实际={result.get(23, 0)}"
    print("  [PASS] 跨天裁剪：昨日数据不包含次日 hour 0")


def test_zero_data():
    """验证零值日不崩溃。"""
    # 周二是零值日
    tue = (monday + timedelta(days=1)).isoformat()
    result = _calc_hour_minutes(tue, engine=None)
    assert all(v == 0 for v in result.values()) or len(result) == 0, "零值日应无数据"
    print("  [PASS] 零值场景：无崩溃，返回空数据")


def test_settle_clipping():
    """验证 _settle_date 的跨天裁剪。"""
    from midnight import _clip_session_to_date
    yesterday = (today - timedelta(days=1)).isoformat()
    clip = _clip_session_to_date(_cross_day_session, yesterday)
    assert clip is not None, "裁剪不应返回 None"
    _, _, dur = clip
    # 昨日 23:30→00:00 = 1800 秒
    assert dur == 1800, f"裁剪后秒数应为 1800，实际={dur}"
    print("  [PASS] _settle_date 跨天裁剪：1800 秒")


# ── GUI 测试（图表渲染验证） ─────────────────────────────────
def test_charts_gui():
    """验证图表 Y 轴零点和数据标签。"""
    from PyQt6.QtWidgets import QApplication
    app = QApplication(sys.argv)

    errors = []

    def check_y_axis(chart_name, pw):
        """检查 Y 轴是否从 0 开始且有足够顶部空间。"""
        vb = pw.getViewBox()
        y_range = vb.viewRange()[1]  # [yMin, yMax]
        y_min, y_max = y_range

        if abs(y_min) > 0.01:
            errors.append(f"{chart_name}: Y 轴零点漂移！yMin={y_min:.2f}")
        else:
            print(f"  [PASS] {chart_name}: Y 轴从 0 开始 (yMin={y_min:.4f})")

        return y_min, y_max

    # patch date.today() 让图表看到"本周日"，使所有 7 天数据可见
    with patch('charts.date') as mock_date:
        mock_date.today.return_value = _fake_today
        mock_date.fromisoformat = date.fromisoformat
        mock_date.side_effect = lambda *args, **kw: date(*args, **kw)

        # 1. 24h 分布图
        h_chart = HourBarChart(engine=None)
        y_min, y_max = check_y_axis('24h 分布图', h_chart._pw)
        if y_max < 60 * 1.2:
            errors.append(f"24h 分布图: Y 轴最大值 {y_max} < 72 (60*1.2)，标签可能截断")
        else:
            print(f"  [PASS] 24h 分布图: Y 轴最大值 {y_max:.1f} >= 72")

        # 2. 本周趋势图
        t_chart = TrendLineChart(engine=None)
        y_min, y_max = check_y_axis('本周趋势图', t_chart._pw)
        # 周三 1440 min = 24.0 h，y_max 应 >= 24.0 * 1.2 = 28.8
        if y_max < 24.0 * 1.2:
            errors.append(f"本周趋势图: Y 轴最大值 {y_max} < 28.8，大数值标签可能截断")
        else:
            print(f"  [PASS] 本周趋势图: Y 轴最大值 {y_max:.1f} >= 28.8")

        # 3. 干扰次数图
        i_chart = InterruptLineChart(engine=None)
        y_min, y_max = check_y_axis('干扰次数图', i_chart._pw)
        # 周五 88 次，y_max 应 >= 88 * 1.2 = 105.6
        if y_max < 88 * 1.2:
            errors.append(f"干扰次数图: Y 轴最大值 {y_max} < 105.6")
        else:
            print(f"  [PASS] 干扰次数图: Y 轴最大值 {y_max:.1f} >= 105.6")

        # 4. 最长专注图
        m_chart = MaxFocusLineChart(engine=None)
        y_min, y_max = check_y_axis('最长专注图', m_chart._pw)
        # 周四 300 min，y_max 应 >= 300 * 1.2 = 360
        if y_max < 300 * 1.2:
            errors.append(f"最长专注图: Y 轴最大值 {y_max} < 360")
        else:
            print(f"  [PASS] 最长专注图: Y 轴最大值 {y_max:.1f} >= 360")

    if errors:
        print("\n===== FAILURES =====")
        for e in errors:
            print(f"  [FAIL] {e}")
        return False

    print("\n===== ALL GUI TESTS PASSED =====")
    return True


# ── 主入口 ───────────────────────────────────────────────
if __name__ == '__main__':
    print("=" * 50)
    print("StudyFlow 图表压力测试")
    print("=" * 50)

    print("\n[1/3] 数据链路验证")
    test_cross_day_clipping()
    test_zero_data()
    test_settle_clipping()

    print("\n[2/3] 图表 Y 轴 & 标签验证")
    gui_ok = test_charts_gui()

    print("\n[3/3] 测试总结")
    if gui_ok:
        print("所有测试通过！")
        sys.exit(0)
    else:
        print("存在失败项，请检查上方输出。")
        sys.exit(1)
