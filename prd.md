# [产品需求文档 (PRD)：StudyFlow 温馨版学习计时器 v2.2]

## 1. 文档概述
- **产品名称**：StudyFlow
- **版本**：v2.2 (Cozy Spec)
- **核心定位**：极简、温馨、具备数据自愈能力与基础统计的桌面学习计时工具。
- **设计哲学**：温馨相伴（Cozy Float）、专注不息（Robust Engine）、数据量化（Data Insight）。

---

## 2. 视觉与交互规范 (Cozy Float UI)

### 2.1 设计风格综述
- **风格**：从极简工业风转变为 **“温暖、舒适、微质感” 的重塑极简风**。
- **色彩体系**：弃用清冷的黑白灰，采用**低饱和度的暖色调**。
- **形状**：控件采用大圆角设计，减少尖锐感。

### 2.2 悬浮窗（Floating Widget）物理特性
- **窗口属性**：无边框 (Frameless)、置顶显示 (Always on Top)、完全背景透明。
- **透明度策略**：
    - **闲置态 (Idle)**：鼠标离开时，按钮透明度为 **30%**（提高基础可见度，更显温馨）。
    - **激活态 (Hover)**：鼠标进入，透明度平滑过渡到 **95%**。
- **色彩与配色**：
    - **未开始状态**：
        - 图标：`▶` 采用 **深琥珀色 (#C67100)**，颜色加深，醒目且温暖。
        - 呼吸灯：无。
    - **计时中状态**：
        - 图标：`‖` 采用 **柔和森林绿 (#2E7D32)**。
        - 呼吸灯：边缘附带 2s 周期的柔和 **淡金色 (#FFECB3)** 呼吸灯动画。
- **交互逻辑**：
    - **左键单击**：切换 `开始计时` / `停止计时`。
    - **长按拖拽**：**支持放置在屏幕的任意部分，不再强制吸附边缘。程序需记忆最终放置坐标。**
    - **右键单击**：呼出温馨风格的右键菜单。
- **微型数字计时**：
    - **显示时机**：仅在悬浮窗激活态（Hover）且处于 “计时中” 状态时显示。
    - **显示格式**：HH:MM:SS。
    - **样式规格**：
        - **字体**：12px 柔和无衬线字体（如 Source Sans Pro 或圆体，易读且不生硬）；
        - **颜色**：**暖深灰 (#424242)**；
    - **位置**：悬浮窗右侧 8px 处，垂直居中；
    - **自适应避障**：若悬浮窗过于靠右，数字自动切换至图标左侧显示。
    - **刷新频率**：每秒刷新 1 次。

### 2.3 统计看板 (Dashboard) 布局
- **整体风格**：采用柔和的卡片式设计，背景色为 **极淡的米色 (#FFFDE7)**，非纯白。
- **入口**：右键菜单或双击悬浮窗。
- **模块**：温馨的数据概览卡片、24h 柱状图（暖绿色调）、趋势折线图（琥珀色调）、热力日历(单行显示两个月，界面中共显示4行)、设置页面，单次不间断时长。

---

## 3. 核心功能逻辑与算法

### 3.1 鲁棒计时引擎 (Robust Timing Engine)
- **心跳持久化**：每 30 秒自动写入一次临时心跳记录。
- **关机自动保护**：程序必须捕捉系统 `WM_QUERYENDSESSION` 或 `SIGTERM` 信号。在系统关机或程序关闭前，**必须**自动执行停止逻辑，封存当前时间戳为 `end_time`。
- **断电自愈机制**：若启动时检测到未闭合 session，对比最后心跳与当前时间。若间隔过大，以最后心跳为准强制闭合。

### 3.2 零点结算与离线同步 (Midnight Logic)
- **跨天拆分**：用户学习跨越零点时，在 00:00:00 瞬间，闭合当前 Session A，并立即以相同状态开启 Session B。
- **离线补偿**：若零点时电脑未开机，程序在下次启动时自动扫描并补算 `daily_summaries` 数据。

### 3.3 快速启动与部署
- **快捷方式**：**应用安装/部署脚本需自动在桌面创建快速启动快捷方式。**
- **图标**：快捷方式使用专用的 StudyFlow 温馨风格图标（琥珀色色调）。

---

## 4. 可视化模块规格

### 4.1 学习热力日历 (Learning Calendar)
1. **目标值配置**：默认 300min/5h。
2. **颜色梯度映射 (温馨暖绿系)**：
    - **0% (0h)**：#FFFFFF (纯白背景)
    - **1% - 25%**：**#E8F5E9 (极浅绿)**
    - **26% - 50%**：**#C8E6C9 (浅绿)**
    - **51% - 75%**：**#A5D6A7 (柔绿)**
    - **76% - 100%+**：**#81C784 (暖绿)**
3. **布局**：共显示 2 行，每行显示 2 个月（总计展示最近 4 个月的数据）。
### 4.2 7 天趋势统计 (Scrolling Trend Section)

#### 图表通用要求：
- **数据标签**：每个数据点上方必须直接显示具体数值（Static Data Labels）。
- **线条样式**：琥珀色加粗平滑曲线，带半透明阴影填充。

#### 图表 A：7 天总时长趋势
- **纵坐标 (Y-Axis)**：单位为 小时 (h)，最大值固定为 9。
- **计算逻辑**：total_minutes / 60.0。

#### 图表 B：7 天干扰次数统计 
- **纵坐标 (Y-Axis)**：最大值固定为 50。
- **计算逻辑**：统计每日点击 Pause 按钮的总次数。
- **意义**：干扰次数越少，代表专注质量（Deep Work）越高。

#### 图表 C： 天每日最长专注时间 
- **纵坐标 (Y-Axis)**：单位为 分钟 (m)。
- **计算逻辑**：取当日所有 session 中 duration_sec 最大的一条记录。


计算逻辑：取当日所有 session 中 duration_sec 最大的一条记录。
---

## 5. 数据架构 (SQLite Schema)

```sql
-- 配置表
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT
);

-- 初始化配置
INSERT OR IGNORE INTO settings (key, value) VALUES ('daily_goal_minutes', '300');
-- 记忆悬浮窗位置
INSERT OR IGNORE INTO settings (key, value) VALUES ('widget_x', '100');
INSERT OR IGNORE INTO settings (key, value) VALUES ('widget_y', '100');

-- 学习流表
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    start_time DATETIME NOT NULL,
    end_time DATETIME,
    duration_sec INTEGER DEFAULT 0,
    is_settled INTEGER DEFAULT 0, -- 0:活跃, 1：已结算
    status INTEGER DEFAULT 0     -- 0:活跃(Running), 1:暂停(Paused)
);

-- 每日汇总表
CREATE TABLE IF NOT EXISTS daily_summaries (
    log_date DATE PRIMARY KEY,
    total_minutes INTEGER DEFAULT 0,
    target_minutes INTEGER,
    peak_hour INTEGER,               -- 投入分钟数最高的小时段
    max_streak_minutes INTEGER DEFAULT 0,
    median_minutes INTEGER DEFAULT 0
);
```

---

## 6. 边界情况处理 (Edge Cases)
- **系统休眠**：监听休眠事件，自动暂停。
- **多显示器**：记住窗口坐标，启动时校验坐标是否在当前有效屏幕范围内，防止“越界”找不到图标。

--