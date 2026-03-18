"""页面导航：导航到排行榜、榜单入口、兜底恢复等"""
import logging
import time

from config.settings import ENTRY_RANK_PAGE_TEXT
from src.parser import click_pause_on_playback_page

from .interaction import _click_by_text
from .page_detection import (
    _is_on_list_page,
    _is_on_theater_home_page,
    _is_on_app_home_page,
    _is_exit_warning_shown,
)

logger = logging.getLogger(__name__)


def _navigate_to_rank_page(driver) -> bool:
    """
    从剧场页导航到排行榜页面。
    流程：循环尝试点击「排行榜」（最多 60 秒）
    返回 True 表示成功进入排行榜页。
    """
    if not ENTRY_RANK_PAGE_TEXT:
        return True

    # 循环尝试点击「排行榜」，最多等待 60 秒
    start_time = time.time()
    max_wait_time = 60  # 最大等待时间（秒）
    check_interval = 2  # 每次尝试间隔

    while time.time() - start_time < max_wait_time:
        logger.info("尝试点击「%s」(已等待 %.1f 秒)", ENTRY_RANK_PAGE_TEXT, time.time() - start_time)
        if _click_by_text(driver, ENTRY_RANK_PAGE_TEXT, timeout=5):
            time.sleep(1.5)
            logger.info("已点击「%s」，进入排行榜页", ENTRY_RANK_PAGE_TEXT)
            return True
        time.sleep(check_interval)

    logger.warning("等待 %d 秒后仍未找到排行榜入口，超时", max_wait_time)
    return False


def _navigate_to_board(driver, entry_text: str) -> bool:
    """
    在排行榜页面点击指定榜单入口（如「漫剧榜」「推荐榜」等）。
    返回 True 表示成功点击。
    """
    if _click_by_text(driver, entry_text, timeout=12, exact=True):
        logger.info("已点击「%s」", entry_text)
        time.sleep(2.0)
        return True
    if _click_by_text(driver, entry_text, timeout=6):
        logger.info("已点击「%s」（模糊）", entry_text)
        time.sleep(2.0)
        return True
    logger.warning("未找到榜单入口「%s」", entry_text)
    return False


def _navigate_back_to_rank_page(
    driver,
    current_board_entry: str,
    max_backs: int = 5,
) -> bool:
    """
    兜底恢复逻辑：从当前页面返回到榜单列表页。

    场景分析：
    1. 正常情况：播放页 →(1 次 back)→ 榜单列表页
    2. 选集弹窗：播放页 + 弹窗 →(2 次 back)→ 榜单列表页
    3. 误退过多：可能已退到剧场首页或 APP 首页

    恢复策略：
    1. 先尝试 back() 返回（最多 max_backs 次）
    2. 每次 back 后检查：列表页（成功）、剧场首页、APP 首页、退出提示
    3. 如果第一次 back 循环失败，再尝试 back 1-2 次（可能卡在中间页面）
    4. 如果仍在剧场首页或 APP 首页，重新导航：点击"剧场"→"排行榜"→榜单入口

    Args:
        current_board_entry: 当前正在爬的榜单入口文字（如「推荐榜」「热播榜」等）
        max_backs: 最大尝试 back 次数（默认 5 次）

    Returns:
        True 表示成功回到榜单列表页，False 表示恢复失败
    """
    logger.info("开始执行兜底恢复：尝试返回榜单列表页 (当前榜单：%s)", current_board_entry)

    # 策略 1：先尝试用 back 恢复（可能只是在播放页或弹窗）
    for i in range(max_backs):
        try:
            driver.back()
            time.sleep(1.0)
        except Exception as e:
            logger.debug("兜底 back 第%d次失败：%s", i + 1, e)
            continue

        # 检查是否已回到榜单列表页
        if _is_on_list_page(driver):
            logger.info("兜底 back 第%d次成功：已回到榜单列表页", i + 1)
            return True

        # 检查是否误退到了剧场首页
        if _is_on_theater_home_page(driver):
            logger.warning("兜底 back 第%d次发现已退到剧场首页，停止 back", i + 1)
            break

        # 检查是否误退到 APP 首页（有底部导航栏）
        if _is_on_app_home_page(driver):
            logger.warning("兜底 back 第%d次发现已退到 APP 首页，停止 back", i + 1)
            break

        # 检查是否触发了退出提示
        if _is_exit_warning_shown(driver):
            logger.warning("兜底 back 第%d次触发退出提示（已误退到 APP 首页）", i + 1)
            # 注意：此时不应再 back，否则会直接退出 APP
            break

    # 策略 2：如果 back 循环结束仍未回到列表页，再尝试额外 back 1-2 次
    if not _is_on_list_page(driver):
        logger.info("第一次 back 循环结束，尝试额外 back 1-2 次")
        for i in range(2):
            try:
                driver.back()
                time.sleep(1.0)
            except Exception as e:
                logger.debug("额外 back 第%d次失败：%s", i + 1, e)
                continue

            # 检查是否已回到榜单列表页
            if _is_on_list_page(driver):
                logger.info("额外 back 第%d次成功：已回到榜单列表页", i + 1)
                return True

            # 检查是否误退到了剧场首页或 APP 首页
            if _is_on_theater_home_page(driver):
                logger.warning("额外 back 第%d次发现已退到剧场首页", i + 1)
                break

            if _is_on_app_home_page(driver):
                logger.warning("额外 back 第%d次发现已退到 APP 首页", i + 1)
                break

            if _is_exit_warning_shown(driver):
                logger.warning("额外 back 第%d次触发退出提示", i + 1)
                break

    # 策略 3：重新导航到榜单列表页
    # 场景：在剧场首页（有"排行榜"按钮）或 APP 首页（需要先点"剧场"）
    if _is_on_theater_home_page(driver):
        logger.info("当前在剧场首页，重新点击「排行榜」→「%s」", current_board_entry)
        time.sleep(1.0)

        # 点击排行榜入口
        if not _click_by_text(driver, "排行榜", timeout=10):
            logger.error("兜底恢复失败：无法找到「排行榜」入口")
            return False
        time.sleep(1.5)

        # 点击当前榜单入口
        if not _click_by_text(driver, current_board_entry, timeout=10):
            logger.error("兜底恢复失败：无法找到榜单「%s」入口", current_board_entry)
            return False
        time.sleep(1.5)

        # 检查是否成功进入榜单列表页
        if _is_on_list_page(driver):
            logger.info("兜底恢复成功：已重新进入榜单列表页")
            return True
        else:
            logger.warning("兜底恢复警告：点击后未检测到榜单列表页")
            return False

    # 策略 4：如果在 APP 首页，需要先点击"剧场"，再点击"排行榜"
    # APP 首页是播放页，可能会自动播放视频，需要先暂停
    if _is_on_app_home_page(driver):
        logger.info("当前在 APP 首页（播放页），先尝试触发暂停，再点击「剧场」→「排行榜」→「%s」", current_board_entry)
        time.sleep(1.0)

        # 检测是否在播放页（有播放按钮或暂停按钮），如果有则触发暂停
        try:
            tvs = driver.find_elements(AppiumBy.CLASS_NAME, "android.widget.TextView")
            is_playing = False
            for el in tvs:
                t = (el.text or "").strip()
                # 播放页常见特征文字
                if "正在播放" in t or "播放中" in t or "暂停" in t:
                    is_playing = True
                    break
                # 或者检测右侧互动按钮（点赞/评论/转发）
                if "点赞" in t or "评论" in t or "转发" in t or "收藏" in t:
                    is_playing = True
                    break

            if is_playing:
                logger.info("检测到 APP 首页正在播放视频，触发暂停")
                click_pause_on_playback_page(driver)
                time.sleep(1.0)
        except Exception as e:
            logger.debug("APP 首页播放页检测/暂停失败：%s", e)

        # 点击底部导航栏的"剧场"
        if not _click_by_text(driver, "剧场", timeout=10):
            logger.error("兜底恢复失败：无法找到底部导航「剧场」按钮")
            return False
        time.sleep(1.5)

        # 点击排行榜入口
        if not _click_by_text(driver, "排行榜", timeout=10):
            logger.error("兜底恢复失败：无法找到「排行榜」入口")
            return False
        time.sleep(1.5)

        # 点击当前榜单入口
        if not _click_by_text(driver, current_board_entry, timeout=10):
            logger.error("兜底恢复失败：无法找到榜单「%s」入口", current_board_entry)
            return False
        time.sleep(1.5)

        # 检查是否成功进入榜单列表页
        if _is_on_list_page(driver):
            logger.info("兜底恢复成功：已重新进入榜单列表页")
            return True
        else:
            logger.warning("兜底恢复警告：点击后未检测到榜单列表页")
            return False

    logger.warning("兜底恢复失败：所有尝试后仍未回到榜单列表页")
    return False
