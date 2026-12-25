"""从 BBC 讲稿里读出「谁说了什么」。

讲稿自己声明不是逐字稿，所以它只用来校正拼写、分句和说话人（决策 D1、D4，见 docs/decisions.md）。
两种来路（SPEC-009）：BBC 的讲稿 PDF；家长上传时粘贴的纯文本（transcript.txt，每句「说话人: 内容」或
「说话人」单独一行都认）。两边走同一套解析，PDF 只是先抽成文本行。
"""

import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader

# 页眉页脚和版权行，按前缀丢弃
BOILERPLATE = (
    "BBC LEARNING ENGLISH", "Real Easy English", "bbclearningenglish.com",
    "This is a transcript", "©British Broadcasting", "© British Broadcasting",
)


@dataclass
class Turn:
    speaker: str
    text: str


def _clean_lines(path: Path) -> tuple[list[str], set[str]]:
    explicit: set[str] = set()
    if path.suffix.lower() == ".txt":  # 纯文本讲稿：行当 PDF 抽出来的行用
        raw_lines: list[str] = []
        for raw in path.read_text(encoding="utf-8-sig").splitlines():
            m = re.fullmatch(
                r"([A-Z][a-zA-Z0-9.'-]*(?: (?:[A-Z][a-zA-Z0-9.'-]*|\d+)){0,3}):\s*(.+)",
                raw.strip(),
            )
            if m:  # 「Georgie: 内容」「Dr Peter Olusoga: 内容」拆成说话人行＋内容行，冒号前直接认作说话人
                explicit.add(m.group(1))
                raw_lines += [m.group(1), m.group(2)]
            else:
                raw_lines.append(raw)
    else:
        raw_lines = [line for page in PdfReader(path).pages for line in page.extract_text().splitlines()]
    lines: list[str] = []
    for raw in raw_lines:
        line = raw.strip()
        if path.suffix.lower() == ".pdf" and line == "VOCABULARY":
            break
        if not line or line.startswith(BOILERPLATE) or re.fullmatch(r"Page \d+ of \d+", line):
            continue
        if path.suffix.lower() == ".pdf" and re.fullmatch(
                r"6 Minute English(?:\s+©\s*British Broadcasting Corporation(?:\s+\d{4})?)?", line):
            continue
        lines.append(line)
    return lines, explicit


def _speaker_names(lines: list[str]) -> set[str]:
    """说话人行的特征：一两个词、首字母大写、没有句末标点，而且反复出现。"""
    counts = Counter(
        line for line in lines
        if re.fullmatch(r"[A-Z][a-zA-Z]+(?: [A-Z][a-zA-Z]+)?", line)
    )
    return {name for name, n in counts.items() if n >= 3}


def _pdf_bold_lines(path: Path) -> set[str]:
    """从 PDF 字体信息里收集正文区（VOCABULARY 之前）整行加粗的独立短行。

    BBC 6 Minute English 讲稿里所有说话人（含只出现 1–2 次的采访嘉宾、三词带头衔如 Dr Peter Olusoga）
    都单独占一行且整行加粗；只靠出现 ≥3 次会把绝大多数插播录音漏给上一位主持人。
    正文仍用 page.extract_text() 抽取，保证词间空格不被字体分段拼粘。
    """
    reader = PdfReader(path)
    bold_cands: set[str] = set()
    in_vocab = False
    for page in reader.pages:
        frags: list[tuple[float, float, str, bool]] = []

        def visitor(text, cm, tm, font_dict, font_size):
            if not text or not text.strip():
                return
            fname = str(font_dict.get("/BaseFont", "")) if font_dict else ""
            is_bold = ("Bold" in fname) or ("BD" in fname.upper())
            frags.append((round(tm[5], 1), round(tm[4], 1), text, is_bold))

        page.extract_text(visitor_text=visitor)
        plines: list[tuple[float, list[tuple[float, str, bool]]]] = []
        for y, x, text, is_bold in frags:
            if plines and abs(plines[-1][0] - y) <= 2.0:
                plines[-1][1].append((x, text, is_bold))
            else:
                plines.append((y, [(x, text, is_bold)]))
        for _, parts in plines:
            txt = " ".join("".join(p[1] for p in parts).split()).strip()
            all_bold = all(p[2] for p in parts if p[1].strip())
            if all_bold and txt == "VOCABULARY":
                in_vocab = True
            if in_vocab:
                continue
            if all_bold and len(txt) <= 45 and not txt.endswith((".", "?", "!")):
                bold_cands.add(txt)
    return bold_cands


def read_turns(path: Path) -> list[Turn]:
    lines, explicit = _clean_lines(path)
    names = _speaker_names(lines) | explicit
    if path.suffix.lower() == ".pdf":
        bold_lines = _pdf_bold_lines(path)
        start = next((i for i, ln in enumerate(lines) if ln in names), None)
        if start is None and bold_lines:
            # 极端情况：没有高频说话人，从免责声明后（或第 2 行起，避开大标题）找加粗说话人
            disc = next((i + 1 for i, ln in enumerate(lines) if "word-for-word transcript" in ln.lower()), 1)
            start = disc
        if start is not None:
            for ln in lines[start:]:
                if ln == "VOCABULARY":
                    break
                if ln in bold_lines or re.fullmatch(r"Clip from .+", ln):
                    names.add(ln)
    turns: list[Turn] = []
    for line in lines:
        if line == "VOCABULARY":
            break
        if line in names:
            turns.append(Turn(speaker=line, text=""))
        elif turns:
            turns[-1].text = (turns[-1].text + " " + line).strip()
    return [t for t in turns if t.text]
