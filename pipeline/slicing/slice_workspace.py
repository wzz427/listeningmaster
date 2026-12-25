"""SPEC-012 R10。隔离会写同一个 timeline.json 的各步，成功后才换出结果。"""

import hashlib
import json
import shutil
import tempfile
import wave
from pathlib import Path

if __package__:
    from .quality import QualityError
else:
    from quality import QualityError

SOURCE = "slicing_source.json"
CACHES = ("audio.m4a", "audio_16k.wav", "asr_raw.json", "ear_cache.json", "llm_cache.json")
REPORTS = ("align_report.md", "bounds_report.md", "ear_report.md", "quality_report.md")


def digest(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def same_recording(old: Path, mp3: Path, scratch: Path) -> bool:
    """旧课没有来源记录。用已有参考声核对，干净检出没有 WAV 时比对重新转出的播放文件。"""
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
            return True
    m4a = old / "audio.m4a"
    if m4a.exists():
        return digest(m4a) == digest(audio.to_m4a(mp3, scratch / "verify.m4a"))
    return False


def copy_retry_cache(src: Path, dest: Path) -> None:
    """网站仅在同一账号、同一材料下复用。时间轴、报告和成课文件不能带入重试。"""
    if not (src / SOURCE).is_file():
        return
    dest.mkdir(parents=True, exist_ok=True)
    for name in (*CACHES, SOURCE):
        if (src / name).is_file():
            shutil.copy2(src / name, dest)


def prepare(lesson: str, root: Path, scratch: Path, force_asr: bool) -> str:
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
    reuse = set(CACHES)
    if force_asr:
        reuse.discard("asr_raw.json")
    if source.exists():
        saved = json.loads(source.read_text("utf8"))
        if signature != saved["mp3"]:
            raise QualityError(10, "录音已变，请另建一课，原课保留")
        for name in reuse:
            if (old / name).exists() and digest(old / name) != saved["files"].get(name):
                raise QualityError(10, f"{name} 与上次备课不一致，请核对后再试")
    elif any((old / name).exists() for name in (*CACHES, "timeline.json", "lesson.json")):
        if not same_recording(old, mp3, scratch):
            raise QualityError(10, "无法确认是原录音，请恢复原音频或另建一课")
    for path in [*material.glob("*transcript.pdf"), material / "transcript.txt"]:
        if path.is_file():
            shutil.copy2(path, md)
    for name in (*reuse, "bounds_manual.json", "speaker_manual.json"):
        if (old / name).is_file():
            shutil.copy2(old / name, ld)
    return signature


def publish(old: Path, stage: Path, signature: str, *, complete: bool) -> None:
    """逐文件替换，时间轴最后提交。普通写入失败回退此前的替换。"""
    files = {name: digest(stage / name) for name in CACHES if (stage / name).is_file()}
    (stage / SOURCE).write_text(json.dumps({"mp3": signature, "files": files}, indent=2), encoding="utf8")
    outputs = [*files, SOURCE]
    if complete:
        outputs.extend((*REPORTS, "timeline.json"))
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
