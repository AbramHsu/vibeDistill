"""
数据库操作封装。
提供大V、视频、评论、观点画像的 CRUD 方法。
"""
import sqlite3
import os
from pathlib import Path
from datetime import datetime

DB_DIR = Path(__file__).resolve().parent.parent / "data"
DB_PATH = DB_DIR / "distill_bigv.db"


def get_connection() -> sqlite3.Connection:
    DB_DIR.mkdir(exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    """初始化数据库，执行 schema.sql + 增量迁移"""
    conn = get_connection()
    schema_path = Path(__file__).resolve().parent / "schema.sql"
    schema = schema_path.read_text(encoding="utf-8")
    conn.executescript(schema)
    # ── 增量迁移 ──
    for col in (
        "ALTER TABLE big_vs ADD COLUMN platform_user_id TEXT NOT NULL DEFAULT ''",
        "ALTER TABLE videos ADD COLUMN local_file TEXT DEFAULT ''",
        "ALTER TABLE videos ADD COLUMN is_downloaded INTEGER DEFAULT 0",
        "ALTER TABLE videos ADD COLUMN is_analyzed INTEGER DEFAULT 0",
    ):
        try:
            conn.execute(col)
        except sqlite3.OperationalError:
            pass  # 列已存在
    conn.commit()
    conn.close()


def get_or_create_platform(name: str, display_name: str) -> int:
    conn = get_connection()
    cur = conn.execute("SELECT id FROM platforms WHERE name = ?", (name,))
    row = cur.fetchone()
    if row:
        conn.close()
        return row["id"]
    cur = conn.execute(
        "INSERT INTO platforms (name, display_name) VALUES (?, ?)",
        (name, display_name),
    )
    conn.commit()
    pid = cur.lastrowid
    conn.close()
    return pid


def get_or_create_big_v(platform_id: int, name: str, home_url: str,
                        platform_user_id: str = "") -> tuple[int, bool]:
    """
    返回 (big_v_id, is_new)。is_new 表示是否首次创建。
    platform_user_id: 平台侧用户 ID（抖音 sec_uid），用于精确过滤/删除
    """
    conn = get_connection()
    cur = conn.execute(
        "SELECT id FROM big_vs WHERE platform_id = ? AND home_url = ?",
        (platform_id, home_url),
    )
    row = cur.fetchone()
    if row:
        conn.execute(
            "UPDATE big_vs SET name = ?, updated_at = datetime('now', 'localtime') WHERE id = ?",
            (name, row["id"]),
        )
        conn.commit()
        conn.close()
        return row["id"], False
    cur = conn.execute(
        "INSERT INTO big_vs (platform_id, name, home_url, platform_user_id) VALUES (?, ?, ?, ?)",
        (platform_id, name, home_url, platform_user_id),
    )
    conn.commit()
    bid = cur.lastrowid
    conn.close()
    return bid, True


def get_existing_video_ids(big_v_id: int) -> set[str]:
    """获取已下载完成的 platform_video_id 集合（用于增量判断，跳过重复下载）。"""
    conn = get_connection()
    rows = conn.execute(
        "SELECT platform_video_id FROM videos WHERE big_v_id = ? AND is_downloaded = 1",
        (big_v_id,),
    ).fetchall()
    conn.close()
    return {r["platform_video_id"] for r in rows}


def get_undownloaded_video_ids(big_v_id: int) -> set[str]:
    """获取已有元数据但未下载的 platform_video_id 集合（崩后恢复用）。"""
    conn = get_connection()
    rows = conn.execute(
        "SELECT platform_video_id FROM videos WHERE big_v_id = ? AND is_downloaded = 0",
        (big_v_id,),
    ).fetchall()
    conn.close()
    return {r["platform_video_id"] for r in rows}


def insert_video(big_v_id: int, platform_video_id: str, title: str, url: str,
                 like_count: int = 0, comment_count: int = 0,
                 published_at: str = "", local_file: str = "") -> int:
    conn = get_connection()
    cur = conn.execute(
        """INSERT OR IGNORE INTO videos
           (big_v_id, platform_video_id, title, url, like_count, comment_count, published_at, local_file)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (big_v_id, platform_video_id, title, url, like_count, comment_count,
         published_at, local_file),
    )
    conn.commit()
    vid = cur.lastrowid
    conn.close()
    return vid


def update_video_transcript(video_id: int, transcript: str):
    conn = get_connection()
    conn.execute(
        "UPDATE videos SET transcript = ? WHERE id = ?", (transcript, video_id),
    )
    conn.commit()
    conn.close()


def update_video_viewpoint(video_id: int, viewpoint: str):
    conn = get_connection()
    conn.execute(
        "UPDATE videos SET viewpoint = ? WHERE id = ?", (viewpoint, video_id),
    )
    conn.commit()
    conn.close()


def update_video_downloaded(video_id: int, local_file: str):
    """标记视频已下载完成。"""
    conn = get_connection()
    conn.execute(
        "UPDATE videos SET local_file = ?, is_downloaded = 1 WHERE id = ?",
        (local_file, video_id),
    )
    conn.commit()
    conn.close()


def update_video_analyzed(video_id: int, transcript: str, viewpoint: str):
    """标记视频已分析完成（转写+观点提取）。"""
    conn = get_connection()
    conn.execute(
        "UPDATE videos SET transcript = ?, viewpoint = ?, is_analyzed = 1 WHERE id = ?",
        (transcript, viewpoint, video_id),
    )
    conn.commit()
    conn.close()


def insert_comment(video_id: int, platform_comment_id: str, author: str,
                   text: str, digg_count: int = 0, reply_count: int = 0):
    conn = get_connection()
    conn.execute(
        """INSERT OR IGNORE INTO comments
           (video_id, platform_comment_id, author, text, digg_count, reply_count)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (video_id, platform_comment_id, author, text, digg_count, reply_count),
    )
    conn.commit()
    conn.close()


def get_big_v_by_id(big_v_id: int) -> dict | None:
    conn = get_connection()
    row = conn.execute(
        """SELECT b.*, p.name AS platform_name, p.display_name AS platform_display
           FROM big_vs b JOIN platforms p ON b.platform_id = p.id
           WHERE b.id = ?""",
        (big_v_id,),
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def get_videos_by_big_v(big_v_id: int) -> list[dict]:
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM videos WHERE big_v_id = ? ORDER BY published_at DESC", (big_v_id,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_comments_by_video(video_id: int) -> list[dict]:
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM comments WHERE video_id = ? ORDER BY digg_count DESC", (video_id,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def upsert_viewpoint_summary(big_v_id: int, summary_text: str):
    conn = get_connection()
    existing = conn.execute(
        "SELECT id FROM viewpoint_summaries WHERE big_v_id = ?", (big_v_id,)
    ).fetchone()
    if existing:
        conn.execute(
            "UPDATE viewpoint_summaries SET summary_text = ?, generated_at = datetime('now', 'localtime') WHERE id = ?",
            (summary_text, existing["id"]),
        )
    else:
        conn.execute(
            "INSERT INTO viewpoint_summaries (big_v_id, summary_text) VALUES (?, ?)",
            (big_v_id, summary_text),
        )
    conn.commit()
    conn.close()


def get_all_big_vs(platform_name: str | None = None) -> list[dict]:
    """获取所有大V，可按平台筛选"""
    conn = get_connection()
    if platform_name:
        rows = conn.execute(
            """SELECT b.*, p.name AS platform_name, p.display_name AS platform_display
               FROM big_vs b JOIN platforms p ON b.platform_id = p.id
               WHERE p.name = ? ORDER BY b.updated_at DESC""",
            (platform_name,),
        ).fetchall()
    else:
        rows = conn.execute(
            """SELECT b.*, p.name AS platform_name, p.display_name AS platform_display
               FROM big_vs b JOIN platforms p ON b.platform_id = p.id
               ORDER BY p.name, b.updated_at DESC""",
        ).fetchall()
    conn.close()
    return [dict(r) for r in rows]
