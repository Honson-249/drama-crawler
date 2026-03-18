"""数据导出：保存 CSV 结果、试跑模式"""
import csv
import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

from config.settings import DATA_DIR, LOGS_DIR

logger = logging.getLogger(__name__)


def run_crawler_dry_run(top_n: int = 5) -> Dict[str, List[Dict[str, Any]]]:
    """试跑模式：不连接 Appium，生成示例数据并落盘，用于验证流程。"""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    categories = ["推荐", "热播", "新剧"]
    all_data: Dict[str, List[Dict[str, Any]]] = {}
    for cat in categories:
        all_data[cat] = [
            {"rank": str(i), "title": f"[试跑] {cat} 示例剧 {i}", "category": cat, "heat": f"{1000 - i * 10}万"}
            for i in range(1, min(top_n + 1, 101))
        ]
    return all_data


def save_results(data: Dict[str, List[Dict[str, Any]]]) -> List[Path]:
    """将爬虫结果保存为 CSV 文件"""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    date_str = datetime.now().strftime("%Y%m%d")
    paths = []
    for category, rows in data.items():
        if not rows:
            continue
        # 确保 rows 是列表且元素是字典
        if not isinstance(rows, list):
            logger.warning("跳过 %s：数据类型不是列表，而是 %s", category, type(rows))
            continue
        # 检查是否有非字典元素
        valid_rows = []
        for i, row in enumerate(rows):
            if isinstance(row, dict):
                valid_rows.append(row)
            else:
                logger.warning("跳过 %s 第 %d 条：数据类型不是字典，而是 %s", category, i, type(row))
        if not valid_rows:
            logger.warning("跳过 %s：没有有效数据", category)
            continue
        name = f"manju_rank_{category}_{date_str}.csv"
        path = DATA_DIR / name
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(
                f,
                fieldnames=["rank", "title", "drama_title", "synopsis", "category", "heat"],
                extrasaction="ignore",
            )
            writer.writeheader()
            writer.writerows(valid_rows)
        paths.append(path)
        logger.info("已写入 %s", path)
    return paths
