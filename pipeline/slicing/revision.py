"""SPEC-012 R12。学生听的是 M4A。录音、分句和教学内容各有自己的版本。"""

import hashlib
import json
from pathlib import Path


def digest(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def timeline_version(sentences: list[dict]) -> str:
    """只取切割输出，忽略教学阶段加上的翻译、词键和注释。"""
    rows = [
        [s["id"], s["start"], s["end"], s.get("speaker"), s["text"],
         [[w["text"], w.get("start"), w.get("end")] for w in s.get("words", [])]]
        for s in sentences
    ]
    return hashlib.sha256(json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def identify(data: dict, folder: Path, *, edited: bool = False) -> None:
    """给旧数据补摘要。已有摘要必须吻合，人工修订仅可改变时间轴。"""
    recording = digest(folder / "audio.m4a")
    version = timeline_version(data["sentences"])
    if data.get("recording", recording) != recording:
        raise ValueError("播放录音与切割结果不符，请恢复原录音")
    if not edited and data.get("timelineVersion", version) != version:
        raise ValueError("分句与切割版本不符，请重新切割")
    data.update(recording=recording, timelineVersion=version)
