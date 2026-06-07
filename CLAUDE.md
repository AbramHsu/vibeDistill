# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project: vibeDistill

大V风格蒸馏框架。爬取抖音/YouTube大V主页视频 → Whisper 转写 → DeepSeek 提取观点 → 风格仿写。开源爬虫+蒸馏方案，核心风格指令通过 ECS 在线服务提供。

## 技术栈

- Python 3.13 (独立 venv: `.venv/`)
- Playwright + Chrome for Testing v148 (`chrome-win64/`)
- Streamlit (本地操作界面)
- Whisper (语音转写)
- DeepSeek API (观点提取 + 文案生成)
- SQLite (本地存储)
- `requests` + 浏览器级 User-Agent/Referer (视频下载，参考 viralRadar)

## 项目结构

```
E:\distillBigV\
├── .venv/                      # 虚拟环境（独立）
├── chrome-win64/               # Chrome for Testing v148（项目自带浏览器）
├── chrome_data/                # Cookie 持久化（独立隔离）
├── downloads/                  # 视频缓存
├── logs/                       # 爬虫运行日志（永久保存，Ymd_HMS 格式）
├── data/
│   └── distill_bigv.db         # SQLite 数据库
├── spiders/
│   ├── base.py                 # SpiderBase 抽象基类
│   ├── douyin.py               # 抖音大V爬虫
│   └── youtube.py              # YouTube 大V爬虫（yt-dlp）
├── core/
│   ├── transcriber.py          # Whisper 语音转写
│   └── analyser.py             # DeepSeek 观点提取/文案生成
├── db/
│   ├── schema.sql              # 6 表（含 is_downloaded / is_analyzed）
│   └── repository.py           # CRUD（含 update_video_downloaded / update_video_analyzed）
├── app.py                      # Streamlit 本地操作界面（暗色主题）+ 子进程异步爬取/分析
├── crawl_big_v.py              # CLI 抖音爬虫入口（run_crawl 供 Streamlit 子进程调用）
├── crawl_youtube.py            # CLI YouTube 爬虫入口（run_crawl 供 Streamlit 子进程调用）
├── reset_failed_downloads.py   # 重置下载失败的视频标记
├── start-claude.ps1            # Claude Code 启动器（DeepSeek API）
├── start-streamlit.ps1         # Streamlit 启动器（带 DEEPSEEK_API_KEY）
├── _analyze_dan_koe.py         # CLI Dan Koe GPU 分析脚本
├── docs/
│   ├── user-guide.md           # 使用指南（启动/抓取/分析/仿写）
│   ├── superpowers/specs/      # 设计文档
│   └── deploy/
│       └── database-reference.md  # ECS 部署数据库参考
└── .gitignore
```

## 本地蒸馏流程

1. 启动 Streamlit: `.venv\Scripts\streamlit run app.py --server.port 8501`
2. 在界面输入大V抖音主页链接，点"开始抓取"
3. 爬虫自动：浏览主页→拦截API→连续滚动加载(边滚边下)→下载视频→抓取评论→边爬边存DB
4. **连续滚动**：取消 `max_videos` 限制，API 拦截 + 手动 fetch() 分页 + scroll 三管齐下，
   直到连续 8 轮无新视频为止。每 ~15 个视频休息 30-60s 防风控。
5. 支持增量更新：只处理新视频（`is_downloaded=1` 的跳过），崩后恢复（`is_downloaded=0` 的跳过观看）
6. 爬完后在大V详情页点"🎯 开始分析"→ Whisper转写 + DeepSeek观点提取 + 生成观点画像
7. **两阶段写 DB**：先存元数据（`is_downloaded=0`）→ 下载 → 标记完成（`is_downloaded=1`）
8. 同步到 ECS：把 `data/distill_bigv.db` 传到服务器

## 关键命令

| 操作 | 命令 |
|------|------|
| 启动 Streamlit（带 API Key） | `.\start-streamlit.ps1` |
| 启动 Streamlit（手动设 Key） | `.venv\Scripts\streamlit run app.py --server.port 8501`（需先设 `$env:DEEPSEEK_API_KEY`）|
| CLI 分析 Dan Koe | `.venv\Scripts\python _analyze_dan_koe.py` |
| 抖音爬虫 | `.venv\Scripts\python crawl_big_v.py <主页URL> [chrome_data目录]` |
| YouTube 爬虫 | `.venv\Scripts\python crawl_youtube.py <频道URL>` |
| 导出 YouTube Cookie | `.venv\Scripts\python _export_cookies_pw.py`（需先登录项目 Chrome） |
| 重置下载失败 | `.venv\Scripts\python reset_failed_downloads.py` |
| 启动 Claude Code | `.\start-claude.ps1` |
| ECS 数据库参考 | `docs/deploy/database-reference.md` |

## 架构设计

- **本地蒸馏**：爬虫+转写+观点提取+存储（Playwright/Whisper/DeepSeek/SQLite）
- **ECS 服务**：只读查询 DB + DeepSeek 文案生成 + navpage 计费（FastAPI + Vanilla JS SPA）
- **增量**：`platform_video_id` 去重，只处理新视频
- **计费**：通过 navpage API 扣费（X-API-Key 鉴权）
- **爬虫**：每次只处理一个大V，串行处理视频（边看边下），10-15s/视频
- **爬虫-分析分离**：爬虫只管下载（存评论），分析（Whisper+DeepSeek）由用户点按钮触发
- **三阶段状态**：
  - `is_downloaded`: 0=元数据已存 → 1=视频文件已下
  - `is_analyzed`: 0=未分析 → 1=已转写+观点提取
  - 分析按钮只处理 `is_downloaded=1 AND is_analyzed=0` 的视频
- **路径**：`local_file` 存相对 POSIX 路径（跨平台兼容），读取时 `ROOT / local_file` 自动适应当前 OS

## 项目状态 (2026-06-07 更新)

| 大V | 视频数 | 风格名 | 状态 |
|-----|--------|--------|------|
| 姜胡说 | 498 个已下载 / 498 个已分析 | 🧠 **知行派** | ✅ 分析完成 |
| 胡说老王 | 425 个已下载 / 425 个已分析 | 🌪️ **人间清醒** | ✅ 分析完成 |
| Dan Koe | 159 个已下载 / 154 个已分析 | 🔥 **觉醒派** | ✅ 主体完成（5 个视频文件空损坏跳过） |

## 风格仿写（2026-06-07 新增）

### 三个风格
从 transcript 样本中提取风格特征，经 DeepSeek 分析后生成完整的仿写指令：

| 风格名 | 来源 | 核心定位 |
|--------|------|---------|
| 🧠 **知行派** | 姜胡说 | 理性、行动导向，把复杂道理拆成可执行动作 |
| 🔥 **觉醒派** | Dan Koe | "残酷诚实"，哲学思辨驱动从沉睡中觉醒 |
| 🌪️ **人间清醒** | 胡说老王 | 用颠覆常识的真相帮人看透底层逻辑 |

### 关键文件
- `prompts/知行派.md` — 知行派完整风格指令（含可复用的 system prompt）
- `prompts/觉醒派.md` — 觉醒派完整风格指令
- `prompts/人间清醒.md` — 人间清醒完整风格指令
- `app.py` 仿写页面 — 侧边栏"✍️ 仿写"页面，选风格→输入原文→DeepSeek 仿写

### 生成方式
1. `_extract_samples.py` 从 DB 抽样每个大V 30 个 transcripts
2. `_generate_style_prompts.py` 分批调用 DeepSeek API 分析风格特征 → 合成为完整指令
3. 结果存入 `prompts/` 目录，ECD 部署只需此目录 + DeepSeek API Key，**无需数据库**

## Whisper GPU 分析 (2026-06-04 添加)

### 模型选择策略
- **base**（~140MB）：中文短视频（姜胡说）首选，飞快足够用
- **medium**（~1.5GB）：英文长视频（Dan Koe）推荐，比 large-v3 快 4 倍，精度只差 ~1.3% WER
- **large-v3**（~3GB）：仅当显存 ≥32GB（A100 等）才自动启用；RTX 3090（24GB）实测 medium 性价比最高
- GPU 自动检测 CUDA + VRAM，选择最优模型

### 自动语言检测
- 分析子进程自动检查大V名称：含 `Dan`/`Koe`/`YouTube` 等关键词的设 `language="en"`
- 其他大V设 `None`（Whisper 自动检测语言）
- 在 `core/transcriber.py` 的 `transcribe()` 方法通过参数控制

### 分析子进程注意事项
- `app.py` 的 `_analyze_code` 是外层 `f"""..."""` 字符串，内部代码的 `{...}` 会被外层 f-string 解释为插值表达式
- 子进程代码中**不能用 f-string**，必须用字符串拼接（`+`）或 `%` 格式化
- 所有 GPU 配置变量（`_model`、`_device` 等）在子进程中定义，不会泄露到模块级别

### 关键文件
- `core/transcriber.py` — Whisper 封装，支持 `device` 和 `language` 参数
- `app.py` lines ~560-661 — 分析子进程代码（`_analyze_code` f-string），含 GPU 自动配置
- `_analyze_dan_koe.py` — CLI 直跑分析脚本（无需 Streamlit）
- `start-streamlit.ps1` — 带 DEEPSEEK_API_KEY 环境变量的 Streamlit 启动器

## 文件目录结构

```
downloads/
├── douyin/
│   ├── 姜胡说/         ← 按大V昵称分类
│   │   └── {id[:8]}/{id}.mp4
│   └── 胡说老王/
└── youtube/
    └── Dan Koe/         ← YouTube 大V
        └── {id[:8]}/{id}.mp4
prompts/                  ← 风格仿写指令（ECS 部署只需要这个目录）
├── 知行派.md
├── 觉醒派.md
└── 人间清醒.md
```

## YouTube 特有知识点

### 下载流程
- 使用 yt-dlp（项目根目录的 `yt-dlp.exe`，从 GitHub Release 下载）
- **pip 安装的 `yt-dlp` 是假包**（功能不全），必须用独立的 exe
- 需要 **Chrome Cookie** 绕过 bot 检测：先用 Playwright 登录项目 Chrome（`chrome-win64` + `chrome_data`），再跑 `_export_cookies_pw.py` 导出
- 需要 **Node.js** 运行时解 JS challenge：`--js-runtimes node`
- 评论使用 `--write-comments`（不是 `--extract-comments`）

### Cookie 导出步骤
```
1. 启动项目 Chrome: chrome-win64\chrome.exe --user-data-dir=..\chrome_data
2. 登录 youtube.com
3. 导出 Cookie: .venv\Scripts\python _export_cookies_pw.py
```
导出的 `youtube_cookies.txt` 会被蜘蛛自动使用。

### 防风控
- 每个视频间随机延迟 5-12 秒
- 单线程串行处理
- 下载先试 720p，失败自动降级不限格式

| 操作 | 命令 |
|------|------|
| 启动 Streamlit | `.venv\Scripts\streamlit run app.py --server.port 8501` |
| 自动爬取 | `.venv\Scripts\python crawl_big_v.py <主页URL>` |
| 手动模式（指定 IDs） | `.venv\Scripts\python crawl_manual.py <主页URL> ids.json` |
| 提取视频 IDs（书签法） | F12 Console 或书签 JS 代码提取 |
| 分析（Whisper+DeepSeek） | Streamlit 界面点 🎯 开始分析 |
| 生成风格指令 | `.venv\Scripts\python _generate_style_prompts.py` |
| 重置下载失败 | `.venv\Scripts\python reset_failed_downloads.py` |
| 启动 Claude Code | `.\start-claude.ps1` |

## 关键改动历史 (2026-06-03)

### Chrome 连接重构
- 方案A：连已有 Chrome（:9222 CDP）——复用用户手动登录的浏览器
- 方案B：subprocess.Popen 自启独立 Chrome（窗口归 OS 管，切窗口不崩）
- close() 只断开 CDP，不关 Chrome 窗口

### 视频下载（参考 viralRadar）
- 从 API `play_addr.url_list[0]` 提取下载地址（与 viralRadar 一致）
- 使用 `requests.get` + `User-Agent: Chrome/120` + `Referer: https://www.douyin.com/`
- 后台线程并行下载，不阻塞假装观看

### 连续滚动抓取
- 取消 `max_videos` 限制
- 连续滚动 + 边滚边下：滚动→检查新视频→处理→再滚动
- API 分页：从初始响应拿到 `max_cursor`，用 `fetch()` 直接调下一页
- 滚动后备：`PageDown` 键盘翻页 + `scrollBy` 增量滚动触发懒加载
- 连续 8 轮无新视频自动结束

### 风控处理
- 检测：只看 URL（captcha/verify），不用 body text（中文内容误判）
- 等待：最长 60s，1 分钟没解除就走 fallback
- 重置导航：风控解除后检查 URL，跳到了首页就重导航回大V主页

### 日志持久化
- `logs/crawl_YYYYMMDD_HHMMSS.log` — 爬虫子进程所有输出
- `logs/analyze_YYYYMMDD_HHMMSS.log` — 分析子进程所有输出
- Tee 模式：同时写临时文件（Streamlit 界面读）和永久文件

### 手动视频 ID 列表模式
- `crawl_manual.py` — 给定 JSON 数组格式的视频 ID 列表，逐个下载+评论
- 跳过滚动/分页，直接处理每个视频
- 自动过滤已下载的（检查 `is_downloaded=1`）
- 配合书签法从页面提取全部 ID，绕过 API 分页限制

### 下载目录按大V昵称分类
- 路径: `downloads/douyin/{大V昵称}/{video_id[:8]}/{video_id}.mp4`
- 昵称从页面 DOM 自动提取，非法文件名字符自动过滤
- 迁移脚本 `migrate_files.py` 将旧文件搬入新目录
- DB 中 `local_file` 路径同步更新

### YouTube 集成 (2026-06-04)
- **Dan Koe** 频道: `https://www.youtube.com/@DanKoeTalks`（频道ID: `UCWXYDYv5STLk-zoxMP2I1Lw`，之前记录的 `UCV1g2qN7SuaFCsiRtxa2nFg` 是错的）
- 使用 `yt-dlp.exe`（项目根目录，从 GitHub Release 下载），**不要用 pip 装的假包**
- 爬虫: `spiders/youtube.py`，入口: `crawl_youtube.py`
- 获取视频列表需在 URL 后加 `/videos`（否则 yt-dlp 返回子播放列表）
- `--flat-playlist` 模式下条目 `_type` 为 `"url"` 而非 `"video"`
- 评论用 `--write-comments`（不是 `--extract-comments`）
- **Cookie**: 项目 Chrome（`chrome_data`）登录 YouTube 后，用 `_export_cookies_pw.py` 导出
- **JS 挑战**: 必须加 `--js-runtimes node`（需系统安装 Node.js）
- 下载先试 `best[height<=720]`，失败降级 `best`

### 风格仿写 & 浅色主题 (2026-06-07)
- **三个风格指令**：从 transcripts 抽样 → DeepSeek 分析风格特征 → 合成为完整指令（`prompts/*.md`）
- **仿写页面**：app.py 侧边栏新增"✍️ 仿写"页面，选风格→输入原文→调 DeepSeek 仿写
- **浅色主题**：CSS 由深色(`#0d1117`)改为浅色(`#f5f6f8`)，文字由灰白改为深黑(`#1a1d23`)，保留金色点缀
- **ECS 部署简化**：只需 `prompts/` 目录 + DeepSeek API Key，无需数据库

### 已知限制
- 抖音 Web API 只返回最新 ~36 个视频，翻页后混入推荐流（`author≠target` 被过滤）
- 更老的视频需要通过书签法手动提取 ID 列表
- 分析（Whisper+DeepSeek）爬虫-分析分离，需在 Streamlit 界面手动触发
- YouTube 部分视频需 Cookie + Node.js 才能下载（因 bot 检测）
- `yt-dlp --cookies-from-browser` 在 Windows 上有 DPAPI 解密问题，改用 Playwright 导出 Cookie 文件

## 计划

### DB 结构优化
- 多平台共存：platforms → big_vs → videos → comments
- 计划添加 `extra` JSON 字段存放平台特有数据（时长、播放量等）
- 统一 DB 文件 `data/distill_bigv.db`

### 后续方向
- [x] 姜胡说分析完成（Whisper base，498 个 ✅）
- [x] 胡说老王分析完成（Whisper base，425 个 ✅）
- [x] Dan Koe 主体分析完成（Whisper medium + GPU，154/159 ✅）
- [x] 风格提取：知行派 / 觉醒派 / 人间清醒
- [x] 仿写功能：app.py 新增仿写页面
- [ ] ECS 部署：prompts/ + 轻量 API 服务 + DeepSeek Key
