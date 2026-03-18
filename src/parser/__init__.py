"""parser 模块：红果短剧 App 页面解析器"""

from .helpers import (
    HEAT_PATTERN,
    _HEAT_BROAD_PATTERN,
    is_hot_comment_synopsis,
)
from .page_proxy import find_list_item_elements
from .list_parser import parse_list_items_from_elements
from .episode_parser import (
    click_pause_on_playback_page,
    extract_ep1_metrics_from_detail_page,
    click_episode_list_then_synopsis,
    extract_plot_synopsis_from_detail_page,
    is_video_paused,
)

__all__ = [
    # 常量
    "HEAT_PATTERN",
    "_HEAT_BROAD_PATTERN",
    # 列表页解析
    "find_list_item_elements",
    "parse_list_items_from_elements",
    # 详情页解析
    "click_pause_on_playback_page",
    "extract_ep1_metrics_from_detail_page",
    "click_episode_list_then_synopsis",
    "extract_plot_synopsis_from_detail_page",
    "is_video_paused",
    # 工具函数
    "is_hot_comment_synopsis",
]
