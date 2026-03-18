# 红果短剧爬虫 - 技术架构文档

## 1. 项目概述

### 1.1 项目简介

红果短剧爬虫是一个基于 Appium 的 Android 自动化爬虫，用于抓取红果短剧 APP 内各大榜单的短剧数据，包括推荐榜、热播榜、漫剧榜、新剧榜、必看榜、收藏榜、热搜榜等。

### 1.2 核心功能

- **多榜单爬取**：支持 7 大榜单，每个榜单可配置子榜
- **数据持久化**：支持 CSV 文件导出和 MySQL 数据库存储
- **定时任务**：支持定时自动爬取
- **Docker 部署**：支持 Docker Compose 一键部署
- **模拟器兼容**：支持夜神、雷电、MuMu 等主流 Android 模拟器

---

## 2. 技术架构

### 2.1 架构图

```
┌─────────────────────────────────────────────────────────────────┐
│                        用户层                                    │
│  ┌─────────────┐  ┌──────────────┐  ┌───────────────────────┐  │
│  │  一键脚本    │  │  定时任务     │  │  Docker Compose       │  │
│  │  run_all.py │  │  scheduled   │  │  android + crawler    │  │
│  └─────────────┘  └──────────────┘  └───────────────────────┘  │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                        控制层 (scripts/)                         │
│  ┌─────────────┐  ┌──────────────┐  ┌───────────────────────┐  │
│  │  run_all    │  │  run_crawler │  │  scheduled_task       │  │
│  │  设备检测    │  │  爬虫入口     │  │  定时任务调度          │  │
│  └─────────────┘  └──────────────┘  └───────────────────────┘  │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                        驱动层 (src/driver.py)                    │
│  ┌─────────────────────────────────────────────────────────┐    │
│  │  Appium WebDriver 创建与配置                              │    │
│  │  - UiAutomator2 自动化框架                               │    │
│  │  - 设备连接管理                                           │    │
│  │  - 超时与恢复配置                                         │    │
│  └─────────────────────────────────────────────────────────┘    │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                        核心层 (src/crawler/)                     │
│  ┌─────────────┐  ┌──────────────┐  ┌───────────────────────┐  │
│  │ navigation  │  │   core       │  │  interaction          │  │
│  │ 页面导航     │  │  主流程控制   │  │  点击/滚动操作         │  │
│  └─────────────┘  └──────────────┘  └───────────────────────┘  │
│  ┌─────────────┐  ┌──────────────┐  ┌───────────────────────┐  │
│  │ export      │  │ page_detection│ │  __init__             │  │
│  │ 数据导出     │  │  页面检测     │  │                       │  │
│  └─────────────┘  └──────────────┘  └───────────────────────┘  │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                        解析层 (src/parser/)                      │
│  ┌─────────────┐  ┌──────────────┐  ┌───────────────────────┐  │
│  │ list_parser │  │ episode_parser│ │  helpers              │  │
│  │ 列表解析     │  │ 详情页解析    │  │  工具函数             │  │
│  └─────────────┘  └──────────────┘  └───────────────────────┘  │
│  ┌─────────────┐  ┌──────────────┐                             │
│  │ page_proxy  │  │ __init__     │                             │
│  │ 页面代理     │  │              │                             │
│  └─────────────┘  └──────────────┘                             │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                        数据层                                    │
│  ┌─────────────┐  ┌──────────────┐  ┌───────────────────────┐  │
│  │  src/db.py  │  │  CSV Export  │  │  config/settings.py   │  │
│  │  MySQL 操作  │  │  数据导出     │  │  配置文件             │  │
│  └─────────────┘  └──────────────┘  └───────────────────────┘  │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                        外部服务                                  │
│  ┌─────────────┐  ┌──────────────┐  ┌───────────────────────┐  │
│  │  Appium     │  │  Android     │  │  MySQL                │  │
│  │  Server     │  │  Emulator    │  │  Database             │  │
│  └─────────────┘  └──────────────┘  └───────────────────────┘  │
└─────────────────────────────────────────────────────────────────┘
```

### 2.2 目录结构

```
hongguo-crawler/
├── README.md                     # 项目说明文档
├── Dockerfile                    # Docker 镜像构建文件
├── docker-compose.yml            # Docker 编排配置
├── .dockerignore                 # Docker 构建忽略文件
├── .gitignore                    # Git 忽略文件
├── .env.example                  # 环境变量模板
├── requirements.txt              # Python 依赖
│
├── config/                       # 配置模块
│   ├── __init__.py
│   └── settings.py               # 核心配置（榜单、UI 选择器等）
│
├── src/                          # 源代码
│   ├── __init__.py
│   ├── driver.py                 # Appium WebDriver 管理
│   ├── db.py                     # MySQL 数据库操作
│   │
│   ├── crawler/                  # 爬虫核心
│   │   ├── __init__.py
│   │   ├── core.py               # 主流程控制
│   │   ├── navigation.py         # 页面导航
│   │   ├── interaction.py        # 交互操作（点击/滚动）
│   │   ├── export.py             # 数据导出
│   │   └── page_detection.py     # 页面检测
│   │
│   └── parser/                   # 数据解析
│       ├── __init__.py
│       ├── list_parser.py        # 列表页解析
│       ├── episode_parser.py     # 详情页解析
│       ├── helpers.py            # 解析工具
│       └── page_proxy.py         # 页面代理
│
├── scripts/                      # 脚本工具
│   ├── run_all.py                # 一键运行脚本
│   ├── run_crawler.py            # 爬虫入口
│   ├── scheduled_task.py         # 定时任务
│   ├── init_db.py                # 数据库初始化
│   ├── check_env.ps1             # 环境检查 (PowerShell)
│   ├── setup_emulator.ps1        # 模拟器设置
│   ├── install_apk.ps1           # APK 安装
│   └── ...
│
├── data/                         # 输出数据目录（已忽略）
├── logs/                         # 日志目录（已忽略）
│
└── docs/                         # 技术文档
    ├── README_定时任务.md
    └── technical-architecture.md # 本文档
```

---

## 3. 核心模块详解

### 3.1 配置模块 (config/settings.py)

配置模块负责从 `.env` 文件加载环境变量，并提供全局配置项：

```python
# 设备与 App 配置
DEVICE_ID = os.getenv("DEVICE_ID", "").strip()
APP_PACKAGE = os.getenv("APP_PACKAGE", "com.ss.android.ugc.aweme.lite")
APP_ACTIVITY = os.getenv("APP_ACTIVITY", "").strip()

# Appium 配置
APPIUM_SERVER_URL = os.getenv("APPIUM_SERVER_URL", "http://127.0.0.1:4723")

# 等待与爬取配置
IMPLICIT_WAIT = int(os.getenv("IMPLICIT_WAIT", "10"))
SCROLL_WAIT = float(os.getenv("SCROLL_WAIT", "2"))
TOP_N = int(os.getenv("TOP_N", "100"))

# MySQL 配置
MYSQL_HOST = os.getenv("MYSQL_HOST", "127.0.0.1")
MYSQL_PORT = int(os.getenv("MYSQL_PORT", "3306"))
MYSQL_USER = os.getenv("MYSQL_USER", "root")
MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD")
MYSQL_DATABASE = os.getenv("MYSQL_DATABASE", "crawler")
```

**榜单配置 (BOARD_CONFIGS)**：

```python
BOARD_CONFIGS = [
    {
        "board_name": "推荐榜",
        "entry_text": "推荐榜",
        "sub_tabs": [("总榜", "总榜"), ("女频", "女频"), ("男频", "男频")],
        "fetch_ep1": True,
        "heat_pattern": r"\d+\.?\d*万推荐",
    },
    # ... 其他榜单
]
```

### 3.2 驱动模块 (src/driver.py)

负责创建和管理 Appium WebDriver 实例：

```python
def create_driver(restart_uiautomator: bool = False):
    if restart_uiautomator and DEVICE_ID:
        restart_uiautomator2(DEVICE_ID)

    options = UiAutomator2Options()
    options.platform_name = "Android"
    options.automation_name = "UiAutomator2"

    if APP_PACKAGE and APP_ACTIVITY:
        options.app_package = APP_PACKAGE
        options.app_activity = APP_ACTIVITY
        options.no_reset = True

    if DEVICE_ID:
        options.udid = DEVICE_ID

    # 配置超时时间
    options.new_command_timeout = 300
    options.implicit_wait_timeout = IMPLICIT_WAIT
    options.set_capability("uiautomator2ServerLaunchTimeout", 60000)
    options.set_capability("appWaitDuration", 60000)

    driver = webdriver.Remote(APPIUM_SERVER_URL, options=options)
    return driver
```

### 3.3 爬虫核心模块 (src/crawler/)

#### 3.3.1 核心流程 (core.py)

```python
# 主爬虫类，协调各模块工作
class Crawler:
    def __init__(self, driver):
        self.driver = driver
        self.navigator = Navigator(driver)
        self.interactor = Interactor(driver)
        self.parser = ListParser()

    def run(self, board_config):
        # 1. 导航到榜单页面
        self.navigator.navigate_to_board(board_config)

        # 2. 遍历子榜
        for sub_category, tab_text, heat_pattern in board_config["sub_tabs"]:
            # 3. 点击子榜 Tab
            self.interactor.click_tab(tab_text)

            # 4. 滚动爬取列表
            items = self.crawl_list(heat_pattern)

            # 5. 如需详情页，进入解析
            if board_config.get("fetch_ep1"):
                for item in items:
                    ep_data = self.crawl_detail(item)
                    item.update(ep_data)

            # 6. 保存数据
            self.save_items(items, sub_category)
```

#### 3.3.2 导航模块 (navigation.py)

```python
class Navigator:
    """处理 APP 内页面导航"""

    def navigate_to_rank_page(self):
        """从首页导航到排行榜页面"""
        # 1. 点击底部「剧场」Tab
        # 2. 点击「排行榜」入口
        pass

    def switch_board(self, board_name):
        """切换到大榜（推荐/热播/漫剧等）"""
        pass

    def switch_sub_tab(self, tab_name):
        """切换到子榜 Tab（总榜/女频/男频等）"""
        pass
```

#### 3.3.3 交互模块 (interaction.py)

```python
class Interactor:
    """处理触摸交互操作"""

    def scroll_list(self):
        """滚动列表以加载更多数据"""
        size = self.driver.get_window_size()
        start_x = size['width'] * 0.5
        start_y = size['height'] * 0.8
        end_y = size['height'] * 0.3

        TouchAction(self.driver) \
            .press(x=start_x, y=start_y) \
            .move_to(x=start_x, y=end_y) \
            .release() \
            .perform()

    def click_element(self, locator):
        """点击元素（支持多种定位方式）"""
        pass
```

### 3.4 解析模块 (src/parser/)

#### 3.4.1 列表解析器 (list_parser.py)

```python
class ListParser:
    """解析榜单列表项数据"""

    def parse_item(self, element):
        """解析单个列表项"""
        return {
            "rank": self.extract_rank(element),
            "drama_title": self.extract_title(element),
            "heat": self.extract_heat(element),
        }

    def extract_rank(self, element):
        """提取排名"""
        # 优先使用 resource-id，其次 XPath
        pass

    def extract_title(self, element):
        """提取剧名"""
        pass

    def extract_heat(self, element):
        """提取热度值"""
        pass
```

#### 3.4.2 详情页解析器 (episode_parser.py)

```python
class EpisodeParser:
    """解析短剧详情页数据"""

    def parse_episode_1(self):
        """解析第一集的互动数据"""
        return {
            "ep1_collect_count": self.get_collect_count(),
            "ep1_comment_count": self.get_comment_count(),
            "ep1_like_count": self.get_like_count(),
            "ep1_share_count": self.get_share_count(),
        }

    def parse_synopsis(self):
        """解析剧情简介"""
        pass

    def parse_tags(self):
        """解析短剧标签"""
        pass
```

### 3.5 数据层 (src/db.py)

#### 3.5.1 数据库表结构

**drama 表（短剧主表）**：

```sql
CREATE TABLE IF NOT EXISTS drama (
  id                BIGINT       AUTO_INCREMENT PRIMARY KEY,
  batch_date        DATE         NOT NULL,
  board_name        VARCHAR(64)  NOT NULL,
  sub_category      VARCHAR(128) NOT NULL DEFAULT '推荐',
  rank_num          INT          NOT NULL,
  drama_title       VARCHAR(512) NOT NULL,
  metric_name       VARCHAR(64)  DEFAULT '推荐',
  metric_value_raw  VARCHAR(128),
  metric_value      BIGINT,
  synopsis          TEXT,
  ep1_collect_count BIGINT,
  ep1_comment_count BIGINT,
  ep1_like_count    BIGINT,
  ep1_share_count   BIGINT,
  tags              VARCHAR(512),
  created_at        DATETIME DEFAULT CURRENT_TIMESTAMP,
  updated_at        DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uk_drama (batch_date, board_name, sub_category, drama_title)
);
```

#### 3.5.2 数据写入

```python
def upsert_drama_rows(rows, sub_category, batch_date, board_name):
    """批量写入短剧数据（支持更新）"""
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            for row in rows:
                drama_row = _crawler_row_to_drama(row, sub_category, batch_date, board_name)
                cur.execute(UPSERT_DRAMA_SQL, drama_row)
        conn.commit()
        return len(rows)
    finally:
        conn.close()
```

---

## 4. 爬取流程

### 4.1 完整流程图

```
开始
  │
  ▼
┌─────────────────────────────────────┐
│ 1. 初始化                            │
│    - 加载配置 (.env)                 │
│    - 创建 Appium Driver              │
│    - 检查设备连接                    │
└─────────────────────────────────────┘
  │
  ▼
┌─────────────────────────────────────┐
│ 2. 导航到排行榜页面                   │
│    - 打开红果短剧 APP                 │
│    - 点击底部「剧场」Tab              │
│    - 点击「排行榜」入口               │
└─────────────────────────────────────┘
  │
  ▼
┌─────────────────────────────────────┐
│ 3. 遍历各大榜单                      │
│    for board in BOARD_CONFIGS:      │
│      - 切换到对应榜单                │
│      - 遍历子榜 Tabs                  │
└─────────────────────────────────────┘
  │
  ▼
┌─────────────────────────────────────┐
│ 4. 爬取列表数据                      │
│    - 滚动列表直到达到 TOP_N          │
│    - 解析每项数据（排名/剧名/热度）   │
│    - 需要详情页则进入                 │
└─────────────────────────────────────┘
  │
  ▼
┌─────────────────────────────────────┐
│ 5. 爬取详情页（如配置）               │
│    - 点击进入详情页                  │
│    - 解析简介/标签                   │
│    - 解析第一集互动数据               │
│    - 返回上一级                      │
└─────────────────────────────────────┘
  │
  ▼
┌─────────────────────────────────────┐
│ 6. 保存数据                          │
│    - 写入 MySQL drama 表             │
│    - 导出 CSV 文件                    │
│    - 记录日志                        │
└─────────────────────────────────────┘
  │
  ▼
┌─────────────────────────────────────┐
│ 7. 清理资源                          │
│    - 关闭 Driver                     │
│    - 输出统计信息                    │
└─────────────────────────────────────┘
  │
  ▼
结束
```

### 4.2 单次爬取时序图

```
run_crawler.py     Crawler     Navigator    Interactor   Parser      db.py
     │                │            │            │           │           │
     │──create_driver→│            │            │           │           │
     │                │            │            │           │           │
     │──run() ──────→│            │            │           │           │
     │                │            │            │           │           │
     │                │──navigate()→│           │           │           │
     │                │            │            │           │           │
     │                │            │──click_tab()→│          │           │
     │                │            │            │           │           │
     │                │←─scroll_list─│           │           │           │
     │                │            │            │           │           │
     │                │──parse_list()─────────────→│           │           │
     │                │            │            │           │           │
     │                │←─items─────────────────────│           │           │
     │                │            │            │           │           │
     │                │──crawl_detail()──────────────────────→│           │
     │                │            │            │           │           │
     │                │←─ep_data──────────────────────────────│           │
     │                │            │            │           │           │
     │                │──save_items()─────────────────────────────────→│
     │                │            │            │           │           │
     │                │←─OK───────────────────────────────────────────│
     │                │            │            │           │           │
     │←─result────────│            │            │           │           │
     │                │            │            │           │           │
```

---

## 5. 部署方式

### 5.1 本地运行

```bash
# 1. 环境检查
python scripts/check_env.ps1

# 2. 安装依赖
pip install -r requirements.txt

# 3. 配置环境变量
cp .env.example .env
# 编辑 .env 配置设备 ID、MySQL 等

# 4. 一键运行
python scripts/run_all.py

# 或手动运行（需先启动 Appium）
npx appium
python scripts/run_crawler.py
```

### 5.2 Docker 部署

```bash
# 1. 配置环境变量
cp .env.example .env

# 2. 启动 Android 容器
docker compose up -d android

# 3. 安装 APK（首次）
docker exec hongguo-android adb -e install -r /root/hongguo/红果短剧.apk

# 4. 运行爬虫
docker compose run --rm crawler
```

---

## 6. 关键技术点

### 6.1 Appium UiAutomator2

- 使用 UiAutomator2 作为自动化框架
- 支持原生 Android 元素定位
- 配置适当的超时时间应对慢启动

### 6.2 元素定位策略

优先级：`resource-id` > `class + text` > `XPath`

```python
# 优先使用 resource-id（最稳定）
LIST_CONTAINER_RESOURCE_ID = "com.ss.android.ugc.aweme.lite:id/recycler_view"

# XPath 作为兜底
ITEM_TITLE_XPATH = ".//*[contains(@resource-id,'title') or contains(@class,'Text')]"
```

### 6.3 数据去重与更新

使用 MySQL 的 `ON DUPLICATE KEY UPDATE` 实现幂等写入：

```sql
INSERT INTO drama (...) VALUES (...)
ON DUPLICATE KEY UPDATE
  rank_num = VALUES(rank_num),
  metric_value = VALUES(metric_value),
  ...
```

### 6.4 异步数据持久化

使用后台线程异步写入数据库，不阻塞爬虫主流程：

```python
def async_save_to_drama(rows, sub_category):
    rows_copy = list(rows)
    def _worker():
        upsert_drama_rows(rows_copy, sub_category)
    t = threading.Thread(target=_worker, daemon=True)
    t.start()
    return t
```

---

## 7. 常见问题

### 7.1 设备连接问题

- 确保模拟器完全启动
- 检查 `adb devices` 输出
- 尝试 `adb connect 127.0.0.1:端口`

### 7.2 Appium 连接失败

- 确认 Appium Server 已启动（端口 4723）
- 检查 UiAutomator2 驱动是否安装

### 7.3 元素定位失败

- 使用 Appium Inspector 重新抓取元素
- 检查 APP 版本是否更新导致界面变化
- 调整 `settings.py` 中的选择器配置

### 7.4 数据写入失败

- 检查 MySQL 连接配置
- 确认数据库表结构已创建（运行 `init_db.py`）
- 查看日志文件定位具体错误

---

## 8. 扩展与优化

### 8.1 添加新榜单

在 `config/settings.py` 的 `BOARD_CONFIGS` 中添加配置：

```python
{
    "board_name": "新榜单",
    "entry_text": "新榜单",
    "sub_tabs": [("总榜", "总榜")],
    "fetch_ep1": True,
    "heat_pattern": r"\d+\.?\d*万热度",
}
```

### 8.2 优化爬取速度

- 调整 `SCROLL_WAIT` 减少等待时间
- 使用异步写入减少阻塞
- 跳过已爬取的数据（`SKIP_IF_EXISTS` 配置）

### 8.3 增加数据字段

- 修改数据库表结构
- 更新 `_crawler_row_to_drama()` 函数
- 调整解析器提取新字段

---

## 9. 总结

本项目采用分层架构设计，各模块职责清晰：

- **配置层**：统一管理配置项
- **驱动层**：封装 Appium WebDriver
- **核心层**：实现爬虫主流程
- **解析层**：处理数据提取
- **数据层**：负责持久化

通过 Docker Compose 实现了一键部署，通过定时任务支持了自动化运行。整体设计易于维护和扩展。
