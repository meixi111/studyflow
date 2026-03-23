"""图表组件

- HourBarChart:   24h 活跃分布柱状图（pyqtgraph）
- TrendLineChart: 14 天趋势折线图（pyqtgraph）
- HeatCalendar:   学习热力日历（QPainter，5 级颜色梯度）
"""

from __future__ import annotations

import math
from datetime import date, timedelta
from typing import List, Tuple, Dict

from PyQt6.QtCore import Qt, QRect, QSize
from PyQt6.QtGui import QColor, QPainter, QFont, QPen
from PyQt6.QtWidgets import QWidget, QSizePolicy

import pyqtgraph as pg

import db

# ── 调色板（暖色系）────────────────────────────────────────
GRAPH_BG    = '#FFFDF7'
GRAPH_FG    = '#5D4037'
BAR_COLOR   = '#FF8F00'
LINE_COLOR  = '#E65100'

# 热力日历 5 级颜色（0=无数据, 1-4=由浅到深，暖绿系，参考力扣风格更亮）
HEAT_COLORS = [
    QColor('#EBEDF0'),  # 0 级：无数据（浅灰）
    QColor('#9BE9A8'),  # 1 级：嫩绿
    QColor('#40C463'),  # 2 级：清绿
    QColor('#30A14E'),  # 3 级：草绿
    QColor('#216E39'),  # 4 级：深绿
]


def _pg_widget(title: str) -> pg.PlotWidget:
    pw = pg.PlotWidget(title=title)
    pw.setBackground(GRAPH_BG)
    pw.getAxis('left').setTextPen(GRAPH_FG)
    pw.getAxis('bottom').setTextPen(GRAPH_FG)
    pw.setMenuEnabled(False)
    # 禁用鼠标滚轮缩放和拖拽
    pw.setMouseEnabled(x=False, y=False)
    pw.getViewBox().setMouseEnabled(x=False, y=False)
    # 增加绘图区边距，防止数据标签被裁剪
    pw.plotItem.setContentsMargins(10, 10, 10, 10)
    return pw


# ── 24h 柱状图 ────────────────────────────────────────────

class HourBarChart(QWidget):
    """展示当日 0-23 时各小时投入分钟数。"""

    def __init__(self, engine=None, parent=None):
        super().__init__(parent)
        self._engine = engine
        self._pw = _pg_widget('今日 24h 分布')
        self._bar: pg.BarGraphItem | None = None

        from PyQt6.QtWidgets import QVBoxLayout
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self._pw)

        ax = self._pw.getAxis('bottom')
        ticks = [[(i, str(i)) for i in range(0, 24)]]
        ax.setTicks(ticks)
        self._pw.setXRange(-0.5, 23.5, padding=0)
        self._pw.setLabel('left', '分钟')
        self._pw.setLabel('bottom', '小时')

        self.refresh()

    def refresh(self):
        today = date.today().isoformat()
        minutes = _calc_hour_minutes(today, self._engine)
        y = [minutes.get(h, 0) for h in range(24)]

        # Y 轴从 0 起始，最大值 = 60 * 1.2 = 72，为顶部标签留出空间
        self._pw.setYRange(0, 72, padding=0)

        self._pw.clear()
        self._bar = pg.BarGraphItem(
            x=list(range(24)), height=y, width=0.7,
            brush=BAR_COLOR, pen=pg.mkPen(None)
        )
        self._pw.addItem(self._bar)
        # 数据标签
        for h, v in enumerate(y):
            if v > 0:
                text = pg.TextItem(text=str(int(v)), color=GRAPH_FG, anchor=(0.5, 1.2))
                text.setPos(h, v)
                self._pw.addItem(text)


# ── 本周折线图 ───────────────────────────────────────────

class TrendLineChart(QWidget):
    """展示本周（周一至今）每日学习总时长（小时）。"""

    def __init__(self, engine=None, parent=None):
        super().__init__(parent)
        self._engine = engine
        self._pw = _pg_widget('本周学习时长趋势')

        from PyQt6.QtWidgets import QVBoxLayout
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self._pw)

        self._pw.setLabel('left', '小时')
        self._pw.setLabel('bottom', '日期')
        self._pw.showGrid(x=True, y=True, alpha=0.2)

        self.refresh()

    def refresh(self):
        today = date.today()
        # 本周周一
        monday = today - timedelta(days=today.weekday())
        dates = [monday + timedelta(days=i) for i in range(7)]
        labels = [(i, d.strftime('%m/%d\n') + ['一','二','三','四','五','六','日'][i]) for i, d in enumerate(dates)]

        hours = []
        for d in dates:
            if d > today:
                hours.append(None)
                continue
            s = db.get_daily_summary(d.isoformat())
            val = s['total_minutes'] if s else 0
            if d == today and self._engine and self._engine.is_running:
                val += self._engine.elapsed // 60
            hours.append(round(val / 60, 1))

        self._pw.clear()
        self._pw.getAxis('bottom').setTicks([labels])
        self._pw.setXRange(-0.5, 6.5, padding=0)
        xs = [i for i, v in enumerate(hours) if v is not None]
        ys = [v for v in hours if v is not None]
        y_max = max(9, max(ys) * 1.25 + 1) if ys else 9
        self._pw.setYRange(0, y_max, padding=0)
        pen = pg.mkPen(color=LINE_COLOR, width=2)
        # 只绘制已有数据的点
        if xs:
            self._pw.plot(xs, ys, pen=pen, symbol='o', symbolSize=6,
                          symbolBrush=LINE_COLOR, symbolPen=None)
        # 数据点标签
        for i, v in zip(xs, ys):
            text = pg.TextItem(text=str(v), color=LINE_COLOR, anchor=(0.5, 1.2))
            text.setPos(i, v)
            self._pw.addItem(text)


# ── 热力日历 ──────────────────────────────────────────────

class HeatCalendar(QWidget):
    """热力日历：每行显示两个完整月，共 4 行（当月 + 前 3 个月）。"""

    CELL     = 18
    GAP      = 4
    STEP     = CELL + GAP
    TOP_PAD  = 28   # 月份标签 + 星期标签高度
    LEFT_PAD = 28   # 左侧星期标签宽度
    COL_GAP  = 24   # 两个月之间的间距
    ROW_GAP  = 32   # 行间距
    ROWS     = 2

    def __init__(self, engine=None, parent=None):
        super().__init__(parent)
        self._engine = engine
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._data: Dict[str, int] = {}
        self._months: list = []   # 按行分组，每行两个月
        self._target = int(db.get_setting('daily_goal_minutes') or 300)
        self._update_geometry()
        self.refresh()

    def _month_weeks(self, year: int, month: int) -> int:
        """计算某月从周日对齐后占几列（周数）。"""
        first = date(year, month, 1)
        # 第一天所在列（周日=0）
        first_col = (first.weekday() + 1) % 7
        import calendar
        days_in_month = calendar.monthrange(year, month)[1]
        return math.ceil((first_col + days_in_month) / 7)

    def _update_geometry(self):
        today = date.today()
        # 生成 4 个月：当月、前1月、前2月、前3月，按行分组（每行2个月）
        months = []
        for i in range(self.ROWS * 2 - 1, -1, -1):
            y = today.year
            m = today.month - i
            while m <= 0:
                m += 12
                y -= 1
            months.append((y, m))
        # 每行两个月
        self._months = [months[i*2:(i+1)*2] for i in range(self.ROWS)]

        # 计算最宽行的宽度
        max_w = 0
        for row_months in self._months:
            w = self.LEFT_PAD
            for j, (y, m) in enumerate(row_months):
                w += self._month_weeks(y, m) * self.STEP
                if j < len(row_months) - 1:
                    w += self.COL_GAP
            max_w = max(max_w, w)

        row_h = self.TOP_PAD + 7 * self.STEP
        total_h = self.ROWS * row_h + (self.ROWS - 1) * self.ROW_GAP + 16
        self.setMinimumSize(max_w + 16, total_h)

    def refresh(self):
        self._target = int(db.get_setting('daily_goal_minutes') or 300)
        self._update_geometry()
        today = date.today()
        self._data = {}
        # 加载所有涉及月份的数据
        for row_months in self._months:
            for y, m in row_months:
                import calendar
                days = calendar.monthrange(y, m)[1]
                for day in range(1, days + 1):
                    d = date(y, m, day)
                    s = db.get_daily_summary(d.isoformat())
                    val = s['total_minutes'] if s else 0
                    if d == today and self._engine and self._engine.is_running:
                        val += self._engine.elapsed // 60
                    self._data[d.isoformat()] = val
        self.update()

    def _level(self, minutes: int) -> int:
        if minutes <= 0:
            return 0
        t = self._target
        if minutes < t * 0.25:
            return 1
        if minutes < t * 0.50:
            return 2
        if minutes < t * 0.75:
            return 3
        return 4

    def paintEvent(self, _):
        import calendar
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        today = date.today()
        font = QFont()
        font.setPixelSize(10)
        painter.setFont(font)

        day_labels = ['日', '一', '二', '三', '四', '五', '六']
        row_h = self.TOP_PAD + 7 * self.STEP

        for r, row_months in enumerate(self._months):
            row_y = r * (row_h + self.ROW_GAP)

            # 星期标签
            painter.setPen(QColor(GRAPH_FG))
            for i, lbl in enumerate(day_labels):
                painter.drawText(4, row_y + self.TOP_PAD + i * self.STEP + self.CELL - 2, lbl)

            x_offset = self.LEFT_PAD
            for j, (year, month) in enumerate(row_months):
                days_in_month = calendar.monthrange(year, month)[1]
                first = date(year, month, 1)
                first_col = (first.weekday() + 1) % 7  # 周日=0
                weeks = math.ceil((first_col + days_in_month) / 7)

                # 月份标签
                painter.setPen(QColor(GRAPH_FG))
                month_font = QFont()
                month_font.setPixelSize(11)
                month_font.setBold(True)
                painter.setFont(month_font)
                painter.drawText(x_offset, row_y + 14, f'{year}年{month:02d}月')
                painter.setFont(font)

                # 绘制方块
                for day in range(1, days_in_month + 1):
                    d = date(year, month, day)
                    if d > today:
                        # 未来日期画浅色占位
                        col = (first_col + day - 1) // 7
                        row = (first_col + day - 1) % 7
                        x = x_offset + col * self.STEP
                        y = row_y + self.TOP_PAD + row * self.STEP
                        painter.setBrush(QColor('#F5F5F5'))
                        painter.setPen(Qt.PenStyle.NoPen)
                        painter.drawRoundedRect(x, y, self.CELL, self.CELL, 3, 3)
                        continue
                    minutes = self._data.get(d.isoformat(), 0)
                    level = self._level(minutes)
                    color = HEAT_COLORS[level]
                    col = (first_col + day - 1) // 7
                    row = (first_col + day - 1) % 7
                    x = x_offset + col * self.STEP
                    y = row_y + self.TOP_PAD + row * self.STEP
                    painter.setBrush(color)
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.drawRoundedRect(x, y, self.CELL, self.CELL, 3, 3)

                x_offset += weeks * self.STEP
                if j < len(row_months) - 1:
                    x_offset += self.COL_GAP

        painter.end()


# ── 本周干扰次数折线图 ──────────────────────────────────

class InterruptLineChart(QWidget):
    """展示本周（周一至今）每日干扰次数。"""

    def __init__(self, engine=None, parent=None):
        super().__init__(parent)
        self._engine = engine
        self._pw = _pg_widget('本周干扰次数趋势')

        from PyQt6.QtWidgets import QVBoxLayout
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self._pw)

        self._pw.setLabel('left', '次数')
        self._pw.setLabel('bottom', '日期')
        self._pw.showGrid(x=True, y=True, alpha=0.2)
        self.refresh()

    def refresh(self):
        today = date.today()
        monday = today - timedelta(days=today.weekday())
        dates = [monday + timedelta(days=i) for i in range(7)]
        labels = [(i, d.strftime('%m/%d\n') + ['一','二','三','四','五','六','日'][i]) for i, d in enumerate(dates)]

        counts = []
        for d in dates:
            if d > today:
                counts.append(None)
                continue
            sessions = db.get_sessions_for_date(d.isoformat())
            n = max(0, len(sessions) - 1) if sessions else 0
            if d == today and self._engine:
                n = self._engine.pause_count
            counts.append(n)

        self._pw.clear()
        self._pw.getAxis('bottom').setTicks([labels])
        self._pw.setXRange(-0.5, 6.5, padding=0)
        xs = [i for i, v in enumerate(counts) if v is not None]
        ys = [v for v in counts if v is not None]
        y_max = max(10, max(ys) * 1.25 + 2) if ys else 10
        self._pw.setYRange(0, y_max, padding=0)
        pen = pg.mkPen(color='#AD1457', width=2)
        if xs:
            self._pw.plot(xs, ys, pen=pen, symbol='o', symbolSize=6,
                          symbolBrush='#AD1457', symbolPen=None)
        for i, v in zip(xs, ys):
            text = pg.TextItem(text=str(v), color='#AD1457', anchor=(0.5, 1.2))
            text.setPos(i, v)
            self._pw.addItem(text)


# ── 本周最长专注折线图 ────────────────────────────────────

class MaxFocusLineChart(QWidget):
    """展示本周（周一至今）每日单次最长专注时间（分钟）。"""

    def __init__(self, engine=None, parent=None):
        super().__init__(parent)
        self._engine = engine
        self._pw = _pg_widget('本周单次最长专注趋势')

        from PyQt6.QtWidgets import QVBoxLayout
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self._pw)

        self._pw.setLabel('left', '分钟')
        self._pw.setLabel('bottom', '日期')
        self._pw.showGrid(x=True, y=True, alpha=0.2)
        self.refresh()

    def refresh(self):
        today = date.today()
        monday = today - timedelta(days=today.weekday())
        dates = [monday + timedelta(days=i) for i in range(7)]
        labels = [(i, d.strftime('%m/%d\n') + ['一','二','三','四','五','六','日'][i]) for i, d in enumerate(dates)]

        values = []
        for d in dates:
            if d > today:
                values.append(None)
                continue
            sessions = db.get_sessions_for_date(d.isoformat())
            if sessions:
                max_sec = max((s['duration_sec'] or 0) for s in sessions)
            else:
                max_sec = 0
            if d == today and self._engine:
                max_sec = max(max_sec, self._engine.max_focus_sec)
            values.append(max_sec // 60)

        self._pw.clear()
        self._pw.getAxis('bottom').setTicks([labels])
        self._pw.setXRange(-0.5, 6.5, padding=0)
        xs = [i for i, v in enumerate(values) if v is not None]
        ys = [v for v in values if v is not None]
        y_max = max(120, max(ys) * 1.25 + 10) if ys else 120
        self._pw.setYRange(0, y_max, padding=0)
        pen = pg.mkPen(color='#6A1B9A', width=2)
        if xs:
            self._pw.plot(xs, ys, pen=pen, symbol='o', symbolSize=6,
                          symbolBrush='#6A1B9A', symbolPen=None)
        for i, v in zip(xs, ys):
            text = pg.TextItem(text=str(v), color='#6A1B9A', anchor=(0.5, 1.2))
            text.setPos(i, v)
            self._pw.addItem(text)


# ── 内部工具 ──────────────────────────────────────────────

def _calc_hour_minutes(date_str: str, engine=None) -> Dict[int, float]:
    """计算指定日期各小时的投入分钟数（含活跃 session 实时增量）。

    跨天保护：将 session 时间范围裁剪到 date_str 当日 [00:00, 次日00:00) 内。
    """
    from datetime import datetime

    target_date = date.fromisoformat(date_str)
    day_start = datetime(target_date.year, target_date.month, target_date.day)
    day_end = day_start + timedelta(days=1)

    sessions = db.get_sessions_for_date(date_str)
    result: Dict[int, float] = {}

    for row in sessions:
        start_dt = datetime.fromisoformat(row['start_time'])
        if row['end_time']:
            end_dt = datetime.fromisoformat(row['end_time'])
        elif engine and engine.is_running and engine.session_id == row['id']:
            end_dt = datetime.now()
        else:
            continue

        # 裁剪到当日边界
        start_dt = max(start_dt, day_start)
        end_dt = min(end_dt, day_end)
        if start_dt >= end_dt:
            continue

        # 将 session 投影到各小时
        cur = start_dt
        while cur < end_dt:
            hour_end = cur.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
            seg_end = min(hour_end, end_dt)
            minutes = (seg_end - cur).total_seconds() / 60
            result[cur.hour] = result.get(cur.hour, 0) + minutes
            cur = seg_end

    return result
