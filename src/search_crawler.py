# 搜索短剧爬虫：搜索指定短剧 → 逐集抓取四项指标 → 写入 search_drama / search_drama_ep 表
import logging
import re
import time
from datetime import date
from typing import Any, Dict, List, Optional

from appium.webdriver.common.appiumby import AppiumBy
from selenium.common.exceptions import InvalidSessionIdException

from config.settings import APP_PACKAGE, DEVICE_ID, SCROLL_WAIT
from src.driver import create_driver, quit_driver
from src.parser import (
    click_pause_on_playback_page,
    extract_ep1_metrics_from_detail_page,
)
from src.db import batch_upsert_search_drama_eps, upsert_search_drama_row

logger = logging.getLogger(__name__)

# 选集面板中集数按钮的文本特征：「第1集」「第12集」或纯数字「1」「12」
_EP_BTN_RE = re.compile(r"^第?(\d+)集?$")
# 搜索结果页热度文本特征：只取「万热度」，不含收藏/推荐等其他指标
_HEAT_RE = re.compile(r"\d+\.?\d*万热度")


# ─────────────────────────────────────────────────────────────────────────────
# 辅助：点击文本
# ─────────────────────────────────────────────────────────────────────────────

def _click_by_text(driver, text: str, timeout: float = 10, exact: bool = True) -> bool:
    """按文本点击屏幕上的 TextView。exact=True 时精确匹配，否则包含匹配。"""
    try:
        tvs = driver.find_elements(AppiumBy.CLASS_NAME, "android.widget.TextView")
        for el in tvs:
            t = (el.text or "").strip()
            matched = (t == text) if exact else (text in t)
            if matched:
                try:
                    loc = el.location
                    sz = el.size
                    cx = int(loc["x"] + sz["width"] / 2)
                    cy = int(loc["y"] + sz["height"] / 2)
                    driver.execute_script("mobile: clickGesture", {"x": cx, "y": cy})
                    return True
                except Exception as e:
                    logger.debug("clickGesture 失败，尝试 el.click(): %s", e)
                    try:
                        el.click()
                        return True
                    except Exception:
                        pass
    except Exception as e:
        logger.debug("_click_by_text '%s' 失败: %s", text, e)
    return False


# ─────────────────────────────────────────────────────────────────────────────
# Step 1：搜索短剧
# ─────────────────────────────────────────────────────────────────────────────

def navigate_and_search(driver, query: str) -> Optional[Dict[str, Any]]:
    """
    在红果短剧 APP 中搜索指定短剧，返回第一个匹配结果的信息。

    流程：
      1. 找到搜索框（EditText 或带 hint 的 TextView），点击进入搜索页
      2. 清空并输入剧名，点击「搜索」
      3. 等待结果，取第一条：验证剧名是否包含 query（模糊匹配）
      4. 提取热度值

    Returns:
        {drama_title, heat_value_raw, result_element} 或 None（未找到匹配）
    """
    logger.info("开始搜索短剧：%s", query)

    # ── 1. 找到并点击搜索框 ──────────────────────────────────────────────────
    search_box = _find_search_box(driver)
    if search_box is None:
        logger.error("未找到搜索框，搜索失败")
        return None

    try:
        search_box.click()
        time.sleep(2.0)
        logger.info("已点击搜索框，等待搜索页加载")
    except Exception as e:
        logger.error("点击搜索框失败: %s", e)
        return None

    # ── 2. 输入剧名 ──────────────────────────────────────────────────────────
    # 点击后等待搜索页的 EditText 出现（搜索页有页面跳转动画）
    input_box = _find_input_box(driver, max_wait=5.0)
    if input_box is None:
        logger.error("进入搜索页后未找到 EditText 输入框")
        return None
    logger.info("找到输入框 EditText，准备输入")

    try:
        input_box.clear()
        input_box.send_keys(query)
        time.sleep(0.5)
        logger.info("已输入搜索词：%s", query)
    except Exception as e:
        logger.error("输入搜索词失败: %s", e)
        return None

    # ── 3. 点击「搜索」按钮 ──────────────────────────────────────────────────
    # 先尝试点击文本为「搜索」的按钮，兜底用键盘回车
    searched = _click_by_text(driver, "搜索", timeout=5, exact=True)
    if not searched:
        try:
            driver.press_keycode(66)  # KEYCODE_ENTER
            logger.info("已按回车触发搜索")
        except Exception as e:
            logger.warning("触发搜索失败: %s", e)

    # 等待搜索结果加载
    time.sleep(3.0)
    logger.info("等待搜索结果...")

    # ── 4. 取第一个匹配结果 ──────────────────────────────────────────────────
    return _extract_first_result(driver, query)


def _find_search_box(driver):
    """
    在剧场页找到顶部搜索框。

    页面实际结构（日志确认）：
      - y≈126：搜索框行，右侧有「识剧」按钮(x≈966)，搜索框本身无 text（空容器）
      - 搜索框没有 TextView，无法通过文字匹配，需通过坐标点击

    策略：
      1. 优先找 EditText（搜索页已激活时）
      2. 找「识剧」按钮，返回其同行左侧区域的坐标代理对象（_CoordProxy）
      3. 兜底：直接返回屏幕顶部固定坐标的代理对象
    """
    try:
        w = driver.get_window_size()
        screen_h = int(w.get("height") or 1920)
        screen_w = int(w.get("width") or 1080)
    except Exception:
        screen_h, screen_w = 1920, 1080

    # 策略 1：EditText（搜索页已激活时）
    try:
        els = driver.find_elements(AppiumBy.CLASS_NAME, "android.widget.EditText")
        if els:
            logger.info("找到 EditText 作为搜索框")
            return els[0]
    except Exception:
        pass

    try:
        tvs = driver.find_elements(AppiumBy.CLASS_NAME, "android.widget.TextView")
        tv_infos = []
        for el in tvs:
            try:
                t = (el.text or "").strip()
                loc = el.location
                sz = el.size
                cy = loc["y"] + sz["height"] / 2
                cx = loc["x"] + sz["width"] / 2
                tv_infos.append((cy, cx, t, el))
            except Exception:
                continue

        # 策略 2：找「识剧」按钮（日志确认实际文字是「识剧」），
        # 搜索框在其左侧，用坐标点击（搜索框本身无 text，是空容器）
        for cy, cx, t, el in tv_infos:
            if t in ("识剧", "识别", "扫一扫", "拍照"):
                # 搜索框占据「识剧」左侧大部分宽度，点击该行水平中点偏左位置
                search_cx = int(cx * 0.45)  # 「识剧」x≈966，取其 45% 处约 x=435
                search_cy = int(cy)
                logger.info("通过「%s」(x=%.0f,y=%.0f) 定位搜索框坐标: x=%d,y=%d",
                            t, cx, cy, search_cx, search_cy)
                return _CoordProxy(driver, search_cx, search_cy)

        logger.warning("未找到识剧/识别按钮，使用兜底坐标")

    except Exception as e:
        logger.debug("_find_search_box 失败: %s", e)

    # 策略 3：兜底——直接点击屏幕顶部搜索框的固定坐标区域
    # 根据日志：搜索框行 y≈126，屏幕宽 1080，取左侧中心 x≈400
    fallback_cx = int(screen_w * 0.38)
    fallback_cy = int(screen_h * 0.065)
    logger.info("兜底：使用固定坐标点击搜索框 x=%d,y=%d", fallback_cx, fallback_cy)
    return _CoordProxy(driver, fallback_cx, fallback_cy)


class _CoordProxy:
    """
    用坐标模拟元素点击的代理对象。
    搜索框本身是无文字的空容器，无法通过 find_elements 找到，
    改用 clickGesture 按坐标点击。
    """
    def __init__(self, driver, x: int, y: int):
        self._driver = driver
        self._x = x
        self._y = y

    def click(self):
        self._driver.execute_script("mobile: clickGesture", {"x": self._x, "y": self._y})

    def clear(self):
        pass  # 坐标代理不支持 clear，由后续 EditText 处理

    def send_keys(self, text: str):
        # 点击激活后再输入（兜底，通常不会走到这里）
        self.click()
        import time
        time.sleep(0.5)
        self._driver.execute_script("mobile: type", {"text": text})


def _find_input_box(driver, max_wait: float = 5.0) -> Optional[Any]:
    """
    在搜索页找到激活的输入框（EditText）。
    最多等待 max_wait 秒（搜索页可能有动画延迟）。
    """
    interval = 0.5
    elapsed = 0.0
    while elapsed < max_wait:
        try:
            els = driver.find_elements(AppiumBy.CLASS_NAME, "android.widget.EditText")
            if els:
                return els[0]
        except Exception:
            pass
        time.sleep(interval)
        elapsed += interval
    return None


def _extract_first_result(driver, query: str) -> Optional[Dict[str, Any]]:
    """
    从搜索结果页取第一个匹配的短剧条目。
    匹配规则：剧名包含 query（模糊匹配，忽略空格大小写）。
    返回 {drama_title, heat_value_raw, result_element} 或 None。
    """
    query_norm = query.strip().lower().replace(" ", "")

    try:
        tvs = driver.find_elements(AppiumBy.CLASS_NAME, "android.widget.TextView")
    except Exception as e:
        logger.error("获取搜索结果失败: %s", e)
        return None

    # 收集所有文本及其坐标，按 Y 坐标排序
    items: List[tuple] = []
    for el in tvs:
        try:
            t = (el.text or "").strip()
            if not t:
                continue
            loc = el.location
            y = loc.get("y", 9999)
            x = loc.get("x", 0)
            items.append((y, x, t, el))
        except Exception:
            continue
    items.sort(key=lambda p: (p[0], p[1]))

    # 分离热度文本和普通文本
    heat_items = [(y, x, t, el) for y, x, t, el in items if _HEAT_RE.search(t)]
    non_heat_items = [(y, x, t, el) for y, x, t, el in items if not _HEAT_RE.search(t)]

    # 找第一个剧名匹配的条目
    drama_title = None
    drama_y = None
    result_el = None

    for y, x, t, el in non_heat_items:
        t_norm = t.lower().replace(" ", "")
        if t.isdigit() or len(t) > 50 or len(t) < 2:
            continue
        if query_norm in t_norm:
            drama_title = t
            drama_y = y
            result_el = el
            logger.info("找到匹配短剧：%s (y=%d)", drama_title, y)
            break

    if drama_title is None:
        logger.warning("搜索结果中未找到匹配「%s」的短剧", query)
        return None

    # 打印所有热度候选，帮助调试
    logger.info("所有热度候选（共 %d 个）：", len(heat_items))
    for hy, hx, ht, _ in sorted(heat_items, key=lambda p: p[0]):
        logger.info("  y=%d x=%d text=%r  (距剧名 y 差 %d)", hy, hx, ht, abs(hy - drama_y))

    # 取剧名上方（Y < drama_y）且 Y 最大（最靠近剧名）的热度文本
    # 热度显示在封面图片上，Y 坐标必然小于剧名 Y
    heat_value_raw = None
    if heat_items:
        above = [(hy, hx, ht, hel) for hy, hx, ht, hel in heat_items if hy < drama_y]
        if above:
            # 取 Y 最大的（最靠近剧名的那条）
            best = max(above, key=lambda p: p[0])
            heat_value_raw = best[2]
            logger.info("匹配热度（y=%d，距剧名 y 差 %d）：%s",
                        best[0], drama_y - best[0], heat_value_raw)
        else:
            # 兜底：取全局最近的
            best = min(heat_items, key=lambda p: abs(p[0] - drama_y))
            heat_value_raw = best[2]
            logger.info("兜底匹配热度（y=%d）：%s", best[0], heat_value_raw)

    logger.info("搜索结果：title=%s heat=%s", drama_title, heat_value_raw)
    return {
        "drama_title": drama_title,
        "heat_value_raw": heat_value_raw,
        "result_element": result_el,
    }


# ─────────────────────────────────────────────────────────────────────────────
# Step 2：进入播放页，逐集抓取
# ─────────────────────────────────────────────────────────────────────────────

def _open_episode_panel(driver) -> bool:
    """
    点击播放页底部「选集」按钮，打开选集面板。
    返回 True 表示成功打开。
    """
    clicked = _click_by_text(driver, "选集", timeout=5, exact=True)
    if not clicked:
        logger.warning("未找到「选集」按钮")
        return False
    time.sleep(1.5)
    logger.info("已打开选集面板")
    return True


def _get_visible_episode_buttons(driver) -> List[Dict[str, Any]]:
    """
    扫描选集面板中当前可见的集数按钮。
    支持「第N集」和纯数字「N」两种格式。
    返回 [{ep_no, x, y}, ...]，按集数升序排列。
    """
    result = []
    try:
        tvs = driver.find_elements(AppiumBy.CLASS_NAME, "android.widget.TextView")
        for el in tvs:
            t = (el.text or "").strip()
            m = _EP_BTN_RE.match(t)
            if not m:
                continue
            ep_no = int(m.group(1))
            try:
                loc = el.location
                sz = el.size
                cx = int(loc["x"] + sz["width"] / 2)
                cy = int(loc["y"] + sz["height"] / 2)
                result.append({"ep_no": ep_no, "x": cx, "y": cy, "el": el})
            except Exception:
                pass
    except Exception as e:
        logger.debug("获取集数按钮失败: %s", e)

    result.sort(key=lambda p: p["ep_no"])
    return result


def _scroll_episode_panel(driver):
    """在选集面板内向右滑动，露出更多集数按钮（横向滚动）。"""
    try:
        w = driver.get_window_size()
        sw = int(w.get("width") or 1080)
        sh = int(w.get("height") or 1920)
        # 选集面板通常在屏幕下半部分，横向滑动
        panel_y = int(sh * 0.75)
        driver.execute_script("mobile: scrollGesture", {
            "left": int(sw * 0.2),
            "top": panel_y - 50,
            "width": int(sw * 0.6),
            "height": 100,
            "direction": "left",   # 向左滑 = 内容向左移 = 露出右侧更多集数
            "percent": 1.0,
        })
        time.sleep(0.8)
    except Exception as e:
        logger.debug("选集面板滚动失败: %s", e)


def _get_current_ep_no(driver) -> Optional[int]:
    """
    读取播放页左上角「第N集」文字，返回当前集数。
    若未找到则返回 None。
    """
    try:
        tvs = driver.find_elements(AppiumBy.CLASS_NAME, "android.widget.TextView")
        for el in tvs:
            t = (el.text or "").strip()
            m = re.match(r"^第(\d+)集$", t)
            if m:
                return int(m.group(1))
    except Exception as e:
        logger.debug("读取当前集数失败: %s", e)
    return None


def _swipe_to_next_episode(driver):
    """向上滑动切换到下一集（播放页：上滑 = 下一集）。"""
    try:
        w = driver.get_window_size()
        sw = int(w.get("width") or 1080)
        sh = int(w.get("height") or 1920)
        cx = sw // 2
        start_y = int(sh * 0.80)
        end_y   = int(sh * 0.20)
        # 用 swipe 保证足够的滑动距离，duration 适中避免被识别为快速滑动
        driver.swipe(cx, start_y, cx, end_y, duration=400)
    except Exception as e:
        logger.debug("上滑切集失败: %s", e)


def crawl_all_episodes(
    driver,
    search_drama_id: int,
    batch_date: Optional[date] = None,
) -> List[Dict[str, Any]]:
    """
    在当前播放页（EP1）通过上下滑动逐集抓取全部剧集的四项指标。

    切集方式：向上滑动 = 下一集（左上角「第N集」文字确认集数）
    终止条件：连续多次滑动后集数不再增加，判定已到最后一集

    Returns:
        所有已抓集的指标列表 [{ep_no, collect_count, ...}, ...]
    """
    all_eps: List[Dict[str, Any]] = []
    crawled_ep_nos: set = set()
    MAX_NO_CHANGE = 3   # 连续 N 次滑动集数不变，判定已到末集

    # ── 先点暂停，让播放控件（含左上角集数文字）完全渲染 ────────────────────
    time.sleep(1.0)
    click_pause_on_playback_page(driver)
    time.sleep(1.5)  # 暂停后 UI 稳定，集数文字可读

    # ── 确认当前集数（应为第1集）────────────────────────────────────────────
    current_ep = _get_current_ep_no(driver)
    if current_ep is None:
        logger.warning("无法读取当前集数，假设为第1集")
        current_ep = 1

    logger.info("当前集数：第 %d 集，开始抓取...", current_ep)

    # 此时视频已暂停，直接抓指标（不再重复点暂停）
    try:
        metrics = extract_ep1_metrics_from_detail_page(driver)
        ep_row = {
            "ep_no":         current_ep,
            "collect_count": metrics.get("ep1_collect_count"),
            "comment_count": metrics.get("ep1_comment_count"),
            "like_count":    metrics.get("ep1_like_count"),
            "share_count":   metrics.get("ep1_share_count"),
        }
        all_eps.append(ep_row)
        crawled_ep_nos.add(current_ep)
        batch_upsert_search_drama_eps(search_drama_id, [ep_row])
        logger.info("第 %d 集抓取完成: collect=%s comment=%s like=%s share=%s",
                    current_ep, ep_row["collect_count"], ep_row["comment_count"],
                    ep_row["like_count"], ep_row["share_count"])
    except InvalidSessionIdException:
        raise
    except Exception as e:
        logger.warning("第 %d 集抓取失败: %s", current_ep, e)
        crawled_ep_nos.add(current_ep)

    # ── 循环向上滑动抓取后续各集 ────────────────────────────────────────────
    no_change_count = 0

    while True:
        prev_ep = current_ep
        _swipe_to_next_episode(driver)
        # 等待视频切换加载
        time.sleep(2.0)

        # 先暂停，让播放控件（含左上角集数文字）完全渲染
        click_pause_on_playback_page(driver)
        time.sleep(1.5)

        # 再读集数
        current_ep = _get_current_ep_no(driver)
        if current_ep is None:
            logger.warning("滑动后无法读取集数，重试...")
            time.sleep(1.0)
            current_ep = _get_current_ep_no(driver)

        if current_ep is None or current_ep == prev_ep:
            no_change_count += 1
            logger.info("滑动后集数未变化（仍为第 %s 集），no_change=%d/%d",
                        current_ep, no_change_count, MAX_NO_CHANGE)
            if no_change_count >= MAX_NO_CHANGE:
                logger.info("连续 %d 次滑动集数不变，判定已到最后一集，共抓取 %d 集",
                            MAX_NO_CHANGE, len(all_eps))
                break
            continue

        no_change_count = 0

        if current_ep in crawled_ep_nos:
            logger.debug("第 %d 集已抓过，跳过", current_ep)
            continue

        logger.info("切换到第 %d 集，开始抓取...", current_ep)
        # 视频已暂停，直接抓指标（不再重复点暂停）
        try:
            metrics = extract_ep1_metrics_from_detail_page(driver)
            ep_row = {
                "ep_no":         current_ep,
                "collect_count": metrics.get("ep1_collect_count"),
                "comment_count": metrics.get("ep1_comment_count"),
                "like_count":    metrics.get("ep1_like_count"),
                "share_count":   metrics.get("ep1_share_count"),
            }
            all_eps.append(ep_row)
            crawled_ep_nos.add(current_ep)
            batch_upsert_search_drama_eps(search_drama_id, [ep_row])
            logger.info("第 %d 集抓取完成: collect=%s comment=%s like=%s share=%s",
                        current_ep, ep_row["collect_count"], ep_row["comment_count"],
                        ep_row["like_count"], ep_row["share_count"])
        except InvalidSessionIdException:
            logger.error("Appium session 断开（第 %d 集），已保存 %d 集数据",
                         current_ep, len(all_eps))
            raise
        except Exception as e:
            logger.warning("第 %d 集抓取失败: %s", current_ep, e)
            crawled_ep_nos.add(current_ep)

    logger.info("全部集数抓取完成，共 %d 集", len(all_eps))
    return all_eps


# ─────────────────────────────────────────────────────────────────────────────
# 主入口
# ─────────────────────────────────────────────────────────────────────────────

def run_search_crawler(
    query: str,
    batch_date: Optional[date] = None,
) -> Dict[str, Any]:
    """
    搜索指定短剧并爬取全部剧集的四项指标。

    Args:
        query:      要搜索的短剧名称（支持模糊匹配）
        batch_date: 批次日期，默认今天

    Returns:
        {
            "drama_title":    str,
            "heat_value_raw": str,
            "search_drama_id": int,
            "episodes":       [{ep_no, collect_count, comment_count, like_count, share_count}, ...]
        }
        失败时返回 {"error": str}
    """
    bd = batch_date or date.today()
    driver = None
    try:
        # ── 启动 Driver ──────────────────────────────────────────────────────
        driver = create_driver()
        # 切到红果短剧
        try:
            driver.press_keycode(3)
            time.sleep(0.3)
            driver.activate_app(APP_PACKAGE)
            logger.info("已切到红果短剧")
        except Exception as e:
            logger.debug("切到红果短剧时忽略: %s", e)
        time.sleep(2.0)

        # ── 搜索短剧 ─────────────────────────────────────────────────────────
        result = navigate_and_search(driver, query)
        if result is None:
            return {"error": f"未找到匹配短剧：{query}"}

        drama_title    = result["drama_title"]
        heat_value_raw = result.get("heat_value_raw")
        result_el      = result.get("result_element")

        # ── 写入 search_drama 主表 ───────────────────────────────────────────
        search_drama_id = upsert_search_drama_row(drama_title, heat_value_raw, bd)
        if search_drama_id is None:
            return {"error": f"search_drama 写入失败：{drama_title}"}
        logger.info("search_drama 已写入: id=%s title=%s", search_drama_id, drama_title)

        # ── 点击进入播放页（EP1）────────────────────────────────────────────
        logger.info("点击进入播放页...")
        try:
            if result_el is not None:
                loc = result_el.location
                sz  = result_el.size
                cx  = int(loc["x"] + sz["width"] / 2)
                cy  = int(loc["y"] + sz["height"] / 2)
                driver.execute_script("mobile: clickGesture", {"x": cx, "y": cy})
            else:
                logger.warning("result_element 为 None，尝试点击屏幕中央")
                w = driver.get_window_size()
                driver.execute_script("mobile: clickGesture", {
                    "x": w["width"] // 2, "y": w["height"] // 2
                })
        except Exception as e:
            logger.error("点击进入播放页失败: %s", e)
            return {"error": f"无法进入播放页: {e}"}

        # 等待播放页完全加载
        time.sleep(4.0)

        # ── 逐集抓取 ─────────────────────────────────────────────────────────
        episodes = crawl_all_episodes(driver, search_drama_id, bd)

        return {
            "drama_title":     drama_title,
            "heat_value_raw":  heat_value_raw,
            "search_drama_id": search_drama_id,
            "episodes":        episodes,
        }

    except InvalidSessionIdException as e:
        logger.error("Appium session 断开: %s", e)
        return {"error": f"Appium session 断开: {e}"}
    except Exception as e:
        logger.exception("run_search_crawler 异常: %s", e)
        return {"error": str(e)}
    finally:
        quit_driver(driver)
