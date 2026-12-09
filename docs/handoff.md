# 交接 —— 现在在哪、上一段为什么这么改

> 答什么：现在在哪 · 上一段为什么这么改 · 下一步从哪接。开机第二件事读（第一件是 `debts.md`）；压缩前写。
> 怎么变短：一批做完整批搬进 `history/`，不逐行削、不设行数硬顶。
> 不许写「还剩几件」—— 那归 `debts.md`。每条只留结论 + 下一步 + 去哪看全文。

## 现在在哪（最新在上）

### 2026-12-09 · 体验版做成桌面图标：双击直接开网页、不弹黑窗口，页面加「退出」（D62）

- 背景：owner 提需求「把我的体验版启动入口做成一个桌面图标，双击后直接打开 Web，且中间不再弹出黑色的 Windows 终端窗口」。方案写在对话里（图标、出错弹对话框、加「退出」按钮），他回「做」。
- 改动：`pipeline/stable_copy.py`——桌面图标用 pythonw 起的那一层发现自己没有窗口，就把自己再起一份带**看不见的控制台**的（`run --background`，内部参数）；网站、git、ffmpeg 都挂在这个控制台上，不闪窗（SPEC-008 实验三）。黑窗口原来兼的三件事另有去处：说的字写进体验版根上的 `.stable-run.log`；`.stable-run.lock` 保证只开一份（锁在离开头 64 字节处，文件开头记着谁的进程号）；要他看见的话弹对话框（置顶，网站起不成时带着运行记录的最后几行）。新命令 `stop`（关掉开着的体验版网站）、`shortcut`（把图标放到桌面）。`pipeline/serve.py`——新接口 `/api/quit`（只有体验版的网站有，退出码 8；正在备课时 409），`/api/update` 和 `/api/quit` 认 Origin（别的网站来的 403）。`web/`——右上角「更新」左边加「退出」（只在体验版），收场画面复用「正在更新」那块遮罩（声浪落成一条暗线）；两处「关掉黑窗口、重新双击 start-trial.bat」改成「把桌面上的「听力体验版」再双击一次」。图标 `web/art/trial-shortcut.ico`（预热那张图上裁的刻度盘）。规格 SPEC-008 v3：R2 改写，新 R13 到 R15，验收 A97 到 A105。
- 验证（都是无头跑的，没在他屏幕上弹任何东西）：`tests/test_stable_copy.py` 21 项全过——新的六项是照双击图标的方式（`os.startfile` 起 pythonw）真起一遍、盯着整棵进程树看，看见的窗口 0 个；开着时再双击不重复起；退出接口；`stop`；放图标；出错三种都留话。`tests/test_player.py` 106 项、`tests/test_hosted_frontend.py` 30 项全过。**没法自己验的一件**：对话框真弹出来是什么样（验它就得在他屏幕上弹窗），自动检查里换成了记下来的桩。
- 顺带查到、没动：备课时点「更新」会把材料永远卡在「备课中」，记进了欠账表。
- 下一步从哪接：owner 双击桌面上的「听力体验版」验收（A105）。线上没动（这次没有部署）；新代码里 `/api/quit` 在线上是 404，随下一次发版带上去。体验版从图标起的没有窗口可关，要手动换版本先 `stop` 再 `apply-update`（手册 `docs/copies-and-release.md`）。

### 2026-12-09 · 我们的容器补上内存上限并上线（统一部署文档 07 §三第 3 条；owner 回「上」）

- 背景：owner 说欠账的两笔现在就办。只读上机一量，全机 10 个容器只有 TinkerCode 的网关程序设了内存上限；本仓容器平时约 100MB，在容器里不调接口实测备课最重一步约 350MB（备课程序约 127MB＋imageio-ffmpeg 子进程峰值 127MB＋服务本身 100MB）。
- 改动：`deploy/docker-compose.yml` 加 `mem_limit: 1g`；手册红线加「内存上限」一条，§5 立「只换启动文件」的发法（不重建镜像：取体验版停的那一版那份 compose、镜像 tag 那一行保持线上的，先 diff、备份放构建目录之外），§6 加回滚行。提交 `ad17ee1`，`invite` 后在体验版目录里跑 `apply-update` 换过去（在开发版里跑它不管用）。
- 上线：18:03 换容器 10 秒，线上只换启动文件、镜像仍 `2bedef1b`。验证全过：上限 1073741824、网关容器内探活、303／noindex、12 集公共课、密钥路径 404、Range 206、会话记录换前换后同为 2 条、兄弟站同换前基线；细账在 `docs/deploy-listen-app.md` §7 当日行。
- 上机顺带核到、没办的：机器上别的现有站也没守全三条规矩（有和网关栈撞项目名的）。owner 同日定分流：羊了个词归它自己的会话办（本会话写好一段提示词交 owner 转过去，内容含现状、三步做法、红线、步骤、退路；经只读复核帮手挑出 11 条事实性订正，逐条核实后采纳）；focus-miao 估计会作废，不补；网关栈那两个（门卫、计数板）没内存上限，建议留给 TinkerCode 自己的会话，owner 未表态。细账不写进这个公开仓库。
- 下一步从哪接：羊了个词那边回话后，把结果报 owner，经他点头再更新统一部署文档 07 §5.1 第 4 步那句现状（没他的话不许改 AI-Project-Guide）；往后只改 `deploy/docker-compose.yml` 里跟代码无关的设置，走手册 §5「只换启动文件」。

### 2026-12-09 · 复核帮手保留，改成只在两种场景用（D61）

- 背景：owner 问「复核帮手是谁、为什么会有」，得知它是临时起的只读 AI、每读一回消耗一笔额度后先说取消（模型升级后表达自己把关），随即改口：「如果你感觉这个复核帮手作用很明显，那就保留吧。但你要看看在什么场景下用，普通交流场景下不需要。」
- 定下的场景（claude 定，记在 D61 和 `docs/how-to-report.md`）：①写给别的会话或人、要照着在生产机上执行的东西（提示词、操作步骤）；②要动线上、出错会连累别人家或退不回去的改动方案。平时的问答、进度同步、给 owner 的汇报（哪怕长）不派，靠发前通读；用的时候跟他说一声，一份稿子最多过两回。
- 当天实证：给羊了个词的提示词被挑出 11 条事实错（收尾的容器数、禁令范围、`--quiet` 和「看第一行」自相矛盾等），动线上的容器方案被挑出「只许按名字删旧容器」「孤本先备份」。给汇报挑的多是措辞。
- 下一步从哪接：汇报发出前照旧读 `docs/how-to-report.md` 并完整通读；只有上面两种场景才派帮手。

### 2026-12-09 · 统一部署文档落地：各应用上线改读《AI-Project-Guide》07，旧《服务器部署指南》作废（D60）

- 背景：owner 问「让另一个 agent 把它的网站也部署到这台阿里云服务器，照本仓手册行不行」，并要「以后有一个统一的文档，各个 APP 上线都可以使用」。此前给别的应用看的是羊了个词仓私有的《服务器部署指南》v1.3（不在任何 git 里、缺三条卫生规矩），和本仓手册并存，照抄会把目录、容器名、端口抄错。
- 改动：《AI-Project-Guide》新写 `advanced/07-aliyun-deployment-shared-server.md`（v1.0，十二节：机器现状与住户表、起名目录、三条卫生规矩、纯静态／自带后端两种形状的照抄步骤、接网关与当天回写、凭据位置、验收、回滚、已知坑）；原 05 改名 `05-aliyun-deployment-new-server.md`（买新机器才读），总表、README、06、AGENTS 模板四处接上；该仓没有远端，只在本机提交。本仓把旧指南当现行参考的七处改指 07（本手册五处＋`deploy/Dockerfile`、`deploy/docker-compose.yml` 注释各一处）；旧指南 v1.3 改名存档，原路径和本仓 `docs/refs/服务器部署指南.md` 各留一行指针。同趟订正本手册九处和现状对不上的地方，欠账表销「网关 Caddyfile 回填 TinkerCode 仓」一件（TinkerCode 会话 10-31 已办）。
- 核出没办的：本仓容器没设内存上限（07 §三第 3 条），挂欠账表「卡在别的事上」，等 owner 发话再出方案；机器上别的现有站也有没守全的，已报 owner，细账不写进这个公开仓库。
- 验证：`tests/test_docs.py` 36 项全过。
- 下一步从哪接：再有「别的应用上这台机器」，给它 07 的路径，不给本手册；本仓发版仍照 `docs/deploy-listen-app.md`。

### 2026-12-02 · 百炼老旧语音模型提前迁移（应对 2027-03-01 下线公告 118917）

- 背景：阿里云百炼公告 118917 将于 2027-03-01 下线一批旧模型；全仓逐一核查后中招 2 处（机器耳朵 `qwen3-asr-flash`、口语实验页实时转写 `qwen3-asr-flash-realtime`），整集识别 `qwen-audio-3.0-asr-flash-filetrans`、朗读 `cosyvoice-v3-flash`、口语主模型与 DeepSeek 均未中招。owner 拍板「现在迁」。
- 改动：
  - `pipeline/slicing/ear.py`：迁到 `qwen-audio-3.1-asr-flash`。实测旧 SDK 入口不兼容 3.1 的响应结构，改为直连百炼 `multimodal-generation/generation` HTTP 接口＋Base64 Data URI，按后缀自动带 `format`（兼容 16k/48k WAV 与 MP3）、`language_hints=["en"]`，将纯静音报错 `ASR_RESPONSE_HAVE_NO_WORDS` 折回空串，保留限流指数退避重试与 401/403 快速失败。
  - `pipeline/speak_lab.py`、`web/speak-lab.html`：实时转写模型显式迁到 `qwen-audio-3.1-asr-flash-streaming`（不填时全模态 3.8 会默认回退到即将下线的旧模型）。
  - 同步 `docs/architecture.md`、`specs/SPEC-004-sentence-bounds.md`。已有 12 集老课与 `ear_cache.json`、引擎版本号（`slicing/1.1.1`）均不动。
- 验证：切片离线考卷 `tests/test_slicing.py` 24/24 全过；文档 `tests/test_docs.py` 全过；`ear.hear()` 实测 16k WAV / 48k WAV / MP3 / 纯静音全通过；第一集 `260821` 临时目录不吃缓存实跑新耳朵 247 段（62 秒、零失败），98 句里 90 句边界与原金样一致（≤0.01 秒），其余 8 句多为句末多留 0.07–0.19 秒；`speak_lab.py --selftest` 测 `omni38`（0.61s）与 `audio31`（0.16s）双模型均转写＋接话通过。
- 下一步从哪接：**体验版、正式版均已同步上线并验证全过**——播放器 103 项＋网站 29 项全过后，经 `stable_copy.py` 钉版并切换体验版至 `2bedef1`，线上重建镜像 `listening-app:2bedef1b`（旧镜像 `e308991a` 保留回滚），容器内 `ear.MODEL` 已确认切换为 `qwen-audio-3.1-asr-flash`，外部 HTTPS 与兄弟站全过，细账见部署手册 §7 当日行。本仓已彻底清零 2027-03-01 百炼下线风险。

### 2026-12-02 · BBC 6 Minute English 嘉宾说话人修复与 5 角色配色上线

- 根因：10 集 BBC 6 Minute English 里有 9 集的插播嘉宾录音被标成了主持人（如 `251009` 三位嘉宾全标 Neil、`250807` 三次出现的 `Dr Peter Olusoga` 全标 Claudia Hammond），原因是 `pipeline/slicing/transcript.py` 旧规则硬要求说话人出现 ≥3 次且仅限 1–2 个纯英文字母词。
- 修复：
  - `pipeline/slicing/transcript.py`：PDF 正文区（首位高频说话人到 `VOCABULARY` 之前）结合字体粗细，把所有整行加粗独立短行与 `Clip from …` 标记认作说话人；`.txt` 冒号格式放宽到 1–4 词及头衔点号并直接认作说话人。
  - `pipeline/slicing/align.py`：补 `_attach_leading_unmatched` 换人句首保护，修 `250918` 第 25 句 `Abby,` 误裂给 Neil 且不动 `260821`/`261009` 句号；引擎版本 `1.1.0→1.1.1`（`specs/SPEC-003-asr-align.md` R11）。
  - `web/style.css`、`web/app.js`：角色色扩为 5 套（`a–e`），进度条、头像、图例、全文列表按角色区分。
  - 回刷受影响 9 集（及 `260821`/`261009` 对齐引擎号），`tests/test_slicing.py` 增 A96a–A96e；切片 24、播放器 103、对外前端 29、文档 36 项全过，5 角色课 `251009` 截图肉眼复核通过。
- 下一步从哪接：**已钉体验版并上线**（`e308991`，体验版已同步切到 `e308991`，线上镜像 `listening-app:e308991a`＋12 集公共课库已覆盖同步，旧镜像 `ab6d1489` 保留回滚），线上验证全过，细账见部署手册 §7 当日行。

### 2026-12-02 · 预热按钮小声波穿框修复

- 根因：预热页「听读音」「听这句话」两个按钮里 14px 高的小声波（`.warm-listen .eq`）复用了「正在更新」全屏弹窗大声波（54px 高）的 `@keyframes eq`（10px→46px），且贴底对齐，播放时中间竖条直接捅穿按钮上沿。
- 修复（`web/style.css`）：拆出按钮专用的 `@keyframes eq-sm`（4px→14px），改为居中上下伸缩、2.5px 圆头，保持 14px 总宽与播放三角对齐；大声波不动。`tests/test_player.py` 在 A85 增加播放态波纹不越出按钮的几何断言与截图。
- 验证：播放器 103 项、文档 36 项全过，亲眼核过播放态截图（三根小条稳稳居中在按钮内）和更新弹窗大声波截图。
- 下一步从哪接：**已上线**（owner 在体验版点「更新」验过 `ab6d148` 后说「上」）——服务器重建镜像 `listening-app:ab6d1489` 并重启容器（连同 SPEC-012 引擎打包、SPEC-013 无讲稿备课与 `wordfreq` 依赖一并上线；旧镜像 `listening-app:4e217d6` 保留作回滚点），线上验证全过，细账见部署手册 §7 当日行。

### 2026-11-22 · BBC6min 材料夹 8 集批量备课（对齐＋内容＋验声音全过，待 owner 体验版听课）

- owner 给了 `materials/BBC6min/` 材料夹（8 集 6 Minute English，他说 10、实数 8），按期号搬进 `materials/<期号>/`（两份讲稿 PDF 文件名不带 transcript 字样、改名补上；一份多余的 jpg 没搬），各写 meta.json。8 集：250130 音乐人、250605 礼貌、250626 植物肉、250731 manosphere、250807 flourishing、250814 大人买玩具、250821 零食、251009 好公民。
- 备课结果：对上率 83–88%（线 80%）、正文 55–96 句、生词 30–61、每句中文、分段、预热、点词那行、朗读全出；验声音 8 集全过（放出来的时间几乎全部差不到 50 毫秒，首末词机器听对的比例与第一集历史水平相当，标出的差异多为 programme 这类拼写和机器耳朵老毛病，试听页在 `lessons/<课>/audio_check/`）。抽查过标题出处、中文、点词那行和展开、预热句。
- 引擎三处小修（`align.py`，金样考卷 19 项全过）：①识别把口说的数字写成阿拉伯数字还会从中间断句（eighteen → 上句末『1.』下句头『8』）——`merge_fragments` 加判据并回一个词；②识别偶尔吐出只有标点的「句」（一个全角句号自己占一句）——没有字母数字的句子扔掉；③识别偶尔丢掉缩略词的撇号拆成两个词（we'll → 『we』『ll』）——新 `merge_split_pairs` 按讲稿游标并回（和粘词拆分互为镜像）。③顺带把 250918/250123 里久存的『non living』『long standing』按讲稿并成连字符词，两课金样重锁（4 句文字向讲稿拼写对齐）、teach 重跑（各新写 2 句）。
- 已知瑕疵：250821 的讲稿 PDF 文字层自带一处『program me』（显示残缺，识别这边没法救——讲稿本身坏，改法是换材料源，先留着）；250626 预热挑了 10 个词（规格 5–8，引擎试两轮没凑进就用，播放器不挡）；250130/250626/251009 各有一段标「偏长」（3:16/2:35/2:41，`--resplit` 试过、留了最好的一版）。
- 测试：金样 19、播放器 103、网站 29 全过。test_audio 要指定课得改文件里写死的 LESSON 和 goto 的 URL（加 `?lesson=`）——本次用临时副本跑的，欠账没销（SPEC-002 手册第 9 步的课名参数化还在）。
- 下一步从哪接：**已上线**（owner 2026-11-22 说「上服务器吧」，继 11-03 后第二次授权跳过体验版亲验）——`9ce28ac` 的 lessons 盖到服务器公共课库（4→12 集，代码和镜像不动、仍 `4e217d6`、无需重启），线上 curl 全过，细账在部署手册 §7 当日行；体验版的钉（9ce28ac）留着没撤。往后：owner 线上听课，有问题回报改；SPEC-013 的代码（无讲稿备课，`5db4e40` 起）仍等他在体验版验过后才发版。

### 2026-11-13 · 英语基础设施收件箱接入（共用资产的通信通道，代码零改动）

- owner 托发 WordsStudy 的接入说明（路径在 `AGENTS.md`「基础设施收件箱（指针）」小节），照其五步办完：本仓根 join 得地址 `app_8c77302c25264dd1877d8cf71cfb315a`（维护方固定 `maintainer`）；`.gitignore` 追加 `/.english-infra-mailbox.json`（本机绑定只有本机地址，不入库）；`AGENTS.md` 加指针小节、`CLAUDE.md`「干这件事进哪」加一行——查收时点（开工先 peek、收口再查、中途不切换）、申请与回复经收件箱与维护方往返、核心／公共工具升级须 owner 批准，规则正文只住维护方那页。`test_docs` 36 项全过。接入结果通知已投递 maintainer（消息 `15c7c7a685a4dec82786cea6f5cfa3a3a71cf7ee267a8fb06b9acae4fc61062a`，queued——投递不等于对方已收）。
- 下一步从哪接：不新开活——基础设施的申请、回复、交付核验直接走收件箱往返（命令与消息格式见接入说明那页）；本仓播放器、备课、课程内容零改动。

### 2026-11-04 · SPEC-013 实现落地：无讲稿路进引擎（1.1.0），owner 圈三份材料试备

- owner 回话定试备材料：「8 份里先拿这三份」——hans（丽声故事屋《Hans in Luck》2:19）、overpop（Overpopulation 科普 6:39）、words05（English_words_Track05 1:58），合计约 11 分钟。
- 实现（SPEC-013 R1–R10）：新 `pipeline/slicing/no_transcript.py`（拼词→巨词大模型加空格＋字母校验退词频→**起名在并句前**、吃识别原句→标点并半句；promo 忠实还原、标「片头片尾」沿用播放器同一套语义）；`asr_probe.py` 删帮倒忙的 `speaker_count=2`；`run.py` 按材料夹有没有讲稿挑路，质量报告无讲稿课换指标（不出对上率，出巨词/并句/说话人归并表）；teach 生词、预热提示词加「忽略预告」；网站空库措辞改「讲稿有就带上，没有也能备」；`requirements.txt` 补 wordfreq；owner 自备材料全部 gitignore（`materials/original/`＋三课目录，D51 红线）。
- 考卷：A94（四课无讲稿重放＝free 金样）＋A95（关掉并句重放必 ≠ 金样）进 `tests/test_slicing.py`，19 项全绿；考题（去参数重识别的 asr＋大模型回答缓存＋free 金样）在 `tests/fixtures/free/`，造题器 `tests/make_free_fixtures.py`（改提示词后重跑，几分钱）。带讲稿路四课金样重放逐句一致，只是 engine 戳升 1.1.0。
- 真课踩出一个并句新坑（已修）：overpop 科普的识别整段几乎不标句读、句句小写，小写判据见一个并一个，73 句并成 12 句、最长一句 275 秒——并句加两条护栏：小写判据只在前句以 .!? 收尾时作数（要修的病是「半句被点成整句」，不是「没有标点」），并完不超过 15 秒；四课金样跟着重锁（并句 31/32/46/21→23/18/29/11），考卷 19 项全绿。
- 实现中改的一个设计：起名从「并句后」挪到「并句前」——并句的就地改动（去句号、补空格）会改写提示词输入，考卷咬人（关并句）时会炸缓存哨兵；挪到前面还顺带修了个真 bug（并句吞掉的编号在起名表里失踪，句子会挂裸 spk3 上屏）。
- 大模型起名两遍有小出入（温度 0.3）：快餐课受访者录音一遍并给 Beth、一遍给 Role A/B，都讲得通；free 金样锁造题那一遍，讲得好不好归人工抽查。
- 下一步从哪接：debts「无讲稿材料怎么支持」行——三课试备完交 owner 听课验收（R1–R9 人工项）＋19 句人耳抽查（清单在选型报告）。

### 2026-11-04 · SPEC-013 无讲稿备课规格立（等 owner 过目动工）

- owner 拍板「写成无讲稿材料的备课流程，写完告诉我，再拿他准备的 8 份无讲稿材料试」。写规格前把最后一个没验证的设计点试掉：**编号归并起名**（分离会把一人拆成 3–6 个编号，得归并成人＋起名）。三轮提示词：①大模型把「被谈到的人」发明成说话人（快餐课聊到的作家 Adam Chandler 被编成第三位，98%→78%）；②收紧后矫枉过正、把中段拆分编号标成 promo；③加位置统计＋「中段编号是拆分不是预告」铁律后四课 85/94/81/97%——铁律照③进规格（探针 ablation/probe_naming.py，不进仓库）。
- 机器人课 81% 的洼地集中在一段 10 句的「第三把声音」：大模型和分离都说那是插播的嘉宾原声（Grace）、金样（讲稿归属）说 Neil——**真相存疑留给 owner 的耳朵**，正好在 19 句人耳抽查清单里。
- `specs/SPEC-013-no-transcript-prep.md`（R1–R10，验收先全人工、自动检查实现时占号 A94 起）；接线：SPEC-000 模块表＋下一可用号 SPEC-014、SPEC-002 R8 改「方案已立」、SPEC-003 挂账行指过去。带讲稿路一条不动、四课金样考卷不重刷（识别缓存沿用）。
- 下一步从哪接：debts「无讲稿材料怎么支持」行——owner 过目点头后动工（切割侧四件＋说话人接线＋网站接线＋无讲稿考卷），做完拿 `materials/original/` 8 份 mp3 真备一课。

### 2026-11-04 · 声纹选型考完：意外发现自家参数帮倒忙，选「现任模型去参数」

- owner 点头测候选①②（约 0.45 元实跑）。评分器先崩过一次：自动判人数会出 3–5 个编号，原按两两穷举的评分器配不了——改成「每个编号独立归给重叠最长的说话人（多对一）」，三家用同一把尺子。
- 结果：**speaker_count=2 这个当年传的参数把三课压塌了**（48–54%）；去掉后同模型 260821/250123/250918/261009＝85%/98%/89%/97%（按时间 95–96%），四课全面小胜 paraformer（81/96/87/96）。现任模型不换、只删一行参数；带讲稿四课不受影响（说话人来自讲稿，D4），金样考卷不用重刷。
- 错误结构：集中在半秒一秒的搭腔短句（"Yes."/"Okay."——金样的说话人本来就是对齐按词匹配归的，这些词两人话轮里都有，标准答案本身就易错）＋机器人课一段 16 秒（两家一致说 Beth、金样说 Neil，内容像主人讲自己的机器人，存疑）。**19 句两家与金样不一致的清单在 ablation/diarization/，建议 owner 人耳抽查兼修金样**（进规格的验收）。讯飞备用不跑。
- owner 同日定名字规矩：能确认才真名、拿不准一律 Role A/B（已进调研报告）。
- 下一步从哪接：debts「无讲稿材料怎么支持」行——写无讲稿备课规格（切割侧四件＋说话人接线＋信息行样式＋人耳抽查验收）。

### 2026-11-04 · 方向改回「要区分说话人」：声纹服务调研已出，选型实验等 owner 点头

- owner 三问：①听完觉得**有必要区分对话角色**（利于更精确的语义切割），让调研声纹服务；②③问「识别忘了留空格」是什么意思、现在用什么大模型、是不是个别句子才这样。②③的实锤：出事的段词片全不带前导空格且会把一个词劈几半（KFC→'KF'+'CD'），正常段词片带空格标记；四课只有快餐课中招（68 句里 9 句）、其他三课零次；字母全对只是缺边界标记——输出格式的不稳定，不是听错。
- 调研（`docs/research/2026-11-04-speaker-diarization-services.md`）：候选四条——①百炼 paraformer-v2（同平台同钥匙，约 0.288 元/小时、四课约 0.12 元）②现模型去掉 speaker_count 重跑（0.32 元，排除参数问题）③讯飞 lfasr（roleType=1，4.9–9.9 元/小时但有 30 天免费试用包）④腾讯云（独立计费、备用）；开源本地的要 GPU、服务器没有，不候选。考法：四课金样说话人当标准答案、复用消融的 speaker_score；及格线建议四课每课 ≥90% 且最差 ≥80%。分离只给编号、名字让备课大模型从对话内容认。
- 下一步从哪接：debts「无讲稿材料怎么支持」行——owner 对选型实验点头（①＋②约 0.45 元）就跑，过了线写无讲稿备课规格。

### 2026-11-04 · 补法离线验证：并句和切词都立住了，等 owner 对方向拍板

- owner 对消融报告回了三条：①说话人可以不区分、问要不要找更好的声纹类模型；②片头预告忠实还原不剔、语义层面拆；③建议二三没看懂、要重讲。重讲之前先把两条补法在四课真数据上各试了一遍（探针脚本 `ablation/probe_fixes.py`、`ablation/probe_llm_split.py`，不进仓库；结论已写进调研报告「补法验证」节）：
- **标点并半句**（不看说话人，只看逗号结尾/小写开头）：四课各并回 4–5 处，拆碎句 7/8/8/10 → 2/6/3/4；代价是每课 2–4 句两人话并一句，按「不区分说话人」方向可接受。
- **词频切巨词**（wordfreq＋动态规划，按字母数罚未知段——按段罚会让整段不切占便宜，第一版踩的）：快餐课 9 处 7 处通顺、2 处半截词（Beth→be through、who's 切歪）。**大模型加空格更好**：9 处一次调用全切回通顺句（1.8 秒、几分钱），一句动了字母（上线加字母校验、退词频兜底）。主用大模型、词频备用。
- 下一步从哪接：debts「无讲稿材料怎么支持」行——owner 拍板方向后写规格动工（规格里把「挑生词忽略预告语句」的提示词改动一并带上，课程侧 claude 拿主意）。

### 2026-11-03 · 无讲稿消融实验做完：差距量化在报告里，怎么补等 owner 定方向

- **起因**：owner 说「开始做无讲稿脚本的消融实验吧」（引擎化之后的技术线，debts 原行）。
- **怎么做的（不花钱那条路）**：识别本来就不吃讲稿（SPEC-003 决策依据），所以四课的 `asr_raw.json` 就是「没讲稿时的识别结果」；金样答案＝仓库里带讲稿跑出的 `timeline.json`。新脚本 `pipeline/ablation_no_transcript.py` 把两边按时间重叠配对、逐词逐句比，全程离线（原估约 1 元，实际 0 元——机器耳朵只管边界、和讲稿无关，不用跑）。细账 `ablation/`（gitignore 挡着，随脚本重新生成）。
- **四个数**（细的两页例子在报告里）：①识别自带的说话人分离是抽签——260821/250123/250918 塌成基本一人（最有利映射也只对 50–54%），261009 却 48:39 两分、97% 全对；给孩子的课不能赌，D4 继续成立，但也证明模型有能力、是不稳定。②屏幕文字比想象稳：识别拼错 0 个、一字不差 90–92%，大小写差约 8%（`i`、`so,`、`georgie,` 这类）；真坑是巨词——只有 250123 中招 9 个（那段识别不给空格，没讲稿就没法字符级重切，整句一长串字母）。③片头/结尾预告剔不掉：三课各 26–44 秒漏进正文（「对不上讲稿＝不算正文」这条判据整个靠讲稿）。④约一成句子被逗号碎句拆成半句（并半句判据一半靠说话人）。
- **补法建议（报告里排序：按学习影响、先便宜后贵）**：大模型剔片头预告（每课几分钱）→ 词频切巨词（wordfreq 本机有、零成本）→ 纯标点并半句（零成本）→ 第一版不标说话人（信息行降级）；说话人分离选型是独立一件、要真分离再做，四课金样当考卷。**①②③补完无讲稿的课就能用**。
- 下一步从哪接：debts「无讲稿材料怎么支持」行——owner 对报告建议定方向后写规格动工。

### 2026-11-03 · 线上公共课数据刷新（owner：「确实有问题，你就现在上吧」）

- **起因**：引擎化立金样时挖出的线上旧数据（250123 的 38 处旧句首、260821 的 Itmeans 显示）。owner 明确说他验不了逐句听、授权机器验证后代发——**第一次跳过他在体验版亲验的上线**，代替的验证全记在 `docs/deploy-listen-app.md` 上线记录那一行。
- **顺带修了一个真毛病才敢发**：讲稿 PDF 会把缩略词断成两行（o'＋clock.、you＋'ll），照讲稿拆开会把这些半截词显示上屏——260821 第 48 句、250918 第 15 句都中着。引擎 1.0.1 加「缩略词拼回」例外（SPEC-003 新 R10），**考卷先红后刷**（算法一动 A1/A3 拦下旧金样）四课重刷 14 项全绿；A1 同时改成句子级比对、版本归 A3，升版本和内容退步不再混在一个红里。
- **改动内容**（teach 重跑，中文/生词/分段/预热全沿用，只有两句新中文）：250123 仅 38 处句首修正；250918 句 15 you'll 拼回＋句 18 句尾；260821 句 82 Itmeans→「–– it means」（点破折号出「（说话停顿）」，无害）。261009 没动。
- **验证与上线**：考卷 14、test_docs 33、test_player 三课 103/98/98 全绿；提交 `a4ae23a` 的 lessons 盖到服务器共享卷（**只盖数据、代码镜像不动仍 4e217d6、无需重启**）；线上 curl 抽查三处标记＋第四课无恙，全过。回滚＝盖回 `cf01950` 的 lessons。
- 下一步从哪接：还是 debts「无讲稿材料的消融实验」行（等 owner 开工点头）；owner 放的 `materials/original/` 8 份 mp3 未动未提交，是摸底的料。

### 2026-11-03 · 语义切割引擎 v1 落地（owner 拍板「现在开始做引擎化」当天兑现）

- **做了什么**：七道切割文件（audio、asr_probe、transcript、align、refine_bounds、ear、ear_bounds）从 pipeline/ 根搬进 `pipeline/slicing/`，算法一行没动（只动了路径、root 参数、返回统计、缓存、版本戳这几样管线设施）；新增 `run.py`（一条命令：识别已有就跳过、耳朵吃缓存、出 `quality_report.md` 四指标、退出码 10/20/30 给 serve.py 报人话）、`version.py`（`engine` 字段唯一出处，四课 timeline 已带 `slicing/1.0.0`）、`__init__.py`。规格＝`specs/SPEC-012-slicing-engine.md`（R1–R7）。
- **金样考卷 `tests/test_slicing.py`（改引擎必过）**：四课离线重放（识别吃 `asr_raw.json`、耳朵吃新增的 `lessons/<课>/ear_cache.json`，不联网不花钱、约半分钟），timeline 逐句对仓库里的标准答案，14 项全绿；**咬人自检每次跑**——故意把 ear 的 PAD 改坏重放第一集，必须和金样不一样（第一版用 QUIET_DB 自检踩过坑：它改上游边界→问出缓存没有的新片段→联网了，已换成只动本地计算的 PAD＋「一联网就报错」哨兵，SPEC-012 R6/R7 记了这条）。
- **建金样对账挖出两件旧账**（都记进 `docs/lessons.md`）：①**250123 提交过比自家耳朵报告旧的 timeline**——38 处边界停在上一版、和 ear_report 的新值对不上，10-28 迭代多轮后提交了旧文件；这次重放值和耳朵报告 38/38 全对上，timeline 已按报告值刷新（**线上 lesson.json 没动**，两份现在差这 38 处小挪动，要不要重刷线上等 owner 发话）。②260821 的 timeline 是 2026-10-28 粘词修复之前产的（Itmeans 还粘着）——重放后修复终于落到这课，第 82 句显示正常了，对上率 91%→92%；另有一处 o'clock 被讲稿断行拆成 o'＋clock（粘词拆分忠实照讲稿，属已知小毛病，算法 v1 不动）。250918 一处句尾差 0.07 秒＝识别正常波动，缓存已锁定。250123 结尾预告的手工说话人标注从 timeline 搬进 `speaker_manual.json`（重跑不再丢，R7 精神）。
- **顺手修了一件今天的旧坑**：fcced66 把 explain_cache 定为不进仓库后，`stable_copy.py` 的换版本逻辑和 `tests/test_stable_copy.py` 没跟上（A48 红在「新写进仓库的讲解」、A49 场景提交不了缓存直接崩，且句子改了以后旧缓存不再被 checkout 删掉、会按旧句子编号给错讲解的真缺口）——merge_runtime 补「句子变了主动删缓存」、两条用例按新政策改写、SPEC-008 R7 口径同步，15 项全过。
- **验证**：test_slicing 14、test_docs 33、test_hosted_prep 11、test_stable_copy 15、test_hosted_frontend 29，全绿。test_audio 没跑（句子边界和播放器停法没动，耳朵的 import 路径改过但语法已过编译）——下次动边界时它会连这条一起验。
- 下一步从哪接：debts「无讲稿材料的消融实验」行（引擎化已完成，owner 定的顺序）；引擎 v2（句首宁可多留、双模型会审）等材料谱系摸底数据再定。

### 2026-11-03 · 汇报规矩立档（owner：连续三轮没看懂之后）

- 「引擎化」那三轮汇报的病根 owner 点破：满篇行话（引擎化/门禁/金样集）＋错字（「蒸馅」）＋语病（「一步都不准」）；换「拿真实例子从头走一遍」的讲法后他说「比之前好很多」。据此立 **D59**：总结性汇报发出前必读 `docs/how-to-report.md`——先例子后概念、行话出现一个解释一个、一次一件事、数字带落点、发出前完整通读；两屏以上或拿不准的，先派只读 agent 以「第一次听说这个项目的人」视角复核、改完再发。
- 接线五处：正主 `docs/how-to-report.md`、`AGENTS.md` 收尾节、`CLAUDE.md`（怎么说话＋「干这件事进哪」表）、`docs/architecture.md` docs 表、`tests/test_docs.py` CURRENT_DOCS——**32 项全过**（含新文档的路径对账）。`/wrap` 的五句话收尾格式不动。
- 同日 owner 拍板技术线：**先做语义切割引擎化，完成后做无讲稿消融实验**——两件的方案要点在 `docs/debts.md` 对应行（v1 五条验收、消融的做法），下个会话从那行接。语义切割原理的权威出处仍是 SPEC-003/SPEC-004（对话里那段「一张 89 行的表怎么来」的通俗讲解没有落盘，讲法样本在 how-to-report 的「为什么有」一节）。
- 下一步从哪接：debts「语义切割引擎化」行，v1 动工（写规格 → 搬家 → 考卷门禁）。

### 2026-11-03 · 补课目录的账（owner 追问「为什么正常情况下发现不了」）

- **根因纠正**（前一笔答成「误卷入」，不对）：architecture「每一集的文件」表里 `explain_cache.json` 从 2026-09 起写的就是**「进（查过的不再花钱）」**——那笔提交是照表执行；错的是表本身，而表没有任何检查对账，实际执行早漂移了（线上在挂载卷、本机不提交）也没人回头改那行。
- 修了三件：①表改「不进」并写明为什么（重查一遍只花几分钱，换来仓库不动账）；②`test_docs.py` 加 **D6/D6b 双向对账**——解析那张表的进/不进：git 跟踪的课程文件都得在「进」里（防误提交）、「不进」的都得有 .gitignore 挡着（防垃圾挂在 git status）；改坏一次验过真咬人，31 项全过；③workflow 收尾立规矩：**交一笔前 `git status` 必须干净，故意留着的必须汇报里点名**——「做完」包括这个。
- 机制教训归档：白名单式 `git add` 让没提交的东西永远不挡道；功能性测试天生测不到卫生问题，得有专门的对账闸。下一步从哪接：照旧，孩子用线上的反馈优先。

### 2026-11-03 · 三版操作落成 docs 手册（owner 指令：「不能只落在 spec 里，要确保新 AGENTS 知道」）

- 新建 `docs/copies-and-release.md`：面向操作者的三版手册——三份表（在哪/谁用/跑哪一版/数据归谁）、日常循环（改→测→交→验→上，每步谁做、什么命令）、出问题（退回、中途失败、做一半修急件、线上回滚）、数据与密钥归属、换电脑重建。SPEC-008 的「操作手册」一节改成指过去（规则留规格、步骤住手册，一个事实只住一处）。
- 新会话必经的入口都指到它：`AGENTS.md` 红线第一条（自动读）、`CLAUDE.md`「干这件事进哪」和红线、`docs/workflow.md` 第 9 步、部署手册发版前提、architecture 的 docs 表和「三个住处」节。`tests/test_docs.py` 把它纳入对账（CURRENT_DOCS）。
- 与并行会话的衔接：另一会话同日上线（56b6079）时把我对部署手册的那行指针一并带进了提交，无冲突；其手册 §5 三处实战坑（sed 兼容 :TAG、限流别连跑两轮回归、公共课有新内容 lessons 连着盖）属服务器细节，照分工留在部署手册。
- 下一步从哪接：无待办；本条只是文档收口。

### 2026-11-03 · 上线：预热＋节目卡＋四课预热数据进了生产（owner 下令）

- owner 说「服务器也同步更新吧，记得把几个材料都加上预热模块」——按手册 §5 发**体验版当前那版 `4e217d6`**（player 103＋hosted 29 都对它全过）；四集公共课的 lesson.json＋Emily 读音文件用 `git archive HEAD lessons` 盖进 `server-data/shared`（预热数据不在镜像里，这步别漏）。
- 验证：容器内 `/api/version` hosted；303/noindex、四课 lesson.json 都有 warmup、warmup mp3 Range 206、`web/art` 两张 200、兄弟站无恙；浏览器全链（预热卡图出 → 7 个词 → 横摊 → 精听卡 → 播放器 currentTime 前进）零 JS 报错。回滚点 `listening-app:934f5488` 还在。
- 两个坑写进手册 §5 了：首次部署后 compose 里是字面 `:TAG`（sed 要兼容两种写法）；**上线后连跑两轮浏览器回归会被自己的限流拦**（第二把页面缺元素像出大事，等半分钟就好）。
- 下一步从哪接：孩子从线上站开始真的用了——他/家长的反馈走「改已有功能」；课后练习（demand 第 4 条）排上来了，先出方案。

### 2026-11-03 · 环节进入页（节目卡，SPEC-011）做出来：和预热第二轮一起等 owner 验

- owner 提「预热和精听各缺一个进入环节的页面……配张图烘托氛围感」，配图点名千问 qwen-image（D58）。他亲手把每课一图降级成「全站统一两张，先别搞这么复杂」。claude 方案立的两条规矩他认可：**一课一次**（天天开课不被拦）、**图一个家族**（同一套美术方向）。
- 配图：百炼 `qwen-image-3.0`——**走 multimodal-generation 端点、messages 格式**（text2image 端点和旧 SDK 都报 "url error"，试出来的）；1664×928 转 jpg（158KB／165KB）落 `web/art/warmup.jpg`、`listen.jpg`。每个候选先机器过目（无文字、无畸形、留白给排版）再定稿，4 张约一元。
- 页面：`web/` 的 `#stageIntro` 一张卡两用（`body.introing` 切换）；boot 第一次开课出「预热」卡、`exitWarmup` 第一次进播放器出「精听」卡（键 `listen-intro-done`）；「直接听课」＝两张卡都算过直进播放器；播放器小入口再进预热不加门；空格＝卡的主按钮。
- 测试：A91、A92、A92b、A93 新增，A83/A87b/A89/A90 按新流程改（test_player 103 项）；主流程预置键 1 变 2；hosted 给 DAY1 预置、新课开课点一下卡。
- 下一步从哪接：**owner 在体验版一次验三样**（横摊动画、先英后中节奏、两张节目卡的图和文案）→ 确认后按 D54 上线。每课一套图住 SPEC-000「以后」。

### 2026-11-03 · 预热第二轮（横摊＋先英后中＋句中点词）改完：等 owner 再验

- owner 体验完第一版给两条（D57）：①「向下滑美观度差一些」——卡片改成横摊：听完读音，词滑去左半边、右半边从零宽摊开出句子区（约 0.55 秒，词典左右栏的排法），窄屏 ≤640px 竖回来；②「先看英文，看完英文再看中文，别一上来连英文带中文都有，而且每个词都能点」——点句只出英文（关键词亮、句中每个词可点着查），「看中文」单独一步。两条都和他自己的 D10（先耳朵、再英文、中文兜底）对齐，v1 一起出其实是跳级。
- 句中点词**复用播放器那套**（孩子不用学第二套）：`explain.py` 加 `warm_sentence`／`warm_explain`／`warm_more`（配句摆成正文句子的形状，缓存键 `w<词序>` 前缀不碰正文），`serve.py` 的 explain/more 认 `sentence: "w<数字>"`；前端 `openWord` 拆成 `askWord(s,i,tag)`，配句包成 `warm:true` 的伪句子走同一条路。预热句点词**不记学习记录**——卡点以精听里的动作为准。真调一次验证过：模型把 "at the heart of" 认成词组、四个词一起亮。
- 截图目检修掉一个虫：左右栏里的按钮被 flex 默认 stretch 拉成整栏宽、「听读音」顶到分隔虚线——两栏改 `align-items: center/flex-start`，按钮回到内容宽。测试 A85/A86 按新流程改、加 A86b/A86c（点词那项把讲解接口拦成假数据，不真花钱），test_player 99、docs、hosted 全过。**备课数据、读音文件、lesson.json 零改动，纯这一层的事。**
- 下一步从哪接：owner 在体验版点「更新」验第二版（重点看横摊动画顺不顺眼、先英后中的节奏、点词出不出得来）→ 他确认后按 D54 上线这一版。

### 2026-11-03 · 预热环节第一版做出来：等 owner 在体验版上验

- 按前一天定案的 SPEC-010 全链做完：挑词实验（Fast Food 三遍，前 7 个词完全一致、6 个正是 BBC 官方 worksheet 教学词——模型从全文认得出这一集在教哪几个词，挑词＋造句一次调用 3 秒）；`pipeline/teach.py` 加 `warmup`（生成）＋`warmup_audio`（词条＋例句读音，Emily 现读存文件）、重跑沿用、`--rewarmup` 重挑；4 课（260821、250918、261009、250123）预热内容已生成，旧字段零扰动（逐字段和 git HEAD 比过）；REE（A2）课的例句难度确实跟着材料降了档。
- 页面：`web/index.html` 的 `#warmup` 一节＋`body.warming` 切换（照 `body.no-lesson` 先例）、`web/app.js` 预热一节（键盘 ← → 换词、空格＝当前主操作）、`web/style.css` 听音室语言（进度点、eq 跳动条、读音在放时词亮起）。验收 A83-A90（12 项）进 `tests/test_player.py`；截图目检时抓到一个 bug——预热时播放器卡片还露在底下，已修（藏整个 `.now`，A83 收紧）。test_player 97、test_docs 27、test_hosted_frontend 29 全过；impeccable detect 只有 --muted 既有 token 的 4.4:1 对比度警告（全站辅助文字色，保留一致性）。
- 设计两遍法走过：先 token 计划（全复用听音室词汇：pill/accent、part-nav、dot、eq、rise）对照 brief 审（主操作唯一 accent、不跳动、卡片高度稳定），frontend-design＋impeccable 两技能加载，craft-floor 过目。
- 下一步从哪接：**owner 在体验版点「更新」验**——重点听 Fast Food 的 8 个词（at the heart of、can-do attitude、the American dream、long-standing、take on、the final nail in the coffin、frosty reception、economic）挑得准不准、例句难度、Emily 读音；他确认后按 D54 只发这一版上线。

### 2026-11-02 · 预热环节定案：SPEC-010 落笔，代码未动

- owner 提「听之前先学重点词汇」，三轮对话定形（D56，形态他逐条拍板）：环节叫**预热**；5 到 8 个**关键词**（判据「不认识就影响理解」，单词、词组都行——owner 纠正了 claude「学生都认识只是听不出」的判断，也否了「词组习语优先」）；每词一页：词卡（词、音标、中文、「听读音」）→ 听完句子滑入（围绕关键词造的简单句，**默认只有声音**）→ 听不懂点句子看中英；配句用词比材料低一级（6ME 按 FCE 口径 → PET；REE A2 → KET）、最多 20 词；**无原声**（「根本不存在听原声这一说」）、无测验、右上可跳过；一课只第一次进预热，播放器留小入口。话题背景、预测问题（demand 第 3 条原有）暂缓待议。PET=B1、A2 是 KET（owner 问过，已写进规格）。
- 交付物：`specs/SPEC-010-warmup.md`（R1-R10，验收先全人工，自动检查实现时占号——不能先占号，`tests/test_docs.py` 会查编号在不在测试里）；`docs/decisions.md` 记 D56；demand 第 3 条、SPEC-000（六步表第 1 步改「预热」＋模块表加行＋说法表加词条＋下一可用号改 SPEC-011）、课程方案六步表和落地路线同步改名；欠账表预热行改成「下一步写代码」。代码一行未动。
- 下一步从哪接：挑词实验（deepseek-flash 带 6ME 材料在 Fast Food 挑三遍，对照 SPEC-010「决策依据」的参照样例，不稳先改问法）→ `pipeline/teach.py` 生成（沿用逻辑＋`--rewarmup`）→ `web/` 预热页（改界面前先加载 frontend-design 技能）→ 测试占号、`docs/architecture.md` 登记 `warmup` 字段 → 已有 4 课补齐 → 体验版交 owner 验。

### 2026-11-02 · 「更新」通路验通：owner 在体验版上点了第一次「更新」

- owner 双击 `start-trial.bat` 试了体验版（网站版第一次真用），点了亮着的「更新」：22:36 换到 57ab0fb 成了（「浏览器标签页上会显示正在听的那一集的名字」），体验版与开发版对齐（落后 0 笔）、服务他自己起着。D55 的整条链（交版→按钮亮→点→换好→按钮灰回去）在真使用里走通了。
- 密钥的处理 owner 拍板：**不换**（「就这样吧，除了我自己也没人用」）——欠账销掉，账单若现异常再换不迟。
- 下一步从哪接：主线仍是 owner 亲自过线上站 → 拍板发网址＋邀请码（欠账表第 2 件）；口语实验页等他和孩子试聊。

### 2026-11-02 · 体验版换成网站：三个地方一套代码（D55，owner 拍板）

- owner 三件拍板：①体验版和正式版「两个地方、一套代码」，正式版刚更新完与体验版同版号、之后落后；②用户全用线上版，他自己用体验版当测试站——「你开发不能影响我使用」，「更新」平时灰显、开发完点亮、点了与开发版对齐、再上线三版全对齐；③无关的启动脚本全删，只留口语实验页。邀请码泄露「换个新的就完了」（见上面同日那条）。
- 做了什么（SPEC-008 v2）：体验版从单机播放器（8765，停在 9 月 26 日）换成**网站**（8790，对外模式）——配置、账号、上传材料都是体验版自己的一份（`stable_copy.py` 建版/换版时补齐），公共课直接用这一版仓库的 `lessons/`（课随版本走，A81）；`start-player.bat`、`start-hosted.bat` 删，入口只剩 `start-trial.bat`；「更新」常驻右上角、灰显/点亮两态（A79、A80），开发版和线上永不出现、线上点接口 404（A82）；钉版本要求 player＋hosted_frontend 两份测试全过（A44 收紧）；上线手续改为**只发体验版那一版**（部署手册 §5）；claude 自己看网站用 8791、播放器用 8766。
- 测试：test_stable_copy 重写为网站版（15 项全过，真起网站走「点更新→停→换→起回来」）、test_player 85、test_hosted_frontend 29（末尾加体验版网站段，全过记指纹 `.site-tests-passed.json`）、test_hosted_server 29、test_docs 26。按钮灰/亮两态无头截图过目（灭灯＝透明底灰字空心点；亮＝琥珀呼吸）。
- 下一步从哪接：**把真体验版迁到新机制**（`stable_copy.py setup` 重建到当前提交）→ invite 交一小改动（比如标题栏一处）→ 请 owner 双击 `start-trial.bat` 点一次「更新」验通路；他点过、说好，这套就算交付。旧体验版 9 月 26 日的听记录（localhost:8765 的浏览器 localStorage）带不过去，已跟他说过。

### 2026-11-02 · 两处泄露止血：旧机作废服务能匿名取密钥（已停）；线上邀请码进过公开仓库（已换）

- owner 问三个启动文件是什么、要分体验版和开发版。查的时候顺出两件安全事：①旧机 39.105.73.114 上 9 月那次部署（systemd `listening`，没有 GET 白名单的老代码）一直开着，DNS 删了，但按 IP 强连（`curl --resolve listen-app.bayescode.com:443:39.105.73.114`）匿名 HEAD `/api-keys.txt`、`/server-config.json` 都是 200——「域名没公开」挡不住人：证书透明日志公开列着这个子域名，公开仓库里也写着这台机器和这个洞；②线上邀请码明文写在欠账表和本页，随 10-28 的提交推到了公开 GitHub。
- 处理：旧机 `systemctl disable --now listening`（可逆，`/opt/listening` 一个文件没删），复测全 502，同机活站 bayescourse.gewucode.cn 200 无恙；owner 说「换个新的就完了」→ 服务器换新邀请码（旧配置备份在服务器 `/root/listening-config-backups/`，不在构建目录里）、重启容器，旧码报「邀请码不对」、新码过关（一位数密码试，不建账号）；线上只有部署探针一个账号，没有陌生人注册。文档里的明文删了，新码只在服务器和对话里。
- 下一步从哪接：两把密钥（百炼、DeepSeek）曾随旧机洞暴露，**owner 2026-11-02 拍板不换**（「就这样吧，除了我自己也没人用」；旧机服务已停取不到新泄露，账单若现异常再换）；旧机清目录等他发话。教训见 `docs/lessons.md` 2026-11-02。

### 2026-10-31 · 《服务器部署指南》升 v1.2：网关「改完必须回写」入规；本仓快照落位

- owner 前两轮追问「总 Caddyfile 服务器比仓库多 16 行该谁提交」，同日指南升 v1.2 补上设计缺口（§6.3 新规，修订记录原话即那 16 行孤本事）：**改完网关当场回写两件**——应用片段入应用仓（本仓 `deploy/caddy-listen-app.conf` 被点名为模板，10-28 已做）＋服务器完整版回填 TinkerCode 仓（仓库版 = 重建服务器的单源）。
- 本仓动作：`docs/refs/服务器部署指南.md` 放 gitignore 快照（照阿里云配置指南先例，正本仍以羊了个词 `.ai-local` 那份为准）；`deploy-listen-app.md` §3 补上回写两步；欠账表开「回填 TinkerCode 仓」一件（**等 owner 发话即办**——要碰服务器和 TinkerCode 仓）。羊了个词自己的块片段归它会话补，不动手。
- 指南里发现的别家旧账（已报 owner，不归本仓改）：§4.1/§7 的本机路径仍写旧机的 `Desktop\PyProjects\VibeCoding\...`，迁移后实际在 `Desktop\VibeCoding\...`。

### 2026-10-29 · 换电脑迁移体检：环境与仓库全绿，程序跑通

- owner 把整个项目群迁到新笔记本。会话里的活：体检仓库＋起服务验证跑通。
- **环境逐项验过全绿**：pywork Python 3.12.13 在文档写的原路径（用户名没变）、`pip check` 无冲突、十个依赖包全可导入、Playwright chromium 已下载、Chrome 在、SSH 双备份钥匙通（两头 dry-run 推送 Everything up-to-date）、git 工作区干净且与 github/master 一致。旁边并排的 WordsAudio（615MB）、体验版 ListeningMaster-stable、api-keys.txt、server-config.json、server-data/ 全都随迁到位。
- **自检全绿**：test_docs 26、test_player 84（无头）、test_stable_copy 13。
- **起服务验证**：`serve.py 8766` 页面/课程 JSON/整段音频 200、**Range 206**（从文件中间取段、跳句能力在）、单词发音音频 200，验完已停。没跑的：test_audio（要花几分钱、改句子边界才必跑）、start-hosted/start-player 没真起（同代码已验）。
- 更正两处旧机器残留：CLAUDE.md 和本文档群的机器行 RTX 500 Ada → RTX 5070 Laptop。
- **迁移暂存清理（owner 指令，23:30）**：删 `BayesAPP/` 根的 `final-a/final-c.sha.dirs` 比对清单、`.staging-listeningmaster`（1.1G：两份运输 tar、中断的 playwright `.part` 半截包、migration-docs）和 `.staging-WordsAudio`（541M：batch-c.tar＋校验清单）。删前对账：三份落位报告 actual=expected、WordsAudio 50993 文件哈希零差异，永久证据不丢——密钥在 `Desktop\Secrets\ListeningMaster\`、登记在 `D:\SourceCode\迁移登记\ListeningMaster-仓库迁移.md`、本仓 git 在双远端。**没删的**：`.staging-SheepAndWord`（羊了个词会话的工作区，归它清）、`VibeCoding/` 根那批 `.migration-*` 暂存（别的项目迁移 23:23 还在写入、TinkerWorld 验证未开始、VibeReading 暂存是指定留存的证据档案）——动那些要等各自迁移收尾。
- 下一步从哪接：迁移无事待办；主线照旧在 owner 验收在线站（见 2026-10-28 上线那条）。

### 2026-10-28 · 部署上线：listening.app.bayescode.com 开站（统一部署机、容器形态）；部署前堵了一个密钥泄露真洞

- owner 下指令部署，给了《服务器部署指南》（兄弟软件 SheepAndWord 的 `.ai-local/docs/`，私有区永不入库）：统一部署机 **182.92.206.53**（`*.app.bayescode.com` 泛解析已指它，**DNS 一条没加**）、网关容器 `deploy-caddy-1` 按容器名反代、各应用容器挂 `deploy_default`。他中途补了两句：谷歌发音词库兄弟软件已在用（已铺在服务器上）；要单独词典就按指南 §4 的共享规范来。
- **形态**：就一个应用容器 `listeningapp`（镜像 `listening-app:934f5488`，`deploy/Dockerfile`＋`deploy/docker-compose.yml`；没有静态容器——整站过会话门、音频带账号指路，拆静态层会绕过权限）。密钥/配置/账号数据/备课台/发音词典全是挂载卷：升级换镜像、数据不动。词典按 §4.1 接**共享根** `/opt/bayescode/audio/base/google_en-GB`（硬链接羊了个词那份，零占空间；备课拷词只读它，缺词点了百炼现读、不写词库）。
- **部署前堵了一个真洞**（老代码 2026-09-28 起就有，旧域名没公开所以没出过事）：对外模式 GET/HEAD 没有白名单，匿名 `GET /api-keys.txt`、`/server-config.json`（含邀请码）直接 200。修法：serve.py GET/HEAD 白名单只放行 `/web/`、`/lessons/`、`/api/`；hosted 测试加 5 项（29 全绿），player 84、upload 22、prep 11、frontend 27、accounts 14、docs 26 全过。
- **踩了一个 compose 坑**：项目名不写默认取目录名 `deploy`，和网关栈、羊了个词撞名——这边跑 `down`/`--remove-orphans` 会把别人容器当孤儿清掉。compose 加 `name: listening` 修死。
- **验证**（全过）：303→/web/＋noindex；四集公共课匿名可听、真播放前进（Playwright 无头 26.5s→29.5s、零 JS 报错）；Range 206；密钥/配置/源码/数据路径全 404；注册错码拒绝、对码发 Secure+HttpOnly 会话（探针账号 deploy-probe@bayescode.local）；匿名上传 401；羊了个词正式站 200 无恙。服务器真材料备课（清单第 8 项，花钱）留到第一份新材料再首跑。
- 邀请码新生成（只住服务器 server-config.json；本行原先写着明文，而仓库是公开的——2026-11-02 已在服务器换新码、删掉明文）；发不发、发给谁归 owner。旧机 39.105.73.114 的 2026-09-28 部署作废待下线（2026-11-02 服务已停，清目录等 owner 发话，见 `docs/deploy-listen-app.md` §8）。
- 下一步从哪接：owner 亲自过 https://listening.app.bayescode.com → 拍板发网址＋邀请码；有反馈按 v9 改。手册全量重写在 `docs/deploy-listen-app.md`（含发版记录 §7）。

### 2026-10-28 · 接第二三四集 BBC：公共课库四集齐（本地站）；流程检验修好三个真问题

- owner 在 materials/ 建了「Easy English」「BBC 6 Minutes」两个系列夹放四份材料，让把剩下三集备出来、检验流程。整理成流水线要的形状：`materials/<期号>/` 平铺（261009、250123、250918；系列不靠文件夹，进 meta.json 的 source，侧边栏按系列自动分组；250918 的讲稿文件名多个下划线 renamed）。四课各写 meta.json（标题＋系列）。
- **流程抓到并修好三个真问题**（详见 `docs/lessons.md` 2026-10-28）：①2025 起 BBC 下载的 mp3 嵌封面图，audio.py 产出 0 字节 m4a——ffmpeg 加 `-vn`；②识别整段不给词间空格，拼词拼成巨词、250123 对上率跌到 71%——align.py 拿讲稿做字符级重切；③相邻词小粘连（欠账表 Itmeans 类，第二次出现）——`split_glued_pairs` 拆开。另手工把 250123 结尾 30 秒 BBC 节目预告标成片头片尾（它误匹配进讲稿词表，自动剔是以后的活）。
- 三课的数（手册要求记）：**261009 The cinema**（REE）识别 87 句→正文 77、对齐 99%、挪最远 140ms、机器耳朵标 2 句（内容其实听全）、32 生词、4 段、词典 291/292（缺 romcom）；**250123 快餐**（6min）68→59 正文（剔 5 句预告）、对齐 71%→**84%**（重切 9 句＋拆 2 处）、40 生词、4 段、词典 383/394（缺的多为数字年份＋cando/dreamswhich 两个残留粘词）；**250918 机器人**（6min）74→62 正文、对齐 86%、50 生词、5 段、词典 386/396（缺 r2d2、pixar's 这类）。抽查讲解正常（词组 at all、mind of its own 归组对）。
- `test_player.py --lesson` 第一次真跑别的课，修了四处写死第一课的假设（URL 带课名、段末两句时长、小圆点同段、避开段末句）；四课全绿（84/78/79/79）。公共课库 `server-data/shared/lessons/` 四集，本地验收站（8790）侧边栏已见、按两个系列分组。三集备课花费约 1 元。
- DNS 现状（owner 2026-10-28 截图）：`*.app.bayescode.com` 已有泛解析 → **182.92.206.53**（另一个软件已挂 * 上）；旧 `listen-app` → 39.105.73.114 可删；`listening` 无精确记录。**部署服务器定了才知要不要加记录**：是 182.92.206.53 就复用泛解析、一条不用加；是别的 IP 就加一条 `listening` 精确 A 记录盖过泛解析。部署要求 owner 下个对话给。
- 下一步从哪接：owner 在本地验收站过四集（重点听 250123 开头 31-58 秒重切段、结尾预告已剔）；验收过＋DNS 好了按手册部署。

### 2026-10-26 · 对外版免登录改造（D53）本地验收版搭好；固定流程立起来（D54）

- owner 三件拍板：**访客免登录**（一上来就能听，先拿去给别人试）、**域名换 listening.app.bayescode.com**（所有应用统一挂 app.bayescode.com 下）、**上传和登录押后再研究**。另立固定流程（D54）：一切改动先做本地验收版、他全部确认后才动服务器；方案确认全在对话里说、文字拍板，不用工具的选项卡（写进了 CLAUDE.md 怎么说话和 workflow 第 3、9 步）。
- 做了什么（SPEC-009 v7）：serve.py 对外模式加匿名层——GET 门放行页面/音频/`/api/library`/点词三接口，`/lessons/` 按身份指路（已登录账号目录优先、落公共库，匿名只有公共库 `server-data/shared/lessons/`，R14 只放 owner 拍板的课），`/api/library` 带 `user` 字段；上传/备课/删材料/补讲稿照旧 401，限流和 noindex 不动。前端 library.js 匿名态（材料区/上传隐藏、「登录」小入口、课区标题「听力材料」、空库「内容马上就来」）；login.html 加「先直接体验」。本地验收版：`start-hosted.bat`（8790，读 gitignore 的本地 server-config.json，邀请码 listen-2026）＋公共库铺了《咖啡》。冒烟全过（匿名 303→/web/、library 出 user:null＋Coffee、音频 206、点词命中缓存、上传 401、注册登录照常、已登录看得到公共课）。
- 域名侧：deploy 三件物料和部署手册全改成 listening.app.bayescode.com（旧块整删不留跳转）；手册新增 1b 铺公共课库一步、验证清单前两条改成匿名体验。
- 下一步从哪接：**owner 双击 `start-hosted.bat` 验收**（访客视角＋登录视角）→ 过了等他加 DNS（listening.app → 39.105.73.114）再按手册部署；反馈意见回来按 v8 改。

### 2026-10-25 · 仓库搬家到 BayesAPP：git 随文件夹一起过来了，断掉的 worktree 链接修好

- owner 把整个项目群从桌面 `WorkSpace/` 拷到 `BayesAPP/`（开发版、体验版 `ListeningMaster-stable`、发音词典 `WordsAudio` 并排；旧位置已删，桌面找不到别的 ListeningMaster）。会话里的活：梳理搬家后有没有问题＋确认 git。
- **git 不用新建**：`.git` 随拷贝一起过来了——完整历史、双远端（gitee 私有＋github 公开）、身份配置都在；两头 `ls-remote` 验过钥匙还认，本地 HEAD 和两个远端一致（a59afda，无待推）。
- **发现并修了一个真问题**：体验版是本仓库的 worktree（SPEC-008），靠绝对路径互指，搬家后两头都还指着已删的 `Desktop\WorkSpace\...`——体验版里 git 失效，owner 点「更新」换版本会坏。修法：改写体验版 `.git` 文件指回新主仓库＋`git worktree repair`；修后 `git worktree list` 两份都在新路径、体验版里 git 命令恢复（99c4d1d，只剩运行期缓存改动）。**以后再整目录搬家，worktree 链接都要重修一遍。**
- 发音词典零改动兼容：`pipeline/tts.py` 的 `LIBRARY = ROOT.parent / "WordsAudio"` 是相对仓库的，新位置 `BayesAPP\WordsAudio` 正好并排；验证解析正确、50525 个文件都在。密钥文件（api-keys.txt、开发密钥.md、阿里云配置指南）都随拷贝在、.gitignore 全挡住。`start-player.bat` 按「目录名＋-stable」找体验版，新布局天然符合。
- 文档改口径四处：environment 工具表（词典位置）、architecture 两份代码一节、SPEC-008 R1、stable_copy.py 文档串——「WorkSpace\」改「BayesAPP\」。handoff 2026-09-24 那条是历史记录，不动。
- **顺手撞见并修好一个旧伤**：`tests/test_stable_copy.py` 第一项就挂——2026-09-28 serve.py 重写后启动要 `import accounts`，这份测试自建最小仓库的文件清单没跟着加（那次改完没重跑它，最后全过记录 09-24）。清单补上 `accounts.py`，13 项全过。教训进 `docs/lessons.md`（2026-10-25 两条：worktree 搬家要重修、启动 import 变更要同步测试清单）。
- 下一步从哪接：不变——owner 和孩子试口语实验页（D52）、owner 复验对外版 v6 说「上」。

### 2026-10-12 · 口语实验页搭好：A/B 两个千问实时语音模型（D52）

- owner 提新方向：把口语结合进来——听力材料当话题，解决单纯练口语没话题的尬聊；拍板实验先行、A/B 并排、先本地（D52）。主线不变：对外版 v6 仍等他复验说「上」。
- 做了什么：`pipeline/speak_lab.py`（8770 静态页＋出陪练提示词；8771 WebSocket 桥，网页⇄百炼 Realtime 原样转发，密钥只在服务端；`mock` 假模型不花钱；`--selftest` 连真模型验证）＋ `web/speak-lab.html`（自包含：选模型/选课/孩子大人、实时转写、每轮接话延迟、10 分钟封顶、转写存文本和 JSON、「事件」面板看原始协议）。不碰播放器和 serve.py 一行。
- 教学设计住 `build_prompt`（服务端）：拿 lesson.json 的标题、分段、生词挑 8 个、三句短原话，拼「Emma 陪练」的系统提示——B1 慢速短句、一次一个问题、不纠错只重述、卡住给词、引导用关键词、聊完具体地夸一句。**改提示词改这里。**
- 实测（selftest 放课程正文 6 秒＋2 秒静音）：两个模型全链路通。**3.8** 用 semantic_vad（嵌套 audio 配置一次谈成），说完到出声 **0.51 秒**，识别逐字听出正文；**3.1** 只认 server_vad/smart_turn（报错原文给了三挡），server_vad 下 **0.33 秒**；**3.1 的 smart_turn 会把推流音频当环境音**（ambient_audio_transcription 只转写、不接话），配置候选里 server_vad 排第一。百炼 Realtime 走旧地址 dashscope.aliyuncs.com 直连，**不需要业务空间**（文档说 3.8 要绑，实测不用）。
- 冒烟：mock 整链 Playwright 全过、零 JS 报错。环境坑：这台无头 Chromium 的假麦克风设备不生效（getUserMedia 报 NotSupportedError），用 WebAudio 造正弦波流当麦克风绕过；真机上不受影响。修了一个真 bug：`.model input` 选择器把音色输入框也藏了。三屏截图视觉核过（开始屏、对话屏、小结屏）。
- 下一步从哪接：owner 和孩子各试几轮（起服务一条命令，见 CLAUDE.md 口语实验页那行），转写发回来 → claude 审转写（守话题、难度、关键词回收）＋对延迟和百炼账单出 A/B 评估 → 过了写正式规格（口语模块排进课程六步闭环第 5、6 步之间）；不过就记档换备选路线（识别＋DeepSeek＋Emily 拼流水线）。

### 2026-09-29 · GitHub 公开仓库同步接上（D51）；推送前抹掉 asr_raw 里的过期 OSS 签名

- owner 建好 GitHub 仓库 `wzz427/listeningmaster`，把 claude 生成的专用钥匙加了上去（GitHub 上登记名 **agent-access**，本机 `~/.ssh/github_wzz`；`ssh -T` 验过，回 Hi wzz427）。已加远端 `github`，全部提交推上去。
- claude 提出过冲突：git 历史里有完整一集 BBC 音频＋讲稿，和红线「不上传公开地址」打架。owner 拍板（**D51**）：仓库里的 BBC 素材都是 **sample**，这个仓库就该开放，以后放的也都是 sample；他自建的听力材料库会专门建目录、不进这个仓库。红线改口径：管的是服务器上各家上传的材料（不外传）和他以后自建的库（不进 git）；`CLAUDE.md`、`AGENTS.md` 摘录、`docs/environment.md`、`/wrap` 第 4 步同步改，备份变双远端（gitee 私有＋github 公开）。
- 推前把全仓扫了一遍密钥字样：唯一命中 `lessons/260821/asr_raw.json`——2026-09 备课时 ASR 服务返回的带签名下载链接（OSSAccessKeyId＋Signature）——按「密钥不入仓库」抹成 REDACTED（`align.py` 只读里面的句级时间戳，不受影响）。git 历史旧提交里仍有该字样：只有钥匙 ID 没有密钥半边、签名已过期、不可用，评过不值得洗历史。
- **开发密钥总账（owner 2026-09-29 要的，第二版改 MD 重组成样）**：仓库根 `开发密钥.md`（`.gitignore` 第一区挡着，.txt/.md 两条都有）。第一版被 owner 批「乱」：指南密钥章节和 密钥总备份-secrets.md 是同一批内容抄了两遍、07-backup-secrets.md 是方法论文章也被整篇抄、SSH 用途表有 bug（拿带 .pub 的文件名查不带 .pub 的字典、四把全落「用途待认」兜底）。第二版按平台重组：三十秒总览表＋每把钥匙一节（管什么/在哪/指纹/泄了怎么办）＋私钥恢复原文进附录；07-backup-secrets.md 只留一行附注。整理中修掉一个真漏洞：第一版正则 `sk-[A-Za-z0-9]{8,}` 漏了带连字符点号的钥匙（sk-ws-H.EDID… 那把开发侧 Qwen 没遮住），第二版宽匹配验过 0 残留。owner 授权过 claude 读这份文件做重组（密钥值进过一次上下文）。
- 下一步从哪接：**owner 复验 v6**（登录、空库进场、上传、讲稿文件、系列叫法）→ 说「上」→ 才发网址和邀请码（之后回来接课程主线：预习页规格，`docs/listening-led-course.md` 方案仍在等他过目）。

### 2026-09-28 · 部署资源到位：轻量服务器＋bayescode.com；claude 建议子域名 ting；密钥指南已挡在 git 外

- owner 给了部署资源：先用轻量服务器「Ubuntu-yilt」，有用户再迁 ECS；域名 bayescode.com 已备案；设想放 bayescode.com/apps 路径下，问 claude 要不要子域名；未来想在 bayescode.com 下做一系列应用。给了 `docs/refs/阿里云配置指南.md`（他的阿里云账号、三台服务器、密钥、从零搭机的完整手册，来自 TinkerCode 项目的经验沉淀）。
- 🔴 该文件**含密钥明文**（百炼/DeepSeek key、OSS AccessKey、SSH 私钥路径等），当时不属 .gitignore——已第一时间加进去（第二行），git status 不再显示；它自己也写着「永不入库」。以后 `git add -A` 安全。
- claude 的两个建议（等 owner 点头）：**子域名 ting.bayescode.com**，不是 /apps 路径（路径让每个应用背着前缀过日子：URL、cookie、反代规则互相挤；子域名各管各的，Caddy 加一个站点块就是一个新应用，证书自动签，子域名不用单独备案；bayescode.com 根域留给导航门面）。**机器对号**：指南里三台没有叫 Ubuntu-yilt 的——两台轻量里 39.105.73.114（2核4G/50G，TinkerCode 回滚备胎＋课程官网机）可用；47.95.122.198 是哨兵监控机，别用（指南铁律：监控者不能和被监控者同生共死）。
- 轻量带宽坑（指南坑①，TinkerCode 实测整机被钳约 1Mbps）：一路 m4a 约 8KB/s，1Mbps ≈ 15 路同时听——渐进试用够；迁移触发条件（并发经常近顶/家长上几十家）写进规格；迁移手册指南 §4 现成。
- 部署形态预告：用 39.105.73.114 上现成的 Caddy 加站点块反代到我们的服务，服务 systemd 托管（journald 自带日志轮转，避开指南坑⑩）；不动机器上现有的备胎和官网。
- 下一步从哪接：owner 确认子域名方案＋机器 IP → 写 SPEC-009（对外发布：访问码、多集列表、serve.py 对外模式、部署操作手册）→ 动工。
- 当天 owner 全部拍板（D48）：子域名定 `listen-app.bayescode.com`（要带 -app 字样）；机器确认 39.105.73.114；写规格时要把「**听力资料管理**」功能带上——页面上加侧边栏显示资料库的各种信息，他点名要设计。**SPEC-009 已写**（`specs/SPEC-009-hosted-trial.md`，草稿）：R1-R11（访问码挡全站、错码锁、noindex、关更新机制、限流、部署形态、DNS 证书、迁移触发、侧边栏、学习记录按域名、上线要他亲口说「上」）＋侧边栏设计（浮层不挤压主卡片、系列分组、每集一行：进度点＋标题＋时长·难度、当前集高亮、底部预留上传入口但第一版不显示）＋三个先做的实验（Linux 跑 serve.py、Caddy 加块先 diff、localStorage 域名隔离给 owner 说明）。D20 修订为「网页为主、客户端为离线选项」。
- 下一步从哪接（更新）：按 SPEC-009 动工——顺序：serve.py 对外模式 → 资料库侧边栏 → 备课一条命令备 3 到 5 集（欠账表那行一起销）→ 部署操作手册 → 上线前 owner 验。
- 随后 owner 说「开干」，并加三条新要求（D49，全部进 SPEC-009 v2）：**账号登录**（先做邮箱；登录后保存该账号上传的听力资料）；**服务器无默认内容**（他自己的机器也一样手动上传，不默认放 BBC 课）；上传＋自动备课因此进第一版（推翻 v1 的「一码通吃、claude 集中备课」）。注册加**邀请码**（claude 排的：一个码守熟人圈红线，比开放注册稳）。
- 动工第一块已完成：`pipeline/accounts.py`（邮箱注册要邀请码、登录发会话 30 天、连错 10 次锁 10 分钟、密码只存 PBKDF2 哈希、会话落盘重启不掉线、账号目录用邮箱哈希短 id）＋ `tests/test_accounts.py`（14 项全过）；`server-data/`、`server-config.json` 进 .gitignore；architecture.md 登记两个新文件。
- 下一步从哪接（最新）：**接 serve.py 对外模式**——登录页（web/ 加一个登录视图）、`/api/register` `/api/login` `/api/logout` 接 accounts.py、会话 cookie 挡全站、noindex、限流；然后上传接口＋**手动备课**（owner 2026-09-28 加的要求：上传和备课不联动，材料生命周期 未备课→备课中→已备好/失败可重试，D50、SPEC-009 v3 两区四状态）；然后侧边栏（数据源 `/api/library`：材料带状态、课带元数据）；最后部署手册。上线前 owner 亲口说「上」。
- **开发第一块完成（2026-09-28，提交见 git）**：`pipeline/serve.py` 重写加对外模式（--hosted，读 `server-config.json`）——没会话页面/音频/接口全挡（303 去登录页或 401）、注册（邀请码）即登录、登出、noindex、POST 每 IP 每分钟 30 次（反代下取 X-Forwarded-For）、换版本机制关闭（version 报 hosted、/api/update 404）、Windows 端口独占锁只在本地模式生效；本地模式行为不变（test_player 84 项全过）。新文件 `web/login.html`（自包含登录/注册页）、`tests/test_hosted_server.py`（15 项全过）。`pipeline/accounts.py`＋`tests/test_accounts.py`（14 项）此前已落。四份检查全绿：docs 25、player 84、hosted 15、accounts 14。
- **开发第二块完成（2026-09-28，6921c2f）**：上传＋资料库＋删材料的后端。`POST /api/upload`（音频按原始字节当请求体、文件名/标题/讲稿走 URL 参数——不走表单，省编码、进度条好做；只收 mp3/m4a/wav，默认 60MB 上限，可配）；存 `server-data/<账号id>/materials/<材料id>/`（audio.* ＋可选 script.txt ＋ meta.json，state=new——**不触发备课**，D50）；`GET /api/library` 出两区数据（材料按状态排：备课中最上、失败次之、未备课在后，变课的不占材料区；课带标题/来源/句数/时长——时长取句子 end 最大值）；`POST /api/material/delete`（备课中不许删）；对外模式下 `/lessons/...` 按账号指到自己目录（translate_path 重指，两账号互相看不到）。修了一个真毛病：没登录传大文件被拒时没读请求体、残体顶坏连接——这类拒绝带 Connection: close。`tests/test_hosted_upload.py` 16 项全过；player 84、docs 25 仍全过。
- **开发第三块完成（2026-09-28）**：手动备课的后台任务（SPEC-009 R7）。`POST /api/prep`：点「备课」先把 meta 置 prepping（重试立刻 409、资料库马上见状态）再进串行队列；后台 worker 把材料搬进备课台（`materials/<课>`，台子位置可配）、依次跑 SPEC-002 的六步（一步一个程序、带课名、超时 15 分钟/步），成了把 `lessons/<课>` 搬进该账号目录、拆台；失败停在 failed、错误归成人话三类（音频读不了/识别没成功/没备成）、failed_step 给运维；失败不拆台（留着诊断）。`prep_command` 配置可把六步整链换成假命令——`tests/test_hosted_prep.py`（11 项全过）用它跑通整个状态机：排队、备课中挡重复点、材料毕业进课区、失败重试。真六步首次真跑排在部署验证（不烧钱跑不了真识别）。
- **真六步接上的已知缺口（下一块，部署验证前要做）**：① 上传的讲稿是纯文本 script.txt，pipeline 第 3 步只认 BBC transcript.pdf（SPEC-002 R8）；② audio.py 只认 mp3，上传却收三种（要么收紧要么转码）；③ teach.py 标题/出处写死（SPEC-002 R9）；④ 点词现查（/api/explain 等）还查全局 `lessons/`，账号的课点词会 404——explain 要按账号指路。
- **开发第四块完成（2026-09-28）**：真六步接上、四件缺口清零。① 讲稿认纯文本：`transcript.py` 的 `_clean_lines` 加 .txt 分支（「说话人: 内容」自动拆行，烟测验过 Georgie/Neil 六话轮全对），`align.py` 找讲稿先 PDF 后 transcript.txt、都没有就报人话「把讲稿粘进来」（无讲稿的路仍是 SPEC-002 R8 欠账）；② 上传收紧只收 mp3（`serve.py`，BBC 下载的就是 mp3）；③ `teach.py` 标题/出处从 `materials/<课>/meta.json` 读（R9 销账；serve.py 备课台会把上传的 meta.json 和讲稿改名带过去）；④ 点词现查按账号指路：`explain.py` 全链加 `root` 参数（默认仓库 lessons/，本地模式不变），serve.py 对外模式传账号目录。全套验证：prep 11、upload 16、server 15、accounts 14、docs 25、player 84，全过。
- **开发第五块完成（2026-09-28）：资料库侧边栏前端**（SPEC-009 R8，v4 落地补充节记了实现时的决定）。新文件 `web/library.js`（对外模式专用，app.js 只在服务报 copy=hosted 时经 `startPage` 进来——hostedStart 选课/空库、hostedLessonMissing 换去处；本地模式一个字节不执行）：侧边栏两区四状态（浮层从左滑出不挤压主卡片、开合选择记在 localStorage、空库不叠侧边栏只显示待机画面）、上传面板（原始字节＋进度条、选错文件给一句人话、讲稿字段注明「要备课就得有」）、备课轮询 2.5 秒（已用时本地一秒一秒数）、材料变课那一刻课行高亮＋顶部「备好了〔去听〕」通知、进度点三态（app.js 在整集最后一段播完写 `listening:<课>:done`）、登出。`app.js` 只动四处：startPage 启动入口、boot 的 404 兜底、键盘守卫认 TEXTAREA、听完记 done。serve.py 两小改：上传 URL 参数去掉二次 unquote（parse_qs 已解过、标题带 % 会坏）、`/api/library` 材料带 `has_script`（没讲稿的行给提示）。`tests/test_hosted_frontend.py`（新，22 项：注册→空库→上传→备课轮询到毕业→切课→进度点→失败重试→删除→登出）。全套验证：frontend 22、player 84、docs 25、server 15、upload 16、prep 11 全过；四张截图亲眼看核过（待机、侧边栏叠播放器、收起后、上传面板），无重叠裁切。
- **开发第六块完成（2026-09-28）：部署物料备齐**（SPEC-009 v5）。`docs/deploy-listen-app.md`：从零到上线（`git -c core.autocrlf=false archive` 传代码＋核对文件数、WordsAudio 词典并排放、api-keys.txt/server-config.json 放好 chmod 600、venv＋`requirements.txt`、systemd、Caddy 先拉回 diff 再追加 `deploy/caddy-listen-app.conf`、DNS、八步验证清单从免费到花钱排序）＋日常运维（journalctl、更新代码、备份 server-data、找回密码、下线回滚、R9 迁移备忘）。物料三件在 `deploy/`（listening.service、server-config.example.json、caddy-listen-app.conf），依赖清单 `requirements.txt`（dashscope/openai/pypdf/numpy/imageio-ffmpeg，版本是 pywork 验证过的一组；wordfreq 只有重建词典才要）。`tests/test_player.py` 加 `--lesson <课名>`：服务器上验新材料用；两处写死第一集数据的检查（词组 cut down on）只在默认课跑。player 84 项重跑全过、docs 25 项全过。
- **实际部署完成到只差 DNS（2026-09-28，owner 说「同意」后执行）**。39.105.73.114 上：代码 349 文件对数一致、词典 50007 文件分毫不差、api-keys.txt/server-config.json（chmod 600，邀请码已生成只在服务器和 owner 手里）、listen 系统账号、venv＋五包（服务器 Python 3.10 → numpy 落到 2.2.6，requirements 注释已写明）、`listening.service` active 且开机自启（curl /api/version 报 hosted、noindex 头在）。**两个实际发现已回写文档**：① 这台机器 Caddy 是 docker 容器 deploy-caddy-1（带着备胎栈），站点块追加到宿主机 /opt/tinkercode/deploy/Caddyfile 后 `docker exec` 优雅重载，三个容器无恙、bayescourse 官网 https 仍 200；② 容器里的 127.0.0.1 不是宿主机——serve.py 加了 `bind` 配置（默认 127.0.0.1 不变，服务器写 0.0.0.0，靠轻量防火墙挡外网，test_hosted_server 15 项重跑全过）。Caddyfile 留了两份底（服务器原目录旁＋开发机 `WorkSpace/listen-deploy-backup/`）。**卡在 owner：DNS A 记录 `listen-app.bayescode.com → 39.105.73.114` 还没加**（加了之后 Caddy 自动签证书，就能走验证清单：HTTPS/noindex/注册/隔离/真材料六步——六步那步花钱，跑前再说一声）。
- **上线验证全部完成（2026-09-28 晚）**。owner 加了 DNS A 记录（截图确认）→ 权威解析即时生效、本地 DNS 几分钟后跟上（中间 Let's Encrypt 被 NXDOMAIN 否定缓存挡了两轮，一次优雅重载触发重签、证书拿下）。免费清单逐项过：HTTPS 200＋正式证书＋noindex；错邀请码一句「邀请码不对」；注册发 HttpOnly+Secure 会话；空库数据对。**真材料六步（owner 说「跑」后执行，烧了百炼和 DeepSeek 的钱）**：第一集《咖啡》mp3＋讲稿纯文本（54 行「说话人: 内容」，开发机从 transcript.pdf 转好再传）上传 6.5MB → 点备课 → **138 秒毕业成课**：98 句 4 段 362 秒，和开发机备的一致；lesson.json/audio.m4a/Range 中段取 206 全通；journald 零报错；备课台拆干净。真浏览器（Playwright 打生产站）播放真实前进、39 个句子小块、画面截图亲眼核过和开发版一致（第一次进站侧边栏自动展开挡着播放键是设计行为，Esc/× 收起——测试里要先收）。服务器上留了部署检查账号 `deploy-check@bayescode.local`（一节课在里面）；owner 自己注册的账号是空库——「无默认内容」的承诺没有破。**现在球在 owner：亲自把整站过一遍，说「上」才发网址和邀请码。**
- **owner 首轮验收五条，全改完（2026-09-28 深夜，SPEC-009 v6）**。他开生产站过了一遍，提五条：① 登录不该要邀请码——查实是真 bug：login.html 的 `label{display:block}` 压掉浏览器默认的 `[hidden]`，邀请码框在登录页一直露着；修掉，并加「记住邮箱」（第二次登录只输密码）；② 空库不该被「上传材料」整屏挡住——删掉待机遮罩，播放器照常进场（说话人行/播放控制收起，卡片里压暗声浪＋一句邀请＋「上传一集」按钮），空状态单独成型；③ 上传面板重设计——先加载了 frontend-design 技能（CLAUDE.md 改界面行已写回这条规矩）：选音频的拖放区当面板主角（拖入/点击都行，选好变「票」），「上传」通栏垫底，讲稿和标题系列退后；④ 讲稿改传文件（TXT/PDF/MD）不再粘贴、不再说「要备课就得有」——新接口 `/api/material/script`（≤2MB，后传顶先传，TXT/MD 存 script.txt、PDF 存 script.pdf，备课台两种都认），材料行和失败行都有「＋讲稿」就地补传，备课没讲稿的报错也改成指路的说法；⑤「来源」改叫「系列」。检查：frontend 24、upload 22（＋讲稿接口 6 项）、player 84、prep 11、server 15、accounts 14 全过；新界面截图亲眼核过（空状态播放器、拖放区）。
- **异地备份接上了（2026-09-28）**：owner 问起 Gitee 备份——此前这个仓库没有远端、只活在本机（疏漏，已认领）。owner 建了私有库 `wzz427/listening-master-backup`，配好远端 `gitee`（走他 `~/.ssh/config` 里那把专门的 `gitee_wzz427` 钥匙），全部提交已推。「提交后顺手推」写进了 `CLAUDE.md`「环境与命令」、`docs/environment.md` 工具表和 `/wrap` 第 4 步。备份不含密钥（gitignore 挡着）；server-data 的备份是部署手册第 7 节另说的事。
- 下一步从哪接：owner 复验 v6（登录、空库进场、上传、讲稿文件、系列叫法）→ 说「上」发布（之后回来接课程主线：预习页规格，`docs/listening-led-course.md` 方案仍在等他过目）。

### 2026-09-26 · 主线再改道：owner 要先做对外试用发布（他的阿里云服务器），课程排后

- owner 2026-09-26 傍晚：「下一步先做 Web 或客户端的形式，把服务真正给别人用——只有让别人试用才能发现更多问题，不能全靠自己想。」他有一台阿里云服务器和域名。记 D47；他主动推翻了「给孩子用顺再给家长」的旧门槛。
- claude 方案（已当面提，等他点头＋三个事实）：**网页版发布**——serve.py 加「对外模式」（访问码挡整个站含音频和接口、noindex、关 /api/update、点词接口限流）；多集列表页（`web/app.js` 本来就吃 `?lesson=` 参数，只差入口页）；备课一条命令被提前拉起，备 3 到 5 集 Real Easy English；上线走操作手册模式（HTTPS 证书、安全组、部署脚本），**上线动作等 owner 亲口说「上」**。密钥上服务器＝D29 方向落地。客户端（D20）不变，留给家长自带材料阶段，界面同一套。
- 要他给的三个事实：服务器地域（大陆要备案才能绑域名，香港不用）、域名备案状态、用哪个子域名。
- 他追问：Web 端不适合用户加工自己的资料、建自己的库（产品大特色），怎么办？claude 的答案：**每家在服务器上有自己账号下的库**——上传按钮替代导入按钮，交互一样；一集 mp3 几 MB 秒传；备课重活本来就要联网调百炼/DeepSeek，放服务器跑比放家长电脑稳（零安装零环境）；库跟账号走、跨设备不丢。完全离线/不想上服务器的，才需要客户端（D20 保留为离线选项，同一套界面）。试用版第一版先不放上传（集中备课大家用），上传→自动备课→进自己的库排在试用反馈之后做——正好是 `demand.md` 第 1 条的落点。等他对此表态，可能反过来修订 D20 的终形。
- 他又问规模化：认识的家长挺多，后面逐步多给家长用，存储会不会爆、贵不贵？claude 查价算账（2026-09-26）：一集在服务器上约 10 到 15MB；**共享课程库一份全家共用**（BBC 课统一备，100 集才 1.5GB），个人库只存各家独特上传；100 家每家 300MB 独特内容也才 30GB；OSS 标准存储 0.09 元/GB/月（2026 年下调后，上传免费、外网流出忙时 0.5/闲时 0.25 元/GB）→ 30GB 约 2.7 元/月，流量每月十来块；ECS 自带系统盘一般 40GB，初期一分钱不用加。结论：100 家规模存储加流量每月几块到二十块，比服务器租金低一个量级；架构定「共享库＋个人库＋每家软上限」，发码制不开放注册守熟人圈红线。
- 下一步从哪接：owner 回方案意见＋三个事实 → 写 SPEC-009（对外发布）→ 动工。课程方案 `docs/listening-led-course.md` 仍在等他过目，发布上线后回头接预习页。

### 2026-09-26 · 人设升级资深英语课程老师；调研出课程方案 `docs/listening-led-course.md`

- owner 2026-09-26：「先做课程。你把自己当成资深英语老师去做调研和研究，出方案再来跟我说计划；不要反过来问我，我就是个等着老师教的学生。」理念他定向：以听力为牵引，带动英语综合能力。人设、理念、工作方式写进 `CLAUDE.md`「你是谁」和 AGENTS.md（D45）。
- 调研（补 `docs/research/2026-09-12-products-teaching-tech-survey.md` 五）：Nation 四股线、Vandergrift & Goh 元认知循环完整序列、Krashen 窄听、泛听操作参数；已有的 Field 诊断、Goh 解码、字幕、听前、听写研究直接复用。
- 方案全文 `docs/listening-led-course.md`：理念四条、学生画像（第一批就是 owner 和孩子）、一集六步闭环（预习→整段盲听→逐句精听→**原速复听**（新加的一环，练流畅）→卡点练习→自动复盘）、单元＝同系列 4 到 6 集窄听、一周 2 到 3 集、4 到 6 周 PET 测一次、材料阶梯（Real Easy English→The English We Speak/6 Minute English→B1+）、落地路线（SPEC-009 预习页→SPEC-010 课后练习→SPEC-011 复盘统计，跟读以后）。`tests/test_docs.py` 的 CURRENT_DOCS 把 course.md 管上。
- owner 随后要求：调研报告也要写成文档、住 `docs/research/` 文件夹。已建课程设计调研报告（十三个部分：问题、解码断点、四股线、元认知循环、听前/听中/听后、泛听窄听、动机、竞品课程视角、证据强度、十条设计推论、参考文献）；调研摘要改成摘要＋索引，报告也进了 CURRENT_DOCS。以后每次调研一篇报告放这里。
- owner 再批文件名：course、research 这类一词笼统名不许用，调研性质的文档要住 `docs/research/`。已改（D46，规矩进 CLAUDE.md 红线）：课程方案 `course.md`→`docs/listening-led-course.md`；调研摘要 `research.md` 挪进文件夹改名 `docs/research/2026-09-12-products-teaching-tech-survey.md`；报告加日期前缀 `docs/research/2026-09-26-listening-led-course-design.md`；全仓引用跟着改。教训：批量替换用 Python 走的——shell 循环在 Windows 路径上吃反斜杠又吃 CRLF，两次没成，别再用。
- 下一步从哪接：owner 过目方案（本会话的汇报消息就是）→ 点头或提修改 → 写 SPEC-009 预习页动工。

### 2026-09-26 · owner 拍板两件、抛出方向之问：先做课程，还是先定客户端/网页

- owner 拍板：「陪孩子用第一集」押后、不记欠账（「给其他家长用」跟着改成等他发话；预习、练习两份规格改为不等试用数据，决策 D44）；api-keys.txt 不挪出项目文件夹（D43）。欠账表照改。
- 两件名词问答：api-keys「挪窝」是把密钥文件移出项目文件夹的防误提交保险，他不要，销掉（D43）；D17「连续播放中点了看文字，这句播完就停」已解释，他拍板保留，销账。
- 方向之问收口：② owner 2026-09-26 拍板**客户端**——给家长的就是 .EXE 安装包：装上把自己找的材料上传（导入）进去、几分钟变一节课、攒成自己的本机资料库（他的原话：该鼓励家长建库）。claude 上一轮说的「本地小程序」就是同一个东西，但词是自造的、把他绕晕了，弃用；他问得对——电脑使用者眼里只有网页和 .EXE。工程上界面沿用现有这套代码套壳，D20 落定，`demand.md` 第 5 条和平台约束已照改。
- 下一步从哪接：owner 点头「课程功能先做」就从预习页起（先对话再写 SPEC-009）；材料上传/导入＋备课一条命令排在接第二集素材时（观察@2026-10-01）；EXE 打包、资料库界面排在分享给家长之前（owner 发话）。

### 2026-09-26 · owner 验过界面整理，说「这次可以了」；本会话收尾，开新会话接下面的研发

- 这个会话从移交开始干的活，全部发出去、owner 验过：项目从 Claude Code 移交到 ZCode（AGENTS.md、/wrap、D36-D42）；播放器第六版（拖的热区、时间读数、卡片常驻提示语）、第七版（信息并一行、删整集分段条、速度归用户 0.6/0.8/1.0、重听并成一个键、单词卡展开不挪窝、声浪做大）、界面整理第二轮（段名并到右侧一组、上一段/下一段导航 R24）。
- 现在的样子：体验版和开发版同在 99c4d1d（owner 22:19 点了「更新」，服务开着）；他逐版反馈了四轮（截图 + 六条 + 两条），最后一轮说可以了。屏幕从 8 个横带收成 4 个：信息一行（左说话人+状态牌，右 ‹ 段号·标题·句数 ›）→ 卡片（待机大声浪）→ 本段进度条+时间读数 → 按钮组和语速。
- 最近一次跑的验证：`tests/test_player.py` 84 项全过、`tests/test_docs.py` 21 项全过（都是 2026-09-26，99c4d1d 提交前）；`tests/test_stable_copy.py` 最近一次 2026-09-24 全过（本次没改 stable_copy/serve/bat）；`tests/test_audio.py` 没跑（句子边界和播放器的停法没动）。
- 没有后台任务，没有改了一半的代码，工作树干净。
- 新会话怎么开始：AGENTS.md 自动进上下文 → `CLAUDE.md` → `docs/debts.md`「现在就能动手」→ 本页；owner 一开口给新活就先干新活。上下文将满或一段做完敲 `/wrap` 收尾。
- 下一步从哪接：主线等**孩子试用第一集**（卡点数据是预习页、课后练习两份规格的输入）；观察@2026-10-01 接第二集素材时把备课串成一条命令。owner 侧还欠三个回复：Web 还是客户端（D20）、D17 交互确认、要不要把 `api-keys.txt` 移出仓库。

### 2026-09-26 · 界面整理第二轮：段名并到右侧一组；加了上一段/下一段导航

- owner 看了第七版截图提了两条：「平时怎么喝咖啡」不该跟在人名后面，段名应该和段号、句数是一组（第1段：平时怎么喝咖啡，共39句）；整集分段条删了以后，四段之间怎么切？要有「上一段」「下一段」导航，位置让我设计。
- 做了什么：
  - 信息行重排（R2 第二轮）：左边头像 + 说话人 + 状态牌；右边 `‹ 第几段 · 段标题 · 第几句/共几句 ›`。
  - 段导航（新规则 R24、决策 D42）：段信息两侧两个圆形按钮，点了从那段开头连续播（播放类动作，和原来点整集条上的一段一样）；到头的一边灰掉，悬停写明去哪一段。没加进底下四个大按钮——句级和段级不混。
  - 新验收 A61、A61b；A11、A16、A60、A60b 跟着新文案改了选择器。
- 验证：`tests/test_player.py` 84 项全过、`tests/test_docs.py` 21 项全过；截图亲眼核过：左侧谁在说、右侧 ‹ 段信息 ›、无重叠。
- 下一步从哪接：钉一版等 owner 点「更新」；孩子试用第一集。

### 2026-09-26 · 播放器第七版（owner 提的界面整理）：信息合并、删整集分段条、速度归用户、按钮重排

- owner 觉得整体交互体验不好、界面又乱又复杂，提了六条：速度自己跳、按钮乱、两个重听分不清、单词卡展开跳走、声浪太小、三行信息说一件事；并指名要按界面设计的方法研究布局（调了 ui-design 的设计资料：先出设计要点、信息分层，再动手）。给了他两道选择题：信息行放哪（三个方案）、重听怎么合（两个方案），他选了「一行放卡片上方」和「合并成一个」。
- 做了什么（决策 D38 到 D41，SPEC-001 第七版、SPEC-006）：
  - 位置信息合并成卡片上方一行（说话人 + 本段标题 + 第几句 + 状态牌），整集分段条删掉，进度条只剩当前段一条；跳别的段用「全文」和段末的「听下一段」（R2、R15）。
  - 速度只归用户：0.6 / 0.8 / 1.0 三挡手动，「重听第二遍自动放慢」和设置开关都删了；A4 从人工检查改成自动（R4、R8）。
  - 「原速再听一遍」并进「重听本句」：看过文字后它亮起来提醒回听，不再自动回原速（R6，D7 部分修改）。
  - 按钮按意图分组：重听本句 · 上一句 · 下一句挨着在左，播放单独在右且最大（R22）。
  - 单词卡点「展开」不挪窝：原地变高、遮住词也不动，高过屏幕贴底里面滚动（SPEC-006 R9）。
  - 声浪做大做长（7 根小点 → 11 根大波形，宽约三倍），是卡片待机画面的主角（R22）。
  - 作废的验收编号（不复用）：22、23、23b、24、55、58b，随整集分段条删；新增 A60、A60b；A4、A6、A7p 按新行为改写。
- 验证：`tests/test_player.py` 81 项全过、`tests/test_docs.py` 21 项全过；截图亲眼核过：一行信息、无分段条、大波形、按钮分组、挡位 0.6/0.8/1.0、无重叠错位。
- 下一步从哪接：钉一版等 owner 点「更新」，整体看一眼这个新布局；孩子试用第一集。

### 2026-09-26 · 播放器第六版：owner 反馈的三处（拖的热区、时间读数、卡片提示语）

- owner 在体验版上试拖进度，截图框了两处提了三条：竖线真正能拖的范围太小，圆点稍微靠上一点就按不住；时间线上两个数字分居两端（1:00 和 1:57）看不出各是什么意思，拖着时也不知道进行到第几分钟；卡片里那句「先用耳朵听……」常驻着不美观，删掉，怎么重设计让我提方案。
- 做了什么：
  - 拖的热区（SPEC-001 R23）：两条进度条的热区向四周外扩一圈（竖线圆点本来就越出条外），圆点上方、条的下沿都能按住拖；圆点从 10px 放大到 12px。
  - 时间读数（R15）：右下角一行「当前 / 这段总长」（如 1:00 / 1:57，都是这段里的时间），拖着走、播着走都跟着动，拖着时变琥珀色；上面整集那条悬停或拖动时，提示写着指着第几段、整集进行到第几分钟（共几分钟）。
  - 卡片（R22）：那句常驻引导删了；中间只留声浪，暂停时从一样高的圆点改成高低不等的波形。给了 owner 三个方案（只留声浪弹一次提示、彻底留白弹一次、只留声浪不提示），他选了第三个：按钮上写着「重听本句」「看文字」，自解释，不做任何一次性提示。
- 验证：`tests/test_player.py` 84 项全过（新增 A57 热区、A58 时间读数、A58b 整集条提示、A59 卡片无引导）；热区扩展禁掉重跑，A57 当场报错（拖不动、时间停在原处），恢复后全过；`tests/test_docs.py` 21 项全过；截图亲眼看：卡片只剩波形声浪、读数右对齐「0:00 / 1:57」、拖动时气泡跟着竖线走。
- 钉了一版等 owner 点「更新」（和上次的拖进度一起过去）。
- 下一步从哪接：owner 点「更新」试这三处；孩子试用第一集，卡点数据回来写预习、练习的规格。

### 2026-09-26 · 移交到 ZCode；收尾命令 /warp 改造成 /wrap；加了 AGENTS.md

- 项目从 Claude Code 移交到 ZCode（owner 2026-09-26：「后面这个项目就由你负责了」，授权按需改造）。收尾命令照他要求改造并改名 `/wrap`（他觉得 warp 像是拼错了）。
- 做了什么：
  - 新命令在 `.zcode/commands/wrap.md`（ZCode 读仓库的 `.zcode/commands/`），内容照原 `/warp` 五步：判能不能收 → 把只活在对话里的东西写下来 → 扫文档 → 提交 → 五句话给 owner。改了一处：ZCode 的压缩是自动的（上下文满了自动摘要），不说「敲 /compact」。
  - 旧 `.claude/commands/warp.md` 删除；引用跟着改：`CLAUDE.md`、`docs/architecture.md`、`docs/workflow.md`、`docs/environment.md`；`tests/test_docs.py` 查路径的清单从 `.claude/` 换成 `.zcode/`。
  - 加了仓库根的 `AGENTS.md`：ZCode 自动读它、不读 `CLAUDE.md`，所以它只放指针、开机三步和红线摘录，第一读物仍是 `CLAUDE.md`（决策 D36）。`tests/test_docs.py` 把它管上（CURRENT_DOCS 和 TOP_FILES）。
  - 顺手清了两处 Claude Code 专属的话：environment.md 工具行改成 ZCode；「改界面前先加载 frontend-design 技能」在 ZCode 里没有这个技能，改成只写标准（owner 2026-09-21 的要求不变）。
- 全仓扫过一遍移交残留，结论：
  - 不改的：文档、规格、代码注释里的「claude」是 AI 助手的角色名，不是工具名，继续用（决策 D37）；`CLAUDE.md` 文件名不改（D36）；`docs/lessons.md` 里「Bash 吃反斜杠」那条是 Claude Code 的 Bash 工具踩的，ZCode 未必有同一个毛病，但「改含反斜杠的文字用 Edit 工具」照做无害，历史记录不动。
  - 没有别的了：`.claude/` 已删，工具名提及只剩「移交自」的说明和历史记录；测试、pipeline、stable_copy 都是纯 Python，不依赖哪个客户端。
- 实测：`tests/test_docs.py` 全过（AGENTS.md 加进对账后 21 项）；把 wrap.md 改名藏起来重跑，两份文档的路径检查当场报错，恢复后全过——新命令文件已进对账。
- 下一步从哪接：不变——owner 回来双击 `start-player.bat` 点「更新」（拖进度那一版还钉着），孩子试用第一集。

### 2026-09-24 · 体验版和开发版分开；进度条能拖

- owner 问改代码时能不能照常用，指了量化项目 SPEC-023 到 025，说「开工吧」；中途出门前又加了一件：进度条竖线拖不动。
- 现在的样子：
  - 两份代码（`specs/SPEC-008-stable-and-dev.md`）：体验版建在旁边的 `WorkSpace\ListeningMaster-stable`，owner 和孩子用；claude 只改这个目录。双击任何一份里的 `start-player.bat` 起的都是体验版，地址还是 `localhost:8765`。新版本经 `pipeline/stable_copy.py invite` 钉给他，页面右上角出现「更新」，他点一下就过去，页面自己回来、停在原来那句。
  - 进度条能拖（SPEC-001 R23）：两条都能拖，松手后原来在播就接着播，暂停着就停在那儿。
  - 顺手修了两个真毛病：本地服务在 Windows 上允许两个同时占 8765（双击两次就会这样）；运行中被改写的 bat 会执行出乱码命令。都记进了 `docs/lessons.md`。
- 实测（2026-09-24，真的体验版、真浏览器）：从开发版目录起 `start-player.bat`，起来的是体验版；再起一次说「已经开着了」、8765 上只有一个服务。页面上查一个词的展开 → 钉一版 → 「更新」马上出现 → 点下去 3.2 秒页面自己回来、停在第 26 句 → 服务报新版本、按钮消失、那条讲解还在、页面没有报错。这样走了两遍。
- 最近一次跑的验证：`tests/test_player.py` 80 项全过；`tests/test_stable_copy.py` 13 项全过；`tests/test_docs.py` 20 项全过；十处保护各故意改坏一次，都当场报错。`tests/test_audio.py` 没跑：句子边界和停法都没动。
- 体验版现在停在「自动测试更稳了」那一版；拖进度那一版已经钉好，等 owner 点「更新」。
- 下一步从哪接：owner 回来双击 `start-player.bat`（他出门前已经关了旧的黑窗口），点右上角的「更新」，试拖进度条（SPEC-008 A51（人工））。他说有问题：`stable_copy.py rollback`，再请他点「更新」。

### 2026-09-23 · 这个会话收尾，交给新会话

- 现在的样子：
  - 播放器第四版代码写完，等孩子试用：按哪个键决定怎么播、按话题分段、「全文」面板、点词马上出一行「词性 · 音标 · 意思」（备课时写好）、点「展开」才查详细的、单词放谷歌英音、词组由 Emily 现读。
  - 第一集 260821 已备好；5 万词的发音词典在仓库外并排的 `WordsAudio/`。
  - 需求文档已按模块拆完：`specs/SPEC-000-overview.md` 是总需求和模块表，SPEC-001 到 SPEC-007 各管一块，另有 `docs/architecture.md`、`docs/workflow.md`、`docs/environment.md`。owner 看过，说先这样。
  - CLAUDE.md 定了角色（英语教育专家）和要解决的问题（看得懂、听不懂）。
- 最近一次跑的验证：`tests/test_player.py` 64 项全通过（2026-09-23，拆规格那次提交前）；`tests/test_docs.py` 19 项全通过（2026-09-23，最后一次提交前）；`tests/test_audio.py` 最近一次是 2026-09-22（开头 82/89、结尾 89/89，之后句子边界没再动过）。
- 没有后台任务，没有改了一半的代码。临时目录里没有要留的东西。
- 新会话怎么开始：CLAUDE.md → `docs/debts.md`「现在就能动手」→ 本页；要做一件事，先在 SPEC-000「模块和规格」里找它归哪份规格，流程照 `docs/workflow.md`。owner 一开口给新活就先干新活。
- 下一步从哪接：
  - 孩子试用第一集之后，按卡点数据写预习、课后练习的规格。
  - 接第二集素材时，把备课串成一条命令，把只认 mp3、只认 BBC 讲稿、标题写死、测试只认 260821 这几处改掉（SPEC-002 R1、R8、R9）；再照操作手册抽查提示词。
- 更早的交接（2026-09-12 到 09-22，播放器第一版到第四版）整批搬到了 `docs/history/handoff-2026-09-12-to-22.md`。

### 2026-09-23 · 5 万词的发音词典取完

- 50005 个文件、587MB、没有失败；后 3 万个用了 1 小时 27 分，前 2 万 1 小时。本集教的 decaf、alertness、worksheet、espresso、grumpy 都在里面。欠账表那一行销了，告诉了 owner（答应过他）。
- 下一步从哪接：owner 看一眼新的规格结构 → 孩子试用第一集。

### 2026-09-23 · 需求文档重构：按模块拆成 SPEC-000 到 SPEC-007，加架构和开发流程两份文档

- owner 说播放器做到这个程度达到预期；要求把需求文档重构成仓库的唯一出处：拆规格、加总需求 SPEC-000、加 `docs/architecture.md`、加开发流程 `docs/workflow.md`（规格驱动，怎么验界面、怎么验声音都写清）；句子怎么切准这类经验要固定成需求和脚本（决策 D31）。同时拍板：生词的虚线留着（D32）。
- 做了什么：
  - 规格：SPEC-000 总需求（学习流程、模块表、各块都要守的规则、用到的说法）；SPEC-001 播放器（原来的规则编号不动，搬走的 R7、R13、R14、R19、R20 留了去向表）；SPEC-002 备课总流程和接新材料的操作手册；SPEC-003 识别对齐切句；SPEC-004 句子边界（五层做法、踩过的坑、第一集开头没对上的 7 句逐句写清原因）；SPEC-005 中文分段生词；SPEC-006 点词讲解；SPEC-007 朗读。模板 `specs/SPEC-template.md` 跟着改。
  - 新文档：`docs/architecture.md`（一张图、每个文件、每一集的文件、`lesson.json` 字段、本地服务接口、外部服务、密钥）；`docs/workflow.md`（五种活各怎么走、规格怎么写怎么改版、九种验证的工具和看什么、踩过的假绿、改了什么记哪）。
  - 新检查 `tests/test_docs.py`：文档里写到的文件都在、代码文件都写进架构文档、自动检查编号和规格对得上、`lesson.json` 字段都在；故意改坏五处，五处都报了。
  - `demand.md` 一句话改成「AI 听力学习软件，播放器是核心模块」，每条需求后写上管它的规格，「怎么判断有没有用」挪进 SPEC-000；CLAUDE.md 的入口表加了总需求、架构、流程三行，备课那一长行改成指向 SPEC-002。
  - 删了没人用的 `pipeline/tts_try.html`（早先试听页的模板）。代码注释里引用旧规则号的三处改了。
  - 量的数：备课内容从头生成 35 秒（那一行 20 秒），全流程约 1 分 45 秒。
  - 自动化验证：`tests/test_docs.py` 18 项、`tests/test_player.py` 64 项，全通过。
  - 同一天 owner 又加了三件，已做：新文档 `docs/environment.md`（工具和版本、端口、换电脑从零搭、装包前先干什么、这台电脑上的坑、裁音标字体的命令）；CLAUDE.md 加「你是谁」：英语教育专家，每个功能先问它帮学习者把看得懂的变成听得懂的了吗；SPEC-000、`demand.md`、CLAUDE.md 写明要解决的问题：看得懂、听不懂，听力远远落后于阅读（owner 自己就是这样），以听力材料为切入点提升英语水平；SPEC-000「以后」记了一条：提示词现在按初中生写，大人用时要加学习者档案。`tests/test_docs.py` 把新文档也管上，19 项全通过。
- 下一步从哪接：5 万词典取完告诉 owner → owner 看一眼新的规格结构 → 孩子试用第一集。

### 2026-09-22 · 单词卡改成一行「词性 · 音标 · 意思」，备课时写好；展开才查

- owner 看了截图：「这句里」那一两句都在复述句子，没意义。要一行：词性、音标、简单解释，只有详细的点了展开才查（决策 D30，D28 部分作废）。
  我先把他的话理解成「这一行也点了才查」，做完他更正：这一行备课时全部生成好。已按更正改完（`docs/lessons.md` 记了这次误解）。
- 做了什么：
  - `pipeline/explain.py`：那一行的规则 `RULES`，备课时整句写（`LINES`，`prepare` 8 句同时问，存进 lesson.json 每句的 `notes`），漏了点词时补查（`LINE`，/api/explain）；展开的 `MORE`（/api/more）。`teach.py` 调 `prepare`，加 `--renote` 只重写这一项。
  - `web/` 单词卡：一行里词性（斜体琥珀色；词组、名字、缩写、不定式做成小标签）、音标、意思；点展开先显示「正在查」，回来再填，查不到能点着重试。
  - 音标字体：网页原来的两个字体都没有 ə、ʊ、ˈ，从 Noto Serif 裁了一份只含字母和音标的（`web/fonts/noto-serif-ipa-400.woff2`，34KB，OFL）。
  - 生词另外挑（`teach.py` 的 `mark_hard`）：只给一串词让模型挑不稳，改成每个词带上它那句、逐个答，三次结果基本一致，4.6 秒。本集原来标的 35 个照旧沿用。owner 问了生词是什么，我解释了、建议保留，他还没说留不留。
  - `compare_models.py` 跟着改成比生词判断；`tts.py check` 的抽听页不再显示意思。
  - 量的数：全集 98 句、845 个词写那一行 22 秒，一个没漏；展开 0.6 到 1.1 秒。845 个全看了一遍，改了提示词：人名不译（Georgie 原来译成「乔治」）、decaf, decaf 不算词组、不定式 to 统一、多个词的节目名写成一条。自动化验证 64 项全通过。
- 下一步从哪接：5 万词典取完告诉 owner（后台还在取）→ owner 重启 `start-player.bat` 试点词和展开。

### 2026-09-22 · 对齐以后的模式：备课几分钟、点词现查、朗读用谷歌词典

- owner 拍的板（全文见 `demand.md` 约束、`docs/decisions.md` D27、D28、D29）：
  - 以后是家长上传材料，备课几分钟以内；备课只做句子和时间、边界、分段、每句中文。点词的讲解点了才现查，DeepSeek Flash、不开思考模式。
  - 不挑错、不逐条人审、界面不标「电脑生成」：质量靠提示词，claude 每换一批材料抽查、改提示词。原来 CLAUDE.md 里「owner 审过才给孩子用」那条红线删了（owner 说他没定过）。
  - 朗读：单个词用本地发音词典（谷歌英音，仓库外 `WordsAudio/`）；词典里没有的词和词组，点了才让百炼 Emily 现读。词典扩到 5 万。
  - 密钥先放本地服务；以后接服务器做网关。
- 做了什么：
  - 新增 `pipeline/explain.py`（提示词、缓存 `lessons/<课>/explain_cache.json`、Emily 现读、`sample` 抽查）；`pipeline/serve.py` 加 /api/explain、/api/speak。
  - `web/app.js` 单词卡点了才查：先弹卡片显示「正在查」，回来再填；连着点只认最后一个；查过的不再查。
  - 删掉：挑错（qwen3.8-max 跑了半小时，owner 叫停）、审核页、备课时给每个词写讲解、有道兜底。
  - `pipeline/llm.py` 默认关掉 deepseek 的思考模式（开着 1.5 秒、关掉 0.4 秒）。
  - 量的数：备课全流程 101 秒（机器耳朵 42、中文和分段 30、转音频 16、识别 12）；点一个词 0.5 到 2.4 秒；词典里查一个词 52 微秒。抽查讲解 26 个，3 处小毛病已改提示词。
  - 自动化验证 61 项全通过。
- 词典：2 万取完（20010 个、230MB、0 失败，用了 1 小时）；压缩前 5 万的已在后台开跑（`tts.py library --top 50000`，日志在会话临时目录，丢了不要紧）。
  压缩后先数 `WordsAudio/google_en-GB/` 里有几个文件：不到 5 万就重跑那条命令，它会接着取；取完**告诉 owner 一声**（答应过他），再把欠账表那一行销掉。
- 下一步从哪接：5 万词典取完 → owner 试用（点词现查、谷歌朗读；要先重启 `start-player.bat`）→ 下一批材料抽查提示词、把备课串成一条命令。

## 等 owner 亲手做的（一行一件）

- [x] 试用播放器（第四版一路试到第七版 + 界面整理两轮，逐版给了反馈，2026-09-26「这次可以了」）
- [x] 考虑把 `api-keys.txt` 移到仓库外 —— 2026-09-26 拍板：不挪，见 D43
- [x] 确认「连续播放时点了看文字，这句播完就停」这个交互（决策 D17）—— 2026-09-26 拍板保留
- [x] 定形态：客户端（D20）—— 2026-09-26 owner 拍板，给家长 .EXE、上传材料建本机资料库
- [ ] **本地验收免登录版**（D53/D54）：双击 `start-hosted.bat`，访客视角过四集＋登录视角过上传备课；反馈回来改 v8
- [ ] **验收过了定 DNS**：看部署服务器——是 182.92.206.53（`*.app` 泛解析指的机器）就不用加记录；别的 IP 才加 `listening` 精确 A 记录；旧 `listen-app` 记录删掉 → 跟 claude 说一声，按 `docs/deploy-listen-app.md` 部署
- [ ] 定方向：先做课程功能，还是先动工家长端 —— claude 建议先做课程
- [ ] **双击桌面上的「听力体验版」验收**（SPEC-008 A105，2026-12-09 交）：没有黑窗口、约一秒打开网页；右上角「更新」旁边有「退出」，点一下网站关、页面说下次双击图标；再双击能回来
- [ ] 陪孩子用第一集 —— owner 押后（2026-09-26「后面再说」），不进欠账表，只在这里留一行免得忘
