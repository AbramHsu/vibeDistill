"""
独立爬虫脚本：启动 chrome-win64，爬大V主页，每处理完一个视频立即写入数据库。

用法:
  .venv/Scripts/python crawl_big_v.py <主页URL> [chrome_data_dir]

例:
  .venv/Scripts/python crawl_big_v.py https://www.douyin.com/user/MS4wLjABAAAA...
"""
import sys, os, json, re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from spiders.douyin import DouyinSpider
from db.repository import (
    init_db, get_or_create_platform, get_or_create_big_v,
    get_existing_video_ids, get_undownloaded_video_ids,
    insert_video, insert_comment,
    update_video_downloaded, get_connection,
)


def run_crawl(home_url: str, chrome_data_dir: str | None = None,
              manual_video_ids: list[str] | None = None,
              big_v_name: str | None = None) -> dict:
    """
    运行完整爬虫流程，每处理完一个视频立即写入数据库。
    返回摘要 dict: {big_v_id, big_v_name, new_video_ids: list[str], errors: list[str]}
    """
    if chrome_data_dir is None:
        chrome_data_dir = str(ROOT / "chrome_data")

    init_db()

    # 解析平台 / 用户
    m = re.search(r"/user/([A-Za-z0-9_-]+)", home_url)
    uid = m.group(1) if m else ""
    platform_id = get_or_create_platform("douyin", "抖音")
    big_v_id, is_new = get_or_create_big_v(platform_id, big_v_name or "未知", home_url,
                                            platform_user_id=uid)
    existing_ids = get_existing_video_ids(big_v_id) if not is_new else set()
    recovery_ids = get_undownloaded_video_ids(big_v_id) if not is_new else set()
    skip_watch_ids = recovery_ids.copy()  # 恢复模式的视频跳过"假装观看"

    print(f"[START] big_v_id={big_v_id}, "
          f"existing={len(existing_ids)}, recovery={len(recovery_ids)}", flush=True)

    new_ids: list[str] = []
    _vid_map: dict[str, int] = {}  # platform_video_id → DB video_id
    crawl_errors: list[str] = []
    _spider_name = ""  # 爬虫从页面提取的昵称（区别于函数参数 big_v_name）

    def on_video_added(v):
        """刚解析出元数据就存 DB（is_downloaded=0），崩了也不丢记录。"""
        vid = insert_video(
            big_v_id=big_v_id,
            platform_video_id=v.platform_video_id,
            title=v.title,
            url=v.url,
            like_count=v.like_count,
            comment_count=v.comment_count,
            published_at=v.published_at,
            local_file="",  # 文件还没下
        )
        if vid:
            _vid_map[v.platform_video_id] = vid
            new_ids.append(v.platform_video_id)
            print(f"   [META] ✓ {v.platform_video_id[:12]}…  元数据已存", flush=True)
        elif v.platform_video_id in recovery_ids:
            # INSERT OR IGNORE → 已存在（崩后恢复），查找已有 ID
            row = get_connection().execute(
                "SELECT id FROM videos WHERE platform_video_id = ? AND big_v_id = ?",
                (v.platform_video_id, big_v_id),
            ).fetchone()
            if row:
                _vid_map[v.platform_video_id] = row["id"]
                new_ids.append(v.platform_video_id)
                print(f"   [RECOVER] ✓ {v.platform_video_id[:12]}…  恢复模式", flush=True)

    def on_video_done(v):
        """下载+评论完成后，更新下载标记 + 存评论。"""
        db_id = _vid_map.get(v.platform_video_id)
        if not db_id:
            return
        # 只在真正下载到文件时标记 is_downloaded=1
        if v.local_path:
            _local = Path(v.local_path).relative_to(ROOT).as_posix()
            update_video_downloaded(db_id, _local)
        # 评论无论如何都存
        if v.comments:
            for c in v.comments:
                insert_comment(
                    video_id=db_id,
                    platform_comment_id=c["cid"],
                    author=c["author"],
                    text=c["text"],
                    digg_count=c["digg_count"],
                    reply_count=c["reply_count"],
                )
        _dl_ok = "下载" if v.local_path else "下载失败"
        print(f"   [DB]  ✓ {v.platform_video_id[:12]}…  ({_dl_ok}+{len(v.comments)} 条评论)",
              flush=True)

    spider = DouyinSpider(chrome_data_dir=chrome_data_dir)
    try:
        result = spider.crawl_big_v(
            home_url, existing_ids,
            target_sec_uid=uid,
            skip_watch_ids=skip_watch_ids,
            on_video_added=on_video_added,
            on_video_done=on_video_done,
            manual_video_ids=manual_video_ids,
            big_v_name=big_v_name,  # ← 用函数参数的值，不会提前被清空
        )
        _spider_name = result.name
    except Exception as e:
        import traceback
        crawl_errors.append(str(e))
        traceback.print_exc()
    finally:
        spider.close()

    # 更新大V昵称（优先用爬虫提取的，其次用函数参数）
    _final_name = _spider_name or big_v_name or "未知"
    if _final_name and not _final_name.startswith("MS4wLjAB"):
        conn = get_connection()
        conn.execute(
            "UPDATE big_vs SET name = ?, updated_at = datetime('now', 'localtime') WHERE id = ?",
            (_final_name, big_v_id),
        )
        conn.commit()
        conn.close()

    return {
        "big_v_id": big_v_id,
        "big_v_name": _final_name,
        "new_video_ids": new_ids,
        "errors": crawl_errors,
    }


def main():
    if len(sys.argv) < 2:
        print(f"用法: python {Path(__file__).name} <抖音主页URL> [chrome_data目录]",
              file=sys.stderr)
        sys.exit(1)

    home_url = sys.argv[1]
    chrome_data = sys.argv[2] if len(sys.argv) > 2 else str(ROOT / "chrome_data")
    result = run_crawl(home_url, chrome_data)

    print(f"\n[DONE] big_v_id={result['big_v_id']}, "
          f"新视频: {len(result['new_video_ids'])}")
    if result["errors"]:
        print(f"[ERROR] {len(result['errors'])}: {result['errors'][-1]}")

    json.dump(result, sys.stdout, ensure_ascii=False)
    print()


if __name__ == "__main__":
    main()
