"""资料库侧边栏和上传面板的自动检查（SPEC-009 R8）——Playwright 真的打开对外模式的页面、真的点。

v7 起先走匿名访客路（不注册进站直接听公共课），再走完整登录用户路：
注册（邀请码）→ 落在公共课（自己的库空）→ 上传（选错文件的人话提示）→ 未备课材料（备课／删除）→
备课中（转圈＋已用时）→ 变课的那一刻（材料区消失、课区高亮、顶部通知）→ 点课切换 →
进度点 → 失败重试 → 登出 → 被中断的备课（服务重起来以后那一集说「备课被中断了」，点「重试」备成课）→
最后看体验版的网站（SPEC-008 v2）：右上角的「更新」灰着、亮起来，线上没有它。
不连网、不烧识别和模型的钱；音频和课都是假字节。
全过时记下这份代码的指纹：体验版跑的是网站，钉版本要它和 tests/test_player.py 都对这一版全过（SPEC-008 R4）。
用例名开头的 A 编号在规格里写着；tests/test_docs.py 核对两边对得上。

跑法：<pywork python> tests/test_hosted_frontend.py   （约 20 秒；账号、备课台全在临时目录，跑完就删）
"""

import json
import re
import shutil
import sys
import tempfile
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
import accounts as accounts_mod  # noqa: E402
import serve as serve_mod  # noqa: E402
import stable_copy  # noqa: E402

failures: list[str] = []
passes: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    (passes if ok else failures).append(name)
    print(f"  {'通过' if ok else '未通过'}　{name}" + (f"　{detail}" if detail else ""))


# 假备课命令：收到（课名, 材料台, 课台），从 meta.json 读标题写一份假课；讲稿里带 FAIL 就失败。
tmp = Path(tempfile.mkdtemp(prefix="lm-front-"))
fake = tmp / "fake_prep.py"
fake.write_text("""
import json, sys, time
from pathlib import Path
ke, mr, lr = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
meta_path = mr / ke / "meta.json"
if not meta_path.exists():
    sys.exit(4)  # 备课台必须带 meta.json：teach.py 要从里面读标题和来源（SPEC-002 R9）
time.sleep(0.8)  # 让「备课中」在页面上待一会儿，轮询看得到
t = mr / ke / "transcript.txt"
if t.exists() and "FAIL" in t.read_text(encoding="utf-8"):
    sys.exit(3)
meta = json.loads(meta_path.read_text(encoding="utf-8"))
ld = lr / ke
ld.mkdir(parents=True, exist_ok=True)
(ld / "lesson.json").write_text(json.dumps({
    "title": meta.get("title") or ke, "source": meta.get("source") or "",
    "sections": [{"first": 0, "last": 1, "title": "一段"}],
    "sentences": [
        {"id": 0, "start": 0, "end": 2.0, "text": "Hi there.", "zh": "你好。", "speaker": "Georgie"},
        {"id": 1, "start": 2.0, "end": 4.0, "text": "Hello.", "zh": "你好。", "speaker": "Neil"},
    ],
}, ensure_ascii=False), encoding="utf-8")
(ld / "audio.m4a").write_bytes(b"FAKE_M4A")
""", encoding="utf-8")

# 公共课库（R14）：访客听的就是它——DAY1《Coffee》，假字节
shared = tmp / "data" / "shared" / "lessons" / "DAY1"
shared.mkdir(parents=True, exist_ok=True)
(shared / "lesson.json").write_text(json.dumps({
    "title": "Coffee", "source": "BBC Learning English",
    "sections": [{"first": 0, "last": 1, "title": "一段"}],
    "sentences": [
        {"id": 0, "start": 0, "end": 2.0, "text": "Hi there.", "zh": "你好。", "speaker": "Georgie"},
        {"id": 1, "start": 2.0, "end": 4.0, "text": "Hello.", "zh": "你好。", "speaker": "Neil"},
    ],
}, ensure_ascii=False), encoding="utf-8")
(shared / "audio.m4a").write_bytes(b"FAKE_M4A")

# 被中断的备课（SPEC-009 R7）：这个账号有一份材料在服务起来之前就停在「备课中」——上一份服务备到一半停了，
# 留下的就是这个样子（状态还写着备课中，备课台里留着半成品）。服务一起来该把它改成「没备成」。
STUCK_EMAIL, STUCK_MID, STUCK_TITLE = "stuck@example.com", "261209230000-0a0a0a", "被打断的那一集"
stuck_acc = accounts_mod.Accounts(tmp / "data", invite_code="测试邀请码")
stuck_acc.register(STUCK_EMAIL, "passwd123", "测试邀请码")
stuck_dir = tmp / "data" / stuck_acc.account_id(STUCK_EMAIL) / "materials" / STUCK_MID
stuck_dir.mkdir(parents=True)
(stuck_dir / "audio.mp3").write_bytes(b"FAKE_AUDIO")
(stuck_dir / "meta.json").write_text(json.dumps({
    "id": STUCK_MID, "title": STUCK_TITLE, "state": "prepping", "prepping_since": 1,
    "error": None, "lesson": None, "uploaded_at": 1}, ensure_ascii=False), encoding="utf-8")
(tmp / "stage_materials" / STUCK_MID).mkdir(parents=True)
(tmp / "stage_materials" / STUCK_MID / "half.json").write_text("{", encoding="utf-8")

server = serve_mod.make_server(port=0, hosted_config={
    "invite": "测试邀请码", "data_dir": tmp / "data", "secure_cookie": False,
    "prep_command": [sys.executable, str(fake)],
    "materials_root": tmp / "stage_materials", "lessons_root": tmp / "stage_lessons",
})
threading.Thread(target=server.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{server.server_address[1]}"
EMAIL = "f@example.com"


def upload_through_panel(page, name, title="", source="", script=""):
    """走上传面板传一份材料（点按钮、选音频、可选讲稿文件、填字段、点上传），返回材料号。
    入口哪个活着用哪个：侧边栏开着的「＋上传材料」、空库卡片上的「上传一集」。"""
    page.click("#uploadBtn" if page.is_visible("#uploadBtn") else "#emptyAct")
    page.set_input_files("#audioInput", {"name": name, "mimeType": "audio/mpeg",
                                         "buffer": b"FAKE_AUDIO_BYTES_" * 40})
    if title:
        page.fill("#upTitle", title)
    if source:
        page.fill("#upSource", source)
    if script:
        page.set_input_files("#scriptInput", {"name": "script.txt", "mimeType": "text/plain",
                                              "buffer": script.encode("utf-8")})
    page.click("#uploadSend")
    page.wait_for_selector("#libMaterialList .lib-row.mat")
    lib = page.evaluate("fetch('/api/library').then((r) => r.json())")
    return lib["materials"][0]["id"]


def run(page) -> None:
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    print("\n【匿名进站：不注册不登录，直接听公共课】")
    page.goto(BASE + "/web/")
    page.wait_for_url(f"{BASE}/web/?lesson=DAY1")            # 没指课：自动跳到最新一课（公共课）
    page.wait_for_selector("#libPanel")                      # 首次进站侧边栏自动展开
    page.wait_for_function("document.getElementById('title').textContent === 'Coffee'")
    check("访客直接落到公共课，卡片标题对、停在句首待命", page.evaluate("audio.paused") is True)
    check("匿名侧边栏：课区标题「听力材料」、只有公共课一节，没有材料区",
          page.inner_text("#libLessonsH") == "听力材料"
          and page.locator("#libLessonList .lib-row.lesson").count() == 1
          and page.is_hidden("#libMaterials"))
    check("匿名没有上传和登出，底部只有小「登录」",
          page.is_hidden("#uploadBtn") and page.is_hidden("#logoutBtn") and page.is_visible("#loginLink"))
    check("匿名能取到公共课的音频（Range）",
          page.evaluate("fetch('/lessons/DAY1/audio.m4a', {headers: {Range: 'bytes=0-9'}}).then((r) => r.status)") == 206)
    page.click("#loginLink")
    page.wait_for_url(f"{BASE}/login")
    check("侧边栏的「登录」到登录页，页上有「先直接体验」的出口",
          page.is_visible("#f") and page.get_attribute(".guest a", "href") == "/web/")

    print("\n【注册进站：自己的库空，落在公共课】")
    page.click("#tab-reg")
    page.fill('input[name="email"]', EMAIL)
    page.fill('input[name="password"]', "passwd123")
    page.fill('input[name="invite"]', "测试邀请码")
    page.click("#submit")
    page.wait_for_url(f"{BASE}/web/?lesson=DAY1")
    page.wait_for_selector("#libPanel")
    check("新账号登录后也落在公共课（自己的库空），课区标题「我的课」，上传入口亮着",
          page.inner_text("#libLessonsH") == "我的课"
          and page.locator("#libLessonList .lib-row.lesson").count() == 1
          and page.is_hidden("#libMaterials") and page.is_visible("#uploadBtn"))

    print("\n【上传面板】")
    page.click("#uploadBtn")   # 侧边栏底部的「＋ 上传材料」开上传面板
    page.wait_for_selector("#uploadPanel:not([hidden])")
    page.click("#uploadSend")    # 没选音频
    check("没选音频就点上传，一句人话", page.is_visible("#uploadErr")
          and "先选" in page.inner_text("#uploadErr"), page.inner_text("#uploadErr"))
    page.set_input_files("#audioInput", {"name": "virus.exe", "mimeType": "application/octet-stream",
                                         "buffer": b"MZ"})
    check("选的不是 mp3，拖放区就地说明白", "只收 mp3" in page.inner_text("#dropZone"),
          page.inner_text("#dzTitle"))
    page.set_input_files("#scriptInput", {"name": "readme.docx", "mimeType": "application/octet-stream",
                                          "buffer": b"x" * 10})
    check("讲稿选错类型，一句人话", "TXT" in page.inner_text("#scriptName"))
    page.click("#uploadClose")
    mid1 = upload_through_panel(page, "coffee.mp3", title="平时怎么喝咖啡",
                                source="Real Easy English", script="Georgie: Hello\nNeil: Hi")
    check("传完落到材料区（侧边栏自动打开）：标题＋备课＋删除，状态未备课",
          page.is_visible("#libPanel")
          and "平时怎么喝咖啡" in page.inner_text("#libMaterialList")
          and "备课" in page.inner_text("#libMaterialList")
          and page.locator("#libMaterialList .x-btn").count() == 1)

    print("\n【备课：备课中 → 变课的那一刻】")
    row = page.locator("#libMaterialList .lib-row").filter(has_text="平时怎么喝咖啡")
    row.locator(".mini-btn").click()
    page.wait_for_selector("#libMaterialList .lib-row.prepping .spin")
    check("点备课，这行变「备课中」（转圈＋已用时）",
          "备课中" in page.inner_text("#libMaterialList")
          and re.match(r"\d+:\d\d", page.inner_text("#libMaterialList .lib-elapsed")) is not None,
          page.inner_text("#libMaterialList .lib-sub"))
    lesson = page.locator("#libLessonList .lib-row.lesson").filter(has_text="平时怎么喝咖啡")
    lesson.wait_for(state="visible", timeout=10000)   # 假备课 0.8 秒，轮询 2.5 秒一眼
    check("材料变课：材料区不再有它、课区出现（按系列分组）、高亮一下",
          page.locator("#libMaterialList .lib-row").count() == 0
          and "fresh" in (lesson.get_attribute("class") or "")
          and page.locator("#libLessonList .lib-group").filter(has_text="Real Easy English").count() == 1,
          page.get_attribute("#libLessonList .lib-row.lesson", "class") or "")
    grad = page.locator(".notice").filter(has_text="备好了")
    check("顶部说一声「备好了」、给「去听」",
          grad.count() == 1 and grad.locator(".notice-btn").inner_text() == "去听")
    check("页面没有报错", not errors, "; ".join(errors[:2]))

    print("\n【点课切换】")
    lesson.click()
    page.wait_for_url(f"{BASE}/web/?lesson={mid1}")
    if page.is_visible("#introGo"):   # 新课第一次进播放器：过一张「精听」节目卡（SPEC-011）
        page.click("#introGo")
    page.wait_for_function("document.getElementById('title').textContent !== '听力练习'")
    check("点了停在句首待命、标题和来源是备课时读的（meta.json）",
          page.inner_text("#title") == "平时怎么喝咖啡" and page.inner_text("#source") == "Real Easy English"
          and page.inner_text("#speaker") == "Georgie" and page.evaluate("audio.paused") is True,
          f"{page.inner_text('#title')} / {page.inner_text('#source')}")
    check("选了集侧边栏自动收起", page.is_hidden("#libPanel") and page.is_hidden("#libMask"))
    page.reload()
    page.wait_for_function("document.getElementById('title').textContent !== '听力练习'")
    check("收起的选择记住了（刷新不再自动展开）", page.is_hidden("#libPanel"))
    page.click("#libBtn")
    check("正在听的这集高亮、带小声浪，进度点空心（没开始）",
          page.locator("#libLessonList .lib-row.lesson.current").count() == 1
          and page.locator("#libLessonList .now-bars").count() == 1
          and not re.search(r"half|full", page.locator("#libLessonList .lib-row.current .dot").get_attribute("class") or ""))
    page.evaluate(f"localStorage.setItem('listening:{mid1}:done', '1'); 0")
    page.click("#libClose")
    page.click("#libBtn")
    page.wait_for_selector("#libLessonList .lib-row.current :text('旧进度无法确认')", timeout=5000)
    check("A137 旧段末标志无法确认整集听完", not page.locator(".lib-row.current .dot.full").count())

    print("\n【没讲稿的材料：就地补传、删除】")
    mid2 = upload_through_panel(page, "news.mp3")
    row = page.locator("#libMaterialList .lib-row").filter(has_text="news")
    check("没传讲稿的材料有一个就地补传的口（＋讲稿），不说「必须」",
          row.locator(".mini-btn", has_text="＋讲稿").count() == 1 and "必须" not in row.inner_text())
    page.on("dialog", lambda d: d.accept())
    row.locator(".x-btn").click()
    page.wait_for_function("document.querySelectorAll('#libMaterialList .lib-row').length === 0")
    check("删除（确认一下）后材料区空了", True)

    print("\n【失败 → 补讲稿 → 重试】")
    mid3 = upload_through_panel(page, "bad.mp3", title="坏材料", script="FAIL")
    page.locator("#libMaterialList .lib-row").filter(has_text="坏材料").locator(".mini-btn", has_text="备课").click()
    failed = page.locator("#libMaterialList .lib-row.failed")
    failed.wait_for(state="visible", timeout=10000)
    check("失败原因占一整行，操作按钮不挤占文字", failed.evaluate("""row => {
      const sub = row.querySelector('.lib-sub').getBoundingClientRect();
      return sub.width > 0.65 * row.clientWidth &&
        [...row.querySelectorAll('button')].every(b => b.getBoundingClientRect().top >= sub.bottom);
    }"""))
    check("失败停在那、一句人话原因、能重试", "备课没成功" in failed.locator(".lib-sub").inner_text()
          and failed.locator(".mini-btn", has_text="重试").count() == 1, failed.locator(".lib-sub").inner_text())
    with page.expect_response(lambda r: "/api/material/script" in r.url) as got_script:   # 钉住补讲稿的请求
        failed.locator(".mini-btn", has_text="＋讲稿").click()   # 失败行上补一份好讲稿
        page.set_input_files("#rowScriptInput", {"name": "fixed.txt", "mimeType": "text/plain",
                                                 "buffer": "Georgie: Fixed.".encode("utf-8")})
    check("失败行上补传讲稿（TXT 文件）", got_script.value.ok)
    page.locator("#libMaterialList .lib-row").filter(has_text="坏材料").locator(
        ".mini-btn", has_text="重试").click()
    page.locator("#libLessonList .lib-row.lesson").filter(has_text="坏材料").wait_for(state="visible", timeout=10000)
    check("补完讲稿重试，成了课（自己的两节课＋公共课，共三节）",
          page.locator("#libLessonList .lib-row.lesson").count() == 3)

    print("\n【登出、登录页】")
    if not page.is_visible("#logoutBtn"):   # 侧边栏收着才需要点 ☰ 开（开着时面板盖住 ☰，用面板里的按钮）
        page.click("#libBtn")
    page.click("#logoutBtn")
    page.wait_for_url(f"{BASE}/login")
    check("登出回到登录页", page.is_visible("#f"))
    check("登录只要邮箱密码（邀请码只在注册时问），邮箱已经填好、只差密码",
          page.is_hidden("#row-invite") and page.input_value('input[name="email"]') == EMAIL
          and page.evaluate("document.activeElement === document.querySelector('input[name=password]')"))
    check("全程页面没有报错", not errors, "; ".join(errors[:2]))

    print("\n【被中断的备课：服务重起来以后，那一集说「备课被中断了」、点「重试」就好】")
    page.fill('input[name="email"]', STUCK_EMAIL)
    page.fill('input[name="password"]', "passwd123")
    page.click("#submit")
    page.wait_for_url(f"{BASE}/web/?lesson=DAY1")
    if page.is_hidden("#libPanel"):
        page.click("#libBtn")
    interrupted = page.locator("#libMaterialList .lib-row.failed").filter(has_text=STUCK_TITLE)
    try:
        interrupted.wait_for(state="visible", timeout=8000)
    except Exception:  # noqa: BLE001  没出现就是没出现，照实报未通过
        pass
    said = interrupted.locator(".lib-sub").inner_text() if interrupted.count() == 1 else ""
    spinning = page.locator("#libMaterialList .lib-row.prepping").count()
    check("A113 被中断的那一集（上一份服务备到一半停了）：资料库里不再转圈，这一行写着「备课被中断了，点「重试」就好」、有「重试」，备课台拆了",
          said == serve_mod.PREP_INTERRUPTED and spinning == 0
          and interrupted.locator(".mini-btn", has_text="重试").count() == 1
          and not (tmp / "stage_materials" / STUCK_MID).exists(), said or "没有这一行")
    if interrupted.count() == 1:
        interrupted.locator(".mini-btn", has_text="重试").click()
    try:
        page.locator("#libLessonList .lib-row.lesson").filter(has_text=STUCK_TITLE).wait_for(state="visible", timeout=10000)
    except Exception:  # noqa: BLE001
        pass
    check("被中断的那一集点「重试」：备成了课", page.locator("#libLessonList .lib-row.lesson").filter(has_text=STUCK_TITLE).count() == 1)
    check("这一段页面没有报错", not errors, "; ".join(errors[:2]))
    page.click("#logoutBtn")
    page.wait_for_url(f"{BASE}/login")

    trial_part(page, errors)


def trial_part(page, errors: list[str]) -> None:
    """体验版的网站（SPEC-008 v2）：服务报 copy=stable、hosted=true——资料库侧边栏照常，右上角多一颗「更新」：
    没有新版本灰着，钉了新版本亮起来。线上（copy=hosted）没有这颗按钮。/api/version 的回答在这里伪造。"""
    print("\n【体验版的网站：「更新」灰着、亮起来；线上没有】")
    state = {"answer": {"version": "1a2b3c4d5e6f", "copy": "stable", "hosted": True, "failed": None,
                        "update": {"waiting": False, "what": ""}}}
    page.route("**/api/version", lambda route: route.fulfill(json=state["answer"]))
    page.goto(BASE + "/web/")
    page.wait_for_url(f"{BASE}/web/?lesson=DAY1")
    page.wait_for_function("document.getElementById('title').textContent === 'Coffee'")
    page.wait_for_selector("#updateBtn", state="visible", timeout=5000)
    grey = page.evaluate("document.getElementById('updateBtn').classList.contains('idle')")
    quit_shown = page.is_visible("#quitBtn")
    sidebar = page.is_visible("#libBtn") or page.is_visible("#libPanel")
    state["answer"] = {**state["answer"], "update": {"waiting": True, "what": "资料库里多了一集"}}
    page.evaluate("document.dispatchEvent(new Event('visibilitychange')); 0")
    try:
        page.wait_for_selector("#updateBtn:not(.idle)", timeout=3000)
        lit = "资料库里多了一集" in (page.get_attribute("#updateBtn", "title") or "")
    except Exception:  # noqa: BLE001
        lit = False
    state["answer"] = {"version": None, "copy": "hosted", "hosted": True, "failed": None,
                       "update": {"waiting": False, "what": ""}}
    page.reload()
    page.wait_for_function("document.getElementById('title').textContent === 'Coffee'")
    page.wait_for_timeout(400)
    online_hidden = page.is_hidden("#updateBtn")
    online_quit_hidden = page.is_hidden("#quitBtn")
    page.unroute("**/api/version")
    check("A80 体验版的网站：资料库照常、右上角「更新」没有新版本灰着、钉了新版本亮起来；线上的网站没有「更新」",
          sidebar and grey and lit and online_hidden,
          f"侧边栏 {sidebar}、灰 {grey}、亮 {lit}、线上没有 {online_hidden}")
    check("A104 体验版的网站右上角有「退出」，线上的网站没有它", quit_shown and online_quit_hidden,
          f"体验版有 {quit_shown}、线上没有 {online_quit_hidden}")
    check("体验版这一段页面没有报错", not errors, "; ".join(errors[:2]))


def main() -> int:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1600, "height": 900})
        # 这套测的是资料库/登录/上传/换版本，不是节目卡（SPEC-011）：公共课 DAY1 两张卡都当过过
        page.add_init_script("try { localStorage.setItem('listening:DAY1:warmup-done', '1');"
                             " localStorage.setItem('listening:DAY1:listen-intro-done', '1'); } catch (e) {}")
        try:
            run(page)
        finally:
            browser.close()
            server.shutdown()
            server.server_close()
            shutil.rmtree(tmp, ignore_errors=True)
    print(f"\n通过 {len(passes)} 项，未通过 {len(failures)} 项")
    if failures:
        print("未通过：" + "、".join(failures))
        return 1
    stable_copy.record_test_pass(ROOT, len(passes), stable_copy.SITE_TESTED)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
