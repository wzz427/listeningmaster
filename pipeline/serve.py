"""本地网页服务，给播放器用；--hosted 起对外模式（SPEC-009）。

为什么不用 python -m http.server：它不支持 Range 请求（从文件中间取一段）。
浏览器要跳到第 25 秒，必须能只取那一段；拿不到就跳不动，表现是「点下一句还是只播第一句」。
见 docs/lessons.md 2026-09-12 那条。

还管两个接口：孩子点词时现查讲解、现读朗读（pipeline/explain.py，决策 D29）。
密钥只在这个服务里用，网页拿不到；对外模式密钥住服务器（D29 定的方向）。

本地模式还管换版本（SPEC-008）：/api/version 告诉页面服务是哪一版、有没有钉着一版等 owner 点「更新」；
/api/update 是那颗「更新」：服务以退出码 7 停下，启动它的循环（pipeline/stable_copy.py run）换版本再起回来。
体验版的网站还有那颗「退出」：/api/quit，服务以退出码 8 停下、不再起（没有黑窗口可关，SPEC-008 R13）。
正在备课时这两个都拒绝（服务一停，备课的子进程没人管）；反过来，服务已经决定要停的那一小会儿也不收新的备课。
真停在了备课时（关黑窗口、重启电脑、进程被掐），下一份服务一起来先清账：那份材料改成「没备成」、能重试（settle_interrupted_preps）。
这两个会停服务的接口认 Origin：只听本网站页面自己的请求，别的网页借他的浏览器发来的一律 403（R15）。

对外模式（--hosted，SPEC-009 v7）：
- 访客直接用：不登录就能进页面、听公共库（server-data/shared/lessons/）的课、点词现查；
  上传、备课、删材料、补讲稿才要登录（pipeline/accounts.py），注册仍要邀请码；
- /lessons/ 按身份指路：已登录先看自己的目录（各账号互不可见），没有的课落公共库；匿名只有公共库；
- 所有响应带 X-Robots-Tag: noindex（不被搜索引擎收录）；
- POST 接口按 IP 限流（每分钟 30 次；经反代时取 X-Forwarded-For 的第一个）——访客点词也在这层保护里；
- 线上（目录里没有体验版标记）换版本机制整个关掉：/api/version 恒报 hosted、无「更新」，/api/update 和 /api/quit 都 404。
  体验版（owner 本机测新版本那份，SPEC-008 v2）跑的也是对外模式：报 stable、照样有「更新」；
  它的公共库是这一版仓库里的 lessons/（配置 shared_root: "."），课跟着版本走。

独占端口：Python 自带的 HTTPServer 会打开「地址可复用」，在 Windows 上这等于允许第二个服务同时占同一个端口，
不报错，请求随机分给新旧两个（2026-09-24 实测，docs/lessons.md）。所以 Windows 上关掉它；
Linux（对外模式部署）保持默认开，重启才不卡在 TIME_WAIT。

用法：<pywork python> pipeline/serve.py [端口] [--open] [--managed]          （本地模式，默认 8766）
      <python> pipeline/serve.py --hosted [--port N] [--open] [--managed]
                 （对外模式：读仓库根的 server-config.json——invite、port、data_dir、shared_root、secure_cookie）
  --port     换端口（对外模式默认用配置里的；开发版看网站用 8791，8790 留给体验版）
  --open     起来以后打开浏览器（双击 start-trial.bat 或桌面图标「听力体验版」时第一次起用）
  --managed  由 stable_copy.py run 起的：有人负责换完版本把它拉起来，「更新」才能用
"""

import hashlib
import http.cookies
import json
import os
import queue
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from functools import lru_cache, partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent.parent


@lru_cache(maxsize=256)
def _listening_bounds(course: Path, version: tuple) -> dict:
    """SPEC-009 R12，D69。侧栏也按当前正文核算。课件或音频换过才重新读录音。"""
    from slicing.revision import identify
    data = json.loads(course.read_bytes())
    identify(data, course.parent)
    starts = {section["first"] for section in data.get("sections") or []}
    sections = []
    for s in data["sentences"]:
        if s["id"] in starts or not sections:
            sections.append([])
        if s.get("speaker") != "片头片尾":
            sections[-1].append([s["start"], s["end"]])
    return {"recording": data["recording"], "timelineVersion": data["timelineVersion"],
            "bounds": [rows for rows in sections if rows]}


def _progress_info(course: Path) -> dict:
    try:
        stats = (course.stat(), (course.parent / "audio.m4a").stat())
        return _listening_bounds(course, tuple((s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns) for s in stats))
    except (KeyError, ValueError, TypeError, OSError):
        return {}  # 仍列出这节课，点开时由播放器说明缺课件或录音不符。


CHUNK = 64 * 1024
LESSON_NAME = re.compile(r"[0-9A-Za-z_-]+")   # 课名只许这些字符，防止借路径读到别的文件
SESSION_COOKIE = "lm_session"
SESSION_MAX_AGE = 30 * 86400                  # 会话 30 天（SPEC-009 R1）
RATE_LIMIT = 30                               # 每 IP 每分钟 POST 次数（SPEC-009 R6）
PREP_STEPS = ["slicing/run.py", "teach.py"]   # 切割引擎一条命令（SPEC-012）＋内容生成
PREP_TIMEOUT = 900                            # 单步最长 15 分钟（正常一步几十秒）
PREP_INTERRUPTED = "备课被中断了，点「重试」就好"   # 服务停在备课时留下的材料，下一份服务起来时说的那句（SPEC-009 R7）
DRAIN_LIMIT = 4 * 1024 * 1024                 # 回话以前最多读完这么大的请求体（讲稿文件最大 2MB）；再大的是音频上传，不读、关连接
DRAIN_SECONDS = 10                            # 等对方把请求体发完最多这么久：说了有、却不发完的，不陪它等
sys.path.insert(0, str(Path(__file__).resolve().parent))
import stable_copy  # noqa: E402

# SPEC-009 R7。Windows 上资料库正读 meta.json 时，替换它会报 WinError 5。
# 只锁很小的状态文件，备课、上传和读课程都不占这把锁。
_META_LOCK = threading.Lock()


def _read_json(path) -> dict:
    try:
        with _META_LOCK:
            return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return {}


def _write_json(path, obj) -> None:
    path = Path(path)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with _META_LOCK:
        tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
        for delay in (0.02, 0.05, 0.1, 0):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:  # 进程外短暂占用，仍然只做原子替换
                if not delay:
                    raise
                time.sleep(delay)


def _read_meta(mdir) -> dict:
    return _read_json(Path(mdir) / "meta.json")


class PrepFailed(Exception):
    """备课没成功：msg 是给人看的（不透内部细节），step 记哪一步（给运维）。"""

    def __init__(self, msg: str, step: str = ""):
        super().__init__(msg)
        self.step = step


def _prep_classify(step: str, code: int = 0) -> str:
    if step == "slicing/run.py":   # SPEC-012。只展示固定提示，不能回显子进程输出。
        messages = {
            10: "这份音频没读出来，换一份再试",
            20: "语音识别没成功，稍后重试",
            31: "没读出讲稿，请点「＋讲稿」换一份带说话人的讲稿再重试",
            32: "讲稿和录音对上的词不到八成。请核对版本，点「＋讲稿」可替换。",
            33: "没识别出可听的英文正文，请检查录音或补传讲稿",
            34: "句子起止时间有误，请检查录音后重试",
        }
        if code in messages:
            return messages[code]
    return "备课没成功，稍后再试或换一份材料"


def _prep_roots(cfg: dict) -> tuple[Path, Path]:
    """备课台的两个根：材料台 materials/<材料号>、课台 lessons/<材料号>。_run_prep 往里写、备好了搬进账号目录；
    备到一半服务停了的，下一份服务起来时拆（settle_interrupted_preps）。"""
    return Path(cfg.get("materials_root") or ROOT / "materials"), Path(cfg.get("lessons_root") or ROOT / "lessons")


def _run_prep(server: "Server", email: str, mid: str) -> None:
    """备课任务（SPEC-009 R7、SPEC-002 流程）：材料搬进备课台（materials/<课>），
    跑切割引擎一条命令＋teach.py（或配置里的自定义命令），成了把 lessons/<课> 搬进该账号、拆台；
    没成停在 failed，台子留着给运维看。串行队列，一次备一集。"""
    acc = server.accounts
    aid = acc.account_id(email)
    mdir = Path(acc.dir) / aid / "materials" / mid
    materials_root, lessons_root = _prep_roots(server.hosted_config)
    stage_m, stage_l = materials_root / mid, lessons_root / mid
    meta = _read_meta(mdir)
    meta.pop("failed_step", None)
    meta.update({"state": "prepping", "prepping_since": int(time.time()), "error": None})
    _write_json(mdir / "meta.json", meta)
    try:
        for folder in (stage_m, stage_l):
            if folder.exists():
                shutil.rmtree(folder)
        stage_m.mkdir(parents=True)
        for f in sorted(mdir.glob("audio.*")):
            shutil.copy2(f, stage_m / f.name)
        if (mdir / "script.txt").exists():
            shutil.copy2(mdir / "script.txt", stage_m / "transcript.txt")  # 换成 pipeline 认的名字（SPEC-002）
        if (mdir / "script.pdf").exists():
            shutil.copy2(mdir / "script.pdf", stage_m / "transcript.pdf")  # PDF 讲稿 pipeline 本来就认
        if (mdir / "meta.json").exists():
            shutil.copy2(mdir / "meta.json", stage_m / "meta.json")        # 标题、来源：teach.py 从这读（R9）
        cmd = server.hosted_config.get("prep_command")
        if cmd:  # 自定义命令（测试用假命令，不烧识别和模型的钱）：参数＝课名、材料台、课台
            proc = subprocess.run([*cmd, mid, str(materials_root), str(lessons_root)],
                                  capture_output=True, timeout=PREP_TIMEOUT)
            if proc.returncode != 0:
                raise PrepFailed("备课没成功，稍后再试", step="自定义命令")
        else:  # 引擎＋教学。复用范围限定在账号内同一份上传，切割入口还会核对录音。
            from slicing.slice_workspace import copy_retry_cache

            copy_retry_cache(mdir / "retry", stage_l)
            for name in PREP_STEPS:
                proc = subprocess.run([sys.executable, str(ROOT / "pipeline" / name), mid],
                                      capture_output=True, timeout=PREP_TIMEOUT)
                if proc.returncode != 0:
                    if proc.returncode != 10:
                        try:
                            copy_retry_cache(stage_l, mdir / "retry")
                        except OSError:  # 不能掩盖原来的失败原因
                            shutil.rmtree(mdir / "retry", ignore_errors=True)
                    else:
                        shutil.rmtree(mdir / "retry", ignore_errors=True)
                    raise PrepFailed(_prep_classify(name, proc.returncode), step=name)
        if not (stage_l / "lesson.json").exists():
            raise PrepFailed("备课没成功，稍后再试", step="生成课程文件")
        dest = Path(acc.dir) / aid / "lessons" / mid
        if dest.exists():
            raise PrepFailed("已有同名课程，请保留原课，重新上传材料", step="保存课程")
        shutil.move(str(stage_l), str(dest))
        shutil.rmtree(mdir / "retry", ignore_errors=True)
        shutil.rmtree(stage_m, ignore_errors=True)
        meta.update({"state": "done", "lesson": mid, "prepping_since": None})
    except PrepFailed as e:
        meta.update({"state": "failed", "error": str(e), "failed_step": e.step, "prepping_since": None})
    except Exception as e:  # 超时、断电这类：归类成一句人话，细节留在 failed_step
        meta.update({"state": "failed", "error": "备课没成功，稍后再试", "failed_step": type(e).__name__, "prepping_since": None})
    _write_json(mdir / "meta.json", meta)


def _prep_worker(server: "Server") -> None:
    while True:
        email, mid = server.prep_queue.get()
        try:
            _run_prep(server, email, mid)
        except OSError as err:
            # 连状态都写不下时保留已有文件，重启清账。不能让后面排队的课全部停住。
            print(f"备课状态未能保存：{type(err).__name__}", file=sys.stderr)
        finally:
            server.prep_queue.task_done()


def _command_lines() -> list[tuple[int, int, str]]:
    """这台电脑上现在跑着的进程，各是 (进程号, 起它的进程的进程号, 命令行)。问系统一遍，不弹窗口。"""
    rows = json.loads(stable_copy.run_powershell(
        "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8\n"
        "ConvertTo-Json -Compress -InputObject @(Get-CimInstance Win32_Process | Select-Object ProcessId,ParentProcessId,CommandLine)\n",
        timeout=30).strip().lstrip("\ufeff"))
    return [(int(r["ProcessId"]), int(r["ParentProcessId"]), r.get("CommandLine") or "") for r in rows]


def _wait_gone(pids: list[int], seconds: float = 5.0) -> None:
    """等这些进程真的退了（最多 seconds 秒）：被掐到消失有一小会儿，得等它不再往备课台里写，才能拆台。"""
    import ctypes
    from ctypes import wintypes
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    deadline = time.time() + seconds
    for pid in pids:
        handle = kernel32.OpenProcess(0x00100000, False, pid)   # SYNCHRONIZE：只为了等它退
        if handle:
            kernel32.WaitForSingleObject(handle, int(max(0.0, deadline - time.time()) * 1000))
            kernel32.CloseHandle(handle)


def _clear_prep_processes(mids: list[str]) -> set[str]:
    """收掉没死的备课子进程，回「另有一份活着的服务正在备」的那些材料号——那些不是孤儿，不动。
    认备课子进程看命令行里有没有这一集的材料号（切割、生成两步都带着它，切音频的小工具的路径里也有）；
    认孤儿看起它的那份服务还在不在——命令行里有本服务的（pipeline/serve.py）才算服务，本进程也算（检查里服务
    就住在同一个进程里）。在，就说明人家在正经备课，两份服务看同一个数据目录时不该互相掐。
    只在 Windows 上做：线上跑在容器里，容器一重启里面的进程一个不剩，没有孤儿可收。"""
    if sys.platform != "win32":
        return set()
    rows = _command_lines()
    servers = {os.getpid()} | {pid for pid, _, line in rows if "pipeline/serve.py" in line.replace("\\", "/").lower()}
    orphans: list[int] = []
    keep: set[str] = set()
    for pid, parent, line in rows:
        mid = next((m for m in mids if m in line), None)
        if not mid or pid == os.getpid():
            continue
        if parent in servers:
            keep.add(mid)
        else:
            orphans.append(pid)
    for pid in orphans:
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, timeout=15,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))   # /T：连它带起来的一起（切音频的小工具）
    _wait_gone(orphans)
    return keep


def settle_interrupted_preps(server: "Server") -> list[str]:
    """服务一起来先清账（SPEC-009 R7）：上一份服务停在有人备课时——关了黑窗口、重启电脑、进程被掐——备课的子进程
    没人管了，材料的状态却还写着「备课中」：重试、删除、换讲稿都被「正在备课」挡着，页面上转圈的计时一直走。
    现在把每一份这样的材料改成「没备成」、说清楚点「重试」就好，拆掉它的备课台；Windows 上先收掉还没死的备课子进程
    （不收，它接着烧识别和模型的钱、往刚拆掉的备课台里写）。回清了哪几集。
    任何一步出岔子都不许挡着服务起来：那一集照旧卡着，记一行，服务照常起。只在端口占上以后调（make_server 里）：
    第二份服务连端口都没占上就退了，不能让它把第一份正备着的课当成卡住的。"""
    settled: list[str] = []
    try:
        base = Path(server.accounts.dir)
        stuck = []   # (材料目录, 材料号, meta)
        for meta_file in sorted(base.glob("*/materials/*/meta.json")):
            mid = meta_file.parent.name
            meta = _read_json(meta_file)
            if meta.get("state") == "prepping" and LESSON_NAME.fullmatch(mid):
                stuck.append((meta_file.parent, mid, meta))
        if not stuck:
            return settled
        keep = set()
        if sys.platform == "win32":
            try:
                keep = _clear_prep_processes([mid for _, mid, _ in stuck])
            except Exception as e:  # noqa: BLE001  没找到还没死的备课进程：材料照改，服务照起
                print(f"清账：没找到还没死的备课进程（{type(e).__name__}），材料照常改成「没备成」。", file=sys.stderr)
        materials_root, lessons_root = _prep_roots(server.hosted_config)
        for mdir, mid, meta in stuck:
            if mid in keep:
                continue
            try:
                shutil.rmtree(materials_root / mid, ignore_errors=True)
                shutil.rmtree(lessons_root / mid, ignore_errors=True)
                meta.update({"state": "failed", "error": PREP_INTERRUPTED, "failed_step": "备课被中断", "prepping_since": None})
                _write_json(mdir / "meta.json", meta)
                settled.append(mid)
                print(f"上一份服务停在备课时：{mid} 改成「没备成」，他点「重试」就好。")
            except Exception as e:  # noqa: BLE001
                print(f"清账：{mid} 没改成（{type(e).__name__}），它还卡在「备课中」。", file=sys.stderr)
    except Exception as e:  # noqa: BLE001  清账是顺手的活，不许它挡着服务起来
        print(f"清账没做成（{type(e).__name__}），服务照常起。", file=sys.stderr)
    return settled


class Server(ThreadingHTTPServer):
    allow_reuse_address = sys.platform != "win32"   # 见文件开头「独占端口」
    version: str | None = None    # 起来时这份代码是哪个提交；换版本一定会重启，所以起来时记一次就对
    managed = False               # 有没有人负责换完版本把它拉起来
    exit_code = 0
    hosted = False                # 对外模式（SPEC-009）
    accounts = None               # 对外模式下的账号管理（pipeline/accounts.py 的实例）
    hosted_config: dict = {}      # 对外模式的配置（invite、data_dir、secure_cookie、max_upload_mb、prep_command、materials_root/lessons_root）
    prep_queue: "queue.Queue | None" = None   # 备课任务队列（对外模式起服务时建）
    stop_lock = threading.Lock()              # 「停服务」和「收下备课」互斥（SPEC-008 R13）：两头同时发生，收下的那集就没人跑了
    secure_cookie = False         # 对外模式在 HTTPS 后面时给 cookie 加 Secure
    shared_root = None            # 公共课库 <data_dir>/shared（SPEC-009 R14）：匿名访客听的就是它
    _rl_lock = threading.Lock()
    _rl: dict[str, list] = {}     # ip -> [窗口起点, 已计次]

    def rate_ok(self, ip: str) -> bool:
        now = time.time()
        with self._rl_lock:
            window, count = self._rl.get(ip, [0.0, 0])
            if now - window >= 60:
                self._rl[ip] = [now, 1]
                return True
            count += 1
            self._rl[ip] = [window, count]
            return count <= RATE_LIMIT


class _BodyCounter:
    """套在请求的输入口外面，数它一共读了多少字（RangeHandler.drain_body 靠它知道请求体还剩多少没读）。"""

    def __init__(self, inner):
        self._inner, self.total = inner, 0

    def read(self, size: int = -1) -> bytes:
        data = self._inner.read(size)
        self.total += len(data)
        return data

    def readline(self, size: int = -1) -> bytes:
        data = self._inner.readline(size)
        self.total += len(data)
        return data

    def close(self) -> None:
        self._inner.close()


class RangeHandler(SimpleHTTPRequestHandler):
    """支持 Range 的静态文件服务；对外模式给 /lessons/ 按身份指路、访客也能听公共库（SPEC-009）。"""

    def setup(self) -> None:
        super().setup()
        self.rfile = _BodyCounter(self.rfile)
        self._body_start: int | None = None

    def parse_request(self) -> bool:
        ok = super().parse_request()
        self._body_start = self.rfile.total    # 请求头到此为止；后面从输入口读走的都是请求体
        return ok

    def drain_body(self, close: bool) -> bool:
        """回话以前把还没读的请求体读完，回这一回要不要关连接（SPEC-008 R13）。
        请求体还堆在门口就关连接，Windows 不发「关」、发「重置」，刚回出去的那句话被它冲掉——发请求的一方
        看到的是「连接被中止」，拒绝的话就没送到。请求头和请求体分两段发的都会中（2026-12-10 量：6 次里 6 次）；
        一起发的偶发（3000 次里 17 次）。页面上的「更新」「退出」不带请求体，所以它没事；带一句 `{}` 的工具和检查会中。
        体太大（音频上传）不读，改成关连接，和「没登录就上传」一样；对方说了有却不发完，也不陪它等。"""
        if self._body_start is None or self.command != "POST":
            return close
        try:
            left = int(self.headers.get("Content-Length") or 0) - (self.rfile.total - self._body_start)
        except ValueError:
            return True
        if left <= 0:
            return close
        if left > DRAIN_LIMIT:
            return True
        self.connection.settimeout(DRAIN_SECONDS)
        try:
            self.rfile.read(left)
        except OSError:                        # 超时、断线：读不完
            return True
        finally:
            self.connection.settimeout(None)
        return close

    def end_headers(self) -> None:
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-store")  # 改了代码刷新就生效
        if self.server.hosted:
            self.send_header("X-Robots-Tag", "noindex")  # 不被搜索引擎收录（SPEC-009 R3）
        super().end_headers()

    # ---------- 会话 ----------

    def session_email(self) -> str | None:
        """对外模式：会话 cookie -> 邮箱；无效或过期回 None。本地模式不需要。"""
        cookie = http.cookies.SimpleCookie()
        cookie.load(self.headers.get("Cookie") or "")
        morsel = cookie.get(SESSION_COOKIE)
        if not morsel:
            return None
        return self.server.accounts.email_of(morsel.value)

    def client_ip(self) -> str:
        """限流用的 IP：对外模式躲在反代后面，取 X-Forwarded-For 的第一个。"""
        if self.server.hosted:
            xff = (self.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
            if xff:
                return xff
        return self.client_address[0]

    def translate_path(self, path: str) -> str:
        """对外模式：/lessons/... 按身份指路——已登录先指自己的课目录（server-data/<账号id>/lessons/，
        各账号互不可见，SPEC-009 R5），自己没有的课落公共库（server-data/shared/，人人可听，R14）；
        没登录的只指公共库。其余路径照旧。"""
        fs = super().translate_path(path)
        if self.server.hosted and path.split("?")[0].split("/")[1:2] == ["lessons"]:
            try:
                rel = Path(fs).resolve().relative_to(ROOT.resolve())
            except ValueError:
                return fs
            email = self.session_email()
            if email:
                own = Path(self.server.accounts.dir) / self.server.accounts.account_id(email) / rel
                if own.exists():
                    return str(own)
            return str(self.server.shared_root / rel)
        return fs

    # ---------- GET ----------

    def do_GET(self) -> None:  # noqa: N802
        path = self.path.split("?")[0]
        if path == "/api/version":
            self.send_json(200, self.version_state())
            return
        if self.server.hosted:
            email = self.session_email()
            if path == "/api/library":
                self.send_json(200, self.library(email))  # 匿名也进得来：公共库的课（R1 放访客进门）
                return
            if path == "/login" and not email:
                self.serve_file_bytes(ROOT / "web" / "login.html", "text/html; charset=utf-8")
                return
            if path in ("/", "/login"):
                self.send_response(303)  # 登录不登录都直接进播放器，不再逼人先注册（R1）
                self.send_header("Location", "/web/")
                self.end_headers()
                return
            # 其余 GET 只放行 /web/ 页面、/lessons/ 音频、/api/：网站根下还有密钥和账号数据
            # （api-keys.txt、server-config.json、server-data/），一个都不许当静态文件吐出去
            # ——2026-10-28 上线前实测堵上：此前匿名 GET /api-keys.txt 直接 200。
            # translate_path 把 /lessons/ 的课指到公共库或账号目录。
            if path.split("/")[1:2] not in (["web"], ["lessons"], ["api"]):
                self.send_error(404)
                return
        range_header = self.headers.get("Range")
        path_fs = self.translate_path(self.path)
        if not range_header and re.fullmatch(r"/lessons/[0-9A-Za-z_-]+/lesson\.json", path):
            # 旧课只在读取时补录音与时间轴标识，不改课件，也不读取可能已重切的另一份时间轴。
            from slicing.revision import identify
            course = Path(path_fs)
            try:
                raw = course.read_bytes()
                data = json.loads(raw)
                identify(data, course.parent)
            except FileNotFoundError:
                if course.is_file():
                    self.send_json(409, {"error": "缺少播放录音，请核对后重新备课"})
                    return
                self.send_error(404)
                return
            except (KeyError, ValueError, TypeError, OSError):
                self.send_json(409, {"error": "课程和录音不一致，请核对后重新备课"})
                return
            data["lessonVersion"] = hashlib.sha256(raw).hexdigest()
            if self.server.hosted and email and course.parent.parent != self.server.shared_root / "lessons":
                data["privateScope"] = self.server.accounts.account_id(email)
            self.send_json(200, data)
            return
        if not range_header or os.path.isdir(path_fs):
            super().do_GET()
            return
        match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header.strip())
        if not match:
            super().do_GET()
            return
        try:
            handle = open(path_fs, "rb")
        except OSError:
            self.send_error(404)
            return
        with handle:
            size = os.fstat(handle.fileno()).st_size
            first, last = match.groups()
            if first:
                start = int(first)
                end = int(last) if last else size - 1
            else:  # bytes=-500 表示最后 500 字节
                start = max(0, size - int(last))
                end = size - 1
            end = min(end, size - 1)
            if start > end:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.end_headers()
                return
            self.send_response(206)
            self.send_header("Content-Type", self.guess_type(path_fs))
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Content-Length", str(end - start + 1))
            self.end_headers()
            handle.seek(start)
            remaining = end - start + 1
            while remaining > 0:
                chunk = handle.read(min(CHUNK, remaining))
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
                    return  # 刷新、换课或拖动进度时，浏览器会取消上一次分段请求。
                remaining -= len(chunk)

    def do_HEAD(self) -> None:  # noqa: N802
        """对外模式的 GET 白名单同样管 HEAD：不然 HEAD /api-keys.txt 还是 200，文件在不在能探到。"""
        if self.server.hosted:
            path = self.path.split("?")[0]
            if path.split("/")[1:2] not in (["web"], ["lessons"], ["api"]) and path not in ("/", "/login"):
                self.send_error(404)
                return
        super().do_HEAD()

    # ---------- POST ----------

    def do_POST(self) -> None:  # noqa: N802
        """对外模式：注册/登录/登出（pipeline/accounts.py）。
        两边都有：点词时现查（pipeline/explain.py）——/api/explain 那一行，/api/more 展开的，/api/speak 现读。
        密钥只在这里用，不给网页。/api/update、/api/quit 是体验版页面上那两颗会停服务的按钮
        （「更新」本地模式也有；线上都没有，走到下面拿 404）。"""
        trial = self.server.hosted and stable_copy.is_stable(ROOT)     # 体验版的网站
        if self.path in ("/api/update", "/api/quit") and (trial or self.path == "/api/update" and not self.server.hosted):
            if self.from_other_site():      # 别的网页借他的浏览器也能往 localhost 发 POST（SPEC-008 R15）
                self.send_json(403, {"error": "只听这个网站自己的页面发来的请求。"})
                return
            self.quit() if self.path == "/api/quit" else self.update()
            return
        if self.server.hosted:
            if not self.server.rate_ok(self.client_ip()):
                self.send_json(429, {"error": "点得太快了，歇一分钟再试"})
                return
            email = self.session_email()
            if self.path in ("/api/register", "/api/login"):
                self.handle_auth()
                return
            if self.path == "/api/logout":
                self.handle_logout()
                return
            if self.path in ("/api/update", "/api/quit"):
                self.send_json(404, {"error": "没有这个接口"})  # 线上没有换版本和退出（SPEC-009 R4）；体验版在上面已经接走
                return
            post_path = self.path.split("?")[0]
            if post_path == "/api/prep":
                if not email:
                    self.send_json(401, {"error": "请先登录"})
                    return
                self.handle_prep(email)
                return
            if post_path == "/api/upload":
                if not email:
                    # 请求体（可能几十 MB）还没读就拒绝：必须关连接，不然残体顶坏下一个请求
                    self.send_json(401, {"error": "请先登录"}, close=True)
                    return
                self.handle_upload(email)
                return
            if post_path == "/api/material/delete":
                if not email:
                    self.send_json(401, {"error": "请先登录"})
                    return
                self.handle_material_delete(email)
                return
            if post_path == "/api/material/script":
                if not email:
                    self.send_json(401, {"error": "请先登录"})
                    return
                self.handle_material_script(email)
                return
            if not email and self.path.split("?")[0] not in ("/api/explain", "/api/more", "/api/speak"):
                self.send_json(401, {"error": "请先登录"})  # 上传、备课、删材料、补讲稿仍要登录；点词现查放访客用（R1）
                return
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            lesson = str(body.get("lesson", ""))
            lessons_root = None
            if self.server.hosted:  # 对外模式按身份指课目录：自己的优先，没有的课落公共库（R5、R14）
                accounts = self.server.accounts
                candidates = ([Path(accounts.dir) / accounts.account_id(email) / "lessons"] if email
                              else []) + [self.server.shared_root / "lessons"]
                lessons_root = next((c for c in candidates if (c / lesson / "lesson.json").exists()), candidates[-1])
            lesson_json = (lessons_root or ROOT / "lessons") / lesson / "lesson.json"
            if not LESSON_NAME.fullmatch(lesson) or not lesson_json.exists():
                self.send_json(404, {"error": "没有这一课"})
                return
            import explain
            # 句号是数字＝正文第几句；w<数字>＝预热第几个词的配句（SPEC-010：句中每个词都能点，同一套讲解）
            sid = str(body.get("sentence", ""))
            if self.path in ("/api/explain", "/api/more"):
                try:
                    result = explain.lookup(lesson, sid, int(body["word"]), root=lessons_root,
                                            more=self.path == "/api/more", version=body.get("lessonVersion"))
                except explain.LessonChanged:
                    self.send_json(409, {"error": "课程已更新，请刷新后再点词"})
                    return
                self.send_json(200, result)
            elif self.path == "/api/speak":
                self.send_json(200, {"file": explain.speak(lesson, str(body.get("key", "")), str(body.get("text", "")), root=lessons_root)})
            else:
                self.send_json(404, {"error": "没有这个接口"})
        except Exception as e:  # 只回错误的种类，不回详情：详情里可能带着请求头（红线：密钥不进报错）
            self.send_json(500, {"error": type(e).__name__})

    # ---------- 对外模式的账号接口 ----------

    def handle_auth(self) -> None:
        import accounts
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            email, password, invite = str(body.get("email", "")), str(body.get("password", "")), str(body.get("invite", ""))
            if self.path == "/api/register":
                self.server.accounts.register(email, password, invite)
                token = self.server.accounts.login(email, password)  # 注册即登录（SPEC-009：注册即用）
                self.send_json(200, {"ok": True}, cookie=token)
            else:
                token = self.server.accounts.login(email, password)
                self.send_json(200, {"ok": True}, cookie=token)
        except accounts.AccountsError as e:  # 错误就是给人看的（accounts.py 只回人话）
            self.send_json(400, {"error": str(e)})
        except Exception as e:
            self.send_json(500, {"error": type(e).__name__})

    def handle_logout(self) -> None:
        cookie = http.cookies.SimpleCookie()
        cookie.load(self.headers.get("Cookie") or "")
        morsel = cookie.get(SESSION_COOKIE)
        if morsel:
            self.server.accounts.logout(morsel.value)
        expire = f"{SESSION_COOKIE}=; Path=/; Max-Age=0"
        self.send_json(200, {"ok": True}, raw_cookie=expire)

    # ---------- 上传、资料库、删材料（SPEC-009 v3：上传只存材料，不触发备课） ----------

    def handle_upload(self, email: str) -> None:
        """音频按原始字节直接当请求体传（不走表单：省一道编码，进度条也好做）；
        文件名、标题、讲稿走 URL 参数。存进该账号目录，状态「未备课」。"""
        q = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
        # parse_qs 已经解过一次百分号编码，不能再 unquote：标题里带「%41」这类字样会被二次解码弄坏
        filename = q.get("filename", "")
        title = q.get("title", "").strip()
        source = q.get("source", "").strip()
        script = q.get("script", "").strip()
        length = int(self.headers.get("Content-Length") or 0)
        cap = int(self.server.hosted_config.get("max_upload_mb", 60)) * 1024 * 1024
        if length <= 0:
            self.send_json(400, {"error": "没收到文件"})
            return
        if length > cap:
            self.send_json(413, {"error": f"文件太大了，最大 {cap // 1024 // 1024}MB"})
            return
        ext = Path(filename).suffix.lower()
        if ext != ".mp3":  # 备课第 1 步只认 mp3（SPEC-002）；BBC 下载的就是 mp3
            self.send_json(400, {"error": "只收 mp3 音频"})
            return
        if not title:
            title = Path(filename).stem or "未命名材料"
        accounts = self.server.accounts
        mid = time.strftime("%y%m%d%H%M%S") + "-" + secrets.token_hex(3)
        mdir = Path(accounts.dir) / accounts.account_id(email) / "materials" / mid
        mdir.mkdir(parents=True, exist_ok=True)
        wrote, remaining = 0, length
        with open(mdir / f"audio{ext}", "wb") as f:
            while remaining > 0:
                chunk = self.rfile.read(min(CHUNK, remaining))
                if not chunk:
                    break
                f.write(chunk)
                wrote += len(chunk)
                remaining -= len(chunk)
        if wrote != length:
            shutil.rmtree(mdir, ignore_errors=True)
            self.send_json(400, {"error": "没传完整，再试一次"})
            return
        if script:
            (mdir / "script.txt").write_text(script, encoding="utf-8")
        meta = {"id": mid, "title": title, "source": source or None, "filename": filename, "size": wrote,
                "state": "new", "error": None, "lesson": None, "prepping_since": None,
                "uploaded_at": int(time.time())}
        _write_json(mdir / "meta.json", meta)
        self.send_json(200, {"ok": True, "material": meta})

    def handle_prep(self, email: str) -> None:
        """点「备课」（SPEC-009 R7）：状态先变 prepping 再进队列——重试立刻被 409 挡住，
        资料库也马上看得到「备课中」。真正的活在后台队列里串行跑。"""
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        except Exception:
            body = {}
        mid = str(body.get("id", ""))
        if not LESSON_NAME.fullmatch(mid):
            self.send_json(400, {"error": "材料号不对"})
            return
        accounts = self.server.accounts
        mdir = Path(accounts.dir) / accounts.account_id(email) / "materials" / mid
        if not mdir.is_dir():
            self.send_json(404, {"error": "没有这个材料"})
            return
        with self.server.stop_lock:   # 和「更新」「退出」决定停下互斥：服务已经要停了还收，这一集就没人跑、停在「备课中」
            if self.server.exit_code:
                self.send_json(409, {"error": "体验版正在更新或者退出，现在不收备课，回头再点一次"})
                return
            meta = _read_meta(mdir)
            if meta.get("state") == "prepping":
                self.send_json(409, {"error": "正在备课，不用重复点"})
                return
            if meta.get("state") == "done":
                self.send_json(400, {"error": "这集已经备好了"})
                return
            meta.pop("failed_step", None)
            meta.update({"state": "prepping", "prepping_since": int(time.time()), "error": None})
            _write_json(mdir / "meta.json", meta)
            self.server.prep_queue.put((email, mid))
        self.send_json(200, {"ok": True})

    def handle_material_delete(self, email: str) -> None:
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        except Exception:
            body = {}
        mid = str(body.get("id", ""))
        if not LESSON_NAME.fullmatch(mid):
            self.send_json(400, {"error": "材料号不对"})
            return
        accounts = self.server.accounts
        mdir = Path(accounts.dir) / accounts.account_id(email) / "materials" / mid
        if not mdir.is_dir():
            self.send_json(404, {"error": "没有这个材料"})
            return
        if self._meta_state(mdir) == "prepping":
            self.send_json(409, {"error": "正在备课，等它跑完再删"})
            return
        shutil.rmtree(mdir)
        self.send_json(200, {"ok": True})

    def handle_material_script(self, email: str) -> None:
        """给材料补传／换讲稿文件（SPEC-009 v6：讲稿是传文件，不是粘贴；TXT、PDF、MD）。
        音频传上来没带讲稿的，在这里补上再备课；同一材料后传的顶掉先传的（md/txt 都存成 script.txt）。"""
        q = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
        mid, filename = q.get("id", ""), q.get("filename", "")
        ext = Path(filename).suffix.lower()
        if ext not in (".txt", ".pdf", ".md"):
            self.send_json(400, {"error": "讲稿只收 TXT、PDF、MD 文件"})
            return
        accounts = self.server.accounts
        mdir = Path(accounts.dir) / accounts.account_id(email) / "materials" / mid
        if not mdir.is_dir():
            self.send_json(404, {"error": "没有这个材料"})
            return
        if self._meta_state(mdir) == "prepping":
            self.send_json(409, {"error": "正在备课，等它跑完再换讲稿"})
            return
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            self.send_json(400, {"error": "没收到文件"})
            return
        if length > 2 * 1024 * 1024:
            self.send_json(413, {"error": "讲稿文件太大了，最大 2MB"})
            return
        data = self.rfile.read(length)
        for f in mdir.glob("script.*"):
            f.unlink()
        (mdir / ("script.pdf" if ext == ".pdf" else "script.txt")).write_bytes(data)
        self.send_json(200, {"ok": True})

    def library(self, email: str | None) -> dict:
        """侧边栏的数据（SPEC-009 R8）。已登录：该账号的材料（带状态）＋自己的课＋公共库的课；
        匿名：只有公共库的课，材料区为空（R1 放访客直接听）。user 字段让页面知道现在是哪位（匿名为 null）。"""
        accounts = self.server.accounts
        materials = []
        lessons = []
        names = set()

        def collect_lessons(ldir: Path, private_scope: str = "") -> None:
            if not ldir.is_dir():
                return
            for lesson_file in sorted(ldir.glob("*/lesson.json")):
                if lesson_file.parent.name in names:
                    continue  # 和公共库重名：自己的优先
                try:
                    d = json.loads(lesson_file.read_text(encoding="utf-8"))
                except Exception:
                    continue
                sentences = d.get("sentences") or []
                lessons.append({
                    **_progress_info(lesson_file),
                    **({"privateScope": private_scope} if private_scope else {}),
                    "lesson": lesson_file.parent.name,
                    "title": d.get("title") or lesson_file.parent.name,
                    "source": d.get("source") or "",
                    "sentences": len(sentences),
                    "duration": round(max((s.get("end") or 0) for s in sentences), 1) if sentences else 0,
                    "sections": len(d.get("sections") or []),
                })
                names.add(lesson_file.parent.name)

        if email:  # 材料只属于账号；访客没有材料区
            base = Path(accounts.dir) / accounts.account_id(email)
            order = {"prepping": 0, "failed": 1, "new": 2}
            mdir = base / "materials"
            if mdir.is_dir():
                for meta_file in sorted(mdir.glob("*/meta.json")):
                    meta = _read_json(meta_file)
                    if not meta or meta.get("state") == "done":
                        continue
                    if meta.get("state") == "prepping" and meta.get("prepping_since"):
                        meta["prepping_for"] = int(time.time() - meta.get("prepping_since"))
                    meta["has_script"] = any((meta_file.parent / f"script.{e}").exists() for e in ("txt", "pdf"))
                    materials.append(meta)
            materials.sort(key=lambda m: (order.get(m.get("state"), 9), -(m.get("uploaded_at") or 0)))
            collect_lessons(base / "lessons", accounts.account_id(email))
        collect_lessons(self.server.shared_root / "lessons")
        return {"user": email, "materials": materials, "lessons": lessons}

    @staticmethod
    def _meta_state(mdir: Path) -> str:
        return _read_meta(mdir).get("state") or ""

    # ---------- 换版本（SPEC-008：本地模式和体验版的网站） ----------

    def version_state(self) -> dict:
        """给页面：服务是哪一版（页面拿它判断自己旧没旧，不显示）、有没有一版等他点「更新」、上一次没换成的那句话；
        hosted 告诉页面要不要叫资料库侧边栏（library.js）。
        钉住的是哪个提交不给——给了就可能被印到屏幕上（SPEC-008 R9）。
        线上（对外模式、目录里没有体验版标记）恒报 hosted、无更新（SPEC-009 R4）；体验版的网站照本地的规矩报 stable。"""
        server: Server = self.server  # type: ignore[assignment]
        stable = stable_copy.is_stable(ROOT)
        if server.hosted and not stable:
            return {"version": server.version, "copy": "hosted", "hosted": True,
                    "update": {"waiting": False, "what": ""}, "failed": None}
        invite = stable_copy.read_json(ROOT / stable_copy.INVITE) if stable else None
        waiting = bool(invite and server.managed and invite.get("commit") != server.version)
        last = stable_copy.read_json(ROOT / stable_copy.OUTCOME) if stable else None
        return {"version": server.version, "copy": "stable" if stable else "dev", "hosted": server.hosted,
                "update": {"waiting": waiting, "what": (invite or {}).get("what", "") if waiting else ""},
                "failed": last.get("said") if last and not last.get("ok") else None}

    def update(self) -> None:
        """他点了「更新」：先回话，再停服务，退出码 7 告诉 stable_copy.py run 去换版本。
        没有要换的就拒绝：不许「成功地什么都不做」——服务停了、页面白了，他什么也没得到。"""
        if not self.version_state()["update"]["waiting"]:
            self.send_json(409, {"error": "现在没有要换的新版本。"})
            return
        self.stop_service(stable_copy.EXIT_UPDATE, "更新")

    def quit(self) -> None:
        """他点了「退出」（SPEC-008 R13）：先回话，再停服务，退出码 8 告诉 stable_copy.py run 别再把它拉起来。"""
        self.stop_service(stable_copy.EXIT_QUIT, "退出")

    def stop_service(self, code: int, action: str) -> None:
        """「更新」「退出」是同一个动作：先回话，再让服务以退出码 code 停下。
        正在备课就不停（R13）：服务一停，备课的子进程没人管，这份材料的状态就停在「备课中」（重试、删除都被挡住），
        要等下一份服务起来才清账（settle_interrupted_preps）。
        查「有没有在备课」和记下「要停了」在锁里一口气做完，handle_prep 收备课也在同一把锁里——两头同时发生，
        要么备课先进来、这里拒绝，要么这里先决定停、备课不收；不会有「收下了却没人跑」的那一集。"""
        server: Server = self.server  # type: ignore[assignment]
        with server.stop_lock:
            prepping = server.prep_queue is not None and server.prep_queue.unfinished_tasks
            if not prepping:
                server.exit_code = code
        if prepping:
            self.send_json(409, {"error": f"正在备课，等它备完再{action}。"})
            return
        self.send_json(202, {"ok": True})
        threading.Thread(target=server.shutdown, daemon=True).start()  # 在别的线程里等 serve_forever 收摊

    def from_other_site(self) -> bool:
        """这个 POST 是不是别的网站的页面借他的浏览器发来的（SPEC-008 R15）。浏览器发的 POST 带 Origin，
        不是本站的 Origin 就是别的网页；命令行工具（curl、stable_copy.py stop）不带，照旧放行。
        比的是「主机:端口」，不比 http/https——体验版只在 http 上，线上根本没有这两个接口。"""
        origin = self.headers.get("Origin")
        return bool(origin) and origin.rsplit("://", 1)[-1] != self.headers.get("Host")

    # ---------- 应答的小工具 ----------

    def serve_file_bytes(self, path: Path, ctype: str) -> None:
        try:
            raw = path.read_bytes()
        except OSError:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def send_json(self, code: int, data: dict, cookie: str | None = None, raw_cookie: str | None = None,
                  close: bool = False) -> None:
        close = self.drain_body(close)         # 没读的请求体先读完，不然拒绝的那句话可能到不了
        raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        if close:
            self.send_header("Connection", "close")
        if cookie:  # 登录成功发会话 cookie：30 天、HttpOnly、SameSite=Lax；HTTPS 后面加 Secure（SPEC-009 R1）
            parts = [f"{SESSION_COOKIE}={cookie}", "Path=/", "HttpOnly", "SameSite=Lax", f"Max-Age={SESSION_MAX_AGE}"]
            if self.server.secure_cookie:
                parts.append("Secure")
            self.send_header("Set-Cookie", "; ".join(parts))
        if raw_cookie:
            self.send_header("Set-Cookie", raw_cookie)
        self.end_headers()
        self.wfile.write(raw)
        if close:
            self.close_connection = True

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        pass  # 安静点


def make_server(port: int = stable_copy.DEV_PORT, managed: bool = False, hosted_config: dict | None = None) -> Server:
    """hosted_config：{"invite": 邀请码, "data_dir": 数据目录, "secure_cookie": bool, "bind": 绑哪个地址,
    "shared_root": 公共课库的根（可选）}——给了就起对外模式（访客直接进，上传备课才要登录）。bind 默认 127.0.0.1；
    Caddy 跑在 docker 容器里的机器上要写 "0.0.0.0"（容器经网桥 172.x.0.1 才够得着宿主机；对外仍靠轻量防火墙只放 80/443/22）。
    shared_root 不给就是 <data_dir>/shared（线上）；本机两份（体验版、开发版）给仓库根，公共课就是仓库里的 lessons/。"""
    import accounts
    host = (hosted_config or {}).get("bind") or "127.0.0.1"
    server = Server((host, port), partial(RangeHandler, directory=str(ROOT)))
    server.version = stable_copy.head(ROOT)
    server.managed = managed
    if hosted_config:
        server.hosted = True
        server.hosted_config = hosted_config
        server.accounts = accounts.Accounts(hosted_config["data_dir"], invite_code=hosted_config["invite"])
        server.secure_cookie = bool(hosted_config.get("secure_cookie"))
        shared = hosted_config.get("shared_root")
        server.shared_root = Path(shared) if shared else Path(server.accounts.dir) / "shared"  # 公共课库（R14）：匿名访客听的就是它
        settle_interrupted_preps(server)   # 端口已经占上了：这份才是正主，上一份留在「备课中」的由它清（SPEC-009 R7）
        server.prep_queue = queue.Queue()
        threading.Thread(target=_prep_worker, args=(server,), daemon=True).start()
    return server


def load_hosted_config(path: Path) -> dict:
    cfg = json.loads(path.read_text(encoding="utf-8"))
    return {"invite": str(cfg["invite"]),
            "data_dir": path.parent / cfg.get("data_dir", "server-data"),
            "shared_root": path.parent / cfg["shared_root"] if cfg.get("shared_root") else None,
            "secure_cookie": bool(cfg.get("secure_cookie", False)),
            "port": int(cfg.get("port", 8790)),
            "bind": str(cfg.get("bind", "127.0.0.1"))}


def port_arg(argv: list[str]) -> int | None:
    """--port N；本地模式也认老写法「serve.py 8766」。"""
    if "--port" in argv:
        return int(argv[argv.index("--port") + 1])
    rest = [a for a in argv if not a.startswith("--")]
    return int(rest[0]) if rest else None


if __name__ == "__main__":
    if sys.stdout is not None:        # pythonw 起的话没有 stdout，reconfigure 会报错（实验三）
        sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)  # type: ignore[attr-defined]
    argv = sys.argv[1:]
    hosted = "--hosted" in argv
    hosted_config = None
    if hosted:
        config_path = ROOT / "server-config.json"
        if not config_path.is_file():
            print(f"缺 {config_path.name}（对外模式的配置，不进仓库）：照 deploy/server-config.example.json 写一份。")
            sys.exit(2)
        hosted_config = load_hosted_config(config_path)
    port = port_arg(argv) or (hosted_config["port"] if hosted_config else stable_copy.DEV_PORT)
    refusal = stable_copy.port_refusal(ROOT, port)
    if refusal:
        print(refusal)
        sys.exit(2)
    try:
        server = make_server(port, managed="--managed" in argv, hosted_config=hosted_config)
    except OSError:
        print(f"{port} 端口被别的服务占着，多半是体验版或者播放器还开着。把它关了再起。")
        sys.exit(1)
    if hosted:
        how = "页面右上角「退出」就停止" if "--managed" in argv else "关掉这个窗口就停止"
        print(f"网站已起：http://localhost:{port}/　（访客直接进，不用登录；登录页在 /login。{how}）")
    else:
        print(f"播放器地址：http://localhost:{port}/web/　（关掉这个窗口就停止）")
    if "--open" in argv:
        webbrowser.open(stable_copy.page_url(port))
    server.serve_forever()
    server.server_close()
    sys.exit(server.exit_code)
