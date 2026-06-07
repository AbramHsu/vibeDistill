"""
爬虫抽象基类。
所有平台爬虫需继承 SpiderBase，实现 crawl_big_v 方法。
"""
from abc import ABC, abstractmethod
from typing import Optional


class VideoInfo:
    """单个视频的爬取结果"""
    def __init__(self, platform_video_id: str, title: str, url: str,
                 like_count: int = 0, comment_count: int = 0,
                 published_at: str = "",
                 download_url: str = "",
                 local_path: str = "",
                 comments: Optional[list[dict]] = None):
        self.platform_video_id = platform_video_id
        self.title = title
        self.url = url
        self.like_count = like_count
        self.comment_count = comment_count
        self.published_at = published_at
        self.download_url = download_url
        self.local_path = local_path  # 下载后的本地路径
        # comments: [{"cid": str, "text": str, "digg_count": int,
        #             "author": str, "reply_count": int}, ...]
        self.comments = comments or []


class BigVCrawlResult:
    """一个完整的大V爬取结果"""
    def __init__(self, name: str, home_url: str, videos: Optional[list[VideoInfo]] = None):
        self.name = name
        self.home_url = home_url
        self.videos = videos or []


class SpiderBase(ABC):
    """所有平台爬虫的基类"""

    @property
    @abstractmethod
    def platform_name(self) -> str:
        """返回平台标识: douyin / xiaohongshu / weixin"""
        ...

    @abstractmethod
    def crawl_big_v(self, home_url: str, existing_video_ids: set[str],
                    max_videos: int = 50) -> BigVCrawlResult:
        """
        爬取大V主页的最新视频。
        - existing_video_ids: 已在 DB 中的 video_id 集合，用于增量判断
        - max_videos: 最多爬取视频数
        返回 BigVCrawlResult（仅含新视频）。
        """
        ...

    @abstractmethod
    def close(self):
        """释放浏览器资源"""
        ...
