"""金样考卷：切割引擎（pipeline/slicing）改代码必过（SPEC-012 R1–R7，owner 2026-11-03 拍板；
2026-11-04 加无讲稿路 A94/A95，SPEC-013 R10）。

为什么要有：改边界代码以前只能靠人耳抽查才知道退没退步；现在四课的 timeline 就是标准答案，
重放一遍逐句对，退步当场红。金样另有三处人工标准答案：第一集 7 句疑难归因（SPEC-004 的表）、
4 条人耳确认（lessons/260821/bounds_manual.json）、250123 结尾预告的说话人（lessons/250123/speaker_manual.json）。

离线：识别吃 asr_raw.json、机器耳朵吃 ear_cache.json，全程不联网不花钱（换 STEP、MAX_MOVE 这类
会改试探点阵的参数做实验时，删对应课的 ear_cache.json 重听——SPEC-012 R7）。无讲稿路的考题和
答案在 tests/fixtures/free/（去参数重识别的 asr＋大模型回答缓存＋free 金样），造题跑
tests/make_free_fixtures.py（联网、几分钱）。

查七样：
A1 四课用一条命令（run.run）在临时目录重放，timeline 和金样逐句完全一致——搬家不改结果（R1）、
   一条命令跑完整条链（R2）。
A2 对上率四课都 ≥ 80%（R3 红线；低于先怀疑讲稿和录音不是同一版）。
A3 重放出的 engine 版本 ＝ version.py 的 ENGINE_VERSION，四课金样里写的也是它（R4）。
A4 第一集 4 条人耳确认：重放的起止 ＝ bounds_manual.json 的值（R5，人耳盖过机器）。
A5 考卷真咬人：把机器耳朵的句末余量 PAD 故意改坏重放第一集，必须和金样不一样——一样说明这份
   考卷是橡皮图章，本身就不过（R6）。只动 PAD 这类不改试探点阵的参数；考卷把耳朵换成了「一联网
   就报错」的哨兵，谁改出缓存没有的片段谁当场红（R7）。
A94 四课无讲稿路离线重放（拼词/巨词/并句/起名）＝ tests/fixtures/free/ 的 free 金样（SPEC-013 R10）。
   只重放对齐这一步——精修、机器耳朵两步和带讲稿路共用代码，A1 那半边看住；大模型换哨兵只吃缓存。
A95 无讲稿考卷真咬人：把标点并半句关掉重放快餐课，必须和 free 金样不一样。

跑法：<pywork python> tests/test_slicing.py   （约半分钟，不联网）
"""

import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline" / "slicing"))
import ear_bounds  # noqa: E402
import no_transcript  # noqa: E402
from revision import identify  # noqa: E402
import run as engine  # noqa: E402  —— 名字太通用，用 engine 称呼
import transcript  # noqa: E402
import version  # noqa: E402


def _no_network(path, tries=6):
    raise RuntimeError("考卷不联网：机器耳朵缓存里没有这个片段——改了会改试探点阵的参数？"
                       "删对应课的 ear_cache.json 重听（SPEC-012 R7）")


ear_bounds.hear = _no_network   # 考卷只吃缓存，想联网就大声失败，绝不悄悄花钱
engine.asr_probe.build = _no_network

LESSONS = ["260821", "250918", "261009", "250123"]
MANUAL_LESSON = "260821"   # bounds_manual.json 只第一集有（SPEC-004 R5）

failures: list[str] = []
passes: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    (passes if ok else failures).append(name)
    print(f"  {'通过' if ok else '未通过'}　{name}" + (f"　{detail}" if detail else ""))


def replay(lesson: str):
    """把一课的输入搬进临时目录，用引擎一条命令重放；返回（重放出的 timeline，质量统计）。不碰正式课目录。"""
    tmp = Path(tempfile.mkdtemp())
    lesson_dir = tmp / "lessons" / lesson
    material_dir = tmp / "materials" / lesson
    lesson_dir.mkdir(parents=True)
    material_dir.mkdir(parents=True)
    for f in (ROOT / "materials" / lesson).iterdir():
        if f.suffix in (".mp3", ".pdf", ".txt"):
            shutil.copy2(f, material_dir / f.name)
    for name in ("asr_raw.json", "ear_cache.json", "audio.m4a", "audio_16k.wav",
                 "bounds_manual.json", "speaker_manual.json"):
        src = ROOT / "lessons" / lesson / name
        if src.exists():
            shutil.copy2(src, lesson_dir / name)
    try:
        stats = engine.run(lesson, root=tmp)
        timeline = json.loads((lesson_dir / "timeline.json").read_text(encoding="utf-8"))
        return timeline, stats
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def golden(lesson: str) -> dict:
    return json.loads((ROOT / "lessons" / lesson / "timeline.json").read_text(encoding="utf8"))


def _no_network_llm(*args, **kwargs):
    raise RuntimeError("考卷不联网：大模型缓存里没有这一问——先跑 tests/make_free_fixtures.py 重造缓存（SPEC-013 R10）")


def free_replay(lesson: str) -> dict:
    """无讲稿路只重放对齐这一步（no_transcript.build）：精修、机器耳朵两步和带讲稿路共用代码，
    A1 那半边已经看住。识别和起名/巨词的大模型回答都从 fixtures 拷进临时目录。"""
    tmp = Path(tempfile.mkdtemp())
    lesson_dir = tmp / "lessons" / lesson
    material_dir = tmp / "materials" / lesson
    lesson_dir.mkdir(parents=True)
    material_dir.mkdir(parents=True)
    for f in (ROOT / "materials" / lesson).glob("*.mp3"):
        shutil.copy2(f, material_dir / f.name)   # timeline 的 audio 字段要文件名
    fixture = ROOT / "tests" / "fixtures" / "free"
    shutil.copy2(fixture / f"{lesson}_asr.json", lesson_dir / "asr_raw.json")
    shutil.copy2(fixture / f"{lesson}_llm_cache.json", lesson_dir / "llm_cache.json")
    saved = no_transcript.call
    no_transcript.call = _no_network_llm        # 只吃缓存，想联网就大声失败
    try:
        no_transcript.build(lesson, root=tmp)
        return json.loads((lesson_dir / "timeline.json").read_text(encoding="utf8"))
    finally:
        no_transcript.call = saved
        shutil.rmtree(tmp, ignore_errors=True)


def free_gold(lesson: str) -> dict:
    return json.loads((ROOT / "tests" / "fixtures" / "free" / f"{lesson}_gold.json").read_text(encoding="utf8"))


def main() -> None:
    print("\n【A1/A2/A3/A4 四课重放对金样】（离线，吃 asr_raw 和耳朵缓存）")
    replays: dict[str, tuple[dict, dict]] = {}
    for lesson in LESSONS:
        timeline, stats = replay(lesson)
        replays[lesson] = (timeline, stats)
        gold = golden(lesson)
        # 旧金样只有引擎版本。保留原件，按金样自己的录音和逐句数据补算两个摘要。
        identify(gold, ROOT / "lessons" / lesson)
        check(f"A1 {lesson} 一条命令重放＝金样，逐句完全一致", timeline == gold)
        check(f"A2 {lesson} 对上率 ≥ 80%", stats["align"]["match_rate"] >= 0.80,
              f"{stats['align']['matched']}/{stats['align']['script_words']}（{stats['align']['match_rate']:.0%}）")
        check(f"A3 {lesson} engine 版本＝version.py", timeline.get("engine") == version.ENGINE_VERSION
              and gold.get("engine") == version.ENGINE_VERSION, timeline.get("engine", ""))

    manual = json.loads((ROOT / "lessons" / MANUAL_LESSON / "bounds_manual.json").read_text(encoding="utf-8"))
    by_id = {s["id"]: s for s in replays[MANUAL_LESSON][0]["sentences"]}
    bad = [f"第{sid}句{side}" for sid, fix in manual["sentences"].items()
           for side in ("start", "end") if side in fix and by_id[int(sid)][side] != fix[side]]
    check(f"A4 第一集 {len(manual['sentences'])} 条人耳确认全部生效（起止＝bounds_manual.json）",
          not bad, "、".join(bad))

    print("\n【A5 考卷真咬人】把机器耳朵的句末余量 PAD 从 0.03 改成 0.10，重放第一集必须和金样不一样")
    saved = ear_bounds.PAD
    try:
        ear_bounds.PAD = 0.10   # 只改本地计算、不改听哪些片段（考卷才离线得起来，SPEC-012 R6）
        sabotaged, _ = replay(MANUAL_LESSON)
        check("A5 改坏参数后重放 ≠ 金样（考卷能查出退步）",
              sabotaged["sentences"] != golden(MANUAL_LESSON)["sentences"])
    finally:
        ear_bounds.PAD = saved

    print("\n【A94/A95 无讲稿路离线重放对 free 金样】（SPEC-013 R10；识别和大模型回答都吃 tests/fixtures/free/）")
    for lesson in LESSONS:
        check("A94 无讲稿重放＝free 金样（拼词/巨词/并句/起名逐句一致）",
              free_replay(lesson) == free_gold(lesson), lesson)

    print("【A95 无讲稿考卷真咬人】把标点并半句关掉重放快餐课，必须和 free 金样不一样")
    saved_fn = no_transcript.merge_halves
    no_transcript.merge_halves = lambda sentences: 0   # 只关这一步：不改下句、也不并
    try:
        check("A95 关掉并句后重放 ≠ free 金样（考卷能查出退步）", free_replay("250123") != free_gold("250123"))
    finally:
        no_transcript.merge_halves = saved_fn

    print("\n【A96 讲稿插播嘉宾说话人识别】（BBC PDF 单次/多词带头衔/歌曲片段 + .txt 冒号单次嘉宾）")
    s_250123 = {s["speaker"] for s in replays["250123"][0]["sentences"]}
    check("A96a 250123 认出单次出现与三词嘉宾（Adam Chandler / Andie Sophia Fontaine）",
          {"Adam Chandler", "Andie Sophia Fontaine"}.issubset(s_250123), str(sorted(s_250123)))
    tl_250918 = replays["250918"][0]["sentences"]
    s_250918 = {s["speaker"] for s in tl_250918}
    abby_sent = next((s for s in tl_250918 if "Abby," in s["text"] and "humanoid" in s["text"]), None)
    check("A96b 250918 认出两次嘉宾 Grace Brown 且句首 Abby 不裂给 Neil",
          "Grace Brown" in s_250918 and abby_sent is not None and abby_sent["speaker"] == "Grace Brown",
          abby_sent["speaker"] if abby_sent else "未找到 Abby 句")
    pdf_250807 = next((ROOT / "materials" / "250807").glob("*transcript.pdf"))
    sp_250807 = {t.speaker for t in transcript.read_turns(pdf_250807)}
    check("A96c 250807 PDF 认出三词带头衔嘉宾 Dr Peter Olusoga",
          "Dr Peter Olusoga" in sp_250807, str(sorted(sp_250807)))
    pdf_250130 = next((ROOT / "materials" / "250130").glob("*transcript.pdf"))
    sp_250130 = {t.speaker for t in transcript.read_turns(pdf_250130)}
    check("A96d 250130 PDF 认出嘉宾与歌曲片段 Clip from song",
          {"Bailey Tomkinson", "Josh Robinson", "Clip from song"}.issubset(sp_250130), str(sorted(sp_250130)))
    tmp_txt = Path(tempfile.mkdtemp()) / "transcript.txt"
    try:
        tmp_txt.write_text(
            "Neil: Hello and welcome.\n"
            "Beth: Today we hear from two guests.\n"
            "Dr Peter Olusoga: Appreciation helps.\n"
            "Adam Chandler: Fast food grew quickly.\n"
            "Neil: Interesting.\n"
            "Beth: Indeed.\n"
            "Neil: Goodbye.\n"
            "Beth: Bye.\n",
            encoding="utf-8",
        )
        sp_txt = {t.speaker for t in transcript.read_turns(tmp_txt)}
        check("A96e 纯文本 .txt 冒号格式认出单次嘉宾与带头衔姓名",
              {"Neil", "Beth", "Dr Peter Olusoga", "Adam Chandler"} == sp_txt, str(sorted(sp_txt)))
    finally:
        shutil.rmtree(tmp_txt.parent, ignore_errors=True)

    print(f"\n通过 {len(passes)} 项，未通过 {len(failures)} 项")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
