# 按业务场景找文档

先按 [AGENTS.md](../AGENTS.md) 开机，遵守 [CLAUDE.md](../CLAUDE.md) 的边界。owner 给了具体任务，直接找下表里最像的一行。没有新任务时看[待办优先级](debts.md)和[当前交接](handoff.md)。接着做语义切割复查时，直接打开[执行计划](slicing-and-learning-plan.md)。

**例子**　孩子说「上一句总少一个字」。先听连续原声，再听重听按钮放出的那一句。字幕也少字，查识别和对齐。字幕完整、按时间轴截取就缺字，查句子边界。按时间轴听着完整、网页里才少字，查播放器。三条路都从同一课、同一句开始。

动手前查[三版手册](copies-and-release.md)和[工作流程的验证表](workflow.md)，按变更范围选专项。表中代码链接给出第一处检查位置。

## 备课与声音

| 业务场景 | 先读 | 去哪里查、怎么验 |
|---|---|---|
| 接一集新节目，想知道材料怎么放、怎么备 | [备课操作手册](../specs/SPEC-002-prep-pipeline.md) | [`pipeline/slicing/run.py`](../pipeline/slicing/run.py) 生成时间轴，[`pipeline/teach.py`](../pipeline/teach.py) 生成课程。按手册逐项核报告和实际播放 |
| 判断切割准不准、能不能复用、换识别模型 | [执行计划](slicing-and-learning-plan.md) → [引擎](../specs/SPEC-012-slicing-engine.md) | 对照[文件和调用关系](architecture.md)，先做 [`tests/test_slicing.py`](../tests/test_slicing.py) 离线重放，再看实际录音 |
| 有讲稿，字幕缺词、分错句、认错嘉宾 | [识别与对齐](../specs/SPEC-003-asr-align.md) | 顺着 [`asr_probe.py`](../pipeline/slicing/asr_probe.py)、[`transcript.py`](../pipeline/slicing/transcript.py)、[`align.py`](../pipeline/slicing/align.py) 查。用原录音和讲稿对照 `align_report.md`，重放见 [`tests/test_slicing.py`](../tests/test_slicing.py) |
| 只有音频，词粘在一起、人物混了、预告进了正文 | [无讲稿备课](../specs/SPEC-013-no-transcript-prep.md) | 查 [`pipeline/slicing/no_transcript.py`](../pipeline/slicing/no_transcript.py) 和说话人编号归并结果。用 [`tests/test_slicing.py`](../tests/test_slicing.py) 检查对齐，再听原声 |
| 句首被截、带出下句、人工改过的边界丢了 | [切点与验声音](../specs/SPEC-004-sentence-bounds.md) → [播放器停法](../specs/SPEC-001-player.md) | 查 [`refine_bounds.py`](../pipeline/slicing/refine_bounds.py)、[`ear_bounds.py`](../pipeline/slicing/ear_bounds.py)、[`web/app.js`](../web/app.js)。比时间轴、课程和实播。[`tests/test_audio.py`](../tests/test_audio.py) 固定测首课且会收费 |
| 中文翻译、话题分段、小标题或生词不合适 | [教学内容](../specs/SPEC-005-lesson-content.md) | 查 [`pipeline/teach.py`](../pipeline/teach.py)。话题段可以包含多句话。抽查分段长度、问答是否连贯、中文是否剧透 |
| 备课失败、进度一直转、想补上传讲稿 | [网站材料生命周期](../specs/SPEC-009-hosted-trial.md) → [备课](../specs/SPEC-002-prep-pipeline.md) | 查 [`pipeline/serve.py`](../pipeline/serve.py)、[`web/library.js`](../web/library.js)。上传、排队、重启恢复分别看 [`tests/test_hosted_upload.py`](../tests/test_hosted_upload.py)、[`tests/test_hosted_prep.py`](../tests/test_hosted_prep.py)、[`tests/test_stable_copy.py`](../tests/test_stable_copy.py) |

## 学生如何使用

| 业务场景 | 先读 | 去哪里查、怎么验 |
|---|---|---|
| 初次了解项目，或要给家长讲清用法 | [用《Coffee》走一遍](project-feature-introduction.md) → [总需求](../specs/SPEC-000-overview.md) | 介绍页供阅读。对外发网址、邀请码或材料等 owner 发话 |
| 为什么这样教、下一步课程怎么设计 | [课程方案](listening-led-course.md) → [教学研究](research/2026-09-26-listening-led-course-design.md) | 回到 [owner 原始目标](../demand.md)。先出有依据的教学建议，不让学生设计课程 |
| 第一次进课看到什么、预热如何跳过 | [进入页](../specs/SPEC-011-intro-pages.md) → [预热](../specs/SPEC-010-warmup.md) | 内容查 [`teach.py`](../pipeline/teach.py)，交互查 [`web/app.js`](../web/app.js)。用 [`tests/test_player.py`](../tests/test_player.py) 的 `warmup_run` 看首开与复访 |
| 重听、变速、进度条、全文、键盘或布局 | [播放器](../specs/SPEC-001-player.md) | 查 [`web/index.html`](../web/index.html)、[`web/app.js`](../web/app.js)、[`web/style.css`](../web/style.css)。改界面先读 frontend-design，跑 [`tests/test_player.py`](../tests/test_player.py) 并看截图 |
| 点词解释错、词组没认出、展开不对 | [词卡](../specs/SPEC-006-word-card.md) | 查 [`pipeline/explain.py`](../pipeline/explain.py) 和课程中的 `notes`。分别验预写、补查、展开，详见[提示词验证](workflow.md) |
| 标的音标对，点朗读却读错，或要补音 | [读音和公共库边界](../specs/SPEC-007-pronunciation.md) | 对照词卡音标、实际播放文件和节目整句。查 [`pipeline/tts.py`](../pipeline/tts.py) 与 `speakKey`。公共核心只读，跨仓沟通按 [AGENTS.md](../AGENTS.md) 的收件箱指针 |
| 第一段就显示听完、导出缺动作、换设备看不到记录 | [播放器 R9](../specs/SPEC-001-player.md) → [资料库进度](../specs/SPEC-009-hosted-trial.md) → [第二阶段](slicing-and-learning-plan.md) | 查[播放区间](../web/listening-progress.js)、[原句和词位](../web/record-locations.js)、[播放器](../web/app.js)和[侧栏](../web/library.js)。按[实播复验](research/2026-12-26-learning-records-verification.md)播到段末、刷新和导出，跑[重切与记录检查](../tests/test_resegment.py) |
| 课后出什么题、KET／PET／FCE 怎么选 | [课程方案](listening-led-course.md) → [第三阶段](slicing-and-learning-plan.md) | 先比较材料、学习目标和个人卡点，带样题讨论。尚无正式练习规格 |
| 口语陪练、换模型、判断说完一轮的时机 | [口语实验说明](project-feature-introduction.md) → [架构](architecture.md) | 独立实验 [`pipeline/speak_lab.py`](../pipeline/speak_lab.py) 的 `build_prompt` 与 [`web/speak-lab.html`](../web/speak-lab.html)。启动入口 [`start-speak-lab.bat`](../start-speak-lab.bat)，真聊涉及费用，两个模型的历史差异见[旧交接](history/handoff-2026-09-22-to-12-22.md) 10 月 12 日 |

## 家庭试用、维护和交付

| 业务场景 | 先读 | 去哪里查、怎么验 |
|---|---|---|
| 匿名听课、注册、登录、自己的材料看不见 | [网站与账号](../specs/SPEC-009-hosted-trial.md) | 查 [`pipeline/accounts.py`](../pipeline/accounts.py)、[`pipeline/serve.py`](../pipeline/serve.py)、[`web/login.html`](../web/login.html)、[`web/library.js`](../web/library.js)。分别用访客、甲乙临时账号核对，网站路径看 [`tests/test_hosted_frontend.py`](../tests/test_hosted_frontend.py) |
| 本机搭环境、查端口、换电脑 | [开发环境](environment.md) → [体验版操作](copies-and-release.md) | 用 pywork。只看播放器用 8766，开发网站用 8791，体验版保留 8790。发音库迁移照环境文档 |
| 给 owner 试、图标打不开、更新或退版 | [三版手册](copies-and-release.md) → [换版规格](../specs/SPEC-008-stable-and-dev.md) | 先查 `pipeline/stable_copy.py status`。只改开发版，换版要核播放器和网站两份检查 |
| 正式版发布、备份、回滚、人工重置密码 | [三版手册](copies-and-release.md) → [上线手册](deploy-listen-app.md) | 先查授权和体验版实际版本。发版记录见手册第 7 节。其他应用另按 D60，不沿用本仓命令 |
| 想知道该跑哪些测试、怎么验证一个修复 | [开发流程与验证](workflow.md) → [历史故障](lessons.md) | 按改动选专项。改到多个模块取相关检查的并集，全套仍需批准 |
| 要解释过去的选择或交接结论 | [决策](decisions.md) → [交接与历史入口](handoff.md) | 先看决策日期、状态和后续修订。旧材料用于追溯，现行操作回对应手册 |
| 新需求、改规则、结束一轮工作 | [工作流程](workflow.md) → [总规格](../specs/SPEC-000-overview.md) → [汇报规矩](how-to-report.md) | 按模块维护规格。新功能用[规格模板](../specs/SPEC-template.md)。写完按 [AGENTS.md](../AGENTS.md) 收尾 |

## 需要原始依据时

- 教学和选材查[产品与教学综述](research/2026-09-12-products-teaching-tech-survey.md)、[课程调研](research/2026-09-26-listening-led-course-design.md)。历史研究提出的建议与当前课程安排分开读。
- 没讲稿的材料先看[去掉讲稿后有什么变化](research/2026-11-03-no-transcript-ablation.md)和[说话人实验](research/2026-11-04-speaker-diarization-services.md)。识别接口的旧版细节见[厂商文档快照](refs/qwen-asr-api.md)，调用方式以当前代码和有效接口为准。
- 交接原文按日期放在[历史目录](history/)，已完成项目和旧机操作不作为本轮待办或授权。

## 同一件事在哪份文档维护

- **用户目标和取舍**写进 [demand.md](../demand.md) 和 [decisions.md](decisions.md)。[总规格](../specs/SPEC-000-overview.md) 管跨模块规则，具体行为和验收住模块规格。实现与要求不一致时列明差距，不把缺陷写成需求。
- **执行方法**归[计划](slicing-and-learning-plan.md)或对应操作手册。**还有什么没做**查[待办表](debts.md)，**上次实际做到了哪里**查[交接页](handoff.md)。本页只维护任务入口。
- **代码和文件格式**查[架构](architecture.md)，实际版本和测试结果按当前工作区核对。研究报告、厂商文档存档和历史记录保留当时的背景，不直接当作现行指令。
