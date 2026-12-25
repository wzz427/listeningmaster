# 技术架构

> 查文件归属、数据怎样传递、浏览器请求和服务依赖时读。按症状找入口看[业务场景](task-guide.md)，决定先做什么看[执行计划](slicing-and-learning-plan.md)。
> 改文件布局、课程格式、接口或外部服务时更新本页。保留「每一集的文件」和「课程文件」两表的结构，`tests/test_docs.py` 按列读取。实际检查范围见[开发流程](workflow.md)。
> 怎么变短：只写现在的结构；换掉的写一句进 `docs/decisions.md`，这里删掉。

## 数据从录音到学习记录

```text
开发版课目录                   网站账号下的材料
  │                              │ 手动点备课，排队，复制到临时工作目录
  └────────── MP3 和可选讲稿 ──────┘
                     ↓
        pipeline/slicing/run.py
        转码、识别 → 有讲稿对齐 / 无讲稿还原
        → 调整边界、复听、人工修正
                     ↓
        timeline.json（含 engine）及质量报告
                     ↓
        pipeline/teach.py
        中文、话题段、生词、词卡、预热及朗读
                     ↓
        lesson.json + audio.m4a + tts/
                     ↓
        pipeline/serve.py 读取课程并提供接口
                     ↓
        web/app.js 播放、点词、记录    web/library.js 选课与资料库
                     ↓
        当前浏览器 localStorage → 导出本课学习记录
```

- **一句和一段**。引擎确定一句的文字、说话人和时间。`teach.py` 另按话题把正文句子组织成段，补入每词的 `key`、每句的 `zh` 和 `notes`。浏览器按成课文件播放，点词补查、展开和现读才调用对应服务。音量淡入淡出和句末停在浏览器执行。
- **目录归属**。命令行使用开发版课目录。网站由 `_run_prep` 备课，成功后成课目录移入当前账号。登录用户优先用自己同名的课，访客仅取公共课库。开发版或体验版本机的公共课目录取决于 `shared_root`。正式版公共课与账号材料独立保存。
- **版本与记录**。`engine` 标记切割算法版本。`recording` 是播放用 M4A 的 SHA-256，`timelineVersion` 是按顺序取每句的编号、起止、角色、原文及每个词的文字与时间生成的 SHA-256。后两者分别回答播放文件是否相同、句子和词位是否相同。编号本身只在当版有效。学习动作只存在浏览器，没有随账号同步。复用与重切检查见[第一阶段](slicing-and-learning-plan.md)。
- **对照定位**。先比原录音和 `timeline.json`，再比 `lesson.json`，最后听浏览器实播。只更新切割结果不会自动更新已生成课程。

## 目录

切割专项的历史依据见[首轮复查](research/2026-12-25-slicing-review.md)和[第三批复验](research/2026-12-25-slicing-repair.md)。旧编号只在当版内有效。真实播放、重切前后的学习记录与共用浏览器的检查见[第二阶段复查](research/2026-12-25-learning-records-review.md)。

| 位置 | 干什么 | 规格 |
|---|---|---|
| `demand.md` | owner 的需求原话、优先级、不做什么、约束 | — |
| `AGENTS.md` | ZCode 自动读到的入口：指针、开机三步、红线摘录；第一读物仍是 `CLAUDE.md`（决策 D36） | — |
| `idea.txt` | owner 起步时写的最初想法，只作历史 | — |
| `specs/` | 规格：`SPEC-000-overview.md` 是总需求和模块表，其余一块一份；`SPEC-template.md` 是空模板 | — |
| [业务场景索引](task-guide.md) / [执行计划](slicing-and-learning-plan.md) | 索引按任务定位规则、代码和验证。计划维护下一阶段顺序与交付物。进度在[交接](handoff.md)，未结项在[待办](debts.md) | D67 |
| `docs/` | [开发流程](workflow.md)、[环境](environment.md)、[三版手册](copies-and-release.md)、[上线](deploy-listen-app.md)、[汇报](how-to-report.md)、[决策](decisions.md)、[故障](lessons.md)、[课程](listening-led-course.md)、[功能介绍](project-feature-introduction.md)。`research/` 放调研，`refs/` 放参考快照，`history/` 放历史交接与待办 | — |
| `materials/<课>/` | 原始素材：音频、讲稿、练习 | SPEC-002 |
| `lessons/<课>/` | 备好的一集，见下面「每一集的文件」 | SPEC-002 |
| `pipeline/slicing/` | [语义切割引擎](../specs/SPEC-012-slicing-engine.md)。有讲稿和无讲稿两路共用前后处理，当前版本从 `version.py` 读 | SPEC-003、004、012、013 |
| `pipeline/slicing/audio.py` | 转音频：16k 单声道 wav（识别、量音量用）、m4a（播放器用）；用 imageio-ffmpeg 自带的 ffmpeg | SPEC-002 |
| `pipeline/slicing/asr_probe.py` | 上传临时存储、调百炼录音文件识别，存 `asr_raw.json` | SPEC-003 |
| `pipeline/slicing/transcript.py` | 从 BBC 讲稿 PDF／TXT 读出「谁说了什么」 | SPEC-003 |
| `pipeline/slicing/align.py` | 识别结果对齐讲稿、说话人、片头片尾、切句，写 `timeline.json`、`align_report.md`（有讲稿走这条） | SPEC-003 |
| `pipeline/slicing/no_transcript.py` | 无讲稿路的对齐（SPEC-013）：拼词、巨词大模型加空格＋词频兜底、编号归并起名、同人半句合并，同样写 `timeline.json`、`align_report.md`；大模型回答缓存 `llm_cache.json` | SPEC-013 |
| `pipeline/slicing/refine_bounds.py` | 按音量精修句子起止，写 `bounds_report.md` | SPEC-004 |
| `pipeline/slicing/ear.py` | 机器耳朵：一段声音交给百炼 `qwen-audio-3.1-asr-flash` 听出是哪些词，直连 HTTP＋Base64 上传，带限流重试与静音处理 | SPEC-004 |
| `pipeline/slicing/ear_bounds.py` | 机器耳朵查每句开头结尾、往外挪，最后照 `bounds_manual.json`、`speaker_manual.json` 改，写 `ear_report.md`；真听过的片段记进 `ear_cache.json` | SPEC-004 |
| `pipeline/slicing/run.py` | 切割入口按有无讲稿选分支，写 `quality_report.md`。退出码 10 音频或缓存、20 识别、30 其他、31 讲稿格式、32 对齐不足、33 无可用正文、34 时间轴异常。服务按码提示，只有成功后才生成课程 | SPEC-012、SPEC-013 |
| `pipeline/slicing/quality.py` | 检查八成匹配线、正文、时间顺序、录音范围与静音，汇总切点变化 | SPEC-012 |
| `pipeline/slicing/slice_workspace.py` | 核对录音和缓存文件，管理临时副本、结果替换与重试缓存。只有完整切割才更新旧时间轴 | SPEC-012 |
| `pipeline/slicing/version.py` | 引擎版本唯一出处，`timeline.json` 的 engine 字段从这读 | SPEC-012 |
| `pipeline/slicing/revision.py` | 播放文件和逐句结果的摘要。切割、教学、网站共用 | SPEC-012 |
| `pipeline/slicing/__init__.py` | 包标记＋导览注释 | SPEC-012 |
| `pipeline/measure_bounds.py` | 只看音量量句子边界干不干净，比较改边界前后 | SPEC-004 |
| `pipeline/teach.py` | 读取时间轴和材料元信息，生成中文、分段、生词、词卡、预热和朗读映射，写 `lesson.json`、`teach_raw.json` | SPEC-005、006、007、010 |
| `pipeline/explain.py` | 单词卡的内容：备课时整句写那一行；点词时补查、展开、词组现读；缓存 | SPEC-006 |
| `pipeline/tts.py` | 发音词典（建、查、拷进课程文件夹）、百炼 Emily 合成、抽听页。建库命令 `library` 会往冻结的公共核心里写，不带 `--allow-write` 拒绝运行、退出码 2（决策 D66） | SPEC-007 |
| `pipeline/tts_check.html` | `tts.py check` 用的抽听页模板 | SPEC-007 |
| `pipeline/llm.py` | 调大模型的统一口：deepseek 开头走 DeepSeek，qwen 开头走百炼兼容接口；关掉 deepseek 的思考模式 | SPEC-000 R5 |
| `pipeline/keys.py` | 从 `api-keys.txt` 读密钥，只读进内存 | SPEC-000 R2 |
| `pipeline/serve.py` | 本地播放器服务或网站模式。提供课程文件和点词接口，网站另管访客、登录、上传与备课队列。备课依次执行引擎和教学生成，服务启动时处理被中断的任务 | SPEC-001、008、009、012 |
| `pipeline/speak_lab.py` | 口语实验页的服务端（决策 D52，实验件、不进播放器和对外版）：8770 出页面和陪练提示词（拿 `lesson.json` 的标题、分段、生词、几句原话拼，教学规矩也在提示词里）；8771 当 WebSocket 桥，网页 ⇄ 百炼 Realtime 原样转发，密钥只在这一个进程；`mock` 假模型不花钱走整条事件链；`--selftest omni38\|audio31` 连真模型放一段课程音频验证 | —（实验，正式规格等 A/B 结论） |
| `pipeline/accounts.py` | 邮箱账号（对外版地基）：注册要邀请码、登录发会话、连错锁、密码只存 PBKDF2 哈希；数据住 `server-data/`（不进 git），布局 `server-data/<账号id>/{materials/<材料id>/{audio.*, script.txt, meta.json}, lessons/<课>/}`——材料 meta.json 的 state 就是 SPEC-009 的状态机（new/prepping/done/failed） | SPEC-009 |
| `pipeline/stable_copy.py` | 体验版和开发版：建体验版（自带网站配置和数据目录）、钉版本（要两份测试全过）、换版本（失败退回、留下用出来的数据）、退回上一版、双击后起网站的循环（服务因「更新」停下就换版本再起，因「退出」停下就收摊）；`stop` 关掉开着的体验版网站；`shortcut` 在桌面放「听力体验版」图标；换版本换了图标的文件就叫资源管理器把存的图标作废重读（`icons_changed`，它不会自己发现文件变了）；桌面图标那条路上没有窗口——字写进运行记录、用锁保证只开一份、要他看见的话弹对话框；见下面「三个住处、一套代码」 | SPEC-008 |
| `pipeline/draw_shortcut_icon.py` | 画出桌面图标「听力体验版」的图案（琥珀色的耳机，整机抬在 Windows 盖给快捷方式的小箭头以上），写 `web/art/trial-shortcut.ico`（十一档尺寸，桌面显示的 96 像素那一档是照原样画的）；`--preview <png>` 让系统自己合成一张「桌面上会画成什么样」（带着小箭头）——改图案先拿它给 owner 看，他点头再重写 | SPEC-008 R2、决策 D63 |
| `pipeline/compare_models.py` | 一次性：比较两个模型写的中文和生词判断，出 `model_compare.md` | SPEC-005 |
| `pipeline/ablation_no_transcript.py` | 一次性（2026-11-03）：无讲稿消融——识别原样（`asr_raw.json`）对金样 `timeline.json` 逐词逐句比对，说话人／巨词／预告漏进／碎句四个指标；离线不花钱，细账出 `ablation/`（不进仓库） | —（实验，结论住 `docs/research/2026-11-03-no-transcript-ablation.md`） |
| `web/index.html`、`web/style.css`、`web/app.js` | 播放器，见下面「播放器」 | SPEC-001 |
| `web/listening-progress.js` | 合并录音的实际播放区间，按当前正文判断每段和整课进度，分页面保存播放与求助记录 | SPEC-001、009 |
| `web/record-locations.js` | 本机学习动作与原句快照，查找重切后的对应句，恢复位置和导出 | SPEC-001 |
| `web/login.html` | 登录页（对外模式专用）：注册（要邀请码）／登录（只要邮箱密码，记住了邮箱第二次只输密码），注册成功即登录；底部「先直接体验」直达 /web/（v7：访客默认不经过这页）；自包含样式，不依赖 style.css | SPEC-009 |
| `web/library.js` | 网站模式含体验版。`web/app.js` 依据 `hosted` 或 `copy=hosted` 调用。资料库、选课、账号入口、上传和补讲稿、备课轮询、进度点 | SPEC-009 |
| `web/speak-lab.html` | 口语实验页（决策 D52，自包含单文件）：两个实时语音模型 A/B 一键切换、孩子/大人两种口吻、麦克风收发（AudioWorklet，上行 16k 下行 24k）、实时转写、每轮「接话」延迟、10 分钟封顶、聊完存转写（文本和 JSON）、「事件」面板看原始事件（协议排错用）。只连本地 8771 的桥，不直接连百炼 | —（实验，同 `pipeline/speak_lab.py`） |
| `web/fonts/` | 放在本地的字体：Literata（英文正文）、DM Mono（数字）、Noto Serif 裁出来的音标字体，各带许可证 | SPEC-001 R22、SPEC-006 R8 |
| `web/art/` | 环节进入页（节目卡）的两张固定配图：`warmup.jpg`（开场：调频）、`listen.jpg`（正片：夜听），百炼 qwen-image 生成后转 jpg；换图＝换这两个文件。`trial-shortcut.ico` 是桌面图标「听力体验版」的图案，`pipeline/draw_shortcut_icon.py` 画出来存的（换图案＝改那个脚本、重跑），`stable_copy.py shortcut` 指过去 | SPEC-011 R1、SPEC-008 R2 |
| `tests/test_player.py` | 播放器的自动检查（Playwright），编号对应各规格的 A 编号 | `docs/workflow.md` |
| `tests/test_audio.py` | 录下 Chrome 实播并核对位置、调用识别、生成试听页。目前固定使用 260821 | SPEC-004 |
| `tests/test_tts_library_lock.py` | 建库命令的锁：临时目录里跑 `tts.py library`，不带 `--allow-write` 要拒绝、退出码 2、一个文件不写、话里指了两条路；带钥匙真往临时库里写；不连网、不碰真的发音库 | SPEC-007、决策 D66 |
| `tests/test_slicing.py` | 临时目录离线重放。有讲稿比完整时间轴，无讲稿比对齐输出。另查人工修订、嘉宾归属与检查能否捕获退步 | SPEC-012、013、003 |
| `tests/test_slicing_safety.py` | 用真实样例与模拟服务核对失败提示、单句、正文、人工修订、拆并、同名替换和失败回退 | SPEC-012 |
| `tests/test_resegment.py` | 临时网站重切《Coffee》，用无头浏览器验播放位置、圆点、导出、换版、词卡和旧数据，另验多页保存、实播进度、慢听及登录前后连续性 | SPEC-001、006、012 |
| `tests/make_free_fixtures.py` | 造无讲稿考卷的考题和答案（调一次大模型、几分钱）：识别考题＋`llm_cache`＋free 金样写进 `tests/fixtures/free/`；改了无讲稿的提示词或规则后重跑 | SPEC-013 |
| `tests/test_docs.py` | 文档和代码对不对得上 | `docs/workflow.md` |
| `tests/test_accounts.py` | 账号模块的单元检查（注册、登录、会话、连错锁、密码不落盘），临时目录里跑 | SPEC-009 |
| `tests/test_hosted_server.py` | 对外模式的自动检查：真起服务真发请求——访客免登录（公共课、点词）、上传等账号接口挡 401、注册登录登出、noindex、限流、无「更新」接口 | SPEC-009 |
| `tests/test_hosted_upload.py` | 上传、资料库、删材料的自动检查：真上传假音频字节——类型和大小闸、标题讲稿落盘、两账号隔离、课路径按账号指路 | SPEC-009 |
| `tests/test_hosted_prep.py` | 备课任务的自动检查：假备课命令跑通状态机（排队、备课中挡重复点、成功变课、失败人话原因、重试） | SPEC-009 |
| `tests/test_hosted_frontend.py` | 资料库前端整条用户路的自动检查（Playwright 开真页面）：匿名直接进站听公共课 → 登录注册进站空库待机 → 上传（选错文件的人话）→ 备课轮询到变课高亮 → 点课切换 → 进度点 → 失败重试 → 删除 → 登出 → 被中断的备课在服务重起来以后说「备课被中断了」、点重试备成课 → 体验版网站的「更新」「退出」在、线上没有。全过时把代码指纹记在 `.site-tests-passed.json`（钉版本要它，SPEC-008 R4） | SPEC-009 R8、SPEC-008 R12 |
| `tests/test_stable_copy.py` | 换版本的自动检查：临时目录里造真的仓库和体验版，真的切版本、真的起网站、真的走一遍「点更新 → 停 → 换 → 起回来」；桌面图标那条路也真走一遍（照双击的方式起 pythonw，盯着整棵进程树看有没有看得见的窗口）、只开一份、点退出收摊、备课时点「更新」「退出」都被拒绝、服务要停时不收备课、服务起来先清账（卡在「备课中」的材料改成没备成、没死的备课子进程收掉）、回绝的话带请求体也送得到、放图标、出错不悄悄死掉；图标文件本身也查（尺寸齐全、让开小箭头、和生成脚本画的一样，再让系统照画桌面的取法真取一遍）。对话框换成记下来的桩——不在他屏幕上弹东西。只能在这台 Windows 上跑 | SPEC-008 |
| `start-trial.bat` | 备用入口：旁边有体验版就转去体验版，然后调 `pipeline/stable_copy.py run` 起体验版的网站（8790）并打开浏览器；服务已开着就只开一页浏览器。黑窗口里起，关窗口就是退出。只放英文字符。平时用的入口是桌面图标「听力体验版」（`stable_copy.py shortcut` 放的，没有黑窗口） | SPEC-008 R2 |
| `start-speak-lab.bat` | 双击：起口语实验页（`pipeline/speak_lab.py`）并打开浏览器，关窗口就停。实验件，只放英文字符 | —（D52 实验） |
| `requirements.txt` | 服务器上要装的 Python 包（版本是开发机验证过的一组；wordfreq 只有重建发音词典才要，没列） | SPEC-009 R10 |
| `deploy/Dockerfile`、`deploy/docker-compose.yml`、`deploy/server-config.example.json`、`deploy/caddy-listen-app.conf`、`.dockerignore` | 发布物料（182.92.206.53 容器形态，SPEC-009 v8）：应用镜像（serve.py 对外模式＋备课六步都在容器里）、compose（容器名 listeningapp，密钥/配置/账号数据/备课台/共享发音词库全是挂载卷；`name: listening` 防止和别的 compose 撞项目名）、配置模板（复制成仓库根的 server-config.json，不进 git）、网关站点块、镜像构建排除清单 | SPEC-009 R10、R11 |
| `.zcode/commands/wrap.md` | 收尾命令 `/wrap`：压缩上下文之前把只活在对话里的东西写到盘上、扫文档、提交 | — |
| `api-keys.txt` | 密钥，不进仓库（`.gitignore` 第一行） | SPEC-000 R2 |

## 每一集的文件（`lessons/<课>/`）

本表的入库规则只适用于已确认的公共样例。私人材料、账号目录和实验输出不适用。无讲稿对齐另有 `llm_cache.json`，固定测试数据在 `tests/fixtures/free/`。

| 文件 | 谁写 | 谁读 | 进仓库 |
|---|---|---|---|
| `audio_16k.wav` | `slicing/asr_probe.py`（没有时 `slicing/refine_bounds.py` 补） | 精修、机器耳朵 | 不进，随时能重转 |
| `slicing_source.json` | 切割入口记录原 MP3、缓存文件摘要、转码和模型参数，标明沿用的旧缓存 | 重跑或重试前核对，旧课另核录音 | 不进，随本机缓存生成 |
| `audio.m4a` | `slicing/audio.py` | 播放器 | 进 |
| `asr_raw.json` | `slicing/asr_probe.py` | `slicing/align.py` 或 `slicing/no_transcript.py` | 进（识别结果供重放） |
| `timeline.json` | 对齐分支生成，`refine_bounds.py` 和 `ear_bounds.py` 调整边界并应用人工修正，写入引擎版本 | `teach.py` 和有讲稿重放 | 进 |
| `ear_cache.json` | `slicing/ear_bounds.py`（真听时记：这一段听成了什么） | `slicing/ear_bounds.py`（重放）、`tests/test_slicing.py` | 进（机器耳朵花过钱换来的，考卷离线重放的前提） |
| `align_report.md`、`bounds_report.md`、`ear_report.md`、`quality_report.md` | 第 3、4、5 步、`slicing/run.py` | 人 | 进 |
| `bounds_manual.json` | 人（owner 听过定的） | `slicing/ear_bounds.py` | 进 |
| `speaker_manual.json` | 人（说话人手定层；250123 结尾预告 2026-11-03 从 timeline 搬进文件） | `slicing/ear_bounds.py` | 进 |
| `lesson.json` | `teach.py` | 播放器、`explain.py`、`tts.py check` | 进 |
| `teach_raw.json` | `teach.py` | 人 | 进 |
| `explain_cache.json` | 本地服务（点词补查、展开） | 本地服务 | 不进，运行时按处累积（线上在挂载卷、本机在本地）；重查一遍只花几分钱，换来的是仓库不动账（2026-11-03 改：原来写着进，实际早就各存各的，还把 `260821` 一份裹进了仓库六周没人发现——`tests/test_docs.py` D6 拿这张表双向对账） |
| `tts/google_en-GB/` | `teach.py` 从发音词典拷 | 播放器 | 进 |
| `tts/bailian_emily/` | 预热备音、服务现读词组与缺音 | 播放器 | 进 |
| `model_compare.md` | `compare_models.py` | 人 | 进 |
| `audio_check/`、`tts_check/` | `tests/test_audio.py`、`tts.py check` | 人 | 不进，随时能重新生成 |
| `tts_try/`、`tts_compare/`、`bounds_try/` | 一次性对比页（选声音、选边界时做的） | 人 | 不进 |

## 课程文件 `lesson.json`

播放器只认这一份。新生成的文件从最终时间轴带入 `engine`、`recording`、`timelineVersion`。网站正常读取旧课时现场算后两个摘要，不猜旧引擎版本，也不回写旧课。网页拿到的 `lessonVersion` 是课程文件原始字节的 SHA-256，专供点词请求核对。已有摘要不匹配时网站返回 409。旧课和新课都有下表字段，`tests/test_docs.py` 用首课核对。

| 字段 | 是什么 |
|---|---|
| `lesson` | 课名，和文件夹同名 |
| `title`、`source` | 来自材料的 `meta.json`。`teach.py` 缺值时回退到课号和默认来源 |
| `audio` | 播放器放的音频文件名 |
| `bodyStart` | 正文第一句的开始秒数 |
| `sections[].first`、`sections[].last`、`sections[].title` | 每段的第一句、最后一句的编号和中文小标题（SPEC-005） |
| `sentences[].id`、`sentences[].speaker`、`sentences[].start`、`sentences[].end`、`sentences[].text`、`sentences[].zh` | 每句：编号、说话人（片头片尾写「片头片尾」）、起止秒数、英文原话、中文 |
| `sentences[].words[].text`、`sentences[].words[].start`、`sentences[].words[].end`、`sentences[].words[].key` | 每个词：原样的写法、识别给的起止（只用来高亮正在读的词）、查朗读和生词用的小写形式 |
| `sentences[].notes[].words`、`sentences[].notes[].text`、`sentences[].notes[].pos`、`sentences[].notes[].ipa`、`sentences[].notes[].zh`、`sentences[].notes[].more` | 每个词的那一行（SPEC-006）：管这句里哪几个词（词组是几个）、词或词组、词性、音标、意思、给不给展开 |
| `glossary.*.hard` | 这一集每个词（小写形式）是不是生词（SPEC-005） |
| `warmup.words[].term`、`warmup.words[].ipa`、`warmup.words[].zh`、`warmup.words[].sentence`、`warmup.words[].sentenceZh`、`warmup.words[].termAudio`、`warmup.words[].sentenceAudio` | 预热关键词（SPEC-010）：词或词组、音标（词组可空）、中文、配的简单句、句子的中文、两条读音文件的路径 |
| `tts.voice`、`tts.files` | 朗读用的是谁的声音；词 → 朗读文件（相对课程文件夹） |

## 本地服务（`pipeline/serve.py`）

- 本地播放器模式监听 127.0.0.1。默认 8766，打开 http://localhost:8766/web/ ，用 `?lesson=<课>` 指定课，默认 260821。网站模式按配置或显式端口启动，端口清单见[环境](environment.md)。
- 静态文件：支持 Range（从文件中间取一段），不然音频跳不到指定的秒数；一律不缓存，改了代码刷新就生效。`python -m http.server` 不支持 Range，不能用（`docs/lessons.md` 2026-09-12）。
- 以下三个点词接口接收 JSON，都带 `lesson`；课名只许字母数字、下划线、连字符，防止借路径读别的文件：
  - `POST /api/explain` `{sentence, word, lessonVersion}` → 词卡首行。按课件摘要、句子编号和词位查缓存，再查预写的首行，都没有才补查。`w<数字>` 表示预热配句。旧缓存无版本时不采用。
  - `POST /api/more` `{sentence, word, lessonVersion}` → 展开内容。两者都调用 `explain.lookup`，请求携带的版本与当前课程不符时返回 409，提示刷新。
  - `POST /api/speak` `{key, text}` → `{file}`：词组或词典里没有的词的朗读文件，没有就让 Emily 现读、存下来。
  - 出错只回 `{"error": 错误的种类}`，不回详情：详情里可能带着请求头（SPEC-000 R2）。
- 换版本、退出的三个接口（SPEC-008），不带 `lesson`：
  - `GET /api/version` → `{version, copy, hosted, update: {waiting, what}, failed}`：服务起来时是哪个提交（页面拿它判断自己旧没旧，不显示）、是体验版还是开发版还是线上、是不是网站（页面拿它决定要不要叫资料库侧边栏）、有没有一版等 owner 点「更新」和那一版多了什么、上一次没换成的那句话。钉住的是哪个提交不给。
  - `POST /api/update` → 202 后服务以退出码 7 停下；没有要换的、正在备课的、或者服务不是 `--managed` 起的，回 409。体验版的网站有它；线上 404。
  - `POST /api/quit` → 202 后服务以退出码 8 停下、不再起；正在备课时回 409（那一下会把备课拦腰打断）。只有体验版的网站有；开发版和线上 404。`stable_copy.py stop` 调的就是它。
  - 这两个 POST 认 Origin：带着别的网站的 Origin 来的一律 403——体验版的网站只在本机听，可他的浏览器里开着别的网页，别的网页也能往 `localhost:8790` 发请求。命令行工具不带 Origin，照旧放行。
- 命令行：`serve.py [端口] [--open] [--managed]`（本地模式）、`serve.py --hosted [--port N] ...`（对外模式）。`--open` 起来后打开浏览器；`--managed` 表示有 `stable_copy.py run` 负责换完版本把它拉起来。开发版旁边有体验版时，开发版拿 8790 当场拒绝（看网站用 8791、播放器用 8766）。
- 独占端口：Python 自带的 HTTPServer 在 Windows 上允许两个服务同时占一个端口，这里关掉了（`docs/lessons.md` 2026-09-24）。
- **网站模式**（`serve.py --hosted`）读取不入库的本地配置。开发网站用 8791，体验版网站用 8790，正式版见[上线手册](deploy-listen-app.md)。
  - **访客免登录**：`/web/` 页面、`/lessons/` 音频、`GET /api/library`、点词三个接口（explain/more/speak）匿名放行——课指到公共库 `server-data/shared/lessons/`（R14，只放 owner 拍板可公开的课）。
  - 按身份指路：已登录 `/lessons/` 先指自己账号目录（`server-data/<账号id>/lessons/`，互不可见）、没有的课落公共库；匿名只有公共库；点词接口的课目录同一套逻辑。
  - `/api/library` 返回 `{user（null＝匿名）, materials（匿名恒空）, lessons（已登录＝自己的＋公共库，重名自己优先）}`。课行附 `recording`、`timelineVersion` 和 `bounds`（每段正文的各句起止秒数）。个人课另有 `privateScope`，与取课时一致。课程或录音不符时不推断进度。
  - 注册、登录、登出由账号模块处理，注册需邀请码。上传、备课、删除未成课材料、补讲稿要求会话，未登录返回 401。详见 `pipeline/accounts.py` 和 `pipeline/serve.py`。
  - 备课 `POST /api/prep {id}` 回 409 的两种情况：这份材料正在备课（不用重复点）；体验版的网站已经决定要停（「更新」「退出」刚点下去、还没停完——这时候收下也没人跑）。查「有没有在备课」和记下「要停了」在 `Server.stop_lock` 这一把锁里做完，两头同时发生不会漏出一集没人跑的（SPEC-008 R13）。
  - 服务一起来先清账（`settle_interrupted_preps`，SPEC-009 R7）：起对外模式、端口占上以后，把所有账号里停在「备课中」的材料改成「失败」（`error` 是「备课被中断了，点「重试」就好」，`failed_step` 是「备课被中断」），拆掉它们的备课台；Windows 上按命令行里的材料号找到没死的备课子进程、连它带起来的一起收掉（起它的那份服务还活着的不算孤儿，不动）。清了哪几集各印一行；任何一步出岔子都不挡服务起来。
  - 所有 JSON 回话（`send_json`）回以前先把还没读的请求体读完（`drain_body`：最多 4MB、最多等 10 秒，更大的改成关连接）：不读完就关连接，Windows 发「重置」，刚回的那句话会被冲掉（SPEC-008 R13）。
  - 所有响应带 `X-Robots-Tag: noindex`；POST 每 IP 每分钟 30 次（反代下取 X-Forwarded-For 第一段）；线上 `/api/version` 报 hosted、`/api/update` 和 `/api/quit` 都 404——体验版除外（报 stable、有「更新」和「退出」，SPEC-008 R12、R13）。
  - 完整需求在 `specs/SPEC-009-hosted-trial.md`；上线手册 `docs/deploy-listen-app.md`（域名 `listening.app.bayescode.com`）。

## 播放器（`web/`）

- 纯 HTML、JavaScript 和 CSS，无构建步骤。核心页面 `web/index.html` 使用 `web/style.css` 和 `web/app.js`。网站另用 `web/library.js` 和 `web/login.html`。口语实验独立运行。
- `app.js` 按功能分块，块头有注释：启动、分段、声音（渐强渐弱、准点停）、跳句（两种播法）、画面、进度条、单词、全文、按钮和键盘。开头写着几条要记住的理由。
- 声音走 Web Audio 的音量节点，停之前在上面做渐弱（SPEC-001 R16）；验声音时在同一个节点后面接录音（`tests/test_audio.py`）。
- 同一浏览器来源下，新键为 `listening:<课>:history:<来源>:<录音>:<页面>`。公共课统一用 `public`，个人课用服务端随课程返回的资料库标识。每个页面只更新自己的一份，按录音合并所有页面的实播区间，收到其他页的存储通知即重读。每次跳转前、暂停、段末、离页及播放中定期保存。写失败保留本页副本，提示重试或导出。浏览器数据由本机使用者管理，不做跨设备同步。
- 旧的 `listening:<课>:origins` 按播放文件摘要、时间轴和原编号保存原句与累积求助。沿用可信的重听标记，只读旧键，保留 `listening:<课>` 的旧编号及 `:done`，不把它们当播放证据。预热和进入页仍用 `:warmup-done`、`:listen-intro-done`。
- 导出第 2 版的 `played` 是去重范围，`progress` 按当前正文计算，`events` 是有顺序的新明细，含播放速度、屏幕提示、动作及实际展示的卡片。选择速度但未播放没有实播明细。每次重听按键另有完成情况。词位从零数，重切后须核实原词序才能给出当前位置。参见[实播与导出示例](research/2026-12-26-learning-records-verification.md)。
- 导出只列当前录音的有依据记录和本课未定的旧编号。按原句汇总时以 `origins` 为准，各项的 `sentenceIds` 给当前对应句，无法确定时为空且 `status` 为 `unknown`。兼容汇总 `records` 只含能落到单句的动作，不能与原始动作相加。旧编号放在 `unknown.legacy`，不画点。拆成多句时各句画点，原动作只算一次。并入更长的句子仍保留原始起止秒数，点该句仍按新版整句播放。
- 字体全在 `web/fonts/`，中文用系统字体（决策 D19）。
- 换版本（SPEC-008）：每分钟、切回页签时问一次 `/api/version`；服务换了版本挂「这一页旧了」；「更新」「退出」只在体验版里有——「更新」平时灰着、钉了新版本亮起来（D55），「退出」点一下网站就关、页面留着告诉他下次双击桌面图标（D62）。正在备课时两颗都被服务拒绝，它那句话挂在顶上、留到他关掉。刷新前把当前句子记在 `sessionStorage`，刷新后回到这一句。

## 三个住处、一套代码（SPEC-008 v3，D55、D62）

- 开发版：这个仓库目录，claude 改（随时可能改到一半）。体验版：旁边的 `ListeningMaster-stable`（两份同在 `BayesAPP/` 下，2026-10-25 搬家），这个仓库的第二个工作目录（`git worktree`，不挂分支），owner 测新版本用的，一个字不手改。正式版：线上网站（`listening.app.bayescode.com`），孩子和各家用，只发体验版验过的那一版。三份共用一个 git 仓库，体验版能切到开发版里的任何提交。
- 双击桌面图标「听力体验版」（`stable_copy.py shortcut` 放的：`pythonw.exe "<体验版>\pipeline\stable_copy.py" run`）或者任何一份里的 `start-trial.bat`，起的都是体验版的网站，地址 http://localhost:8790/ ：访客直接听、能登录能上传，配置（`server-config.json`）和账号数据（`server-data/`）是体验版自己的一份（不进仓库，`stable_copy.py` 补齐），公共课就是这一版仓库里的 `lessons/`。
- 图标这条路上没有黑窗口（2026-12-09，D62）：图标用 pythonw 起启动器，启动器发现自己没有窗口（`sys.stdout` 是 None），就把自己再起一份——`python.exe … run --background`，带一个看不见的控制台；网站、git、ffmpeg 都挂在这个看不见的控制台上，谁也不另开窗口。黑窗口原来兼的三件事另有去处：说的字写进体验版根上的 `.stable-run.log`（运行记录，一次启动一段）；`.stable-run.lock` 保证只开一份（锁在离开头 64 字节的地方，文件开头记着谁占着——进程号；进程一死系统自动放锁）；要他看见的话弹对话框。这两个文件不进仓库，也不算「体验版被改过」。
- 新版本怎么过去：claude `stable_copy.py invite` 钉一版（要求 `tests/test_player.py` 和 `tests/test_hosted_frontend.py` 都对这份代码全过，全过时把代码指纹记在开发版根上的 `.player-tests-passed.json`、`.site-tests-passed.json`）→ 钉的记录写在体验版根上的 `.stable-invite.json` → 页面右上角的「更新」亮起来 → owner 点 → 服务以 7 退出 → `stable_copy.py run` 换版本（`git checkout`）、在空闲端口试起一次、失败就退回 → 再起服务。他点「退出」则服务以 8 退出、循环收摊；正在备课时这两个按钮都被拒绝（D64），备完再点。结果写 `.stable-outcome.json`，每换一次记一行 `.stable-history.jsonl`。这几个文件都不进仓库。
- owner 用出来的数据住在体验版里：`lessons/<课>/explain_cache.json` 里点词补查和展开查到的、`lessons/<课>/tts/` 下现读的、上传材料点备课时留下的备课台（`materials/<材料号>/` 等）。换版本时留下（SPEC-008 R7）；账号和上传的材料在体验版自己的 `server-data/` 里，换版本碰不到。登录和学习记录在浏览器里，按 `localhost:8790` 存。
- 密钥：体验版里的 `api-keys.txt` 是起服务和换版本时从开发版拷的（只比字节）。发音词典 `WordsAudio/` 两份共用（和两个目录并排）。
- 日常操作（交版、点「更新」、退回、上线发哪一版）：手册在 `docs/copies-and-release.md`。

## 外部服务

| 服务 | 谁调 | 什么时候 | 要不要翻墙 | 密钥 |
|---|---|---|---|---|
| 百炼 录音文件识别 `qwen-audio-3.0-asr-flash-filetrans` + 临时存储 | `pipeline/slicing/asr_probe.py` | 备课第 2 步 | 不要 | 百炼 |
| 百炼 `qwen-audio-3.1-asr-flash`（机器耳朵） | `pipeline/slicing/ear.py`（`slicing/ear_bounds.py`、`tests/test_audio.py`、`tts.py check` 用） | 备课第 5 步、验声音 | 不要 | 百炼 |
| 百炼 `cosyvoice-v3-flash`，声音 `loongemily_v3` | `tts.py` 经 `explain.py` 使用 | 预热备音和缺词、词组现读 | 不要 | 百炼 |
| DeepSeek `deepseek-flash`（关思考） | `llm.py` | 无讲稿拼词与人物归并、教学内容、点词补查与展开 | 不要 | DeepSeek |
| 百炼兼容接口的 qwen 文字模型 | `llm.py`（只有 `compare_models.py` 用） | 比较模型时 | 不要 | 百炼 |
| 百炼 Realtime `qwen3.8-omni-flash-realtime`（口语实验模型 A） | `speak_lab.py` 的桥 | 口语实验页开聊（D52，实验） | 不要 | 百炼 |
| 百炼 Realtime `qwen-audio-3.1-realtime-plus`（口语实验模型 B） | `speak_lab.py` 的桥 | 同上 | 不要 | 百炼 |
| 谷歌英音文件 | 备课通过 `tts.py` 读已建词典 | 现用公共核心只读，换机迁移已有副本（D66） | 使用时不要 | 无 |

孩子和家长那一端（浏览器）不直接连任何外部服务，只连本机的本地服务（SPEC-000 R1）。

## 密钥

- 模型凭据只能由 `pipeline/keys.py` 读取，不输出内容或键名。浏览器只向应用服务请求结果。配置、密钥和账号资料均不进 Git。
- 本机与正式版的放置与隔离按[三版手册](copies-and-release.md)。备课、点词和口语实验用到的服务端凭据不得出现在日志、报错或命令行参数里。

## 运行环境

工具清单、版本、端口、换电脑怎么搭在 `docs/environment.md`，这里只写和架构有关的。

- Python：conda 环境 pywork（路径在 CLAUDE.md「环境与命令」），用到的库：dashscope（百炼）、openai（调 DeepSeek 和百炼兼容接口）、pypdf（读讲稿）、numpy（算音量）、wordfreq（发音词典的词表）、imageio-ffmpeg、playwright。
- 浏览器：播放器自动检查用 Playwright 自带的 chromium；验声音用真的 Chrome（和 owner 一样）。
- 机器：Windows 11；不用显卡（识别和模型都在云上）。
