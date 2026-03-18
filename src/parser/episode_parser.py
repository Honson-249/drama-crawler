"""详情页解析：播放页集数指标、剧情简介、标签等"""
import logging
import re
import time
from typing import Any, Dict, Optional

from appium.webdriver.common.appiumby import AppiumBy

from .helpers import (
    _MENU_TEXTS,
    _parse_count_value,
    _text_or_empty,
    is_hot_comment_synopsis,
)
from .helpers import _HEAT_BROAD_PATTERN

logger = logging.getLogger(__name__)


def click_pause_on_playback_page(driver, wait_for_pause: bool = True) -> bool:
    """
    点击屏幕中央触发视频暂停，使右侧四个数值控件进入可读状态。
    不在此处查询 DOM（渲染期间会阻塞 30s+），菜单检测交给 extract_ep1。

    Args:
        wait_for_pause: 是否等待并验证暂停成功（会多等待最多 2 秒）
    """
    try:
        w = driver.get_window_size()
        width  = int(w.get("width")  or 1080)
        height = int(w.get("height") or 1920)
    except Exception:
        width, height = 1080, 1920

    try:
        driver.execute_script("mobile: clickGesture", {
            "x": width // 2, "y": height // 2, "duration": 100
        })
    except Exception as e:
        logger.debug("点击中央暂停失败：%s", e)
        return False

    time.sleep(0.5)
    return True


def is_video_paused(driver) -> bool:
    """
    检测视频是否已暂停（屏幕中央是否有播放按钮图标）。
    暂停后通常会在中央显示一个播放按钮（三角形或圆形图标）。
    """
    try:
        tvs = driver.find_elements(AppiumBy.CLASS_NAME, "android.widget.ImageView")
        w = driver.get_window_size()
        width = int(w.get("width") or 1080)
        height = int(w.get("height") or 1920)
        center_x = width // 2
        center_y = height // 2
        threshold = min(width, height) * 0.15  # 中心区域 15% 半径

        for el in tvs:
            try:
                loc = el.location
                size = el.size
                cx = loc["x"] + size["width"] / 2
                cy = loc["y"] + size["height"] / 2
                # 检查是否在屏幕中央
                dist = ((cx - center_x) ** 2 + (cy - center_y) ** 2) ** 0.5
                if dist < threshold:
                    logger.debug("检测到中央播放按钮图标：center_dist=%.0f", dist)
                    return True
            except Exception:
                continue
    except Exception:
        pass
    return False


def _dismiss_long_press_menu_if_any(driver) -> bool:
    """
    检测并关闭可能由长按触发的菜单。
    仅在 DOM 已稳定时调用（extract_ep1 的 sleep 之后），find_elements 速度快。
    """
    try:
        tvs = driver.find_elements(AppiumBy.CLASS_NAME, "android.widget.TextView")
        for el in tvs:
            try:
                if (el.text or "").strip() in _MENU_TEXTS:
                    driver.press_keycode(4)  # KEYCODE_BACK 关闭菜单
                    time.sleep(0.5)
                    logger.info("检测到长按菜单（ep1 提取时），已自动关闭")
                    return True
            except Exception:
                continue
    except Exception:
        pass
    return False


def _fill_ep1_by_right_sidebar_order(driver, out: Dict[str, Any]) -> None:
    """按页面右侧竖排顺序：上→下 = 收藏、评论、点赞、转发，用数字填充 out。"""
    try:
        w = driver.get_window_size()
        width = w.get("width") or 0
        height = w.get("height") or 0
        if width <= 0 or height <= 0:
            return
        # 右侧区域：中心点 x 在屏幕右半边（例如右 30%）
        right_threshold = width * 0.55
        # 只认纯数字或带「万」的文本
        num_pattern = re.compile(r"^[\d.万]+$")

        candidates = []
        for el in driver.find_elements(AppiumBy.CLASS_NAME, "android.widget.TextView"):
            t = _text_or_empty(el)
            if not t or not num_pattern.search(t):
                continue
            try:
                loc = el.location
                size = el.size
                cx = loc["x"] + (size["width"] or 0) / 2
                cy = loc["y"] + (size["height"] or 0) / 2
                if cx >= right_threshold and 0 <= cy <= height:
                    val = _parse_count_value(t)
                    if val is not None:
                        candidates.append((cy, val))
            except Exception:
                continue
        if len(candidates) < 4:
            return
        candidates.sort(key=lambda p: p[0])
        ordered = [v for _, v in candidates[:4]]
        out["ep1_collect_count"] = ordered[0]
        out["ep1_comment_count"] = ordered[1]
        out["ep1_like_count"] = ordered[2]
        out["ep1_share_count"] = ordered[3]
    except Exception as e:
        logger.debug("按右侧竖排取 ep1 失败：%s", e)


def _extract_ep1_by_ui(driver, out: Dict[str, Any]) -> None:
    """UI 解析兜底：文案匹配 + 右侧竖排取四数。"""
    try:
        all_texts = []
        for el in driver.find_elements(AppiumBy.CLASS_NAME, "android.widget.TextView"):
            t = _text_or_empty(el)
            if t:
                all_texts.append(t)
        full = " ".join(all_texts)
        patterns = [
            ("ep1_collect_count", r"收藏 [数]?\s*[：:]\s*([\d.万]+)"),
            ("ep1_comment_count", r"评论 [数]?\s*[：:]\s*([\d.万]+)"),
            ("ep1_like_count", r"点赞 [数]?\s*[：:]\s*([\d.万]+)"),
            ("ep1_share_count", r"转发 [数]?\s*[：:]\s*([\d.万]+)"),
        ]
        for key, pat in patterns:
            m = re.search(pat, full)
            if m:
                val = _parse_count_value(m.group(1))
                if val is not None:
                    out[key] = val
        if any(v is None for v in out.values()):
            _fill_ep1_by_right_sidebar_order(driver, out)
    except Exception as e:
        logger.debug("ep1 UI 兜底失败：%s", e)


def extract_ep1_metrics_from_detail_page(driver, max_wait: float = 2.0) -> Dict[str, Any]:
    """
    在首集播放页抓取：收藏数、评论数、点赞数、转发数。
    数值可能因动画/网络有加载延迟，每 0.5s 重试一次，最多等待 max_wait 秒。
    """
    out = {
        "ep1_collect_count": None,
        "ep1_comment_count": None,
        "ep1_like_count": None,
        "ep1_share_count": None,
    }
    try:
        # 先等 0.5s，给页面数值动画/网络加载时间
        time.sleep(0.5)

        # 带重试的 UI 解析：每 0.5s 重新查一次 DOM，最多等 max_wait 秒
        elapsed = 0.5   # 已等了 0.5s
        attempt = 0
        while True:
            attempt += 1
            _extract_ep1_by_ui(driver, out)
            missing = [k for k in out if out[k] is None]
            logger.info("ep1 UI 解析 attempt=%d elapsed=%.1fs missing=%s",
                        attempt, elapsed, missing)
            if not missing:
                return out
            # 全部缺失：可能是长按菜单遮挡了数值（可能出现多次），最多处理 2 次
            if len(missing) == 4 and attempt <= 2:
                if _dismiss_long_press_menu_if_any(driver):
                    # 菜单关闭后视频会恢复播放，需重新触发暂停
                    time.sleep(0.3)
                    click_pause_on_playback_page(driver, wait_for_pause=True)
                    time.sleep(0.5)  # 等暂停后 DOM 稳定
            if elapsed >= max_wait:
                break
            time.sleep(0.5)
            elapsed += 0.5
    except Exception as e:
        logger.debug("首集页解析 ep1 指标失败：%s", e)
    return out


def click_episode_list_then_synopsis(driver) -> bool:
    """
    在播放详情页：
      1. 点击底部「选集」按钮，打开选集弹窗；
      2. 在弹窗内点击「简介」Tab。

    成功进入简介 Tab 后返回 True，否则返回 False。
    """
    try:
        # ── Step 1：点击「选集」按钮 ──────────────────────────────────────────
        episode_btn = None
        try:
            tvs = driver.find_elements(AppiumBy.CLASS_NAME, "android.widget.TextView")
            for el in tvs:
                try:
                    if (el.text or "").strip() == "选集":
                        episode_btn = el
                        break
                except Exception:
                    continue
        except Exception:
            pass

        if episode_btn is None:
            logger.warning("click_episode_list_then_synopsis: 未找到「选集」按钮")
            return False

        try:
            episode_btn.click()
        except Exception as e:
            logger.debug("「选集」click() 失败，尝试 clickGesture: %s", e)
            try:
                loc = episode_btn.location
                sz  = episode_btn.size
                cx  = int(loc["x"] + sz["width"] / 2)
                cy  = int(loc["y"] + sz["height"] / 2)
                driver.execute_script("mobile: clickGesture", {"x": cx, "y": cy})
            except Exception:
                return False

        # 等弹窗弹出
        time.sleep(1.0)
        logger.info("click_episode_list_then_synopsis: 已点击「选集」，等待弹窗")

        # ── Step 2：在弹窗内点击「简介」Tab ──────────────────────────────────
        def _find_synopsis_tab():
            try:
                tvs2 = driver.find_elements(AppiumBy.CLASS_NAME, "android.widget.TextView")
                for el in tvs2:
                    try:
                        if (el.text or "").strip() == "简介":
                            return el
                    except Exception:
                        continue
            except Exception:
                pass
            return None

        synopsis_tab = _find_synopsis_tab()
        # 弹窗可能还在加载，多次重试（最多 5 次，每次 0.5s）
        retry_count = 0
        while synopsis_tab is None and retry_count < 5:
            time.sleep(0.5)
            retry_count += 1
            logger.debug("click_episode_list_then_synopsis: 第%d次尝试查找「简介」Tab", retry_count)
            synopsis_tab = _find_synopsis_tab()

        if synopsis_tab is None:
            # 调试：打印当前页面所有 TextView 文本
            try:
                debug_texts = []
                for el in driver.find_elements(AppiumBy.CLASS_NAME, "android.widget.TextView"):
                    t = (el.text or "").strip()
                    if t:
                        debug_texts.append(t)
                logger.warning("click_episode_list_then_synopsis: 未找到「简介」Tab，当前页面文本=%s", debug_texts[:20])
            except Exception:
                pass
            logger.warning("click_episode_list_then_synopsis: 弹窗内未找到「简介」Tab，关闭弹窗")
            try:
                driver.back()
                time.sleep(0.8)
            except Exception:
                pass
            return False

        try:
            synopsis_tab.click()
        except Exception as e:
            logger.debug("「简介」click() 失败，尝试 clickGesture: %s", e)
            try:
                loc = synopsis_tab.location
                sz  = synopsis_tab.size
                cx  = int(loc["x"] + sz["width"] / 2)
                cy  = int(loc["y"] + sz["height"] / 2)
                driver.execute_script("mobile: clickGesture", {"x": cx, "y": cy})
            except Exception:
                return False

        # 等简介 Tab 内容渲染完成（1.5s 基础等待）
        time.sleep(1.5)
        logger.info("click_episode_list_then_synopsis: 已点击「简介」Tab")
        return True

    except Exception as e:
        logger.debug("click_episode_list_then_synopsis 失败：%s", e)
    return False


def extract_plot_synopsis_from_detail_page(driver, timeout: int = 8) -> tuple:
    """
    在选集弹窗的「简介」Tab 下抓取剧情简介正文及标签。
    调用前应已通过 click_episode_list_then_synopsis() 进入「简介」Tab。

    返回 (synopsis: str, on_synopsis_page: bool, tags: str | None)。
      - on_synopsis_page=False：未检测到简介内容，判断为未成功进入简介 Tab
      - on_synopsis_page=True ：成功进入，synopsis/tags 按实际内容填充
    """
    import xml.etree.ElementTree as ET

    _BOUNDS_RE = re.compile(r'\[(\d+),(\d+)\]\[(\d+),(\d+)\]')
    _TAG_NOISE = {
        "简介", "选集", "系列剧", "剧情简介", "展开", "收起", "查看更多",
        "已完结", "更新中", "收藏", "☆收藏", "HD", "倍速", "清屏",
        "爆剧", "新剧", "热播", "推荐", "必看",
    }
    _TAG_STOP_WORDS = {"更多好剧推荐", "更多推荐", "猜你喜欢", "相关推荐"}
    _TAG_RE = re.compile(r'^[\u4e00-\u9fa5a-zA-Z0-9·&·]{2,8}$')

    def _parse_source(src: str):
        """返回 [(y_center, text, bounds_match)] 按 Y 排序。"""
        try:
            root = ET.fromstring(src)
            pairs = []
            for node in root.iter():
                t = (node.get("text") or "").strip()
                if not t:
                    continue
                m = _BOUNDS_RE.match(node.get("bounds", ""))
                y = (int(m.group(2)) + int(m.group(4))) / 2 if m else float("inf")
                pairs.append((y, t, m))
            pairs.sort(key=lambda p: p[0])
            return pairs
        except Exception:
            return []

    def _get_source() -> str:
        try:
            return driver.page_source
        except Exception:
            return ""

    def _has_synopsis_content(s: str) -> bool:
        if "简介" not in s or "选集" not in s:
            return False
        return bool(re.search(r'[\u4e00-\u9fa5]{10,}', s))

    def _click_synopsis_tab_again():
        """重新点击简介 Tab（用于 Tab 切换失败时的重试）。"""
        try:
            tvs = driver.find_elements(AppiumBy.CLASS_NAME, "android.widget.TextView")
            for el in tvs:
                try:
                    if (el.text or "").strip() == "简介":
                        loc = el.location
                        sz = el.size
                        cx = int(loc["x"] + sz["width"] / 2)
                        cy = int(loc["y"] + sz["height"] / 2)
                        driver.execute_script("mobile: clickGesture", {"x": cx, "y": cy})
                        time.sleep(1.0)
                        logger.info("extract_plot_synopsis: 已重新点击「简介」Tab")
                        return True
                except Exception:
                    continue
        except Exception:
            pass
        logger.warning("extract_plot_synopsis: 重新点击「简介」Tab 失败")
        return False

    source = _get_source()
    if not _has_synopsis_content(source):
        time.sleep(1.0)
        source = _get_source()
    if not _has_synopsis_content(source):
        time.sleep(1.5)
        source = _get_source()
    if not _has_synopsis_content(source):
        # 尝试重新点击简介 Tab
        logger.info("extract_plot_synopsis: 首次检测无简介内容，尝试重新点击「简介」Tab")
        if _click_synopsis_tab_again():
            time.sleep(1.5)
            source = _get_source()
            if _has_synopsis_content(source):
                logger.info("extract_plot_synopsis: 重新点击后检测到简介内容")
            else:
                time.sleep(1.0)
                source = _get_source()
    if not _has_synopsis_content(source):
        _debug_pairs = _parse_source(source)
        _debug_texts = [t for _, t, _ in _debug_pairs if t][:30]
        logger.warning("extract_plot_synopsis: 未检测到简介正文内容，source 文本节点=%s", _debug_texts)
        return "", False, None

    pairs = _parse_source(source)

    # ── 若有「展开」按钮，点击后重新取 source ────────────────────────────────
    for y, t, m in pairs:
        if t in ("展开", "查看更多", "更多") and m:
            cx = (int(m.group(1)) + int(m.group(3))) // 2
            cy = (int(m.group(2)) + int(m.group(4))) // 2
            try:
                driver.execute_script("mobile: clickGesture", {"x": cx, "y": cy})
                time.sleep(0.5)
                logger.debug("已点击「%s」展开简介", t)
                source = _get_source()
                pairs = _parse_source(source)
            except Exception:
                pass
            break

    # ── 提取简介正文：取最长的非热评段落（长度 >= 20）───────────────────────
    synopsis_result = ""
    synopsis_y = float("inf")

    # 先找「简介」Tab 的 Y 坐标，只取其下方的文本
    tab_y = 0.0
    for y, t, _ in pairs:
        if t in ("简介", "剧情简介"):
            tab_y = y
            break

    candidates_syn = [
        (y, t) for y, t, _ in pairs
        if y > tab_y and len(t) >= 20 and not is_hot_comment_synopsis(t)
        and t not in _TAG_NOISE
    ]
    if candidates_syn:
        best = max(candidates_syn, key=lambda p: len(p[1]))
        synopsis_y = best[0]
        synopsis_result = best[1][:2048]

    def _synopsis_y_from_pairs(pairs_in) -> float:
        """从 pairs 中重新定位简介正文的 Y 坐标。"""
        tab_y2 = 0.0
        for y, t, _ in pairs_in:
            if t in ("简介", "剧情简介"):
                tab_y2 = y
                break
        cands = [
            (y, t) for y, t, _ in pairs_in
            if y > tab_y2 and len(t) >= 20 and not is_hot_comment_synopsis(t)
            and t not in _TAG_NOISE
        ]
        if cands:
            return max(cands, key=lambda p: len(p[1]))[0]
        return tab_y2

    def _collect_tags(pairs_in, anchor_y: float) -> list:
        """从 (y, text, m) 列表中提取 anchor_y 之后的短标签。"""
        result_tags = []
        for y, t, _ in pairs_in:
            if y <= anchor_y:
                continue
            raw = t.strip()
            if raw in _TAG_STOP_WORDS:
                break
            t = raw.rstrip(">›»").strip()
            if not t or t in _TAG_NOISE:
                continue
            if not _TAG_RE.match(t):
                continue
            if _HEAT_BROAD_PATTERN.search(t):
                continue
            result_tags.append(t)
        return result_tags

    # ── 提取标签：简介正文 Y 之后的短文本 ────────────────────────────────────
    tags_list = _collect_tags(pairs, synopsis_y)

    # 若标签为空，说明简介内容过长把标签挤出了屏幕，上滑一次让标签可见
    if not tags_list and synopsis_result:
        try:
            w = driver.get_window_size()
            sw = int(w.get("width") or 1080)
            sh = int(w.get("height") or 1920)
            driver.execute_script("mobile: scrollGesture", {
                "left": sw // 2 - 50,
                "top": int(sh * 0.45),
                "width": 100,
                "height": int(sh * 0.35),
                "direction": "down",
                "percent": 1.0,
            })
            time.sleep(0.5)
            source2 = _get_source()
            pairs2 = _parse_source(source2)
            anchor_y2 = _synopsis_y_from_pairs(pairs2)
            tags_list = _collect_tags(pairs2, anchor_y2)
            logger.info("简介过长上滑后重新解析标签 (anchor_y2=%.0f): %s", anchor_y2, tags_list)
        except Exception as e:
            logger.debug("简介页上滑获取标签失败：%s", e)

    tags = ",".join(tags_list[:10]) if tags_list else None

    logger.info("extract_plot_synopsis: synopsis=%d字 tags=%s", len(synopsis_result), tags)
    return synopsis_result, True, tags
