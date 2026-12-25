"""SPEC-012 R10。隔离会写同一个 timeline.json 的各步，成功后才换出结果。"""

import json
import shutil
import tempfile
import wave
from pathlib import Path

if __package__:
    from .quality import QualityError
    from .revision import digest
else:
    from quality import QualityError
    from revision import digest

SOURCE = "slicing_source.json"
CACHES = ("audio.m4a", "audio_16k.wav", "asr_raw.json", "ear_cache.json", "llm_cache.json")
REPORTS = ("align_report.md", "bounds_report.md", "ear_report.md", "quality_report.md")


# 旧样例有的识别于说话人参数调整前。这里只限定可重放旧缓存的配置，
# 不能倒推当时的请求。实际沿用的旧文件另标 legacy，绝不冒充新识别。
LEGACY = {
    "audio.m4a": ["-vn", "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart"],
    "audio_16k.wav": ["-ac", "1", "-ar", "16000", "-sample_fmt", "s16"],
    "asr_raw.json": {"model": "qwen-audio-3.0-asr-flash-filetrans",
                     "language_hints": ["en"], "diarization_enabled": True},
    "ear_cache.json": {"model": "qwen-audio-3.1-asr-flash", "language_hints": ["en"],
                       "format": "wav", "rate": 16000},
}


def conditions() -> dict:
    # 延迟导入，网站仅搬运重试缓存时不加载识别 SDK。
    if __package__:
        from . import asr_probe, audio, ear, ear_bounds, no_transcript
    else:
        import asr_probe
        import audio
        import ear
        import ear_bounds
        import no_transcript
    return {
        "audio.m4a": audio.M4A_OPTIONS, "audio_16k.wav": audio.WAV_OPTIONS,
        "asr_raw.json": {"model": asr_probe.MODEL, **asr_probe.PARAMETERS},
        "ear_cache.json": {"model": ear.MODEL, "format": "wav", "rate": ear_bounds.RATE, **ear.PARAMETERS},
        "llm_cache.json": no_transcript.model_settings(),
    }


def same_recording(old: Path, mp3: Path, scratch: Path) -> bool:
    """旧课没有来源记录。参考声和播放声分别核对，避免 WAV 正确却给错 M4A 盖章。"""
    if __package__:
        from . import audio
    else:
        import audio

    wav = old / "audio_16k.wav"
    if wav.exists():
        candidate = audio.to_mono_16k_wav(mp3, scratch / "verify.wav")
        with wave.open(str(wav)) as a, wave.open(str(candidate)) as b:
            if a.getparams()[:4] != b.getparams()[:4]:
                return False
            while block := a.readframes(65536):
                if block != b.readframes(65536):
                    return False
    m4a = old / "audio.m4a"
    if m4a.exists():
        return digest(m4a) == digest(audio.to_m4a(mp3, scratch / "verify.m4a"))
    return wav.exists()


def copy_retry_cache(src: Path, dest: Path) -> None:
    """网站仅在同一账号、同一材料下复用。时间轴、报告和成课文件不能带入重试。"""
    if not (src / SOURCE).is_file():
        return
    dest.mkdir(parents=True, exist_ok=True)
    for name in (*CACHES, SOURCE):
        if (src / name).is_file():
            shutil.copy2(src / name, dest)


def prepare(lesson: str, root: Path, scratch: Path, force_asr: bool) -> dict:
    """仅复制可重用的输入，不带入旧时间轴或旧报告。"""
    old = root / "lessons" / lesson
    material = root / "materials" / lesson
    md = scratch / "materials" / lesson
    ld = scratch / "lessons" / lesson
    md.mkdir(parents=True)
    ld.mkdir(parents=True)
    files = list(material.glob("*.mp3"))
    if len(files) != 1:
        raise QualityError(10, "每课请放一份 MP3")
    mp3 = Path(shutil.copy2(files[0], md))
    signature = digest(mp3)
    source = old / SOURCE
    saved = {}
    if source.exists():
        saved = json.loads(source.read_text("utf8"))
        if signature != saved["mp3"]:
            raise QualityError(10, "录音已变，请另建一课，原课保留")
    elif any((old / name).exists() for name in (*CACHES, "timeline.json", "lesson.json")):
        if not same_recording(old, mp3, scratch):
            raise QualityError(10, "无法确认是原录音，请恢复原音频或另建一课")
    current = conditions()
    previous = saved.get("conditions", LEGACY)
    reuse = {name for name in CACHES if (old / name).is_file() and
             (name == "llm_cache.json" or previous.get(name) == current[name])}
    # 无稿模型缓存按每条请求的完整条件隔离。整段识别和短句复听都依赖参考声。
    if previous.get("audio_16k.wav") != current["audio_16k.wav"]:
        reuse.difference_update(("asr_raw.json", "ear_cache.json"))
    if force_asr:
        reuse.discard("asr_raw.json")
    if (old / "lesson.json").exists() and "audio.m4a" not in reuse:
        raise QualityError(10, "播放音频缺失或转码条件改变，请恢复原音频或另建一课")
    if saved:
        for name in reuse:
            if digest(old / name) != saved["files"].get(name):
                raise QualityError(10, f"{name} 与上次备课不一致，请核对后再试")
    legacy = sorted(reuse.intersection(saved.get("legacy", CACHES)))
    for path in [*material.glob("*transcript.pdf"), material / "transcript.txt"]:
        if path.is_file():
            shutil.copy2(path, md)
    for name in (*reuse, "bounds_manual.json", "speaker_manual.json"):
        if (old / name).is_file():
            shutil.copy2(old / name, ld)
    return {"mp3": signature, "conditions": current, "legacy": legacy}


def publish(old: Path, stage: Path, signature: dict, *, complete: bool) -> None:
    """逐文件替换，时间轴最后提交。普通写入失败回退此前的替换。"""
    files = {name: digest(stage / name) for name in CACHES if (stage / name).is_file()}
    (stage / SOURCE).write_text(json.dumps({**signature, "files": files}, indent=2), encoding="utf8")
    outputs = [*files, SOURCE]
    if complete:
        outputs.extend((*REPORTS, "timeline.json"))
    replace_outputs(old, stage, outputs)


def replace_outputs(old: Path, stage: Path, outputs: list[str]) -> None:
    """切割与教学分两次交付，各自最后替换入口文件。"""
    with tempfile.TemporaryDirectory(dir=old) as tmp:
        _replace_outputs(old, stage, outputs, Path(tmp))


def _replace_outputs(old: Path, stage: Path, outputs: list[str], backup: Path) -> None:
    # 原材料和课程可能跨盘，最后的替换和回退都留在课程所在的文件系统内。
    replaced = []
    try:
        for name in outputs:
            src, dest = stage / name, old / name
            if dest.exists():
                if digest(dest) == digest(src):
                    continue
                shutil.copy2(dest, backup / name)
            pending = backup / "pending"
            shutil.copy2(src, pending)
            pending.replace(dest)
            replaced.append(name)
    except OSError:
        for name in reversed(replaced):
            if (backup / name).exists():
                (backup / name).replace(old / name)
            else:
                (old / name).unlink()
        raise
