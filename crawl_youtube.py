"""
YouTube 爬虫入口脚本。

用法:
  .venv/Scripts/python crawl_youtube.py <频道URL>

例:
  .venv/Scripts/python crawl_youtube.py https://www.youtube.com/@DanKoe

需要代理（TUN 模式）才能访问 YouTube。
"""
import sys, os, json, re, time, random
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from spiders.youtube import YouTubeSpider
from db.repository import (
    init_db, get_or_create_platform, get_or_create_big_v,
    get_existing_video_ids, get_undownloaded_video_ids,
    insert_video, insert_comment,
    update_video_downloaded, get_connection,
)


def extract_channel_id(home_url: str) -> str:
    """从 YouTube URL 提取 channel_id 或 handle。"""
    # https://www.youtube.com/channel/UC...
    m = re.search(r"/channel/([^/?&]+)", home_url)
    if m:
        return m.group(1)
    # https://www.youtube.com/@handle
    m = re.search(r"youtube\.com/@([^/?&]+)", home_url)
    if m:
        return m.group(1)
    return ""


def run_crawl(home_url: str, proxy: str | None = None,
              max_videos: int = 0) -> dict:
    """
    运行 YouTube 完整爬虫流程。
    返回摘要 dict: {big_v_id, big_v_name, new_video_ids: list[str], errors: list[str]}
    """
    init_db()

    uid = extract_channel_id(home_url)
    platform_id = get_or_create_platform("youtube", "YouTube")
    big_v_id, is_new = get_or_create_big_v(platform_id, "未知", home_url,
                                            platform_user_id=uid)
    existing_ids = get_existing_video_ids(big_v_id) if not is_new else set()
    recovery_ids = get_undownloaded_video_ids(big_v_id) if not is_new else set()

    print(f"[START] big_v_id={big_v_id}, "
          f"existing={len(existing_ids)}, recovery={len(recovery_ids)}", flush=True)

    new_ids: list[str] = []
    _vid_map: dict[str, int] = {}
    crawl_errors: list[str] = []
    big_v_name = ""

    def on_video_added(v):
        """刚解析出元数据就存 DB（is_downloaded=0）。"""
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
            row = get_connection().execute(
                "SELECT id FROM videos WHERE platform_video_id = ? AND big_v_id = ?",
                (v.platform_video_id, big_v_id),
            ).fetchone()
            if row:
                _vid_map[v.platform_video_id] = row["id"]
                new_ids.append(v.platform_video_id)
                print(f"   [RECOVER] ✓ {v.platform_video_id[:12]}…  恢复模式", flush=True)

    def on_video_done(v):
        """下载+评论完成后，更新数据库。"""
        db_id = _vid_map.get(v.platform_video_id)
        if not db_id:
            return
        if v.local_path:
            _p = Path(v.local_path)
            if _p.is_absolute():
                _local = str(_p.relative_to(ROOT))
            else:
                _local = str(_p)
            _local = _local.replace("\\", "/")
            update_video_downloaded(db_id, _local)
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
        _dl_ok = "已下载" if v.local_path else "下载失败"
        print(f"   [DB]  ✓ {v.platform_video_id[:12]}…  ({_dl_ok}+{len(v.comments)} 条评论)",
              flush=True)

    spider = YouTubeSpider(proxy=proxy, cookies_browser="chrome")
    try:
        result = spider.crawl_big_v(
            home_url, existing_ids,
            on_video_added=on_video_added,
            on_video_done=on_video_done,
            max_videos=max_videos,
        )
        big_v_name = result.name
    except Exception as e:
        import traceback
        crawl_errors.append(str(e))
        traceback.print_exc()
    finally:
        spider.close()

    # 更新大V昵称
    if big_v_name:
        conn = get_connection()
        conn.execute(
            "UPDATE big_vs SET name = ?, updated_at = datetime('now', 'localtime') WHERE id = ?",
            (big_v_name, big_v_id),
        )
        conn.commit()
        conn.close()

    return {
        "big_v_id": big_v_id,
        "big_v_name": big_v_name,
        "new_video_ids": new_ids,
        "errors": crawl_errors,
    }


def main():
    if len(sys.argv) < 2:
        print(f"用法: python {Path(__file__).name} <YouTube频道URL>", file=sys.stderr)
        print(f"例:   python {Path(__file__).name} https://www.youtube.com/@DanKoe", file=sys.stderr)
        sys.exit(1)

    home_url = sys.argv[1]
    proxy = os.environ.get("HTTP_PROXY") or os.environ.get("HTTPS_PROXY")
    result = run_crawl(home_url, proxy=proxy)

    print(f"\n[DONE] big_v_id={result['big_v_id']}, "
          f"新视频: {len(result['new_video_ids'])}")
    if result["errors"]:
        print(f"[ERROR] {len(result['errors'])}: {result['errors'][-1]}")

    json.dump(result, sys.stdout, ensure_ascii=False)
    print()


if __name__ == "__main__":
    main()
