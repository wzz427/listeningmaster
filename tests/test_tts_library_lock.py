"""建库命令的锁（SPEC-007 R5、决策 D66）。

`pipeline/tts.py library` 会往发音库的公共核心里写（取音，还覆盖库根的 words.txt、README.txt）。公共核心 2026-12-14 起冻结，
所以它默认拒绝运行、退出码 2，只打一段话说清为什么、该走哪条路；带上 --allow-write 才真取。

不连网、不碰真的发音库：把 tts.py 单独拷进临时目录，它算出来的库路径（仓库并排的 WordsAudio/）就落在临时目录里；
取音和词表都换成假的。期望值在这里写死，不从 tts.py 里取。

跑法：<pywork python> tests/test_tts_library_lock.py   （约 1 秒）
"""

import shutil
import subprocess
import sys
import tempfile
import types
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
failures: list[str] = []
passes: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    (passes if ok else failures).append(name)
    print(f"  {'通过' if ok else '未通过'}　{name}" + (f"　{detail}" if detail else ""))


tmp = Path(tempfile.mkdtemp(prefix="lm-tts-lock-"))
try:
    # 临时仓库里只有一份 tts.py：它的 LIBRARY 算出来是 tmp/WordsAudio，怎么跑都碰不到真的发音库
    repo = tmp / "ListeningMaster"
    (repo / "pipeline").mkdir(parents=True)
    shutil.copyfile(ROOT / "pipeline" / "tts.py", repo / "pipeline" / "tts.py")
    lib = tmp / "WordsAudio"

    # 一、照人会在命令行里跑的样子：没带 --allow-write
    p = subprocess.run([sys.executable, str(repo / "pipeline" / "tts.py"), "library", "--top", "5"],
                       capture_output=True, timeout=180)
    out = p.stdout.decode("utf-8", "replace")
    check("命令行没带开关：拒绝运行，退出码 2", p.returncode == 2, f"退出码 {p.returncode}")
    check("命令行没带开关：库一个文件都没建", not lib.exists())
    check("拒绝的话说了为什么（公共核心冻结）", "冻结" in out)
    check("拒绝的话指了补音的路（本仓自己的定制区）", "ListeningMaster/bailian_emily" in out)
    check("拒绝的话指了改公共核心的路（经收件箱找维护方）", "维护方" in out and "收件箱" in out)
    check("拒绝的话说了获批以后怎么跑", "--allow-write" in out)

    # 二、直接调函数：带了钥匙真往（临时的）库里写——证明上面几条不是因为命令本来就跑不动
    sys.path.insert(0, str(repo / "pipeline"))
    import tts  # noqa: E402

    words = ["alpha", "beta", "gamma", "delta", "epsilon"]
    sys.modules["wordfreq"] = types.SimpleNamespace(top_n_list=lambda lang, n: words[:n])   # 常用词排名用假的
    tts.fetch = lambda source, word, tries=3: bytes(2000)                                  # 不连谷歌
    check("函数没带钥匙：返回 False，库还没建", tts.library(3) is False and not lib.exists())

    took = tts.library(3, allow_write=True)
    made = sorted(x.name for x in (lib / "google_en-GB").glob("*.mp3")) if (lib / "google_en-GB").exists() else []
    check("函数带了钥匙：真取了，写进（临时）库", took is True and made == ["alpha.mp3", "beta.mp3", "gamma.mp3"], "、".join(made))
    check("函数带了钥匙：词表和说明也写了", (lib / "words.txt").exists() and (lib / "README.txt").exists())

    # 三、库里已经有别人写的东西时，没带钥匙再跑：一个字节不动
    (lib / "README.txt").write_text("维护方 2026-11-13 加的一段\n", encoding="utf-8")
    before = {x.relative_to(lib): x.read_bytes() for x in lib.rglob("*") if x.is_file()}
    tts.library(3)
    after = {x.relative_to(lib): x.read_bytes() for x in lib.rglob("*") if x.is_file()}
    check("库里已有东西、没带钥匙再跑：一个字节不动", before == after, f"{len(before)} → {len(after)} 个文件")
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print(f"\n通过 {len(passes)} 项，未通过 {len(failures)} 项")
sys.exit(1 if failures else 0)
