"""重置下载失败视频的 is_downloaded=0"""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from db.repository import get_connection

conn = get_connection()
bad = conn.execute(
    "SELECT id, platform_video_id, title FROM videos WHERE is_downloaded=1 AND local_file=''"
).fetchall()
print(f"需要重置: {len(bad)} 个视频")
for r in bad:
    tid = r["platform_video_id"][:16]
    ttl = r["title"][:30] if r["title"] else "(无标题)"
    print(f"  ID={r['id']}  {tid}...  {ttl}")

conn.execute("UPDATE videos SET is_downloaded=0 WHERE is_downloaded=1 AND local_file=''")
conn.commit()
affected = conn.execute("SELECT changes()").fetchone()[0]
conn.close()
print(f"已重置 {affected} 个视频的 is_downloaded=0")
