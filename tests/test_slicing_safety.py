"""SPEC-012 与 SPEC-005。拿公开课副本制造错误，付费调用一律替换。"""

import contextlib
import copy
import io
import json
import shutil
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline" / "slicing"))
import run as engine  # noqa: E402
import teach  # noqa: E402
from quality import QualityError, check_match, check_recording, check_sentences  # noqa: E402

LESSON = "260821"
ORIGINAL = ROOT / "lessons" / LESSON
OUTPUTS = ("lesson.json", "timeline.json", "align_report.md", "ear_report.md",
           "bounds_report.md", "quality_report.md", "audio.m4a")


def load(path):
    return json.loads(path.read_text("utf8"))


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf8")


def edited_asr(mode):
    """只改分句提示，不动录音和词时间。1.2.0 已能挡住只把句号误写成逗号的误并。"""
    raw = load(ORIGINAL / "asr_raw.json")
    parts = raw["transcripts"][0]["sentences"]
    if mode == "merge":
        parts[8]["words"][-1]["punctuation"] = ","
        following = parts.pop(9)
        parts[8]["words"].extend(following["words"])
        parts[8]["end_time"] = following["end_time"]
        parts[8]["text"] = parts[8]["text"].rstrip(".") + "," + following["text"]
    else:
        i = next(i for i, s in enumerate(parts) if "occasionally" in s["text"].lower())
        words = parts[i]["words"]
        j = next(j for j, w in enumerate(words) if w["text"].strip().lower() == "i"
                 and words[j-1].get("punctuation") == ",")
        words[j-1]["punctuation"] = "."
        parts[i:i+1] = [dict(parts[i], words=g) for g in (words[:j], words[j:])]
    return raw


class SlicingSafety(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.ld = self.root / "lessons" / LESSON
        self.md = self.root / "materials" / LESSON
        self.ld.mkdir(parents=True)
        self.md.mkdir(parents=True)
        for name in (*OUTPUTS, "asr_raw.json", "ear_cache.json", "bounds_manual.json", "speaker_manual.json", "audio_16k.wav"):
            if (ORIGINAL / name).exists():
                shutil.copy2(ORIGINAL / name, self.ld / name)
        self.pdf = self.md / "transcript.pdf"
        self.txt = self.md / "transcript.txt"
        self.audio = self.md / "audio.mp3"
        for ext, dst in [("*transcript.pdf", self.pdf), ("*.mp3", self.audio)]:
            shutil.copy2(next((ROOT / "materials" / LESSON).glob(ext)), dst)
        self.raw = self.ld / "asr_raw.json"
        self.manual = self.ld / "bounds_manual.json"
        self.asr = stack.enter_context(patch.object(engine.asr_probe, "build", side_effect=AssertionError))
        self.hear = stack.enter_context(patch.object(engine.ear_bounds, "hear", return_value=""))
        self.llm = stack.enter_context(patch.object(engine.no_transcript, "call", side_effect=AssertionError))

    def run_engine(self):
        return engine.run(LESSON, self.root)

    def snapshot(self):
        return {name: (self.ld / name).read_bytes() for name in OUTPUTS}

    def blocked(self, code):
        before = self.snapshot()
        with self.assertRaises(engine.StageError) as caught:
            self.run_engine()
        self.assertEqual(caught.exception.code, code)
        self.assertEqual(before, self.snapshot())

    def test_A115_wrong_pdf(self):
        shutil.copy2(next((ROOT / "materials" / "250918").glob("*transcript.pdf")), self.pdf)
        with patch.object(engine.refine_bounds, "build", side_effect=AssertionError) as refine:
            self.blocked(32)
            refine.assert_not_called()
        self.hear.assert_not_called()

    def test_A115_unreadable_before_recognition(self):
        self.raw.unlink()
        self.pdf.unlink()
        for data in ("", "No speaker in this text.", "Sam: ...", "   "):
            with self.subTest(data=data):
                self.txt.write_text(data, encoding="utf8")
                self.blocked(31)
        self.txt.unlink()
        self.pdf.write_bytes(b"broken pdf")
        self.blocked(31)
        self.asr.assert_not_called()

    def short_input(self):
        self.pdf.unlink()
        self.manual.unlink()
        (self.ld / "speaker_manual.json").unlink(missing_ok=True)
        raw = load(self.raw)
        raw["transcripts"][0]["sentences"] = [raw["transcripts"][0]["sentences"][4]]
        write(self.raw, raw)
        self.hear.return_value = "Hi Neil"

    def test_A116_one_sentence(self):
        self.short_input()
        self.txt.write_text("Sam: Hi Neil.", encoding="utf8")
        stats = self.run_engine()
        self.assertEqual(stats["refine"]["boundaries"], 0)
        self.assertEqual(stats["ear"]["heard"], 1)
        for name in ["bounds_report.md", "quality_report.md"]:
            report = (self.ld / name).read_text("utf8")
            self.assertIn("没有相邻句", report)
            self.assertNotIn("nan", report)

    def test_A116_cutoff(self):
        with self.assertRaises(QualityError):
            check_match(799, 1000)  # 报告会四舍五入成 80%
        self.short_input()
        raw = load(self.raw)
        raw["transcripts"][0]["sentences"][0]["words"] = [
            {"text": " " + w, "begin_time": 21000 + 100*i, "end_time": 21100 + 100*i}
            for i, w in enumerate("Hi Neil how are".split())]
        write(self.raw, raw)
        self.txt.write_text("Sam: Hi Neil how are you?", encoding="utf8")
        self.assertEqual(self.run_engine()["align"]["match_rate"], 0.8)

    def test_A116_free(self):
        self.short_input()
        self.llm.side_effect = None
        self.llm.return_value = ({"labels": {"0": "Sam"}}, None)
        self.assertEqual(self.run_engine()["align"]["path"], "free")
        self.assertNotIn("**对上率**", (self.ld / "quality_report.md").read_text("utf8"))

    def test_A117_no_body(self):
        self.short_input()
        self.llm.side_effect = None
        self.llm.return_value = ({"labels": {str(i): "promo" for i in range(10)}}, None)
        self.blocked(33)
        raw = load(self.raw)
        sent = raw["transcripts"][0]["sentences"][0]
        for word in sent["words"]:
            word["text"] = "."
        self.llm.reset_mock()
        write(self.raw, raw)
        self.blocked(33)
        raw["transcripts"][0]["sentences"] = []
        write(self.raw, raw)
        self.blocked(33)
        write(self.raw, {"transcripts": []})
        self.blocked(33)
        self.llm.assert_not_called()
        self.hear.assert_not_called()

    def test_A117_speaker_warning(self):
        self.short_input()
        raw = load(self.raw)
        parts = raw["transcripts"][0]
        parts["sentences"][0]["speaker_id"] = 0
        parts["sentences"].append(dict(load(ORIGINAL / "asr_raw.json")["transcripts"][0]["sentences"][5], speaker_id=1))
        write(self.raw, raw)
        self.llm.side_effect = None
        self.llm.return_value = ({"labels": {"0": "Sam", "1": "Sam"}}, None)
        self.run_engine()
        self.assertIn("请复核说话人", (self.ld / "quality_report.md").read_text("utf8"))

    def test_A117_silent_body(self):
        wav = self.root / "silence.wav"
        with wave.open(str(wav), "wb") as w:
            w.setparams((1, 2, 16000, 0, "NONE", ""))
            w.writeframes(b"\x01\x00" * 16000 + bytes(32000))
        sentences = [dict(id=0, start=0, end=1, text="Music", speaker="片头片尾"),
                     dict(id=1, start=1, end=2, text="Hello", speaker="Sam")]
        with self.assertRaises(QualityError) as caught:
            check_recording(sentences, wav)
        self.assertEqual(caught.exception.code, 33)

    def test_A118_resegment(self):
        for mode in ("split", "merge"):
            with self.subTest(mode=mode):
                write(self.raw, edited_asr(mode))
                self.blocked(34)
        self.hear.assert_not_called()

    def test_A118_speaker(self):
        write(self.ld / "speaker_manual.json", {"sentences": {"5": {
            "text": "A different sentence", "word_start": 22.36, "speaker": "片头片尾"}}})
        self.blocked(34)

    def test_A118_repeated_words(self):
        fix = load(self.manual)
        fix["sentences"]["5"]["word_start"] = 18.31
        write(self.manual, fix)
        self.blocked(34)
        self.hear.assert_not_called()

    def test_A119_timeline(self):
        first = dict(id=0, start=0, end=1, text="Hi.", speaker="Sam")
        second = dict(first, id=1, start=1, end=2)
        check_sentences([first, second], 2)
        for bad in [dict(start=-1), dict(start=0.999), dict(end=2.001), dict(end=1),
                    dict(id=0), dict(id=True), dict(start=False), dict(speaker=" ")]:
            with self.subTest(bad=bad), self.assertRaises(QualityError):
                check_sentences([first, dict(second, **bad)], 2)

    def test_A119_invalid_manual(self):
        data = load(self.manual)
        for end in [-1, 169.30, 171, 9999, float("nan"), float("inf")]:
            with self.subTest(end=end):
                data["sentences"]["47"]["end"] = end
                write(self.manual, data)
                self.blocked(34)
                before = self.snapshot()
                with self.assertRaises(ValueError):
                    engine.ear_bounds.manual_only(LESSON, self.root)
                self.assertEqual(before, self.snapshot())

    def test_A119_teaching(self):
        timeline = load(self.ld / "timeline.json")
        timeline["sentences"][0]["end"] = 0
        write(self.ld / "timeline.json", timeline)
        with patch.object(teach, "ROOT", self.root), patch.object(teach, "translate", side_effect=AssertionError):
            with self.assertRaises(ValueError):
                teach.build(LESSON, fresh=True)

    def test_A119_manual_only(self):
        path = self.ld / "timeline.json"
        timeline = load(path)
        timeline["engine"] = "previous"
        timeline.pop("timelineVersion", None)  # 模拟没有时间轴摘要的旧版
        timeline["sentences"][47]["end"] = 170.18
        write(path, timeline)
        engine.ear_bounds.manual_only(LESSON, self.root)
        result = load(path)
        self.assertEqual(result["engine"], "previous")
        self.assertEqual(result["sentences"][47]["end"], 170.19)
        self.hear.assert_not_called()

    def test_A120_failure_retry(self):
        (self.ld / "ear_cache.json").unlink()
        self.hear.side_effect = RuntimeError("offline")
        self.blocked(30)
        shutil.copy2(ORIGINAL / "ear_cache.json", self.ld)
        with patch.object(engine, "write_report", side_effect=OSError):
            self.blocked(30)
        self.run_engine()
        self.assertEqual(load(self.ld / "timeline.json")["sentences"], load(ORIGINAL / "timeline.json")["sentences"])

    def test_A120_same_name(self):
        self.run_engine()
        shutil.copy2(next((ROOT / "materials" / "250918").glob("*.mp3")), self.audio)
        self.blocked(10)
        self.asr.assert_not_called()
        self.hear.assert_not_called()

    def test_A120_legacy_same_name(self):
        shutil.copy2(next((ROOT / "materials" / "250918").glob("*.mp3")), self.audio)
        self.blocked(10)
        self.asr.assert_not_called()

    def test_A122_wrong_playback(self):
        shutil.copy2(ROOT / "lessons" / "250123" / "audio.m4a", self.ld)
        self.blocked(10)
        self.asr.assert_not_called()
        self.hear.assert_not_called()

    def test_A120_publish_rollback(self):
        original = Path.replace
        broken = []

        def stop_at_timeline(src, target):
            if target == self.ld / "timeline.json":
                broken.append(True)
                raise OSError("timeline busy")
            return original(src, target)

        with patch.object(Path, "replace", stop_at_timeline):
            self.blocked(30)
        self.assertTrue(broken)
        self.assertFalse((self.ld / "slicing_source.json").exists())

    def test_A120_cache_on_first_failure(self):
        for name in OUTPUTS:
            if name != "audio.m4a":
                (self.ld / name).unlink()
        shutil.copy2(next((ROOT / "materials" / "250918").glob("*transcript.pdf")), self.pdf)
        with self.assertRaises(engine.StageError) as caught:
            self.run_engine()
        self.assertEqual(caught.exception.code, 32)
        self.assertFalse((self.ld / "timeline.json").exists())
        self.assertFalse((self.ld / "quality_report.md").exists())
        self.assertTrue((self.ld / "slicing_source.json").is_file())
        shutil.copy2(next((ROOT / "materials" / LESSON).glob("*transcript.pdf")), self.pdf)
        self.run_engine()
        self.asr.assert_not_called()
        self.hear.assert_not_called()

    def test_A121_asr_settings(self):
        self.run_engine()
        self.asr.assert_not_called()
        with patch.object(engine.asr_probe, "MODEL", "different"):
            self.blocked(20)
        self.asr.assert_called_once()
        with patch.dict(engine.asr_probe.PARAMETERS, diarization_enabled=False):
            self.blocked(20)
        with patch.object(engine.audio, "WAV_OPTIONS", ["-ac", "1"]):
            self.blocked(20)
        self.assertEqual(self.asr.call_count, 3)
        self.run_engine()
        self.assertEqual(self.asr.call_count, 3)

    def test_A121_ear_settings(self):
        import ear
        self.run_engine()
        self.hear.assert_not_called()
        self.hear.side_effect = RuntimeError
        with patch.object(ear, "MODEL", "different"):
            self.blocked(30)
        self.assertTrue(self.hear.called)
        self.asr.assert_not_called()

    def test_A121_free_model(self):
        self.short_input()
        self.llm.side_effect = None
        self.llm.return_value = ({"labels": {"0": "Sam"}}, None)
        self.run_engine()
        self.run_engine()
        self.llm.assert_called_once()
        with patch.object(engine.no_transcript, "MODEL", "different"):
            self.run_engine()
        self.assertEqual(self.llm.call_count, 2)

    def teach_cached(self):
        with (patch.object(teach, "ROOT", self.root), patch.object(teach, "call", side_effect=AssertionError),
              patch.object(teach.explain, "call", side_effect=AssertionError), patch.object(teach, "warmup_audio"),
              patch.object(teach.tts, "build", return_value={})):
            teach.build(LESSON)
        return load(self.ld / "lesson.json")

    def test_A122_versions(self):
        self.run_engine()
        old = load(self.ld / "timeline.json")
        lesson = self.teach_cached()
        self.assertEqual(lesson["recording"], old["recording"])
        self.assertEqual(lesson["engine"], old["engine"])
        self.assertEqual(lesson["timelineVersion"], old["timelineVersion"])
        fix = load(self.manual)
        fix["sentences"]["47"]["end"] = 170.18
        write(self.manual, fix)
        engine.ear_bounds.manual_only(LESSON, self.root)
        updated = self.teach_cached()
        self.assertEqual(updated["recording"], old["recording"])
        self.assertNotEqual(updated["timelineVersion"], old["timelineVersion"])
        self.assertEqual(updated["sections"], lesson["sections"])
        self.assertEqual(updated["sentences"][47]["zh"], lesson["sentences"][47]["zh"])
        path = self.ld / "timeline.json"
        changed = load(path)
        changed["sentences"][65]["words"][0]["start"] += .01
        write(path, changed)
        with self.assertRaises(ValueError):
            self.teach_cached()
        self.assertEqual(load(self.ld / "lesson.json"), updated)

    def test_A123_repeat(self):
        rows = load(ORIGINAL / "lesson.json")["sentences"][6:10]
        rows[2]["text"] = rows[0]["text"]
        for i, row in enumerate(rows):
            row.update(id=i, zh=str(i), notes=[dict(words=[0], zh=str(i))])
        cuts = [{"first": 0, "title": "甲"}, {"first": 2, "title": "乙"}]
        write(self.ld / "lesson.json", dict(sentences=rows, sections=cuts, warmup={"words": ["old"]}))
        new = copy.deepcopy(rows)
        new[0]["end"] -= .01
        zh, _, sections, notes, warm = teach.load_previous(self.ld, new, "same")
        self.assertEqual([zh[0], zh[2]], ["0", "2"])
        self.assertEqual([notes[i][0]["zh"] for i in [0, 2]], ["0", "2"])
        self.assertEqual(sections, cuts)
        self.assertTrue(warm)
        new[1]["text"] = "Different context."
        zh, _, sections, notes, warm = teach.load_previous(self.ld, new, "same")
        self.assertEqual(list(zh), [3])
        self.assertEqual(list(notes), [3])
        self.assertFalse(sections or warm)
        with patch.object(teach.explain, "lines_for", side_effect=lambda s, n: rows[n]["notes"]):
            fresh = teach.explain.prepare(new, {})
        self.assertEqual([fresh[i][0]["zh"] for i in [0, 2]], ["0", "2"])

    def test_A123_teaching_failure(self):
        self.run_engine()
        path = self.ld / "teach_raw.json"
        write(path, {"old": True})
        original = Path.replace

        def stop_at_lesson(src, target):
            if target == self.ld / "lesson.json":
                raise OSError("lesson busy")
            return original(src, target)

        before = self.snapshot()
        with patch.object(Path, "replace", stop_at_lesson), self.assertRaises(OSError):
            self.teach_cached()
        self.assertEqual(load(path), {"old": True})
        self.assertEqual(before, self.snapshot())

    def test_A123_warmup_audio(self):
        first = {"term": "coffee", "sentence": "I drink coffee."}
        second = {"term": "coffee", "sentence": "Coffee, please."}
        with patch.object(teach.tts, "synthesize", side_effect=lambda text: text.encode()):
            teach.warmup_audio(LESSON, self.ld, [first, second])
        self.assertNotEqual(first["sentenceAudio"], second["sentenceAudio"])
        self.assertIn(b"please", (self.ld / second["sentenceAudio"]).read_bytes())


if __name__ == "__main__":
    unittest.main()
