#!/usr/bin/env python
"""
数据校验、修复与导出一体化脚本

功能：
1. 检查数据库中的重复数据和排名跳跃问题
2. 在内存中修复异常数据（不修改原数据库）
3. 导出修复后的数据到 CSV 文件

所有日志输出到单一文件，便于追踪问题
"""
import argparse
import csv
import logging
import sys
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.db import get_connection
from config.settings import LOGS_DIR, DATA_DIR


def is_metric_only_title(title: str) -> bool:
    """
    判断标题是否是异常数据
    通过模糊搜索检查标题中是否包含"收藏"或"分享"字样
    """
    if not title:
        return False

    title = title.strip()

    # 直接模糊搜索包含"收藏"或"分享"的标题
    if '收藏' in title or '分享' in title:
        return True

    return False


class DataValidator:
    """数据校验器：检查重复数据和排名跳跃问题"""

    def __init__(self, logger: logging.Logger):
        self.logger = logger
        self.duplicate_issues: List[Dict[str, Any]] = []
        self.rank_gap_issues: List[Dict[str, Any]] = []
        self.missing_field_issues: List[Dict[str, Any]] = []
        self.metric_title_issues: List[Dict[str, Any]] = []

    def check_duplicates(self, conn, batch_date: str) -> int:
        """检查重复数据"""
        self.logger.info("=" * 80)
        self.logger.info("【检查重复数据】批次：%s", batch_date)
        self.logger.info("-" * 80)

        with conn.cursor() as cur:
            sql = """
                SELECT
                    `batch_date`, `board_name`, `sub_category`, `rank_num`,
                    COUNT(*) as cnt,
                    GROUP_CONCAT(`id` ORDER BY `created_at` DESC) as ids,
                    GROUP_CONCAT(`drama_title` ORDER BY `created_at` DESC) as titles
                FROM `drama`
                WHERE `batch_date` = %s
                GROUP BY `batch_date`, `board_name`, `sub_category`, `rank_num`
                HAVING COUNT(*) > 1
                ORDER BY `board_name`, `sub_category`, `rank_num`
            """
            cur.execute(sql, (batch_date,))
            rows = cur.fetchall()

        if not rows:
            self.logger.info("未发现重复数据！")
            return 0

        self.logger.info("发现 %d 组重复数据：", len(rows))
        self.logger.info("%-15s %-15s %-6s %-6s %s", "榜单", "子榜", "排名", "重复数", "剧名")
        self.logger.info("-" * 80)

        total_duplicates = 0
        for row in rows:
            board_name = (row['board_name'] or '')[:14]
            sub_category = (row['sub_category'] or '')[:14]
            rank_num = row['rank_num']
            cnt = row['cnt']
            titles = (row['titles'] or '')[:40]

            self.logger.info("%-15s %-15s %-6d %-6d %s",
                            board_name, sub_category, rank_num, cnt, titles)

            self.duplicate_issues.append({
                'batch_date': str(row['batch_date']),
                'board_name': row['board_name'],
                'sub_category': row['sub_category'],
                'rank_num': rank_num,
                'count': cnt,
                'ids': row['ids'].split(','),
                'titles': titles
            })
            total_duplicates += cnt - 1  # 多余的记录数

        self.logger.info("-" * 80)
        self.logger.info("重复数据总计：%d 组，共 %d 条多余记录", len(rows), total_duplicates)
        return total_duplicates

    def check_rank_gaps(self, conn, batch_date: str) -> int:
        """检查排名跳跃问题"""
        self.logger.info("")
        self.logger.info("=" * 80)
        self.logger.info("【检查排名跳跃】批次：%s", batch_date)
        self.logger.info("-" * 80)

        with conn.cursor() as cur:
            sql = """
                SELECT
                    `batch_date`, `board_name`, `sub_category`,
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
            rows = cur.fetchall()

        issues = []
        total_gap_records = 0

        for row in rows:
            board_name = row['board_name'] or ''
            sub_category = row['sub_category'] or ''
            ranks_str = row['ranks']
            min_rank = row['min_rank']
            max_rank = row['max_rank']

            ranks = [int(r) for r in ranks_str.split(',')]
            ranks_sorted = sorted(ranks)

            gaps = []
            for i in range(len(ranks_sorted) - 1):
                if ranks_sorted[i+1] - ranks_sorted[i] > 1:
                    gaps.append((ranks_sorted[i], ranks_sorted[i+1]))

            if gaps:
                issues.append({
                    'batch_date': str(row['batch_date']),
                    'board_name': board_name,
                    'sub_category': sub_category,
                    'cnt': row['cnt'],
                    'min_rank': min_rank,
                    'max_rank': max_rank,
                    'gaps': gaps,
                })
                total_gap_records += len(gaps)

        if not issues:
            self.logger.info("未发现排名跳跃问题！所有榜单排名都是连续的。")
            return 0

        self.logger.info("发现 %d 组榜单存在排名跳跃：", len(issues))
        self.logger.info("%-15s %-15s %-5s %-12s %s", "榜单", "子榜", "数量", "排名范围", "跳跃点")
        self.logger.info("-" * 80)

        for issue in issues:
            board_name = (issue['board_name'] or '')[:14]
            sub_category = (issue['sub_category'] or '')[:14]
            cnt = issue['cnt']
            rank_range = f"{issue['min_rank']}-{issue['max_rank']}"
            gaps_str = ', '.join([f"{a}->{b}" for a, b in issue['gaps']])

            self.logger.info("%-15s %-15s %-5d %-12s %s",
                            board_name, sub_category, cnt, rank_range, gaps_str)

            self.rank_gap_issues.append(issue)

        self.logger.info("-" * 80)
        self.logger.info("排名跳跃总计：%d 组榜单，共 %d 个跳跃点（缺失排名）", len(issues), total_gap_records)
        return total_gap_records

    def check_missing_fields(self, conn, batch_date: str) -> int:
        """检查缺失任意导出字段的数据（只要有一个字段为空就算缺失）"""
        self.logger.info("")
        self.logger.info("=" * 80)
        self.logger.info("【检查缺失字段】批次：%s", batch_date)
        self.logger.info("-" * 80)

        total_missing = 0

        # 需要检查的字段（id 和 batch_date 不需要检查）
        fields_to_check = [
            ('board_name', '榜单名称'),
            ('sub_category', '子榜分类'),
            ('rank_num', '排名'),
            ('drama_title', '剧名'),
            ('metric_name', '指标名称'),
            ('metric_value', '热度数值'),
            ('ep1_collect_count', '收藏数'),
            ('ep1_comment_count', '评论数'),
            ('ep1_like_count', '点赞数'),
            ('ep1_share_count', '分享数'),
        ]

        with conn.cursor() as cur:
            for field, field_label in fields_to_check:
                cur.execute(f"""
                    SELECT COUNT(*) as cnt FROM `drama`
                    WHERE `batch_date` = %s AND `{field}` IS NULL
                """, (batch_date,))
                count = cur.fetchone()['cnt']
                if count > 0:
                    self.logger.info("缺失 %s (%s): %d 条", field, field_label, count)
                    total_missing += count
                    self.missing_field_issues.append({
                        'field': field,
                        'field_label': field_label,
                        'count': count
                    })

        if total_missing == 0:
            self.logger.info("未发现缺失字段的数据！")
        else:
            self.logger.info("-" * 80)
            self.logger.info("缺失字段总计：%d 条记录缺失至少一个字段", total_missing)

        return total_missing

    def check_metric_titles(self, conn, batch_date: str) -> int:
        """检查标题是纯指标数据的异常记录"""
        self.logger.info("")
        self.logger.info("=" * 80)
        self.logger.info("【检查指标标题】批次：%s", batch_date)
        self.logger.info("-" * 80)

        with conn.cursor() as cur:
            cur.execute("""
                SELECT id, drama_title, board_name, sub_category, rank_num
                FROM `drama`
                WHERE `batch_date` = %s
            """, (batch_date,))
            rows = cur.fetchall()

        metric_titles = []
        for row in rows:
            title = row['drama_title'] or ''
            if is_metric_only_title(title):
                metric_titles.append(row)

        if not metric_titles:
            self.logger.info("未发现标题是纯指标数据的异常记录！")
            return 0

        self.logger.info("发现 %d 条标题是纯指标数据的异常记录：", len(metric_titles))
        self.logger.info("%-6s %-15s %-15s %-6s %s", "ID", "榜单", "子榜", "排名", "异常标题")
        self.logger.info("-" * 80)

        for row in metric_titles:
            board_name = (row['board_name'] or '')[:14]
            sub_category = (row['sub_category'] or '')[:14]
            self.logger.info("%-6d %-15s %-15s %-6d %s",
                            row['id'], board_name, sub_category,
                            row['rank_num'], row['drama_title'][:40])

            self.metric_title_issues.append({
                'id': row['id'],
                'board_name': row['board_name'],
                'sub_category': row['sub_category'],
                'rank_num': row['rank_num'],
                'drama_title': row['drama_title']
            })

        self.logger.info("-" * 80)
        self.logger.info("指标标题总计：%d 条异常记录", len(metric_titles))
        return len(metric_titles)


class DataFixer:
    """数据修复器：在内存中修复数据，不修改数据库"""

    def __init__(self, logger: logging.Logger):
        self.logger = logger

    def fetch_and_fix_data(self, conn, batch_date: str) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        """
        从数据库获取数据并在内存中修复
        返回：(修复后的数据列表，统计信息字典)
        """
        self.logger.info("")
        self.logger.info("=" * 80)
        self.logger.info("【内存修复数据】批次：%s", batch_date)
        self.logger.info("-" * 80)

        # 获取原始数据
        with conn.cursor() as cur:
            sql = """
                SELECT id, batch_date, board_name, sub_category, rank_num,
                       drama_title, metric_name, metric_value_raw, metric_value,
                       synopsis, ep1_collect_count, ep1_comment_count,
                       ep1_like_count, ep1_share_count, tags
                FROM `drama`
                WHERE `batch_date` = %s
                ORDER BY board_name, sub_category, rank_num
            """
            cur.execute(sql, (batch_date,))
            rows = cur.fetchall()

        self.logger.info("从数据库读取 %d 条原始记录", len(rows))

        # 统计信息
        stats = {
            'total_raw': len(rows),
            'removed_duplicates': 0,
            'removed_missing_fields': 0,
            'removed_metric_titles': 0,
            'fixed_rank_gaps': 0,
            'total_export': 0,
        }

        # 步骤 1: 去重 - 保留每个 (board_name, sub_category, rank_num) 组合的第一条
        self.logger.info("")
        self.logger.info("步骤 1: 去重处理...")
        seen_keys = set()
        deduped_rows = []

        for row in rows:
            key = (row['board_name'], row['sub_category'], row['rank_num'])
            if key not in seen_keys:
                seen_keys.add(key)
                deduped_rows.append(row)
            else:
                stats['removed_duplicates'] += 1

        self.logger.info("  去重后剩余：%d 条（移除 %d 条重复记录）",
                        len(deduped_rows), stats['removed_duplicates'])

        # 步骤 2: 移除缺失关键字段的记录和指标标题的异常记录
        self.logger.info("")
        self.logger.info("步骤 2: 过滤异常记录...")

        # 定义必需字段（CSV 导出字段，排除 id 和 batch_date）
        required_fields = [
            'board_name', 'sub_category', 'rank_num', 'drama_title',
            'metric_name', 'metric_value_raw', 'metric_value',
            'synopsis', 'ep1_collect_count', 'ep1_comment_count',
            'ep1_like_count', 'ep1_share_count', 'tags'
        ]

        valid_rows = []
        missing_stats = defaultdict(int)
        metric_title_count = 0

        for row in deduped_rows:
            # 检查缺失字段
            is_missing = False
            for field in required_fields:
                val = row.get(field)
                if val is None:
                    is_missing = True
                    missing_stats[field] += 1
                    break

            if is_missing:
                stats['removed_missing_fields'] += 1
                continue

            # 检查是否是指标标题（异常数据）
            if is_metric_only_title(row.get('drama_title', '')):
                metric_title_count += 1
                continue

            valid_rows.append(row)

        # 输出缺失字段统计
        if missing_stats:
            self.logger.info("  缺失字段统计：")
            for field, count in sorted(missing_stats.items()):
                self.logger.info("    - %s: %d 条", field, count)

        if metric_title_count > 0:
            self.logger.info("  指标标题（异常数据）: %d 条", metric_title_count)

        stats['removed_metric_titles'] = metric_title_count
        stats['removed_missing_fields'] += metric_title_count

        self.logger.info("  过滤后剩余：%d 条（移除 %d 条缺失字段记录，%d 条指标标题异常记录）",
                        len(valid_rows), stats['removed_missing_fields'] - metric_title_count, metric_title_count)

        # 步骤 3: 按榜单分组并重新排名
        self.logger.info("")
        self.logger.info("步骤 3: 重新排名（修复跳跃）...")

        # 按 (board_name, sub_category) 分组
        groups = defaultdict(list)
        for row in valid_rows:
            key = (row['board_name'], row['sub_category'])
            groups[key].append(row)

        fixed_rows = []
        gaps_fixed = 0

        for (board_name, sub_category), items in groups.items():
            # 按原 rank_num 排序
            items_sorted = sorted(items, key=lambda x: x['rank_num'])

            # 重新赋予连续排名
            for new_rank, item in enumerate(items_sorted, start=1):
                fixed_row = dict(item)  # 复制字典
                if item['rank_num'] != new_rank:
                    gaps_fixed += 1
                fixed_row['rank_num'] = new_rank
                fixed_row['_original_rank'] = item['rank_num']  # 保留原排名用于日志
                fixed_rows.append(fixed_row)

        stats['fixed_rank_gaps'] = gaps_fixed
        self.logger.info("  共 %d 组榜单，修复了 %d 条记录的排名", len(groups), gaps_fixed)

        # 按榜单和排名排序最终结果
        fixed_rows.sort(key=lambda x: (x['board_name'], x['sub_category'], x['rank_num']))

        stats['total_export'] = len(fixed_rows)

        # 打印修复摘要
        self.logger.info("")
        self.logger.info("=" * 80)
        self.logger.info("【修复摘要】")
        self.logger.info("-" * 80)
        self.logger.info("  原始数据总数：%d", stats['total_raw'])
        self.logger.info("  移除重复记录：%d", stats['removed_duplicates'])
        self.logger.info("  移除缺失字段：%d", stats['removed_missing_fields'])
        self.logger.info("  修复排名记录：%d", stats['fixed_rank_gaps'])
        self.logger.info("  最终导出数据：%d", stats['total_export'])
        self.logger.info("=" * 80)

        return fixed_rows, stats

    def export_to_csv(self, rows: List[Dict[str, Any]], output_path: Path) -> int:
        """导出数据到 CSV 文件"""
        if not rows:
            self.logger.warning("没有数据可导出！")
            return 0

        # CSV 字段
        fieldnames = [
            'id', 'batch_date', 'board_name', 'sub_category', 'rank_num',
            'drama_title', 'metric_name', 'metric_value_raw', 'metric_value',
            'synopsis', 'ep1_collect_count', 'ep1_comment_count',
            'ep1_like_count', 'ep1_share_count', 'tags'
        ]

        self.logger.info("")
        self.logger.info("【导出 CSV】文件：%s", output_path)

        # 确保目录存在
        output_path.parent.mkdir(parents=True, exist_ok=True)

        with open(output_path, 'w', newline='', encoding='utf-8-sig') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction='ignore')
            writer.writeheader()

            for row in rows:
                # 日期转字符串
                row_copy = dict(row)
                if 'batch_date' in row_copy and isinstance(row_copy['batch_date'], date):
                    row_copy['batch_date'] = row_copy['batch_date'].isoformat()
                writer.writerow(row_copy)

        self.logger.info("已导出 %d 行数据到：%s", len(rows), output_path)
        return len(rows)


def setup_logging(log_file: Path) -> logging.Logger:
    """配置日志输出到单一文件"""
    log_file.parent.mkdir(parents=True, exist_ok=True)

    # 创建 logger
    logger = logging.getLogger('verify_export')
    logger.setLevel(logging.INFO)
    logger.handlers.clear()

    # 文件处理器
    fh = logging.FileHandler(log_file, encoding='utf-8', mode='w')
    fh.setLevel(logging.INFO)

    # 控制台处理器
    ch = logging.StreamHandler(sys.stdout)
    ch.setLevel(logging.INFO)

    # 格式
    formatter = logging.Formatter('%(asctime)s [%(levelname)s] %(message)s',
                                  datefmt='%Y-%m-%d %H:%M:%S')
    fh.setFormatter(formatter)
    ch.setFormatter(formatter)

    logger.addHandler(fh)
    logger.addHandler(ch)

    return logger


def main():
    parser = argparse.ArgumentParser(
        description='数据校验、修复与导出一体化脚本'
    )
    parser.add_argument(
        '--date',
        type=str,
        required=True,
        help='要处理的日期，格式：YYYY-MM-DD'
    )
    parser.add_argument(
        '--output', '-o',
        type=str,
        required=True,
        help='输出 CSV 文件路径'
    )
    parser.add_argument(
        '--log-dir',
        type=str,
        default=None,
        help='日志文件目录，默认在项目 logs 目录'
    )
    args = parser.parse_args()

    # 解析日期
    try:
        batch_date = datetime.strptime(args.date, '%Y-%m-%d').date()
    except ValueError:
        print(f"日期格式错误：{args.date}，请使用 YYYY-MM-DD 格式")
        sys.exit(1)

    # 设置日志
    log_dir = Path(args.log_dir) if args.log_dir else LOGS_DIR
    log_file = log_dir / f"verify_export_{args.date}.log"
    logger = setup_logging(log_file)

    logger.info("=" * 80)
    logger.info("数据校验、修复与导出脚本")
    logger.info("处理批次：%s", args.date)
    logger.info("输出文件：%s", args.output)
    logger.info("日志文件：%s", log_file)
    logger.info("=" * 80)

    conn = None
    try:
        conn = get_connection()

        # 1. 数据校验
        validator = DataValidator(logger)
        dup_count = validator.check_duplicates(conn, args.date)
        gap_count = validator.check_rank_gaps(conn, args.date)
        missing_count = validator.check_missing_fields(conn, args.date)
        metric_title_count = validator.check_metric_titles(conn, args.date)

        # 2. 内存修复并导出数据
        fixer = DataFixer(logger)
        fixed_rows, stats = fixer.fetch_and_fix_data(conn, args.date)
        fixer.export_to_csv(fixed_rows, Path(args.output))

        # 3. 最终摘要
        logger.info("")
        logger.info("=" * 80)
        logger.info("【处理完成摘要】")
        logger.info("-" * 80)
        logger.info("异常数据统计：")
        logger.info("  - 重复数据：%d 条多余记录", dup_count)
        logger.info("  - 排名跳跃：%d 个缺失排名", gap_count)
        logger.info("  - 缺失字段：%d 条记录", missing_count)
        logger.info("  - 指标标题：%d 条异常记录", metric_title_count)
        logger.info("")
        logger.info("修复操作统计：")
        logger.info("  - 移除重复：%d 条", stats['removed_duplicates'])
        logger.info("  - 移除缺字段：%d 条", stats['removed_missing_fields'] - stats.get('removed_metric_titles', 0))
        logger.info("  - 移除指标标题：%d 条", stats.get('removed_metric_titles', 0))
        logger.info("  - 重新排名：%d 条", stats['fixed_rank_gaps'])
        logger.info("")
        logger.info("最终导出：%d 条记录", stats['total_export'])
        logger.info("=" * 80)

    except Exception as e:
        logger.exception("处理失败：%s", e)
        sys.exit(1)
    finally:
        if conn:
            conn.close()


if __name__ == "__main__":
    main()
