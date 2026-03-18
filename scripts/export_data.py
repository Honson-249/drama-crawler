# 导出数据为 CSV：支持指定日期
import argparse
import csv
import logging
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

# 将项目根目录加入 path，便于 import config
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from config.settings import DATA_DIR, MYSQL_DATABASE, MYSQL_HOST, MYSQL_PORT, MYSQL_USER, MYSQL_PASSWORD
from src.db import get_connection

# CSV 输出字段（与 SELECT 字段一致）
CSV_FIELDNAMES = [
    "id", "batch_date", "board_name", "sub_category", "rank_num", "drama_title",
    "metric_name", "metric_value_raw", "metric_value", "synopsis",
    "ep1_collect_count", "ep1_comment_count", "ep1_like_count", "ep1_share_count",
    "tags"
]

QUERY_SQL = """
SELECT id, batch_date, board_name, sub_category, rank_num, drama_title,
       metric_name, metric_value_raw, metric_value, synopsis,
       ep1_collect_count, ep1_comment_count, ep1_like_count, ep1_share_count,
       tags
FROM drama
WHERE batch_date = %s
ORDER BY board_name, sub_category, rank_num
"""


def setup_logging():
    """配置日志输出"""
    log_file = DATA_DIR / f"export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(log_file, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )
    return log_file


def export_to_csv(
    batch_date: date,
    output_file: Optional[Path] = None,
) -> int:
    """
    导出指定日期的数据为 CSV 文件。

    Args:
        batch_date: 要导出的日期
        output_file: 输出文件路径，默认在 data 目录下

    Returns:
        导出的行数
    """
    logger = logging.getLogger(__name__)

    # 默认输出路径
    if output_file is None:
        output_file = DATA_DIR / f"drama_{batch_date.isoformat()}.csv"

    conn = None
    row_count = 0

    try:
        conn = get_connection()
        with conn.cursor() as cur:
            cur.execute(QUERY_SQL, (batch_date,))
            rows: List[Dict[str, Any]] = cur.fetchall()

        if not rows:
            logger.warning("未找到日期 %s 的数据", batch_date.isoformat())
            return 0

        # 写入 CSV
        with open(output_file, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=CSV_FIELDNAMES)
            writer.writeheader()
            for row in rows:
                # date 类型转为字符串
                if "batch_date" in row and isinstance(row["batch_date"], date):
                    row["batch_date"] = row["batch_date"].isoformat()
                writer.writerow(row)
                row_count += 1

        logger.info("导出完成：共 %d 行数据 -> %s", row_count, output_file)
        return row_count

    except Exception as e:
        logger.exception("导出失败：%s", e)
        raise
    finally:
        if conn:
            conn.close()


def main():
    parser = argparse.ArgumentParser(
        description="导出 drama 表数据为 CSV 文件"
    )
    parser.add_argument(
        "--date",
        type=str,
        default=None,
        help="要导出的日期，格式：YYYY-MM-DD，默认为今天"
    )
    parser.add_argument(
        "--output", "-o",
        type=str,
        default=None,
        help="输出文件路径，默认在 data/drama_YYYY-MM-DD.csv"
    )
    args = parser.parse_args()

    log_file = setup_logging()
    logger = logging.getLogger(__name__)
    logger.info("日志文件：%s", log_file)

    # 解析日期
    if args.date:
        try:
            batch_date = datetime.strptime(args.date, "%Y-%m-%d").date()
        except ValueError:
            logger.error("日期格式错误，请使用 YYYY-MM-DD 格式，如：2026-03-16")
            sys.exit(1)
    else:
        batch_date = date.today()
        logger.info("未指定日期，默认使用今天：%s", batch_date)

    # 输出文件路径
    output_file = None
    if args.output:
        output_file = Path(args.output)

    try:
        count = export_to_csv(batch_date, output_file)
        logger.info("导出完成，共 %d 行", count)
    except Exception as e:
        logger.exception("导出异常：%s", e)
        sys.exit(1)


if __name__ == "__main__":
    main()
