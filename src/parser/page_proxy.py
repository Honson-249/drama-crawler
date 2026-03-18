"""页面代理和列表查找：_RowProxy 虚拟行类、find_list_item_elements"""
import logging
from typing import List, Optional, Tuple
import re

from appium.webdriver.common.appiumby import AppiumBy
from selenium.webdriver.remote.webelement import WebElement

from .helpers import HEAT_PATTERN, _text_or_empty

logger = logging.getLogger(__name__)


class _RowProxy:
    """
    以「热度 TextView」为锚点，把同行文本虚拟成一个「列表项」。
    暴露 find_elements / location / size 接口供 _get_all_text_from_item 等复用。

    注意：WebElement 引用在页面导航后会失效（StaleElementReferenceException）。
    因此在 __init__ 时立即把点击坐标和 driver 引用缓存下来，click() 只用坐标操作。
    """
    def __init__(self, heat_el: WebElement, all_texts_with_pos: List[Tuple[float, float, str]],
                 row_y: float, row_h: float):
        self._heat_el = heat_el
        self._texts = [t for _, _, t in all_texts_with_pos]
        self._loc = {"x": 0, "y": int(row_y)}
        self._size = {"width": 1080, "height": int(row_h)}

        # 在元素仍存活时，立即缓存点击坐标和 driver，避免后续导航后引用失效
        try:
            hloc = heat_el.location
            hsize = heat_el.size
            self._click_y = int(hloc.get("y", row_y) + hsize.get("height", 0) / 2)
            self._click_x = max(10, hloc.get("x", 200) // 2)  # 热度在右侧，点左半区
            self._driver = heat_el.parent
        except Exception:
            self._click_y = int(row_y)
            self._click_x = 100
            self._driver = None

    @property
    def location(self):
        return self._loc

    @property
    def size(self):
        return self._size

    def find_elements(self, by, value):
        return []

    def click(self):
        """点击行内封面/标题区域（热度左侧），进入详情页。使用缓存坐标，不访问可能已失效的元素。"""
        if self._driver is not None:
            self._driver.execute_script(
                "mobile: clickGesture", {"x": self._click_x, "y": self._click_y}
            )
        else:
            self._heat_el.click()

    @property
    def text(self):
        return " ".join(self._texts)

    def get_texts(self):
        return self._texts


def find_list_item_elements(driver, heat_pattern: Optional[re.Pattern] = None) -> List["_RowProxy"]:
    """
    以「热度 TextView」为锚点，把当前屏幕上所有可见行聚合成虚拟行对象。
    彻底绕开 RecyclerView 整屏容器复用问题：不再依赖容器子节点，直接用 TextView 的 Y 坐标分行。

    Args:
        driver: Appium driver 实例
        heat_pattern: 热度标识正则模式，用于识别行锚点。若为 None 则使用默认的 HEAT_PATTERN（万推荐）。
                     不同榜单使用不同的热度标识：推荐榜/漫剧榜/收藏榜=「万推荐」，热播榜/新剧榜=「万热度」，
                     必看榜=「万最高热度」，热搜榜=「万热搜」。
    """
    pattern = heat_pattern if heat_pattern is not None else HEAT_PATTERN
    try:
        wh = driver.get_window_size()
        screen_h = int(wh.get("height") or 2400)
        screen_w = int(wh.get("width") or 1080)
    except Exception:
        screen_h, screen_w = 2400, 1080

    try:
        all_tvs = driver.find_elements(AppiumBy.CLASS_NAME, "android.widget.TextView")
    except Exception:
        return []

    # 收集所有 TextView 的 (y, x, text)
    tv_infos: List[Tuple[float, float, str]] = []
    for el in all_tvs:
        try:
            t = (el.text or "").strip()
            if not t:
                continue
            loc = el.location
            size = el.size
            y = loc.get("y", 0) + size.get("height", 0) / 2  # 中心 Y
            x = loc.get("x", 0)
            tv_infos.append((y, x, t))
        except Exception:
            continue

    # 找出所有「热度」TextView 的中心 Y，每个代表一行
    # 排除顶部固定导航/Tab 区域（约屏高 20% 以内），避免滚动后把 Tab 栏误当行
    nav_height = screen_h * 0.20
    # 粗估单行高度：用于判断两个热度文本是否属于同一条目
    rough_row_h = screen_h * 0.15

    # 收集所有候选热度锚点 (y, text)，排除导航区
    raw_heat_candidates: List[Tuple[float, str]] = []
    for y, x, t in tv_infos:
        if not pattern.search(t):
            continue
        if y < nav_height or y > screen_h:
            continue
        raw_heat_candidates.append((y, t))
    raw_heat_candidates.sort(key=lambda p: p[0])

    # 合并 Y 坐标相近（< rough_row_h）的热度值为同一条目，每组只保留一个锚点：
    # 优先保留「万推荐」类型（榜单主热度），其次取 Y 最小的。
    heat_rows: List[float] = []
    heat_row_texts: List[str] = []
    for y, t in raw_heat_candidates:
        # 检查是否与已有锚点距离过近（属于同一条目）
        merged = False
        for i, prev_y in enumerate(heat_rows):
            if abs(y - prev_y) < rough_row_h:
                # 同一条目：若当前文本是「万推荐」且已有的不是，则替换（优先推荐热度）
                if "万推荐" in t and "万推荐" not in heat_row_texts[i]:
                    heat_rows[i] = y
                    heat_row_texts[i] = t
                merged = True
                break
        if not merged:
            heat_rows.append(y)
            heat_row_texts.append(t)

    if not heat_rows:
        return []

    heat_rows.sort()

    # 估算单行高度（用于 _RowProxy 的 size 属性）
    if len(heat_rows) >= 2:
        gaps = [heat_rows[i + 1] - heat_rows[i] for i in range(len(heat_rows) - 1)]
        gaps.sort()
        row_h = max(gaps[len(gaps) // 2], 80)
    else:
        row_h = max(screen_h * 0.2, 80)

    # 用相邻两行热度的「中点」作为行分界，避免上一行的简介/热评被收入下一行
    # 每行的范围：[上一行热度与本行热度的中点，本行热度与下一行热度的中点]
    n = len(heat_rows)
    row_boundaries: List[Tuple[float, float]] = []
    for i, hy in enumerate(heat_rows):
        if i == 0:
            lo = nav_height
        else:
            lo = (heat_rows[i - 1] + hy) / 2.0
        if i == n - 1:
            hi = float(screen_h)
        else:
            hi = (hy + heat_rows[i + 1]) / 2.0
        row_boundaries.append((lo, hi))

    # 为每行热度构造虚拟 RowProxy
    proxies = []
    for idx_r, heat_y in enumerate(heat_rows):
        y_min, y_max = row_boundaries[idx_r]
        row_texts = [(y, x, t) for y, x, t in tv_infos if y_min <= y < y_max]
        row_texts.sort(key=lambda p: (p[0], p[1]))

        # 找热度 TextView 元素（用于 click）
        heat_el = None
        for el in all_tvs:
            try:
                t = (el.text or "").strip()
                if not pattern.search(t):
                    continue
                loc = el.location
                size = el.size
                cy = loc.get("y", 0) + size.get("height", 0) / 2
                if abs(cy - heat_y) < 5:
                    heat_el = el
                    break
            except Exception:
                continue

        if heat_el is None:
            continue

        row_top = min(y for y, x, t in row_texts) if row_texts else heat_y - row_h * 0.5
        proxy = _RowProxy(heat_el, row_texts, row_top, row_h)
        proxies.append((heat_y, proxy))
        logger.info("找到行 heat_y=%.0f texts=%s", heat_y, [t for _, _, t in row_texts])

    proxies.sort(key=lambda p: p[0])
    return [p for _, p in proxies]
