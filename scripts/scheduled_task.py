# -*- coding: utf-8 -*-
"""
定时任务脚本：每天指定时间自动爬取全量榜单数据
用法:
    python scripts/scheduled_task.py                                    # 默认每天 0:00 执行，启动后立即执行一次
    python scripts/scheduled_task.py --time 8:30                        # 每天 8:30 执行，启动后立即执行一次
    python scripts/scheduled_task.py --time 14:00                       # 每天 14:00 执行，启动后立即执行一次
    python scripts/scheduled_task.py --no-immediate                     # 不立即执行，等到指定时间再执行
    python scripts/scheduled_task.py --time 8:30 --no-immediate         # 每天 8:30 执行，不立即执行
    python scripts/scheduled_task.py --top 10                           # 只抓取前 10 条数据
    python scripts/scheduled_task.py --time 8:30 --top 10 --no-immediate
"""
import logging
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
os.chdir(PROJECT_ROOT)
sys.path.insert(0, str(PROJECT_ROOT))

from config.settings import LOGS_DIR


def setup_logging():
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    log_file = LOGS_DIR / f"scheduled_task_{datetime.now().strftime('%Y%m%d')}.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(log_file, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )


def parse_time_arg():
    """解析 --time 参数，返回 (hour, minute)"""
    for i, arg in enumerate(sys.argv):
        if arg == "--time" and i + 1 < len(sys.argv):
            time_str = sys.argv[i + 1]
            try:
                if ":" in time_str:
                    parts = time_str.split(":")
                    hour = int(parts[0])
                    minute = int(parts[1]) if len(parts) > 1 else 0
                else:
                    hour = int(time_str)
                    minute = 0
                if 0 <= hour <= 23 and 0 <= minute <= 59:
                    return hour, minute
            except ValueError:
                pass
    return 0, 0  # 默认 0:00


def parse_top_arg():
    """解析 --top 参数，返回 top_n（0 表示不限制）"""
    for i, arg in enumerate(sys.argv):
        if arg == "--top" and i + 1 < len(sys.argv):
            try:
                return int(sys.argv[i + 1])
            except ValueError:
                pass
        if arg.startswith("--top="):
            try:
                return int(arg.split("=", 1)[1])
            except ValueError:
                pass
    return 0


def next_run_time(hour, minute):
    """计算距离下一个指定时间还有多少秒（今天或明天）"""
    now = datetime.now()
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if now >= target:
        target += timedelta(days=1)
    return (target - now).total_seconds()


def get_target_datetime_str(hour, minute):
    """获取目标时间的字符串表示"""
    return f"{hour:02d}:{minute:02d}"


def run_crawler(top_n=0):
    """执行爬虫脚本"""
    logger = logging.getLogger(__name__)
    logger.info("开始执行定时爬取任务...")
    cmd = [sys.executable, "scripts/run_all.py"]
    if top_n > 0:
        cmd.extend(["--top", str(top_n)])
    result = subprocess.run(cmd, cwd=PROJECT_ROOT)
    if result.returncode == 0:
        logger.info("爬取任务完成")
    else:
        logger.error("爬取任务失败，退出码：%d", result.returncode)
    return result.returncode


def main():
    setup_logging()
    logger = logging.getLogger(__name__)
    daemon_mode = "--daemon" in sys.argv
    no_immediate = "--no-immediate" in sys.argv
    run_hour, run_minute = parse_time_arg()
    top_n = parse_top_arg()

    logger.info("=" * 60)
    logger.info("红果短剧爬虫 - 定时任务服务")
    logger.info("=" * 60)
    logger.info("运行模式：%s", '后台模式' if daemon_mode else '前台模式')
    logger.info("任务时间：每天 %02d:%02d", run_hour, run_minute)
    logger.info("启动立即执行：%s", '否' if no_immediate else '是')
    logger.info("抓取 Top N：%d" % top_n if top_n > 0 else "抓取 Top N：全部")
    logger.info("项目目录：%s", PROJECT_ROOT)
    logger.info("=" * 60)

    # 启动后先执行一次全量爬取（除非指定 --no-immediate）
    if not no_immediate:
        logger.info("启动后先执行一次全量爬取...")
        run_crawler(top_n)
    else:
        logger.info("--no-immediate 已设置，跳过启动时的立即执行")

    # 等待到设定时间执行定时任务
    logger.info("按 Ctrl+C 停止服务\n")

    # 跟踪今天是否已执行，避免重复执行
    today_has_run = False
    last_check_date = datetime.now().date()

    while True:
        now = datetime.now()
        current_date = now.date()

        # 新的一天，重置标志
        if current_date != last_check_date:
            today_has_run = False
            last_check_date = current_date

        # 判断是否应该执行：时间到了 且 今天还没执行过
        # 特殊处理 00:00：只在 00:00-00:59 之间执行，过了 01:00 就等明天
        should_run = False
        if not today_has_run:
            if run_hour == 0 and run_minute == 0:
                # 00:00 特殊处理：只在 00:00-00:59 之间执行
                if now.hour == 0 and now.minute == 0:
                    should_run = True
            else:
                # 其他时间：在目标小时的对应分钟内执行
                if now.hour == run_hour and now.minute == run_minute:
                    should_run = True

        if should_run:
            logger.info("[%s] 到达执行时间 %02d:%02d，开始执行任务...", now.strftime('%Y-%m-%d %H:%M:%S'), run_hour, run_minute)
            run_crawler(top_n)
            today_has_run = True
            logger.info("今日任务已完成，下次执行时间：明天 %02d:%02d", run_hour, run_minute)
            # 等待 10 秒后再检查，避免同一秒内重复执行
            time.sleep(10)
        else:
            # 计算距离下次执行的倒计时
            next_target = now.replace(hour=run_hour, minute=run_minute, second=0, microsecond=0)
            if now.hour >= run_hour and now.minute >= run_minute:
                # 今天的已过，等明天
                next_target += timedelta(days=1)
            # 处理跨天情况（如 23:59 → 00:00）
            if next_target <= now:
                next_target += timedelta(days=1)

            seconds_to_wait = int((next_target - now).total_seconds())
            hours = seconds_to_wait // 3600
            mins = (seconds_to_wait % 3600) // 60
            secs = seconds_to_wait % 60
            logger.info("[%s] 距离下次执行还有：%d小时%d分钟%d秒",
                       now.strftime('%Y-%m-%d %H:%M:%S'), hours, mins, secs)
            # 每分钟检查一次
            time.sleep(60)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        logging.info("\n[定时任务] 用户中断，已退出")
        sys.exit(0)
