"""
抖音大V爬虫。
使用 Playwright + 项目自带 Chromium 打开大V主页，拦截 API 获取视频列表和评论。

参考项目:
- viralRadar (E:/viralRadar/douyin_spider.py): API 拦截 + DOM fallback +
  多轮滚动 + 风控检测 + 随机停顿拟人化
- Cookie 独立存储于本项目 chrome_data/ 目录，不与 viralRadar 共用

浏览器: 优先使用项目自带的 chrome-win64/chrome.exe，保证环境一致
"""
import time
import json
import random
import re
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

from .base import SpiderBase, BigVCrawlResult, VideoInfo

# 项目自带的 Chromium 浏览器路径（与 viralRadar 用法一致但版本独立）
import os as _os
_CHROME_DIR = Path(__file__).resolve().parent.parent / "chrome-win64"
CHROME_PATH = str(_CHROME_DIR / "chrome.exe")
# 验证浏览器存在
if not _os.path.exists(CHROME_PATH):
    print(f"[WARN] 未找到项目自带浏览器: {CHROME_PATH}")
    print(f"   请确认 chrome-win64/chrome.exe 存在于项目目录")
    # 尝试查找 chrome-win64 目录下的 chrome.exe
    _alt = list(_CHROME_DIR.glob("*.exe"))
    if _alt:
        CHROME_PATH = str(_alt[0])
        print(f"   改用: {CHROME_PATH}")


def _rand_pause(min_s: float = 1.5, max_s: float = 4.0):
    """拟人化随机停顿（参考 viralRadar _rand_pause）"""
    time.sleep(random.uniform(min_s, max_s))


class DouyinSpider(SpiderBase):

    @property
    def platform_name(self) -> str:
        return "douyin"

    def __init__(self, chrome_data_dir: str | Path | None = None):
        if chrome_data_dir is None:
            chrome_data_dir = Path(__file__).resolve().parent.parent / "chrome_data"
        self.chrome_data_dir = Path(chrome_data_dir)
        self.chrome_data_dir.mkdir(exist_ok=True)
        self._browser = None
        self._context = None

    def _ensure_browser(self):
        """
        连接 Chrome 浏览器：
        1. 优先连已有 Chrome（:9222 CDP）—— 用户手动登录后的 Chrome 可以复用
        2. 否则用 subprocess.Popen 自启一个独立 Chrome（不绑 Playwright 生命周期）
        无论哪种模式，close() 都只断开 CDP，不关 Chrome 窗口
        """
        if self._context is not None:
            return

        self._playwright = sync_playwright().start()
        self._context = None

        # ── 方案A：连已有 Chrome（切窗口不影响） ──
        import socket
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            s.settimeout(1)
            s.connect(('127.0.0.1', 9222))
            s.close()
            print("[CHROME] 检测到运行中的 Chrome (:9222)，通过 CDP 连接")
            self._browser = self._playwright.chromium.connect_over_cdp("http://127.0.0.1:9222")
            self._context = self._browser.contexts[0] if self._browser.contexts else self._browser.new_context()
            self._context.add_init_script(
                "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
            )
            print("[CHROME] CDP 连接成功")
            return
        except Exception:
            pass

        # ── 方案B：Popen 自启 Chrome（独立进程，窗口归 OS 管，切窗口不崩） ──
        import subprocess as _sp
        chrome_path = CHROME_PATH
        user_dir = str(self.chrome_data_dir)
        print(f"[CHROME] 自启独立 Chrome: {chrome_path}")
        _sp.Popen([
            chrome_path,
            f"--user-data-dir={user_dir}",
            "--remote-debugging-port=9222",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-blink-features=AutomationControlled",
            "--disable-infobars",
            "--disable-gpu",
            "--disable-software-rasterizer",
            "--disable-background-timer-throttling",
            "--disable-renderer-backgrounding",
            "--disable-background-networking",
        ], stdout=_sp.DEVNULL, stderr=_sp.DEVNULL)

        # 等 Chrome 启动 + CDP 就绪（最多 15s）
        for _ in range(15):
            time.sleep(1)
            try:
                self._browser = self._playwright.chromium.connect_over_cdp("http://127.0.0.1:9222")
                self._context = self._browser.contexts[0] if self._browser.contexts else self._browser.new_context()
                self._context.add_init_script(
                    "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
                )
                print("[CHROME] CDP 连接成功")
                return
            except Exception:
                continue

        raise RuntimeError("Chrome 启动失败（15s 超时），检查 chrome-win64/chrome.exe")

    def _extract_sec_uid(self, home_url: str) -> str:
        """从主页 URL 提取 sec_uid（抖音用户唯一标识）"""
        # 支持格式: https://www.douyin.com/user/MS4wLjAB...
        m = re.search(r"/user/([A-Za-z0-9_-]+)", home_url)
        if m:
            return m.group(1)
        raise ValueError(f"无法从URL提取用户ID: {home_url}")

    def _wait_for_page_ready(self, page, api_items: list, timeout_seconds: int = 5) -> bool:
        """
        等待页面加载完成并检查风控。
        - 有 API 数据 → 尽快返回（后续用 API 数据）
        - 触发风控 → 等用户手动解除
        - 超时无 API 数据 → 也返回 True（后续有 DOM/__INITIAL_STATE__ 后备提取）
        """
        for _ in range(timeout_seconds // 3):
            _rand_pause(2, 4)
            if len(api_items) > 0:
                return True
            # 检测是否触发风控/登录墙（只看 URL，不看 body—中文页面经常误判）
            if "captcha" in page.url.lower() or "verify" in page.url.lower():
                print("[WARN] 触发风控/验证，请手动完成...（等待最长 60s）")
                for _ in range(30):
                    time.sleep(2)
                    if len(api_items) > 0:
                        print("[OK]  风控解除")
                        return True
                    # 风控已解除但 API 数据还没来（只看 URL）
                    try:
                        if "captcha" not in page.url.lower() and "verify" not in page.url.lower():
                            print("[OK]  风控解除（页面已跳转），等待 API 数据...")
                            # 等页面稳定，最多再等 30s
                            for _ in range(15):
                                time.sleep(2)
                                if len(api_items) > 0:
                                    return True
                            # 没 API 数据也没关系，后面有 fallback
                            return True
                    except Exception:
                        pass
                return False  # 风控未解除
        # 没 API 数据也返回 True，由下游的 DOM 后备提取处理
        print(f"[INFO]  页面已加载但 API 拦截未命中（api_items={len(api_items)}），启用 DOM 后备提取...")
        return True

    def _intercept_video_list(self, page, seen_ids: set) -> tuple[list[dict], dict]:
        """
        拦截用户主页的视频列表 API。
        返回 (collected, pagination)，pagination 含 url/cursor/has_more 用于手动翻页。
        """
        collected = []
        pagination = {"url": "", "cursor": 0, "has_more": False}

        def handler(response):
            try:
                url = response.url
                # 跳过静态资源
                if url.endswith((".js", ".css", ".png", ".jpg", ".webp", ".svg", ".woff", ".woff2")):
                    return
                content_type = response.headers.get("content-type", "")
                if "json" not in content_type and not url.endswith(".json"):
                    return
                # 尝试解析 JSON
                try:
                    data = response.json()
                except Exception:
                    return
                if not isinstance(data, dict):
                    return
                # 调试：打印 JSON 响应的 URL 和顶层 key
                _keys = list(data.keys())
                if not any(k in data for k in ("aweme_list", "data")):
                    if "aweme" in url or "douyin" in url:
                        print(f"   [API]  跳过（无匹配字段）: {url[-50:]}  keys={_keys}")
                    return
                aweme_list = data.get("aweme_list") or data.get("data")
                if isinstance(aweme_list, list):
                    # 记录分页信息
                    if "max_cursor" in data:
                        pagination["cursor"] = data["max_cursor"]
                        pagination["url"] = url
                        pagination["has_more"] = data.get("has_more", False)
                    _has_more = data.get("has_more", "?")
                    print(f"   [API]  匹配到列表: {len(aweme_list)} 条  has_more={_has_more}  {url[-100:]}")
                    for item in aweme_list:
                        info = item.get("aweme_info", item)
                        aid = info.get("aweme_id", "")
                        if aid and aid not in seen_ids:
                            seen_ids.add(aid)
                            collected.append(info)
            except BaseException:
                pass

        page.on("response", handler)
        return collected, pagination

    @staticmethod
    def _extract_from_initial_state(page, seen_ids: set) -> list[dict]:
        """
        从页面 window.__INITIAL_STATE__ 提取视频数据（API 拦截失败时的后备方案）。
        抖音 SPA 页面初次加载时会把视频数据塞进这个全局变量。
        """
        try:
            raw = page.evaluate("""() => {
                try { return JSON.stringify(window.__INITIAL_STATE__); } catch(e) { return null; }
            }""")
            if not raw:
                return []
            state = json.loads(raw)
            # 递归搜索 aweme_list
            aweme_list = state.get("aweme_list", [])
            if not aweme_list:
                for key in ("user", "profile", "home", "post", "videoList", "list"):
                    section = state.get(key, {})
                    if isinstance(section, dict):
                        aweme_list = section.get("aweme_list") or section.get("list") or []
                        if aweme_list:
                            break
            items = []
            for item in aweme_list:
                info = item.get("aweme_info", item)
                aid = info.get("aweme_id", "")
                if aid and aid not in seen_ids:
                    seen_ids.add(aid)
                    items.append(info)
            if items:
                print(f"   [FALLBACK]  __INITIAL_STATE__ 提取到 {len(items)} 个视频")
            return items
        except Exception as e:
            print(f"   [WARN]  __INITIAL_STATE__ 解析失败: {e}")
            return []

    @staticmethod
    def _extract_from_dom(page, seen_ids: set) -> list[dict]:
        """
        终极后备：从页面 DOM 中提取 /video/XXXXX 链接。
        只拿到 ID，不影响后续逐个开页观看的逻辑。
        """
        try:
            aids = page.evaluate("""() => {
                const links = document.querySelectorAll('a[href*="/video/"]');
                return [...new Set(
                    Array.from(links).map(a => {
                        const m = a.href.match(/\\/video\\/(\\d+)/);
                        return m ? m[1] : null;
                    }).filter(Boolean)
                )];
            }""")
            items = []
            for aid in aids:
                if aid not in seen_ids:
                    seen_ids.add(aid)
                    items.append({"aweme_id": aid})
            if items:
                print(f"   [FALLBACK]  DOM 提取到 {len(items)} 个视频链接")
            return items
        except Exception as e:
            print(f"   [WARN]  DOM 提取视频失败: {e}")
            return []

    @staticmethod
    def _author_matches(item: dict, target_sec_uid: str) -> bool:
        """
        检查视频的作者是否匹配目标 sec_uid。
        不匹配则跳过（防止 API 混入推荐流内容）。
        """
        if not target_sec_uid:
            return True
        info = item.get("aweme_info", item)
        author = info.get("author") or {}
        aid = info.get("aweme_id", "")
        author_sec = author.get("sec_uid", "")
        if not author_sec:
            author_sec = info.get("author_sec_uid", "")
        if not author_sec:
            return True
        if author_sec != target_sec_uid:
            print(f"   [SKIP]  {aid[:8]}...  author≠target（{author_sec[:20]}... ≠ {target_sec_uid[:20]}...）")
            return False
        return True

    @staticmethod
    def _try_extract_dl_url(response, _dl_url: list):
        """尝试从 API 响应中提取视频下载地址（响应拦截回调）。"""
        if _dl_url[0]:
            return  # 已经有了，跳过
        try:
            url = response.url
            if "aweme/detail" not in url and "aweme_id" not in url:
                return
            ct = response.headers.get("content-type", "")
            if "json" not in ct:
                return
            _d = response.json()
            if not isinstance(_d, dict):
                return
            # 支持多种 response 结构
            _ad = _d.get("aweme_detail") or _d.get("data") or _d
            if isinstance(_ad, dict):
                _pa = (_ad.get("video") or {}).get("play_addr") or {}
                _ul = _pa.get("url_list") or []
                if _ul:
                    _dl_url[0] = _ul[0]
        except:
            pass

    def _parse_video_from_api(self, item: dict) -> VideoInfo | None:
        """从API返回的单个视频数据中提取 VideoInfo"""
        try:
            # 兼容两种数据结构
            info = item.get("aweme_info", item)
            aid = info.get("aweme_id", "")
            if not aid:
                return None

            desc = info.get("desc", "") or info.get("title", "") or ""
            stats = info.get("statistics") or {}
            like_count = int(stats["digg_count"]) if stats.get("digg_count") is not None else 0
            comment_count = int(stats["comment_count"]) if stats.get("comment_count") is not None else 0
            create_time = info.get("create_time", 0)

            # 格式化发布时间
            published_at = ""
            if create_time:
                from datetime import datetime
                published_at = datetime.fromtimestamp(create_time).strftime("%Y-%m-%d %H:%M:%S")

            # 获取下载地址
            video_info = info.get("video") or {}
            play_addr = video_info.get("play_addr") or {}
            url_list = play_addr.get("url_list") or []
            download_url = url_list[0] if url_list else ""

            video_url = f"https://www.douyin.com/video/{aid}"

            return VideoInfo(
                platform_video_id=aid,
                title=desc[:200],
                url=video_url,
                like_count=like_count,
                comment_count=comment_count,
                published_at=published_at,
                download_url=download_url,
            )
        except Exception as e:
            print(f"   [WARN]  解析视频数据失败: {e}")
            return None

    def _crawl_comments(self, page, aweme_id: str, max_comments: int = 30) -> list[dict]:
        """
        抓取视频的前 N 条热门评论。
        策略：先拦截 API，再通过浏览器内部 fetch() 补充。
        """
        intercepted = []

        def comment_handler(response):
            try:
                url = response.url
                if "comment/list" in url and aweme_id in url:
                    data = response.json()
                    if isinstance(data, dict):
                        intercepted.append(data)
            except BaseException:
                pass

        page.on("response", comment_handler)

        # 滚动到评论区
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        _rand_pause(2, 3)

        # 点击"点击加载更多"（如果有）
        try:
            page.evaluate("""() => {
                const all = document.querySelectorAll('div, button, span');
                for (const el of all) {
                    if (el.textContent.trim() === '点击加载更多') {
                        el.click();
                        return true;
                    }
                }
                return false;
            }""")
        except Exception:
            pass

        _rand_pause(2, 3)

        # 通过浏览器内部 fetch 直接调用评论 API（已登录态）
        try:
            more_data = page.evaluate(f"""async () => {{
                const resp = await fetch(
                    'https://www.douyin.com/aweme/v1/web/comment/list/?aweme_id={aweme_id}&cursor=0&count=30',
                    {{credentials: 'include', headers: {{'Accept': 'application/json'}}}}
                );
                return await resp.json();
            }}""")
            if more_data and more_data.get("comments"):
                intercepted.append(more_data)
        except Exception as e:
            print(f"   [WARN]  fetch 评论失败: {e}")

        # 解析评论
        seen_cids = set()
        comments = []
        for payload in intercepted:
            for c in payload.get("comments", []):
                cid = c.get("cid", "")
                if cid and cid not in seen_cids:
                    seen_cids.add(cid)
                    comments.append({
                        "cid": cid,
                        "text": c.get("text", ""),
                        "digg_count": c.get("digg_count", 0),
                        "reply_count": c.get("reply_comment_total", 0),
                        "author": c.get("user", {}).get("nickname", ""),
                    })

        # 按点赞数排序取前30
        comments.sort(key=lambda x: x["digg_count"], reverse=True)
        return comments[:max_comments]

    def crawl_big_v(self, home_url: str, existing_video_ids: set[str],
                    target_sec_uid: str = "",
                    skip_watch_ids: set[str] | None = None,
                    on_video_added=None, on_video_done=None,
                    manual_video_ids: list[str] | None = None,
                    big_v_name: str | None = None) -> BigVCrawlResult:
        """
        target_sec_uid: 目标大V的 sec_uid。传此参数后，只提取属于该用户的视频
        skip_watch_ids: 这些视频跳过"假装观看"10-15s（之前已存元数据但未下完）
        on_video_added: 刚解析出元数据就回调，此时只有元数据还没下载
        on_video_done:  每个视频下载+评论完成后调用
        manual_video_ids: 手动提供视频 ID 列表，跳过滚动直接处理
        big_v_name: 大V昵称。传此参数后，直接用作文件夹名，不依赖 DOM 提取
        """
        self._ensure_browser()
        page = self._context.new_page()

        try:
            # 提取用户 ID
            sec_uid = self._extract_sec_uid(home_url)
            if not target_sec_uid:
                target_sec_uid = sec_uid
            print(f"[SEARCH]  目标大V: {target_sec_uid[:20]}...")

            # 注册 API 拦截
            seen_ids = set(existing_video_ids)
            api_items, _pagination = self._intercept_video_list(page, seen_ids)

            # 访问主页
            page.goto(home_url, wait_until="domcontentloaded")

            # 等待页面加载（含风控检测）
            if not self._wait_for_page_ready(page, api_items):
                print("[WARN]  页面加载超时或无法获取视频列表")
                return BigVCrawlResult(name="", home_url=home_url)

            # 确保页面稳定
            try:
                page.wait_for_load_state("networkidle", timeout=5000)
            except Exception:
                pass

            # 风控解除后检查：页面可能跳到了登录用户的首页，需要重新导航
            _current_url = page.url
            if target_sec_uid and target_sec_uid not in _current_url:
                print(f"[RE-NAV]  页面跳转到非目标地址，重新导航到主页")
                page.goto(home_url, wait_until="domcontentloaded")
                try:
                    page.wait_for_load_state("networkidle", timeout=15000)
                except Exception:
                    pass

            # 获取大V昵称（用于文件夹名）
            if big_v_name:
                _folder_name = re.sub(r'[\\/:*?"<>|]', '', big_v_name).strip() or "unknown"
            else:
                _folder_name = "unknown"
                try:
                    _ne = page.locator(".account-info .name, .user-info .nickname, .ProfileHeader .nickname")
                    if _ne.count() > 0:
                        _raw_name = _ne.first.inner_text().strip()
                        if _raw_name:
                            _folder_name = re.sub(r'[\\/:*?"<>|]', '', _raw_name).strip()
                except Exception:
                    pass
            print(f"[BIGV]  大V昵称: {_folder_name}")

            # 缩略函数：拼接下载目录（含大V名字文件夹）
            def _dl_dir(vid: str) -> Path:
                return (Path(__file__).resolve().parent.parent / "downloads" / "douyin"
                        / _folder_name / vid[:8])

            # ── 如果提供了手动视频 ID 列表，直跳转处理 ──
            if manual_video_ids:
                print(f"[MANUAL]  手动模式: {len(manual_video_ids)} 个视频")
                already_processed = set(existing_video_ids)
                for _mid in manual_video_ids:
                    if _mid in already_processed:
                        print(f"   [SKIP]  {_mid[:12]}...  已下载")
                        continue
                    _url = f"https://www.douyin.com/video/{_mid}"
                    print(f"   [VID]  {_mid[:12]}...")
                    try:
                        _vp = self._context.new_page()
                        # 打开视频页，获取下载地址
                        _dl_url = [""]
                        _vp.on("response", lambda resp: self._try_extract_dl_url(resp, _dl_url))
                        _vp.goto(_url, wait_until="domcontentloaded")
                        _rand_pause(6, 10)

                        # 如果拦截没拿到，直接在浏览器里 fetch 视频详情 API
                        if not _dl_url[0]:
                            try:
                                _detail = _vp.evaluate(f"""async () => {{
                                    try {{
                                        const r = await fetch(
                                            '/aweme/v1/web/aweme/detail/?aweme_id={_mid}',
                                            {{credentials: 'include', headers: {{'Accept': 'application/json'}}}}
                                        );
                                        const d = await r.json();
                                        const src = d.aweme_detail || d.data || d;
                                        if (src) {{
                                            const pa = (src.video || {{}}).play_addr || {{}};
                                            const ul = pa.url_list || [];
                                            if (ul[0]) return ul[0];
                                        }}
                                        // 试试 feed API（另一种端点）
                                        const r2 = await fetch(
                                            '/aweme/v1/web/aweme/feed/?aweme_id={_mid}',
                                            {{credentials: 'include', headers: {{'Accept': 'application/json'}}}}
                                        );
                                        const d2 = await r2.json();
                                        const list = d2.aweme_list || d2.data || [];
                                        if (list.length) {{
                                            const item = list[0].aweme_info || list[0];
                                            const pa = (item.video || {{}}).play_addr || {{}};
                                            const ul = pa.url_list || [];
                                            if (ul[0]) return ul[0];
                                        }}
                                        return '';
                                    }} catch(e) {{ return ''; }}
                                }}""")
                                if _detail:
                                    _dl_url[0] = _detail
                                    print(f"      [API]  通过 fetch 拿到下载地址")
                            except Exception as _fe:
                                print(f"      [WARN]  fetch 详情失败: {_fe}")

                        # 如果还没拿到，尝试从页面 DOM 提取
                        if not _dl_url[0]:
                            try:
                                _dom_url = _vp.evaluate("""() => {
                                    // 找 video 标签的 src
                                    const v = document.querySelector('video');
                                    if (v && v.src && v.src.startsWith('http')) return v.src;
                                    // 找 source 标签
                                    const s = document.querySelector('source');
                                    if (s && s.src && s.src.startsWith('http')) return s.src;
                                    return '';
                                }""")
                                if _dom_url:
                                    _dl_url[0] = _dom_url
                                    print(f"      [DOM]  从页面 video 标签拿到下载地址")
                            except Exception as _de:
                                print(f"      [WARN]  DOM 提取失败: {_de}")

                        # 创建 VideoInfo
                        _vi = VideoInfo(
                            platform_video_id=_mid,
                            title="", url=_url,
                            like_count=0, comment_count=0,
                            published_at="", download_url=_dl_url[0],
                        )
                        if on_video_added:
                            on_video_added(_vi)
                        if _dl_url[0]:
                            _r = self.download_video(_dl_url[0], _dl_dir(_mid), _mid)
                            if _r:
                                _vi.local_path = _r
                        # 评论
                        _cm = self._crawl_comments(_vp, _mid)
                        _vi.comments = _cm
                        if on_video_done:
                            on_video_done(_vi)
                        _vp.close()
                        _rand_pause(10, 15)
                    except Exception as _e:
                        print(f"      [FAIL]  {_e}")
                return BigVCrawlResult(name="", home_url=home_url, videos=[])

            # ── 连续滚动 + 边滚边下的主循环 ──
            already_processed = set(existing_video_ids)  # DB 里已下载的，跳过
            all_videos: list[VideoInfo] = []
            stale_scrolls = 0
            MAX_STALE = 8   # 连续 N 轮滚动无新视频 → 到底了
            BURST = 12       # 每轮滚 12 次触发懒加载加载更老视频

            def _safe_scroll():
                """PageDown 按键模拟真人翻页，触发懒加载"""
                try:
                    page.keyboard.press("PageDown")
                except Exception:
                    _rand_pause(3, 5)
                    try:
                        page.keyboard.press("PageDown")
                    except Exception:
                        pass

            while stale_scrolls < MAX_STALE:
                # 在 api_items 中找还没见过的视频
                fresh_raw = [
                    item for item in api_items
                    if item.get("aweme_id", "") not in already_processed
                ]

                if not fresh_raw:
                    # 没新视频 → 尝试 API 分页（如果 has_more=true）
                    if _pagination["has_more"] and _pagination["url"]:
                        _next_url = re.sub(r'max_cursor=\d+', f'max_cursor={_pagination["cursor"]}', _pagination["url"])
                        print(f"   [PAGE]  分页获取: cursor={_pagination['cursor']}, has_more={_pagination['has_more']}")
                        try:
                            page.evaluate(f"fetch('{_next_url}', {{credentials: 'include'}}).then(r => r.json()).catch(() => void 0)")
                            _rand_pause(3.0, 4.0)
                        except Exception as _pe:
                            print(f"   [WARN]  分页请求失败: {_pe}")
                    else:
                        # 没新视频且无分页 → 滚一批触发懒加载
                        print(f"   [SCROLL]  无新视频（api_items={len(api_items)}, processed={len(already_processed)}），滚动第 {stale_scrolls+1}/{MAX_STALE} 轮")
                        for _ in range(BURST):
                            _safe_scroll()
                            _rand_pause(4.0, 5.5)
                        _rand_pause(6.0, 8.0)
                    stale_scrolls += 1
                    continue

                stale_scrolls = 0

                # 解析这一批新视频
                batch: list[VideoInfo] = []
                for item in fresh_raw:
                    aid = item.get("aweme_id", "")
                    already_processed.add(aid)  # 标记已见，不重复处理
                    if aid in existing_video_ids:
                        continue  # DB 已有（recovery 在 on_video_added 里处理）
                    if not self._author_matches(item, target_sec_uid):
                        continue
                    vi = self._parse_video_from_api(item)
                    if vi:
                        batch.append(vi)

                if not batch:
                    continue

                # 元数据入 DB
                if on_video_added:
                    for v in batch:
                        try:
                            on_video_added(v)
                        except Exception as e:
                            print(f"   [WARN]  on_video_added 回调异常: {e}")

                # 逐个打开视频页 → 下载 + 观看 + 评论
                for v in batch:
                    try:
                        video_page = self._context.new_page()
                        video_page.goto(v.url, wait_until="domcontentloaded")

                        # 安全检查
                        _curr_url = video_page.url
                        if "/video/" not in _curr_url and "/note/" not in _curr_url:
                            print(f"   [SKIP]  页面非视频页: {_curr_url}")
                            video_page.close()
                            continue

                        # 下载 + 观看
                        _is_recovery = skip_watch_ids and v.platform_video_id in skip_watch_ids
                        _dl_thread_local = None
                        if v.download_url:
                            def _do_one_dl():
                                result = self.download_video(v.download_url, _dl_dir(v.platform_video_id), v.platform_video_id)
                                if result:
                                    v.local_path = result
                            _dl_thread_local = threading.Thread(target=_do_one_dl)
                            _dl_thread_local.start()

                        if _is_recovery and _dl_thread_local:
                            _dl_thread_local.join()
                        else:
                            _rand_pause(10, 15)
                            if _dl_thread_local:
                                _dl_thread_local.join()

                        # 评论
                        comments = self._crawl_comments(video_page, v.platform_video_id)
                        for ci, cm in enumerate(comments[:5]):
                            print(f"      [VIEW]  看评论 {ci+1}: {cm['text'][:30]}...")
                            _rand_pause(0.8, 2.0)

                        v.comments = comments
                        print(f"      [CMT]  共 {len(comments)} 条评论")

                        if on_video_done:
                            try:
                                on_video_done(v)
                            except Exception as e:
                                print(f"      [WARN]  on_video_done 回调异常: {e}")

                        video_page.close()
                        _rand_pause(2, 4)
                    except Exception as e:
                        print(f"      [FAIL]  处理视频异常: {e}")

                all_videos.extend(batch)
                print(f"\n[BATCH]  ✅ 处理了 {len(batch)} 个视频，累计 {len(all_videos)} 个（api_items={len(api_items)}）\n")

                # 每 ~15 个视频休息 30-60s（模拟真人刷手机停顿，防风控）
                _prev = len(all_videos) - len(batch)
                if _prev // 15 < len(all_videos) // 15:
                    _rest = random.uniform(30, 60)
                    print(f"   [REST]  已处理 {len(all_videos)} 个，休息 {_rest:.0f}s...")
                    time.sleep(_rest)

            print(f"\n[DONE]  滚动结束（连续 {MAX_STALE} 轮无新视频），共处理 {len(all_videos)} 个视频")

            # 从页面获取大V昵称
            big_v_name = ""
            try:
                name_el = page.locator(".account-info .name, .user-info .nickname, .ProfileHeader .nickname")
                if name_el.count() > 0:
                    big_v_name = name_el.first.inner_text().strip()
            except Exception:
                pass

            return BigVCrawlResult(
                name=big_v_name or sec_uid,
                home_url=home_url,
                videos=all_videos,
            )

        finally:
            page.close()

    def download_video(self, download_url: str, save_dir: str | Path,
                       filename: str) -> str | None:
        """
        下载视频到本地（requests + 浏览器级 headers，参考 viralRadar）。
        返回本地文件路径，失败返回 None。
        """
        import requests
        save_dir = Path(save_dir)
        save_dir.mkdir(parents=True, exist_ok=True)
        save_path = save_dir / f"{filename}.mp4"

        if save_path.exists():
            print(f"   [FILE]  视频已存在，跳过下载: {save_path.name}")
            return str(save_path)

        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
            "Referer": "https://www.douyin.com/",
        }

        try:
            print(f"   [DL]  下载视频: {save_path.name}")
            resp = requests.get(download_url, headers=headers, stream=True, timeout=300)
            if resp.status_code == 200:
                total = 0
                with open(save_path, "wb") as f:
                    for chunk in resp.iter_content(chunk_size=8192):
                        if chunk:
                            f.write(chunk)
                            total += len(chunk)
                mb = total / 1024 / 1024
                print(f"   [OK]  下载完成: {save_path.name} ({mb:.1f}MB)")
                return str(save_path)
            else:
                print(f"   [WARN]  下载失败 HTTP {resp.status_code}")
                return None
        except Exception as e:
            print(f"   [WARN]  下载异常: {e}")
            return None

    def close(self):
        """
        断开 CDP 连接，但保留 Chrome 窗口。
        playwright.stop() 在某些版本下会关掉 CDP 连接的浏览器，所以不调它。
        """
        if self._context:
            try:
                for page in self._context.pages:
                    page.close()
            except Exception:
                pass
            self._context = None
        # 不调 self._playwright.stop() —— 子进程退出后 OS 会自动清理，
        # 而调了反而会通过 CDP 把 Chrome 一起关掉
        # 不关浏览器！Chrome 窗口独立运行
