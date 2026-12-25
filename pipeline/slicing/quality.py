"""切割和教学共用的交付检查（SPEC-012 R3、R8、R9）。不改动识别结果或切点。"""

import math
import re
import wave
from pathlib import Path
from statistics import median

OUTSIDE = "片头片尾"


class QualityError(ValueError):
    def __init__(self, code: int, reason: str):
        super().__init__(reason)
        self.code = code


def has_words(text: str) -> bool:
    return bool(re.search(r"[a-zA-Z0-9]", text))


def recognized_sentences(asr: dict) -> list[dict]:
    channels = asr.get("transcripts")
    if not channels or not channels[0].get("sentences"):
        raise QualityError(33, "未识别到英文正文")
    return channels[0]["sentences"]


def check_match(matched: int, total: int) -> None:
    if total <= 0:
        raise QualityError(31, "讲稿没有可对齐的词")
    if matched * 5 < total * 4:
        raise QualityError(32, f"对上 {matched}/{total} 个词，低于 80%，请核对讲稿和录音版本")


def check_sentences(sentences: list[dict], duration: float) -> None:
    """句子时间按秒计。词位仅辅助显示，不能拿精修后的句界去裁词。"""
    previous = 0
    body = False
    for i, s in enumerate(sentences):
        start, end = s.get("start"), s.get("end")
        if type(s.get("id")) is not int or s["id"] != i:
            raise QualityError(34, f"第 {i} 句编号不连续")
        if not all(type(t) in (int, float) and math.isfinite(t) for t in (start, end)):
            raise QualityError(34, f"第 {i} 句起止时间无效")
        if not previous <= start < end <= duration:
            raise QualityError(34, f"第 {i} 句时间重叠、越界或时长不为正，请核对切点")
        previous = end
        speaker = s.get("speaker")
        if not isinstance(speaker, str) or not speaker.strip():
            raise QualityError(33, f"第 {i} 句没有说话人")
        if speaker.strip() != OUTSIDE and has_words(s.get("text") or ""):
            body = True
    if not body:
        raise QualityError(33, "未识别到可学习的英文正文")


def check_recording(sentences: list[dict], wav: Path) -> None:
    """只拦整段正文全零。音乐或背景噪声无法靠振幅判断，仍需听课。"""
    with wave.open(str(wav), "rb") as source:
        rate = source.getframerate()
        check_sentences(sentences, source.getnframes() / rate)
        for s in sentences:
            if s["speaker"].strip() == OUTSIDE or not has_words(s.get("text") or ""):
                continue
            source.setpos(int(s["start"] * rate))
            if any(source.readframes(int((s["end"] - s["start"]) * rate))):
                return
    raise QualityError(33, "正文区间只有静音，请核对录音")


def shift_summary(stats: dict) -> str:
    if not stats["boundaries"]:
        return "只有一句，没有相邻句可比较"

    def describe(values):
        return f"中位 {median(values)*1000:+.0f} 毫秒（最远 {max(map(abs, values))*1000:.0f} 毫秒）"

    return f"句首{describe(stats['start_shift'])}、句末{describe(stats['end_shift'])}"
