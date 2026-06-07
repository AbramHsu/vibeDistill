"""
手动模式: 直接传视频 ID 列表，跳过滚动搜索，逐个下载+评论。

用法:
  1. 在 Chrome 大V主页按 F12 → Console 粘贴以下代码获取所有视频 ID:
     copy([...new Set([...document.querySelectorAll('a[href*="/video/"]')]
       .map(a=>a.href.match(/\/video\/(\d+)/)?.[1]).filter(Boolean))])

  2. 粘贴到 ids.json:
     ["7641986406440570", "7641608326068948260", ...]

  3. 运行:
     .venv\Scripts\python crawl_manual.py <大V主页URL> ids.json
"""
import sys, json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from crawl_big_v import run_crawl


def main():
    if len(sys.argv) < 3:
        print("用法: python crawl_manual.py <大V主页URL> <ids.json>")
        print("")
        print("  python crawl_manual.py https://www.douyin.com/user/... ids.json")
        sys.exit(1)

    home_url = sys.argv[1]
    ids_file = Path(sys.argv[2])
    if not ids_file.exists():
        print(f"[ERROR] 文件不存在: {ids_file}")
        sys.exit(1)

    video_ids = json.loads(ids_file.read_text(encoding="utf-8"))
    if not isinstance(video_ids, list):
        print("[ERROR] JSON 文件必须是一个数组")
        sys.exit(1)

    print(f"[MANUAL]  从 {ids_file.name} 读取到 {len(video_ids)} 个视频 ID")

    # 过滤掉已下载的
    from db.repository import init_db, get_existing_video_ids, get_or_create_platform, get_or_create_big_v
    init_db()
    import re as _re
    _m = _re.search(r"/user/([A-Za-z0-9_-]+)", home_url)
    _uid = _m.group(1) if _m else ""
    _pid = get_or_create_platform("douyin", "抖音")
    _bid, _ = get_or_create_big_v(_pid, "未知", home_url, platform_user_id=_uid)
    _existing = get_existing_video_ids(_bid)
    new_ids = [vid for vid in video_ids if vid not in _existing]
    print(f"[MANUAL]  已下载 {len(video_ids) - len(new_ids)} 个，需处理 {len(new_ids)} 个")

    result = run_crawl(home_url, manual_video_ids=new_ids)

    print(f"\n[DONE]  新增视频: {len(result['new_video_ids'])} 个")
    if result["errors"]:
        print(f"[ERROR] {len(result['errors'])}: {result['errors'][-1]}")


if __name__ == "__main__":
    main()
