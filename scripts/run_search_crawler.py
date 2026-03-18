# 搜索短剧爬虫入口：搜索指定短剧，爬取全部剧集四项指标，写入 search_drama / search_drama_ep 表
# 用法：
#   python scripts/run_search_crawler.py --query "此生不遇"
#   python scripts/run_search_crawler.py --query "此生不遇" --batch-date 2026-03-16
import argparse
import json
import logging
import sys
from datetime import date, datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from config.settings import LOGS_DIR
from src.search_crawler import run_search_crawler


def setup_logging():
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    log_file = LOGS_DIR / f"search_crawler_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(log_file, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )
    return log_file


def main():
    parser = argparse.ArgumentParser(
        description="红果短剧搜索爬虫：搜索指定短剧，爬取全部剧集的四项指标（收藏/评论/点赞/转发）"
    )
    parser.add_argument(
        "--query",
        type=str,
        required=True,
        help="要搜索的短剧名称，支持模糊匹配，如「此生不遇」",
    )
    parser.add_argument(
        "--batch-date",
        type=str,
        default=None,
        help="批次日期，格式 YYYY-MM-DD，默认今天",
    )
    args = parser.parse_args()

    log_file = setup_logging()
    logger = logging.getLogger(__name__)
    logger.info("日志文件：%s", log_file)
    logger.info("搜索短剧：%s", args.query)

    # 解析批次日期
    batch_date = None
    if args.batch_date:
        try:
            batch_date = date.fromisoformat(args.batch_date)
            logger.info("批次日期：%s", batch_date)
        except ValueError:
            logger.error("批次日期格式错误，应为 YYYY-MM-DD，收到：%s", args.batch_date)
            sys.exit(1)

    try:
        result = run_search_crawler(query=args.query, batch_date=batch_date)

        if "error" in result:
            logger.error("爬取失败：%s", result["error"])
            sys.exit(1)

        episodes = result.get("episodes", [])
        logger.info(
            "爬取完成：短剧「%s」共 %d 集，search_drama_id=%s，热度=%s",
            result.get("drama_title"),
            len(episodes),
            result.get("search_drama_id"),
            result.get("heat_value_raw"),
        )

        # 打印各集数据摘要
        logger.info("各集指标摘要：")
        for ep in sorted(episodes, key=lambda e: e.get("ep_no", 0)):
            logger.info(
                "  第 %2d 集：收藏=%s  评论=%s  点赞=%s  转发=%s",
                ep.get("ep_no"),
                ep.get("collect_count"),
                ep.get("comment_count"),
                ep.get("like_count"),
                ep.get("share_count"),
            )

        # 将结果输出为 JSON 文件（便于后续分析）
        from config.settings import DATA_DIR
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        safe_title = re.sub(r'[\\/:*?"<>|]', "_", result.get("drama_title", args.query))
        date_str = (batch_date or date.today()).strftime("%Y%m%d")
        out_path = DATA_DIR / f"search_{safe_title}_{date_str}.json"
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2, default=str)
        logger.info("结果已保存至：%s", out_path)

    except Exception as e:
        logger.exception("爬虫异常：%s", e)
        sys.exit(1)


if __name__ == "__main__":
    import re
    main()
