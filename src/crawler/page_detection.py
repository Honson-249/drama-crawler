"""页面检测：判断当前处于哪个页面（列表页/剧场首页/APP 首页/退出提示）"""
import re
import time
from appium.webdriver.common.appiumby import AppiumBy


def _is_on_list_page(driver) -> bool:
    """
    快速判断是否已回到榜单列表页（找到任意榜单的热度文本即返回 True）。
    使用 _HEAT_BROAD_PATTERN 匹配所有类型的热度标识（万推荐/万热度/万最高热度/万热搜）。
    最多扫描 2 秒，避免在播放页/其他页上阻塞过久。
    """
    from src.parser import _HEAT_BROAD_PATTERN
    t0 = time.perf_counter()
    try:
        tvs = driver.find_elements(AppiumBy.CLASS_NAME, "android.widget.TextView")
        for el in tvs:
            if time.perf_counter() - t0 > 2.0:
                break
            try:
                if _HEAT_BROAD_PATTERN.search(el.text or ""):
                    return True
            except Exception:
                continue
    except Exception:
        pass
    return False


def _is_on_theater_home_page(driver) -> bool:
    """
    判断是否在剧场首页（即 APP 的"剧场"Tab 首页，有"排行榜"按钮）。
    检测特征：存在"排行榜"按钮，且没有榜单列表元素。
    """
    try:
        tvs = driver.find_elements(AppiumBy.CLASS_NAME, "android.widget.TextView")
        has_rank_btn = False
        has_heat_text = False
        for el in tvs:
            t = (el.text or "").strip()
            if t == "排行榜":
                has_rank_btn = True
            # 检查是否有榜单列表的热度文本（如"万推荐""万热度"等）
            if re.search(r"\d+\.?\d*万(推荐|热度|热搜|最高热度)", t):
                has_heat_text = True
        # 有排行榜按钮但没有榜单列表内容，说明在剧场首页
        return has_rank_btn and not has_heat_text
    except Exception:
        return False


def _is_exit_warning_shown(driver) -> bool:
    """
    检测是否显示了"再按一次退出红果"的提示。
    注意：如果检测到此提示，说明已误退到 APP 主页面，
    此时不应再 back（否则会直接退出 APP），而是直接重新导航。
    """
    try:
        tvs = driver.find_elements(AppiumBy.CLASS_NAME, "android.widget.TextView")
        for el in tvs:
            t = (el.text or "").strip()
            if "再按一次退出" in t or "退出红果" in t:
                return True
    except Exception:
        pass
    return False


def _is_on_app_home_page(driver) -> bool:
    """
    判断是否在 APP 首页（底部有"首页"、"剧场"、"福利"、"我的"导航栏）。
    检测特征：底部导航栏同时存在这四个 Tab。
    """
    try:
        tvs = driver.find_elements(AppiumBy.CLASS_NAME, "android.widget.TextView")
        has_home_tab = False
        has_theater_tab = False
        has_welfare_tab = False
        has_mine_tab = False
        for el in tvs:
            t = (el.text or "").strip()
            if t == "首页":
                has_home_tab = True
            if t == "剧场":
                has_theater_tab = True
            if t == "福利":
                has_welfare_tab = True
            if t == "我的":
                has_mine_tab = True
        # 如果同时有四个底部导航 Tab，说明在 APP 首页
        return has_home_tab and has_theater_tab and has_welfare_tab and has_mine_tab
    except Exception:
        return False


def _check_list_end(driver) -> tuple:
    """
    扫描当前屏上的 TextView，检测榜单是否已到底部。
    Returns: (is_end, is_loading)
      is_end    — 找到「已显示全部内容」文字，榜单已全部展示
      is_loading — 找到「加载中」文字，页面还在拉取数据（此时不应判定为结束）
    """
    import logging
    logger = logging.getLogger(__name__)

    try:
        size = driver.get_window_size()
        h = size.get("height", 1920)
        # 只检测屏幕下半部分（榜单列表区域），避免误判顶部/底部的其他内容
        # 榜单列表通常占据屏幕主要区域，「已显示全部内容」应该在列表底部
        y_threshold = int(h * 0.5)  # 只检测 Y 坐标 > 50% 屏幕高度的文本

        tvs = driver.find_elements(AppiumBy.CLASS_NAME, "android.widget.TextView")
        is_end = False
        is_loading = False
        end_texts = []  # 记录触发检测的文本

        for el in tvs:
            try:
                t = (el.text or "").strip()
                if not t:
                    continue
                loc = el.location
                y = loc.get("y", 0)

                # 只检测屏幕下半部分的文本
                if y < y_threshold:
                    continue

                if "已显示全部内容" in t:
                    end_texts.append(f"{t} (y={y})")
                    is_end = True
                elif "加载中" in t:
                    is_loading = True
            except Exception:
                continue

        if end_texts:
            logger.warning("_check_list_end: 检测到「已显示全部内容」: %s (threshold_y=%d)",
                          end_texts, y_threshold)

        return is_end, is_loading
    except Exception as e:
        logger.debug("_check_list_end 异常：%s", e)
        return False, False
