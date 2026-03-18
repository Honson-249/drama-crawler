# 爬虫入口：配置日志、调用 crawler、保存结果，支持简单命令行参数
import argparse
import logging
import sys
from datetime import datetime
from pathlib import Path

# 将项目根目录加入 path，便于 import config 与 src
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from config.settings import APPIUM_SERVER_URL, LOGS_DIR, TOP_N
from src.crawler import run_crawler, run_crawler_dry_run, save_results


def setup_logging():
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    log_file = LOGS_DIR / f"crawler_{datetime.now().strftime('%Y%m%d')}.log"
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
    parser = argparse.ArgumentParser(description="红果短剧漫剧榜爬虫（推荐/热播/新剧 各 TOP N）")
    parser.add_argument(
        "--top",
        type=int,
        default=TOP_N,
        help=f"每榜目标条数，默认 {TOP_N}",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="试跑模式：不连接 Appium，生成示例 CSV 用于验证流程",
    )
    args = parser.parse_args()

    log_file = setup_logging()
    logger = logging.getLogger(__name__)
    logger.info("日志文件：%s", log_file)

    try:
        if args.dry_run:
            logger.info("试跑模式：不连接设备，生成示例数据")
            data = run_crawler_dry_run(top_n=args.top)
        else:
            # 等待 Appium 就绪（最多 90 秒）
            import time
            import urllib.request
            import urllib.error
            status_url = f"{APPIUM_SERVER_URL.rstrip('/')}/status"
            for elapsed in range(0, 90, 5):
                try:
                    req = urllib.request.Request(status_url, method="GET")
                    with urllib.request.urlopen(req, timeout=5):
                        logger.info("Appium 已就绪")
                        break
                except (urllib.error.URLError, OSError):
                    if elapsed == 0:
                        logger.info("等待 Appium 启动...")
                    time.sleep(5)
            else:
                raise RuntimeError("Appium 未在 90 秒内就绪，请先在本机运行 npx appium")
            data = run_crawler(top_n=args.top)
        paths = save_results(data)
        logger.info("完成，输出文件：%s", paths)
    except Exception as e:
        logger.exception("爬虫异常：%s", e)
        sys.exit(1)


if __name__ == "__main__":
    main()
