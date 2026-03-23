"""统计看板主窗口 — Cozy 温馨版

标签页：
  0 - 数据概览（今日/本周/总计）
  1 - 24h 柱状图
  2 - 14 天折线图
  3 - 热力日历
  4 - 设置

每 60 秒自动刷新图表。
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QTabWidget, QScrollArea, QSpinBox, QPushButton,
    QFrame, QSizePolicy, QGraphicsDropShadowEffect
)
from PyQt6.QtGui import QFont, QColor

import db
from charts import HourBarChart, TrendLineChart, HeatCalendar, InterruptLineChart, MaxFocusLineChart

# ── 全局样式表 ────────────────────────────────────────────
DASHBOARD_QSS = """
QWidget#DashRoot {
    background: #FFFDE7;
}

QTabWidget::pane {
    border: none;
    background: #FFFDE7;
}

QTabWidget::tab-bar {
    alignment: left;
}

QTabBar::tab {
    background: #FFF8E1;
    color: #795548;
    border: 1px solid #FFD54F;
    border-bottom: none;
    border-radius: 8px 8px 0 0;
    padding: 8px 18px;
    margin-right: 3px;
    font-family: 'Microsoft YaHei', sans-serif;
    font-size: 13px;
}

QTabBar::tab:selected {
    background: #FFFDE7;
    color: #E65100;
    border-color: #FFB300;
    font-weight: bold;
}

QTabBar::tab:hover:!selected {
    background: #FFF3E0;
    color: #BF360C;
}

QScrollArea {
    border: none;
    background: transparent;
}

QSpinBox {
    border: 1.5px solid #FFD54F;
    border-radius: 8px;
    padding: 4px 10px;
    background: #FFF8E1;
    color: #4E342E;
    font-size: 13px;
    font-family: 'Microsoft YaHei', sans-serif;
}

QSpinBox:focus {
    border-color: #FF8F00;
}

QPushButton#SaveBtn {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #FFB300, stop:1 #FF8F00);
    color: white;
    border: none;
    border-radius: 10px;
    padding: 8px 28px;
    font-size: 13px;
    font-family: 'Microsoft YaHei', sans-serif;
    font-weight: bold;
}

QPushButton#SaveBtn:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #FFC107, stop:1 #FF9800);
}

QPushButton#SaveBtn:pressed {
    background: #E65100;
}

QLabel#SectionTitle {
    color: #E65100;
    font-size: 11px;
    font-family: 'Microsoft YaHei', sans-serif;
    letter-spacing: 2px;
}
"""

# 卡片配置：(key, 标题, 图标, 渐变起色, 渐变止色, 文字色)
CARD_CONFIG = [
    ('today',     '今日学习',     '☀',  '#FFF3E0', '#FFE0B2', '#E65100'),
    ('week',      '本周学习',     '📅', '#E8F5E9', '#C8E6C9', '#2E7D32'),
    ('total',     '累计学习',     '🏆', '#E3F2FD', '#BBDEFB', '#1565C0'),
    ('streak',    '连续学习',     '🔥', '#FFF8E1', '#FFECB3', '#F57F17'),
    ('max_focus', '单次最长专注', '⏱', '#F3E5F5', '#E1BEE7', '#6A1B9A'),
    ('interrupt',  '今日干扰次数', '🔔', '#FCE4EC', '#F8BBD9', '#AD1457'),
]


class Dashboard(QWidget):
    def __init__(self, engine=None, parent=None):
        super().__init__(parent)
        self._engine = engine
        self.setObjectName('DashRoot')
        self.setWindowTitle('StudyFlow 统计看板')
        self.resize(920, 640)
        self.setMinimumSize(720, 520)
        self.setStyleSheet(DASHBOARD_QSS)

        self._build_ui()
        self._refresh_overview()

        self._timer = QTimer(self)
        self._timer.setInterval(60_000)
        self._timer.timeout.connect(self._refresh_all)
        self._timer.start()

        # 整点 timer：每次触发后重新计算下一个整点，保证休眠唤醒后仍对齐
        self._hourly_timer = QTimer(self)
        self._hourly_timer.setSingleShot(True)
        self._hourly_timer.timeout.connect(self._on_hourly_tick)
        self._schedule_hourly_timer()

    # ── UI 构建 ────────────────────────────────────────────

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(0)

        # 标题栏
        header = self._make_header()
        root.addWidget(header)
        root.addSpacing(12)

        tabs = QTabWidget()
        tabs.addTab(self._make_overview_tab(), '概览')
        tabs.addTab(self._make_hour_tab(),     '24h 分布')
        tabs.addTab(self._make_trend_tab(),    '本周趋势')
        tabs.addTab(self._make_calendar_tab(), '热力日历')
        tabs.addTab(self._make_settings_tab(), '设置')
        self._tabs = tabs

        tabs.currentChanged.connect(self._on_tab_changed)
        root.addWidget(tabs)

    def _make_header(self) -> QWidget:
        w = QWidget()
        w.setStyleSheet("""
            QWidget {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 #FF8F00, stop:0.5 #FFB300, stop:1 #66BB6A);
                border-radius: 14px;
            }
        """)
        lay = QHBoxLayout(w)
        lay.setContentsMargins(20, 12, 20, 12)

        icon_lbl = QLabel('☕')
        icon_lbl.setStyleSheet('background: transparent; font-size: 28px;')
        lay.addWidget(icon_lbl)

        lay.addSpacing(8)

        title = QLabel('StudyFlow')
        title.setStyleSheet("""
            background: transparent;
            color: white;
            font-family: 'Microsoft YaHei', sans-serif;
            font-size: 20px;
            font-weight: bold;
            letter-spacing: 1px;
        """)
        lay.addWidget(title)

        sub = QLabel('学习计时器')
        sub.setStyleSheet("""
            background: transparent;
            color: rgba(255,255,255,0.82);
            font-family: 'Microsoft YaHei', sans-serif;
            font-size: 12px;
        """)
        lay.addWidget(sub)
        lay.addStretch()

        self._header_status = QLabel('● 待机中')
        self._header_status.setStyleSheet("""
            background: transparent;
            color: rgba(255,255,255,0.9);
            font-family: 'Microsoft YaHei', sans-serif;
            font-size: 12px;
        """)
        lay.addWidget(self._header_status)
        return w

    # ── 概览标签页 ─────────────────────────────────────────

    def _make_overview_tab(self) -> QWidget:
        w = QWidget()
        w.setStyleSheet('background: #FFFDE7;')
        outer = QVBoxLayout(w)
        outer.setContentsMargins(16, 16, 16, 16)
        outer.setSpacing(12)

        section = QLabel('OVERVIEW')
        section.setObjectName('SectionTitle')
        outer.addWidget(section)

        # 3×2 网格卡片
        grid_top = QHBoxLayout()
        grid_mid = QHBoxLayout()
        grid_bot = QHBoxLayout()
        grid_top.setSpacing(12)
        grid_mid.setSpacing(12)
        grid_bot.setSpacing(12)

        self._cards: dict[str, QLabel] = {}
        for i, (key, title, icon, c1, c2, txt) in enumerate(CARD_CONFIG):
            card = self._make_card(title, icon, c1, c2, txt)
            self._cards[key] = card
            if i < 2:
                grid_top.addWidget(card)
            elif i < 4:
                grid_mid.addWidget(card)
            else:
                grid_bot.addWidget(card)

        outer.addLayout(grid_top)
        outer.addLayout(grid_mid)
        outer.addLayout(grid_bot)
        outer.addStretch()
        return w

    def _make_card(self, title: str, icon: str, c1: str, c2: str, txt: str) -> QLabel:
        lbl = QLabel()
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl.setMinimumHeight(110)
        lbl.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        lbl.setStyleSheet(f"""
            QLabel {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                    stop:0 {c1}, stop:1 {c2});
                border-radius: 16px;
                color: {txt};
                font-family: 'Microsoft YaHei', sans-serif;
                padding: 12px;
            }}
        """)
        # 投影效果
        shadow = QGraphicsDropShadowEffect()
        shadow.setBlurRadius(18)
        shadow.setOffset(0, 3)
        shadow.setColor(QColor(0, 0, 0, 35))
        lbl.setGraphicsEffect(shadow)
        lbl._icon = icon
        lbl._title = title
        lbl._txt_color = txt
        return lbl

    def _set_card_text(self, key: str, value_line: str):
        lbl = self._cards[key]
        icon = lbl._icon
        title = lbl._title
        txt = lbl._txt_color
        lbl.setText(
            f'<div style="text-align:center;">'
            f'<span style="font-size:26px;">{icon}</span><br>'
            f'<span style="font-size:11px; color:{txt}; opacity:0.75;">{title}</span><br>'
            f'<span style="font-size:22px; font-weight:bold; color:{txt};">{value_line}</span>'
            f'</div>'
        )

    def _refresh_overview(self):
        today = date.today()

        today_min = _get_day_minutes(today, self._engine)
        h, m = divmod(today_min, 60)
        self._set_card_text('today', f'{h:02d}h {m:02d}m')

        week_start = today - timedelta(days=today.weekday())
        week_min = sum(
            _get_day_minutes(week_start + timedelta(days=i))
            for i in range(7)
        )
        wh, wm = divmod(week_min, 60)
        self._set_card_text('week', f'{wh:02d}h {wm:02d}m')

        total = db.get_total_minutes()
        th, tm = divmod(total, 60)
        self._set_card_text('total', f'{th}h {tm:02d}m')

        streak = db.get_streak_days()
        self._set_card_text('streak', f'{streak} 天')

        # 单次最长专注
        max_sec = self._engine.max_focus_sec if self._engine else 0
        mh, mrest = divmod(max_sec, 3600)
        mm, ms = divmod(mrest, 60)
        if mh > 0:
            self._set_card_text('max_focus', f'{mh}h {mm:02d}m')
        else:
            self._set_card_text('max_focus', f'{mm}m {ms:02d}s')

        # 干扰次数
        interrupts = self._engine.pause_count if self._engine else 0
        self._set_card_text('interrupt', f'{interrupts} 次')

        # 更新标题栏状态
        if self._engine and self._engine.is_running:
            self._header_status.setText('● 计时中')
        else:
            self._header_status.setText('● 待机中')

    # ── 图表标签页 ─────────────────────────────────────────

    def _make_hour_tab(self) -> QWidget:
        self._hour_chart = HourBarChart(self._engine)
        return self._hour_chart

    def _make_trend_tab(self) -> QWidget:
        from PyQt6.QtWidgets import QScrollArea, QVBoxLayout, QLabel
        container = QWidget()
        lay = QVBoxLayout(container)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(16)

        # 标题辅助函数
        def _section(text):
            lbl = QLabel(text)
            lbl.setStyleSheet("""
                font-family: 'Microsoft YaHei', sans-serif;
                font-size: 13px; font-weight: bold;
                color: #5D4037; padding: 4px 0;
            """)
            return lbl

        self._trend_chart = TrendLineChart(self._engine)
        self._trend_chart.setMinimumHeight(220)
        lay.addWidget(_section('📈 本周学习时长趋势'))
        lay.addWidget(self._trend_chart)

        self._interrupt_chart = InterruptLineChart(self._engine)
        self._interrupt_chart.setMinimumHeight(220)
        lay.addWidget(_section('🔔 本周干扰次数趋势'))
        lay.addWidget(self._interrupt_chart)

        self._maxfocus_chart = MaxFocusLineChart(self._engine)
        self._maxfocus_chart.setMinimumHeight(220)
        lay.addWidget(_section('⏱ 本周单次最长专注趋势'))
        lay.addWidget(self._maxfocus_chart)

        lay.addStretch()

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(container)
        scroll.setStyleSheet('QScrollArea { border: none; background: #FFFDE7; }')
        return scroll

    def _make_calendar_tab(self) -> QWidget:
        self._heat_calendar = HeatCalendar(self._engine)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self._heat_calendar)
        return scroll

    # ── 设置标签页 ─────────────────────────────────────────

    def _make_settings_tab(self) -> QWidget:
        w = QWidget()
        w.setStyleSheet('background: #FFFDE7;')
        lay = QVBoxLayout(w)
        lay.setAlignment(Qt.AlignmentFlag.AlignTop)
        lay.setContentsMargins(24, 24, 24, 24)
        lay.setSpacing(16)

        section = QLabel('SETTINGS')
        section.setObjectName('SectionTitle')
        lay.addWidget(section)

        # 分隔线
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setStyleSheet('color: #FFD54F;')
        lay.addWidget(line)
        lay.addSpacing(4)

        row = QHBoxLayout()
        goal_lbl = QLabel('每日目标（分钟）')
        goal_lbl.setStyleSheet("""
            font-family: 'Microsoft YaHei', sans-serif;
            font-size: 13px;
            color: #5D4037;
        """)
        row.addWidget(goal_lbl)
        row.addSpacing(12)
        self._goal_spin = QSpinBox()
        self._goal_spin.setRange(30, 1440)
        self._goal_spin.setSingleStep(30)
        self._goal_spin.setValue(
            int(db.get_setting('daily_goal_minutes') or 300)
        )
        self._goal_spin.setFixedWidth(100)
        row.addWidget(self._goal_spin)
        row.addStretch()
        lay.addLayout(row)

        lay.addSpacing(8)
        btn = QPushButton('保存设置')
        btn.setObjectName('SaveBtn')
        btn.setFixedWidth(120)
        btn.clicked.connect(self._save_settings)
        lay.addWidget(btn)
        lay.addStretch()
        return w

    def _save_settings(self):
        val = self._goal_spin.value()
        db.set_setting('daily_goal_minutes', str(val))
        self._heat_calendar.refresh()

    # ── 刷新 ───────────────────────────────────────────────

    def _on_tab_changed(self, idx: int):
        self._refresh_tab(idx)

    def _refresh_tab(self, idx: int):
        if idx == 0:
            self._refresh_overview()
        elif idx == 1:
            self._hour_chart.refresh()
        elif idx == 2:
            self._trend_chart.refresh()
            self._interrupt_chart.refresh()
            self._maxfocus_chart.refresh()
        elif idx == 3:
            self._heat_calendar.refresh()

    def _schedule_hourly_timer(self):
        """计算距下一个整点的毫秒数并启动 singleShot。每次触发后重新调度，确保休眠唤醒后仍对齐整点。"""
        now = datetime.now()
        next_hour = (now + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
        ms_to_next = int((next_hour - now).total_seconds() * 1000)
        self._hourly_timer.start(ms_to_next)

    def _on_hourly_tick(self):
        """整点触发：刷新 24h 分布图，然后重新调度下一个整点。"""
        if hasattr(self, '_hour_chart'):
            self._hour_chart.refresh()
        self._schedule_hourly_timer()

    def closeEvent(self, event):
        self._timer.stop()
        self._hourly_timer.stop()
        super().closeEvent(event)

    def _refresh_all(self):
        self._refresh_tab(self._tabs.currentIndex())


# ── 工具函数 ──────────────────────────────────────────────

def _get_day_minutes(d: date, engine=None) -> int:
    s = db.get_daily_summary(d.isoformat())
    val = s['total_minutes'] if s else 0
    if d == date.today() and engine and engine.is_running:
        val += engine.elapsed // 60
    return val
