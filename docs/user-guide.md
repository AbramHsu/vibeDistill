# vibeDistill — 使用指南

> 爬取大V视频 → 语音转写 → 提炼观点 → 模仿风格生成文案

---

## 一、启动

### 1.1 启动 Streamlit 界面

```powershell
.venv\Scripts\streamlit run app.py --server.port 8501
```

打开浏览器访问: **http://localhost:8501**

### 1.2 （首次使用）安装依赖

```powershell
.venv\Scripts\python -m pip install -r requirements.txt
```

### 1.3 设置 DeepSeek API Key

观点提取和文案生成需要 DeepSeek API。用 `start-claude.ps1` 启动会自动设置，或手动：

```powershell
$env:DEEPSEEK_API_KEY = "sk-your-key-here"
```

---

## 二、抓取视频

### 2.1 抖音大V

1. 在 Streamlit 左侧选择平台 **抖音**
2. 输入大V主页链接（如 `https://www.douyin.com/user/MS4wLjAB...`）
3. 点 **🚀 开始抓取**
4. 爬虫会自动滚动加载全部视频，下载 + 抓评论

**备用方法**（抖音只返回最新 ~36 个视频，老视频需手动提取 ID）：
1. 打开大V抖音主页，F12 Console
2. 用书签 JS 提取视频 ID 列表，保存为 JSON
3. 运行：
```powershell
.venv\Scripts\python crawl_big_v.py <主页URL> --video-ids ids.json
```

### 2.2 YouTube 大V

> **前置条件：** 需要梯子（TUN 模式）

1. **第一次使用需先导出 YouTube Cookie：**
   ```powershell
   # 启动项目 Chrome 并登录 YouTube
   chrome-win64\chrome.exe --user-data-dir=..\chrome_data
   # 在打开的浏览器中登录 youtube.com，然后关掉
   
   # 导出 Cookie
   .venv\Scripts\python _export_cookies_pw.py
   ```

2. 在 Streamlit 左侧选择平台 **YouTube**
3. 输入频道 URL（如 `https://www.youtube.com/@DanKoeTalks`）
4. 点 **🚀 开始抓取**

> 💡 后续使用 Cookie 文件还在，直接抓取即可，不需重复导出。

### 2.3 查看抓取进度

- 界面会显示实时日志和进度条
- 日志会永久保存在 `logs/crawl_YYYYMMDD_HHMMSS.log`

---

## 三、分析视频

### 3.1 启动分析

1. 抓取完成后，在左侧选择大V进入详情页
2. 点 **🎯 开始分析**
3. 系统会依次：
   - **Whisper** 语音转写（将视频语音转为文字）
   - **DeepSeek** 提取每个视频的核心观点
4. 分析耗时约 30-60 秒/视频

> 💡 分析完成后，再次点"开始分析"只会处理新增的未分析视频。

### 3.2 生成观点画像

分析完成后，点击 **🧠 生成观点画像**，系统会综合所有视频的观点，用 DeepSeek 生成该大V的：
- **核心观点体系**（他的主要思想框架）
- **常用论证方式**（他如何组织内容）
- **内容倾向**（实用主义/长期主义等）

---

## 四、模仿文案生成

### 4.1 生成文案

在任意大V的详情页：

1. 找到 **✍️ 模仿文案生成** 区域
2. 输入你想写的主题（如：*普通人如何通过AI副业月入过万*）
3. 点 **🎯 生成**
4. 系统会参考该大V的观点画像 + 历史视频风格，生成 **A/B 两版文案**

每版文案包含：
- **标题**（≤16 字）
- **简介**（≤100 字）
- **口播文案**（250-350 字，含语气标注）

### 4.2 文案特色

生成的文案会模仿目标大V的：
- 语言风格（用词习惯、句式结构）
- 论证方式（案例驱动 / 逆向思维 / 公式化表达）
- 价值观倾向

---

## 五、命令行速查

| 操作 | 命令 |
|------|------|
| 启动界面 | `.venv\Scripts\streamlit run app.py --server.port 8501` |
| 抖音 CLI 爬虫 | `.venv\Scripts\python crawl_big_v.py <主页URL>` |
| YouTube CLI 爬虫 | `.venv\Scripts\python crawl_youtube.py <频道URL>` |
| 导出 YouTube Cookie | `.venv\Scripts\python _export_cookies_pw.py` |
| 重置下载失败标记 | `.venv\Scripts\python reset_failed_downloads.py` |
| 查询数据统计 | `.venv\Scripts\python _status.py` |

---

## 六、部署到 ECS

1. 把 `data/distill_bigv.db` 传到服务器
2. 服务器上运行 FastAPI 服务（参考 `docs/deploy/database-reference.md`）
3. 对外提供"模仿大V风格写文案"API

---

## 七、常见问题

**Q: 抓取中断了怎么办？**
A: 重新点"开始抓取"即可，已下载的视频自动跳过，只处理新增的。

**Q: YouTube 视频下载失败？**
A: 确认梯子已开，Cookie 已导出（重新运行 `_export_cookies_pw.py`）。

**Q: 分析时报 "DEEPSEEK_API_KEY 未设置"？**
A: 设置环境变量 `$env:DEEPSEEK_API_KEY = "sk-你的key"` 再重启 Streamlit。

**Q: 界面颜色看不清？**
A: 当前为暗色主题，可在 `app.py` 的 CSS 段调整 `--text-primary` 和 `--text-secondary` 颜色值。
