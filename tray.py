from PyQt6.QtWidgets import QSystemTrayIcon, QMenu
from PyQt6.QtGui import QIcon, QPixmap, QColor, QPainter, QPen
from PyQt6.QtCore import QSize, Qt


def _make_icon() -> QIcon:
    """生成温馨琥珀色圆形图标。"""
    px = QPixmap(QSize(32, 32))
    px.fill(QColor(0, 0, 0, 0))
    p = QPainter(px)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    # 外圈
    p.setBrush(QColor('#FFB300'))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawEllipse(2, 2, 28, 28)
    # 内圈高光
    p.setBrush(QColor('#FFD54F'))
    p.drawEllipse(7, 6, 14, 12)
    # 中心小点
    p.setBrush(QColor('#E65100'))
    p.drawEllipse(13, 13, 6, 6)
    p.end()
    return QIcon(px)


MENU_QSS = """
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
        padding: 7px 20px 7px 14px;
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
"""


class TrayIcon(QSystemTrayIcon):
    def __init__(self, widget, parent=None):
        super().__init__(_make_icon(), parent)
        self._widget = widget
        self.setToolTip('StudyFlow ☕')
        self._build_menu()
        self.activated.connect(self._on_activated)

    def _build_menu(self):
        menu = QMenu()
        menu.setStyleSheet(MENU_QSS)
        menu.addAction('☕ StudyFlow').setEnabled(False)
        menu.addSeparator()
        self._toggle_widget_action = menu.addAction('', self._toggle_widget)
        self._update_toggle_label()
        menu.addAction('📊 打开看板', self._open_dashboard)
        menu.addSeparator()
        menu.addAction('❌ 退出', self._quit)
        self.setContextMenu(menu)

    def _on_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self._open_dashboard()

    def _update_toggle_label(self):
        hidden = getattr(self._widget, '_hidden', False)
        self._toggle_widget_action.setText('👁 显示悬浮窗' if hidden else '👻 隐藏悬浮窗')

    def _toggle_widget(self):
        self._widget._toggle_hidden()
        self._update_toggle_label()

    def _open_dashboard(self):
        self._widget.open_dashboard()

    def _quit(self):
        from PyQt6.QtWidgets import QApplication
        self._widget._engine.shutdown()
        QApplication.quit()
