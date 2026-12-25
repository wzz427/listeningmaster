"""把识别结果和讲稿对起来：句子以识别结果为准，说话人和拼写来自讲稿。

决策 D1：屏幕上显示录音里实际说的话，讲稿只用来校正拼写、分句和说话人。
决策 D4：说话人用讲稿标注，不用识别模型的说话人分离（实测 103 句里有 96 句被判成同一人）。

做法：两边都切成词、做同样的归一化，用 difflib 求最长匹配。
匹配上的词继承讲稿话轮的说话人，并采用讲稿的拼写和大小写；
中间没匹配上的词跟前一个词走；开头结尾没匹配上的整段是片头片尾，不算正文。
一句话里跨了两个说话人就按词的时间切开。
"""

import json
import re
import sys
from bisect import bisect_right
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from transcript import Turn, read_turns  # noqa: E402
from quality import QualityError, check_match, has_words, recognized_sentences  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent.parent
OUTSIDE = "片头片尾"      # 讲稿里没有的部分
NOISE_RUN = 2             # 连续不超过这么多个词的「说话人倒退」当噪声
MEGA = 20                 # 归一化后超过这么长字符的「词」只可能是识别粘词拼出来的巨词


@dataclass
class Word:
    text: str                      # 带前导空格的原样文本，拼起来就是整句
    start: float                   # 秒
    end: float
    turn: int | None = None        # 对应讲稿第几个话轮
    script_word: str | None = None # 讲稿里对应的那个词
    script_idx: int | None = None  # 那个词在讲稿词序列里的位置（拆粘词时当游标）


@dataclass
class Sentence:
    start: float
    end: float
    speaker: str
    words: list[Word] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "".join(w.text for w in self.words).strip()


def normalize(token: str) -> str:
    """只留字母数字和撇号，用来判断两个词算不算同一个词。"""
    return re.sub(r"[^a-z0-9']", "", token.lower().replace("\u2019", "'"))


def _regroup_by_script(toks: list[dict], script: list[tuple[int, str]], b: str, starts: list[int]) -> list[Word] | None:
    """识别偶尔整段不给词间空格（2026-10-28，250123 快餐那集：词片全不带前导空格、
    时间间隙也是零），按前导空格拼词只能拼成一个几十字符的巨词，整句对不上讲稿。
    这里拿讲稿做字符级对齐，把词片按讲稿的词界重新分组。一个词片跨词时按字符分配时间。
    字符对不上八成的（讲稿里没有的片头片尾、预告）返回 None，不硬切。"""
    a_parts = [normalize(tok["text"]) for tok in toks]
    a = "".join(a_parts)
    blocks = SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks()
    if sum(m.size for m in blocks) < len(a) * 0.8:
        return None
    owner = [-1] * len(a)
    for m in blocks:
        for k in range(m.size):
            owner[m.a + k] = bisect_right(starts, m.b + k) - 1
    # 一个词片可能横跨多个完整词。按字符归属分摊这一个词片的时间，
    # 不能把 isex 整个丢给 exactly，否则中间的 is 会消失。
    groups: list[tuple[int, list[dict]]] = []
    pos = 0
    for tok, part in zip(toks, a_parts):
        start = 0
        # 开头只部分匹配时不要把一个词扩成几个讲稿词（Six 不能变成 this is）。
        if -1 in owner[pos:pos + len(part)]:
            no = owner[pos + len(part) - 1]
            owner[pos:pos + len(part)] = [no] * len(part)
        for j in range(1, len(part) + 1):
            no = owner[pos + j - 1]
            if j < len(part) and (no < 0 or owner[pos + j] in (no, -1)):
                continue
            piece = tok
            if start or j < len(part):
                dt = (tok["end_time"] - tok["begin_time"]) / len(part)
                piece = dict(tok, text=part[start:j], begin_time=tok["begin_time"] + start * dt,
                             end_time=tok["begin_time"] + j * dt)
            if groups and (no == groups[-1][0] or no < 0):
                groups[-1][1].append(piece)
            else:
                groups.append((no, [piece]))
            start = j
        pos += len(part)
        if not part and groups:
            groups[-1][1].append(tok)
    out: list[Word] = []
    for no, members in groups:
        spelling = script[no][1] if no >= 0 else "".join(m["text"] + m.get("punctuation", "") for m in members)
        out.append(Word((" " if out else "") + spelling,
                        members[0]["begin_time"] / 1000, members[-1]["end_time"] / 1000))
    return out if len(out) > 1 else None


def merge_tokens(asr: dict, turns: list[Turn]) -> tuple[list[list[Word]], int]:
    """把识别结果里的子词碎片拼成整词。以空格开头的碎片表示新词的开始。

    例：'Georg' + 'ie' → 'Georgie'；'I' + "'" + 'm' → "I'm"。
    拼出巨词（≥MEGA 字符）说明识别这段没给空格，改按讲稿重切（见 _regroup_by_script）。
    返回（每句的词列表，重切了几句）。"""
    script = [(i, w) for i, t in enumerate(turns) for w in t.text.split()]
    starts: list[int] = []
    parts: list[str] = []
    pos = 0
    digits = "zero one two three four five six seven eight nine".split()
    for _, w in script:
        starts.append(pos)
        part = normalize(w)
        # 连写的 Thisissix... 对照讲稿 this is 6... 时，数字也要占够读出的字符。
        if len(part) == 1 and part.isdigit():
            part = digits[int(part)]
        parts.append(part)
        pos += len(part)
    b = "".join(parts)
    out: list[list[Word]] = []
    respaced = 0
    for sent in recognized_sentences(asr):
        words: list[Word] = []
        toks = sent.get("words") or []
        for tok in toks:
            piece = tok["text"] + tok.get("punctuation", "")
            if words and not tok["text"].startswith(" "):
                words[-1].text += piece
                words[-1].end = tok["end_time"] / 1000
            else:
                words.append(Word(piece, tok["begin_time"] / 1000, tok["end_time"] / 1000))
        if words and any(len(normalize(w.text)) >= MEGA for w in words) and toks:
            regrouped = _regroup_by_script(toks, script, b, starts)
            if regrouped and len(regrouped) > len(words):
                words = regrouped
                respaced += 1
        if words:
            out.append(words)
    return out, respaced


def match_script(words: list[Word], turns: list[Turn]) -> tuple[int, int]:
    """逐词匹配讲稿，返回（对上的词数，讲稿词数）。"""
    script = [(i, w) for i, t in enumerate(turns) for w in t.text.split()]
    a = [normalize(w.text) for w in words]
    b = [normalize(w) for _, w in script]
    matched = 0
    for block in SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks():
        for k in range(block.size):
            words[block.a + k].turn = script[block.b + k][0]
            words[block.a + k].script_word = script[block.b + k][1]
            words[block.a + k].script_idx = block.b + k
            matched += 1
    return matched, len(b)


def split_glued_pairs(sentences_tokens: list[list[Word]], turns: list[Turn]) -> tuple[int, int]:
    """识别偶尔把相邻两三个词粘成一个（2026-09 第一集见过 It means → Itmeans；
    2026-10-28 第二次出现：250123 里 cando、dreamswhich、shopburger——欠账表说过出现第二次就修）。
    没对上讲稿的词，若讲稿游标后面紧挨的两到四个词连起来正好等于它，就按讲稿拆开：
    拼写用讲稿的，时间按字符数分（后面 refine_bounds、ear_bounds 还会按声音修边界）。
    例外（2026-11-03，260821 第 48 句 o'clock）：讲稿自己把缩略词断成了两行（「o'」一行「clock.」一行），
    连起来等于识别的一个整词——这时不拆，拼写把断行拼回去当一个词；拆开会让屏幕上出现「o' clock.」、
    点词还会点出「o'」这种半截词。判定：断点贴着撇号（前段以撇号收尾，或后段以撇号开头）。
    返回（拆了几个词，多对上了几个词；拼回去的按一处计、按词数计入对上）。"""
    script = [(i, w) for i, t in enumerate(turns) for w in t.text.split()]
    whole_words = {normalize(w) for _, w in script}
    nxt = 0   # 讲稿游标：只会往前走
    fixed = gained = 0
    for words in sentences_tokens:
        i = 0
        while i < len(words):
            w = words[i]
            if w.script_idx is not None:
                nxt = max(nxt, w.script_idx + 1)
                i += 1
                continue
            nw = normalize(w.text)
            span = 0
            if len(nw) >= 4:
                for k in (2, 3, 4):
                    if nxt + k <= len(script):
                        joined = "".join(normalize(script[j][1]) for j in range(nxt, nxt + k))
                        if joined and joined == nw:
                            span = k
                            break
            if not span:
                i += 1
                continue
            spellings = [sp for _, sp in script[nxt:nxt + span]]
            if nw in whole_words or any(sp.endswith(("'", "\u2019")) for sp in spellings[:-1]) \
                    or any(sp.startswith(("'", "\u2019")) for sp in spellings[1:]):
                # 讲稿断行断在了缩略词中间：拼回去当一个词，不拆
                glued = "".join(spellings)
                w.text = (" " if w.text.startswith(" ") else "") + glued
                w.turn, w.script_word, w.script_idx = script[nxt][0], glued, nxt + span - 1
                fixed += 1
                gained += span
                nxt += span
                i += 1
                continue
            total = len(nw)
            t0, t1 = w.start, w.end
            lead = " " if w.text.startswith(" ") else ""   # 第一个词沿用原来的前导空格
            new_words: list[Word] = []
            used = 0
            for j in range(span):
                turn, spelling = script[nxt + j]
                n = len(normalize(spelling))
                s = t0 + (t1 - t0) * used / total
                used += n
                e = t1 if j == span - 1 else t0 + (t1 - t0) * used / total
                piece = Word((lead if j == 0 else " ") + spelling, s, e, turn, spelling, nxt + j)
                new_words.append(piece)
            words[i:i + 1] = new_words
            gained += span
            fixed += 1
            nxt += span
            i += span
    return fixed, gained


def merge_split_pairs(sentences_tokens: list[list[Word]], turns: list[Turn]) -> int:
    """识别偶尔把缩略词的撇号整个丢掉，拆成两个带空格的词
    （2026-11-22，250821：we'll → 'we' 'll'、isn't → 'isn' 't'、I'm → 'I' 'm'）。
    两个都没对上讲稿时，拼起来（去撇号比）正好是讲稿游标处的下一个词，就并回一个词：
    拼写用讲稿的，时间取首尾。和 split_glued_pairs 互为镜像（那边是多词粘成一个，这边是一词断成两个）。"""
    script = [(i, w) for i, t in enumerate(turns) for w in t.text.split()]
    nxt = 0   # 讲稿游标：只会往前走
    fixed = 0
    for words in sentences_tokens:
        i = 0
        while i < len(words):
            w = words[i]
            if w.script_idx is not None:
                nxt = max(nxt, w.script_idx + 1)
                i += 1
                continue
            if (i + 1 < len(words) and words[i + 1].script_idx is None
                    and nxt < len(script)):
                joined = normalize(w.text) + normalize(words[i + 1].text)
                expected = normalize(script[nxt][1]).replace("'", "")
                if joined and (joined == expected or (joined == "init" and expected == "innit")):
                    spell = script[nxt][1]
                    w.text = (" " if w.text.startswith(" ") else "") + spell
                    w.end = words[i + 1].end
                    w.turn, w.script_word, w.script_idx = script[nxt][0], spell, nxt
                    del words[i + 1]
                    fixed += 1
                    nxt += 1
                    continue
            i += 1
    return fixed


def smooth_turns(words: list[Word]) -> int:
    """话轮号应该随时间只增不减。个别词匹配到了更早的话轮，按噪声处理。

    例：Neil 那句开头的 so 被匹配到 Georgie 更早说过的 so，会平白切出一个半秒的碎句。
    """
    runs: list[tuple[int, list[int]]] = []
    for i, w in enumerate(words):
        if w.turn is None:
            continue
        if runs and runs[-1][0] == w.turn:
            runs[-1][1].append(i)
        else:
            runs.append((w.turn, [i]))
    fixed, current = 0, -1
    for turn, members in runs:
        if turn < current and len(members) <= NOISE_RUN:
            for i in members:
                words[i].turn = current
                fixed += 1
        else:
            current = max(current, turn)
    return fixed


# 只有讲稿也能提供对应位置时，才让未匹配的句首口头语跟随后一个人。
_LEAD_FILLERS = {"ok", "okay", "yeah", "yes", "well", "so", "oh", "um", "uh", "right", "now"}
_EQUIVALENT = {"okay": "ok", "erm": "um", "ooh": "oh"}


def _spoken(text: str) -> str:
    word = normalize(text).strip("'")
    return _EQUIVALENT.get(word, word)


def _attach_leading_unmatched(sentences_tokens: list[list[Word]], turns: list[Turn]) -> None:
    """先看相邻词在讲稿里能不能连成一轮，证据不足时再用停顿和逗号线索。"""
    script = [(i, w) for i, t in enumerate(turns) for w in t.text.split()]
    prev_last: Word | None = None
    for n, s in enumerate(sentences_tokens):
        if not s:
            continue
        # 连续原话优先于孤立的同词匹配。例如 So, Georgie 的 So 可能误配在更早的一轮。
        if len(s) >= 3 and s[1].script_idx and s[2].script_idx == s[1].script_idx + 1:
            idx = s[1].script_idx - 1
            turn, token = script[idx]
            if (turn == s[1].turn == s[2].turn and s[0].turn != turn
                    and _spoken(token) == _spoken(s[0].text)):
                s[0].turn = turn
        # 一句独立应答没有对上，只在下一轮起始处确有这个应答时改归属。
        if len(s) == 1 and s[0].turn is None and n + 1 < len(sentences_tokens):
            following = sentences_tokens[n + 1][0]
            if following.script_idx:
                idx = following.script_idx - 1
                turn, token = script[idx]
                if (turn == following.turn and (idx == 0 or script[idx-1][0] != turn)
                        and _spoken(token) == _spoken(s[0].text)):
                    s[0].turn = turn
        first_idx = next((i for i, w in enumerate(s) if w.turn is not None), None)
        if first_idx in (1, 2) and prev_last and prev_last.turn is not None:
            head = s[first_idx]
            idx = head.script_idx
            if (idx and script[idx-1][0] == head.turn and (idx == 1 or script[idx-2][0] != head.turn)
                    and head.turn > prev_last.turn and len(s) > first_idx + 1
                    and s[first_idx + 1].turn == head.turn):
                expected = script[idx-1][1]
                prefix = "".join(w.text for w in s[:first_idx])
                # 讲稿首词与识别可能拼法不同，也可能识别为两个词（Innit / in it）。
                name = (first_idx == 1 and prefix.lstrip()[:1].isupper() and expected[:1].isupper()
                        and _spoken(prefix) not in _LEAD_FILLERS and _spoken(expected) not in _LEAD_FILLERS
                        and len(_spoken(prefix)) >= 3 and _spoken(prefix)[:2] == _spoken(expected)[:2]
                        and head.text.lstrip()[:1].islower())
                if ((_spoken(prefix) == _spoken(expected) or name)
                        and not re.search(r"[.!?]", prefix)):
                    for w in s[:first_idx]:
                        w.turn = head.turn
        if (
            prev_last is not None
            and prev_last.turn is not None
            and first_idx is not None
            and first_idx > 0
            and turns[s[first_idx].turn].speaker != turns[prev_last.turn].speaker
            and (s[0].start - prev_last.end) >= 0.4
            and s[first_idx - 1].text.rstrip().endswith(",")
            and s[first_idx].text.lstrip()[:1].islower()
            and not all(normalize(w.text) in _LEAD_FILLERS for w in s[:first_idx])
        ):
            for w in s[:first_idx]:
                w.turn = s[first_idx].turn
        # 两人接连告别，讲稿只写最后一人的单词回答。优先匹配独立整句，
        # 避免把上一人的 Goodbye for now. 切成 Goodbye 和 for now.
        if (len(s) > 1 and s[0].turn == len(turns) - 1 and n > 0
                and all(w.turn is None for w in s[1:])
                and n + 1 < len(sentences_tokens) and len(sentences_tokens[n + 1]) == 1
                and normalize(s[0].text) == normalize(turns[-1].text) == normalize(sentences_tokens[n + 1][0].text)):
            reply = sentences_tokens[n + 1][0]
            reply.turn, reply.script_idx, reply.script_word = s[0].turn, s[0].script_idx, s[0].script_word
            s[0].turn = s[0].script_idx = s[0].script_word = None
        prev_last = s[-1]


def fill_gaps(words: list[Word]) -> None:
    """中间没匹配上的词跟前一个词走；开头结尾整段没匹配上的留空，那是片头片尾。"""
    later = [False] * len(words)
    seen = False
    for i in range(len(words) - 1, -1, -1):
        later[i] = seen
        seen = seen or words[i].turn is not None
    last = None
    for i, w in enumerate(words):
        if w.turn is not None:
            last = w.turn
        elif last is not None and later[i]:
            w.turn = last


def correct_spelling(word: Word) -> str:
    """匹配上的词采用讲稿的拼写和大小写，保留识别结果里的前导空格和标点。"""
    if not word.script_word:
        return word.text
    lead = " " if word.text.startswith(" ") else ""
    tail = re.search(r"[^\w']*$", word.text).group()
    core = word.script_word.strip(".,!?;:\u2014- ")
    if tail and (core.endswith(tail) or core.rstrip('"”').endswith(tail)):
        tail = ""
    return lead + core + tail


def split_by_speaker(sentences: list[list[Word]], turns: list[Turn]) -> list[Sentence]:
    """按说话人切句：一句话里换了人就从换人的那个词切开。"""
    def name(word: Word) -> str:
        return turns[word.turn].speaker if word.turn is not None else OUTSIDE

    out: list[Sentence] = []
    names = {normalize(t.speaker.split()[0]) for t in turns}
    for words in sentences:
        current: list[Word] = []
        for w in words:
            # 讲稿单列的短答后面是点名开场时，主句仍从人名开始。
            address = (len(current) == 1 and _spoken(current[0].text) == "ok"
                       and normalize(w.text) in names and w.text.rstrip().endswith(",")
                       and w.turn is not None and turns[w.turn].text.lower().startswith("ok. "))
            if address:
                current[0].text = current[0].text.rstrip().rstrip(",") + "."
            if current and (name(w) != name(current[0]) or address):
                out.append(Sentence(current[0].start, current[-1].end, name(current[0]), current))
                current = []
            current.append(w)
        if current:
            out.append(Sentence(current[0].start, current[-1].end, name(current[0]), current))
    return out


def _cut_inside_number(prev: Sentence, s: Sentence, script: list[tuple[int, str]]) -> bool:
    """识别把口说的数字写成阿拉伯数字，还会把一个数从中间断成两句
    （2026-11-22，250130 音乐家那集：eighteen → 上句末『1.』下句头『8』）。
    判据：同说话人，上句以数字收尾、下句以数字开头，两个半截都没对上讲稿，
    且拼起来的数正好是讲稿游标处的下一个词——只有数被从中间切开才会同时满足。"""
    if prev.speaker != s.speaker:
        return False
    pw, nw = prev.words[-1], s.words[0]
    if pw.script_word is not None or nw.script_word is not None:
        return False
    if not (re.search(r"\d[.!?]?$", prev.text) and s.text[:1].isdigit()):
        return False
    joined = normalize(pw.text) + normalize(nw.text)
    idx = None
    for w in reversed(prev.words[:-1]):
        if w.script_idx is not None:
            idx = w.script_idx + 1
            break
    if idx is None:
        for w in s.words[1:]:
            if w.script_idx is not None and w.script_idx > 0:
                idx = w.script_idx - 1
                break
    return idx is not None and idx < len(script) and normalize(script[idx][1]) == joined


def _continues(prev: Sentence, s: Sentence, script: list[tuple[int, str]] | None) -> bool:
    last, first = prev.words[-1], s.words[0]
    punctuation = (last.script_word or "").rstrip()
    adjacent = (last.script_idx is not None and first.script_idx == last.script_idx + 1)
    if adjacent and s.start - prev.end <= 0.6:
        if punctuation.endswith(":") or (len(prev.words) == 1 and punctuation.endswith(",")):
            return True
        if normalize(last.text) in {"but", "and", "because", "or"} and not punctuation.endswith((".", "!", "?")):
            return True
        if punctuation.endswith((".", "!", "?")):
            return False
    if prev.text.endswith(","):
        return True
    if not s.text[:1].islower():
        return False
    if adjacent and not punctuation.endswith((".", "!", "?", ",")) and not prev.text.endswith(("?", "!")):
        return True
    if prev.text.endswith(("?", "!")):
        return False
    if script and first.script_idx and last.script_idx is not None and first.script_idx == last.script_idx + 2:
        if script[first.script_idx - 1][1] in ("–", "—", "-") and normalize(first.text) in {"she", "he", "it", "they", "we"}:
            return False
    return s.start - prev.end < 0.75


def merge_fragments(sentences: list[Sentence], script: list[tuple[int, str]] | None = None) -> int:
    """识别有时在逗号处把一句切成两半（例如单独一个 So,）。同一个说话人的碎片并回下一句。

    判据：同说话人，并且上一句以逗号结尾，或者下一句以小写字母开头，
    或者一个数被识别从中间断成两句（_cut_inside_number）。
    重听的单位应该是一个完整意思，半句话没法练。
    """
    merged: list[Sentence] = []
    count = 0
    for s in sentences:
        prev = merged[-1] if merged else None
        cut_no = prev is not None and script is not None and _cut_inside_number(prev, s, script)
        joins = (
            prev is not None
            and prev.speaker == s.speaker
            and (cut_no or _continues(prev, s, script))
        )
        if joins:
            # 识别在半句处点了句号（例如 in the morning. and one usually...），并句时去掉
            if not cut_no and prev.words[-1].text.rstrip().endswith("."):
                tail = (prev.words[-1].script_word or "")[-1:]
                prev.words[-1].text = prev.words[-1].text.rstrip().rstrip(".") + (tail if tail in (",", ":") else "")
            if cut_no:
                # 数的两半并成一个词（点词不该点出半截的『1』）；
                # 上句末的句号挪到词尾（…had 1. | 8 → …had 18.）
                tail = re.search(r"[.!?]+$", prev.words[-1].text.rstrip())
                prev.words[-1].text = (re.sub(r"[.!?]+$", "", prev.words[-1].text.rstrip())
                                       + s.words[0].text.lstrip() + (tail.group() if tail else ""))
                prev.words[-1].end = s.words[0].end
                s.words = s.words[1:]
                if not s.words:   # 那半截数自己占了一句
                    count += 1
                    continue
            if not s.words[0].text.startswith(" "):
                s.words[0].text = " " + s.words[0].text
            prev.words.extend(s.words)
            prev.end = s.end
            count += 1
        else:
            merged.append(s)
    sentences[:] = merged
    return count


def load_script(lesson: str, root: Path) -> list[Turn]:
    material_dir = root / "materials" / lesson
    script = next(material_dir.glob("*transcript.pdf"), None) or next(material_dir.glob("transcript.txt"), None)
    if script is None:
        raise QualityError(31, "没有讲稿时请用 run.py 走无讲稿流程")
    try:
        turns = read_turns(script)
    except Exception as exc:
        raise QualityError(31, "讲稿无法读取，请检查 PDF 或文本编码") from exc
    if not any(has_words(t.text) for t in turns):
        raise QualityError(31, "没读出带说话人的原话，请检查讲稿格式")
    return turns


def build(lesson: str, root: Path = ROOT, turns: list[Turn] | None = None) -> dict:
    lesson_dir = root / "lessons" / lesson
    asr = json.loads((lesson_dir / "asr_raw.json").read_text(encoding="utf-8"))
    material_dir = root / "materials" / lesson
    if turns is None:
        turns = load_script(lesson, root)

    sentences_tokens, respaced = merge_tokens(asr, turns)
    all_words = [w for s in sentences_tokens for w in s]
    if not any(has_words(w.text) for w in all_words):
        raise QualityError(33, "未识别到英文正文")
    matched, script_total = match_script(all_words, turns)
    pair_fixed, pair_gained = split_glued_pairs(sentences_tokens, turns)
    split_fixed = merge_split_pairs(sentences_tokens, turns)
    matched += pair_gained + split_fixed
    check_match(matched, script_total)
    all_words = [w for s in sentences_tokens for w in s]   # 拆粘词改了句内的词列表，重新摊平
    smoothed = smooth_turns(all_words)
    _attach_leading_unmatched(sentences_tokens, turns)
    fill_gaps(all_words)
    for w in all_words:
        w.text = correct_spelling(w)
    sentences = split_by_speaker(sentences_tokens, turns)
    joined = merge_fragments(sentences, [(i, w) for i, t in enumerate(turns) for w in t.text.split()])
    # 识别偶尔吐出一个只有标点的「句」（2026-11-22，250130：一个全角句号自己占一句、0.14 秒）——
    # 没有字母数字的句子不可能是练听力的单位，扔掉
    dropped = [s for s in sentences if not normalize(s.text)]
    sentences = [s for s in sentences if normalize(s.text)]

    timeline = {
        "lesson": lesson,
        "audio": next(material_dir.glob("*.mp3")).name,
        "sentences": [
            {
                "id": i,
                "speaker": s.speaker,
                "start": round(s.start, 2),
                "end": round(s.end, 2),
                "text": s.text,
                "words": [
                    {"text": w.text.strip(), "start": round(w.start, 2), "end": round(w.end, 2)}
                    for w in s.words
                ],
            }
            for i, s in enumerate(sentences)
        ],
    }
    (lesson_dir / "timeline.json").write_text(
        json.dumps(timeline, ensure_ascii=False, indent=2), encoding="utf-8")

    body = [s for s in sentences if s.speaker != OUTSIDE]
    report = [
        f"# 对齐报告 · {lesson}",
        "",
        f"- 识别出的词：{len(all_words)}　讲稿的词：{script_total}　"
        f"两边对上的词：{matched}（占讲稿 {matched / script_total:.0%}）",
        f"- 识别出但讲稿里没有的词：{len(all_words) - matched} 个（片头片尾、口头语、识别错的）",
        f"- 讲稿里有但没对上的词：{script_total - matched} 个（讲稿不是逐字稿）",
        f"- 识别粘词按讲稿重切：{respaced} 句（识别没给词间空格的巨词）" if respaced else "",
        f"- 粘成一块的相邻词拆开：{pair_fixed} 处，多对上 {pair_gained} 个词" if pair_fixed else "",
        f"- 断成两半的词并回：{split_fixed} 处（识别丢了缩略词的撇号）" if split_fixed else "",
        f"- 说话人倒退按噪声修正的词：{smoothed} 个，并回上一句的碎片：{joined} 处",
        f"- 只有标点的空句扔掉：{len(dropped)} 句" if dropped else "",
        f"- 识别给出 {len(sentences_tokens)} 句，按说话人切开后 {len(sentences)} 句，"
        f"其中正文 {len(body)} 句、片头片尾 {len(sentences) - len(body)} 句",
        "",
        "## 时间轴（秒）",
        "",
        "| # | 起 | 止 | 说话人 | 内容 |",
        "|---|---|---|---|---|",
    ]
    for s in timeline["sentences"]:
        report.append(f"| {s['id']} | {s['start']:.2f} | {s['end']:.2f} | {s['speaker']} | {s['text']} |")
    (lesson_dir / "align_report.md").write_text("\n".join(report) + "\n", encoding="utf-8")

    print(f"句子：{len(sentences_tokens)} → {len(sentences)}（正文 {len(body)} 句）")
    print(f"对上的词：{matched}/{script_total}（{matched / script_total:.0%}），修正噪声 {smoothed} 个"
          + (f"，粘词重切 {respaced} 句" if respaced else ""))
    print(f"已写出 {(lesson_dir / 'timeline.json').relative_to(root)} 和 align_report.md")
    return {"asr_words": len(all_words), "script_words": script_total, "matched": matched,
            "match_rate": matched / script_total, "respaced": respaced, "pair_fixed": pair_fixed,
            "pair_gained": pair_gained, "smoothed": smoothed, "joined": joined,
            "sentences": len(sentences), "body": len(body)}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    build(sys.argv[1] if len(sys.argv) > 1 else "260821")
