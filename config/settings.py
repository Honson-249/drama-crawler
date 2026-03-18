# 红果短剧爬虫配置：从 .env / 环境变量读取，未设置时使用默认值
import os
from pathlib import Path

from dotenv import load_dotenv

# 项目根目录
PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")

# 设备与 App
DEVICE_ID = os.getenv("DEVICE_ID", "").strip()
APP_PACKAGE = os.getenv("APP_PACKAGE", "com.ss.android.ugc.aweme.lite").strip()
# 留空则创建会话时不启动 APP，由爬虫里用 activate_app 拉起（避免 XAPK 安装后 Activity 解析失败）
APP_ACTIVITY = os.getenv("APP_ACTIVITY", "").strip()

# Appium
APPIUM_SERVER_URL = os.getenv("APPIUM_SERVER_URL", "http://127.0.0.1:4723").strip()

# 等待与爬取（调小可加快单条耗时，但可能导致元素未加载就操作）
IMPLICIT_WAIT = int(os.getenv("IMPLICIT_WAIT", "10"))  # Appium 找元素最长等待秒数
SCROLL_WAIT = float(os.getenv("SCROLL_WAIT", "2"))      # 滚动/点击后固定等待，详情页用 1.5 倍
TOP_N = int(os.getenv("TOP_N", "100"))

# 数据库跳过阈值：当天榜单数据 >= 此值时跳过爬取
SKIP_IF_EXISTS = int(os.getenv("SKIP_IF_EXISTS", "70"))

# 输出目录
DATA_DIR = PROJECT_ROOT / "data"
LOGS_DIR = PROJECT_ROOT / "logs"

# MySQL local
MYSQL_HOST = os.getenv("MYSQL_HOST", "175.178.18.199").strip()
MYSQL_PORT = int(os.getenv("MYSQL_PORT", "3306"))
MYSQL_USER = os.getenv("MYSQL_USER", "root").strip()
MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "root123456").strip()
MYSQL_DATABASE = os.getenv("MYSQL_DATABASE", "honson_test").strip()


# --- 以下为 UI 占位配置：需在真机/模拟器上用 Appium Inspector 或 page_source 确认后修改 ---
# 从剧场页进入排行榜的入口文字
ENTRY_RANK_PAGE_TEXT = "排行榜"

# 进入剧场页前需要先点击的底部 Tab 名称（如果 APP 启动后不在剧场页）
ENTRY_THEATER_TAB_TEXT = "剧场"

# 榜单配置列表：按顺序爬取
# 每项格式：
#   board_name  : 写入数据库的榜单名称
#   entry_text  : 排行榜页面上的入口文字（精确匹配）
#   sub_tabs    : 子榜列表，支持两种格式：
#                 1. 简单格式：[(sub_category名，Tab 文字), ...]
#                 2. 详细格式：[(sub_category名，Tab 文字，heat_pattern), ...]
#   fetch_ep1   : 是否进详情页抓 ep1 四项指标
#   heat_pattern: 默认热度模式（当 sub_tabs 使用简单格式时生效）
BOARD_CONFIGS = [
    {
        "board_name": "推荐榜",
        "entry_text": "推荐榜",
        "sub_tabs": [("总榜", "总榜"), ("女频", "女频"), ("男频", "男频")],
        "fetch_ep1": True,
        "heat_pattern": r"\d+\.?\d*万推荐",
    },
    {
        "board_name": "热播榜",
        "entry_text": "热播榜",
        "sub_tabs": [("总榜", "总榜"), ("女频", "女频"), ("男频", "男频")],
        "fetch_ep1": True,
        "heat_pattern": r"\d+\.?\d*万热度",
    },
    {
        "board_name": "漫剧榜",
        "entry_text": "漫剧榜",
        # 漫剧榜子榜使用详细格式，每个子榜单独配置 heat_pattern
        # 推荐子榜用「万推荐」，热播/新曲子榜用「万热度」
        "sub_tabs": [
            ("推荐", "推荐", r"\d+\.?\d*万推荐"),
            ("热播", "热播", r"\d+\.?\d*万热度"),
            ("新剧", "新剧", r"\d+\.?\d*万热度"),
        ],
        "fetch_ep1": True,
        "heat_pattern": r"\d+\.?\d*万推荐",  # 默认值（当 sub_tabs 未指定时使用）
    },
    {
        "board_name": "新剧榜",
        "entry_text": "新剧榜",
        "sub_tabs": [("总榜", "总榜"), ("女频", "女频"), ("男频", "男频")],
        "fetch_ep1": True,
        "heat_pattern": r"\d+\.?\d*万热度",
    },
    {
        "board_name": "必看榜",
        "entry_text": "必看榜",
        "sub_tabs": [],   # 无子榜，直接爬
        "fetch_ep1": True,
        "heat_pattern": r"\d+\.?\d*万最高热度",
    },
    {
        "board_name": "收藏榜",
        "entry_text": "收藏榜",
        "sub_tabs": [],
        "fetch_ep1": True,
        "heat_pattern": r"\d+\.?\d*万收藏",
    },
    {
        "board_name": "热搜榜",
        "entry_text": "热搜榜",
        "sub_tabs": [],
        "fetch_ep1": True,
        "heat_pattern": r"\d+\.?\d*万热搜",
    },
]

# 列表容器：RecyclerView 或 ListView 的 class / resource-id
# 优先使用 resource-id（更稳定），其次才是 class
LIST_CONTAINER_CLASS = "androidx.recyclerview.widget.RecyclerView"
LIST_CONTAINER_RESOURCE_ID = ""  # 例如："com.ss.android.ugc.aweme.lite:id/recycler_view"

# 单条列表项：优先使用 resource-id，其次才是 class
LIST_ITEM_CLASS = "android.widget.FrameLayout"
LIST_ITEM_RESOURCE_ID = ""  # 例如："com.ss.android.ugc.aweme.lite:id/list_item"

# 单条内标题、排名、热度等（优先使用 resource-id）
ITEM_TITLE_RESOURCE_ID = ""  # 例如："com.ss.android.ugc.aweme.lite:id/title"
ITEM_RANK_RESOURCE_ID = ""   # 例如："com.ss.android.ugc.aweme.lite:id/rank"
ITEM_HEAT_RESOURCE_ID = ""   # 例如："com.ss.android.ugc.aweme.lite:id/heat"

# XPath 作为兜底（当 resource-id 不可用时）
ITEM_TITLE_XPATH = ".//*[contains(@resource-id,'title') or contains(@class,'Text')]"
ITEM_RANK_XPATH = ".//*[contains(@resource-id,'rank') or contains(@resource-id,'index')]"
ITEM_HEAT_XPATH = ".//*[contains(@resource-id,'heat') or contains(@resource-id,'play')]"
