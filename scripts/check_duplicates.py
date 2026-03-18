#!/usr/bin/env python
"""检查数据库中的重复数据：同一批次、同榜单、同子榜、同排名下的重复记录"""
import logging
import sys
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.db import get_connection
from config.settings import LOGS_DIR, MYSQL_DATABASE


def setup_logging():
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    log_file = LOGS_DIR / f"check_duplicates_{datetime.now().strftime('%Y%m%d')}.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(log_file, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )


def check_duplicates(dry_run=True):
    """查询并处理重复数据"""
    logger = logging.getLogger(__name__)
    conn = None
    try:
        conn = get_connection()
        with conn.cursor() as cur:
            # 先查看表结构
            cur.execute("DESCRIBE `drama`")
            cols = cur.fetchall()
            logger.info("drama 表结构：")
            for col in cols:
                logger.info("  %s: %s", col['Field'], col['Type'])

            # 查询重复数据：同一 batch_date, board_name, sub_category, rank_num 下有多条记录
            sql = """
                SELECT
                    `batch_date`,
                    `board_name`,
                    `sub_category`,
                    `rank_num`,
                    COUNT(*) as cnt,
                    GROUP_CONCAT(`id` ORDER BY `created_at` DESC) as ids,
                    GROUP_CONCAT(`drama_title` ORDER BY `created_at` DESC) as titles
                FROM `drama`
                GROUP BY `batch_date`, `board_name`, `sub_category`, `rank_num`
                HAVING COUNT(*) > 1
                ORDER BY `batch_date` DESC, `board_name`, `sub_category`, `rank_num`
            """
            cur.execute(sql)
            rows = cur.fetchall()

            if not rows:
                logger.info("未发现重复数据！")
                return 0

            logger.info("发现 %d 组重复数据：", len(rows))
            logger.info("-" * 120)
            logger.info("%-12s %-15s %-15s %-6s %-6s %s", "批次日期", "榜单", "子榜", "排名", "重复数", "剧名列表")
            logger.info("-" * 120)

            total_deleted = 0
            ids_to_delete = []

            for row in rows:
                batch_date = str(row['batch_date'])
                board_name = (row['board_name'] or '')[:14]
                sub_category = (row['sub_category'] or '')[:14]
                rank_num = str(row['rank_num'] or 'N/A')
                cnt = row['cnt']
                titles = (row['titles'] or '')[:60]
                logger.info("%-12s %-15s %-15s %-6s %-6s %s", batch_date, board_name, sub_category, rank_num, cnt, titles)

                # 解析 ID 列表，保留第一个（最新的），删除其余的
                id_list = row['ids'].split(',')
                ids_to_keep = id_list[0]  # 最新的
                ids_to_remove = id_list[1:]  # 旧的
                ids_to_delete.extend(ids_to_remove)
                total_deleted += len(ids_to_remove)

            logger.info("-" * 100)
            logger.info("总计：%d 组重复数据，拟删除 %d 条旧记录", len(rows), total_deleted)

            if dry_run:
                logger.info("【试跑模式】未实际删除数据，添加 --delete 参数执行删除")
                return 0

            # 执行删除
            logger.info("开始删除 %d 条旧记录...", total_deleted)
            deleted = 0
            for id_to_delete in ids_to_delete:
                cur.execute("DELETE FROM `drama` WHERE `id` = %s", (id_to_delete,))
                deleted += 1
            conn.commit()
            logger.info("已删除 %d 条记录", deleted)

            return deleted

    except Exception as e:
        logger.exception("查询出错：%s", e)
        if conn:
            conn.rollback()
        return 0
    finally:
        if conn:
            conn.close()


if __name__ == "__main__":
    setup_logging()
    logger = logging.getLogger(__name__)
    dry_run = True
    if len(sys.argv) > 1 and sys.argv[1] == "--delete":
        dry_run = False
        logger.info("=== 执行删除操作 ===")

    deleted = check_duplicates(dry_run=dry_run)
    if deleted > 0:
        logger.info("完成！共删除 %d 条重复记录", deleted)
