"""体验版和开发版（specs/SPEC-008-stable-and-dev.md）的自动检查。

在临时目录里造一个真的 git 仓库（放真的 pipeline/serve.py、pipeline/stable_copy.py、pipeline/accounts.py、
start-trial.bat、.gitignore），在它旁边建真的体验版，真的切版本、真的起网站（对外模式）、
真的走一遍「点更新 → 服务停 → 换版本 → 起回来」。只有网页三个文件、课程文件是小样子（服务要取得到，内容无所谓）。
v3 起还走桌面图标那条路：照双击图标的方式（资源管理器那条路起 pythonw）真的起一遍，看这一整棵进程树上
有没有看得见的窗口、运行记录里有没有字，再点「退出」看它收不收摊。对话框换成记下来的桩——不在他屏幕上弹东西。
还查服务起来先清账（上一份服务备到一半停了，卡住的材料改成没备成、没死的备课子进程收掉），和带着请求体的请求被拒时
那句回绝送得到。
不碰这台电脑上真的体验版、桌面和 8790 端口。

跑法：<pywork python> tests/test_stable_copy.py   （约一分钟，不连网）
用例名开头是规格里的验收编号（A40 起）；tests/test_docs.py 核对两边对得上。
只能在这台 Windows 上跑（锁、进程表、快捷方式都是 Windows 的东西）。
"""

import ctypes
import json
import os
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from ctypes import wintypes
from pathlib import Path

REAL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REAL / "pipeline"))
import draw_shortcut_icon as icon  # noqa: E402
import serve as serve_mod  # noqa: E402
import stable_copy as sc  # noqa: E402
import accounts as accounts_mod  # noqa: E402
from PIL import Image, ImageChops, ImageStat  # noqa: E402

LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))
PYTHONW = str(Path(sys.executable).with_name("pythonw.exe"))   # 桌面图标指的就是它
STAGE = "261102204500-a1b2c3"   # 上传材料的材料号长这样：上传时刻 12 位＋6 位十六进制
failures: list[str] = []
passes: list[str] = []

# ---------- 看进程和窗口（只用 Windows 自己的接口，不加别的包） ----------

K32 = ctypes.WinDLL("kernel32", use_last_error=True)
U32 = ctypes.WinDLL("user32", use_last_error=True)


class _ProcessEntry(ctypes.Structure):
    """Windows 的 PROCESSENTRY32W：Process32FirstW / NextW 每次填一份。"""
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD), ("szExeFile", wintypes.WCHAR * 260)]


K32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
K32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
K32.CloseHandle.argtypes = [wintypes.HANDLE]
for _step in (K32.Process32FirstW, K32.Process32NextW):
    _step.argtypes = [wintypes.HANDLE, ctypes.POINTER(_ProcessEntry)]
    _step.restype = wintypes.BOOL
U32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
U32.IsWindowVisible.argtypes = [wintypes.HWND]
K32.OpenProcess.restype = wintypes.HANDLE
K32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
K32.WaitForSingleObject.restype = wintypes.DWORD
K32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
_ENUM = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
U32.EnumWindows.argtypes = [_ENUM, wintypes.LPARAM]


def process_table() -> dict[int, tuple[int, str]]:
    """这张桌上现在活着的进程：进程号 → (它爹的进程号, 程序名)。"""
    table, entry = {}, _ProcessEntry()
    entry.dwSize = ctypes.sizeof(_ProcessEntry)
    snap = K32.CreateToolhelp32Snapshot(2, 0)       # 2 = 只看进程
    try:
        more = K32.Process32FirstW(snap, ctypes.byref(entry))
        while more:
            table[entry.th32ProcessID] = (entry.th32ParentProcessID, entry.szExeFile)
            more = K32.Process32NextW(snap, ctypes.byref(entry))
    finally:
        K32.CloseHandle(snap)
    return table


def family(pid: int | None) -> set[int]:
    """这个进程和它的子子孙孙里现在还活着的。爹死了，儿子记的爹的号不变，所以从早就退了的最外层往下找也找得到整棵树。"""
    if not pid:
        return set()
    table, out = process_table(), {pid}
    while True:
        more = {p for p, (parent, _) in table.items() if parent in out} - out
        if not more:
            return out & set(table)
        out |= more


def alive(pid: int | None) -> bool:
    """这个进程号的进程还在不在（退了、或者从来没起过，都是不在）。"""
    if not pid:
        return False
    handle = K32.OpenProcess(0x00100000, False, pid)     # SYNCHRONIZE：只为了问它退了没有
    if not handle:
        return False
    try:
        return K32.WaitForSingleObject(handle, 0) == 0x102   # WAIT_TIMEOUT：还没退
    finally:
        K32.CloseHandle(handle)


def visible_windows(pids: set[int]) -> list[int]:
    """这些进程名下看得见的窗口（屏幕上的、任务栏上的都算）。"""
    found: list[int] = []

    def visit(hwnd, _):
        owner = wintypes.DWORD()
        U32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value in pids and U32.IsWindowVisible(hwnd):
            found.append(hwnd)
        return True

    U32.EnumWindows(_ENUM(visit), 0)
    return found


def detector_sees_windows() -> bool:
    """先证明这双眼睛看得见窗口，不然「没有看得见的窗口」是瞎说的：起一个自己的进程，让它在屏幕外
    （-4000, -4000）开一个 1×1 的小窗——不在任务栏里、不抢焦点，他什么也看不到——这双眼睛得找得到它。"""
    source = ("import ctypes, time\n"
              "u = ctypes.windll.user32\n"
              "u.CreateWindowExW.argtypes = [ctypes.c_ulong, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_ulong,\n"
              "    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p,\n"
              "    ctypes.c_void_p, ctypes.c_void_p]\n"
              "u.CreateWindowExW(0x08000080, 'STATIC', 'lm-window-probe', 0x90000000, -4000, -4000, 1, 1, None, None, None, None)\n"
              "time.sleep(2.5)\n")       # 0x08000080 = 工具窗、不激活；0x90000000 = 弹出式、看得见
    proc = subprocess.Popen([PYTHONW, "-c", source])
    try:
        return bool(wait_until(lambda: visible_windows(family(proc.pid)), 2))
    finally:
        proc.wait(timeout=10)


def click_icon(stable: Path, port: int) -> None:
    """像双击桌面图标那样起一份：走资源管理器那条路（ShellExecute）起 pythonw——不给它窗口，也不给它输出口，
    和图标真被双击时一模一样。不开浏览器。"""
    os.startfile(PYTHONW, arguments=f'"{stable / "pipeline" / "stable_copy.py"}" run --port {port} --no-browser',
                 cwd=str(stable))


def launcher_pid(stable: Path) -> int | None:
    return (sc.read_json(stable / sc.RUN_LOCK) or {}).get("pid")


def wait_until(test, seconds: float):
    """等到 test() 给出真值，回它给的值；超时回它最后一次给的值。"""
    deadline = time.time() + seconds
    while True:
        got = test()
        if got or time.time() > deadline:
            return got
        time.sleep(0.15)


def call(port: int, path: str, body: bytes = b"", cookie: str = "", headers: dict | None = None):
    """对一个测试里的网站发请求，回（状态码, 回的话, 发来的 cookie）。网站没应答（服务停了、卡住了）回 0：
    检查接着往下走、照实报未通过——崩掉的话，后面每一条都看不到了。"""
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=body, method="POST")
    for k, v in {"Content-Type": "application/json", **({"Cookie": cookie} if cookie else {}), **(headers or {})}.items():
        req.add_header(k, v)
    try:
        with LOCAL.open(req, timeout=10) as r:
            return r.status, r.read().decode("utf-8"), (r.headers.get("Set-Cookie") or "").split(";")[0]
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8"), ""
    except OSError:
        return 0, "{}", ""


def json_call(port: int, path: str, data=None, cookie: str = "", headers: dict | None = None):
    status, text, set_cookie = call(port, path, data if isinstance(data, bytes) else json.dumps(data or {}).encode("utf-8"),
                                    cookie, headers)
    try:
        return status, json.loads(text or "{}"), set_cookie
    except ValueError:
        return status, {}, set_cookie


def materials_of(port: int, cookie: str) -> list:
    """这位账号资料库里还没变成课的材料（带状态）。"""
    req = urllib.request.Request(f"http://127.0.0.1:{port}/api/library")
    req.add_header("Cookie", cookie)
    with LOCAL.open(req, timeout=5) as r:
        return json.loads(r.read().decode("utf-8")).get("materials") or []


def materials_if_up(port: int, cookie: str):
    """同上；服务已经停了（问不到）回 None。要停服务的接口在备课时没拒绝的话，服务会在备课中途停掉——
    检查要接着往下走、照实报未通过，不是在这里崩掉（后面的检查就都看不到了）。"""
    try:
        return materials_of(port, cookie)
    except OSError:
        return None


def library_of(port: int, cookie: str) -> dict:
    """这位账号看得到的资料库（材料和课）。"""
    req = urllib.request.Request(f"http://127.0.0.1:{port}/api/library")
    req.add_header("Cookie", cookie)
    try:
        with LOCAL.open(req, timeout=5) as r:
            return json.loads(r.read().decode("utf-8"))
    except OSError:
        return {}


def posted(port: int, path: str) -> int:
    """点一下这个接口，回状态码；服务已经停了回 0。"""
    try:
        return json_call(port, path)[0]
    except OSError:
        return 0


def check(name: str, ok: bool, detail: str = "") -> None:
    (passes if ok else failures).append(name)
    print(f"  {'通过' if ok else '未通过'}　{name}" + (f"　{detail}" if detail else ""))


def git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(root), "-c", "user.name=test", "-c", "user.email=test@example.com", *args],
                   check=True, capture_output=True)


def tested_both(root: Path) -> None:
    """当作 tests/test_player.py 和 tests/test_hosted_frontend.py 对这一版都全过了。"""
    sc.record_test_pass(root, 1)
    sc.record_test_pass(root, 1, sc.SITE_TESTED)


def commit(root: Path, message: str, tested: bool = True) -> str:
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", message)
    if tested:
        tested_both(root)
    return sc.must_head(root)


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def cache(root: Path) -> dict:
    return sc.read_json(root / "lessons" / "L1" / "explain_cache.json") or {}


def add_to_cache(root: Path, key: str, zh: str) -> None:
    write(root / "lessons" / "L1" / "explain_cache.json", json.dumps({**cache(root), key: {"zh": zh}}, ensure_ascii=False))


def sentences(*texts: str) -> str:
    return json.dumps({"sentences": [{"id": k + 1, "text": t} for k, t in enumerate(texts)]})


def get(port: int, path: str):
    try:
        with LOCAL.open(f"http://127.0.0.1:{port}{path}", timeout=2) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8") or "{}")


def post(port: int, path: str, headers: dict | None = None) -> int:
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=b"{}", method="POST")
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with LOCAL.open(req, timeout=5) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


def wait_answer(port: int, seconds: float = 20):
    deadline = time.time() + seconds
    while time.time() < deadline:
        answer = sc.ask_version(port)
        if answer:
            return answer
        time.sleep(0.2)
    return None


def lessons_on(port: int) -> list[str]:
    _, data = get(port, "/api/library")
    return sorted(x.get("lesson") for x in (data or {}).get("lessons") or [])


def site(root: Path, *extra: str) -> tuple[subprocess.Popen, int]:
    """在这份代码里起网站（对外模式），端口随便挑一个空的。"""
    port = sc.free_port()
    proc = subprocess.Popen([sys.executable, str(root / "pipeline" / "serve.py"), "--hosted", "--port", str(port), *extra],
                            cwd=root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return proc, port


def boot_site(boot: Path, config: dict) -> tuple[subprocess.Popen, int]:
    """在另一个进程里真起一份网站（对外模式），配置从命令行给——serve.py --hosted 只认仓库根那份配置，
    考卷里要另指数据目录和备课台。它起来以后把自己的端口单独印成一行（前面可能先说清账的话）。回 (进程, 端口)。"""
    proc = subprocess.Popen([sys.executable, str(boot), str(REAL / "pipeline"), json.dumps(config, default=str)], cwd=REAL,
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    port = 0
    for line in proc.stdout:                       # 读到文件末尾还没有端口那一行：它没起来
        if line.strip().isdigit():
            port = int(line)
            break
    if not port:
        proc.kill()
        proc.wait(timeout=10)
        raise RuntimeError("网站在另一个进程里没起来（没印出端口）")
    return proc, port


def make_repo(tmp: Path) -> Path:
    dev = tmp / "Proj"
    for name in ("serve.py", "stable_copy.py", "accounts.py", "slicing/revision.py"):
        write(dev / "pipeline" / name, (REAL / "pipeline" / name).read_text(encoding="utf-8"))
    for name in (".gitignore", "start-trial.bat"):
        (dev / name).write_bytes((REAL / name).read_bytes())
    for name in ("index.html", "app.js", "style.css"):
        write(dev / "web" / name, f"<!-- {name} -->")
    (dev / "web" / "art").mkdir(parents=True)
    shutil.copyfile(REAL / sc.ICON, dev / sc.ICON)      # 桌面图标的图案：放图标那一步要它真的在
    write(dev / "tests" / "test_player.py", "# 小样子")
    write(dev / "lessons" / "L1" / "lesson.json", sentences("Hello.", "Bye."))
    write(dev / "lessons" / "L1" / "explain_cache.json", json.dumps({"1:0": {"zh": "你好"}}, ensure_ascii=False))
    subprocess.run(["git", "init", "-q", str(dev)], check=True)
    commit(dev, "第一版")
    sc.setup(dev)
    return dev


def stop_strays(folder: Path) -> None:
    """保险：这份检查收尾时，把它临时目录里起的进程都收掉。掐掉启动器，它下面的网站不会跟着走（Windows），
    留在后台一直开到关电脑——2026-12-10 收尾时发现攒了八个。按命令行里带不带这个临时目录的路径来认，别的进程不碰。"""
    sc.run_powershell("$needle = '" + str(folder).replace("'", "''") + "'\n"
                      "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -and $_.CommandLine.Contains($needle) } | "
                      "ForEach-Object { Stop-Process -Id $_.ProcessId -ErrorAction SilentlyContinue }\n")


def wipe(folder: Path) -> None:
    """删掉临时目录。git 把自己的对象文件设成只读，Windows 上普通的 rmtree 碰到就跳过、不吭声——每跑一次在 Temp 里
    留一个目录（2026-12-10 收尾时数到 15 个）。所以先把只读去掉再删，删不掉要报出来，不许悄悄留。"""
    def loosen(func, path, _exc):
        os.chmod(path, stat.S_IWRITE)
        func(path)
    shutil.rmtree(folder, onexc=loosen)


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="lm-stable-test-"))
    try:
        run(tmp)
    finally:
        stop_strays(tmp)      # 先收进程再删目录：进程占着的文件删不掉，留着它就一直开到关电脑
        wipe(tmp)
    print(f"\n通过 {len(passes)} 项，未通过 {len(failures)} 项")
    if failures:
        print("未通过：" + "、".join(failures))
    return 1 if failures else 0


def run(tmp: Path) -> None:
    print("\n【建体验版、入口、端口】")
    dev = make_repo(tmp)
    stable = sc.beside(dev)
    c1 = sc.must_head(dev)
    config = sc.read_json(stable / sc.SITE_CONFIG) or {}
    check("建体验版：在开发版旁边、有标记、停在测过的那一版；自带网站配置（8790、只在本机、公共课是仓库里的课）和数据目录",
          stable.parent == dev.parent and sc.is_stable(stable) and sc.head(stable) == c1 and not sc.is_stable(dev)
          and config.get("port") == sc.PORT == 8790 and config.get("bind") == "127.0.0.1"
          and config.get("shared_root") == "." and (stable / sc.DATA_DIR).is_dir(), json.dumps(config, ensure_ascii=False)[:80])

    bat = (REAL / "start-trial.bat").read_bytes()
    lines = bat.decode("ascii", errors="replace").splitlines()
    runs = [x for x in lines if not x.lstrip().lower().startswith("rem") and ("stable_copy.py" in x or "call " in x)]
    check("A41 start-trial.bat 是纯英文字符；转去体验版、起网站那两行都在同一行里退出；名字和代码里写的一样",
          all(b < 128 for b in bat) and len(runs) == 2 and all(x.rstrip().endswith("& exit /b") for x in runs)
          and f"%NAME%{sc.SUFFIX}\\{sc.MARKER}" in bat.decode("ascii") and "start-trial.bat" in bat.decode("ascii"),
          " | ".join(x.strip()[:60] for x in runs))

    a, b = sc.page_url(), (time.sleep(0.01), sc.page_url())[1]
    check("A42 双击打开的地址每次不一样，都是 localhost:8790（登录和学习记录按这个地址存）",
          a != b and a.startswith("http://localhost:8790/web/") and b.startswith("http://localhost:8790/web/"), f"{a}  {b}")

    refused = subprocess.run([sys.executable, str(dev / "pipeline" / "serve.py"), "8790"], capture_output=True,
                             text=True, encoding="utf-8", timeout=20)
    check("A43 开发版拿 8790 起服务被拒（看网站用 8791、看播放器用 8766）；体验版拿 8790 可以",
          refused.returncode == 2 and "8791" in refused.stdout and "8766" in refused.stdout
          and sc.port_refusal(dev, sc.DEV_SITE_PORT) is None and sc.port_refusal(dev, sc.DEV_PORT) is None
          and sc.port_refusal(stable, sc.PORT) is None, refused.stdout.strip()[:60])

    print("\n【钉版本】")
    write(dev / "web" / "app.js", "// 多了一个按钮")
    write(dev / "lessons" / "L2" / "lesson.json", sentences("A new lesson."))   # 这一版加了一节课（A81）
    commit(dev, "第二版", tested=False)
    for done in (sc.TESTED, sc.SITE_TESTED):
        (dev / done).unlink(missing_ok=True)
    refusals = []

    def try_invite(label: str, what: str = "多了一个按钮") -> None:
        try:
            sc.invite(what, dev)
        except sc.Refused as e:
            refusals.append((label, str(e)))

    try_invite("两份测试都没跑过")
    sc.record_test_pass(dev, 1)                     # 只跑了播放器那份
    try_invite("网站那份没跑过")
    sc.record_test_pass(dev, 1, sc.SITE_TESTED)
    write(dev / "web" / "style.css", "/* 测完又改了一笔 */")
    c2b = commit(dev, "测完又改了一笔", tested=False)
    try_invite("测的是别的代码")
    tested_both(dev)
    for what in ("修了 3fa9c21 那个问题", "SPEC-008 R5 做完了", ""):
        try_invite(what or "空的", what)
    check("A44 没跑过测试、只跑了播放器那份没跑网站那份、测的是别的代码、那句话里有提交号规格号或者是空的，都拒绝钉",
          len(refusals) == 6 and not (stable / sc.INVITE).exists()
          and "还没有全过" in refusals[0][1] and "test_hosted_frontend" in refusals[1][1]
          and "web/style.css" in refusals[2][1],
          "；".join(f"{k}→{v[:24]}" for k, v in refusals))
    pinned = sc.invite("多了一个按钮", dev)

    print("\n【体验版被改过】")
    add_to_cache(stable, "2:0", "体验版里查过的")
    write(stable / "lessons" / "L1" / "tts" / "bailian_emily" / "bye_now.mp3", "ID3")
    write(stable / "materials" / STAGE / "audio.mp3", "ID3")          # 上传材料点了备课，备课台还在
    write(stable / "lessons" / STAGE / "asr_raw.json", "{}")
    write(stable / sc.DATA_DIR / "accounts.json", json.dumps({"owner@example.com": {}}))   # 体验版里注册的账号
    runtime_only = sc.hand_changes(stable)
    write(stable / "web" / "index.html", "<!-- 有人手改了 -->")
    changed = sc.hand_changes(stable)
    ok = sc.apply_update(stable, check_running=False)
    said = (sc.read_json(stable / sc.OUTCOME) or {}).get("said", "")
    listed = any("web/index.html" in x for x in sc.status(dev))
    check("A40 体验版里有文件被改过：换版本拒绝、一个文件都不动、status 说出是哪个；"
          "体验版用出来的数据（讲解、朗读、备课台、账号）不算改过",
          runtime_only == [] and changed == ["web/index.html"] and not ok and sc.head(stable) == c1
          and "有人手改了" in (stable / "web" / "index.html").read_text(encoding="utf-8") and listed
          and "被改过" in said, f"{said}；用出来的数据被当成改过：{runtime_only}")
    git(stable, "checkout", "--", "web/index.html")

    print("\n【点「更新」：真起网站】")
    plain, port = site(stable)
    try:
        before = wait_answer(port) or {}
        code = post(port, "/api/update")
        time.sleep(0.5)
        alive = plain.poll() is None
    finally:
        plain.terminate()
        plain.wait(10)
    managed, port = site(stable, "--managed")
    try:
        _, answer = get(port, "/api/version") if wait_answer(port) else (0, {})
        accepted = post(port, "/api/update")
        exit_code = managed.wait(10)
    finally:
        if managed.poll() is None:
            managed.kill()
    raw = json.dumps(answer)
    check("A46 真起体验版的网站：报体验版、是网站；双击起的（有人负责拉起来）才亮「更新」，点了回 202、服务以退出码 7 停下；"
          "不是双击起的不亮、点了拒绝、服务照跑；回答里没有钉住的那个提交",
          before.get("copy") == "stable" and before.get("hosted") is True
          and not before.get("update", {}).get("waiting") and code == 409 and alive
          and answer.get("update") == {"waiting": True, "what": "多了一个按钮"} and accepted == 202
          and exit_code == sc.EXIT_UPDATE and pinned[:7] not in raw and answer.get("version") == c1,
          f"拒绝 {code}；亮 {answer.get('update')}；点了 {accepted}；退出码 {exit_code}")

    write(dev / sc.SITE_CONFIG, json.dumps({"invite": "x", "data_dir": sc.DATA_DIR, "shared_root": "."}))
    online, port = site(dev)   # 目录里没有体验版标记——和线上一样
    try:
        _, online_answer = get(port, "/api/version") if wait_answer(port) else (0, {})
        online_update = post(port, "/api/update")
        online_quit = post(port, "/api/quit")
    finally:
        online.terminate()
        online.wait(10)
    check("A82 线上（目录里没有体验版标记）：服务报 hosted、没有「更新」，点「更新」和「退出」的接口都是 404",
          online_answer.get("copy") == "hosted" and online_answer.get("hosted") is True
          and not online_answer.get("update", {}).get("waiting") and online_update == 404 and online_quit == 404,
          f"报 {online_answer.get('copy')}；点更新 {online_update}；点退出 {online_quit}")

    print("\n【换版本：去的是钉住的那一版，课跟着版本走，用出来的数据留下】")
    write(dev / "web" / "app.js", "// 第三版，做了一半")
    commit(dev, "第三版")
    port = sc.free_port()
    loop = subprocess.Popen([sys.executable, str(stable / "pipeline" / "stable_copy.py"), "run", "--port", str(port),
                             "--no-browser"], cwd=stable, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        first = (wait_answer(port) or {}).get("version")
        lessons_before = lessons_on(port)
        clicked = post(port, "/api/update")
        deadline, back = time.time() + 60, None
        while time.time() < deadline:
            answer = sc.ask_version(port)
            if answer and answer.get("version") != first:
                back = answer
                break
            time.sleep(0.3)
        lessons_after = lessons_on(port) if back else []
    finally:
        try:
            post(port, "/api/quit")     # 让启动循环自己收摊（它认退出码 8）：掐掉启动器，它下面的网站不会跟着走
        except OSError:
            pass
        try:
            loop.wait(15)
        except subprocess.TimeoutExpired:
            loop.kill()
            loop.wait(10)
    check("A45 钉完又提交了一笔（做了一半），点更新换过去的仍是钉住的那一版；启动循环把网站起回来了，「更新」灰回去",
          first == c1 and clicked == 202 and back is not None and back.get("version") == pinned == c2b
          and sc.head(stable) == c2b and not back.get("update", {}).get("waiting"),
          f"回来后报的 {str((back or {}).get('version'))[:7]}，钉的 {pinned[:7]}")
    check("A81 体验版网站的公共课就是这一版仓库里的课：新版本加的那节，点了更新才出现在资料库里",
          lessons_before == ["L1"] and lessons_after == ["L1", "L2"], f"换前 {lessons_before}，换后 {lessons_after}")
    kept = cache(stable)
    check("A48 体验版里查过的讲解、现读的朗读、备课台、账号数据换完都还在",
          kept.get("2:0", {}).get("zh") == "体验版里查过的"
          and (stable / "lessons" / "L1" / "tts" / "bailian_emily" / "bye_now.mp3").exists()
          and (stable / "materials" / STAGE / "audio.mp3").exists()
          and "owner@example.com" in (sc.read_json(stable / sc.DATA_DIR / "accounts.json") or {}),
          f"讲解 {sorted(kept)}")
    outcome = sc.read_json(stable / sc.OUTCOME) or {}
    check("换好之后留下一句「已经换好了：……」", outcome.get("ok") is True and outcome.get("said") == "已经换好了：多了一个按钮",
          outcome.get("said", ""))

    print("\n【换版本失败，退回原来那一版】")
    write(dev / "pipeline" / "serve.py", "这一行不是 Python\n")
    commit(dev, "服务起不来的一版")
    sc.invite("一个起不来的版本", dev)
    add_to_cache(stable, "2:1", "又查了一个")
    before_bytes = (stable / "lessons" / "L1" / "explain_cache.json").read_bytes()
    ok = sc.apply_update(stable, check_running=False)
    outcome = sc.read_json(stable / sc.OUTCOME) or {}
    check("A47 新版本的网站起不来：退回原来那一版，用出来的数据原样，留下一句人话",
          not ok and sc.head(stable) == c2b and sc.hand_changes(stable) == []
          and (stable / "lessons" / "L1" / "explain_cache.json").read_bytes() == before_bytes
          and outcome.get("ok") is False and "还是原来那一版" in outcome.get("said", ""), outcome.get("said", ""))
    write(dev / "pipeline" / "serve.py", (REAL / "pipeline" / "serve.py").read_text(encoding="utf-8"))

    print("\n【什么时候不留查过的讲解】")
    # 讲解缓存 2026-11-03 起不进仓库（fcced66，.gitignore 挡着）：它是运行时状态，开发版查过的不随版本走；
    # 体验版自己查过的换版本时留下，除非那一集的句子改了——讲解按句子编号存，对不上就删掉按新的重查。
    write(dev / "lessons" / "L1" / "lesson.json", sentences("Hello.", "Goodbye, everyone."))
    c6 = commit(dev, "改了第二句")
    sc.invite("第二句切得更准了", dev)
    sc.apply_update(stable, check_running=False)
    check("A49 改了那一集的句子，那一集查过的讲解不留，按新的重查",
          sc.head(stable) == c6 and "2:0" not in cache(stable),
          f"改句子后 {sorted(cache(stable))}")

    print("\n【退回上一版】")
    before = sc.head(stable)
    back_to = sc.rollback(dev)
    invite = sc.read_json(stable / sc.INVITE) or {}
    sc.apply_update(stable, check_running=False)
    check("A50 rollback 把上一版钉回去，换过去就回到上一版",
          back_to != before and invite.get("what") == "退回上一版" and sc.head(stable) == back_to,
          f"{before[:7]} → {str(sc.head(stable))[:7]}")

    print("\n【换了图标的文件】")
    told: list[str] = []
    real_tell = sc.icons_changed
    sc.icons_changed = lambda: told.append(sc.head(stable))       # 不真去叫：那会让整台电脑桌面和任务栏的图标闪一下
    try:
        icon_kept = (dev / sc.ICON).read_bytes()
        write(dev / "web" / "app.js", "// 图标没变的一版")
        commit(dev, "图标没变的一版")
        sc.invite("图标没变的一版", dev)
        sc.apply_update(stable, check_running=False)
        icon.draw(256).save(dev / sc.ICON, format="ICO")          # 图标换了图案
        redrawn = commit(dev, "图标换了")
        sc.invite("图标换了", dev)
        sc.apply_update(stable, check_running=False)
        (dev / sc.ICON).write_bytes(icon_kept)                    # 又换回去：也算换了
        commit(dev, "图标换回来了")
        sc.invite("图标换回来了", dev)
        sc.apply_update(stable, check_running=False)
    finally:
        sc.icons_changed = real_tell
    check("A108 换版本换了图标的文件，才叫资源管理器把它存的图标作废重读（不叫的话桌面上还是旧图）；图标没变的那次不叫",
          len(told) == 2 and told[0] == redrawn, f"叫了 {len(told)} 次：{[t[:7] for t in told]}")

    print("\n【图标文件】")
    icon_file(tmp)
    icon_path(tmp, dev, stable, online_quit)


def icon_file(tmp: Path) -> None:
    """图标文件本身（查的是仓库里那一份，临时目录只用来放一个指着的快捷方式）。桌面显示的那一档得有原图——owner 的
    屏幕 200% 缩放，桌面图标是 96 像素；耳机得让开 Windows 盖在快捷方式左下角的小箭头（横 0–41%、竖 59–100%，
    量法在 pipeline/draw_shortcut_icon.py 里）；文件得就是生成脚本现在画出来的——脚本改了没重跑、或者反过来，
    都在这里露出来。最后让系统照画桌面的取法真取一遍：画出来的得是文件里那一档原图，只多了左下角的箭头。"""
    with Image.open(REAL / sc.ICON) as ico:
        have = sorted(w for w, _ in ico.ico.sizes())
        stored = {w: ico.ico.getimage((w, w)).convert("RGBA") for w in have}
    drawn = dict(icon.frames())
    drift = max((sum(ImageStat.Stat(ImageChops.difference(stored[s], drawn[s])).mean) / 4
                 for s in have if s in drawn), default=255.0)
    amber = lambda px: px[3] > 64 and px[0] > 200 and px[1] > 120 and px[2] < 140
    under_arrow = (sum(1 for y in range(57, 96) for x in range(40) if amber(stored[96].load()[x, y]))
                   if 96 in stored else -1)
    view = icon.shell_view(icon.link_to(REAL / sc.ICON, tmp))
    desk = max(s for s in view if s <= 96)              # 桌面用的那一档（200% 的屏上是 96）
    box = ImageChops.difference(stored[desk], view[desk]).getbbox() if desk in stored else None
    wrong = []
    if have != sorted(icon.SIZES):
        wrong.append(f"文件里的档是 {have}")
    if drift >= 1:
        wrong.append(f"和脚本画的平均差 {drift:.2f}")
    if under_arrow != 0:
        wrong.append(f"箭头那块里有 {under_arrow} 个耳机的像素")
    if desk not in stored:
        wrong.append(f"桌面用 {desk} 像素，文件里没有这一档原图")
    elif box and (box[2] > desk * 0.45 or box[1] < desk * 0.55):
        wrong.append(f"系统画出来的和文件里那一档差在 {box}，不只是左下角的箭头")
    check("A107 图标文件：十一档尺寸都在（桌面显示的 96 像素那一档是照原样画的）、耳机让开了 Windows 盖在快捷方式左下角的"
          "小箭头、和生成脚本现在画出来的一样；让系统照画桌面的取法取一遍，画出来的是那一档原图、只多了小箭头",
          not wrong, "；".join(wrong))


def icon_path(tmp: Path, dev: Path, stable: Path, online_quit: int) -> None:
    """桌面图标这条路（SPEC-008 v3，R2、R13 到 R15）：真起、只开一份、退出、放图标、出错不悄悄死掉。"""
    print("\n【桌面图标这条路：照双击图标的方式真起一遍】")
    log_file, lock_file = stable / sc.RUN_LOG, stable / sc.RUN_LOCK
    log_file.unlink(missing_ok=True)
    lock_file.unlink(missing_ok=True)
    port = sc.free_port()
    text_of = lambda: log_file.read_text(encoding="utf-8") if log_file.is_file() else ""
    sees = detector_sees_windows()                 # 先证明下面这双眼睛看得见窗口，不然「没有窗口」是瞎说的
    click_icon(stable, port)                       # 第一下双击
    launcher = wait_until(lambda: launcher_pid(stable), 30)
    stray, answer = [], None
    deadline = time.time() + 40
    while time.time() < deadline and not answer:
        stray += visible_windows(family(launcher))
        answer = sc.ask_version(port)
    time.sleep(1.0)                                # 网站站起来时调的那一下 git 也过去了
    stray += visible_windows(family(launcher))
    running, table, log = family(launcher), process_table(), text_of()
    pythons = sum(table.get(p, (0, ""))[1].lower() == "python.exe" for p in running)
    check("A97 照双击图标的方式真起一遍（pythonw，不开浏览器）：网站报体验版；启动器和网站说的话都在运行记录里；"
          "从起到应答，这一整棵进程树上没有看得见的窗口；树上干活的只有启动器和网站两个 python",
          sees and bool(launcher) and (answer or {}).get("copy") == "stable" and not stray and pythons == 2
          and "这是体验版" in log and "网站已起" in log,
          f"眼睛看得见窗口 {sees}；报 {(answer or {}).get('copy')}；看见的窗口 {len(stray)} 个；"
          f"树上 {len(running)} 个进程、python {pythons} 个；运行记录 {len(log)} 字")

    click_icon(stable, port)                       # 开着的时候又双击了一下
    outer, said, deadline = None, False, time.time() + 20   # 盯着进程表：把第二份的最外一层（pythonw，爹是这份检查）抓住
    while time.time() < deadline and not said:
        outers = {p for p, (parent, name) in process_table().items()
                  if parent == os.getpid() and name.lower() == "pythonw.exe"}
        outer = outer or (outers and sorted(outers)[0])
        said = "网站已经开着" in text_of()
    left = wait_until(lambda: bool(outer) and not family(outer), 20)   # 它转完就退，退了就别留着
    check("A98 开着的时候再双击一下：只说一句「网站已经开着」，不再起一份——网站还是原来那些进程，多出来的那一份转完就走",
          said and bool(outer) and bool(left) and sc.ask_version(port) is not None
          and launcher_pid(stable) == launcher and family(launcher) == running,
          f"说了 {said}；抓到多出来的那份 {bool(outer)}；它走了 {bool(left)}；"
          f"锁还在原来那份手里 {launcher_pid(stable) == launcher}；进程树没变 {family(launcher) == running}")

    code = post(port, "/api/quit")                 # 页面上那颗「退出」：启动循环认出退出码 8，不再拉起来
    gone = wait_until(lambda: not family(launcher), 20)
    held = sc.hold_lock(stable)
    freed = held is not None
    if held:
        held.close()
    lock_file.unlink(missing_ok=True)
    click_icon(stable, port)                       # 退了以后再双击，能重新起
    again = wait_until(lambda: launcher_pid(stable), 30)
    back = wait_until(lambda: sc.ask_version(port), 40)
    sc.stop(port)                                  # claude 换版本前用它关：和页面上那颗「退出」是同一件事
    stopped = wait_until(lambda: not family(again), 20)
    check("A100 点了「退出」：回 202，网站停下、启动循环跟着收摊、锁放开；之后再双击能重新起；"
          "stop 命令把开着的网站关掉，启动循环照样收摊",
          code == 202 and gone and freed and bool(again) and bool(back)
          and sc.ask_version(port) is None and stopped and "退出了" in text_of(),
          f"退出 {code}；收摊 {gone}；锁放开 {freed}；重新起 {bool(back)}；stop 后收摊 {stopped}")

    lock_file.unlink(missing_ok=True)
    mark, outers, up = len(text_of()), set(), None
    click_icon(stable, port)                      # 刚双击一下、还没起好，紧接着又双击一下
    click_icon(stable, port)
    deadline = time.time() + 20
    while time.time() < deadline:                 # 一边等它起好，一边盯着进程表把两份的最外层都抓住（它们只活一小会儿）
        outers |= {p for p, (parent, name) in process_table().items()
                   if parent == os.getpid() and name.lower() == "pythonw.exe"}
        up = sc.ask_version(port)
        if up and "网站已经开着" in text_of()[mark:]:
            break
    left = wait_until(lambda: sorted(len(family(o)) for o in outers) == [0, 3], 20)   # 一份带着网站留着，另一份走干净
    fresh = text_of()[mark:]
    check("A106 刚双击一下、还没起好又双击一下：后一份等前一份起好就走——最后留下的是一份启动器带着网站，"
          "运行记录里「网站已起」只出现一次、每行都完整",
          bool(up) and len(outers) == 2 and left and "网站已经开着" in fresh and fresh.count("网站已起") == 1
          and "网站已起：http://localhost:" in fresh,
          f"起来了 {bool(up)}；抓住最外层 {len(outers)} 份；一份留一份走 {left}；"
          f"「网站已起」{fresh.count('网站已起')} 次、那行完整 {('网站已起：http://localhost:' in fresh)}")
    sc.stop(port)                                 # 收摊，别让它占着进下一段

    print("\n【退出接口：备课时拒绝、别的网站发来的不认】")
    fake = tmp / "slow_prep.py"                    # 假的备课：睡 4 秒再交一节课，够在它备课的时候点几下退出
    write(fake, "import json, sys, time\n"
                "from pathlib import Path\n"
                "mid, mr, lr = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])\n"
                "time.sleep(4)\n"
                "(lr / mid).mkdir(parents=True, exist_ok=True)\n"
                "(lr / mid / 'lesson.json').write_text(json.dumps({'title': 'slow', 'sentences': []}), encoding='utf-8')\n")
    real_root = serve_mod.ROOT
    serve_mod.ROOT = stable                        # 让这个服务把自己当成这份体验版：它认的是模块里的 ROOT
    server = serve_mod.make_server(port=0, hosted_config={
        "invite": "x", "data_dir": stable / sc.DATA_DIR, "prep_command": [sys.executable, str(fake)],
        "materials_root": tmp / "stage_materials", "lessons_root": tmp / "stage_lessons"})
    loop = threading.Thread(target=server.serve_forever, daemon=True)
    loop.start()
    q = server.server_address[1]
    other, own = {"Origin": "https://example.com"}, {"Origin": f"http://127.0.0.1:{q}"}
    try:
        _, _, cookie = json_call(q, "/api/register", {"email": "o@example.com", "password": "passwd123", "invite": "x"})
        _, up, _ = json_call(q, "/api/upload?filename=slow.mp3&title=slow", b"FAKE_AUDIO", cookie)
        json_call(q, "/api/prep", {"id": (up.get("material") or {}).get("id")}, cookie)
        prepping = wait_until(lambda: any(m.get("state") == "prepping" for m in materials_of(q, cookie)), 10)
        busy, busy_why, _ = json_call(q, "/api/quit", cookie=cookie)
        still = sc.ask_version(q)
        foreign_quit, foreign_why, _ = json_call(q, "/api/quit", headers=other)
        foreign_update, _, _ = json_call(q, "/api/update", headers=other)
        own_quit, _, _ = json_call(q, "/api/quit", headers=own)
        own_update, _, _ = json_call(q, "/api/update", headers=own)
        finished = wait_until(lambda: materials_if_up(q, cookie) == [], 40)
        time.sleep(0.3)                            # 备课线程把「做完了」记到队列上就在写完文件之后的一瞬
        quit = posted(q, "/api/quit")
        loop.join(20)
        exit_code, down = server.exit_code, sc.ask_version(q) is None
    finally:
        server.shutdown()
        server.server_close()
        serve_mod.ROOT = real_root
    check("A99 退出接口：体验版的网站正在备课时回 409、带着「正在备课」那句话、服务照跑；备完了回 202、服务以退出码 8 停下；"
          "带着别的网站的 Origin 去点退出、点更新都是 403、服务照跑，本站自己的 Origin 照常进得去；开发版和线上点它 404",
          prepping and busy == 409 and "备课" in (busy_why.get("error") or "") and still is not None
          and foreign_quit == 403 and foreign_update == 403 and own_quit == 409 and own_update == 409
          and finished and quit == 202 and exit_code == sc.EXIT_QUIT and down and not loop.is_alive()
          and online_quit == 404,
          f"备课中 {bool(prepping)}；退出 {busy}「{busy_why.get('error', '')}」；"
          f"别的网站来点 {foreign_quit}/{foreign_update}；本站来点 {own_quit}/{own_update}；备完后退 {quit}、退出码 {exit_code}")

    print("\n【更新接口：备课时拒绝】")
    invite_file = stable / sc.INVITE
    was_invite = invite_file.read_bytes() if invite_file.is_file() else None
    write(invite_file, json.dumps({"at": "now", "commit": "f" * 40, "what": "考卷里钉的一版"}))   # 钉的那一版不是现在这一版：「更新」亮着
    serve_mod.ROOT = stable
    server = serve_mod.make_server(port=0, managed=True, hosted_config={
        "invite": "x", "data_dir": stable / sc.DATA_DIR, "prep_command": [sys.executable, str(fake)],
        "materials_root": tmp / "stage_materials", "lessons_root": tmp / "stage_lessons"})
    loop = threading.Thread(target=server.serve_forever, daemon=True)
    loop.start()
    q = server.server_address[1]
    try:
        _, _, cookie = json_call(q, "/api/register", {"email": "p@example.com", "password": "passwd123", "invite": "x"})
        _, up, _ = json_call(q, "/api/upload?filename=slow.mp3&title=slow-again", b"FAKE_AUDIO", cookie)
        mid = (up.get("material") or {}).get("id")
        lit = ((get(q, "/api/version")[1] or {}).get("update") or {}).get("waiting")
        server.exit_code = sc.EXIT_UPDATE           # 装作「更新」刚点下去、服务还没停完
        early, early_why, _ = json_call(q, "/api/prep", {"id": mid}, cookie)
        server.exit_code = 0
        unqueued = server.prep_queue.unfinished_tasks == 0
        json_call(q, "/api/prep", {"id": mid}, cookie)
        prepping = wait_until(lambda: any(m.get("state") == "prepping" for m in materials_if_up(q, cookie) or []), 10)
        busy, busy_why, _ = json_call(q, "/api/update")
        still = sc.ask_version(q)
        finished = wait_until(lambda: materials_if_up(q, cookie) == [], 40)
        time.sleep(0.3)                            # 备课线程把「做完了」记到队列上就在写完文件之后的一瞬
        done = posted(q, "/api/update")
        loop.join(20)
        exit_code, down = server.exit_code, sc.ask_version(q) is None
    finally:
        server.shutdown()
        server.server_close()
        serve_mod.ROOT = real_root
        if was_invite is None:
            invite_file.unlink(missing_ok=True)
        else:
            invite_file.write_bytes(was_invite)
    check("A109 「更新」亮着的时候正在备课：点它回 409、带着「正在备课」那句话、服务照跑；备完了回 202、服务以退出码 7 停下。"
          "反过来，服务刚决定要停的那一小会儿点「备课」：回 409、不收进队列，这一集不会变成没人跑的「备课中」",
          lit is True and prepping and busy == 409 and "备课" in (busy_why.get("error") or "") and "更新" in (busy_why.get("error") or "")
          and still is not None and finished and done == 202 and exit_code == sc.EXIT_UPDATE and down and not loop.is_alive()
          and early == 409 and "备课" in (early_why.get("error") or "") and unqueued,
          f"亮着 {lit}；备课中 {bool(prepping)}；点更新 {busy}「{busy_why.get('error', '')}」；服务还在 {still is not None}；"
          f"备完 {bool(finished)}、点更新 {done}、退出码 {exit_code}；要停的时候点备课 {early}「{early_why.get('error', '')}」、没进队列 {unqueued}")

    print("\n【服务起来先清账：卡在「备课中」的材料】")
    settle = tmp / "settle"
    sdata, s_m, s_l = settle / "data", settle / "stage_materials", settle / "stage_lessons"
    sacc = accounts_mod.Accounts(sdata, invite_code="x")
    sacc.register("s@example.com", "passwd123", "x")
    sbase = sdata / sacc.account_id("s@example.com")

    def left_prepping(mid: str, title: str) -> Path:
        """放一份「上一份服务备到一半停了」留下的材料：状态停在备课中，备课台里留着半成品。"""
        mdir = sbase / "materials" / mid
        mdir.mkdir(parents=True)
        (mdir / "audio.mp3").write_bytes(b"FAKE_AUDIO")
        write(mdir / "meta.json", json.dumps({"id": mid, "title": title, "state": "prepping", "prepping_since": 1,
                                              "error": None, "lesson": None, "uploaded_at": 1}, ensure_ascii=False))
        write(s_m / mid / "half.json", "{")      # 备课台里的半成品：不许变成课，要拆掉
        write(s_l / mid / "lesson.json", json.dumps({"title": "半成品", "sentences": []}, ensure_ascii=False))
        return mdir

    def own_lessons(port: int, cookie: str) -> list:
        return [x.get("lesson") for x in library_of(port, cookie).get("lessons") or []]

    retry_mid, delete_mid = "261209210000-0000aa", "261209210001-0000bb"
    m_retry, m_delete = left_prepping(retry_mid, "被掐断的那一集"), left_prepping(delete_mid, "不要了的那一集")
    server = serve_mod.make_server(port=0, hosted_config={
        "invite": "x", "data_dir": sdata, "prep_command": [sys.executable, str(fake)],
        "materials_root": s_m, "lessons_root": s_l})
    loop = threading.Thread(target=server.serve_forever, daemon=True)
    loop.start()
    q = server.server_address[1]
    try:
        after = sc.read_json(m_retry / "meta.json") or {}
        _, _, scookie = json_call(q, "/api/login", {"email": "s@example.com", "password": "passwd123"})
        shown = next((m for m in library_of(q, scookie).get("materials") or [] if m.get("id") == retry_mid), {})
        retry = json_call(q, "/api/prep", {"id": retry_mid}, scookie)[0]
        delete = json_call(q, "/api/material/delete", {"id": delete_mid}, scookie)[0]
        became = wait_until(lambda: retry_mid in own_lessons(q, scookie), 20)
    finally:
        server.shutdown()
        server.server_close()
    check("A111 服务一起来先清账：上一份服务停在备课时留在「备课中」的材料改成「没备成」、写着「备课被中断了，点「重试」就好」，"
          "不再报已用时，备课台拆掉（半成品不会变成课）；从这以后点「备课」回 200、真的备成课，删除也回 200、材料没了",
          after.get("state") == "failed" and after.get("error") == serve_mod.PREP_INTERRUPTED
          and shown.get("state") == "failed" and "备课被中断了" in (shown.get("error") or "") and "prepping_for" not in shown
          and not (s_m / retry_mid).exists() and not (s_l / retry_mid).exists()
          and retry == 200 and became and delete == 200 and not m_delete.exists(),
          f"材料 {after.get('state')}「{after.get('error', '')}」；资料库里 {shown.get('state')}「{shown.get('error', '')}」、"
          f"已用时 {shown.get('prepping_for')}；台子拆了 {not (s_m / retry_mid).exists() and not (s_l / retry_mid).exists()}；"
          f"点备课 {retry}、备成课 {bool(became)}；删除 {delete}、材料没了 {not m_delete.exists()}")

    print("\n【服务被掐在备课时：下一份服务收掉没死的备课子进程】")
    boot = tmp / "boot_site.py"
    write(boot, "import json, sys\n"
                "sys.path.insert(0, sys.argv[1])\n"
                "import serve\n"
                "server = serve.make_server(port=0, hosted_config=json.loads(sys.argv[2]))\n"
                "print(server.server_address[1], flush=True)\n"
                "server.serve_forever()\n")
    ghost = tmp / "ghost_prep.py"        # 假的备课：把自己的进程号写进备课台，然后一直睡（像识别跑得久的那一步）
    write(ghost, "import os, sys, time\n"
                 "from pathlib import Path\n"
                 "mid, mr = sys.argv[1], Path(sys.argv[2])\n"
                 "(mr / mid).mkdir(parents=True, exist_ok=True)\n"
                 "(mr / mid / 'ghost.pid').write_text(str(os.getpid()))\n"
                 "time.sleep(120)\n")
    gdata, g_m, g_l = settle / "ghost-data", settle / "ghost_materials", settle / "ghost_lessons"
    one, port1 = boot_site(boot, {"invite": "x", "data_dir": gdata, "prep_command": [sys.executable, str(ghost)],
                                  "materials_root": g_m, "lessons_root": g_l})
    try:
        json_call(port1, "/api/register", {"email": "g@example.com", "password": "passwd123", "invite": "x"})
        _, _, gcookie = json_call(port1, "/api/login", {"email": "g@example.com", "password": "passwd123"})
        _, up, _ = json_call(port1, "/api/upload?filename=ghost.mp3&title=ghost", b"FAKE_AUDIO", gcookie)
        gmid = (up.get("material") or {}).get("id")
        json_call(port1, "/api/prep", {"id": gmid}, gcookie)
        pid_file = g_m / gmid / "ghost.pid"
        wait_until(pid_file.is_file, 15)
    finally:
        one.kill()                       # 服务被掐了（任务管理器、崩溃）：它带起来的备课子进程不会跟着走
        one.wait(timeout=10)
        one.stdout.close()
    gpid = int(pid_file.read_text()) if pid_file.is_file() else None
    orphaned = alive(gpid)               # 先证明前提成立：服务死了，备课的子进程还活着
    gdir = gdata / accounts_mod.Accounts(gdata, invite_code="x").account_id("g@example.com") / "materials" / gmid
    two, port2 = boot_site(boot, {"invite": "x", "data_dir": gdata, "prep_command": [sys.executable, str(fake)],
                                  "materials_root": g_m, "lessons_root": g_l})
    try:
        reaped = wait_until(lambda: not alive(gpid), 15)
        after = sc.read_json(gdir / "meta.json") or {}
        retry = json_call(port2, "/api/prep", {"id": gmid}, gcookie)[0]
        became = wait_until(lambda: gmid in own_lessons(port2, gcookie), 20)
    finally:
        two.kill()
        two.wait(timeout=10)
        two.stdout.close()
        if alive(gpid):
            subprocess.run(["taskkill", "/PID", str(gpid), "/T", "/F"], capture_output=True)

    print("\n【另有一份活着的服务正在备的：不碰】")
    held_mid = "261209220000-0000cc"
    m_held = left_prepping(held_mid, "别人正在备的那一集")
    holder = settle / "held-mid.txt"
    write(holder, held_mid)      # 材料号走文件：那份「活着的服务」自己的命令行里不能有它，只在它带的子进程的命令行里
    parent = subprocess.Popen([sys.executable, "-c",
                               "import subprocess, sys, time\n"
                               "from pathlib import Path\n"
                               "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)', "
                               "Path(sys.argv[1]).read_text().strip()])\n"
                               "time.sleep(120)\n", str(holder), "pipeline/serve.py"],   # 命令行里有本服务：在系统眼里它就是一份活着的服务
                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        sleeper = wait_until(lambda: next((p for p, _, line in serve_mod._command_lines()
                                           if held_mid in line and p != parent.pid), None), 15)
        server = serve_mod.make_server(port=0, hosted_config={
            "invite": "x", "data_dir": sdata, "prep_command": [sys.executable, str(fake)],
            "materials_root": s_m, "lessons_root": s_l})
        loop = threading.Thread(target=server.serve_forever, daemon=True)
        loop.start()
        try:
            kept = sc.read_json(m_held / "meta.json") or {}
        finally:
            server.shutdown()
            server.server_close()
        still = alive(sleeper)
    finally:
        subprocess.run(["taskkill", "/PID", str(parent.pid), "/T", "/F"], capture_output=True)
        parent.wait(timeout=10)
    check("A112 服务被掐在备课时，它带起来的备课子进程不会跟着走（还活着、还在花钱）：下一份服务起来把它收掉，"
          "材料照常改成「没备成」、点「备课」回 200 真的备成课。另有一份活着的服务正在备的那一集不碰：子进程还在、状态还是「备课中」",
          orphaned and reaped and after.get("state") == "failed" and after.get("error") == serve_mod.PREP_INTERRUPTED
          and not pid_file.exists() and retry == 200 and became
          and bool(sleeper) and still and kept.get("state") == "prepping" and (s_m / held_mid / "half.json").is_file(),
          f"服务被掐后子进程还活着 {orphaned}；下一份起来收掉 {bool(reaped)}、材料 {after.get('state')}「{after.get('error', '')}」、"
          f"台子拆了 {not pid_file.exists()}；点备课 {retry}、备成课 {bool(became)}；"
          f"别人在备的：子进程 {sleeper} 还在 {still}、状态 {kept.get('state')}")

    print("\n【拒绝的话要送得到：请求体没读完就回话，会被冲掉】")
    plain = serve_mod.make_server(port=0)        # 开发版的播放器服务（本地模式）：没钉版本时点「更新」它回绝，不读请求体
    loop = threading.Thread(target=plain.serve_forever, daemon=True)
    loop.start()
    q = plain.server_address[1]
    try:
        head = (f"POST /api/update HTTP/1.0\r\nHost: 127.0.0.1:{q}\r\nContent-Type: application/json\r\n"
                "Content-Length: 2\r\n\r\n").encode()
        arrived = []
        for _ in range(3):
            with socket.create_connection(("127.0.0.1", q), timeout=5) as s:
                s.sendall(head)
                time.sleep(0.05)                 # 请求头、请求体分两段发（Python 自带的 http 客户端就是这么发的）
                s.sendall(b"{}")
                time.sleep(0.3)                  # 回话早到了，先不读：看它还在不在
                try:
                    got = b""
                    while True:
                        chunk = s.recv(4096)
                        if not chunk:
                            break
                        got += chunk
                except OSError:
                    got = b""
                arrived.append(got.startswith(b"HTTP/1.0 409"))
    finally:
        plain.shutdown()
        plain.server_close()
    check("A114 回绝以前先把请求体读完：带着请求体来的请求被拒（没钉版本时点「更新」），那句回绝稳稳到得了发请求的一方——"
          "请求头和请求体分两段发的、隔一点才到的都到（不读完就关连接，Windows 会把刚回的话冲掉）",
          len(arrived) == 3 and all(arrived), f"三次里到了 {sum(arrived)} 次")

    print("\n【放桌面图标】")
    launcher_file = stable / "pipeline" / "stable_copy.py"
    link = sc.make_shortcut(dev, tmp / "Desktop")
    got = sc.read_shortcut(link)
    same = lambda a, b: os.path.normcase(os.path.normpath(str(a))) == os.path.normcase(os.path.normpath(str(b)))
    keep = launcher_file.read_bytes()
    launcher_file.write_bytes(keep.replace(b"--background", b"--not-this-version"))   # 装成不认桌面图标的老版本
    try:
        sc.make_shortcut(dev, tmp / "Desktop2")
        refused = ""
    except sc.Refused as e:
        refused = str(e)
    finally:
        launcher_file.write_bytes(keep)
    check("A101 shortcut 把「听力体验版」放到指定文件夹：指到 pythonw，参数是体验版里那份 stable_copy.py run，"
          "工作目录和图标都在体验版里；体验版还停在不懂这套的老版本上时拒绝、不放",
          link.name == "听力体验版.lnk" and same(got.get("target"), PYTHONW)
          and got.get("arguments") == f'"{launcher_file}" run' and same(got.get("workdir"), stable)
          and str(got.get("icon", "")).startswith(str(stable / sc.ICON))
          and "老版本" in refused and not (tmp / "Desktop2").exists(),
          f"指到 {got.get('target')} {got.get('arguments')}；老版本时它说：{refused[:26]}")

    print("\n【没有窗口的那条路：出错不悄悄死掉】")
    boxes: list[str] = []
    real_box, real_out, real_argv, real_root = sc.message_box, sys.stdout, sys.argv, sc.ROOT
    sc.message_box = lambda text, title="听力体验版": boxes.append(text)   # 自动检查里不弹真对话框：记下来
    sc.ROOT = stable
    first = second = third = held = None
    try:
        sys.argv = ["stable_copy.py", "run", "--port", str(port), "--no-browser"]
        sys.stdout = None                      # 装成 pythonw：没有窗口，也没有可以印字的地方
        real_popen = sc.subprocess.Popen
        sc.subprocess.Popen = refuse_to_start
        try:
            first = sc.main()                  # 最外一层：转交不出去
        finally:
            sc.subprocess.Popen = real_popen
            sys.stdout = real_out
        config, config_keep = stable / sc.SITE_CONFIG, (stable / sc.SITE_CONFIG).read_bytes()
        config.write_bytes("{ 这不是配置".encode("utf-8"))
        with log_file.open("a", encoding="utf-8") as f:
            f.write("TRACE 网站自己报的那一行\n")     # 真起的时候这一行是它写进运行记录的
        second = sc.run(stable, port, browser=False, background=True)   # 网站起不来
        config.write_bytes(config_keep)
        foreign = sc.free_port()
        with socket.socket() as squatter:      # 端口被别的服务占着：占着不答话
            squatter.bind(("127.0.0.1", foreign))
            squatter.listen(1)
            third = sc.run(stable, foreign, browser=False, background=True)
        held = sc.hold_lock(stable)
    finally:
        sc.message_box, sys.stdout, sys.argv, sc.ROOT = real_box, real_out, real_argv, real_root
    check("A102 桌面图标起的出错时都对他说了话（自动检查里对话框换成记下来的桩）：最外一层转交不出去、网站起不来、"
          "端口被别的服务占着——三种都留了话、退出码都不是 0；网站起不成时话里带着运行记录的最后几行；说完锁是放开的",
          first == second == third == 1 and len(boxes) == 3 and "转不出去" in boxes[0]
          and "网站的服务停了" in boxes[1] and "TRACE 网站自己报的那一行" in boxes[1]
          and "端口被另一个服务占着" in boxes[2] and held is not None,
          " | ".join(b.replace("\n", " ")[:38] for b in boxes))
    if held:
        held.close()


def refuse_to_start(*args, **kwargs):
    raise OSError("转不出去")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    sys.exit(main())
