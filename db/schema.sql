-- platforms: 平台表
CREATE TABLE IF NOT EXISTS platforms (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,         -- douyin / xiaohongshu / weixin
    display_name TEXT NOT NULL         -- 抖音 / 小红书 / 视频号
);

-- big_vs: 大V表（UNIQUE(platform_id, home_url) 支持跨平台同名大V）
CREATE TABLE IF NOT EXISTS big_vs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    platform_id INTEGER NOT NULL REFERENCES platforms(id),
    platform_user_id TEXT NOT NULL DEFAULT '',  -- 平台侧用户 ID（抖音 sec_uid），用于精确删除/过滤
    name TEXT NOT NULL,
    home_url TEXT NOT NULL,
    avatar TEXT DEFAULT '',
    description TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    UNIQUE(platform_id, home_url)
);

-- videos: 视频表
CREATE TABLE IF NOT EXISTS videos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    big_v_id INTEGER NOT NULL REFERENCES big_vs(id),
    platform_video_id TEXT NOT NULL,
    title TEXT DEFAULT '',
    url TEXT DEFAULT '',
    local_file TEXT DEFAULT '',          -- 本地视频文件路径（指针）
    is_downloaded INTEGER DEFAULT 0,     -- 0=未下载; 1=已下载完成
    is_analyzed INTEGER DEFAULT 0,       -- 0=未分析; 1=已转写+观点提取
    transcript TEXT DEFAULT '',
    viewpoint TEXT DEFAULT '',
    like_count INTEGER DEFAULT 0,
    comment_count INTEGER DEFAULT 0,
    published_at TEXT DEFAULT '',
    crawled_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    is_updated INTEGER DEFAULT 0,
    UNIQUE(big_v_id, platform_video_id)
);

-- comments: 回复表（每个视频前30条）
CREATE TABLE IF NOT EXISTS comments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    video_id INTEGER NOT NULL REFERENCES videos(id),
    platform_comment_id TEXT NOT NULL,
    author TEXT DEFAULT '',
    text TEXT DEFAULT '',
    digg_count INTEGER DEFAULT 0,
    reply_count INTEGER DEFAULT 0,
    crawled_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    UNIQUE(video_id, platform_comment_id)
);

-- viewpoint_summaries: 大V维度观点画像
CREATE TABLE IF NOT EXISTS viewpoint_summaries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    big_v_id INTEGER NOT NULL REFERENCES big_vs(id),
    summary_text TEXT DEFAULT '',
    generated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- 初始化平台数据（仅首次）
INSERT OR IGNORE INTO platforms (name, display_name) VALUES
    ('douyin', '抖音'),
    ('xiaohongshu', '小红书'),
    ('weixin', '视频号');
