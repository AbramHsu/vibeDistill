# vibeDistill · 数据库参考文档

> 用于 ECS 服务端编写 FastAPI 查询时参考。
> SQLite 文件 `distill_bigv.db` 由本地蒸馏后同步到服务器。

---

## 1. 表结构

### platforms

| 字段 | 类型 | 说明 |
|------|------|------|
| id | INTEGER PK | |
| name | TEXT UNIQUE | `douyin` / `xiaohongshu` / `weixin` |
| display_name | TEXT | `抖音` / `小红书` / `视频号` |

预置数据：douyin/抖音, xiaohongshu/小红书, weixin/视频号

### big_vs

| 字段 | 类型 | 说明 |
|------|------|------|
| id | INTEGER PK | |
| platform_id | INTEGER FK | → platforms.id |
| name | TEXT | 大V昵称 |
| home_url | TEXT | 主页链接 |
| avatar | TEXT | (预留) |
| description | TEXT | (预留) |
| created_at | TEXT | |
| updated_at | TEXT | |

UNIQUE(platform_id, home_url)

### videos

| 字段 | 类型 | 说明 |
|------|------|------|
| id | INTEGER PK | |
| big_v_id | INTEGER FK | → big_vs.id |
| platform_video_id | TEXT | 平台侧ID（去重） |
| title | TEXT | 视频标题 |
| url | TEXT | 视频页链接 |
| transcript | TEXT | Whisper 转写文本 |
| viewpoint | TEXT | LLM 提取的核心观点 |
| like_count | INTEGER | |
| comment_count | INTEGER | |
| published_at | TEXT | |
| crawled_at | TEXT | |
| is_updated | INTEGER | |

UNIQUE(big_v_id, platform_video_id)

### comments

| 字段 | 类型 | 说明 |
|------|------|------|
| id | INTEGER PK | |
| video_id | INTEGER FK | → videos.id |
| platform_comment_id | TEXT | 平台评论ID |
| author | TEXT | 评论者昵称 |
| text | TEXT | 评论内容 |
| digg_count | INTEGER | 点赞数 |
| reply_count | INTEGER | |
| crawled_at | TEXT | |

UNIQUE(video_id, platform_comment_id)

### viewpoint_summaries

| 字段 | 类型 | 说明 |
|------|------|------|
| id | INTEGER PK | |
| big_v_id | INTEGER FK | → big_vs.id |
| summary_text | TEXT | LLM 综合观点画像 |
| generated_at | TEXT | |

---

## 2. 关键查询（SQLAlchemy 参考）

### 查大V列表（含平台信息）

```python
SELECT b.*, p.name AS platform_name, p.display_name AS platform_display
FROM big_vs b
JOIN platforms p ON b.platform_id = p.id
ORDER BY p.name, b.updated_at DESC

-- 按平台筛选:
WHERE p.name = 'douyin'
```

### 查单个大V

```python
SELECT b.*, p.name AS platform_name, p.display_name AS platform_display
FROM big_vs b JOIN platforms p ON b.platform_id = p.id
WHERE b.id = ?
```

### 查大V的视频列表

```python
SELECT * FROM videos
WHERE big_v_id = ?
ORDER BY published_at DESC
```

### 查视频详情

```python
SELECT * FROM videos WHERE id = ?
```

### 查视频的评论（前N条）

```python
SELECT * FROM comments
WHERE video_id = ?
ORDER BY digg_count DESC
```

### 查大V观点画像（最新的）

```python
SELECT summary_text FROM viewpoint_summaries
WHERE big_v_id = ?
ORDER BY generated_at DESC
LIMIT 1
```

---

## 3. 数据含义说明

- `videos.viewpoint` = LLM 提取的**单个视频**核心观点（100-200字）
- `viewpoint_summaries.summary_text` = LLM **综合该大V所有视频**生成的观点画像
- `comments` 已按 `digg_count` 降序排列，取前30条
- 数据库是**只读的**（ECS端只查询，不写入）

---

## 4. 定价参考

| 功能 | 建议价格 | 说明 |
|------|---------|------|
| 查看观点画像 | ¥0.20/次 | 调 viewpoint_summaries |
| 生成文案 | ¥0.50/次 | 查 DB 组装上下文 → DeepSeek 生成 → 扣费 |

---

## 5. navpage 计费接口

### 查询余额

```
GET https://allaiin1.com/api/user/{uid}
Header: X-API-Key: nav-vibedistill-xxxxx
```

### 扣费

```
POST https://allaiin1.com/api/charge
Header: X-API-Key: nav-vibedistill-xxxxx
Body: {
  "uid": "...",
  "amount": 0.50,
  "source_domain": "bigV",
  "remark": "文案生成: 张三 - 如何做副业"
}
```

返回 `{"success": true, "balance_remaining": 12.50}` 或
`{"success": false, "redirect_url": "https://..."}`（余额不足时）
