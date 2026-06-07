"""
Whisper 语音转写模块。
使用 OpenAI Whisper 将视频音频转为文字。
支持 GPU（CUDA）加速，支持多语言。
"""
import json
import os
import torch
from pathlib import Path

import whisper


class Transcriber:
    def __init__(self, model_name: str = "base", device: str | None = None):
        """
        Args:
            model_name: Whisper 模型大小 (tiny/base/small/medium/large-v3)
            device: 计算设备，"cuda" / "cpu" / None（自动检测）
        """
        if device is None:
            device = "cuda" if torch.cuda.is_available() else "cpu"
        self.device = device
        self.model_name = model_name

        gpu_info = f" ({torch.cuda.get_device_name(0)})" if device == "cuda" and torch.cuda.is_available() else ""
        print(f"🔄 加载 Whisper 模型 ({model_name})...")
        # 屏蔽 tqdm 下载进度条（太吵）
        os.environ["TQDM_DISABLE"] = "1"
        try:
            self._model = whisper.load_model(model_name, device=device)
        finally:
            os.environ.pop("TQDM_DISABLE", None)

    def transcribe(self, video_path: str | Path, language: str | None = None) -> dict:
        """
        转写视频文件。

        Args:
            video_path: 视频或音频文件路径
            language: 语言代码（"zh"=中文, "en"=英文, None=自动检测）

        返回 {"text": "...", "segments": [...]}
        """
        video_path = str(video_path)
        if not os.path.exists(video_path):
            raise FileNotFoundError(f"视频文件不存在: {video_path}")

        print(f"   🎙️ 正在转写: {Path(video_path).name}")
        result = self._model.transcribe(video_path, language=language)
        return {
            "text": result["text"].strip(),
            "segments": result.get("segments", []),
        }

    def extract_audio(self, video_path: str | Path) -> str:
        """
        从视频中提取音频临时文件。
        使用 ffmpeg（需系统安装）。
        """
        import subprocess
        import tempfile
        video_path = str(video_path)
        audio_ext = ".wav"
        fd, audio_path = tempfile.mkstemp(suffix=audio_ext, prefix="whisper_")
        os.close(fd)

        subprocess.run(
            ["ffmpeg", "-i", video_path, "-vn", "-acodec", "pcm_s16le",
             "-ar", "16000", "-ac", "1", audio_path, "-y"],
            capture_output=True,
            check=True,
        )
        return audio_path
