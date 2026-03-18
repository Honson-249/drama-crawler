"""辅助工具和常量：正则模式、文本判断、数值解析等"""
import re
from typing import List, Optional

# 榜单条目标识：含「万推荐」视为有效列表项（用于行锚点识别）
# 实际使用时可通过 find_list_item_elements 的 heat_pattern 参数覆盖
HEAT_PATTERN = re.compile(r"\d+\.?\d*万推荐")

# 宽泛热度模式：用于 synopsis/title 过滤时排除热度文本（包含所有榜单的热度标识）
_HEAT_BROAD_PATTERN = re.compile(r"\d+\.?\d*万(推荐|热度|热搜|收藏|最高热度)")

# 统计数字文本（万次点赞/万次播放等），不是剧名
# 注意：不能包含「热度」「推荐」，那些是 HEAT_PATTERN 的锚点
_STAT_PATTERN = re.compile(r"\d+\.?\d*万(次点赞|次播放|次分享|次评论|次收藏)")

# Tab 文案、顶部导航栏文案不能当作作者/剧名/简介
SKIP_TITLES = {
    "系统应用", "设置", "应用", "",
    # 子榜 Tab
    "推荐", "热播", "新剧", "总榜", "女频", "男频",
    "打脸虐渣", "甜宠", "古风", "现代", "爽文",
    # 主榜 Tab
    "推荐榜", "热播榜", "新剧榜", "漫剧榜", "演员榜", "必看榜",
    "收藏榜", "热搜榜", "预约榜",
    # App 顶部固定文字
    "红果漫剧榜", "红果推荐榜", "红果热播榜", "红果新剧榜",
    "排行榜",
}

# 漫剧名长度上限
TITLE_MAX_LEN = 30

# 热评/回复文本的前缀特征
_COMMENT_PREFIX_RE = re.compile(r'^(回评|热评|评论|评|回复)[\s::：|｜]')
# 含「[表情]」代码的文本
_EMOJI_CODE_RE = re.compile(r'\[[^\[\]]{1,8}\]')
# Unicode emoji
_UNICODE_EMOJI_RE = re.compile(
    r'[\U0001F300-\U0001F9FF'
    r'\U00002600-\U000027BF'
    r'\U0001F600-\U0001F64F'
    r'\U0001F680-\U0001F6FF'
    r'\U00002702-\U000027B0]',
    re.UNICODE
)


def _is_comment_text(s: str) -> bool:
    """判断文本是否为热评/用户评论，不应作为剧名或简介。"""
    if not s:
        return False
    # 明确的评论前缀
    if _COMMENT_PREFIX_RE.match(s):
        return True
    # 含表情代码
    if _EMOJI_CODE_RE.search(s):
        return True
    # 含 Unicode emoji 且文本够长
    if _UNICODE_EMOJI_RE.search(s) and len(s) > 10:
        return True
    return False


def is_hot_comment_synopsis(s: str) -> bool:
    """
    判断 synopsis 是否实际为热评/回复文本而非真正的剧情简介：
    - 以 "" 开头并以 "" 结尾（App 展示热评的格式）
    - 以「回评：/热评：/评论：」开头
    - 含多个 [表情] 代码（评论区常见格式）
    """
    if not s or not isinstance(s, str):
        return False
    t = s.strip()
    if len(t) >= 2 and t.startswith('"') and t.endswith('"'):
        return True
    return _is_comment_text(t)


def _text_or_empty(el) -> str:
    """安全获取元素文本，异常时返回空字符串"""
    try:
        return (el.text or "").strip()
    except Exception:
        return ""


def _extract_heat_from_texts(texts: List[str], heat_pattern: Optional[re.Pattern] = None) -> str:
    """
    从行文本列表中提取热度值。
    若传入 heat_pattern，则优先匹配该模式（当前榜单绑定的热度标识）；
    否则使用默认的 HEAT_PATTERN（万推荐）。
    """
    pattern = heat_pattern if heat_pattern is not None else HEAT_PATTERN
    # 优先找当前榜单绑定的热度模式
    for t in texts:
        m = pattern.search(t)
        if m:
            return m.group(0)
    # 兜底：找任意热度模式
    for t in texts:
        m = _HEAT_BROAD_PATTERN.search(t)
        if m:
            return m.group(0)
    return ""


def _parse_count_value(raw: str) -> Optional[int]:
    """首集播放页数字清洗：'3 万' -> 30000，'1.2 万' -> 12000，'107' -> 107。"""
    if not raw or not isinstance(raw, str):
        return None
    s = raw.strip()
    m = re.search(r"([\d.]+)\s*([万亿])?", s)
    if not m:
        try:
            return int(float(s))
        except (ValueError, TypeError):
            return None
    num = float(m.group(1))
    unit = (m.group(2) or "").strip()
    if unit == "万":
        return int(num * 10000)
    if unit == "亿":
        return int(num * 100000000)
    return int(num)


# 播放页长按菜单文本
_MENU_TEXTS = frozenset({"弹幕", "离线缓存", "清屏播放"})
