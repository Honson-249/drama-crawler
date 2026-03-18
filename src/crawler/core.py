"""核心爬虫逻辑：执行榜单爬取"""
import json
import logging
import re
import time
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from appium.webdriver.common.appiumby import AppiumBy
from selenium.common.exceptions import InvalidSessionIdException

from config.settings import (
    APP_PACKAGE,
    BOARD_CONFIGS,
    DATA_DIR,
    DEVICE_ID,
    LOGS_DIR,
    SCROLL_WAIT,
    SKIP_IF_EXISTS,
)
from src.driver import create_driver, quit_driver
from src.parser import (
    click_episode_list_then_synopsis,
    click_pause_on_playback_page,
    extract_ep1_metrics_from_detail_page,
    extract_plot_synopsis_from_detail_page,
    find_list_item_elements,
    is_hot_comment_synopsis,
    parse_list_items_from_elements,
)
from src.db import async_save_to_drama, count_drama_by_sub_category, get_drama_by_title, get_drama_synopsis_tags, get_max_rank_by_sub_category

from .interaction import _scroll_down
from .navigation import _navigate_to_rank_page, _navigate_to_board, _navigate_back_to_rank_page
from .page_detection import _is_on_list_page, _is_on_theater_home_page, _is_exit_warning_shown

logger = logging.getLogger(__name__)


def _collect_one_tab(
    driver,
    category: str,
    tab_text: str,
    top_n: Optional[int],
    board_name: str = "漫剧榜",
    fetch_ep1_for_first: bool = False,
    fetch_ep1_for_all: bool = False,
    dump_raw_to_dir: Optional[Path] = None,
    heat_pattern=None,
    batch_date: Optional[date] = None,
) -> List[Dict[str, Any]]:
    """
    top_n=None 时爬取当前 Tab 全部内容，直到出现「已显示全部内容」或连续多屏无新增。
    top_n=N   时最多爬取 N 条后停止。
    tab_text 为空字符串时跳过 Tab 点击（无子榜的榜单直接爬当前页）。
    """
    from .interaction import _click_by_text

    # 点击子榜 Tab（有子榜时才需要点击）
    if tab_text:
        if _click_by_text(driver, tab_text, timeout=10, exact=True):
            logger.info("已点击「%s」，进入 %s 子榜", tab_text, category)
        elif _click_by_text(driver, tab_text, timeout=6):
            logger.info("已点击「%s」，进入 %s 子榜", tab_text, category)
        else:
            logger.warning("切换 Tab '%s' 失败，继续尝试解析当前页", tab_text)
    else:
        logger.info("无子榜 Tab，直接解析当前页（%s）", category)
    time.sleep(SCROLL_WAIT * 2)

    def _rank_key(p):
        try:
            return int((p[1].get("rank") or "999"))
        except (ValueError, TypeError):
            return 999

    # rank 在同一个排行榜中是唯一的，用 rank 做唯一标识
    seen_rank: set = set()
    result: List[Dict[str, Any]] = []
    max_scrolls = 500          # 兜底上限；正常走触底检测或 top_n 提前结束
    scroll_count = 0
    no_new_count = 0           # 连续无新增条目的滚动次数（触底辅助判断）
    MAX_NO_NEW = 4             # 连续 4 次无新增 + 无「加载中」= 认为到底
    is_first_screen = True
    batch_date = batch_date or date.today()
    _pending_save_threads: List = []   # 追踪异步写库线程，收尾时 join

    # 查询数据库中已存在的最大 rank，用于跳过已爬取的条目
    existing_max_rank = get_max_rank_by_sub_category(batch_date, board_name, category)
    skip_rank = existing_max_rank > 0
    if skip_rank:
        logger.info("数据库已有最大 rank=%d，将跳过前 %d 条", existing_max_rank, existing_max_rank)
    else:
        logger.info("数据库中无数据（max_rank=0），不跳过")

    t_tab_start = time.perf_counter()
    while scroll_count < max_scrolls:
        if top_n is not None and len(result) >= top_n:
            break

        try:
            elements = find_list_item_elements(driver, heat_pattern)
        except InvalidSessionIdException:
            logger.error("Appium session 已断开（find_list_item_elements），保存已收集的 %d 条后退出", len(result))
            break
        if not elements:
            # 无列表元素时检查是否已触底
            from .page_detection import _check_list_end
            try:
                is_end, is_loading = _check_list_end(driver)
            except InvalidSessionIdException:
                logger.error("Appium session 已断开（_check_list_end），保存已收集的 %d 条后退出", len(result))
                break
            if is_end:
                logger.info("检测到「已显示全部内容」（无元素），爬取完毕，共 %d 条", len(result))
                break
            try:
                _scroll_down(driver, DEVICE_ID)
            except InvalidSessionIdException:
                logger.error("Appium session 已断开（空屏滚动），保存已收集的 %d 条后退出", len(result))
                break
            scroll_count += 1
            continue

        # 解析当前屏所有条目
        if is_first_screen and dump_raw_to_dir:
            pairs, raw_debug = parse_list_items_from_elements(
                elements, category, return_raw_debug=True, heat_pattern=heat_pattern
            )
            dump_raw_to_dir.mkdir(parents=True, exist_ok=True)
            out = dump_raw_to_dir / f"manju_rank_raw_debug_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            with open(out, "w", encoding="utf-8") as f:
                json.dump(raw_debug, f, ensure_ascii=False, indent=2)
            logger.info("已写入待解析原始内容：%s", out)
        else:
            pairs = parse_list_items_from_elements(elements, category, heat_pattern=heat_pattern)
        is_first_screen = False

        pairs.sort(key=_rank_key)

        # 本屏新增条目
        new_pairs = []
        skipped_count = 0  # 本屏跳过的条目数（因 skip_rank）
        for el, r in pairs:
            rank = (r.get("rank") or "").strip()
            title = (r.get("title") or r.get("drama_title") or "").strip()
            heat = (r.get("heat") or "").strip()
            # 同一榜单 rank 唯一，用 rank 去重
            if rank and rank in seen_rank:
                logger.debug("rank 去重跳过：rank=%s title=%s", rank, title[:30])
                continue
            # 跳过数据库中已存在的 rank（只跳过，不添加到 result）
            if skip_rank and rank.isdigit() and int(rank) <= existing_max_rank:
                logger.debug("rank=%s 数据库已有，跳过", rank)
                skipped_count += 1
                continue
            if rank:
                seen_rank.add(rank)
            result.append(r)
            new_pairs.append((el, r))
            logger.info("获取排名 %s: title=%s heat=%s",
                        rank, title[:32] if title else "", heat)
            if top_n is not None and len(result) >= top_n:
                break

        logger.info("本屏新增 %d 条，累计 %d 条 (跳过 %d 条)", len(new_pairs), len(result), skipped_count)

        # 对本屏新增条目立即抓 ep1（条目当前都在屏幕上，可直接点击）
        if fetch_ep1_for_all or fetch_ep1_for_first:
            for el, r in new_pairs:
                rank = r.get("rank") or ""
                # fetch_ep1_for_first 时只处理 rank=1；fetch_ep1_for_all 时全部处理
                if fetch_ep1_for_first and not fetch_ep1_for_all and rank != "1":
                    continue

                drama_title = r.get("drama_title") or r.get("title") or ""

                # 检查 1：当天批次是否有完整数据（完全跳过）
                cached_today = get_drama_by_title(drama_title, batch_date, board_name) if drama_title else None
                has_complete_today = (
                    cached_today and
                    cached_today.get("ep1_collect_count") is not None and
                    cached_today.get("ep1_comment_count") is not None and
                    cached_today.get("ep1_like_count") is not None and
                    cached_today.get("ep1_share_count") is not None and
                    cached_today.get("synopsis") and
                    cached_today.get("tags")
                )
                if cached_today and has_complete_today:
                    # 直接复用数据库中的数据，跳过进入播放页
                    logger.info("rank=%s 当天批次已有完整数据，完全跳过：%s", rank, drama_title[:30])
                    r["synopsis"] = cached_today["synopsis"]
                    r["tags"] = cached_today["tags"]
                    r["ep1_collect_count"] = cached_today["ep1_collect_count"]
                    r["ep1_comment_count"] = cached_today["ep1_comment_count"]
                    r["ep1_like_count"] = cached_today["ep1_like_count"]
                    r["ep1_share_count"] = cached_today["ep1_share_count"]
                    continue

                # 检查 2：任意日期是否有 synopsis+tags（跳过"选集"操作）
                synopsis_tags_cached = get_drama_synopsis_tags(drama_title) if drama_title else None
                has_synopsis_tags = (
                    synopsis_tags_cached and
                    synopsis_tags_cached.get("synopsis") and
                    synopsis_tags_cached.get("tags")
                )

                # 检查 3：当天批次是否有 ep1 数据（复用 cached_today，避免重复查库）
                has_ep1_today = (
                    cached_today and
                    cached_today.get("ep1_collect_count") is not None and
                    cached_today.get("ep1_comment_count") is not None and
                    cached_today.get("ep1_like_count") is not None and
                    cached_today.get("ep1_share_count") is not None
                )

                # 如果 synopsis+tags 和 ep1 都有，完全跳过
                if has_synopsis_tags and has_ep1_today:
                    logger.info("rank=%s 数据库已有 synopsis+tags 和当天 ep1，完全跳过：%s", rank, drama_title[:30])
                    r["synopsis"] = synopsis_tags_cached["synopsis"]
                    r["tags"] = synopsis_tags_cached["tags"]
                    r["ep1_collect_count"] = cached_today["ep1_collect_count"]
                    r["ep1_comment_count"] = cached_today["ep1_comment_count"]
                    r["ep1_like_count"] = cached_today["ep1_like_count"]
                    r["ep1_share_count"] = cached_today["ep1_share_count"]
                    continue

                # 标记是否需要执行"选集→简介"操作
                skip_synopsis_operation = has_synopsis_tags

                t_ep1 = time.perf_counter()
                entered_synopsis_page = False
                clicked_title = False

                # 进入播放页抓取 ep1 数据（如果没有缓存）
                # 注意：即使 ep1 有缓存，但如果需要获取 synopsis，也必须进入播放页才能点击"选集"
                need_enter_play_page = not has_ep1_today or not has_synopsis_tags

                if need_enter_play_page:
                    try:
                        el.click()
                        # 等播放页完全加载并开始播放（clickGesture 立即返回，导航需 1-2s）
                        time.sleep(3.0)
                        click_pause_on_playback_page(driver)
                        # 暂停后 DOM 迅速稳定，1s 足够数值渲染
                        time.sleep(1.0)
                        ep1 = extract_ep1_metrics_from_detail_page(driver)
                        r.update(ep1)
                        logger.info("[耗时] rank=%s ep1 抓取：%.2fs collect=%s",
                                    rank, time.perf_counter() - t_ep1, r.get("ep1_collect_count"))
                    except InvalidSessionIdException:
                        logger.error("Appium session 已断开（ep1 抓取 rank=%s），保存已收集的 %d 条后退出", rank, len(result))
                        raise  # 向外抛，由主循环捕获
                    except Exception as e:
                        logger.warning("rank=%s 进入详情页失败：%s", rank, e)

                # 如果需要获取 synopsis+tags（之前没有缓存），执行"选集→简介"操作
                if not skip_synopsis_operation:
                    cur_syn = (r.get("synopsis") or "").strip()
                    need_syn = not cur_syn or is_hot_comment_synopsis(cur_syn)
                    logger.info("rank=%s synopsis 检查：cur_syn=%r need_synopsis_page=%s",
                                rank, cur_syn[:30] if cur_syn else "", need_syn)
                    try:
                        clicked = click_episode_list_then_synopsis(driver)
                        logger.info("rank=%s click_episode_list_then_synopsis => %s", rank, clicked)
                        if clicked:
                            clicked_title = True
                            plot, on_synopsis_page, tags = extract_plot_synopsis_from_detail_page(driver)
                            entered_synopsis_page = on_synopsis_page
                            if not on_synopsis_page:
                                logger.warning("rank=%s 判断为未成功进入简介 Tab，back 逻辑已兜底", rank)
                            else:
                                if plot:
                                    r["synopsis"] = plot
                                    logger.info("rank=%s 补抓剧情简介：%s 字", rank, len(plot))
                                else:
                                    logger.warning("rank=%s 进入简介 Tab 但未抓到文本", rank)
                                if tags:
                                    r["tags"] = tags
                                    logger.info("rank=%s 抓到标签：%s", rank, tags)
                    except Exception as e:
                        logger.warning("详情页补抓剧情简介失败 rank=%s: %s", rank, e)
                else:
                    # 从数据库复制 synopsis 和 tags
                    if has_synopsis_tags:
                        r["synopsis"] = synopsis_tags_cached["synopsis"]
                        r["tags"] = synopsis_tags_cached["tags"]
                        logger.info("rank=%s 数据库已有 synopsis 和 tags，跳过选集操作：%s", rank, drama_title[:30])

                # 退出逻辑：根据是否进入播放页和简介 Tab 决定 back 次数
                # 只有实际进入了播放页才需要 back
                if has_ep1_today and has_synopsis_tags:
                    # 完全跳过，无需 back
                    logger.debug("rank=%s 数据已全部缓存，无需 back", rank)
                elif not need_enter_play_page:
                    # 没有进入播放页，无需 back
                    logger.debug("rank=%s 未进入播放页，无需 back", rank)
                else:
                    # 进入了播放页，需要 back 返回列表页
                    # 先检查当前是否还在列表页（可能点击未成功，实际并未进入播放页）
                    if _is_on_list_page(driver):
                        logger.debug("rank=%s 当前已在列表页，无需 back", rank)
                    else:
                        need_double_back = entered_synopsis_page or clicked_title
                        steps = 2 if need_double_back else 1
                        back_failed = False

                        for step_i in range(steps):
                            try:
                                driver.back()
                            except Exception as e:
                                logger.warning("rank=%s back 第%d次失败：%s", rank, step_i + 1, e)
                                back_failed = True
                                break
                            time.sleep(1.0)

                            if _is_on_list_page(driver):
                                logger.debug("rank=%s 第%d次 back 后已回到列表页", rank, step_i + 1)
                                time.sleep(max(0.0, SCROLL_WAIT - 1.0))
                                break

                            # 检查是否误退到了剧场首页
                            if _is_on_theater_home_page(driver):
                                logger.warning("rank=%s 第%d次 back 后发现已退到剧场首页", rank, step_i + 1)
                                back_failed = True
                                break

                            # 检查是否触发了退出提示
                            if _is_exit_warning_shown(driver):
                                logger.warning("rank=%s 第%d次 back 后触发退出提示（已误退到 APP 首页）", rank, step_i + 1)
                                # 注意：此时不应再 back，否则会直接退出 APP
                                # 直接标记失败，由后续兜底逻辑重新导航
                                back_failed = True
                                break

                            logger.debug("rank=%s 第%d次 back 后未在列表页，继续 back", rank, step_i + 1)

                        # 如果 back 失败或仍未回到列表页，执行兜底恢复
                        if back_failed or not _is_on_list_page(driver):
                            logger.warning("rank=%s back 未能回到列表页，执行兜底恢复逻辑", rank)
                            recovered = _navigate_back_to_rank_page(driver, board_name)
                            if not recovered:
                                logger.error("rank=%s 兜底恢复失败，放弃并继续爬取", rank)
                if top_n is not None and len(result) >= top_n and rank == str(top_n):
                    break

        # ── 每屏处理完毕后异步落库 ────────────────────────────────────────────
        # new_pairs 中的条目此时已经过 ep1/synopsis 补抓，数据最完整。
        # 使用后台线程写库，不阻塞滚动主流程。
        # 注意：写库必须在 top_n break 之前执行，否则最后一屏数据会丢失。
        if new_pairs:
            rows_to_save = [r for _, r in new_pairs]
            t = async_save_to_drama(rows_to_save, category, batch_date, board_name=board_name)
            _pending_save_threads.append(t)
            logger.info("已触发异步写库，本屏 %d 条 → drama [%s/%s]", len(rows_to_save), board_name, category)

        if top_n is not None and len(result) >= top_n:
            break

        # ── 触底检测（在滚动前执行，确保最后一屏条目已被收集）─────────────────
        from .page_detection import _check_list_end
        is_end, is_loading = _check_list_end(driver)
        if is_end:
            logger.info("检测到「已显示全部内容」，爬取完毕，共 %d 条", len(result))
            break

        # 连续无新增辅助判断：排除「加载中」后才计数
        # 注意：如果 skipped_count > 0，说明是因为 skip_rank 导致的"假无新增"，不计数
        if not new_pairs:
            if not is_loading:
                if skipped_count > 0:
                    # 是因为 skip_rank 导致的"假无新增"，继续滚动
                    logger.debug("因 skip_rank 跳过 %d 条，继续滚动", skipped_count)
                else:
                    no_new_count += 1
                    if no_new_count >= MAX_NO_NEW:
                        logger.info(
                            "连续 %d 屏无新增条目且无加载中，判定已到底部，共 %d 条",
                            no_new_count, len(result),
                        )
                        break
            else:
                logger.debug("无新增但检测到「加载中」，继续等待 (no_new_count=%d)", no_new_count)
        else:
            no_new_count = 0

        try:
            _scroll_down(driver, DEVICE_ID)
        except InvalidSessionIdException:
            logger.error("Appium session 已断开（滚动时），保存已收集的 %d 条后退出", len(result))
            break
        scroll_count += 1
        if scroll_count % 10 == 0:
            logger.info("scroll_count=%d/%d 累计=%d", scroll_count, max_scrolls, len(result))

    if scroll_count >= max_scrolls:
        logger.warning("已达最大滚动次数 %d，强制结束（累计 %d 条）", max_scrolls, len(result))

    # 按收集顺序取前 top_n 条，赋展示用 rank（top_n=None 时保留全部）
    if top_n is not None:
        result = result[:top_n]
    for i, r in enumerate(result, start=1):
        r["rank"] = str(i)

    # ── 等待所有异步写库线程完成 ─────────────────────────────────────────────
    pending = [t for t in _pending_save_threads if t.is_alive()]
    if pending:
        logger.info("等待 %d 个异步写库线程完成...", len(pending))
        for t in pending:
            t.join(timeout=30)
            if t.is_alive():
                logger.warning("写库线程 %s 超时（30s），已放弃等待", t.name)
    logger.info("所有写库线程已完成，drama 落库结束")

    logger.info("[耗时] 爬取榜单 %s: %.2fs", category, time.perf_counter() - t_tab_start)
    return result


def run_crawler(
    top_n: Optional[int] = None,
    fetch_ep1_for_all: bool = True,
    board_configs: Optional[List[Dict]] = None,
    dump_raw_to_dir: Optional[Path] = None,
    batch_date: Optional[date] = None,
) -> Dict[str, Any]:
    """
    按 board_configs（默认使用 settings.BOARD_CONFIGS）逐榜爬取。

    batch_date: 批次日期，用于数据库去重查询（默认今天）

    board_configs 每项格式：
        board_name : str   写入数据库的榜单名称
        entry_text : str   排行榜页面上的入口文字
        sub_tabs   : list  [(sub_category, tab_text), ...]；空列表表示无子榜
        fetch_ep1  : bool  是否进详情页抓 ep1 四项指标

    返回 {board_name: {sub_category: [rows]}} 嵌套字典。
    数据同时通过异步线程写入 MySQL（drama / drama_ep 表）。
    """
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    LOGS_DIR.mkdir(parents=True, exist_ok=True)

    configs = board_configs if board_configs is not None else BOARD_CONFIGS
    all_data: Dict[str, Dict[str, List]] = {}
    driver = None
    batch_date = batch_date or date.today()

    try:
        t0 = time.perf_counter()
        # 尝试创建 driver，如果失败则重启 UiAutomator2 后重试
        max_retries = 2
        for attempt in range(max_retries):
            try:
                driver = create_driver(restart_uiautomator=(attempt > 0))
                break
            except Exception as e:
                if attempt == max_retries - 1:
                    raise
                logger.warning("创建 Driver 失败 (%s)，重启 UiAutomator2 后重试...", e)
                time.sleep(3)
        logger.info("Driver 已创建，等待界面稳定")
        time.sleep(1.5)

        # 切到红果短剧
        try:
            driver.press_keycode(3)
            time.sleep(0.3)
            driver.activate_app(APP_PACKAGE)
            logger.info("已切到红果短剧")
        except Exception as e:
            logger.debug("切到红果短剧时忽略：%s", e)
        time.sleep(2)
        logger.info("[耗时] 启动 APP: %.2fs", time.perf_counter() - t0)

        # 进入排行榜页
        _navigate_to_rank_page(driver)

        for cfg in configs:
            board_name  = cfg["board_name"]
            entry_text  = cfg["entry_text"]
            sub_tabs    = cfg.get("sub_tabs", [])
            do_ep1      = cfg.get("fetch_ep1", True) and fetch_ep1_for_all
            heat_pat    = cfg.get("heat_pattern")  # 获取热度模式
            # 编译正则表达式（若配置中存在）
            compiled_pattern = re.compile(heat_pat) if heat_pat else None

            logger.info("══ 开始爬取榜单：%s ══", board_name)
            all_data[board_name] = {}

            # 点击榜单入口（从排行榜页进入具体榜单）
            if not _navigate_to_board(driver, entry_text):
                logger.warning("跳过榜单 %s（入口未找到）", board_name)
                continue

            # 确定要爬的子榜列表
            if sub_tabs:
                tabs_to_crawl = sub_tabs  # [(sub_category, tab_text), ...] 或 [(sub_category, tab_text, heat_pattern), ...]
            else:
                # 无子榜：用 board_name 作为唯一 sub_category，tab_text 为空（不点击 Tab）
                tabs_to_crawl = [(board_name, "")]

            for tab_item in tabs_to_crawl:
                # 支持 2 元组 (sub_category, tab_text) 和 3 元组 (sub_category, tab_text, heat_pattern)
                if len(tab_item) == 3:
                    sub_category, tab_text, sub_heat_pat = tab_item
                    # 编译子榜专属热度模式
                    tab_compiled_pattern = re.compile(sub_heat_pat) if sub_heat_pat else compiled_pattern
                else:
                    sub_category, tab_text = tab_item
                    tab_compiled_pattern = compiled_pattern

                key = f"{board_name}/{sub_category}"
                # 检查数据库是否已有足够数据（超过 SKIP_IF_EXISTS 条则跳过）
                existing_count = count_drama_by_sub_category(batch_date, board_name, sub_category)
                if existing_count >= SKIP_IF_EXISTS:
                    logger.info("数据库已有 %s/%s 数据 %d 条（>= %d），跳过爬取", board_name, sub_category, existing_count, SKIP_IF_EXISTS)
                    all_data[board_name][sub_category] = []
                    continue
                logger.info("数据库已有 %s/%s 数据 %d 条，开始爬取...", board_name, sub_category, existing_count)
                logger.info("── 开始爬取子榜：%s", key)
                try:
                    items = _collect_one_tab(
                        driver,
                        category=sub_category,
                        tab_text=tab_text,
                        top_n=top_n,
                        board_name=board_name,
                        fetch_ep1_for_all=do_ep1,
                        dump_raw_to_dir=dump_raw_to_dir,
                        heat_pattern=tab_compiled_pattern,
                        batch_date=batch_date,
                    )
                    all_data[board_name][sub_category] = items
                    logger.info("子榜 %s 共 %d 条", key, len(items))
                except InvalidSessionIdException as e:
                    logger.error("子榜 %s Appium session 断开：%s", key, e)
                    if sub_category not in all_data[board_name]:
                        all_data[board_name][sub_category] = []
                    # session 断开后无法继续，退出整个爬取
                    return all_data
                except Exception as e:
                    logger.exception("子榜 %s 异常：%s", key, e)
                    all_data[board_name][sub_category] = []

    finally:
        # 爬取结束后回退一步，回到剧场页
        if driver:
            try:
                driver.back()
                time.sleep(1.0)
                logger.info("已回退到剧场页")
            except Exception as e:
                logger.debug("回退失败 (忽略): %s", e)
        quit_driver(driver)

    return all_data
