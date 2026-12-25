"""备课时用大模型生成的内容：每句的中文翻译、每个词点开看的那一行、哪些词是生词、按话题分的段。

决策 D3：只在备课阶段离线跑一次，结果写进课程文件；播放器不调接口。
决策 D12：第一版就要中文释义，所以这一步排在播放器前面。
决策 D22：正文按话题切成两分钟左右一段，一段一段精听；每段一个中文小标题。
决策 D30：每个词点开看的那一行（词性、英式音标、这句里的意思）在这里整句写好（pipeline/explain.py 的 prepare），点词马上出来；
展开的常见意思、搭配、例句不在这里写，孩子点了展开才查（决策 D29）。备课要快，几分钟以内。
决策 D27：单个词的朗读从发音词典里拷谷歌英音（pipeline/tts.py）；词典里没有的词和词组点了才让百炼 Emily 读。
内容好不好靠提示词：claude 每换一批材料抽查、改提示词（owner 2026-09-22）。

原始返回存在 lessons/<课>/teach_raw.json，方便复查模型到底说了什么。

重跑时默认复用上一版 lesson.json 里已有的翻译、每个词的那一行、生词和分段，只给新出现的句子和词调模型。
这样改了句子起止时间（refine_bounds.py）之后重建课程文件，不会把 owner 审过的中文换掉。
要全部重新生成就加 --fresh；只重切分段、中文不动就加 --resplit；改了那一行的提示词、只重写每个词的那一行就加 --renote；
只重挑预热关键词就加 --rewarmup（SPEC-010）。
"""

import hashlib
import json
import math
import re
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from llm import call  # noqa: E402
import explain  # noqa: E402
import tts  # noqa: E402
from slicing.audio import to_mono_16k_wav  # noqa: E402
from slicing.quality import check_recording  # noqa: E402
from slicing.revision import identify  # noqa: E402
from slicing.slice_workspace import replace_outputs  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
MODEL = "deepseek-flash"   # 选型见 lessons/260821/model_compare.md
SENTENCES_PER_CALL = 25
WORDS_PER_CALL = 80
SECTION_SECONDS = 120      # 每段尽量不超过这么长（owner 2026-09-21：每段两分钟以内）
OUTSIDE = "片头片尾"

WHO = ("你在为一个刚通过剑桥 PET（B1）、听力偏弱的中国初中生准备英语听力材料的中文辅助内容。"
       "用词要简单、口语化，别用书面腔，别解释得太长。")


def translate(sentences: list[dict], context: str, model: str = MODEL) -> dict[int, str]:
    out: dict[int, str] = {}
    for i in range(0, len(sentences), SENTENCES_PER_CALL):
        chunk = sentences[i:i + SENTENCES_PER_CALL]
        payload = [{"id": s["id"], "speaker": s["speaker"], "text": s["text"]} for s in chunk]
        data, _ = call(
            model,
            WHO + "把每句英文翻成自然的中文口语，一句对一句，不要逐词硬译，不要加解释。"
                  "遇到这一集正在教的英文词（例如 decaf、cut down on），保留英文再补一句中文意思。"
                  '只输出 JSON：{"items":[{"id":数字,"zh":"中文"}]}',
            f"这一集的完整内容（只作背景，不用翻译）：\n{context}\n\n"
            f"要翻译的句子：\n{json.dumps(payload, ensure_ascii=False)}",
        )
        for item in data["items"]:
            out[int(item["id"])] = item["zh"].strip()
        print(f"  翻译进度 {min(i + SENTENCES_PER_CALL, len(sentences))}/{len(sentences)}")
    return out


def mark_hard(words: list[str], sentences: list[dict], context: str, model: str = MODEL) -> dict[str, dict]:
    """挑出 B1 学生可能不认识的词，播放器里标成生词。

    每个词的意思不在这里写（owner 2026-09-22：别在备课时把每个词都解释一遍）：孩子点了才现查（pipeline/explain.py）。
    每个词带上它出现的那句：只给一串词，模型看不出它在这里怎么用，cut down on 里的 cut、down 就挑不出来（2026-09-22 试的）。
    """
    where: dict[str, str] = {}
    for s in sentences:
        for w in s["words"]:
            where.setdefault(normalize(w["text"]), s["text"])
    out = {w: {"hard": False} for w in words}

    def one(i: int) -> dict:
        chunk = [{"w": w, "in": where.get(w, "")} for w in words[i:i + WORDS_PER_CALL]]
        return call(
            model,
            WHO + "从下面的词里挑出生词，播放器会把它们标出来。生词只有两种："
                  "一是这个词本身 B1（剑桥 PET）水平的学生多半不认识；"
                  "二是常见词，但在这一集里用的是不常见的意思，或者是固定说法的一部分，"
                  "例如 take your coffee black 里的 take、black，give up 里的 give、up。"
                  "每个词后面 in 是它出现的那句，一个词一个词看它在那句里是怎么用的。"
                  "PET 词表里的常见词用的是常见意思，就不算（important、problem、weekend 这类都不算）；"
                  "人名、网址里的词、嗯啊之类的语气声也不算；节目片头片尾的预告、订阅推广那类语句"
                  "（若有）里的词也不算——只挑这一课正题的词。宁少勿多。"
                  '每个词都要答，w 原样写。只输出 JSON：{"items":[{"w":"...","hard":false}]}',
            f"这一集的完整内容：\n{context}\n\n"
            f"词：\n{json.dumps(chunk, ensure_ascii=False)}",
        )[0]

    with ThreadPoolExecutor(4) as pool:  # 几批同时问，一集两三百个词几秒钟
        for data in pool.map(one, range(0, len(words), WORDS_PER_CALL)):
            for item in data.get("items") or []:
                if item.get("w") in out:
                    out[item["w"]]["hard"] = item.get("hard") is True
    print(f"  挑生词：{len(words)} 个词里挑出 {sum(g['hard'] for g in out.values())} 个")
    return out


def split_sections(body: list[dict], model: str = MODEL) -> list[dict]:
    """按话题把正文切成几段，返回 [{"first": 这段第一句的 id, "title": 中文小标题}]。

    只让模型给每段的第一句，段和段天然首尾相接，不会漏句、不会重叠。
    """
    payload = [{"id": s["id"], "t": round(s["start"]), "speaker": s["speaker"], "text": s["text"]}
               for s in body]
    total = body[-1]["end"] - body[0]["start"]
    # 只说上限时，模型会切得很碎（2026-09-21 第一次切成 6 段、每段 40 到 70 秒），所以把段数告诉它
    count = math.ceil(total / SECTION_SECONDS)
    data, _ = call(
        model,
        WHO + f"这一集要给孩子一段一段地精听。正文一共约 {total:.0f} 秒，按话题切成 {count} 段左右，"
              f"段数宁少勿多：只要每段不超过约 {SECTION_SECONDS} 秒，就别再往细里切。"
              "只在换话题的地方切，别把一问一答切开；"
              "节目最后如果有复习词汇、道别，单独成一段。t 是这句开始的秒数，用来估每段多长。"
              "每段起一个中文小标题，不超过 14 个字，说这段在聊什么，但不说出答案"
              "（写「不喝咖啡会怎样」，不写「不喝咖啡会犯困」）。"
              '只输出 JSON：{"sections":[{"first":这段第一句的 id,"title":"中文小标题"}]}',
        json.dumps(payload, ensure_ascii=False),
    )
    ids = [s["id"] for s in body]
    titles = {int(x["first"]): x["title"].strip() for x in data["sections"] if int(x["first"]) in ids}
    if not titles:
        raise ValueError("模型给的分段一个都对不上正文的句子，重跑一次")
    if ids[0] not in titles:  # 第一段必须从正文第一句开始
        titles[ids[0]] = titles.pop(min(titles))
    return [{"first": k, "title": titles[k]} for k in sorted(titles)]


def with_last(cuts: list[dict], body: list[dict]) -> list[dict]:
    """补上每段最后一句的 id，并打印每段多长，给 owner 过目。"""
    ids = [s["id"] for s in body]
    by_id = {s["id"]: s for s in body}
    out = []
    for n, cut in enumerate(cuts):
        last = ids[ids.index(cuts[n + 1]["first"]) - 1] if n + 1 < len(cuts) else ids[-1]
        out.append({"first": cut["first"], "last": last, "title": cut["title"]})
        seconds = by_id[last]["end"] - by_id[cut["first"]]["start"]
        count = ids.index(last) - ids.index(cut["first"]) + 1
        warn = "  ← 偏长" if seconds > SECTION_SECONDS + 30 else ""
        print(f"  第 {n + 1} 段  {seconds // 60:.0f} 分 {seconds % 60:02.0f} 秒  {count} 句  {cut['title']}{warn}")
    return out


def normalize(token: str) -> str:
    return re.sub(r"[^a-z0-9']", "", token.lower().replace("\u2019", "'"))



def warmup(body: list[dict], hard_words: list[str], model: str = MODEL) -> list[dict]:
    """挑 5 到 8 个预热关键词并给每个配一句简单例句（SPEC-010 R1、R2）。

    挑词和造句一次问完。实验（2026-11-03，Fast Food 三遍）：前 7 个词三遍完全一致，
    6 个正是 BBC 官方 worksheet 的教学词——模型从全文认得出这一集在反复教哪几个词，
    所以不用像挑生词那样逐个问（SPEC-005 R6 的教训针对的是只给一串裸词）。
    例句难度跟着材料走（比材料低一级），让模型先读材料自己定档：REE（A2）的课例句会更浅。
    """
    text = " ".join(s["text"] for s in body)
    words: list[dict] = []
    for attempt in range(2):
        data, _ = call(
            model,
            WHO + "这一集开听之前有个预热环节：挑 5 到 8 个关键词，先让他的耳朵认识，"
                  "免得听的时候因为不认识这些词整段跟丢。挑词只有一条判据：不认识（或听不出）"
                  "就会影响理解这一集内容的词，并且只挑这一课正题的词——节目片头片尾的预告、"
                  "订阅推广那类语句（若有）不算。单词、词组都行——可以是难单词，也可以是"
                  " the American dream、the final nail in the coffin 这样的词组或习语，"
                  "不刻意凑词组、也不刻意避开；他多半已认识的主题词（fast food、burger）不挑；"
                  "人名、品牌名、网址、纯数字不挑。"
                  "每个词再配一句例句帮他预热：围绕这个词说一件日常小事，不用这一集里的情节；"
                  "例句的用词要比这一集容易一档（这一集像 FCE/B2，例句就用 PET/B1 及以下的常用词；"
                  "这一集本身浅，例句就用最简单的词），一句最多 20 个词；关键词在句里原样出现。"
                  "释义和例句的中文都要口语、说人话；音标用英式，词组可不写音标。"
                  '只输出 JSON：{"words":[{"term":"...","ipa":"...","zh":"...","sentence":"...","sentenceZh":"..."}]}',
            f"这一集的完整内容：\n{text}\n\n"
            f"备课时标出的生词（仅作参考，可超出）：{json.dumps(hard_words, ensure_ascii=False)}",
        )
        words = []
        for w in data.get("words") or []:
            term = (w.get("term") or "").strip()
            sentence = (w.get("sentence") or "").strip()
            if not term or not sentence or len(sentence.split()) > 20:
                continue
            # 模型偶尔会自造词组：只收第一个词在正文里真出现过的
            if not re.search(r"\b" + re.escape(term.split()[0].lower()) + r"\b", text.lower()):
                continue
            words.append({"term": term, "ipa": (w.get("ipa") or "").strip(), "zh": (w.get("zh") or "").strip(),
                          "sentence": sentence, "sentenceZh": (w.get("sentenceZh") or "").strip()})
        if 5 <= len(words) <= 8:
            print(f"  预热：挑出 {len(words)} 个关键词并造好例句")
            return words
        if attempt == 0 and words:
            print(f"  预热：这遍挑出 {len(words)} 个（要 5 到 8 个），再试一遍")
    print(f"  预热：挑出的不到 5 个（{len(words)} 个），就用这些——播放器对空预热不挡路（SPEC-010 R7）")
    return words


def warmup_audio(lesson: str, lesson_dir: Path, words: list[dict]) -> None:
    """给每个词条和例句配好读音文件（SPEC-010 R3）：单个词的读音发音词典里就有（tts.build 已拷进课程文件夹），
    词组和词典里没有的词、还有全部例句，用百炼 Emily 现读，都存在课程文件夹里——孩子点「听」只放文件，不用等。"""
    for w in words:
        single = normalize(w["term"])
        in_dict = (lesson_dir / "tts" / tts.FIRST / tts.file_name(single)).exists()
        if in_dict:
            w["termAudio"] = f"tts/{tts.FIRST}/{tts.file_name(single)}"   # 发音词典里拷来的谷歌英音
        else:
            w["termAudio"] = explain.speak(lesson, w["term"].lower(), w["term"], root=lesson_dir.parent)
        # 同一个关键词重新造的例句可能完全不同。保留随旧课带来的原路径，新句按原文另存。
        if not w.get("sentenceAudio") or not (lesson_dir / w["sentenceAudio"]).is_file():
            key = "warmup " + hashlib.sha256(w["sentence"].encode()).hexdigest()[:24]
            w["sentenceAudio"] = explain.speak(lesson, key, w["sentence"], root=lesson_dir.parent)
    print(f"  预热读音：{len(words)} 个词的例句音频都备好了")


def teaching_keys(sentences: list[dict]) -> list[tuple]:
    """SPEC-005 R7。相同英文在两处出现，可能有不同词义。只调播放起止不影响教学内容。"""
    def line(s):
        return s["speaker"], s["text"]

    return [(line(s), tuple((w["text"], w["start"], w["end"]) for w in s["words"]),
             line(sentences[n - 1]) if n else None,
             line(sentences[n + 1]) if n + 1 < len(sentences) else None)
            for n, s in enumerate(sentences)]


def load_previous(lesson_dir: Path, sentences: list[dict], recording: str) -> tuple:
    path = lesson_dir / "lesson.json"
    if not path.exists():
        return {}, {}, [], {}, []
    old = json.loads(path.read_text(encoding="utf-8"))
    if old.get("recording", recording) != recording:
        return {}, {}, [], {}, []
    previous = teaching_keys(old["sentences"])
    current = teaching_keys(sentences)
    # 以原声词位和语境找回对应句，之后一律用本版 id，避免相同英文相互覆盖。
    by_key = {}
    for key, row in zip(previous, old["sentences"]):
        by_key[key] = None if key in by_key else row
    matched = {s["id"]: by_key[k] for s, k in zip(sentences, current) if by_key.get(k)}
    zh = {i: s["zh"] for i, s in matched.items() if s.get("zh")}
    notes = {i: s["notes"] for i, s in matched.items() if s.get("notes")}
    if current != previous:
        return zh, {}, [], notes, []
    glossary = {w: {"hard": bool(g.get("hard"))} for w, g in old.get("glossary", {}).items()}
    sections = [{"first": x["first"], "title": x["title"]} for x in old.get("sections", [])]
    return zh, glossary, sections, notes, (old.get("warmup") or {}).get("words") or []


def build(lesson: str, fresh: bool = False, resplit: bool = False, renote: bool = False,
          rewarmup: bool = False) -> None:
    lesson_dir = ROOT / "lessons" / lesson
    timeline_path = lesson_dir / "timeline.json"
    original = timeline_path.read_bytes()
    timeline = json.loads(original)
    sentences = timeline["sentences"]
    if not timeline.get("engine"):
        raise ValueError("切割尚未完成，请先用 run.py 生成完整时间轴")
    wav = lesson_dir / "audio_16k.wav"
    if not wav.exists():  # 参考声不进仓库，换机后按原始录音补出
        to_mono_16k_wav(next((ROOT / "materials" / lesson).glob("*.mp3")), wav)
    check_recording(sentences, wav)
    identify(timeline, lesson_dir)
    context = " ".join(s["text"] for s in sentences)

    forms = sorted({normalize(w["text"]) for s in sentences for w in s["words"]} - {""})
    known_zh, glossary, old_sections, known_notes, old_warmup = (
        ({}, {}, [], {}, []) if fresh else load_previous(lesson_dir, sentences, timeline["recording"]))
    if renote:
        known_notes = {}
    if rewarmup:
        old_warmup = []
    for s in sentences:
        for w in s["words"]:
            w["key"] = normalize(w["text"])
    todo_sentences = [s for s in sentences if s["id"] not in known_zh]
    todo_words = [w for w in forms if w not in glossary]
    print(f"{len(sentences)} 句，{len(forms)} 个不同的词；"
          f"要新生成的：{len(todo_sentences)} 句、{len(todo_words)} 个词")

    new_zh = translate(todo_sentences, context) if todo_sentences else {}
    if todo_words:
        glossary.update(mark_hard(todo_words, sentences, context))
    zh_map = {s["id"]: known_zh.get(s["id"]) or new_zh.get(s["id"], "") for s in sentences}
    if not all(zh_map.values()):
        raise ValueError("有句子缺少翻译，请重试教学步骤")
    notes = explain.prepare(sentences, known_notes)

    body = [s for s in sentences if s["speaker"] != OUTSIDE]
    cuts = None if resplit else old_sections
    print("分段：沿用上一版" if cuts else "分段：让模型按话题切")
    sections = with_last(cuts or split_sections(body), body)

    # 预热关键词（SPEC-010）：原话与词位未变时复用，--rewarmup 重挑。
    # 音频在沿用时也补一遍：speak 见文件在就不重读，成本为零，还兜住上一版没音频的旧课
    if old_warmup:
        print("预热：沿用上一版")
        warm_words = old_warmup
    else:
        warm_words = warmup(body, sorted(w for w, g in glossary.items() if g.get("hard")))
    warmup_audio(lesson, lesson_dir, warm_words)

    for s in sentences:
        s["zh"] = zh_map.get(s["id"], "")
        s["notes"] = notes[s["id"]]

    meta_path = ROOT / "materials" / lesson / "meta.json"   # 对外版上传时带的标题和来源（SPEC-009）
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    lesson_data = {
        "lesson": lesson,
        "title": meta.get("title") or lesson,
        "source": meta.get("source") or "BBC Learning English",
        "audio": "audio.m4a",
        "engine": timeline["engine"],
        "recording": timeline["recording"],
        "timelineVersion": timeline["timelineVersion"],
        "bodyStart": body[0]["start"] if body else 0,
        "sections": sections,
        "sentences": sentences,
        "glossary": glossary,
        # 预热关键词和例句（SPEC-010），第一次开一课先进预热
        "warmup": {"words": warm_words},
        # 单词朗读：备课时存好的文件，孩子那边不连任何外部服务（决策 D27）
        "tts": {"voice": tts.LABEL, "files": tts.build(lesson_dir, sorted(glossary))},
    }
    with tempfile.TemporaryDirectory(dir=lesson_dir) as tmp:
        stage = Path(tmp)
        raw = {"zh": zh_map, "glossary": glossary, "sections": sections, "warmup": warm_words}
        for name, content in (("teach_raw.json", raw), ("lesson.json", lesson_data)):
            (stage / name).write_text(json.dumps(content, ensure_ascii=False, indent=2), encoding="utf-8")
        if timeline_path.read_bytes() != original:
            raise ValueError("生成课程期间时间轴已变化，请重试教学步骤")
        identify(lesson_data, lesson_dir)
        replace_outputs(lesson_dir, stage, ["teach_raw.json", "lesson.json"])
    hard = sum(1 for g in glossary.values() if g["hard"])
    print(f"写出 lesson.json：{len(sentences)} 句带中文，{len(glossary)} 个词条，其中标为生词的 {hard} 个，"
          f"正文分 {len(sections)} 段")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    build(args[0] if args else "260821", fresh="--fresh" in sys.argv, resplit="--resplit" in sys.argv,
          renote="--renote" in sys.argv, rewarmup="--rewarmup" in sys.argv)
