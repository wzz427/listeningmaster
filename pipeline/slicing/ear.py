"""机器耳朵：把一段声音交给百炼语音识别，听出来是哪些词。

为什么需要它（2026-09-22）：按音量找句子和单词的边界，会被各种情况骗——
句首垫着片尾音乐，就找不到「安静」；k、t、p 这类音发之前嘴先闭住，那一下很安静，却在词的中间。
光核对「切口处安不安静」，切错了也发现不了；要听切下来的这一段说的是不是那几个词。
机器耳朵对很短的碎片不敏感，最后还得人耳抽查，但它能把明显的错先挑出来。

用 qwen-audio-3.1-asr-flash（直连百炼 multimodal-generation 接口，Base64 Data URI 上传，
适合几秒的短片段；旧模型 qwen3-asr-flash 2027-03-01 下线，2026-12-02 迁到 3.1）。
密钥从 pipeline/keys.py 读，不打印（红线）。
"""

import base64
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # keys.py 在 pipeline/ 根上
from keys import read_key  # noqa: E402

MODEL = "qwen-audio-3.1-asr-flash"
PARAMETERS = {"language_hints": ["en"]}
ENDPOINT = "https://dashscope.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation"
# 机器耳朵的写法和讲稿不一样、但说的是同一个词
ALIASES = {"ok": "okay", "hmm": "mmm", "mm": "mmm", "hm": "mmm", "yep": "yep", "yup": "yep"}


def hear(path: Path, tries: int = 6) -> str:
    """失败了就等一会儿重试。一分钟里调得太多会被限流；限流时返回的不是识别结果，
    当成「没听到」就会误判（2026-09-22 踩过：前一百来次之后全部失败，句首一个都没修好）。"""
    path = Path(path)
    fmt = path.suffix.lstrip(".").lower() or "wav"
    mime = "audio/mpeg" if fmt == "mp3" else f"audio/{fmt}"
    data_uri = f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode('ascii')}"
    payload = json.dumps({
        "model": MODEL,
        "input": {"messages": [{"role": "user", "content": [
            {"type": "input_audio", "input_audio": {"data": data_uri}}
        ]}]},
        "parameters": {"format": fmt, **PARAMETERS},
    }).encode("utf-8")
    headers = {
        "Authorization": f"Bearer {read_key('qwen')}",
        "Content-Type": "application/json",
        "X-DashScope-SSE": "disable",
    }

    code = ""
    for k in range(tries):
        req = urllib.request.Request(ENDPOINT, data=payload, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            out = data.get("output") or {}
            text = out.get("text")
            if text is None:
                text = ((out.get("output") or {}).get("sentence") or {}).get("text")
            if isinstance(text, str):
                return text.strip()
            code = str(data.get("code") or "EMPTY_OUTPUT")
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")
            try:
                err = json.loads(body)
            except ValueError:
                err = {}
            # 3.1 遇到纯静音或听不出词的短片段会报 400 + ASR_RESPONSE_HAVE_NO_WORDS，算没听到
            if "ASR_RESPONSE_HAVE_NO_WORDS" in str(err.get("message") or ""):
                return ""
            code = str(err.get("code") or e.code)
            if e.code in (401, 403):
                raise RuntimeError(f"机器耳朵鉴权失败：{code}") from None
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
            code = type(e).__name__
        if k + 1 < tries:
            time.sleep(2 * 2 ** k)
    raise RuntimeError(f"机器耳朵连试 {tries} 次都失败：{code}")


def words_of(text: str) -> list[str]:
    words = re.sub(r"[^a-z0-9' ]", " ", text.lower().replace("’", "'")).split()
    return [ALIASES.get(w, w) for w in words if w]
