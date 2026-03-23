"""Cozy Float 悬浮窗

规格：
- 无边框、背景全透明、置顶
- 闲置态透明度 30%，Hover 态 95%，QPropertyAnimation 平滑过渡
- 未开始：深琥珀色 #C67100 ▶；计时中：柔和森林绿 #2E7D32 ‖ + 2s 淡金色呼吸灯
- 计时中 Hover 时右侧显示 HH:MM:SS（12px 暖深灰 #424242）
- 左键单击切换；长按(>300ms)拖拽，自由放置，记忆坐标；右键菜单含「隐藏」
"""

from __future__ import annotations

import sys
from datetime import datetime
from typing import Optional

from PyQt6.QtCore import (
    Qt, QPoint, QTimer, QPropertyAnimation,
    QEasingCurve, pyqtProperty, QRect
)
from PyQt6.QtGui import (
    QColor, QPainter, QFont, QFontMetrics,
    QAction, QCursor, QRadialGradient
)
from PyQt6.QtWidgets import QWidget, QApplication, QMenu

import db
from timer_engine import TimerEngine

# ── 尺寸常量 ──────────────────────────────────────────────
WIDGET_SIZE   = 52          # 悬浮窗正方形边长（px），略大更温馨
ICON_FONT_PT  = 19          # 图标字体大小
TIME_FONT_PX  = 12          # 计时文字字体大小
TIME_GAP      = 8           # 计时文字距悬浮窗右侧距离
DRAG_THRESH   = 300         # 长按触发拖拽的毫秒数

# ── 透明度 ────────────────────────────────────────────────
OPACITY_IDLE   = 0.30
OPACITY_HOVER  = 0.95
ANIM_DURATION  = 220        # ms

# ── 颜色 ──────────────────────────────────────────────────
COLOR_IDLE     = QColor(0xC6, 0x71, 0x00)   # 深琥珀 #C67100
COLOR_RUNNING  = QColor(0x2E, 0x7D, 0x32)   # 柔和森林绿 #2E7D32
COLOR_GLOW     = QColor(0xFF, 0xEC, 0xB3)   # 淡金色 #FFECB3
COLOR_TIME_TXT = QColor(0x42, 0x42, 0x42)   # 暖深灰 #424242
COLOR_BG_IDLE  = QColor(0xFF, 0xF8, 0xF0, 180)   # 温暖米白底
COLOR_BG_RUN   = QColor(0xF1, 0xF8, 0xE9, 200)   # 淡绿底


class FloatingWidget(QWidget):
    def __init__(self, engine: 'TimerEngine | None' = None):
        super().__init__()
        if engine is not None:
            self._engine = engine
            self._engine.on_tick = self._on_tick
        else:
            self._engine = TimerEngine(on_tick=self._on_tick)

        self._hidden = False  # 隐藏悬浮窗状态

        self._setup_window()
        self._setup_animation()
        self._setup_timers()
        self._load_position()

        # 拖拽状态
        self._drag_active  = False
        self._press_pos: Optional[QPoint] = None
        self._drag_offset: Optional[QPoint] = None
        self._press_timer  = QTimer(self)
        self._press_timer.setSingleShot(True)
        self._press_timer.setInterval(DRAG_THRESH)
        self._press_timer.timeout.connect(self._start_drag)

        # 呼吸灯
        self._breath_val   = 0.0
        self._breath_dir   = 1

        # hover 状态
        self._hovered = False

    # ── 窗口初始化 ─────────────────────────────────────────

    def _setup_window(self):
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(WIDGET_SIZE, WIDGET_SIZE)
        self.setMouseTracking(True)

    def _setup_animation(self):
        self._opacity = OPACITY_IDLE
        self._anim = QPropertyAnimation(self, b"opacity", self)
        self._anim.setDuration(ANIM_DURATION)
        self._anim.setEasingCurve(QEasingCurve.Type.InOutQuad)

    def _setup_timers(self):
        # 呼吸灯定时器（40ms ≈ 25fps，2s 一周期）
        self._breath_timer = QTimer(self)
        self._breath_timer.setInterval(40)
        self._breath_timer.timeout.connect(self._update_breath)

        # UI 刷新计时器（每秒）
        self._ui_timer = QTimer(self)
        self._ui_timer.setInterval(1000)
        self._ui_timer.timeout.connect(self.update)
        self._ui_timer.start()

    def _load_position(self):
        x = db.get_setting('widget_x')
        y = db.get_setting('widget_y')
        screen = QApplication.primaryScreen().availableGeometry()
        if x and y:
            # 确保坐标在屏幕范围内
            px = max(screen.left(), min(int(x), screen.right() - WIDGET_SIZE))
            py = max(screen.top(),  min(int(y), screen.bottom() - WIDGET_SIZE))
            self.move(px, py)
        else:
            # 默认右上角
            self.move(screen.width() - WIDGET_SIZE - 16, 16)

    # ── pyqtProperty: opacity ──────────────────────────────

    def _get_opacity(self) -> float:
        return self._opacity

    def _set_opacity(self, val: float):
        self._opacity = val
        self.setWindowOpacity(val)

    opacity = pyqtProperty(float, _get_opacity, _set_opacity)

    # ── 绘制 ───────────────────────────────────────────────

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        running = self._engine.is_running
        r = WIDGET_SIZE // 2
        cx, cy = r, r

        # 背景圆形（带温暖底色）
        bg = COLOR_BG_RUN if running else COLOR_BG_IDLE
        painter.setBrush(bg)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(2, 2, WIDGET_SIZE - 4, WIDGET_SIZE - 4)

        # 呼吸光晕（计时中：淡金色径向渐变）
        if running:
            glow_alpha = int(60 + self._breath_val * 120)
            grad = QRadialGradient(cx, cy, r)
            c1 = QColor(COLOR_GLOW)
            c1.setAlpha(glow_alpha)
            c2 = QColor(COLOR_GLOW)
            c2.setAlpha(0)
            grad.setColorAt(0.3, c1)
            grad.setColorAt(1.0, c2)
            painter.setBrush(grad)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(0, 0, WIDGET_SIZE, WIDGET_SIZE)

        # 边框细线（温暖）
        border_color = QColor(COLOR_RUNNING if running else COLOR_IDLE)
        border_color.setAlpha(100)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        from PyQt6.QtGui import QPen
        pen = QPen(border_color, 1.5)
        painter.setPen(pen)
        painter.drawEllipse(2, 2, WIDGET_SIZE - 4, WIDGET_SIZE - 4)

        # 图标
        icon = '‖' if running else '▶'
        color = COLOR_RUNNING if running else COLOR_IDLE
        font = QFont()
        font.setPointSize(ICON_FONT_PT)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(color)
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, icon)

        # 计时文字（Hover + 计时中才显示）
        if self._hovered and running:
            self._draw_time_label(painter)

        painter.end()

    def _draw_time_label(self, painter: QPainter):
        elapsed = self._engine.elapsed
        h = elapsed // 3600
        m = (elapsed % 3600) // 60
        s = elapsed % 60
        text = f"{h:02d}:{m:02d}:{s:02d}"

        font = QFont("Microsoft YaHei, Noto Sans SC, sans-serif")
        font.setPixelSize(TIME_FONT_PX)
        font.setBold(False)
        painter.setFont(font)

        fm = QFontMetrics(font)
        tw = fm.horizontalAdvance(text)
        th = fm.height()

        screen = QApplication.primaryScreen().availableGeometry()
        # 自适应避障：靠右则显示在左侧
        if self.x() + WIDGET_SIZE + TIME_GAP + tw + 4 > screen.right():
            x = -TIME_GAP - tw
        else:
            x = WIDGET_SIZE + TIME_GAP

        y = (WIDGET_SIZE - th) // 2 + fm.ascent()

        # 文字背景小药丸
        bg = QColor(0xFF, 0xF8, 0xF0, 200)
        painter.setBrush(bg)
        painter.setPen(Qt.PenStyle.NoPen)
        pad = 4
        painter.drawRoundedRect(x - pad, (WIDGET_SIZE - th) // 2 - pad // 2,
                                 tw + pad * 2, th + pad, 6, 6)

        painter.setPen(COLOR_TIME_TXT)
        painter.drawText(x, y, text)

    # ── 呼吸灯 ─────────────────────────────────────────────

    def _update_breath(self):
        # 2s 一周期：每 40ms 步进 0.04，50步=2s
        self._breath_val += 0.04 * self._breath_dir
        if self._breath_val >= 1.0:
            self._breath_val = 1.0
            self._breath_dir = -1
        elif self._breath_val <= 0.0:
            self._breath_val = 0.0
            self._breath_dir = 1
        self.update()

    # ── 鼠标事件 ───────────────────────────────────────────

    def enterEvent(self, _):
        self._hovered = True
        self._animate_opacity(OPACITY_HOVER)

    def leaveEvent(self, _):
        if not self._drag_active:
            self._hovered = False
            self._animate_opacity(OPACITY_IDLE)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_pos = event.globalPosition().toPoint()
            self._drag_offset = event.position().toPoint()
            self._press_timer.start()
        elif event.button() == Qt.MouseButton.RightButton:
            self._show_context_menu(event.globalPosition().toPoint())

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_timer.stop()
            if self._drag_active:
                self._drag_active = False
                self._clamp_to_screen()  # 仅防止超出屏幕，不吸附边缘
                self._save_position()
                self.update()
            else:
                # 短按 = 切换状态
                self._engine.toggle()
                if self._engine.is_running:
                    self._breath_timer.start()
                else:
                    self._breath_timer.stop()
                    self._breath_val = 0.0
                self.update()

    def mouseMoveEvent(self, event):
        if self._drag_active:
            new_pos = event.globalPosition().toPoint() - self._drag_offset
            self.move(new_pos)

    def _start_drag(self):
        self._drag_active = True

    # ── 限制在屏幕内（不吸附） ──────────────────────────────

    def _clamp_to_screen(self):
        """拖拽结束后仅保证不超出屏幕边界，不强制吸边。"""
        screen: QRect = QApplication.primaryScreen().availableGeometry()
        x = max(screen.left(), min(self.x(), screen.right() - WIDGET_SIZE))
        y = max(screen.top(),  min(self.y(), screen.bottom() - WIDGET_SIZE))
        self.move(x, y)

    # ── 右键菜单 ───────────────────────────────────────────

    def _show_context_menu(self, pos: QPoint):
        menu = QMenu(self)
        menu.setStyleSheet("""
            QMenu {
                background: #FFFDE7;
                border: 1px solid #FFD54F;
                border-radius: 10px;
                padding: 6px 4px;
                font-family: 'Microsoft YaHei', sans-serif;
                font-size: 13px;
                color: #4E342E;
            }
            QMenu::item {
                padding: 6px 20px 6px 14px;
                border-radius: 6px;
                margin: 1px 4px;
            }
            QMenu::item:selected {
                background: #FFE082;
                color: #3E2723;
            }
            QMenu::separator {
                height: 1px;
                background: #FFD54F;
                margin: 4px 10px;
            }
        """)
        menu.addAction('📊 统计看板', self.open_dashboard)
        menu.addSeparator()

        hide_action = menu.addAction('👻 隐藏悬浮窗' if not self._hidden else '👁 显示悬浮窗')
        hide_action.triggered.connect(self._toggle_hidden)
        menu.addSeparator()

        menu.addAction('❌ 退出', self._quit)
        menu.exec(pos)

    def _toggle_hidden(self):
        """隐藏/显示悬浮窗（托盘图标仍然存在）。"""
        self._hidden = not self._hidden
        if self._hidden:
            self.hide()
        else:
            self.show()

    def show_widget(self):
        """从托盘恢复显示。"""
        self._hidden = False
        self.show()

    def open_dashboard(self):
        """打开统计看板（全局唯一实例）。"""
        from dashboard import Dashboard
        if not hasattr(self, '_dashboard') or not self._dashboard.isVisible():
            self._dashboard = Dashboard(self._engine)
        self._dashboard.show()
        self._dashboard.raise_()
        self._dashboard.activateWindow()

    def _quit(self):
        self._engine.shutdown()
        self._save_position()
        QApplication.quit()

    # ── 位置持久化 ─────────────────────────────────────────

    def _save_position(self):
        db.set_setting('widget_x', str(self.x()))
        db.set_setting('widget_y', str(self.y()))

    # ── 计时回调 ───────────────────────────────────────────

    def _on_tick(self, elapsed: int):
        pass

    # ── 关闭事件 ───────────────────────────────────────────

    def closeEvent(self, event):
        self._engine.shutdown()
        self._save_position()
        event.accept()

    # ── 动画辅助 ───────────────────────────────────────────

    def _animate_opacity(self, target: float):
        self._anim.stop()
        self._anim.setStartValue(self._opacity)
        self._anim.setEndValue(target)
        self._anim.start()
