"""
DeepSeek 观点提取 + 文案生成模块。
"""
import requests
import os

DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
DEEPSEEK_MODEL = os.environ.get("DEEPSEEK_MODEL", "deepseek-chat")


def _call_deepseek(system_prompt: str, user_prompt: str,
                   temperature: float = 0.7, max_tokens: int = 1000) -> str:
    """调用 DeepSeek API 通用方法"""
    if not DEEPSEEK_API_KEY:
        raise ValueError("DEEPSEEK_API_KEY 未设置")

    resp = requests.post(
        f"{DEEPSEEK_BASE_URL}/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
            "Content-Type": "application/json",
        },
        json={
            "model": DEEPSEEK_MODEL,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
        },
        timeout=120,
    )
    if resp.status_code != 200:
        raise RuntimeError(f"API 错误: {resp.status_code} {resp.text[:200]}")

    return resp.json()["choices"][0]["message"]["content"].strip()


def extract_viewpoint(transcript: str, title: str = "") -> str:
    """
    从视频转写字幕中提取核心观点。
    """
    system_prompt = "你是一个专业的视频内容分析师。请从视频字幕中提取核心观点，用 100-200 字简洁概括。"
    user_prompt = f"视频标题: {title}\n\n字幕内容:\n{transcript[:4000]}"
    return _call_deepseek(system_prompt, user_prompt, temperature=0.3, max_tokens=500)


def generate_viewpoint_summary(videos: list[dict]) -> str:
    """
    综合大V所有视频的观点，生成观点画像。
    videos: [{"title": str, "transcript": str, "viewpoint": str, "like_count": int}, ...]
    """
    if not videos:
        return ""

    summaries = []
    for i, v in enumerate(videos):
        summaries.append(
            f"视频{i+1}: {v.get('title', '')[:50]}\n"
            f"观点: {v.get('viewpoint', '')[:300]}\n"
            f"点赞: {v.get('like_count', 0)}"
        )

    system_prompt = (
        "你是一个内容策略分析师。请根据以下视频观点，总结该创作者的核心观点体系、常用论证方式和内容倾向。\n\n"
        "要求：输出控制在 2000 字以内，结构清晰（分点 + 小标题），避免空泛的套话，直接给出干货。"
    )
    user_prompt = f"共 {len(videos)} 个视频的观点:\n\n" + "\n---\n".join(summaries)
    return _call_deepseek(system_prompt, user_prompt, temperature=0.3, max_tokens=3000)


def generate_copywriting(topic: str, big_v_name: str,
                         viewpoint_summary: str, videos: list[dict]) -> dict:
    """
    模仿指定大V的风格生成文案。
    返回 {"version_a": {"title", "description", "script"}, "version_b": {...}}
    """
    examples = []
    for v in videos[:3]:
        examples.append(
            f"标题: {v.get('title', '')[:50]}\n"
            f"观点: {v.get('viewpoint', '')[:200]}"
        )

    system_prompt = f"你是一个短视频口播文案专家。请模仿 {big_v_name} 的风格创作文案。"

    user_prompt = f"""该创作者的观点画像:
{viewpoint_summary[:1000]}

部分历史观点参考:
{chr(10).join(examples)}

请就以下话题，以该创作者的风格创作2个版本的口播文案:
话题: {topic}

要求:
1. 版本A和版本B要有不同的切入角度
2. 开头前3秒必须有强钩子
3. 每段标注语气提示（正常/激昂/低沉/疑问）
4. 标题≤16字，简介≤100字，文案250-350字

严格按以下格式:
版本A：
标题：内容
简介：内容
文案：
文案内容...

版本B：
标题：内容
简介：内容
文案：
文案内容..."""

    content = _call_deepseek(system_prompt, user_prompt, temperature=0.7, max_tokens=2000)

    # 解析结果
    import re
    parts = re.split(r"版本[AB][：:]?\s*", content)

    def parse_one(text: str) -> dict:
        title = desc = ""
        script = ""
        section = None
        for line in text.strip().split("\n"):
            clean_line = line.replace("**", "").replace("###", "").strip()
            if clean_line.startswith("标题") or clean_line.startswith("标题："):
                title = clean_line.split("：", 1)[-1].split(":", 1)[-1].strip()
            elif clean_line.startswith("简介") or clean_line.startswith("简介："):
                desc = clean_line.split("：", 1)[-1].split(":", 1)[-1].strip()
            elif clean_line.strip() in ("文案：", "文案:", "文案"):
                section = "script"
            elif section == "script":
                script += line + "\n"
        return {"title": title, "description": desc, "script": script.strip()}

    va = parse_one(parts[1]) if len(parts) >= 2 else {"title": "", "description": "", "script": ""}
    vb = parse_one(parts[2]) if len(parts) >= 3 else {"title": "", "description": "", "script": ""}

    return {"version_a": va, "version_b": vb}
