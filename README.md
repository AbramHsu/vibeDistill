<p align="center">
  <img src="https://img.shields.io/badge/python-3.13-blue" alt="Python 3.13">
  <img src="https://img.shields.io/badge/license-MIT-green" alt="License MIT">
</p>

<h1 align="center">大V蒸馏 · vibeDistill</h1>

<p align="center">
  爬取大V视频 → Whisper 转写 → DeepSeek 提取观点 → 仿写生成<br>
  把大V的"风格"变成可复用的 AI 指令
</p>

---

## 目录

- [是什么](#是什么)
- [项目架构](#项目架构)
- [快速开始](#快速开始)
- [使用流程](#使用流程)
- [开源 vs 闭源](#开源-vs-闭源)
- [文件结构](#文件结构)
- [许可证](#许可证)

---

## 是什么

**vibeDistill** 是一个大V内容蒸馏框架，把你关注的创作者的视频内容，通过"爬取 → 转写 → 分析 → 风格化"的流程，提炼出可复用的风格指令。

### 核心能力

| 阶段 | 功能 | 技术 |
|------|------|------|
| 🕷️ 爬取 | 自动浏览大V主页，滚动加载全部视频，拦截 API 获取数据 | Playwright |
| 📝 转写 | 将视频语音转为文字 | Whisper (base/medium/large-v3) |
| 🧠 分析 | 提取每个视频的核心观点，生成综合观点画像 | DeepSeek API |
| ✍️ 仿写 | 基于风格指令，用大V的风格改写你的文案 | DeepSeek API |

### 已支持平台

- **抖音** — Playwright 浏览器自动化爬取
- **YouTube** — yt-dlp 下载 + 评论提取

---

## 项目架构

```mermaid
flowchart LR
    A[爬虫] -->|视频文件| B[Whisper 转写]
    A -->|元数据| C[(SQLite)]
    B -->|文本| D[DeepSeek 观点提取]
    D --> C
    C -->|观点+风格| E[DeepSeek 仿写]
    F[prompts/ 风格指令] --> E
    E -->|仿写文案| G[用户]
```

**三个独立阶段，可分离运行：**

1. **爬虫** — 只负责下载视频 + 抓取评论，写入 DB
2. **分析** — 将已下载的视频过 Whisper 转写 → DeepSeek 提取观点
3. **仿写** — 基于风格指令 + 用户输入，生成仿写文案（无需 DB）

---

## 快速开始

### 前置环境

- Python 3.13
- Node.js（YouTube 爬虫需要，用于绕过 JS challenge）
- 显卡（可选，Whisper GPU 分析推荐 NVIDIA 显卡，6GB+ 显存）

### 1. 克隆

```bash
git clone https://github.com/YOUR_NAME/vibeDistill.git
cd vibeDistill
```

### 2. 创建虚拟环境

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate
```

### 3. 安装依赖

```bash
pip install -r requirements.txt
```

> 完整依赖包含 Playwright、Whisper、Streamlit、DeepSeek SDK 等，安装时间约 5-10 分钟。

### 4. 初始化浏览器（抖音爬虫）

```bash
playwright install chromium
```

可选：下载项目专用的 Chrome for Testing（避免与系统 Chrome 冲突），参考 [Playwright Chrome 管理文档](https://playwright.dev/docs/browsers)。

### 5. 配置 API Key

```bash
# DeepSeek API Key（必填 — 观点提取 + 仿写都需要）
export DEEPSEEK_API_KEY="sk-your-key-here"

# DeepSeek 模型（可选，默认 deepseek-chat）
export DEEPSEEK_MODEL="deepseek-chat"
```

### 6. 启动

```bash
# 方式一：Streamlit 界面（推荐）
.venv\Scripts\streamlit run app.py --server.port 8501

# 方式二：CLI 直跑爬虫
python crawl_big_v.py https://www.douyin.com/user/xxxxx
```

---

## 使用流程

### 🕷️ 爬取大V视频

**Streamlit 界面操作：**
1. 打开 `http://localhost:8501`
2. 点击 **"➕ 添加大V"**
3. 输入抖音主页链接，点 **"开始抓取"**
4. 爬虫自动滚动加载、下载视频、抓取评论

**CLI 方式：**
```bash
python crawl_big_v.py <抖音主页URL>
```

> 抖音 Web API 通常只返回最新 ~36 个视频。更老的视频可以通过书签法手动提取 ID。
> 支持断点续爬 — 已下载的视频自动跳过。

### 📝 分析视频

爬取完成后，在大V详情页点击 **"🎯 开始分析"**。

分析流程：
1. Whisper 将视频语音转写为文字
2. DeepSeek 从转写文本提取核心观点（100-200 字）
3. 生成该大V的综合观点画像

> 分析是**爬虫-分析分离**的独立阶段，由用户手动触发。

### ✍️ 风格仿写

在侧边栏选择 **"✍️ 仿写"** 页面：
1. 选择风格（需先有风格指令文件）
2. 输入你的原文
3. AI 按该风格改写

> **风格指令文件（prompts/*.md）是本项目的核心资产。**
> 本地项目包含一个 `example.md` 示例文件展示格式。
> 完整的风格指令（知行派、觉醒派、人间清醒）可通过 [在线服务](https://stormwriter.allaiin1.com/) 使用。

---

## 开源 vs 闭源

本项目采用 **Open Core + SaaS** 模式：

| 组件 | 状态 | 说明 |
|------|------|------|
| 🕷️ 爬虫框架 | **开源** | 抖音/YouTube 爬虫，任何人都可以拿去爬自己的大V |
| 📝 Whisper 转写 | **开源** | 语音转文字逻辑，可自行配置模型和 GPU 参数 |
| 🧠 DeepSeek 观点提取 | **开源** | 调用 DeepSeek API 的通用方法 |
| ✍️ 仿写页面（app.py） | **开源** | 读取 prompts/ 目录并调 API 的界面代码 |
| 💾 存储方案（SQLite） | **开源** | 完整 DB 结构和 CRUD |
| 📚 文档 | **开源** | 架构文档、使用指南、部署参考 |
| 🎨 **风格指令（prompts/*.md）** | **闭源** 🔒 | 基于数百个视频蒸馏的核心风格资产，仅通过 ECS [在线服务](https://stormwriter.allaiin1.com/) 提供 |

### 为什么这样设计？

风格指令是**数据资产而非代码资产** — 它们是 1000+ 小时视频、数十小时 GPU 算力、多次人工调优的成果。

你可以用这个框架爬取任何大V，跑你自己的蒸馏流程，生成你自己的风格指令。但如果你想要开箱即用的高质量风格，可以使用我们的[在线服务](https://stormwriter.allaiin1.com/) 。

---

## 文件结构

```
vibeDistill/
├── spiders/
│   ├── base.py               # 爬虫抽象基类
│   ├── douyin.py             # 抖音爬虫
│   └── youtube.py            # YouTube 爬虫
├── core/
│   ├── transcriber.py        # Whisper 语音转写
│   └── analyser.py           # DeepSeek 观点提取 + 仿写
├── db/
│   ├── schema.sql            # 数据库表结构
│   └── repository.py         # 数据库 CRUD
├── prompts/
│   └── example.md            # 风格指令示例（展示格式）
├── app.py                    # Streamlit 界面
├── crawl_big_v.py            # 抖音爬虫 CLI 入口
├── crawl_youtube.py          # YouTube 爬虫 CLI 入口
├── reset_failed_downloads.py # 重置下载失败标记
├── docs/
│   ├── user-guide.md         # 完整使用指南
│   └── deploy/
│       └── database-reference.md   # 数据库参考（ECS 部署用）
├── start-streamlit.example.ps1     # Streamlit 启动示例脚本
├── start-claude.example.ps1        # Claude Code 启动示例脚本
├── requirements.txt          # Python 依赖
└── README.md
```

### 本地运行产生的文件（.gitignore 排除）

```text
downloads/        # 视频缓存
chrome_data/      # 浏览器数据（Cookie 持久化）
chrome-win64/     # 项目专用 Chrome
logs/             # 运行日志
data/*.db         # SQLite 数据库（含所有数据）
```

---

## 技术栈

| 技术 | 用途 |
|------|------|
| Python 3.13 | 主语言 |
| Playwright | 抖音浏览器自动化 |
| yt-dlp | YouTube 视频下载 |
| Whisper (openai-whisper) | 语音转写 |
| DeepSeek API | 观点提取 + 文案仿写 |
| Streamlit | 本地操作界面 |
| SQLite | 数据存储 |
| FastAPI | ECS  [在线服务](https://stormwriter.allaiin1.com/) |

---

## 许可证

[MIT License](LICENSE)

---

<p align="center">
  <b>vibeDistill</b> — 把大V的风格，变成你的工具。
</p>
