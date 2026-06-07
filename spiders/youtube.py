"""
YouTube 爬虫。
使用 yt-dlp 获取频道视频列表、下载视频、提取评论。
无需浏览器自动化，但需网络代理（TUN）访问 YouTube。

防风控措施：
- 每次操作间随机延迟 3-8 秒
- 使用 Android 客户端标识（比 Web 更宽松）
- 限制并发，单线程串行处理
- 可配置代理（走系统 HTTP_PROXY 或 TUN 模式）
"""
import re
import sys
import time
import random
import subprocess
import json
from pathlib import Path
from typing import Optional, Callable

from spiders.base import SpiderBase, VideoInfo, BigVCrawlResult


# 默认 yt-dlp 参数模板
YT_DLP_OPTS = {
    # 用 android 客户端，风控更松
    "extractor_args": {"youtube": ["player_client=android"]},
    # 不下载视频（flat 模式只用 --flat-playlist）
    "quiet": True,
    "no_warnings": True,
    "extract_flat": False,
}


class YouTubeSpider(SpiderBase):
    """YouTube 爬虫"""

    def __init__(self, proxy: Optional[str] = None,
                 cookies_browser: Optional[str] = None):
        """
        cookies_browser: 如 "chrome"，让 yt-dlp 用浏览器 Cookie 认证（绕过 bot 检测）
        """
        self.proxy = proxy
        self.cookies_browser = cookies_browser
        self._channel_url = ""
        self._ytdlp_cmd = self._find_ytdlp()

    @staticmethod
    def _find_ytdlp() -> str:
        """找到有效的 yt-dlp 可执行文件路径。"""
        # 1. 项目根目录的 yt-dlp.exe（用户手动下载的）
        project_exe = str(Path(__file__).resolve().parent.parent / "yt-dlp.exe")
        if Path(project_exe).exists():
            try:
                r = subprocess.run([project_exe, "--version"],
                                   capture_output=True, text=True, timeout=10)
                if r.returncode == 0 and r.stdout.strip():
                    return project_exe
            except Exception:
                pass
        # 2. 直接调用 yt-dlp（PATH 里的）
        return "yt-dlp.exe"

    @property
    def platform_name(self) -> str:
        return "youtube"

    # ── 工具方法 ─────────────────────────────────────────────────

    def _ytdlp_base_args(self, with_cookies: bool = False) -> list[str]:
        """所有 yt-dlp 命令的基础参数。"""
        args = [self._ytdlp_cmd, "--no-warnings", "--js-runtimes", "node"]
        if with_cookies:
            # 优先用项目根目录的 Cookie 文件（由 _export_cookies_pw.py 生成）
            cookie_file = Path(__file__).resolve().parent.parent / "youtube_cookies.txt"
            if cookie_file.exists():
                args += ["--cookies", str(cookie_file)]
            elif self.cookies_browser:
                args += ["--cookies-from-browser", self.cookies_browser]
        return args

    def _run_ytdlp(self, url: str, args: list[str] | None = None,
                   extract_flat: bool = False) -> str:
        """运行 yt-dlp 并返回 stdout。"""
        cmd = self._ytdlp_base_args(with_cookies=False)
        if self.proxy:
            cmd += ["--proxy", self.proxy]
        if extract_flat:
            cmd.append("--flat-playlist")
        if args:
            cmd += args
        cmd.append(url)

        result = subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8",
            timeout=300,
        )
        if result.returncode != 0:
            raise RuntimeError(
                f"yt-dlp 失败 (exit={result.returncode}): "
                f"{result.stderr[:300]}"
            )
        return result.stdout

    def _random_delay(self, min_s: float = 3.0, max_s: float = 8.0):
        """模仿人类操作间隔。"""
        time.sleep(random.uniform(min_s, max_s))

    # ── 获取视频列表 ─────────────────────────────────────────────

    @staticmethod
    def _normalize_channel_url(url: str) -> str:
        """确保 URL 以 /videos 结尾（否则 yt-dlp 返回的是子播放列表而非视频列表）。"""
        url = url.rstrip("/")
        if not url.endswith("/videos") and not url.endswith("/shorts"):
            url += "/videos"
        return url

    def get_video_list(self, channel_url: str) -> list[VideoInfo]:
        """
        用 yt-dlp --flat-playlist 获取频道全部视频。
        返回 VideoInfo 列表（仅元数据，不含下载路径/评论）。
        """
        channel_url = self._normalize_channel_url(channel_url)
        print(f"   [LIST] fetching video list: {channel_url}", flush=True)
        stdout = self._run_ytdlp(
            channel_url,
            args=[
                "--flat-playlist",
                "--dump-single-json",
                "--playlist-end", "-1",  # 不限数量
            ],
        )

        data = json.loads(stdout)
        entries = data.get("entries", [])
        videos = []
        for e in entries:
            if not e or e.get("_type") not in ("video", "url"):
                continue
            vid = e.get("id", "")
            if not vid:
                continue
            title = e.get("title", "") or ""
            # 构造标准 YouTube 视频 URL
            url = f"https://www.youtube.com/watch?v={vid}"
            published = e.get("upload_date", "") or ""
            # upload_date 格式: YYYYMMDD → YYYY-MM-DD
            if len(published) == 8:
                published = f"{published[:4]}-{published[4:6]}-{published[6:]}"

            # 点赞数在 flat 模式下不可用，后面下载阶段补齐
            videos.append(VideoInfo(
                platform_video_id=vid,
                title=title,
                url=url,
                like_count=e.get("view_count", 0) or 0,
                comment_count=0,
                published_at=published,
            ))

        print(f"   [LIST] got {len(videos)} videos", flush=True)
        return videos

    # ── 下载视频 ─────────────────────────────────────────────────

    def download_video(self, video: VideoInfo, output_dir: str) -> str:
        """
        用 yt-dlp 下载单个视频到本地。
        先试 720p，失败则自动降级（不限格式）。
        返回本地文件路径，失败返回空字符串。
        """
        outtmpl = str(Path(output_dir) / "%(id)s.%(ext)s")
        print(f"   [DL]  下载中...", flush=True)

        for attempt, fmt in [(1, "best[height<=720]"), (2, "best")]:
            try:
                cmd = self._ytdlp_base_args(with_cookies=True) + ["-f", fmt,
                       "-o", outtmpl, "--no-playlist", "--quiet"]
                if self.proxy:
                    cmd += ["--proxy", self.proxy]
                cmd.append(video.url)

                subprocess.run(cmd, capture_output=True, text=True,
                               timeout=600, check=True)

                # 找到实际下载的文件（mp4 或 webm）
                base_dir = Path(output_dir)
                for f in base_dir.glob(f"{video.platform_video_id}.*"):
                    if f.suffix in (".mp4", ".webm", ".mkv"):
                        return str(f)

                # 没找到文件
                print(f"   [WARN]  下载完成但找不到文件", flush=True)
                return ""
            except subprocess.TimeoutExpired:
                print(f"   [WARN]  下载超时", flush=True)
                if attempt == 2:
                    return ""
            except Exception as e:
                if attempt == 2:
                    print(f"   [WARN]  下载失败: {e}", flush=True)
                    return ""
                print(f"   [WARN]  720p 失败，尝试不限格式...", flush=True)
                continue
        return ""

    # ── 提取评论 ─────────────────────────────────────────────────

    def extract_comments(self, video_url: str, max_count: int = 30) -> list[dict]:
        """
        用 yt-dlp --write-comments 提取热门评论，按点赞排序取前 max_count 条。
        返回: [{"cid": str, "author": str, "text": str,
                  "digg_count": int, "reply_count": int}, ...]
        """
        print(f"   [COMMENTS] extracting...", flush=True)
        try:
            cmd = self._ytdlp_base_args(with_cookies=True) + [
                   "--write-comments",
                   "--dump-single-json",
                   "--skip-download",
                   "--no-playlist", "--quiet",
                   "--extractor-args",
                   f"youtube:player_client=android;max_comments={max_count * 2}",
                   ]
            if self.proxy:
                cmd += ["--proxy", self.proxy]
            cmd.append(video_url)

            result = subprocess.run(
                cmd, capture_output=True, timeout=300,
            )
            if result.returncode != 0:
                stderr = result.stderr.decode("utf-8", errors="replace")[:200]
                print(f"   [WARN]  yt-dlp 非零退出 ({stderr})", flush=True)
                print(f"   [WARN]  但尝试从输出中提取评论...", flush=True)

            # yt-dlp 输出可能包含非 UTF-8 二进制数据，需健壮解码
            raw = result.stdout
            # 找到 JSON 开始位置（跳过二进制前缀）
            json_start = raw.find(b"{")
            if json_start < 0:
                print(f"   [WARN]  评论输出不含 JSON", flush=True)
                return []
            data = json.loads(raw[json_start:].decode("utf-8", errors="replace"))
            raw_comments = data.get("comments") or []

            # 按点赞排序取前 max_count
            raw_comments.sort(key=lambda c: c.get("like_count", 0) or 0, reverse=True)
            top = raw_comments[:max_count]

            comments = []
            for c in top:
                comments.append({
                    "cid": c.get("id", ""),
                    "author": c.get("author", ""),
                    "text": c.get("text", "") or "",
                    "digg_count": c.get("like_count", 0),
                    "reply_count": c.get("reply_count", 0),
                })

            print(f"   [COMMENTS] got {len(comments)} comments", flush=True)
            return comments

        except Exception as e:
            print(f"   [WARN]  comment extraction exception: {e}", flush=True)
            return []

    # ── 主流程 ───────────────────────────────────────────────────

    def crawl_big_v(
        self, home_url: str,
        existing_video_ids: set[str],
        on_video_added: Optional[Callable[[VideoInfo], None]] = None,
        on_video_done: Optional[Callable[[VideoInfo], None]] = None,
        max_videos: int = 0,  # 0=不限
    ) -> BigVCrawlResult:
        """
        爬取 YouTube 频道视频。

        - home_url: YouTube 频道 URL（支持 /@handle 或 /channel/...）
        - existing_video_ids: 已下载完成的 video_id 集合（增量过滤）
        - on_video_added: 刚解析出元数据时回调（存 DB）
        - on_video_done: 下载+评论完成后回调（更新 DB）
        - max_videos: 最多处理几个新视频（0=不限）

        返回 BigVCrawlResult（仅含新处理的视频）。
        """
        from db.repository import get_connection, update_video_viewpoint

        self._channel_url = home_url

        # 获取频道名称
        channel_name = self._get_channel_name(home_url)
        print(f"🎯 频道: {channel_name}", flush=True)

        # 1. 获取全部视频列表
        all_videos = self.get_video_list(home_url)

        # 2. 过滤：只处理新视频
        new_videos = [v for v in all_videos
                      if v.platform_video_id not in existing_video_ids]
        # 按发布时间排序（旧的先处理，最新的放最后？不，按发布时间新->旧）
        new_videos.sort(key=lambda v: v.published_at, reverse=True)

        if max_videos > 0:
            new_videos = new_videos[:max_videos]

        print(f"🆕 新视频: {len(new_videos)} 个", flush=True)

        # 3. 逐个处理
        result = BigVCrawlResult(name=channel_name, home_url=home_url)
        output_base = Path("downloads") / "youtube" / channel_name

        for i, video in enumerate(new_videos):
            print(f"\n({i+1}/{len(new_videos)}) {video.title[:60]}", flush=True)

            # 回调：元数据已解析
            if on_video_added:
                on_video_added(video)

            # ── 下载视频 ──
            video_dir = output_base / video.platform_video_id[:8]
            video_dir.mkdir(parents=True, exist_ok=True)

            local_path = self.download_video(video, str(video_dir))
            video.local_path = local_path

            # ── 提取评论 ──
            comments = self.extract_comments(video.url, max_count=30)
            video.comments = comments

            # 从下载结果补全 like_count（yt-dlp 下载时能拿到真实数据）
            if local_path:
                self._enrich_video_metadata(video)

            # 回调：下载+评论完成
            if on_video_done:
                on_video_done(video)

            result.videos.append(video)

            # 防风控：每个视频处理完随机休息
            if i < len(new_videos) - 1:
                rest = random.uniform(5.0, 12.0)
                print(f"   😴 休息 {rest:.0f}s...", flush=True)
                time.sleep(rest)

        return result

    # ── 辅助方法 ─────────────────────────────────────────────────

    def _get_channel_name(self, channel_url: str) -> str:
        """提取频道显示名称。"""
        try:
            stdout = self._run_ytdlp(
                self._normalize_channel_url(channel_url),
                args=["--flat-playlist", "--dump-single-json",
                       "--playlist-end", "1"],
            )
            data = json.loads(stdout)
            # 优先用 channel 或 uploader 字段
            name = (data.get("channel") or data.get("uploader") or
                    data.get("title") or "未知频道")
            # 过滤非法文件名字符
            name = re.sub(r'[<>:"/\\|?*]', '', name).strip()
            return name[:50] or "未知频道"
        except Exception:
            return "未知频道"

    def _enrich_video_metadata(self, video: VideoInfo):
        """从本地文件用 yt-dlp 获取完整元数据（点赞数等）。"""
        try:
            stdout = self._run_ytdlp(
                video.url,
                args=["--dump-single-json", "--no-playlist"],
            )
            data = json.loads(stdout)
            video.like_count = data.get("like_count", video.like_count) or 0
            video.comment_count = data.get("comment_count", 0) or 0
        except Exception:
            pass

    def close(self):
        """YouTube 爬虫无需释放浏览器资源。"""
        pass
