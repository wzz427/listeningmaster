# 开发环境

> 答什么：在这台电脑上开发要用到哪些环境和工具、各管什么、装在哪；换一台电脑从零搭起来按什么顺序；这台 Windows 上的命令行有哪些坑。
> 谁何时读：第一次在这个仓库干活；换电脑；装包、升级包之前；命令行出了怪事（乱码、反斜杠丢了、包冲突）时。
> 怎么变短：只写现在装着、用着的；换掉的工具写一句进 `docs/decisions.md`，这里删掉。踩坑的完整经过住 `docs/lessons.md`，这里只留一句和修法。

## 一张表看全

| 东西 | 在哪 · 什么版本 | 管什么 |
|---|---|---|
| 电脑 | Windows 11 家庭中文版（笔记本，2026-10-29 换机，用户名没变、绝对路径照用）；显卡 RTX 5070 Laptop（12GB 显存，本项目用不上：识别和模型都在云上） | — |
| Python | conda 环境 pywork：`C:\Users\wzzpk\.conda\envs\pywork\python.exe`，Python 3.12。**不在 PATH 上**，一律用绝对路径调；不用系统 Python，不另建环境 | 备课程序、本地服务、全部测试 |
| dashscope 1.25 | pywork 里 | 百炼：录音文件识别、临时存储、机器耳朵、Emily 朗读 |
| openai 3.3 | pywork 里 | 按 OpenAI 兼容接口调 DeepSeek 和百炼的文字模型（`pipeline/llm.py`） |
| pypdf 6.18 | pywork 里 | 读 BBC 讲稿 PDF |
| numpy 2.4 | pywork 里 | 算音量（句子边界、验声音） |
| wordfreq 3.1 | pywork 里 | 发音词典的常用词排名 |
| imageio-ffmpeg 0.6 | pywork 里，自带一个独立的 ffmpeg | 转音频、切片段。**不要** `conda install ffmpeg`（见「坑」） |
| playwright 1.59 + chromium | pywork 里，chromium 已下载 | 播放器自动检查 `tests/test_player.py` |
| Pillow 12.2 | pywork 里（2026-12-10 前是别的包顺带装的，本仓从这天起自己用它，所以写进来） | 画桌面图标的图案 `pipeline/draw_shortcut_icon.py`（`tests/test_stable_copy.py` 也读它） |
| websockets 16.0 | pywork 里 | 口语实验 `pipeline/speak_lab.py` 的桥：一头接浏览器的页、一头连百炼 Realtime |
| Google Chrome | `C:\Program Files\Google\Chrome\Application\chrome.exe` | 验声音 `tests/test_audio.py` 用真的 Chrome（和 owner 一样） |
| fonttools 4.62 + brotli 1.2 | pywork 里 | 查字体里有没有某个字符、裁字体（做音标字体用的，见下） |
| git 2.52 | Git for Windows | 版本管理。本地分支 master |
| Gitee 备份 | 远端 `gitee`：私有库 `wzz427/listening-master-backup`（owner 2026-09-28 建），走 `~/.ssh/config` 里专门的 `gitee_wzz427` 钥匙（和服务器钥匙不共用） | 异地备份（双远端之一）：提交后顺手 `git push gitee master && git push github master`（/wrap 第 4 步含它）。密钥和 server-data 不在 git 里，推上去的不泄密 |
| GitHub 备份 | 远端 `github`：**公开库** `wzz427/listeningmaster`（owner 2026-09-29 建，拍板公开：仓库里的 BBC 素材定位是 sample，D51），走专门的 `github_wzz` 钥匙（GitHub 上登记名 agent-access） | 异地备份（双远端之二）。owner 自建的听力材料库不进这个仓库（D51） |
| 发音词典 | 仓库外并排的 `WordsAudio/`（和 `ListeningMaster/` 同在 `BayesAPP/` 下，2026-10-25 搬家后的大本营） | 5 万词的谷歌英音，备课时拷用（SPEC-007 R5）。分两层（D66）：`google_en-GB/` 是冻结的公共核心，本仓只读；`ListeningMaster/bailian_emily/` 是本仓自己的定制区，可以写。会往冻结核心里写的 `tts.py library` 不许擅跑——它自己也会拒绝，要带 `--allow-write`（`CLAUDE.md`「环境与命令」） |
| 密钥文件 | 仓库根目录 `api-keys.txt`，不进仓库 | 百炼、DeepSeek 的密钥（`docs/architecture.md`「密钥」）。另有一份全机开发密钥总账 `开发密钥.md`（owner 2026-09-29 要的，第二版按平台重组：SSH 四把、OSS 两对、网关/哨兵凭证、恢复用私钥原文；大模型钥匙只记位置不收值；同在 .gitignore 第一区，不入仓库） |
| 翻墙工具 | 这台电脑上有 | **只**在建发音词典时要用；别的一律不许依赖（SPEC-000 R1） |
| ZCode | owner 用它和 AI 一起开发（2026-09-26 从 Claude Code 移交过来） | 自动读仓库根的 `AGENTS.md`（指针和红线，决策 D36）；收尾命令 `/wrap` 在 `.zcode/commands/wrap.md`；改界面按真正的前端设计标准做（CLAUDE.md） |

## 端口

| 端口 | 谁用 |
|---|---|
| 8790 | **体验版**的网站：双击桌面图标「听力体验版」（备用入口 `start-trial.bat`），owner 测新版本用（D55、D62）。登录和学习记录按 `localhost:8790` 存在浏览器里，不能换。开发版旁边有体验版时拿 8790 会被拒绝；服务器上也用这个端口（Caddy 反代过来） |
| 8766 | claude 在开发版里自己看播放器：`pipeline/serve.py 8766`（本地模式，`tests/test_player.py` 同款） |
| 8791 | claude 在开发版里自己看网站：`pipeline/serve.py --hosted`（读仓库根 gitignore 的 server-config.json，公共课就是仓库里的 lessons/） |
| 8799 | `tests/test_player.py` 自己起的服务 |
| 8798 | `tests/test_audio.py` 自己起的服务 |
| 8770 | 口语实验页（`pipeline/speak_lab.py` 的 HTTP：页面、提示词），本地实验用，不进对外版 |
| 8771 | 口语实验页的 WebSocket 桥（网页 ⇄ 百炼 Realtime） |
| 随机空闲端口 | `tests/test_stable_copy.py`、`tests/test_hosted_frontend.py`，和换版本时试起新版本的那一次 |

测试各用各的端口，owner 开着体验版时也能跑测试。owner 用的是体验版，claude 改开发版不影响他；新版本经页面上的「更新」过去（`specs/SPEC-008-stable-and-dev.md` 操作手册）。

## 换一台电脑从零搭

1. 装 Miniconda（或 Anaconda），建环境：`conda create -n pywork python=3.12`。
2. 装包：`<pywork python> -m pip install dashscope openai pypdf numpy wordfreq imageio-ffmpeg playwright fonttools brotli websockets pillow`，再 `<pywork python> -m playwright install chromium`。装完 `<pywork python> -m pip check`，要显示没有冲突。
3. 装 Google Chrome（验声音要用）。
4. 拷仓库；在根目录放 `api-keys.txt`，里面 `#qwen` 下一行是百炼的密钥、`#deepseek` 下一行是 DeepSeek 的。只在程序里读，不许打印、不许 cat（CLAUDE.md 红线）。
5. 发音库：把 `WordsAudio/` 整个拷过来（旧电脑上那份；没有旧电脑就经收件箱向维护方 WordsStudy 要一份）。**不要跑 `pipeline/tts.py library` 重取**：它往冻结的公共核心 `google_en-GB/` 里写，不带 `--allow-write` 它会拒绝运行；真要动公共核心得维护方审阅加 owner 批准；本仓自己的定制区 `ListeningMaster/bailian_emily/` 随 `WordsAudio/` 一起拷过来（`CLAUDE.md`「环境与命令」）。
6. 自检：`tests/test_docs.py`（不到 1 秒）→ `tests/test_player.py`（不到 1 分钟，全过）→ `tests/test_hosted_frontend.py`（约 20 秒）→ `tests/test_stable_copy.py`（约一分钟）。要验声音再跑 `tests/test_audio.py`。
7. 建体验版：`<pywork python> pipeline/stable_copy.py setup`（要求上一步两份测试全过），再 `shortcut` 把「听力体验版」图标放到桌面。之后双击图标打开体验版网站（8790）。
8. 本机网站的配置：仓库根放一份 `server-config.json`（照 `deploy/server-config.example.json`，gitignore 挡着）——claude 看网站（8791）用它，体验版那份 setup 自己建。

家长和孩子那边只要浏览器，用线上 https://listening.app.bayescode.com ，不用在他们电脑上装任何东西（D55：用户全用线上版）。

## 装包、升级包之前

- 先 `<pywork python> -m pip install --dry-run <包>`，看它会不会顺手降级别的包；有降级就别装，换个办法。2026-09-22 装 gTTS 把 click 降到 8.1.8，和 typer 冲突（`docs/lessons.md`），已卸掉、click 装回 8.5.0。
- 装完跑 `pip check` 和 `tests/test_player.py`。
- 新装的包写进上面的表和「从零搭」第 2 步。

## 这台电脑上的坑（完整经过在 `docs/lessons.md`）

| 症状 | 修法 |
|---|---|
| 终端里中文变成乱码，或者 `UnicodeEncodeError: 'gbk' codec can't encode` | 程序入口加 `sys.stdout.reconfigure(encoding="utf-8")`（仓库里的程序都加了）；临时用 `python -c` 打印中文或音标时，前面加 `PYTHONIOENCODING=utf-8` |
| `conda install ffmpeg` 报 `UnicodeDecodeError('gbk'...)` 后整体回滚 | 用 imageio-ffmpeg 自带的 ffmpeg（`pipeline/slicing/audio.py`）；没有 ffprobe，用 `ffmpeg -i` 读信息 |
| 在 claude 的 Bash 里用 heredoc 写含反斜杠的 Python 脚本，`\\n` 变成了换行、替换位置差一个字符 | 这里的 Bash 会把 `\\` 吃成 `\`，加了引号的 heredoc 也一样；要写反斜杠一律用 Edit 工具逐处改 |
| 用 `python -m http.server` 起服务，点下一句只能听到第一句 | 它不支持从文件中间取一段；用 `pipeline/serve.py` |
| Bash 里没有 `bc` | 算时间用 Python |
| 编辑器（Pyright）报 `Cannot access attribute "reconfigure" for class "TextIO"`、`Import "tts" could not be resolved` | 误报：程序运行时把 `pipeline/` 加进了搜索路径，`sys.stdout` 运行时有这个方法；不用改 |
| 两个本地服务同时占着 8790，不报错，请求随机分给新旧两个 | Python 自带的 HTTPServer 在 Windows 上打开了「地址可复用」；`pipeline/serve.py` 已关掉。别的地方起服务也要注意 |
| bat 运行中被改写（比如换版本时），命令行执行出乱码命令 | 命令行会从旧位置接着读 bat；调程序的那一行末尾加 `& exit /b`，循环放进 Python（`start-player.bat`） |
| 密钥差点进了对话 | 任何情况下都不打印、不 cat、不 grep 密钥文件，读取只走 `pipeline/keys.py` |

## 做过一次、以后可能再做的操作

- **裁音标字体**（2026-09-23，`web/fonts/noto-serif-ipa-400.woff2`）：从 notofonts 的 GitHub 取完整的 `NotoSerif-Regular.ttf`，用 fonttools 带的 pyftsubset 裁到只剩英文字母和音标符号：
  `pyftsubset NotoSerif-Regular.ttf --unicodes="U+0020-007E,U+00E6,U+00E7,U+00F0,U+014B,U+0250-02AF,U+02B0-02FF,U+0300-036F,U+03B8,U+1D4A,U+203F,U+2019" --flavor=woff2 --layout-features='kern,mark,mkmk,ccmp' --output-file=noto-serif-ipa-400.woff2`
  （pyftsubset 在 pywork 的 `Scripts` 目录里。）要显示别的特殊符号，先用 fonttools 查字体里有没有：`TTFont(文件).getBestCmap()` 里有那个字符的编号才算有。选 Noto Serif 是因为它没有保留字体名，裁过以后照样叫这个名字不违反许可；Charis SIL 有保留字体名，裁过就得改名。
- **比较两个模型写的内容**：`pipeline/compare_models.py`，结果写到 `lessons/<课>/model_compare.md`。
