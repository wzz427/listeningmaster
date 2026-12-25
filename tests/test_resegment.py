"""在临时站重切《Coffee》副本。核实原声位置、真实导出、旧页面和词卡缓存。"""

import contextlib
import copy
import io
import json
import shutil
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
import explain  # noqa: E402
import serve  # noqa: E402
from slicing.quality import check_sentences  # noqa: E402
from test_slicing_safety import edited_asr, engine, load, teach, write  # noqa: E402

COFFEE = ROOT / "lessons" / "260821"
ORIGINAL = json.loads((COFFEE / "lesson.json").read_text("utf8"))
# 模拟旧课读取时由网站补算版本，不能给临时重切的句子带上原课的摘要。
for field in ("recording", "timelineVersion", "engine"):
    ORIGINAL.pop(field, None)


def recut(mode, at):
    data = copy.deepcopy(ORIGINAL)
    rows = data["sentences"]
    row = rows[at]
    if mode == "split":
        pivot = row["words"][4]["start"]
        rows[at:at+1] = [
            dict(row, start=lo, end=hi, words=words, text=" ".join(w["text"] for w in words), notes=[])
            for lo, hi, words in [(row["start"], pivot, row["words"][:4]), (pivot, row["end"], row["words"][4:])]
        ]
    else:
        other = rows[at+1]
        rows[at:at+2] = [dict(row, end=other["end"], words=row["words"] + other["words"],
                             text=row["text"] + " " + other["text"], notes=[])]
    for i, s in enumerate(rows):
        s["id"] = i
    for section in data["sections"]:
        for key in ("first", "last"):
            if section[key] > at:
                section[key] += 1 if mode == "split" else -1
    check_sentences(rows, 400)
    return data


# 1.2.0 合并了问句之前的碎片，这段原声在新版是 64。给旧编号回归保留原来的
# 65→64/66 用例，在前文模拟一次多切。实际重跑引擎另用当前版的段首和人工修订。
CURRENT = ORIGINAL
ORIGINAL = recut("split", 14)


class RecutSite(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.ld = root / "lessons" / "260821"
        self.ld.mkdir(parents=True)
        self.write(ORIGINAL)
        shutil.copy2(COFFEE / "audio.m4a", self.ld)
        stack.enter_context(patch.object(explain, "call", side_effect=AssertionError("不许联网")))
        server = serve.make_server(0, hosted_config={"data_dir": root / "data", "invite": "", "shared_root": root})
        stack.callback(server.server_close)
        stack.callback(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        pw = stack.enter_context(sync_playwright())
        browser = pw.chromium.launch(headless=True, args=["--autoplay-policy=no-user-gesture-required"])
        stack.callback(browser.close)
        self.page = browser.new_page()
        self.page.add_init_script("""
            localStorage.setItem('listening:260821:warmup-done', '1');
            localStorage.setItem('listening:260821:listen-intro-done', '1');
        """)
        self.page.goto(f"http://127.0.0.1:{server.server_port}/web/?lesson=260821")
        self.ready()

    def write(self, data):
        (self.ld / "lesson.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf8")

    def ready(self):
        self.page.wait_for_function("lesson && audio.readyState >= 2 && document.querySelector('.seg')", timeout=8000)

    def marks(self, data):
        self.write(data)
        self.page.reload()
        self.ready()
        return self.page.locator("#fullList .line.stuck").evaluate_all("els => els.map(e => +e.dataset.i)")

    def replay(self, n=65):
        self.page.evaluate("n => {idx = n; replayCurrent();}", n)
        self.page.wait_for_function("!audio.paused")
        self.page.evaluate("audio.pause()")

    def export(self):
        with self.page.expect_download() as download:
            self.page.evaluate("document.getElementById('exportBtn').click()")
        return json.loads(download.value.path().read_text("utf8"))

    def test_A125_moved_twice(self):
        self.replay()
        self.assertEqual(self.marks(recut("merge", 7)), [64])
        self.assertEqual(self.marks(recut("split", 7)), [66])
        self.assertEqual(self.page.evaluate("lesson.sentences[66].start"), 222.71)
        self.replay(66)
        self.assertEqual(self.marks(ORIGINAL), [65])
        self.assertEqual(self.export()["records"]["65"]["replays"], 2)

    def test_A125_engine_rebuild(self):
        # 真走切割、成课、网站。替换收费调用，四处人工校订已按原话重新对号。
        root = self.ld.parents[1]
        material = root / "materials" / "260821"
        material.mkdir(parents=True)
        for pattern in ("*.mp3", "*transcript.pdf"):
            shutil.copy2(next((ROOT / "materials" / "260821").glob(pattern)), material)
        shutil.copy2(COFFEE / "ear_cache.json", self.ld)
        self.replay()
        for mode, delta in (("merge", -1), ("split", 1)):
            for name in ("bounds_manual.json", "speaker_manual.json"):
                fixes = load(COFFEE / name)["sentences"]
                write(self.ld / name, {"sentences": {
                    str(int(k) + delta if int(k) > 29 else int(k)): v for k, v in fixes.items()}})

            def recognize(lesson, scratch):
                write(scratch / "lessons" / lesson / "asr_raw.json", edited_asr(mode))

            cuts = [{"first": s["first"] + (delta if s["first"] > 29 else 0), "title": s["title"]}
                    for s in CURRENT["sections"]]
            with (contextlib.redirect_stdout(io.StringIO()), patch.object(engine.asr_probe, "build", recognize),
                  patch.object(engine.ear_bounds, "hear", return_value=""), patch.object(teach, "ROOT", root),
                  patch.object(teach, "call", side_effect=AssertionError),
                  patch.object(teach, "translate", lambda rows, ctx: {s["id"]: "测试" for s in rows}),
                  patch.object(teach, "mark_hard", return_value={}), patch.object(teach, "warmup", return_value=[]),
                  patch.object(teach, "split_sections", return_value=cuts), patch.object(teach.tts, "build", return_value={}),
                  patch.object(teach.explain, "lines_for", return_value=[])):
                engine.run("260821", root, force_asr=True)
                teach.build("260821")
            self.page.reload()
            self.ready()
            self.assertEqual(self.page.locator("#fullList .line.stuck").count(), 1)
            self.assertEqual(self.page.locator("#fullList .line.stuck").get_attribute("data-i"), str(64 + delta))
            self.page.evaluate("i => playOne(i)", 64 + delta)
            self.page.wait_for_function("!audio.paused")
            self.assertAlmostEqual(self.page.evaluate("audio.currentTime"), 222.71, delta=.35)
            self.page.evaluate("audio.pause()")
            self.assertEqual(self.export()["origins"][0]["sentenceIds"], [64 + delta])

    def test_A125_original_split_merge(self):
        self.replay()
        self.assertEqual(self.marks(recut("split", 65)), [65, 66])
        data = self.export()
        self.assertEqual(len(data["origins"]), 1)
        self.assertEqual(data["origins"][0]["sentenceIds"], [65, 66])
        self.assertEqual(data["origins"][0]["actions"]["replays"], 1)
        self.assertEqual(self.marks(recut("merge", 65)), [65])
        source = self.export()["origins"][0]["source"]
        self.assertEqual([source["start"], source["end"]], [222.71, 225.41])
        self.assertEqual(self.marks(ORIGINAL), [65])
        self.assertEqual(self.export()["records"]["65"]["replays"], 1)

    def test_A125_uncertain_and_legacy(self):
        legacy = {"65": {"replays": 9, "words": ["old"]}}
        self.page.evaluate("saved => localStorage.setItem('listening:260821', JSON.stringify(saved))", legacy)
        self.assertEqual(self.marks(ORIGINAL), [])
        self.replay()
        changed = copy.deepcopy(ORIGINAL)
        changed["sentences"][64]["text"] = "A different context."
        self.assertEqual(self.marks(changed), [])
        data = self.export()
        self.assertEqual(data["unknown"]["legacy"], legacy)
        self.assertEqual(data["origins"][0]["status"], "unknown")
        self.assertEqual(self.marks(ORIGINAL), [65])
        self.assertEqual(self.export()["records"]["65"]["replays"], 1)
        shutil.copy2(ROOT / "lessons" / "250123" / "audio.m4a", self.ld)
        self.assertEqual(self.marks(ORIGINAL), [])
        self.assertEqual(self.export()["origins"], [])
        shutil.copy2(COFFEE / "audio.m4a", self.ld)
        self.assertEqual(self.marks(ORIGINAL), [65])

    def test_A125_resume(self):
        self.write(recut("merge", 7))
        with self.page.expect_navigation():
            self.page.evaluate("idx=65; reloadHere()")
        self.ready()
        self.assertEqual(self.page.evaluate("[cur().id, cur().start]"), [64, 222.71])

    def test_A125_ambiguous(self):
        self.replay()
        data = copy.deepcopy(ORIGINAL)
        rows = data["sentences"]
        rows[65]["text"] = " ".join([rows[65]["text"], rows[66]["text"], rows[63]["text"],
                                     rows[64]["text"], rows[65]["text"]])
        self.assertEqual(self.marks(data), [])
        self.assertEqual(self.export()["origins"][0]["status"], "unknown")

    def test_A124_old_page_and_cache(self):
        url = self.page.url.split("/web")[0] + "/api/explain"
        old = self.page.evaluate("lesson.lessonVersion")
        (self.ld / "explain_cache.json").write_text('{"65:0":{"zh":"old"}}', encoding="utf8")
        post = lambda v: self.page.request.post(url, data=dict(lesson="260821", sentence=65, word=0, lessonVersion=v))
        self.assertEqual(post(old).json()["zh"], ORIGINAL["sentences"][65]["notes"][0]["zh"])
        self.write(recut("merge", 7))
        self.assertEqual(post(old).status, 409)
        self.page.reload()
        self.ready()
        self.assertEqual(post(self.page.evaluate("lesson.lessonVersion")).json()["text"].lower(), "cut down on")

    def test_A124_warm_cache(self):
        with (patch.object(explain, "ask", side_effect=lambda s, n, i: {"words": [i], "text": s[0]["text"]}) as ask,
              patch.object(explain, "ask_more", side_effect=lambda s, n, note: {"context": note["text"]})):
            def detail():
                return explain.warm_more("260821", 0, 0, root=self.ld.parent)["context"]

            first = detail()
            self.assertEqual(detail(), first)
            ask.assert_called_once()
            changed = copy.deepcopy(ORIGINAL)
            changed["warmup"]["words"][0]["sentence"] = "Another sentence."
            self.write(changed)
            self.assertEqual(detail(), "Another sentence.")
            self.assertEqual(ask.call_count, 2)

    def test_A122_mismatched_audio(self):
        self.write(dict(ORIGINAL, recording="wrong"))
        self.page.reload()
        self.page.locator("#emptyHint").wait_for(timeout=5000)
        self.assertIn("录音不一致", self.page.inner_text("#emptyHint"))
        self.assertIsNone(self.page.evaluate("lesson"))


if __name__ == "__main__":
    unittest.main()
