# StudyFlow — 温馨学习计时器

> 一款运行在 Windows 桌面的轻量学习计时工具，专注于陪伴感而非功能堆砌。

![icon](assets/icon_preview.png)

---

## 功能特性

### 悬浮计时窗
- 无边框透明悬浮窗，常驻屏幕角落，随时可见
- 闲置时透明度 30%，鼠标悬停自动升至 95%，平滑过渡
- **单击**开始 / 暂停计时
- **长按拖拽**自由移动，位置自动记忆
- **右键菜单**可隐藏悬浮窗
- 计时中实时显示 HH:MM:SS，并有柔和呼吸灯效果

### 数据统计面板
通过托盘图标右键打开，包含 5 个标签页：

| 标签     | 内容                        |
|--------|---------------------------|
| 数据概览   | 今日 / 本周 / 累计学习时长，完成率进度条   |
| 24h 分布 | 当日 0-23 时各小时投入分钟数柱状图      |
| 7天趋势   | 近一周每日学习时长折线图              |
| 热力日历   | 最近 4 个月（2×2）学习热力图，5 级颜色梯度 |
| 设置     | 每日目标分钟数                   |

### 可靠性保障
- **每 30 秒心跳持久化**，意外断电不丢数据
- **启动自愈**：检测上次未正常关闭的 session，自动补录
- **零点自动拆分**：跨天计时自动按日期分割，数据准确
- **离线补偿**：补算历史未结算的每日汇总

---

## 安装使用（普通用户）

### 方式一：下载安装包（推荐）

1. 前往 [Releases](../../releases) 页面，下载最新的 `StudyFlow_Setup.exe`
2. 双击运行安装程序，按提示完成安装
3. 安装完成后桌面出现快捷方式，双击即可启动

> 数据存储在 `%APPDATA%\StudyFlow\data\studytime.db`，卸载时数据保留。

---

## 开发者指南

### 环境要求
- Python 3.10+
- Windows 10/11

### 克隆与安装依赖

```bash
git clone https://github.com/meixi111/studyflow.git
cd studytime
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

### 直接运行

```bash
.venv\Scripts\python main.py
```

### 打包为安装程序

1. 安装 [Inno Setup 6](https://jrsoftware.org/isdl.php)
2. 双击项目根目录的 `build.bat`
3. 等待完成后，安装包生成于 `dist_installer\StudyFlow_Setup.exe`

> `build.bat` 会自动安装 PyInstaller、打包 exe、编译安装程序，一键完成。

### 项目结构

```
studytime/
├── main.py            # 程序入口
├── timer_engine.py    # 计时核心逻辑
├── db.py              # SQLite 数据库操作
├── widget.py          # 悬浮计时窗
├── tray.py            # 系统托盘图标与菜单
├── dashboard.py       # 数据统计面板
├── charts.py          # 图表组件（柱状图/折线图/热力日历）
├── midnight.py        # 零点拆分 & 断电自愈
├── make_icon.py       # 图标生成脚本
├── build.bat          # 一键打包脚本
├── studytime.spec     # PyInstaller 配置
├── installer.iss      # Inno Setup 配置
├── requirements.txt   # Python 依赖
└── assets/
    ├── icon.ico       # 应用图标
    └── icon_preview.png
```

### 依赖

| 包 | 用途 |
|----|------|
| PyQt6 | GUI 框架 |
| pyqtgraph | 图表绘制 |

---

## 数据说明

- 所有数据存储在本地 SQLite 数据库，不联网，不上传
- 开发模式数据路径：`data/studytime.db`
- 安装包模式数据路径：`%APPDATA%\StudyFlow\data\studytime.db`

---

## License

MIT
