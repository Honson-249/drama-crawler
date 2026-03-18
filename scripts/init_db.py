# 初始化数据库表结构：创建库 crawler 和表 drama
import logging
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from config.settings import MYSQL_DATABASE, MYSQL_HOST, MYSQL_PORT, LOGS_DIR
from src.db import init_db

def setup_logging():
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    log_file = LOGS_DIR / f"init_db_{Path(__file__).stem}.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(log_file, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )

if __name__ == "__main__":
    setup_logging()
    logger = logging.getLogger(__name__)
    logger.info("正在初始化 MySQL：%s:%s / 库 %s ...", MYSQL_HOST, MYSQL_PORT, MYSQL_DATABASE)
    try:
        init_db()
        logger.info("初始化完成：库 crawler、表 drama 已就绪")
    except Exception as e:
        logger.exception("初始化失败：%s", e)
        sys.exit(1)
