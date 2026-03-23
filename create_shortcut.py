"""在桌面创建 StudyFlow 快捷方式（Windows）。

运行方式：
    python create_shortcut.py
"""

import os
import sys
from pathlib import Path


def create_shortcut():
    try:
        import winshell
        from win32com.client import Dispatch
    except ImportError:
        print('缺少依赖，请先运行: pip install winshell pywin32')
        sys.exit(1)

    desktop = Path(winshell.desktop())
    shortcut_path = desktop / 'StudyFlow.lnk'
    target = Path(sys.executable)          # 当前 python.exe
    script = Path(__file__).parent / 'main.py'

    shell = Dispatch('WScript.Shell')
    lnk = shell.CreateShortCut(str(shortcut_path))
    lnk.Targetpath = str(target)
    lnk.Arguments = f'"{script}"'
    lnk.WorkingDirectory = str(script.parent)
    lnk.Description = 'StudyFlow 学习计时器'

    # 尝试使用 assets 目录下的图标
    ico = script.parent / 'assets' / 'icon.ico'
    if ico.exists():
        lnk.IconLocation = str(ico)

    lnk.save()
    print(f'快捷方式已创建：{shortcut_path}')


if __name__ == '__main__':
    create_shortcut()
