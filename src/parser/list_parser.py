"""列表项解析：从榜单列表项中解析排名、剧名、简介、热度"""
import logging
import re
from typing import Any, Dict, List, Optional, Tuple

from appium.webdriver.common.appiumby import AppiumBy
from selenium.webdriver.remote.webelement import WebElement

from config.settings import (
    ITEM_HEAT_XPATH,
    ITEM_RANK_XPATH,
    ITEM_TITLE_XPATH,
    LIST_ITEM_CLASS,
)

from .helpers import (
    HEAT_PATTERN,
    _HEAT_BROAD_PATTERN,
    _STAT_PATTERN,
    SKIP_TITLES,
    TITLE_MAX_LEN,
    _extract_heat_from_texts,
    _text_or_empty,
    is_hot_comment_synopsis,
    _is_comment_text,
)
from .page_proxy import _RowProxy

logger = logging.getLogger(__name__)


def _extract_rank_and_title_from_texts(texts: List[str], heat_pattern: Optional[re.Pattern] = None) -> Tuple[str, str]:
    """
    基于「热度锚点」规则解析排名和标题：
    1. 找到当前榜单绑定的热度标识（如「万推荐」「万热度」等）
    2. 该标识前面的两个非噪声文本 = 排名 + 标题

    噪声文本包括：热度值、统计值（万次点赞等）、Tab 文案、评论文本

    Returns:
        (rank, title) 元组，若未找到则返回 ("", "")
    """
    pattern = heat_pattern if heat_pattern is not None else HEAT_PATTERN

    # 1. 找到本行热度位置（优先找当前榜单绑定的模式）
    heat_idx = -1
    for i, t in enumerate(texts):
        if pattern.search(t):
            heat_idx = i
            break

    if heat_idx < 0:
        # 兜底：找任意热度模式
        for i, t in enumerate(texts):
            if _HEAT_BROAD_PATTERN.search(t):
                heat_idx = i
                break

    if heat_idx < 0:
        return "", ""

    # 2. 从热度位置向前找两个非噪声文本
    result = []
    for i in range(heat_idx - 1, -1, -1):
        t = texts[i].strip()
        if not t:
            continue
        # 跳过噪声
        if _HEAT_BROAD_PATTERN.search(t):
            continue
        if _STAT_PATTERN.search(t):
            continue
        if t in SKIP_TITLES:
            continue
        if _is_comment_text(t):
            continue
        # 有效文本，加入结果
        result.insert(0, t)
        if len(result) == 2:
            break

    if len(result) < 2:
        return "", ""

    # result[0] = 排名（纯数字 1-99），result[1] = 标题
    rank_str = result[0]
    if rank_str.isdigit() and 1 <= int(rank_str) <= 99:
        return rank_str, result[1][:512]

    return "", ""


def _get_all_text_from_item(item) -> List[str]:
    """
    收集列表项内的文本。
    若 item 是 _RowProxy（以热度为锚点的虚拟行），直接返回已聚合好的文本列表；
    若是真实 WebElement，则按 Y 坐标排序收集其所有 TextView 文本。
    """
    # _RowProxy 直接返回预聚合的文本
    if hasattr(item, "get_texts"):
        return item.get_texts()

    entries = []
    try:
        for el in item.find_elements(AppiumBy.CLASS_NAME, "android.widget.TextView"):
            t = _text_or_empty(el)
            if not t:
                continue
            try:
                loc = el.location
                size = el.size
                y = loc.get("y", float("inf"))
                x = loc.get("x", 0)
                entries.append((y, x, t))
            except Exception:
                entries.append((float("inf"), 0, t))
        entries.sort(key=lambda e: (e[0], e[1]))
        texts = [e[2] for e in entries]
    except Exception:
        texts = []
    if not texts:
        t = _text_or_empty(item)
        if t:
            texts = [t]
    return texts


def _find_element_by_resource_id(item: WebElement, resource_id: str) -> Optional[WebElement]:
    """通过 resource-id 查找子元素，优先于 XPath。"""
    if not resource_id:
        return None
    try:
        elements = item.find_elements(AppiumBy.ID, resource_id)
        return elements[0] if elements else None
    except Exception:
        return None


def _pick_title_from_item(item) -> str:
    """
    从列表项内挑出标题。
    若 item 是 _RowProxy，直接从行内文本列表中按规则选；
    否则走原来的 resource-id / XPath / 坐标计算路径。
    """
    # _RowProxy：直接从已聚合的文本里找标题
    if hasattr(item, "get_texts"):
        texts = item.get_texts()
        # texts 已按 (Y, X) 坐标从上到下、从左到右排序。
        # 列表项布局：[排名数字] [剧名] [标签 badge…] [热度]
        # 剧名在排名右侧，标签在剧名右侧（同行）或下方，热度在最右/最下。
        # 策略：按原始顺序取第一个符合条件的候选，不再按 len 重排，
        # 避免右侧短标签 badge（如「都市脑洞」）排到剧名前面。
        for t in texts:
            if not t or t in SKIP_TITLES or _HEAT_BROAD_PATTERN.search(t):
                continue
            if _STAT_PATTERN.search(t):
                continue
            if t.isdigit() and len(t) <= 2:
                continue
            if len(t) < 3 or len(t) > TITLE_MAX_LEN:
                continue
            if _is_comment_text(t):
                continue
            return t.strip()[:512]
        return ""

    from config.settings import ITEM_TITLE_RESOURCE_ID

    # 1) 优先尝试 resource-id 定位标题
    if ITEM_TITLE_RESOURCE_ID:
        try:
            title_el = _find_element_by_resource_id(item, ITEM_TITLE_RESOURCE_ID)
            if title_el:
                t = _text_or_empty(title_el)
                if t and t not in SKIP_TITLES and not _HEAT_BROAD_PATTERN.search(t):
                    return t[:512]
        except Exception:
            pass

    candidates = []
    try:
        item_loc = item.location
        item_size = item.size
        item_top = item_loc.get("y", 0)
        item_height = item_size.get("height", 0)

        # 先取本条内热度控件的 Y（中心），标题应与热度在同一行
        heat_center_y = None
        for el in item.find_elements(AppiumBy.CLASS_NAME, "android.widget.TextView"):
            t = _text_or_empty(el)
            if not t or not HEAT_PATTERN.search(t):
                continue
            try:
                loc = el.location
                h = el.size.get("height", 0)
                heat_center_y = loc.get("y", 0) + h / 2
                break
            except Exception:
                pass
        # 与热度「同一行」的 Y 容差：标题在热度左侧/上方附近
        if heat_center_y is not None:
            same_row_dy = max(120, item_height * 0.35)
            title_y_min = heat_center_y - same_row_dy
            title_y_max = heat_center_y + same_row_dy
        else:
            title_y_min = item_top
            title_y_max = item_top + item_height * 0.5

        for el in item.find_elements(AppiumBy.XPATH, ITEM_TITLE_XPATH):
            t = _text_or_empty(el)
            if not t or t in SKIP_TITLES or _HEAT_BROAD_PATTERN.search(t):
                continue
            if t.isdigit() and len(t) <= 2:
                continue
            if len(t) > TITLE_MAX_LEN:
                continue
            if len(t) < 3:
                continue
            try:
                y = el.location.get("y", float("inf"))
                if y < title_y_min or y > title_y_max:
                    continue
                candidates.append((y, t.strip()))
            except Exception:
                candidates.append((float("inf"), t.strip()))
        if not candidates:
            return ""
        # 优先取「热度正上方最近」的标题（Y 小于热度中心且最接近），避免取到下一行
        if heat_center_y is not None:
            above = [(y, t) for y, t in candidates if y < heat_center_y]
            if above:
                above.sort(key=lambda p: -(p[0]))  # 按 Y 降序，取最靠近热度的那条（Y 最大）
                for y, t in above:
                    if (":" in t or "，" in t) and len(t) <= TITLE_MAX_LEN:
                        return t[:512]
                return above[0][1][:512]
        candidates.sort(key=lambda p: p[0])
        for y, t in candidates:
            if (":" in t or "，" in t) and len(t) <= TITLE_MAX_LEN:
                return t[:512]
        return candidates[0][1][:512]
    except Exception:
        return ""


def _split_content_fields(texts: List[str]) -> tuple:
    """
    按红字标记拆分为：漫剧名、简介。
    规则：去掉排名、热度、Tab 文案后，按长度 最短段排除、最长=简介、中间=漫剧名；
    简介取「第一条」长段落（>50 字，且 texts 已按 Y 排序，优先当前条）；
    漫剧名禁止用超长段落（>TITLE_MAX_LEN），避免简介当标题。
    """
    content = [t for t in texts if t not in SKIP_TITLES
               and not _HEAT_BROAD_PATTERN.search(t) and not _STAT_PATTERN.search(t)
               and not (t.isdigit() and len(t) <= 2) and not _is_comment_text(t)]
    if not content:
        return "", ""
    if len(content) == 1:
        # 仅一段时：过长则只当简介，不当标题，留给 title_from_xpath 补
        one = content[0]
        if len(one) > TITLE_MAX_LEN:
            return "", (one if not is_hot_comment_synopsis(one) else "")[:2048]
        return one[:512], ""
    by_len = sorted(content, key=len)
    # 作者：最短且长度一般不超过 20 字（如「脑洞作者」），且不是纯数字
    author = by_len[0] if len(by_len[0]) <= 20 and not by_len[0].isdigit() else ""
    # 简介：按原始顺序（已按 Y 排序）取第一条长段落，减少取下一条的简介
    synopsis = ""
    for t in content:
        if len(t) > 50:
            synopsis = t if not is_hot_comment_synopsis(t) else ""
            break
    if not synopsis and by_len and len(by_len[-1]) > 50:
        cand = by_len[-1]
        synopsis = cand if not is_hot_comment_synopsis(cand) else ""
    # 漫剧名：只用长度<=TITLE_MAX_LEN 的段，按原始 Y 顺序取第一个合法候选
    rest = [t for t in by_len if t != author and t != synopsis]
    drama_title = ""
    for t in rest:
        if len(t) > TITLE_MAX_LEN or len(t) < 2:
            continue
        if _is_comment_text(t):
            continue
        drama_title = t
        break
    if drama_title == synopsis:
        drama_title = ""
    return (drama_title or (by_len[0] if by_len and len(by_len[0]) <= TITLE_MAX_LEN else ""))[:512], (synopsis or "")[:2048]


def parse_list_items_from_elements(
    elements: List[WebElement],
    category: str,
    return_raw_debug: bool = False,
    heat_pattern: Optional[re.Pattern] = None,
):
    """
    从列表项解析出红字标记字段：排名、漫剧名、简介、热度。

    基于「热度锚点」规则：
    1. 找到当前榜单绑定的热度标识（如「万推荐」「万热度」等）
    2. 该标识前面的两个非噪声文本 = 排名 + 标题

    返回 [(element, row), ...]；若 return_raw_debug=True 则返回 (pairs, raw_debug_list)。
    """
    pairs = []
    raw_debug = [] if return_raw_debug else None
    for idx, item in enumerate(elements, start=1):
        try:
            texts = _get_all_text_from_item(item)
            item_y = item.location.get("y", None)
            item_h = item.size.get("height", None)

            if return_raw_debug:
                # 同时抓一次隐藏元素（displayed=false），验证 App 是否在列表页隐藏了真实简介
                hidden_texts = []
                try:
                    hidden_els = item._heat_el.parent.find_elements(
                        AppiumBy.XPATH,
                        "//android.widget.TextView[@displayed='false']"
                    ) if hasattr(item, "_heat_el") else []
                    for hel in hidden_els:
                        ht = (hel.text or "").strip()
                        if ht and len(ht) > 10:
                            hidden_texts.append(ht)
                except Exception:
                    pass
                raw_debug.append({
                    "index": idx,
                    "raw_texts": texts,
                    "hidden_texts": hidden_texts,
                    "item_y": item_y,
                    "item_height": item_h,
                })

            if not texts:
                continue

            heat = _extract_heat_from_texts(texts, heat_pattern)
            if not heat:
                continue

            # 使用新规则：基于热度锚点解析排名和标题
            rank, title_from_anchor = _extract_rank_and_title_from_texts(texts, heat_pattern)

            # 如果锚点规则未找到排名，使用元素索引作为兜底
            if not rank:
                if hasattr(item, "get_texts"):
                    for t in texts:
                        if t.isdigit() and 1 <= int(t) <= 99:
                            rank = t
                            break
                if not rank:
                    rank = str(idx)

            # 优先使用锚点规则解析的标题
            if title_from_anchor:
                drama_title = title_from_anchor
                synopsis = ""
            else:
                # 兜底：使用旧规则解析
                drama_title, synopsis = _split_content_fields(texts)
                if not drama_title and not synopsis:
                    continue
                # 解析出的标题是评论文本，跳过
                if drama_title and _is_comment_text(drama_title):
                    logger.debug("跳过评论噪声行：%s", drama_title[:40])
                    continue
                # 使用 XPath 兜底找标题
                title_from_xpath = _pick_title_from_item(item)
                if title_from_xpath:
                    drama_title = title_from_xpath

            row = {
                "rank": rank,
                "title": drama_title,
                "drama_title": drama_title,
                "synopsis": synopsis,
                "category": category,
                "heat": heat,
            }
            pairs.append((item, row))
            if return_raw_debug and raw_debug:
                raw_debug[-1]["parsed_rank"] = rank
                raw_debug[-1]["parsed_title"] = drama_title
                raw_debug[-1]["parsed_heat"] = heat
                raw_debug[-1]["parsed_synopsis"] = (synopsis or "")[:200]
        except Exception as e:
            logger.debug("解析单条失败：%s", e)
    if return_raw_debug:
        return pairs, raw_debug
    return pairs


# 以下为未使用的函数，保留但不再导出
def get_raw_from_elements(
    elements: List[WebElement],
    heat_pattern: Optional[re.Pattern] = None,
) -> List[Tuple[List[str], str, str]]:
    """
    从列表项元素中仅抽取原始数据（texts, rank, title_from_xpath），不解析标题/简介。
    必须在滚动前调用（否则元素会失效）。返回顺序与 elements 一致。
    """
    raw_list: List[Tuple[List[str], str, str]] = []
    for idx, item in enumerate(elements, start=1):
        try:
            texts = _get_all_text_from_item(item)
            if not texts:
                continue
            heat = _extract_heat_from_texts(texts, heat_pattern)
            if not heat:
                continue
            rank = str(idx)
            try:
                rank_el = item.find_elements(AppiumBy.XPATH, ITEM_RANK_XPATH)
                if rank_el:
                    r = _text_or_empty(rank_el[0])
                    if r.isdigit():
                        ri = int(r)
                        if 1 <= ri <= 99:
                            rank = r
            except Exception:
                pass
            title_from_xpath = _pick_title_from_item(item)
            raw_list.append((texts, rank, title_from_xpath))
        except Exception as e:
            logger.debug("抽取单条原始数据失败：%s", e)
    return raw_list


def parse_raw_batch_to_rows(
    raw_batch: List[Tuple[List[str], str, str]],
    category: str,
    heat_pattern: Optional[re.Pattern] = None,
) -> List[Dict[str, Any]]:
    """
    将 get_raw_from_elements 的原始数据解析为 row 列表（纯 CPU，无 driver 调用，可放后台线程）。
    """
    rows: List[Dict[str, Any]] = []
    for texts, rank, title_from_xpath in raw_batch:
        try:
            drama_title, synopsis = _split_content_fields(texts)
            if not drama_title and not synopsis:
                continue
            if drama_title and _is_comment_text(drama_title):
                continue
            if title_from_xpath:
                drama_title = title_from_xpath
            heat = _extract_heat_from_texts(texts, heat_pattern)
            rows.append({
                "rank": rank,
                "title": drama_title,
                "drama_title": drama_title,
                "synopsis": synopsis,
                "category": category,
                "heat": heat,
            })
        except Exception as e:
            logger.debug("解析原始条失败：%s", e)
    return rows
