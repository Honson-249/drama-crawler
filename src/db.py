# 将爬虫结果写入 MySQL 表 crawler.short_drama / honson_test.manju_rank
import logging
import re
import threading
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple

from config.settings import (
    MYSQL_DATABASE,
    MYSQL_HOST,
    MYSQL_PASSWORD,
    MYSQL_PORT,
    MYSQL_USER,
)

logger = logging.getLogger(__name__)

SHORT_DRAMA_TABLE = "short_drama"

# 建表 DDL（与目标表结构一致）
CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS short_drama (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  batch_date DATE NOT NULL COMMENT '批次日期',
  board_name VARCHAR(64) NOT NULL COMMENT '榜单类型：热播/新剧/推荐',
  sub_category VARCHAR(128) DEFAULT '总榜' COMMENT '题材/子榜',
  rank_num INT NOT NULL COMMENT '排名',
  drama_title VARCHAR(512) NOT NULL COMMENT '剧名',
  metric_name VARCHAR(64) DEFAULT '热度' COMMENT '指标名称',
  metric_value_raw VARCHAR(128) DEFAULT NULL COMMENT '指标原始值',
  metric_value BIGINT DEFAULT NULL COMMENT '指标数值（清洗后）',
  synopsis TEXT DEFAULT NULL COMMENT '简介',
  ep1_collect_count BIGINT DEFAULT NULL COMMENT '第1集收藏数',
  ep1_comment_count BIGINT DEFAULT NULL COMMENT '第1集评论数',
  ep1_like_count BIGINT DEFAULT NULL COMMENT '第1集点赞数',
  ep1_share_count BIGINT DEFAULT NULL COMMENT '第1集分享数',
  UNIQUE KEY uk_batch_board_rank (batch_date, board_name, rank_num)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='短剧榜单数据';
"""

INSERT_SQL = """
INSERT INTO short_drama (
  batch_date, board_name, sub_category, rank_num, drama_title,
  metric_name, metric_value_raw, metric_value, synopsis,
  ep1_collect_count, ep1_comment_count, ep1_like_count, ep1_share_count
) VALUES (
  %(batch_date)s, %(board_name)s, %(sub_category)s, %(rank_num)s, %(drama_title)s,
  %(metric_name)s, %(metric_value_raw)s, %(metric_value)s, %(synopsis)s,
  %(ep1_collect_count)s, %(ep1_comment_count)s, %(ep1_like_count)s, %(ep1_share_count)s
)
ON DUPLICATE KEY UPDATE
  drama_title = VALUES(drama_title),
  metric_name = VALUES(metric_name),
  metric_value_raw = VALUES(metric_value_raw),
  metric_value = VALUES(metric_value),
  synopsis = VALUES(synopsis),
  ep1_collect_count = VALUES(ep1_collect_count),
  ep1_comment_count = VALUES(ep1_comment_count),
  ep1_like_count = VALUES(ep1_like_count),
  ep1_share_count = VALUES(ep1_share_count)
"""


def _parse_metric_value(raw: Optional[str]) -> Optional[int]:
    """将原始指标字符串转为数值。如 '5380万' -> 53800000，'1.2万' -> 12000，'10亿' -> 1000000000。"""
    if not raw or not isinstance(raw, str):
        return None
    s = raw.strip()
    if not s:
        return None
    # 匹配数字与万/亿（指标名如「推荐」「热度」在数字后）
    m = re.search(r"([\d.]+)\s*([万亿])?\s*", raw.strip())
    if not m:
        try:
            return int(float(raw.strip()))
        except (ValueError, TypeError):
            return None
    num = float(m.group(1))
    unit = (m.group(2) or "").strip()
    if unit == "万":
        return int(num * 10000)
    if unit == "亿":
        return int(num * 100000000)
    return int(num)


def _parse_metric_name(raw: Optional[str]) -> str:
    """从原始指标字符串提取指标名称。如 '997万推荐' -> '推荐'，'5380万热度' -> '热度'。"""
    if not raw or not isinstance(raw, str):
        return "热度"
    s = raw.strip()
    # 去掉数字和万/亿部分，保留后缀
    name = re.sub(r"^[\d.]+\s*[万亿]\s*", "", s).strip()
    return name or "热度"


# 漫剧榜固定榜单名；子榜为推荐/热播/新剧
MANJU_BOARD_NAME = "漫剧榜"


def _crawler_row_to_short_drama(
    row: Dict[str, Any],
    sub_category: str,
    batch_date: date,
    board_name: str = MANJU_BOARD_NAME,
) -> Dict[str, Any]:
    """将爬虫单条（排名/漫剧名/简介/热度）转为目标表 short_drama 一行。"""
    rank = row.get("rank", 0)
    try:
        rank_num = int(rank) if isinstance(rank, (int, str)) else 0
    except (ValueError, TypeError):
        rank_num = 0
    drama_title = (row.get("drama_title") or row.get("title") or "").strip() or "(未知)"
    synopsis = (row.get("synopsis") or "").strip() or None
    heat_raw = (row.get("heat") or "").strip()
    metric_value = _parse_metric_value(heat_raw)
    metric_name = _parse_metric_name(heat_raw)
    ep1_collect = row.get("ep1_collect_count")
    ep1_comment = row.get("ep1_comment_count")
    ep1_like = row.get("ep1_like_count")
    ep1_share = row.get("ep1_share_count")
    return {
        "batch_date": batch_date,
        "board_name": board_name,
        "sub_category": sub_category,
        "rank_num": rank_num,
        "drama_title": drama_title[:512],
        "metric_name": metric_name,
        "metric_value_raw": heat_raw[:128] if heat_raw else None,
        "metric_value": metric_value,
        "synopsis": synopsis[:2048] if synopsis else None,
        "ep1_collect_count": int(ep1_collect) if ep1_collect is not None else None,
        "ep1_comment_count": int(ep1_comment) if ep1_comment is not None else None,
        "ep1_like_count": int(ep1_like) if ep1_like is not None else None,
        "ep1_share_count": int(ep1_share) if ep1_share is not None else None,
    }


def crawler_row_to_target_json_row(
    row: Dict[str, Any],
    sub_category: str,
    batch_date: Optional[date] = None,
) -> Dict[str, Any]:
    """转为目标表结构且可 JSON 序列化（含红字字段：排名、漫剧名、简介、热度）。"""
    d = date.today() if batch_date is None else batch_date
    r = _crawler_row_to_short_drama(row, sub_category, d)
    out = {**r}
    out["batch_date"] = d.isoformat()
    for k in ("metric_value", "ep1_collect_count", "ep1_comment_count", "ep1_like_count", "ep1_share_count"):
        if out.get(k) is None:
            out[k] = None
    return out


def get_connection(database: Optional[str] = None):
    import pymysql
    return pymysql.connect(
        host=MYSQL_HOST,
        port=MYSQL_PORT,
        user=MYSQL_USER,
        password=MYSQL_PASSWORD,
        database=database or MYSQL_DATABASE,
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
    )


def ensure_database() -> None:
    """若库不存在则创建（需先连无库连接）。"""
    if not MYSQL_DATABASE:
        return
    conn = None
    try:
        conn = get_connection(database=None)
        with conn.cursor() as cur:
            cur.execute(f"CREATE DATABASE IF NOT EXISTS `{MYSQL_DATABASE}` DEFAULT CHARSET utf8mb4 COLLATE utf8mb4_unicode_ci")
        conn.commit()
    finally:
        if conn:
            conn.close()




def get_drama_by_title(
    drama_title: str,
    batch_date: Optional[date] = None,
    board_name: str = MANJU_BOARD_NAME,
) -> Optional[Dict[str, Any]]:
    """
    根据剧名查询当天已存在的短剧数据（包含 ep1 四个数值、简介、标签）。
    只查询当天数据，若无数据则返回 None，让爬虫实时爬取。

    Returns:
        包含 synopsis/tags/ep1 四个字段的字典，若无数据则返回 None
    """
    if not drama_title:
        return None

    bd = batch_date or date.today()
    conn = None
    try:
        conn = get_connection()
        with conn.cursor() as cur:
            # 只查当天数据，若无数据则返回 None，让爬虫实时爬取
            sql = """
                SELECT synopsis, tags, ep1_collect_count, ep1_comment_count,
                       ep1_like_count, ep1_share_count
                FROM drama
                WHERE drama_title = %s
                  AND batch_date = %s
                ORDER BY updated_at DESC
                LIMIT 1
            """
            cur.execute(sql, (drama_title[:512], bd))
            row = cur.fetchone()

            if row:
                return {
                    "synopsis": row["synopsis"],
                    "tags": row["tags"],
                    "ep1_collect_count": row["ep1_collect_count"],
                    "ep1_comment_count": row["ep1_comment_count"],
                    "ep1_like_count": row["ep1_like_count"],
                    "ep1_share_count": row["ep1_share_count"],
                }
            return None
    except Exception as e:
        logger.debug("查询已存在短剧失败：%s: %s", drama_title[:50], e)
        return None
    finally:
        if conn:
            conn.close()


def get_drama_synopsis_tags(
    drama_title: str,
) -> Optional[Dict[str, Any]]:
    """
    根据剧名查询任意日期的 synopsis 和 tags 信息。
    不限制日期，只要数据库中有记录就返回最新的一条（按 updated_at 排序）。

    Returns:
        包含 synopsis/tags 的字典，若无数据则返回 None
    """
    if not drama_title:
        return None

    conn = None
    try:
        conn = get_connection()
        with conn.cursor() as cur:
            # 查询任意日期，按 updated_at  DESC 取最新一条
            sql = """
                SELECT synopsis, tags
                FROM drama
                WHERE drama_title = %s
                ORDER BY updated_at DESC
                LIMIT 1
            """
            cur.execute(sql, (drama_title[:512],))
            row = cur.fetchone()

            if row:
                return {
                    "synopsis": row["synopsis"],
                    "tags": row["tags"],
                }
            return None
    except Exception as e:
        logger.debug("查询短剧 synopsis 和 tags 失败：%s: %s", drama_title[:50], e)
        return None
    finally:
        if conn:
            conn.close()


def get_drama_ep1_by_batch_date(
    drama_title: str,
    batch_date: date,
    board_name: str = MANJU_BOARD_NAME,
) -> Optional[Dict[str, Any]]:
    """
    根据剧名和批次日期查询 ep1 四个指标数据。
    只查询指定日期的数据。

    Returns:
        包含 ep1 四个指标的字典，若无数据则返回 None
    """
    if not drama_title:
        return None

    conn = None
    try:
        conn = get_connection()
        with conn.cursor() as cur:
            # 只查询指定批次日期的 ep1 数据
            sql = """
                SELECT ep1_collect_count, ep1_comment_count,
                       ep1_like_count, ep1_share_count
                FROM drama
                WHERE drama_title = %s
                  AND batch_date = %s
                  AND board_name = %s
                ORDER BY updated_at DESC
                LIMIT 1
            """
            cur.execute(sql, (drama_title[:512], batch_date, board_name))
            row = cur.fetchone()

            if row:
                return {
                    "ep1_collect_count": row["ep1_collect_count"],
                    "ep1_comment_count": row["ep1_comment_count"],
                    "ep1_like_count": row["ep1_like_count"],
                    "ep1_share_count": row["ep1_share_count"],
                }
            return None
    except Exception as e:
        logger.debug("查询当天批次 ep1 数据失败 [%s/%s]: %s", batch_date, drama_title[:50], e)
        return None
    finally:
        if conn:
            conn.close()


def count_drama_by_sub_category(
    batch_date: date,
    board_name: str,
    sub_category: str,
) -> int:
    """
    查询指定批次、榜单、子榜的数据条目数。
    用于判断是否需要重复爬取。

    Returns:
        数据条目数
    """
    conn = None
    try:
        conn = get_connection()
        with conn.cursor() as cur:
            sql = """
                SELECT COUNT(*) AS cnt
                FROM drama
                WHERE batch_date = %s
                  AND board_name = %s
                  AND sub_category = %s
            """
            cur.execute(sql, (batch_date, board_name, sub_category))
            row = cur.fetchone()
            return row.get("cnt", 0) if row else 0
    except Exception as e:
        logger.debug("查询榜单数据量失败 [batch=%s, board=%s, sub=%s]: %s",
                     batch_date, board_name, sub_category, e)
        return 0
    finally:
        if conn:
            conn.close()


def get_max_rank_by_sub_category(
    batch_date: date,
    board_name: str,
    sub_category: str,
) -> int:
    """
    查询指定批次、榜单、子榜中已存在的最大 rank 值。
    用于跳过已爬取的条目。

    Returns:
        已存在的最大 rank 值，若无数据则返回 0
    """
    conn = None
    try:
        conn = get_connection()
        with conn.cursor() as cur:
            sql = """
                SELECT MAX(rank_num) AS max_rank
                FROM drama
                WHERE batch_date = %s
                  AND board_name = %s
                  AND sub_category = %s
            """
            cur.execute(sql, (batch_date, board_name, sub_category))
            row = cur.fetchone()
            return row.get("max_rank", 0) if row and row.get("max_rank") else 0
    except Exception as e:
        logger.debug("查询榜单最大 rank 失败 [batch=%s, board=%s, sub=%s]: %s", 
                     batch_date, board_name, sub_category, e)
        return 0
    finally:
        if conn:
            conn.close()


def ensure_table(conn) -> None:
    with conn.cursor() as cur:
        cur.execute(CREATE_TABLE_SQL)
    conn.commit()
    logger.info("表 short_drama 已就绪")


def init_db() -> None:
    """初始化数据库与表结构：若不存在则创建库 crawler 和表 short_drama。"""
    if not MYSQL_DATABASE:
        raise ValueError("未配置 MYSQL_DATABASE，请在 .env 中设置")
    ensure_database()
    conn = get_connection()
    try:
        ensure_table(conn)
    finally:
        conn.close()


# ─────────────────────────────────────────────────────────────────────────────
# drama（短剧主表）
# 每屏处理完毕后异步落库；榜单爬取只写 drama 主表。
# ─────────────────────────────────────────────────────────────────────────────

DRAMA_TABLE = "drama"

CREATE_DRAMA_SQL = """
CREATE TABLE IF NOT EXISTS drama (
  id                BIGINT       AUTO_INCREMENT PRIMARY KEY,
  batch_date        DATE         NOT NULL                    COMMENT '批次日期',
  board_name        VARCHAR(64)  NOT NULL                    COMMENT '榜单名称，如「漫剧榜」',
  sub_category      VARCHAR(128) NOT NULL DEFAULT '推荐'     COMMENT '子榜：推荐/热播/新剧',
  rank_num          INT          NOT NULL                    COMMENT '榜单排名',
  drama_title       VARCHAR(512) NOT NULL                    COMMENT '剧名',
  metric_name       VARCHAR(64)  DEFAULT '推荐'              COMMENT '指标名称',
  metric_value_raw  VARCHAR(128) DEFAULT NULL                COMMENT '热度原始文本，如「803万推荐」',
  metric_value      BIGINT       DEFAULT NULL                COMMENT '热度数值',
  synopsis          TEXT         DEFAULT NULL                COMMENT '剧情简介',
  ep1_collect_count BIGINT       DEFAULT NULL                COMMENT '首集收藏数（冗余）',
  ep1_comment_count BIGINT       DEFAULT NULL                COMMENT '首集评论数（冗余）',
  ep1_like_count    BIGINT       DEFAULT NULL                COMMENT '首集点赞数（冗余）',
  ep1_share_count   BIGINT       DEFAULT NULL                COMMENT '首集分享数（冗余）',
  tags              VARCHAR(512) DEFAULT NULL                COMMENT '短剧标签，逗号分隔，如「都市情感,总裁,女强」',
  created_at        DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP                    COMMENT '创建时间',
  updated_at        DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  UNIQUE KEY uk_drama (batch_date, board_name, sub_category, drama_title)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='短剧主表';
"""

# ON DUPLICATE KEY UPDATE 时用 LAST_INSERT_ID(id) 技巧，使 lastrowid 在更新时也返回已有 id
UPSERT_DRAMA_SQL = """
INSERT INTO drama (
  batch_date, board_name, sub_category, rank_num, drama_title,
  metric_name, metric_value_raw, metric_value, synopsis,
  ep1_collect_count, ep1_comment_count, ep1_like_count, ep1_share_count,
  tags
) VALUES (
  %(batch_date)s, %(board_name)s, %(sub_category)s, %(rank_num)s, %(drama_title)s,
  %(metric_name)s, %(metric_value_raw)s, %(metric_value)s, %(synopsis)s,
  %(ep1_collect_count)s, %(ep1_comment_count)s, %(ep1_like_count)s, %(ep1_share_count)s,
  %(tags)s
)
ON DUPLICATE KEY UPDATE
  id                = LAST_INSERT_ID(id),
  rank_num          = VALUES(rank_num),
  drama_title       = VALUES(drama_title),
  metric_name       = VALUES(metric_name),
  metric_value_raw  = VALUES(metric_value_raw),
  metric_value      = VALUES(metric_value),
  synopsis          = IF(VALUES(synopsis) IS NOT NULL AND VALUES(synopsis) != '',
                         VALUES(synopsis), synopsis),
  ep1_collect_count = COALESCE(VALUES(ep1_collect_count), ep1_collect_count),
  ep1_comment_count = COALESCE(VALUES(ep1_comment_count), ep1_comment_count),
  ep1_like_count    = COALESCE(VALUES(ep1_like_count),    ep1_like_count),
  ep1_share_count   = COALESCE(VALUES(ep1_share_count),   ep1_share_count),
  tags              = COALESCE(VALUES(tags), tags)
"""


def _normalize_tags(raw) -> Optional[str]:
    """
    将标签统一为逗号分隔字符串，截断至 512 字符。
    支持：列表 ["都市情感","总裁"]、逗号/空格分隔字符串 "都市情感,总裁"、None。
    """
    if raw is None:
        return None
    if isinstance(raw, (list, tuple)):
        parts = [str(t).strip() for t in raw if str(t).strip()]
    else:
        import re as _re
        parts = [t.strip() for t in _re.split(r'[,，\s]+', str(raw)) if t.strip()]
    if not parts:
        return None
    return ",".join(parts)[:512]


def _crawler_row_to_drama(
    row: Dict[str, Any],
    sub_category: str,
    batch_date: date,
    board_name: str = MANJU_BOARD_NAME,
) -> Dict[str, Any]:
    """将爬虫单条数据转为 drama 主表的一行（不含 ep 字段）。"""
    rank = row.get("rank", 0)
    try:
        rank_num = int(rank) if rank else 0
    except (ValueError, TypeError):
        rank_num = 0
    drama_title = (row.get("drama_title") or row.get("title") or "").strip() or "(未知)"
    synopsis    = (row.get("synopsis") or "").strip() or None
    heat_raw    = (row.get("heat") or row.get("metric_value_raw") or "").strip()
    metric_val  = row.get("metric_value") or _parse_metric_value(heat_raw)
    metric_name = _parse_metric_name(heat_raw) if heat_raw else (row.get("metric_name") or "推荐")
    ep1_collect = row.get("ep1_collect_count")
    ep1_comment = row.get("ep1_comment_count")
    ep1_like    = row.get("ep1_like_count")
    ep1_share   = row.get("ep1_share_count")
    return {
        "batch_date":        batch_date,
        "board_name":        board_name,
        "sub_category":      sub_category,
        "rank_num":          rank_num,
        "drama_title":       drama_title[:512],
        "metric_name":       metric_name,
        "metric_value_raw":  heat_raw[:128] if heat_raw else None,
        "metric_value":      int(metric_val) if metric_val is not None else None,
        "synopsis":          synopsis[:4096] if synopsis else None,
        "ep1_collect_count": int(ep1_collect) if ep1_collect is not None else None,
        "ep1_comment_count": int(ep1_comment) if ep1_comment is not None else None,
        "ep1_like_count":    int(ep1_like)    if ep1_like    is not None else None,
        "ep1_share_count":   int(ep1_share)   if ep1_share   is not None else None,
        "tags":              _normalize_tags(row.get("tags")),
    }


def ensure_drama_tables(conn) -> None:
    """确保 drama 表已存在，不存在则创建。"""
    with conn.cursor() as cur:
        cur.execute(CREATE_DRAMA_SQL)
    conn.commit()
    logger.info("表 %s 已就绪", DRAMA_TABLE)


def upsert_drama_rows(
    rows: List[Dict[str, Any]],
    sub_category: str,
    batch_date: Optional[date] = None,
    board_name: str = MANJU_BOARD_NAME,
) -> int:
    """
    同步将多条爬虫数据写入 drama 主表。
    返回成功处理的行数。
    """
    if not rows:
        return 0
    bd = batch_date or date.today()
    conn = None
    try:
        ensure_database()
        conn = get_connection()
        ensure_drama_tables(conn)
        written = 0
        with conn.cursor() as cur:
            for row in rows:
                drama_row = _crawler_row_to_drama(row, sub_category, bd, board_name)
                cur.execute(UPSERT_DRAMA_SQL, drama_row)
                written += 1
        conn.commit()
        logger.info("drama 写入 %d 条 (sub_category=%s)", written, sub_category)
        return written
    except Exception as e:
        if conn:
            try:
                conn.rollback()
            except Exception:
                pass
        logger.exception("drama 写入失败: %s", e)
        return 0
    finally:
        if conn:
            conn.close()


def async_save_to_drama(
    rows: List[Dict[str, Any]],
    sub_category: str,
    batch_date: Optional[date] = None,
    board_name: str = MANJU_BOARD_NAME,
) -> threading.Thread:
    """
    在后台线程中异步写入 drama 主表，不阻塞主爬虫线程。
    返回 Thread 对象，调用方可在收尾时 join(timeout=30)。
    """
    rows_copy = list(rows)  # 拷贝，防止主线程后续修改影响异步写入

    def _worker():
        upsert_drama_rows(rows_copy, sub_category, batch_date, board_name)

    t = threading.Thread(target=_worker, daemon=True, name="drama-save")
    t.start()
    logger.debug("已启动异步写库线程，本批 %d 条", len(rows_copy))
    return t


# ─────────────────────────────────────────────────────────────────────────────
# search_drama（搜索短剧主表）+ search_drama_ep（搜索短剧集表）
# ─────────────────────────────────────────────────────────────────────────────

SEARCH_DRAMA_TABLE    = "search_drama"
SEARCH_DRAMA_EP_TABLE = "search_drama_ep"

CREATE_SEARCH_DRAMA_SQL = """
CREATE TABLE IF NOT EXISTS search_drama (
  id              BIGINT       AUTO_INCREMENT PRIMARY KEY,
  batch_date      DATE         NOT NULL                    COMMENT '数批次日期，如 2024-03-05',
  drama_title     VARCHAR(512) NOT NULL                    COMMENT '漫剧名称',
  heat_value_raw  VARCHAR(128) DEFAULT NULL                COMMENT '热度值（原始），如 5380万热度',
  heat_value      BIGINT       DEFAULT NULL                COMMENT '热度值（计算型），如 53800000',
  created_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uk_search_drama (batch_date, drama_title)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='搜索短剧主表';
"""

CREATE_SEARCH_DRAMA_EP_SQL = """
CREATE TABLE IF NOT EXISTS search_drama_ep (
  id                  BIGINT AUTO_INCREMENT PRIMARY KEY,
  search_drama_id     BIGINT       NOT NULL                    COMMENT '关联 search_drama.id',
  ep_no               INT          NOT NULL DEFAULT 1           COMMENT '集数',
  collect_count       BIGINT       DEFAULT NULL                 COMMENT '收藏数',
  comment_count       BIGINT       DEFAULT NULL                 COMMENT '评论数',
  like_count          BIGINT       DEFAULT NULL                 COMMENT '点赞数',
  share_count         BIGINT       DEFAULT NULL                 COMMENT '分享数',
  created_at          DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at          DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uk_search_drama_ep (search_drama_id, ep_no),
  CONSTRAINT fk_search_drama_ep FOREIGN KEY (search_drama_id) REFERENCES search_drama (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='搜索短剧集表';
"""

UPSERT_SEARCH_DRAMA_SQL = """
INSERT INTO search_drama (batch_date, drama_title, heat_value_raw, heat_value)
VALUES (%(batch_date)s, %(drama_title)s, %(heat_value_raw)s, %(heat_value)s)
ON DUPLICATE KEY UPDATE
  id             = LAST_INSERT_ID(id),
  heat_value_raw = VALUES(heat_value_raw),
  heat_value     = VALUES(heat_value)
"""

UPSERT_SEARCH_DRAMA_EP_SQL = """
INSERT INTO search_drama_ep (
  search_drama_id, ep_no, collect_count, comment_count, like_count, share_count
) VALUES (
  %(search_drama_id)s, %(ep_no)s, %(collect_count)s, %(comment_count)s,
  %(like_count)s, %(share_count)s
)
ON DUPLICATE KEY UPDATE
  collect_count = COALESCE(VALUES(collect_count), collect_count),
  comment_count = COALESCE(VALUES(comment_count), comment_count),
  like_count    = COALESCE(VALUES(like_count),    like_count),
  share_count   = COALESCE(VALUES(share_count),   share_count)
"""


def ensure_search_drama_tables(conn) -> None:
    """确保 search_drama 和 search_drama_ep 两张表均已存在，不存在则创建。"""
    with conn.cursor() as cur:
        cur.execute(CREATE_SEARCH_DRAMA_SQL)
        cur.execute(CREATE_SEARCH_DRAMA_EP_SQL)
    conn.commit()
    logger.info("表 %s / %s 已就绪", SEARCH_DRAMA_TABLE, SEARCH_DRAMA_EP_TABLE)


def upsert_search_drama_row(
    drama_title: str,
    heat_value_raw: Optional[str],
    batch_date: Optional[date] = None,
) -> Optional[int]:
    """
    将搜索到的短剧信息写入 search_drama 主表。
    返回该行的 id（新插入或已存在），供后续写集表时关联。
    写入失败时返回 None。
    """
    bd = batch_date or date.today()
    heat_val = _parse_metric_value(heat_value_raw)
    row = {
        "batch_date":     bd,
        "drama_title":    drama_title[:512],
        "heat_value_raw": heat_value_raw[:128] if heat_value_raw else None,
        "heat_value":     heat_val,
    }
    conn = None
    try:
        ensure_database()
        conn = get_connection()
        ensure_search_drama_tables(conn)
        with conn.cursor() as cur:
            cur.execute(UPSERT_SEARCH_DRAMA_SQL, row)
            drama_id = cur.lastrowid
        conn.commit()
        logger.info("search_drama 写入成功: id=%s title=%s", drama_id, drama_title[:40])
        return drama_id
    except Exception as e:
        if conn:
            try:
                conn.rollback()
            except Exception:
                pass
        logger.exception("search_drama 写入失败: %s", e)
        return None
    finally:
        if conn:
            conn.close()


def batch_upsert_search_drama_eps(
    search_drama_id: int,
    ep_list: List[Dict[str, Any]],
) -> int:
    """
    批量将各集指标写入 search_drama_ep 表。

    ep_list 每项格式：
        {ep_no, collect_count, comment_count, like_count, share_count}

    返回成功写入的行数。
    """
    if not ep_list:
        return 0
    conn = None
    try:
        ensure_database()
        conn = get_connection()
        ensure_search_drama_tables(conn)
        written = 0
        with conn.cursor() as cur:
            for ep in ep_list:
                ep_no = ep.get("ep_no")
                if ep_no is None:
                    continue
                ep_row = {
                    "search_drama_id": search_drama_id,
                    "ep_no":           int(ep_no),
                    "collect_count":   int(ep["collect_count"]) if ep.get("collect_count") is not None else None,
                    "comment_count":   int(ep["comment_count"]) if ep.get("comment_count") is not None else None,
                    "like_count":      int(ep["like_count"])    if ep.get("like_count")    is not None else None,
                    "share_count":     int(ep["share_count"])   if ep.get("share_count")   is not None else None,
                }
                cur.execute(UPSERT_SEARCH_DRAMA_EP_SQL, ep_row)
                written += 1
        conn.commit()
        logger.info("search_drama_ep 写入 %d 条 (search_drama_id=%s)", written, search_drama_id)
        return written
    except Exception as e:
        if conn:
            try:
                conn.rollback()
            except Exception:
                pass
        logger.exception("search_drama_ep 写入失败: %s", e)
        return 0
    finally:
        if conn:
            conn.close()


def save_crawler_results_to_db(
    data: Dict[str, Dict[str, List[Dict[str, Any]]]],
    batch_date: Optional[date] = None,
) -> int:
    """
    将 run_crawler 返回的 data（嵌套字典：board_name -> sub_category -> [items]）写入 short_drama 表。
    board_name 和 sub_category 都写入数据库。返回写入行数。
    """
    if not MYSQL_DATABASE:
        logger.warning("未配置 MYSQL_DATABASE，跳过数据库写入")
        return 0
    batch_date = batch_date or date.today()
    rows: List[Dict[str, Any]] = []
    for board_name, sub_data in data.items():
        # sub_data 是字典：{sub_category: [items]}
        if not isinstance(sub_data, dict):
            logger.warning("跳过 %s：数据结构不是字典，而是 %s", board_name, type(sub_data))
            continue
        for sub_cat, items in sub_data.items():
            if not isinstance(items, list):
                logger.warning("跳过 %s/%s：数据类型不是列表，而是 %s", board_name, sub_cat, type(items))
                continue
            for item in items:
                if isinstance(item, dict):
                    rows.append(_crawler_row_to_short_drama(item, sub_cat, batch_date, board_name))
                else:
                    logger.warning("跳过 %s/%s 第 %d 条：数据类型不是字典，而是 %s", board_name, sub_cat, len(rows), type(item))
    if not rows:
        return 0
    conn = None
    try:
        ensure_database()
        conn = get_connection()
        ensure_table(conn)
        with conn.cursor() as cur:
            for r in rows:
                cur.execute(INSERT_SQL, r)
        conn.commit()
        logger.info("已写入 short_drama 共 %d 条", len(rows))
        return len(rows)
    except Exception as e:
        if conn:
            conn.rollback()
        logger.exception("写入 short_drama 失败: %s", e)
        raise
    finally:
        if conn:
            conn.close()
