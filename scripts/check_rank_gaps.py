#!/usr/bin/env python
"""检查数据库中的排名跳跃问题：同一批次、同榜单、同子榜下，排名是否连续"""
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
    log_file = LOGS_DIR / f"check_rank_gaps_{datetime.now().strftime('%Y%m%d')}.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(log_file, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )


def check_rank_gaps(batch_date: Optional[str] = None):
    """查询排名跳跃问题"""
    logger = logging.getLogger(__name__)
    conn = None
    try:
        conn = get_connection()
        with conn.cursor() as cur:
            # 查询所有批次、榜单、子榜的组合，检查排名连续性
            if batch_date:
                sql = """
                    SELECT
                        `batch_date`,
                        `board_name`,
                        `sub_category`,
                        GROUP_CONCAT(`rank_num` ORDER BY `rank_num`) as ranks,
                        COUNT(*) as cnt,
                        MIN(`rank_num`) as min_rank,
                        MAX(`rank_num`) as max_rank
                    FROM `drama`
                    WHERE `batch_date` = %s
                    GROUP BY `batch_date`, `board_name`, `sub_category`
                    ORDER BY `board_name`, `sub_category`
                """
                cur.execute(sql, (batch_date,))
            else:
                sql = """
                    SELECT
                        `batch_date`,
                        `board_name`,
                        `sub_category`,
                        GROUP_CONCAT(`rank_num` ORDER BY `rank_num`) as ranks,
                        COUNT(*) as cnt,
                        MIN(`rank_num`) as min_rank,
                        MAX(`rank_num`) as max_rank
                    FROM `drama`
                    GROUP BY `batch_date`, `board_name`, `sub_category`
                    ORDER BY `batch_date` DESC, `board_name`, `sub_category`
                """
                cur.execute(sql)
            rows = cur.fetchall()

            issues = []
            for row in rows:
                batch_date = str(row['batch_date'])
                board_name = row['board_name'] or ''
                sub_category = row['sub_category'] or ''
                cnt = row['cnt']
                min_rank = row['min_rank']
                max_rank = row['max_rank']
                ranks_str = row['ranks']

                # 解析排名列表
                ranks = [int(r) for r in ranks_str.split(',')]
                ranks_sorted = sorted(ranks)

                # 检查是否有跳跃
                gaps = []
                for i in range(len(ranks_sorted) - 1):
                    if ranks_sorted[i+1] - ranks_sorted[i] > 1:
                        gaps.append((ranks_sorted[i], ranks_sorted[i+1]))

                if gaps:
                    issues.append({
                        'batch_date': batch_date,
                        'board_name': board_name,
                        'sub_category': sub_category,
                        'cnt': cnt,
                        'min_rank': min_rank,
                        'max_rank': max_rank,
                        'gaps': gaps,
                        'ranks': ranks_sorted
                    })

            if not issues:
                logger.info("未发现排名跳跃问题！所有榜单排名都是连续的。")
                return

            logger.info("发现 %d 组榜单存在排名跳跃：", len(issues))
            logger.info("-" * 140)
            logger.info("%-12s %-15s %-15s %-5s %-12s %s", "批次日期", "榜单", "子榜", "数量", "排名范围", "跳跃点")
            logger.info("-" * 140)

            for issue in issues:
                batch_date = issue['batch_date']
                board_name = (issue['board_name'] or '')[:14]
                sub_category = (issue['sub_category'] or '')[:14]
                cnt = issue['cnt']
                rank_range = f"{issue['min_rank']}-{issue['max_rank']}"
                gaps_str = ', '.join([f"{a}→{b}" for a, b in issue['gaps']])
                logger.info("%-12s %-15s %-15s %-5d %-12s %s", batch_date, board_name, sub_category, cnt, rank_range, gaps_str)

            logger.info("-" * 140)
            logger.info("总计：%d 组榜单存在排名跳跃", len(issues))

            # 返回异常数据数量
            total_abnormal_records = 0
            for issue in issues:
                # 每个跳跃点代表有缺失的记录
                total_abnormal_records += len(issue['gaps'])
            logger.info("异常数据记录数（跳跃点数量）: %d", total_abnormal_records)
            return total_abnormal_records

    except Exception as e:
        logger.exception("查询出错：%s", e)
        return 0
    finally:
        if conn:
            conn.close()


def main():
    parser = argparse.ArgumentParser(description="检查数据库中的排名跳跃问题")
    parser.add_argument(
        "--date",
        type=str,
        default=None,
        help="要检查的日期，格式：YYYY-MM-DD，默认为检查所有日期"
    )
    args = parser.parse_args()

    setup_logging()
    check_rank_gaps(batch_date=args.date)


if __name__ == "__main__":
    main()
