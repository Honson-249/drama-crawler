#!/usr/bin/env python
"""修复排名跳跃问题：同一批次、同榜单、同子榜下，将排名重新顺延为连续"""
import argparse
import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.db import get_connection
from config.settings import LOGS_DIR, MYSQL_DATABASE


def setup_logging():
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    log_file = LOGS_DIR / f"fix_rank_gaps_{datetime.now().strftime('%Y%m%d')}.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(log_file, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )


def fix_rank_gaps(dry_run=True, batch_date: Optional[str] = None):
    """修复排名跳跃问题"""
    logger = logging.getLogger(__name__)
    conn = None
    try:
        conn = get_connection()
        conn.autocommit = False  # 开启事务
        with conn.cursor() as cur:
            # 按 batch_date, board_name, sub_category 分组查询
            if batch_date:
                sql = """
                    SELECT
                        `id`,
                        `batch_date`,
                        `board_name`,
                        `sub_category`,
                        `rank_num`,
                        `drama_title`
                    FROM `drama`
                    WHERE `batch_date` = %s
                    ORDER BY `batch_date`, `board_name`, `sub_category`, `rank_num`
                """
                cur.execute(sql, (batch_date,))
            else:
                sql = """
                    SELECT
                        `id`,
                        `batch_date`,
                        `board_name`,
                        `sub_category`,
                        `rank_num`,
                        `drama_title`
                    FROM `drama`
                    ORDER BY `batch_date`, `board_name`, `sub_category`, `rank_num`
                """
                cur.execute(sql)
            rows = cur.fetchall()

            # 按 batch_date, board_name, sub_category 分组
            groups = {}
            for row in rows:
                key = (row['batch_date'], row['board_name'], row['sub_category'])
                if key not in groups:
                    groups[key] = []
                groups[key].append(row)

            updates = []
            total_fixed = 0

            for key, items in groups.items():
                batch_date, board_name, sub_category = key

                # 按当前 rank_num 排序
                items_sorted = sorted(items, key=lambda x: x['rank_num'])

                # 检查是否需要修复
                needs_fix = False
                for i, item in enumerate(items_sorted):
                    expected_rank = i + 1
                    if item['rank_num'] != expected_rank:
                        needs_fix = True
                        break

                if not needs_fix:
                    continue

                # 生成更新语句
                for i, item in enumerate(items_sorted):
                    expected_rank = i + 1
                    if item['rank_num'] != expected_rank:
                        updates.append({
                            'id': item['id'],
                            'old_rank': item['rank_num'],
                            'new_rank': expected_rank,
                            'drama_title': item['drama_title'],
                            'batch_date': batch_date,
                            'board_name': board_name,
                            'sub_category': sub_category
                        })
                        total_fixed += 1

            if not updates:
                logger.info("所有榜单排名已经是连续的，无需修复。")
                return 0

            groups_needing_fix = 0
            for g in groups.values():
                items_sorted = sorted(g, key=lambda x: x['rank_num'])
                if any(i['rank_num'] != idx+1 for idx, i in enumerate(items_sorted)):
                    groups_needing_fix += 1
            logger.info("发现 %d 组榜单，其中需要修复的有 %d 组", len(groups), groups_needing_fix)
            logger.info("拟更新 %d 条记录的排名：", total_fixed)
            logger.info("-" * 140)
            logger.info("%-12s %-15s %-15s %-10s %-8s %-8s %s", "批次日期", "榜单", "子榜", "ID", "原排名", "新排名", "剧名")
            logger.info("-" * 140)

            for upd in updates[:50]:  # 只显示前 50 条
                logger.info("%-12s %-15s %-15s %-10d %-8d %-8d %s", upd['batch_date'], upd['board_name'][:14] if upd['board_name'] else '', upd['sub_category'][:14] if upd['sub_category'] else '', upd['id'], upd['old_rank'], upd['new_rank'], upd['drama_title'][:30] if upd['drama_title'] else '')

            if len(updates) > 50:
                logger.info("... 还有 %d 条未显示", len(updates) - 50)

            logger.info("-" * 140)
            logger.info("总计：%d 条记录需要更新排名", total_fixed)

            if dry_run:
                logger.info("【试跑模式】未实际更新数据，添加 --fix 参数执行更新")
                return 0

            # 执行更新
            logger.info("开始更新 %d 条记录的排名...", total_fixed)
            update_sql = "UPDATE `drama` SET `rank_num` = %s WHERE `id` = %s"
            for upd in updates:
                cur.execute(update_sql, (upd['new_rank'], upd['id']))

            conn.commit()
            logger.info("已完成 %d 条记录的排名修复", total_fixed)

            return total_fixed

    except Exception as e:
        logger.exception("修复出错：%s", e)
        if conn:
            conn.rollback()
        return 0
    finally:
        if conn:
            conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="修复排名跳跃问题")
    parser.add_argument(
        "--date",
        type=str,
        default=None,
        help="要修复的日期，格式：YYYY-MM-DD，默认为修复所有日期"
    )
    parser.add_argument(
        "--fix",
        action="store_true",
        help="执行修复操作（默认为试跑模式）"
    )
    args = parser.parse_args()

    setup_logging()
    if args.fix:
        logger = logging.getLogger(__name__)
        logger.info("=== 执行修复操作 ===")

    fixed = fix_rank_gaps(dry_run=not args.fix, batch_date=args.date)
    if fixed > 0:
        logger = logging.getLogger(__name__)
        logger.info("完成！共修复 %d 条记录的排名", fixed)
