"""
大V视频信息蒸馏系统 · Streamlit 主入口
设计理念: 暗色主题 · 内容淘金 · 数据纵深
"""
import json
import os
import re
import sys
import time
import subprocess
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))


def _snapshot_db(msg: str = "自动快照"):
    """git 提交当前数据库快照，方便回滚。"""
    db_path = ROOT / "data" / "distill_bigv.db"
    if not db_path.exists():
        return
    try:
        subprocess.run(
            ["git", "add", str(db_path)],
            cwd=str(ROOT), capture_output=True, timeout=10,
        )
        subprocess.run(
            ["git", "commit", "-m", f"db: {msg}"],
            cwd=str(ROOT), capture_output=True, timeout=10,
        )
    except Exception:
        pass  # git 不可用不阻塞


from db.repository import (
    init_db, get_or_create_platform, get_or_create_big_v,
    get_existing_video_ids, insert_video, insert_comment,
    update_video_transcript, update_video_viewpoint,
    get_big_v_by_id, get_videos_by_big_v, get_comments_by_video,
    upsert_viewpoint_summary, get_all_big_vs, get_connection,
)
from spiders.douyin import DouyinSpider

st.set_page_config(page_title="vibeDistill", page_icon="🧪", layout="wide")

# ── 自定义暗色主题 ──────────────────────────────────────────────────
st.markdown("""
<style>
/* ── 浅色主题 ── */
:root {
    --bg-page: #f5f6f8;
    --bg-card: #ffffff;
    --bg-elevated: #f0f1f3;
    --border-subtle: #e0e2e6;
    --text-primary: #1a1d23;
    --text-secondary: #6b7280;
    --accent-gold: #b8860b;
    --accent-gold-soft: #8b6914;
    --accent-gold-glow: rgba(184, 134, 11, 0.1);
}

.stApp {
    background: var(--bg-page);
}

/* ── 主内容区 ── */
.main > .block-container {
    max-width: 1200px;
    padding: 2rem 2rem 4rem;
}

/* ── 标题层级 ── */
h1, h2, h3 {
    font-family: 'Noto Sans SC', -apple-system, 'PingFang SC', 'Microsoft YaHei', sans-serif;
    font-weight: 600;
    letter-spacing: -0.02em;
    color: var(--text-primary);
}
h1 { font-size: 1.8rem; border-bottom: 1px solid var(--border-subtle); padding-bottom: 0.5rem; margin-bottom: 1.5rem; }
h2 { font-size: 1.3rem; margin-bottom: 0.8rem; }

/* ── 侧边栏 ── */
section[data-testid="stSidebar"] {
    background: var(--bg-card);
    border-right: 1px solid var(--border-subtle);
}
section[data-testid="stSidebar"] .block-container {
    padding: 1.5rem 1rem;
}
section[data-testid="stSidebar"] .stSelectbox label,
section[data-testid="stSidebar"] .stTextInput label {
    color: var(--text-secondary);
    font-size: 0.8rem;
    font-weight: 500;
    text-transform: uppercase;
    letter-spacing: 0.05em;
}

/* ── 按钮 ── */
.stButton > button {
    border-radius: 8px;
    font-weight: 600;
    transition: all 0.2s;
    border: 1px solid var(--border-subtle);
    background: var(--bg-card);
    color: var(--text-primary);
}
.stButton > button[kind="primary"] {
    background: linear-gradient(135deg, #d4a72c, #f0c94b);
    color: #1a1d23;
    border: none;
    font-weight: 700;
    box-shadow: 0 2px 12px var(--accent-gold-glow);
}
.stButton > button[kind="primary"]:hover {
    box-shadow: 0 4px 20px rgba(184, 134, 11, 0.25);
    transform: translateY(-1px);
}

/* ── 输入框 ── */
.stTextInput > div > div > input {
    background: var(--bg-card);
    border: 1px solid var(--border-subtle);
    border-radius: 8px;
    color: var(--text-primary);
    caret-color: var(--accent-gold);
}
.stTextInput > div > div > input:focus {
    border-color: var(--accent-gold);
    box-shadow: 0 0 0 2px var(--accent-gold-glow);
}

/* ── 选择框 ── */
.stSelectbox > div > div {
    background: var(--bg-card);
    border: 1px solid var(--border-subtle);
    border-radius: 8px;
    color: var(--text-primary);
}

/* ── 展开器（视频卡片） ── */
.streamlit-expander {
    background: var(--bg-card);
    border: 1px solid var(--border-subtle);
    border-radius: 12px;
    margin-bottom: 0.8rem;
    transition: border-color 0.2s;
}
.streamlit-expander:hover {
    border-color: var(--accent-gold);
}
.streamlit-expanderHeader {
    font-weight: 600;
    color: var(--text-primary);
    font-size: 0.95rem;
    border-radius: 12px;
}

/* ── 信息提示框 ── */
.stInfo {
    background: var(--accent-gold-glow);
    border: 1px solid rgba(184, 134, 11, 0.25);
    border-radius: 8px;
    color: var(--accent-gold-soft);
}
.stAlert {
    border-radius: 8px;
}

/* ── 状态控件（爬取进度） ── */
.stStatusWidget {
    background: var(--bg-card);
    border: 1px solid var(--border-subtle);
    border-radius: 12px;
}

/* ── 代码块 ── */
.stCodeBlock {
    background: var(--bg-elevated) !important;
    border: 1px solid var(--border-subtle);
    border-radius: 8px;
}

/* ── 文本区域 ── */
.stTextArea textarea {
    background: var(--bg-card);
    border: 1px solid var(--border-subtle);
    color: var(--text-primary);
    border-radius: 8px;
    font-size: 0.9rem;
    line-height: 1.6;
}

/* ── 分割线 ── */
hr {
    border-color: var(--border-subtle);
    margin: 1.5rem 0;
}

/* ── caption ── */
.stCaption {
    color: var(--text-secondary);
    font-size: 0.8rem;
}

/* ── 指标值 ── */
[data-testid="stMetricValue"] {
    font-weight: 700;
    color: var(--accent-gold-soft);
}
[data-testid="stMetricLabel"] {
    color: var(--text-secondary);
    font-size: 0.75rem;
}

/* ── 大V标题区 ── */
.big-v-header {
    display: flex;
    align-items: center;
    gap: 1rem;
    padding: 1rem 0;
}
.big-v-avatar {
    width: 56px; height: 56px;
    border-radius: 50%;
    background: linear-gradient(135deg, #d4a72c, #f0c94b);
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 1.5rem;
    font-weight: 700;
    color: #ffffff;
    flex-shrink: 0;
}
</style>
""", unsafe_allow_html=True)

st.title("🧪 大V视频蒸馏")
st.caption("追踪大V主页 → 提取观点 → 模仿风格 → 生成文案")

# 页面路由
st.session_state.setdefault("_current_page", "data")

# 初始化数据库
if "db_inited" not in st.session_state:
    init_db()
    st.session_state.db_inited = True

DOWNLOAD_DIR = ROOT / "downloads"
PLATFORM_MAP = {"douyin": "抖音", "xiaohongshu": "小红书", "weixin": "视频号", "youtube": "YouTube"}

# ── 侧边栏 ──────────────────────────────────────────────────────
with st.sidebar:
    # ── 页面导航 ──
    st.markdown("### 📄 页面")
    nav_a, nav_b = st.columns(2)
    with nav_a:
        if st.button("📡 数据", use_container_width=True,
                     type="secondary" if st.session_state._current_page == "imitation" else "primary"):
            st.session_state._current_page = "data"
            st.rerun()
    with nav_b:
        if st.button("✍️ 仿写", use_container_width=True,
                     type="primary" if st.session_state._current_page == "imitation" else "secondary"):
            st.session_state._current_page = "imitation"
            st.rerun()
    st.markdown("---")

    # 始终可见：平台选择
    st.markdown("### 🔍 平台")
    selected_platform = st.selectbox(
        "平台",
        options=list(PLATFORM_MAP.keys()),
        format_func=lambda x: PLATFORM_MAP.get(x, x),
        label_visibility="collapsed",
    )

    # ── 始终可见：抓取入口 ──
    st.markdown("### 🎯 开始抓取")
    _input_url = st.text_input(
        "大V主页链接",
        placeholder="https://www.douyin.com/user/... 或 https://www.youtube.com/@...",
        label_visibility="collapsed",
    )
    _input_name = st.text_input(
        "昵称（可选填）",
        placeholder="留空自动识别",
    )
    if st.button("🚀 开始抓取", type="primary", use_container_width=True):
        if _input_url:
            st.session_state.pending_crawl = {
                "platform": selected_platform,
                "home_url": _input_url,
                "name": _input_name.strip() or "",
            }
            st.rerun()

    st.markdown("---")

    # ── 已保存大V（导航用） ──
    st.markdown("### 👤 已保存大V")
    all_big_vs = get_all_big_vs(platform_name=selected_platform)

    if all_big_vs:
        _names = ["（查看已保存大V...）"] + [bv["name"] for bv in all_big_vs]
        _current_idx = 0
        if st.session_state.get("_selected_big_v_id"):
            for i, bv in enumerate(all_big_vs):
                if bv["id"] == st.session_state._selected_big_v_id:
                    _current_idx = i + 1
                    break
        _sel_label = st.selectbox(
            "选择大V",
            options=_names,
            index=_current_idx,
            label_visibility="collapsed",
        )
        if _sel_label and _sel_label != "（查看已保存大V...）":
            _bv = next(bv for bv in all_big_vs if bv["name"] == _sel_label)
            st.session_state._selected_big_v_id = _bv["id"]
            st.caption(
                f"{PLATFORM_MAP.get(_bv['platform_name'], _bv['platform_name'])}"
                f" · {len(get_videos_by_big_v(_bv['id']))} 个视频"
            )
            col_a, col_b, col_c = st.columns([2, 2, 1])
            with col_a:
                if st.button("🔄 更新", use_container_width=True):
                    st.session_state.pending_crawl = {
                        "big_v_id": _bv["id"],
                        "update": True,
                    }
                    st.rerun()
            with col_b:
                if st.button("🧠 画像", use_container_width=True):
                    st.session_state.pending_summary = _bv["id"]
                    st.rerun()
            with col_c:
                if st.button("🗑️", use_container_width=True, help="删除该大V及其所有视频"):
                    st.session_state.pending_delete_big_v = _bv["id"]
                    st.rerun()
            # 确认删除
            if st.session_state.get("pending_delete_big_v") == _bv["id"]:
                st.caption("确定删除？")
                d1, d2 = st.columns(2)
                with d1:
                    if st.button("✅ 确认", use_container_width=True, key=f"del_yes_{_bv['id']}"):
                        _snapshot_db(f"删除大V: {_bv['name']}")
                        conn = get_connection()
                        conn.execute("DELETE FROM comments WHERE video_id IN (SELECT id FROM videos WHERE big_v_id=?)", (_bv["id"],))
                        conn.execute("DELETE FROM viewpoint_summaries WHERE big_v_id=?", (_bv["id"],))
                        conn.execute("DELETE FROM videos WHERE big_v_id=?", (_bv["id"],))
                        conn.execute("DELETE FROM big_vs WHERE id=?", (_bv["id"],))
                        conn.commit()
                        conn.close()
                        st.session_state._selected_big_v_id = None
                        del st.session_state.pending_delete_big_v
                        st.toast("已删除", icon="🗑️")
                        st.rerun()
                with d2:
                    if st.button("❌ 取消", use_container_width=True, key=f"del_no_{_bv['id']}"):
                        del st.session_state.pending_delete_big_v
                        st.rerun()
        elif st.session_state.get("_selected_big_v_id"):
            # 用户切回了提示语，视为取消选择
            st.session_state._selected_big_v_id = None
    else:
        st.caption("还没有保存的大V，在上方输入主页链接开始追踪")

    st.markdown("---")
    st.caption("v0.1 · bigV-distill")

# ── 执行爬取（非阻塞：起子进程后立即返回，每轮 rerun 轮询进度） ──────────
_crawl_state = st.session_state.get("_crawl_state")

if st.session_state.get("pending_crawl"):
    st.session_state._crawl_state = {
        "params": st.session_state.pop("pending_crawl"),
        "phase": "prepare",
    }
    st.rerun()

if _crawl_state and _crawl_state.get("phase") == "prepare":
    params = _crawl_state["params"]
    _crawl_state["logs"] = []

    # 准备阶段（同步执行，很快）
    if params.get("update") and params.get("big_v_id"):
        bv = get_big_v_by_id(params["big_v_id"])
        if not bv:
            st.error("大V不存在")
            del st.session_state._crawl_state
            st.rerun()
        home_url = bv["home_url"]
        platform_name = bv["platform_name"]
        existing_ids = get_existing_video_ids(params["big_v_id"])
        big_v_id = params["big_v_id"]
        _crawl_state["logs"].append(f"📂 检查更新: {bv['name']}（已有 {len(existing_ids)} 个视频）")
    else:
        home_url = params["home_url"]
        platform_name = params["platform"]
        # 从 URL 提取平台侧用户 ID（抖音 sec_uid）
        _m = re.search(r"/user/([A-Za-z0-9_-]+)", home_url)
        _uid = _m.group(1) if _m else ""
        platform_id = get_or_create_platform(platform_name, PLATFORM_MAP.get(platform_name, platform_name))
        big_v_id, is_new = get_or_create_big_v(platform_id, params["name"] or "未知", home_url, platform_user_id=_uid)
        existing_ids = get_existing_video_ids(big_v_id) if not is_new else set()
        _crawl_state["logs"].append(f"🆕 {'新增大V' if is_new else '已有大V'} (ID={big_v_id}, uid={_uid[:16]}...)")

    _crawl_state["logs"].append("🚀 启动爬虫子进程...")

    # 创建临时文件（子进程写日志 + 写结果）
    import tempfile
    import uuid
    _rf, result_path = tempfile.mkstemp(suffix=".json", prefix=f"crawl_r_{uuid.uuid4().hex[:8]}_")
    os.close(_rf)
    _lf, log_path = tempfile.mkstemp(suffix=".log", prefix=f"crawl_l_{uuid.uuid4().hex[:8]}_")
    os.close(_lf)

    _spider_code = f"""
import sys, json, os, datetime
sys.path.insert(0, {str(ROOT)!r})

# 同时写两个日志：temp 文件（给 Streamlit 界面读）+ 永久日志（logs/）
_log_dir = os.path.join({str(ROOT)!r}, 'logs')
os.makedirs(_log_dir, exist_ok=True)
_log_ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
_log_temp = open({log_path!r}, 'a', encoding='utf-8')
_log_perm = open(os.path.join(_log_dir, f"crawl_{{_log_ts}}.log"), 'w', encoding='utf-8')
class _Tee:
    def write(self, text):
        _log_temp.write(text)
        _log_perm.write(text)
        _log_temp.flush()
        _log_perm.flush()
    def flush(self):
        _log_temp.flush()
        _log_perm.flush()
sys.stdout = _Tee()
sys.stderr = sys.stdout

from crawl_big_v import run_crawl
result = run_crawl({home_url!r})
with open({result_path!r}, 'w', encoding='utf-8') as f:
    json.dump(result, f, ensure_ascii=False)
sys.stdout.flush()
"""

    proc = subprocess.Popen(
        [sys.executable, "-c", _spider_code],
        cwd=str(ROOT),
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )

    _crawl_state["proc"] = proc
    _crawl_state["log_path"] = log_path
    _crawl_state["result_path"] = result_path
    _crawl_state["big_v_id"] = big_v_id
    _crawl_state["phase"] = "running"
    _crawl_state["start_time"] = time.time()
    st.rerun()

if _crawl_state and _crawl_state.get("phase") == "running":
    proc = _crawl_state["proc"]
    poll = proc.poll()
    log_path = _crawl_state.get("log_path", "")

    # 读日志文件
    logs = _crawl_state.get("logs", [])
    if log_path and os.path.exists(log_path):
        try:
            logs = Path(log_path).read_text(encoding="utf-8", errors="replace").splitlines()
        except Exception:
            pass

    if poll is None:
        # 还在跑
        elapsed = int(time.time() - _crawl_state.get("start_time", time.time()))
        status_text = "🔄 检查更新中..." if _crawl_state["params"].get("update") else "⏳ 抓取中..."
        with st.status(f"{status_text}（{elapsed}s）", expanded=True) as s:
            st.text("\n".join(logs[-30:]) if logs else "等待子进程输出...")
        time.sleep(1)
        st.rerun()
    else:
        # 跑完了 - 清理进程状态
        was_update = _crawl_state["params"].get("update", False)
        big_v_id = _crawl_state["big_v_id"]
        result_path = _crawl_state.get("result_path", "")
        del st.session_state._crawl_state

        # 读结果
        result_data = {}
        if result_path and os.path.exists(result_path):
            try:
                result_data = json.loads(Path(result_path).read_text(encoding="utf-8"))
                os.unlink(result_path)
            except Exception as e:
                if os.path.exists(result_path):
                    os.unlink(result_path)

        # 清理日志文件
        if log_path and os.path.exists(log_path):
            try:
                os.unlink(log_path)
            except Exception:
                pass

        error = result_data.get("error")
        if error:
            st.error(f"❌ 爬虫错误: {error}")
        else:
            new_ids = result_data.get("new_video_ids", [])
            big_v_name = result_data.get("big_v_name", "")

            # 更新大V昵称
            if big_v_name and not big_v_name.startswith("MS4wLjAB"):
                conn = get_connection()
                conn.execute(
                    "UPDATE big_vs SET name = ?, updated_at = datetime('now', 'localtime') WHERE id = ?",
                    (big_v_name, big_v_id),
                )
                conn.commit()
                conn.close()

            if not new_ids:
                st.info("✅ 没有新视频")
            else:
                label = f"📹 新增 {len(new_ids)} 个视频（视频+评论已存）"
                st.success(label)

        # 爬取完成，快照数据库
        _snapshot_db(f"爬取完成: big_v_id={big_v_id}")

        # 自动切换：只有在没有选中任何大V时才切过去（防止覆盖正在看的）
        if not st.session_state.get("_selected_big_v_id"):
            st.session_state._selected_big_v_id = big_v_id
        else:
            label = "更新完成" if was_update else "抓取完成，已保存到左侧列表"
            st.toast(f"✅ {label}", icon="📂")
        st.rerun()

        # 自动切换：只有在没有选中任何大V时才切过去（防止覆盖正在看的）
        if not st.session_state.get("_selected_big_v_id"):
            st.session_state._selected_big_v_id = big_v_id
        else:
            label = "更新完成" if was_update else "抓取完成，已保存到左侧列表"
            st.toast(f"✅ {label}", icon="📂")
        st.rerun()

# ── 转写分析（子进程，非阻塞）────────────────────────────────────
_analyze_state = st.session_state.get("_analyze_state")

if st.session_state.get("pending_analyze"):
    st.session_state._analyze_state = {
        "big_v_id": st.session_state.pop("pending_analyze"),
        "phase": "prepare",
    }
    st.rerun()

if _analyze_state and _analyze_state.get("phase") == "prepare":
    big_v_id = _analyze_state["big_v_id"]
    bv = get_big_v_by_id(big_v_id)
    if not bv:
        st.error("大V不存在")
        del st.session_state._analyze_state
        st.rerun()

    _analyze_state["logs"] = []
    _analyze_state["logs"].append(f"🎙️ 开始分析: {bv['name']}")

    import tempfile, uuid
    _rf, result_path = tempfile.mkstemp(suffix=".json", prefix=f"analyze_r_{uuid.uuid4().hex[:8]}_")
    os.close(_rf)
    _lf, log_path = tempfile.mkstemp(suffix=".log", prefix=f"analyze_l_{uuid.uuid4().hex[:8]}_")
    os.close(_lf)

    _analyze_code = f"""
import sys, os, json, datetime
from pathlib import Path
ROOT = Path({str(ROOT)!r})
sys.path.insert(0, str(ROOT))

_log_dir = os.path.join(str(ROOT), 'logs')
os.makedirs(_log_dir, exist_ok=True)
_log_ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
_log_temp = open({log_path!r}, 'a', encoding='utf-8')
_log_perm = open(os.path.join(_log_dir, f"analyze_{{_log_ts}}.log"), 'w', encoding='utf-8')
class _Tee:
    def write(self, text):
        _log_temp.write(text)
        _log_perm.write(text)
        _log_temp.flush()
        _log_perm.flush()
    def flush(self):
        _log_temp.flush()
        _log_perm.flush()
sys.stdout = _Tee()
sys.stderr = sys.stdout

from db.repository import get_connection, update_video_transcript, update_video_viewpoint, update_video_analyzed, upsert_viewpoint_summary
from core.transcriber import Transcriber
from core.analyser import extract_viewpoint, generate_viewpoint_summary

big_v_id = {big_v_id}

# 1. 找出需要分析的视频（已下载但未分析）
rows = get_connection().execute(
    "SELECT id, title, local_file FROM videos WHERE big_v_id = ? AND is_downloaded = 1 AND is_analyzed = 0",
    (big_v_id,),
).fetchall()
videos = [dict(r) for r in rows]

if not videos:
    print("\\u2705 \\u6ca1\\u6709\\u9700\\u8981\\u5206\\u6790\\u7684\\u89c6\\u9891")
else:
    print(f"\U0001F399️ 共 {{len(videos)}} 个视频需要分析")
    # ── GPU 自动配置 ──────────────────────────────────────────────
    import torch
    _has_cuda = torch.cuda.is_available()
    _device = "cuda" if _has_cuda else "cpu"
    # 模型选择: medium 性价比最高，large-v3 太慢对观点提取提升有限
    # 姜胡说用 base 跑完的，Dan Koe 英文较长用 medium 平衡速度精度
    if _has_cuda:
        _vram = torch.cuda.get_device_properties(0).total_memory / 1024**3
        if _vram >= 32:
            _model = "large-v3"
        elif _vram >= 5:
            _model = "medium"
        else:
            _model = "small"
    else:
        _model = "base"
    # 自动判断语言
    _big_v = get_connection().execute(
        "SELECT name FROM big_vs WHERE id = ?", (big_v_id,)
    ).fetchone()
    _lang = "en" if _big_v and any(kw in (_big_v['name'] or '') for kw in ['Dan', 'Koe', 'YouTube']) else None
    # 一行简短确认
    _gpu_name = torch.cuda.get_device_name(0) if _has_cuda else ""
    print("⚙️ 模型: " + _model + " | 设备: " + _device + (" (" + _gpu_name + ")" if _has_cuda else "") + " | 语言: " + (_lang or "自动"))
    transcriber = Transcriber(model_name=_model, device=_device)
    for i, v in enumerate(videos):
        try:
            label = v['title'][:40] if v['title'] else v['local_file'][-30:]
            print("   (%d/%d) %s..." % (i+1, len(videos), label))
            local_abs = str(ROOT / v['local_file'])
            audio = transcriber.extract_audio(local_abs)
            result = transcriber.transcribe(audio, language=_lang)
            if os.path.exists(audio):
                os.unlink(audio)
            # 先存转写文本（即使 DeepSeek 失败也不丢）
            update_video_transcript(v['id'], result['text'])
            # 再提取观点
            viewpoint = extract_viewpoint(result['text'], v['title'])
            update_video_viewpoint(v['id'], viewpoint)
            update_video_analyzed(v['id'], result['text'], viewpoint)
            print("      \\u2705 \\u5b8c\\u6210")
        except Exception as e:
            print(f"      \\u26A0\\uFE0F \\u5931\\u8d25: {{e}}")

# 2. 生成观点画像
all_v = get_connection().execute(
    "SELECT title, transcript, viewpoint, like_count FROM videos WHERE big_v_id = ? AND is_analyzed = 1",
    (big_v_id,),
).fetchall()
if all_v:
    print("\U0001F9E0 \\u751f\\u6210\\u89c2\\u70b9\\u753b\\u50cf...")
    summary = generate_viewpoint_summary([dict(r) for r in all_v])
    upsert_viewpoint_summary(big_v_id, summary)
    print("\\u2705 \\u89c2\\u70b9\\u753b\\u50cf\\u5df2\\u751f\\u6210")

with open({result_path!r}, 'w', encoding='utf-8') as f:
    json.dump({{"status": "done", "total": len(videos), "big_v_id": big_v_id}}, f, ensure_ascii=False)
sys.stdout.flush()
"""

    proc = subprocess.Popen(
        [sys.executable, "-c", _analyze_code],
        cwd=str(ROOT),
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )

    _analyze_state["proc"] = proc
    _analyze_state["log_path"] = log_path
    _analyze_state["result_path"] = result_path
    _analyze_state["phase"] = "running"
    _analyze_state["start_time"] = time.time()
    st.rerun()

if _analyze_state and _analyze_state.get("phase") == "running":
    proc = _analyze_state["proc"]
    poll = proc.poll()
    log_path = _analyze_state.get("log_path", "")

    logs = _analyze_state.get("logs", [])
    if log_path and os.path.exists(log_path):
        try:
            logs = Path(log_path).read_text(encoding="utf-8", errors="replace").splitlines()
        except Exception:
            pass

    if poll is None:
        elapsed = int(time.time() - _analyze_state.get("start_time", time.time()))
        with st.status(f"🎙️ 分析中...（{elapsed}s）", expanded=True) as s:
            st.text("\n".join(logs[-20:]) if logs else "等待子进程输出...")
        time.sleep(1)
        st.rerun()
    else:
        big_v_id = _analyze_state["big_v_id"]
        result_path = _analyze_state.get("result_path", "")
        del st.session_state._analyze_state

        if result_path and os.path.exists(result_path):
            try:
                os.unlink(result_path)
            except Exception:
                pass
        if log_path and os.path.exists(log_path):
            try:
                os.unlink(log_path)
            except Exception:
                pass

        _snapshot_db(f"分析完成: big_v_id={big_v_id}")
        st.success("✅ 分析完成：转写 + 观点提取 + 观点画像已生成")
        st.rerun()

# ── 生成观点画像 ─────────────────────────────────────────────────
if st.session_state.get("pending_summary"):
    big_v_id = st.session_state.pop("pending_summary")
    bv = get_big_v_by_id(big_v_id)
    videos = get_videos_by_big_v(big_v_id)
    if not videos:
        st.error("该大V没有视频数据")
    else:
        with st.spinner("🧠 正在生成观点画像..."):
            try:
                from core.analyser import generate_viewpoint_summary
                summary = generate_viewpoint_summary(videos)
                upsert_viewpoint_summary(big_v_id, summary)
                st.success("观点画像已生成")
            except Exception as e:
                st.error(f"生成失败: {e}")
    st.rerun()

# ── 文案生成 ─────────────────────────────────────────────────────
if st.session_state.get("pending_copywriting"):
    params = st.session_state.pop("pending_copywriting")
    bv = get_big_v_by_id(params["big_v_id"])
    videos = get_videos_by_big_v(params["big_v_id"])
    with st.spinner("✍️ 正在生成文案..."):
        try:
            from core.analyser import generate_copywriting
            conn = get_connection()
            summary_row = conn.execute(
                "SELECT summary_text FROM viewpoint_summaries WHERE big_v_id = ? ORDER BY generated_at DESC LIMIT 1",
                (params["big_v_id"],),
            ).fetchone()
            conn.close()
            vs = summary_row["summary_text"] if summary_row else ""
            result = generate_copywriting(
                topic=params["topic"],
                big_v_name=bv["name"],
                viewpoint_summary=vs,
                videos=videos,
            )
            st.session_state.copywriting_result = result
            st.session_state.copywriting_big_v = bv["name"]
            st.session_state.copywriting_topic = params["topic"]
        except Exception as e:
            st.error(f"文案生成失败: {e}")
    st.rerun()

# ── 主内容区 ─────────────────────────────────────────────────────
_current_bv_id = st.session_state.get("_selected_big_v_id")

if st.session_state.get("_current_page") == "imitation":
    # ── 仿写页面 ──────────────────────────────────────────────
    from core.analyser import _call_deepseek

    @st.cache_data
    def load_style_prompts():
        """从 prompts/ 目录加载所有风格指令"""
        prompts_dir = ROOT / "prompts"
        if not prompts_dir.exists():
            return []
        styles = []
        for f in sorted(prompts_dir.glob("*.md")):
            text = f.read_text(encoding="utf-8")
            name_m = re.search(r'# 风格名[：:]\s*(.+)', text)
            summary_m = re.search(r'## 一句话概括[\s\n]+(.+?)[\n\r]', text)
            positioning_m = re.search(
                r'## 风格定位(.+?)(?=## 核心风格特征|## 仿写提示词)', text, re.DOTALL
            )
            prompt_m = re.search(
                r'## 仿写提示词[\s\n]+(?:```\n?)?(.+?)(?:\n?```)?(?=\n## |\Z)', text, re.DOTALL
            )
            styles.append({
                "file": f.name,
                "name": name_m.group(1).strip() if name_m else f.stem,
                "summary": summary_m.group(1).strip() if summary_m else "",
                "positioning": positioning_m.group(1).strip()[:300] if positioning_m else "",
                "system_prompt": prompt_m.group(1).strip() if prompt_m else "",
            })
        return styles

    styles = load_style_prompts()
    style_emojis = {"知行派": "🧠", "觉醒派": "🔥", "人间清醒": "🌪️"}

    st.markdown("## ✍️ 风格仿写")
    st.caption("选择一种风格，输入你的原文，AI 将按该风格仿写改写")

    if not styles:
        st.warning("没有找到风格指令文件（prompts/ 目录为空）")
    else:
        # ── 风格选择 ──
        st.markdown("### 🎨 选择风格")
        style_names = [s["name"] for s in styles]
        default_idx = 0
        saved = st.session_state.get("_selected_style", "")
        if saved in style_names:
            default_idx = style_names.index(saved)

        sel_name = st.radio(
            "风格",
            style_names,
            index=default_idx,
            horizontal=True,
            label_visibility="collapsed",
        )
        st.session_state._selected_style = sel_name
        current_style = next(s for s in styles if s["name"] == sel_name)
        emoji = style_emojis.get(sel_name, "📝")

        # ── 风格标签 + 一句话概括 ──
        st.markdown(
            f"<div style='font-size:1.8rem;text-align:center;'>{emoji}</div>",
            unsafe_allow_html=True,
        )
        st.markdown(
            f"<div style='text-align:center;color:#8b949e;font-size:0.95rem;'>"
            f"{current_style['summary']}</div>",
            unsafe_allow_html=True,
        )

        # ── 风格详情（可展开） ──
        with st.expander("📖 查看完整风格描述", expanded=False):
            st.markdown(f"**{current_style['summary']}**")
            if current_style["positioning"]:
                st.markdown(current_style["positioning"])

        st.markdown("---")

        # ── 输入原文 ──
        st.markdown("### 📝 输入你的原文")
        user_text = st.text_area(
            "原文",
            placeholder="在这里粘贴或输入你想要改写的文案...\n\n可以是朋友圈、短视频脚本、产品介绍、观点分享等任何文本。",
            height=200,
            label_visibility="collapsed",
        )

        # ── 仿写 ──
        col_btn, _ = st.columns([1, 3])
        with col_btn:
            imitate_pressed = st.button(
                f"{emoji} 仿写", type="primary", use_container_width=True,
                disabled=not user_text.strip(),
            )

        if imitate_pressed and user_text.strip():
            with st.spinner(f"✍️ 正在用「{sel_name}」风格仿写..."):
                try:
                    sp = current_style["system_prompt"]
                    if not sp:
                        sp = (
                            f"你是一位「{sel_name}」风格的内容创作者。"
                            f"风格简介：{current_style['summary']}。"
                            f"请将用户提供的文案改写成这种风格。"
                        )
                    result = _call_deepseek(
                        sp,
                        f"请用该风格改写以下文案：\n\n{user_text.strip()}",
                        temperature=0.7, max_tokens=3000,
                    )
                    st.session_state._imitation_result = result
                    st.session_state._imitation_style = sel_name
                except Exception as e:
                    st.error(f"仿写失败: {e}")

        # ── 结果显示 ──
        if st.session_state.get("_imitation_result"):
            r = st.session_state._imitation_result
            s_name = st.session_state.get("_imitation_style", "")
            st.markdown("---")
            st.markdown(f"### ✨ 仿写结果 · {s_name}")
            st.markdown(r)
            if st.button("🔄 重新仿写", use_container_width=True):
                st.session_state._imitation_result = None
                st.rerun()

elif _current_bv_id:
    # 切换大V时清除旧的文案结果
    if st.session_state.get("_last_selected_big_v") != _current_bv_id:
        st.session_state.copywriting_result = None
        st.session_state._last_selected_big_v = _current_bv_id
    bv = get_big_v_by_id(_current_bv_id)
    videos = get_videos_by_big_v(_current_bv_id)

    if bv:
        # ── 大V 头部 ──
        st.markdown(f"""
        <div class="big-v-header">
            <div class="big-v-avatar">{bv['name'][0]}</div>
            <div>
                <h1 style="margin:0;padding:0;border:none;">{bv['name']}</h1>
                <span style="color:#8b949e;font-size:0.9rem;">
                    {PLATFORM_MAP.get(bv['platform_name'], bv['platform_name'])}
                    · {len(videos)} 个视频
                </span>
            </div>
        </div>
        """, unsafe_allow_html=True)
        # 用项目 Chrome 打开主页（服务器端启动，不跟已有 Chrome 抢 user-data-dir）
        chrome_exe = str(ROOT / "chrome-win64" / "chrome.exe")
        if os.path.exists(chrome_exe):
            if st.button("🌐 在项目浏览器中查看主页", help="用项目自带的 Chrome 打开大V主页"):
                subprocess.Popen([chrome_exe, bv["home_url"]],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                st.toast("Chrome 已打开", icon="🌐")
        else:
            st.markdown(f'<a href="{bv["home_url"]}" target="_blank" style="color:#d4a72c;">查看主页 ↗</a>',
                        unsafe_allow_html=True)

        # ── 概览指标 ──
        total_likes = sum(v.get("like_count", 0) for v in videos)
        total_comments = sum(v.get("comment_count", 0) for v in videos)
        cols = st.columns(4)
        cols[0].metric("视频总数", len(videos))
        cols[1].metric("总点赞", total_likes)
        cols[2].metric("总评论", total_comments)
        cols[3].metric("最新视频", videos[0]["published_at"][:10] if videos and videos[0].get("published_at") else "—")

        # ── 转写分析入口 ──
        st.markdown("### 🎙️ 视频分析")
        _conn = get_connection()
        _need = _conn.execute(
            "SELECT COUNT(*) FROM videos WHERE big_v_id = ? AND is_downloaded = 1 AND is_analyzed = 0",
            (_current_bv_id,),
        ).fetchone()[0]
        _total_dl = _conn.execute(
            "SELECT COUNT(*) FROM videos WHERE big_v_id = ? AND is_downloaded = 1",
            (_current_bv_id,),
        ).fetchone()[0]
        _conn.close()
        if _need > 0:
            st.caption(f"📥 {_total_dl} 个已下载 · 🎯 {_need} 个待分析")
            if st.button("🎯 开始分析", type="primary", use_container_width=True):
                st.session_state.pending_analyze = _current_bv_id
                st.rerun()
        elif _total_dl > 0:
            st.caption("✅ 所有视频已分析完毕")
        else:
            st.caption("还没有已下载的视频")

        # ── 文案生成入口 ──
        st.markdown("### ✍️ 模仿文案生成")
        ccol1, ccol2 = st.columns([3, 1])
        with ccol1:
            topic = st.text_input(
                "输入你想写的主题",
                placeholder="例：普通人如何通过AI副业月入过万",
                label_visibility="collapsed",
            )
        with ccol2:
            if st.button("🎯 生成", type="primary", use_container_width=True):
                if topic:
                    st.session_state.pending_copywriting = {
                        "big_v_id": _current_bv_id,
                        "topic": topic,
                    }
                    st.rerun()

        # ── 文案展示 ──
        if st.session_state.get("copywriting_result"):
            r = st.session_state.copywriting_result
            st.markdown(f"**模仿 {st.session_state.copywriting_big_v} · {st.session_state.copywriting_topic}**")
            ca, cb = st.columns(2)
            for col, ver, lbl in [(ca, "version_a", "A 版"), (cb, "version_b", "B 版")]:
                v = r.get(ver, {})
                with col:
                    st.markdown(f"**{lbl}**")
                    st.markdown("**标题**")
                    st.code(v.get("title", ""))
                    st.markdown("**简介**")
                    st.code(v.get("description", ""))
                    st.markdown("**文案**")
                    st.text_area(
                        "模仿文案", value=v.get("script", ""), height=300,
                        label_visibility="collapsed", key=f"cw_{ver}",
                    )

        # ── 视频列表 ──
        st.markdown("### 📹 视频列表")
        for i, v in enumerate(videos):
            with st.expander(
                f"**{i+1}.** {v['title'][:60] or '(无标题)'}   "
                f"👍 {v['like_count']}  💬 {v['comment_count']}",
                expanded=i == 0,
            ):
                col_t, col_c = st.columns([3, 2])
                with col_t:
                    st.markdown("**📝 转写文本**")
                    txt = v.get("transcript", "") or "（未转写）"
                    st.text_area(
                        "转写文本", value=txt[:1000], height=150,
                        label_visibility="collapsed", key=f"t_{v['id']}",
                    )
                    st.markdown("**🎯 核心观点**")
                    if v.get("viewpoint"):
                        st.info(v["viewpoint"])
                    else:
                        st.caption("（未提取）")
                with col_c:
                    st.markdown("**💬 热门评论**")
                    comments = get_comments_by_video(v["id"])
                    if comments:
                        for c in comments[:10]:
                            st.caption(
                                f"👍 {c['digg_count']}  "
                                f"{c['author']}: {c['text'][:80]}"
                            )
                    else:
                        st.caption("（无评论数据）")

        # ── 观点画像 ──
        conn = get_connection()
        sr = conn.execute(
            "SELECT * FROM viewpoint_summaries WHERE big_v_id = ? ORDER BY generated_at DESC LIMIT 1",
            (_current_bv_id,),
        ).fetchone()
        conn.close()
        if sr:
            st.markdown("---")
            st.markdown("### 🧠 观点画像")
            st.markdown(sr["summary_text"])
    else:
        st.info("👈 左侧选择平台和大V，或添加新大V开始追踪")

