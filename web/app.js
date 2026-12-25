/* 按句子播放的听力播放器。规格见 specs/SPEC-001-player.md（播放器）、SPEC-006（单词卡）、SPEC-007（朗读）；
 * 下面括号里的 R 编号没写规格号的都是 SPEC-001 的。
 *
 * 几条要记住的理由：
 * - 两种播法，按哪个键就是哪种（owner 2026-09-22 提出并拍板，决策 D23）：
 *   按播放键是连续播，一直往下播到段末；按上一句、下一句、重听本句、点进度条或全文里的某一句，
 *   只播那一句，播完停在句末；停在句末再按播放，从下一句接着连续播。
 *   孩子按「重听」「上一句」就是想抠这一句，不该一直往下跑。原来设置里的「每句播完停一下」因此删了。
 * - 正文按话题分成两分钟左右一段（D22）。进度条一条：只画当前这段，每一小段是一句话，颜色区分说话人
 *   （R15）。原来上面还有一条整集的分段条，2026-09-26 删了（owner：听当前段用不到后面每段多长，
 *   跳别的段用「全文」和段末的「听下一段」）；位置信息合并成卡片上方一行（说话人 + 段标题 + 第几句）。
 * - 一段播完就停，给「这段再听一遍」「听下一段」两个选择；片头播完不停，直接进正文（R21）。
 * - 需要停在句末时，提前几十毫秒把音量渐弱到零再停，不然会带进下一句开头的声音。
 *   有十几处两句贴得太紧，句子边界挪到哪都不够，只能靠这里收得准（见 docs/lessons.md）。
 * - 重听有 1 秒的反应延迟保护：人按键慢半拍，不保护就总跳错句（R3）。
 * - 速度只归用户：0.6 / 0.8 / 1.0 手动切，任何操作都不自动改（owner 2026-09-26：不要自己跳来跳去）；
 *   看过文字后亮起「重听本句」提醒回听（R6，决策 D7 的提醒；原速再听一遍按钮并进来了）。
 * - 进度条能拖（R23）：拖的时候声音先停；松手后原来在播就按原来的播法接着播，暂停着就停在那儿。
 * - 文字默认不显示，显示时给整句；看了文字就停在这句末尾，方便他读、点词、重听（R5、D17）。
 * - 中文藏在看过英文之后（R7b）。不问孩子懂没懂，只记他的动作（R9）。
 * - 换版本（SPEC-008）：开着的这一页知道自己旧了、页面上的「更新」，见文件末尾「换版本」一节。
 */

const LESSON = new URLSearchParams(location.search).get('lesson') || '260821';
const BASE = `../lessons/${LESSON}/`;
const OUTSIDE = '片头片尾';
const BACK_GRACE = 1.0;   // 本句才播了这么久以内按重听，视为想听上一句
const FADE = 0.04;        // 停之前渐弱这么久（秒）
const FADE_IN = 0.015;    // 每次开始播渐强这么久，免得跳转时「啪」一声

const $ = (id) => document.getElementById(id);
const audio = $('audio');

let lesson = null;
let body = [];            // 正文句子（不含片头片尾）
let idx = 0;              // 当前是 lesson.sentences 的第几句
let rate = 1;
let locations;
let playback;
let stopAt = null;        // 这次播放要在哪一秒停（null 表示不停）
let stopKind = null;      // 'sentence'：只播一句，停在句末
let fadedFor = null;      // 已经为哪个停点安排过渐弱
let atSentenceEnd = false;
let atSectionEnd = false; // 停在一段的末尾，卡片上换成「这段再听一遍 / 听下一段」
let ctx = null;
let gain = null;
const SPK_SLOTS = ['a', 'b', 'c', 'd', 'e'];
const speakerClass = {};  // 说话人 → 'a'..'e'
let parts = [];           // 按时间顺序：片头、正文第 1 段 … 第 N 段、片尾（内部用：分段、跳段、画这一段）
let partOf = [];          // 第 i 句属于 parts 的哪一项
let shownPart = -1;       // 进度条现在画的是哪一项

/* ---------- 启动 ---------- */

async function boot() {
  const r = await fetch(BASE + 'lesson.json');
  if (r.status === 409) {
    $('emptyTitle').textContent = '这节课暂时无法播放';
    $('emptyText').textContent = (await r.json()).error;
    $('emptyAct').hidden = true;
    $('emptyHint').hidden = false;
    document.body.classList.add('no-lesson');
    return;
  }
  if (!r.ok) {  // 这课不在了（对外模式下账号里没有它）：交给资料库那层换个去处
    if (typeof hostedLessonMissing === 'function') { hostedLessonMissing(); return; }
    throw new Error(`lesson.json ${r.status}`);
  }
  lesson = await r.json();
  loadNotes();
  body = lesson.sentences.filter((s) => s.speaker !== OUTSIDE);
  body.forEach((s) => {
    if (!(s.speaker in speakerClass)) {
      speakerClass[s.speaker] = SPK_SLOTS[Object.keys(speakerClass).length % SPK_SLOTS.length];
    }
  });
  buildParts();
  audio.addEventListener('loadedmetadata', () => {
    render();
    if (audio.currentTime === 0) audio.currentTime = cur().start;  // 显示第 1 句，播放也从第 1 句开始
  });
  audio.src = BASE + lesson.audio;
  audio.preservesPitch = true;
  $('title').textContent = lesson.title || '听力练习';
  document.title = lesson.title ? `${lesson.title} · 听力练习` : '听力练习';  // 标签页上认得出在听哪一集
  $('source').textContent = lesson.source || '';
  locations = new RecordLocations(lesson, recordKey());
  locations.bounds = parts.filter(p => p.kind === 'section').map(p =>
    lesson.sentences.slice(p.first, p.last + 1).filter(s => s.speaker !== OUTSIDE).map(s => [s.start, s.end]));
  playback = new PlaybackLog(audio, locations, visibleHints, recordChanged);
  recordChanged();
  buildLegend();
  buildFullText();
  idx = Math.max(0, lesson.sentences.indexOf(body[0]));
  backToPlace();
  setRate(1);
  render();
  // 预热（SPEC-010 R8）：第一次开这一课、有预热词，先进预热；这课没有预热（旧课、生成失败）直接进播放器（R7）。
  // 环节进入页（SPEC-011）：第一次开课先过「预热」那张卡；预热过了（或这课没有），第一次进播放器前过「精听」那张
  $('warmBtn').hidden = !warmWords().length;
  let warmed = null;
  try { warmed = localStorage.getItem(settingKey(WARM_DONE)); } catch { /* 存不了就当没来过 */ }
  if (warmWords().length && !warmed) showIntro('warm');
  else if (!introSeen()) showIntro('listen');
  requestAnimationFrame(tick);
}

const recordKey = () => `listening:${LESSON}`;
const settingKey = (name) => `listening:${LESSON}:${name}`;
const cur = () => lesson.sentences[idx];
const cls = (s) => (s.speaker === OUTSIDE ? 'o' : speakerClass[s.speaker] || 'o');
const part = (i = idx) => parts[partOf[i]];
const isSectionLast = (i = idx) => part(i).kind === 'section' && part(i).last === i;

function visibleHints() {
  return ['text', 'zh', 'wordbox', 'fullPanel'].filter(name => !$(name).hidden).join(',');
}

function recordChanged() {
  const failed = locations.history.pending || locations.readFailed;
  $('saveWarning').hidden = !failed && !locations.damaged;
  $('saveMessage').textContent = failed ? '记录还没存好，关闭前请先导出' : '部分旧记录无法读取，已保留原件';
  $('retrySave').hidden = !failed;
  updateLibraryProgress(recordKey() + ':');
}

function record(details) {
  const event = locations.record(idx, details);
  markStuck();
  recordChanged();
  return event;
}

window.addEventListener('storage', ({ key }) => {
  if (key && !key.startsWith('listening:')) return;
  if (locations && (!key || key.startsWith(recordKey() + ':') || key === recordKey())) {
    locations.refresh();
    markStuck();
    recordChanged();
    if (atSectionEnd) render();
  } else updateLibraryProgress(key);
});

/* ---------- 分段：片头、正文各段、片尾 ---------- */

function buildParts() {
  const n = lesson.sentences.length;
  const at = (id) => lesson.sentences.findIndex((s) => s.id === id);
  let sections = (lesson.sections || []).map((x) => ({ first: at(x.first), title: x.title }))
    .filter((x) => x.first >= 0);
  if (!sections.length) {  // 旧的课程文件没有分段：整集正文算一段
    sections = [{ first: lesson.sentences.indexOf(body[0]), title: lesson.title || '' }];
  }
  const bodyLast = lesson.sentences.indexOf(body[body.length - 1]);
  // 每段到下一段开头之前为止，夹在中间的片头片尾句也归它，保证每一句都有归属
  sections.forEach((x, k) => { x.last = k + 1 < sections.length ? sections[k + 1].first - 1 : bodyLast; });
  parts = [];
  if (sections[0].first > 0) parts.push({ kind: 'intro', first: 0, last: sections[0].first - 1, title: '片头' });
  sections.forEach((x, k) => parts.push({ kind: 'section', n: k + 1, first: x.first, last: x.last, title: x.title }));
  if (bodyLast < n - 1) parts.push({ kind: 'outro', first: bodyLast + 1, last: n - 1, title: '片尾' });
  parts.forEach((p) => {
    p.t0 = lesson.sentences[p.first].start;
    p.t1 = lesson.sentences[p.last].end;
  });
  partOf = lesson.sentences.map((_, i) => parts.findIndex((p) => i >= p.first && i <= p.last));
}

/* 下一段正文；已经是最后一段，就回到第 1 段 */
function nextSection() {
  const k = partOf[idx];
  return parts.find((p, j) => j > k && p.kind === 'section') || parts.find((p) => p.kind === 'section');
}

const isLastSection = () => part().kind === 'section' && nextSection().n <= part().n;

/* ---------- 声音：渐强、渐弱、准点停 ---------- */

function ensureGraph() {
  if (!ctx) {
    ctx = new (window.AudioContext || window.webkitAudioContext)();
    gain = ctx.createGain();
    ctx.createMediaElementSource(audio).connect(gain).connect(ctx.destination);
  }
  if (ctx.state === 'suspended') ctx.resume();
}

function rampGain(to, seconds) {
  if (!gain) return;
  const now = ctx.currentTime;
  gain.gain.cancelScheduledValues(now);
  gain.gain.setValueAtTime(gain.gain.value, now);
  gain.gain.linearRampToValueAtTime(to, now + Math.max(0.005, seconds));
}

function start(seconds, { stop = null, kind = null, replay = null } = {}) {
  playback.end();
  ensureGraph();
  atSentenceEnd = false;
  atSectionEnd = false;
  stopAt = stop;
  stopKind = kind;
  fadedFor = null;
  if (gain) gain.gain.setValueAtTime(0, ctx.currentTime);
  audio.currentTime = seconds;
  audio.playbackRate = rate;
  playback.begin(seconds, replay ? 'replay' : kind ? 'single' : 'flow', replay);
  audio.play();
  rampGain(1, FADE_IN);
}

function resume() {
  playback.end();
  playback.begin(audio.currentTime, 'flow');
  ensureGraph();
  if (stopKind === 'sentence') {  // 按播放就是连续播：只播一句的停点作废
    stopAt = null;
    stopKind = null;
    fadedFor = null;
  }
  if (gain) gain.gain.setValueAtTime(0, ctx.currentTime);
  audio.play();
  rampGain(1, FADE_IN);
}

/* 每一帧：该停就停，跟上当前是第几句，画进度 */
function tick() {
  const t = scrub && scrub.moved ? scrub.t : audio.currentTime;  // 正在拖：画拖到的位置

  if (!audio.paused) {
    // 只播一句时 stopAt 就是句末。连续播时也有两种情况停在这句末尾：
    // 他点开了文字（卡在这句了，接着播文字两秒就被冲掉，R17）；这句是一段的最后一句（R21）
    const target = stopAt !== null ? stopAt
      : (!$('text').hidden || isSectionLast()) ? cur().end : null;
    if (target !== null) {
      const remain = (target - t) / audio.playbackRate;
      if (fadedFor !== target && remain <= FADE + 0.025) {
        rampGain(0, remain);
        fadedFor = target;
      }
      if (remain <= 0.004) reachStop();
    }
  }

  if (!audio.paused) {
    const here = lesson.sentences.findIndex((s) => t >= s.start && t < s.end);
    if (here >= 0 && here !== idx) {
      idx = here;
      hideText();
      render();
    }
  }

  drawProgress(t);
  highlightSpeaking(t);
  requestAnimationFrame(tick);
}

function reachStop() {
  const kind = stopKind || 'flow';  // 'flow'：连续播时停下（看着文字，或到了段末）
  audio.pause();
  playback.end();
  stopAt = null;
  stopKind = null;
  fadedFor = null;
  atSentenceEnd = true;
  // 一段听完才换成「这段再听一遍 / 听下一段」；一句一句听到段末不换，免得挡住看文字
  atSectionEnd = kind === 'flow' && isSectionLast();
  render();
}

/* ---------- 跳句：两种播法 ---------- */

const clampIndex = (i) => Math.max(0, Math.min(lesson.sentences.length - 1, i));

/* 只播第 i 句，播完停在句末：上一句、下一句、点进度条上的一句、点全文里的一句 */
function playOne(i) {
  idx = clampIndex(i);
  hideText();
  start(cur().start, { stop: cur().end, kind: 'sentence' });
  render();
  flashSegment(idx);
}

/* 从第 i 句开始连续往下播：停在句末按播放、点整集那条上的一段、这段再听一遍、听下一段 */
function playFrom(i) {
  idx = clampIndex(i);
  hideText();
  start(cur().start);
  render();
  flashSegment(idx);
}

function replayCurrent() {
  const played = audio.currentTime - cur().start;
  if (!atSentenceEnd && !audio.paused && played >= 0 && played < BACK_GRACE && idx > 0) {
    idx -= 1;  // 刚换句就按，说明想听的是刚才那句
    hideText();
  }
  playback.end();
  const replay = record({ type: 'replay', rate, afterText: !!locations.records[cur().id]?.sawText,
    completed: false, unassisted: false });
  start(cur().start, { stop: cur().end, kind: 'sentence', replay });
  render();
  flashSegment(idx);
}

/* 播放键：在播就暂停；停着就连续往下播 */
function togglePlay() {
  if (!audio.paused) {
    audio.pause();
    playback.end();
  } else if (atSectionEnd) {
    playFrom(nextSection().first);  // 一段听完，按播放就是听下一段
  } else if (atSentenceEnd) {
    playFrom(idx + 1);   // 停在句末，按播放就从下一句接着连续播
  } else {
    resume();
  }
  render();
}

function setRate(value) {
  playback?.capture();
  rate = value;
  audio.playbackRate = rate;
  document.querySelectorAll('.speed-btn').forEach((b) => {
    b.classList.toggle('on', Number(b.dataset.rate) === rate);
  });
}

/* ---------- 画面 ---------- */

function render() {
  const s = cur();
  const p = part();
  if (partOf[idx] !== shownPart) buildTimeline();
  const playing = !audio.paused;
  const last = isLastSection();
  document.body.classList.toggle('playing', playing);
  $('speaker').textContent = s.speaker;
  $('avatar').textContent = s.speaker === OUTSIDE ? '♪' : s.speaker.slice(0, 1);
  $('avatar').className = `avatar ${cls(s)}`;
  // 位置一行（owner 2026-09-26 两轮）：左边谁在说；右边在哪一段（段号+标题+第几句），
  // 段名和段号、句数是一组，不跟在人名后面
  $('counter').textContent = p.kind === 'section' ? `第 ${p.n} 段 · ${p.title}` : `${p.title}，不算正文`;
  $('partTitle').textContent = p.kind === 'section' ? `第 ${idx - p.first + 1} 句 / 共 ${p.last - p.first + 1} 句` : '';
  $('partTitle').hidden = p.kind !== 'section';
  const k = partOf[idx];
  $('prevPartBtn').disabled = k <= 0;
  $('nextPartBtn').disabled = k >= parts.length - 1;
  const partName = (q) => (q.kind === 'section' ? `第 ${q.n} 段` : q.title);
  $('prevPartBtn').title = k > 0 ? `上一段：${partName(parts[k - 1])}` : '';
  $('nextPartBtn').title = k + 1 < parts.length ? `下一段：${partName(parts[k + 1])}` : '';
  // 矢量图标不认 .hidden 属性，要直接改 hidden 这个标记
  $('iconPlay').toggleAttribute('hidden', playing);
  $('iconPause').toggleAttribute('hidden', !playing);
  $('playLabel').textContent = playing ? '暂停'
    : atSectionEnd ? (last ? '从头听' : '下一段') : '播放';

  // 状态牌说清楚现在是哪种播法、播完会不会停
  const tag = $('stateTag');
  const [label, stop] = playing
    ? (stopKind === 'sentence' ? ['只播这一句', true]
      : !$('text').hidden ? ['这句播完会停', true]
      : isSectionLast() ? ['这段播完会停', true]
      : ['连续播放', false])
    : (atSectionEnd ? ['已到段末', true]
      : atSentenceEnd ? ['停在这句末尾', true]
      : ['暂停中', false]);
  tag.textContent = label;
  tag.classList.toggle('stop', stop);

  // 一段听完：卡片上换成两个选择；他点开了文字就先让他看文字
  const ending = atSectionEnd && $('text').hidden;
  $('sectionEnd').hidden = !ending;
  $('cardActions').hidden = ending;
  $('hint').hidden = ending || !$('text').hidden;
  if (ending) {
    const progress = locations.progress();
    const missing = progress.sections.find(s => !s.complete);
    const covered = progress.sections[p.n - 1]?.complete;
    $('sectionEnd').querySelector('.end-mark path').setAttribute('d',
      covered ? 'M5 12.5l4.5 4.5L19 7.5' : 'M9 6v12M15 6v12');
    $('endTitle').textContent = last && !missing ? '这集听完了'
      : covered ? `第 ${p.n} 段听完了` : `已到第 ${p.n} 段末尾`;
    const firstGap = missing && clock(missing.firstMissingStart - parts.find(x => x.n === missing.number).t0);
    $('endNext').textContent = missing && (!covered || last)
      ? `第 ${missing.number} 段还有 ${missing.total - missing.count} 句没听全，打开全文从 ${firstGap} 补听`
      : last ? '想再练哪一段，可以打开全文' : `下一段：${nextSection().title}`;
    $('nextSectionBtn').innerHTML = `${last ? '从第 1 段开始' : '听下一段'} <kbd>空格</kbd>`;
  }

  document.querySelectorAll('.seg').forEach((el) => {
    el.classList.toggle('current', Number(el.dataset.i) === idx);
  });
  document.querySelectorAll('#fullList li.line').forEach((li) => {
    li.classList.toggle('current', Number(li.dataset.i) === idx);
  });
}

function drawProgress(t) {
  const p = parts[shownPart];
  if (!p) return;
  const span = p.t1 - p.t0;
  const into = Math.max(0, Math.min(span, t - p.t0));
  $('playhead').style.left = `${(into / span) * 100}%`;
  $('timeNow').textContent = clock(into);
  document.querySelectorAll('.seg').forEach((el) => {
    el.classList.toggle('past', lesson.sentences[Number(el.dataset.i)].end <= t);
  });
}

function clock(seconds) {
  if (!isFinite(seconds)) return '0:00';
  const m = Math.floor(seconds / 60);
  const s = Math.floor(seconds % 60);
  return `${m}:${String(s).padStart(2, '0')}`;
}

function showText() {
  playback.capture();
  const s = cur();
  const el = $('text');
  el.innerHTML = '';
  s.words.forEach((w, i) => {
    if (i > 0) el.appendChild(document.createTextNode(' '));
    const tag = document.createElement('w');
    tag.textContent = w.text;
    const g = lesson.glossary[w.key];
    if (g && g.hard) tag.classList.add('hard');
    tag.onclick = (e) => openWord(i, e.currentTarget);
    el.appendChild(tag);
  });
  el.hidden = false;
  $('hint').hidden = true;
  // 看过文字说明卡在这句了：亮起「重听本句」提醒回听（R6，决策 D7 的提醒；
  // 速度归用户，不自动回原速——原来单独的「原速再听一遍」按钮并进来了，owner 2026-09-26）
  const replay = $('replayBtn');
  replay.classList.remove('nudge');
  void replay.offsetWidth;
  replay.classList.add('nudge');
  $('zhBtn').hidden = false;
  $('textBtn').innerHTML = '收起文字 <kbd>T</kbd>';
  record({ type: 'showText' });
  // 看了文字说明卡在这句了：连续播时这句播完就停（在 tick 里判断），让他读、点词、重听
  render();
}

function hideText() {
  playback.capture();
  $('text').hidden = true;
  $('zh').hidden = true;
  $('hint').hidden = false;
  $('replayBtn').classList.remove('nudge');
  $('zhBtn').hidden = true;
  $('zhBtn').textContent = '看中文';
  $('textBtn').innerHTML = '看文字 <kbd>T</kbd>';
  $('wordbox').hidden = true;
}

function highlightSpeaking(t) {
  if ($('text').hidden) return;
  const words = cur().words;
  const tags = $('text').querySelectorAll('w');
  tags.forEach((tag, i) => {
    const w = words[i];
    tag.classList.toggle('speaking', !audio.paused && !!w && t >= w.start && t < w.end);
  });
}

/* ---------- 进度：当前这段，每一小段是一句 ---------- */

function buildTimeline() {
  shownPart = partOf[idx];
  const p = parts[shownPart];
  const span = p.t1 - p.t0;
  const box = $('segments');
  box.innerHTML = '';
  for (let i = p.first; i <= p.last; i++) {
    const s = lesson.sentences[i];
    const seg = document.createElement('div');
    seg.className = `seg ${cls(s)}`;
    seg.dataset.i = i;
    seg.style.left = `${((s.start - p.t0) / span) * 100}%`;
    seg.style.width = `max(3px, calc(${((s.end - s.start) / span) * 100}% - 2px))`;
    box.appendChild(seg);
  }
  box.classList.remove('swap');
  void box.offsetWidth;
  box.classList.add('swap');
  $('timeTotal').textContent = clock(span);
  markStuck();
}

function markStuck() {
  const stuck = (i) => locations.marked.has(lesson.sentences[i].id);
  document.querySelectorAll('.seg').forEach((el) => el.classList.toggle('stuck', stuck(Number(el.dataset.i))));
  document.querySelectorAll('#fullList li.line').forEach((li) => li.classList.toggle('stuck', stuck(Number(li.dataset.i))));
}

function sentenceAt(clientX) {
  const p = parts[shownPart];
  const rect = $('timeline').getBoundingClientRect();
  const t = p.t0 + ((clientX - rect.left) / rect.width) * (p.t1 - p.t0);
  let best = p.first;
  let bestGap = Infinity;
  for (let i = p.first; i <= p.last; i++) {
    const s = lesson.sentences[i];
    const gap = t < s.start ? s.start - t : t > s.end ? t - s.end : 0;
    if (gap < bestGap) { best = i; bestGap = gap; }
  }
  return best;
}

function flashSegment(i) {
  const el = document.querySelector(`.seg[data-i="${i}"]`);
  if (!el) return;
  el.classList.remove('flash');
  void el.offsetWidth;
  el.classList.add('flash');
}

function buildLegend() {
  const legend = $('legend');
  legend.innerHTML = '';
  Object.entries(speakerClass).forEach(([name, c]) => {
    legend.insertAdjacentHTML('beforeend',
      `<span><i style="background:var(--spk-${c})"></i>${name}</span>`);
  });
  legend.insertAdjacentHTML('beforeend', '<span><i class="stuck-dot"></i>重听过的句子</span>');
}

/* 指到条上：提示指着的是第几句、从哪儿开始；正在拖时写拖到的时间（和右下角的时间一样） */
function showTip(clientX) {
  const dragging = scrub && scrub.moved;
  const i = dragging ? idx : sentenceAt(clientX);
  const s = lesson.sentences[i];
  const p = parts[shownPart];
  const tip = $('tip');
  const rect = $('timeline').getBoundingClientRect();
  const at = dragging ? scrub.t : s.start;
  tip.innerHTML = `<b>第 ${i - p.first + 1} 句</b>${s.speaker === OUTSIDE ? '' : s.speaker} · ${clock(at - p.t0)}`;
  tip.style.left = `${Math.min(rect.width - 70, Math.max(70, clientX - rect.left))}px`;
  tip.hidden = false;
  document.querySelectorAll('.seg.hover').forEach((el) => el.classList.remove('hover'));
  const seg = document.querySelector(`.seg[data-i="${i}"]`);
  if (seg) seg.classList.add('hover');
}

function hideTip() {
  $('tip').hidden = true;
  document.querySelectorAll('.seg.hover').forEach((el) => el.classList.remove('hover'));
}

$('timeline').addEventListener('pointermove', (e) => {
  if (!(scrub && scrub.moved)) showTip(e.clientX);  // 正在拖：由 moveScrub 算完位置再写
});
$('timeline').addEventListener('pointerleave', hideTip);
$('timeline').addEventListener('click', (e) => { if (!justDragged()) playOne(sentenceAt(e.clientX)); });

/* ---------- 拖进度（R23） ----------
 * 按下后挪过 4 像素才算拖，不然还是「点」（R15）。
 * 拖的时候声音先停：一边拖一边放原来位置的声音，屏幕上的句子和耳朵听到的对不上。
 * 松手：原来在播，就从落点按原来的播法接着播——连续播的接着连续播；只播一句的播到落点那句的句末停
 * （孩子拖回去多半是想把这句里没听清的几个词再听一遍）。原来暂停着，就停在落点不播（owner 2026-09-24）。
 */

const DRAG_FROM = 4;      // 按下后挪过这么多像素才算拖
let scrub = null;         // 正在拖：{ el, id, x0, moved, t, wasPlaying, oneSentence }
let draggedAt = -1e9;     // 上一次松手的时刻：紧跟着的那次 click 不算点

const justDragged = () => performance.now() - draggedAt < 400;

/* 横坐标 → 这一段里的时间 */
function timeOnTimeline(clientX) {
  const p = parts[shownPart];
  const rect = $('timeline').getBoundingClientRect();
  const f = Math.max(0, Math.min(1, (clientX - rect.left) / rect.width));
  return Math.min(p.t0 + f * (p.t1 - p.t0), p.t1 - 0.01);  // 拖到最右端也还在这一段里
}

/* 落在哪一句：正在说的那句；落在两句之间的空当，算接下来那句 */
function sentenceAtTime(t, from = 0, to = lesson.sentences.length - 1) {
  for (let i = from; i <= to; i++) if (t < lesson.sentences[i].end) return i;
  return to;
}

function beginScrub(e) {
  if (e.button !== 0 || !lesson || updating) return;
  scrub = { el: e.currentTarget, id: e.pointerId, x0: e.clientX, moved: false };
}

function moveScrub(e) {
  if (!scrub || e.pointerId !== scrub.id) return;
  if (!scrub.moved) {
    if (Math.abs(e.clientX - scrub.x0) < DRAG_FROM) return;
    scrub.moved = true;
    scrub.el.setPointerCapture(e.pointerId);
    scrub.wasPlaying = !audio.paused;
    scrub.oneSentence = stopKind === 'sentence';
    atSentenceEnd = false;  // 状态牌别再写「停在这句末尾」
    atSectionEnd = false;
    audio.pause();
    playback.end();
    $('wordbox').hidden = true;
    document.body.classList.add('scrubbing');
  }
  scrub.t = timeOnTimeline(e.clientX);
  const p = parts[shownPart];
  const i = sentenceAtTime(scrub.t, p.first, p.last);
  if (i !== idx) {
    idx = i;
    hideText();
    render();
  }
  showTip(e.clientX);
}

function endScrub(e) {
  if (!scrub || e.pointerId !== scrub.id) return;
  const s = scrub;
  scrub = null;
  if (!s.moved) return;  // 没拖动：是一次点，交给 click
  draggedAt = performance.now();
  document.body.classList.remove('scrubbing');
  if (s.wasPlaying) {
    start(s.t, s.oneSentence ? { stop: cur().end, kind: 'sentence' } : {});
  } else {
    atSentenceEnd = false;
    atSectionEnd = false;
    stopAt = null;
    stopKind = null;
    fadedFor = null;
    audio.currentTime = s.t;  // 暂停着：只挪位置，不播
  }
  render();
}

['pointerdown', 'pointermove', 'pointerup', 'pointercancel'].forEach((name) =>
  $('timeline').addEventListener(name, name === 'pointerdown' ? beginScrub : name === 'pointermove' ? moveScrub : endScrub));

/* ---------- 单词 ---------- */

/* 点词：看这个词在这句里的中文意思，听朗读。
 * 原来还有「这句里的原声」，2026-09-22 拿掉了（决策 D24）：识别给的词时间偏晚、每个词偏得不一样，
 * 在真的 Chrome 里录下放出来的声音交给机器耳朵听，切出来的大多是半个词加下一个词的开头。
 * 想听这个词在句子里怎么读，看着文字按「重听本句」：正在读的词会亮，还能放慢。 */
/* 点词的讲解分两步（决策 D30，owner 2026-09-22）：
 * 点词先出一行，像词典的词条：词性、英式音标、这句里的中文意思。备课时每个词都写好了（lesson.json 每句的 notes），
 * 点了马上出来；备课漏了的，点了再让本地服务补查。
 * 点「展开」才去查常见意思（标出这句用的是哪个）、常见搭配、例句（决策 D29）：点展开的更少，不该每个词都写。
 * 查过的服务那边存着，再点马上出来。
 * 词属于词组（cut down on）时，点其中哪个词都讲整个词组、读整个词组，词组里的词一起亮。 */
const notes = {};         // '句子id:词序号' → 那一行（展开过的带着 detail）
let asking = 0;           // 连着点了几个词，只认最后一个的结果
let shown = null;         // 单词卡上现在是哪一句的哪个词：{ s, i, note }

function loadNotes() {
  lesson.sentences.forEach((s) => (s.notes || []).forEach((note) => {
    note.words.forEach((k) => { notes[`${s.id}:${k}`] = note; });
  }));
}

async function api(path, body) {
  const r = await fetch(path, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(Object.assign({ lesson: LESSON, lessonVersion: lesson.lessonVersion }, body)),
  });
  if (!r.ok) throw Object.assign(new Error(`${path} ${r.status}`), { status: r.status });
  return r.json();
}

function openWord(i, tag) {
  askWord(cur(), i, tag);
}

/* 预热配句里的词也走同一套（owner 2026-11-03）：s 是摆成正文句子形状的配句（warm: true）。
 * 不记学习记录——预热是听前的热身，卡点以精听里的动作为准 */
function warmWord(i, tag) {
  askWord(warmSentence(warmIdx), i, tag);
}

function askWord(s, i, tag, lookup = null) {
  playback.capture();
  const w = s.words[i];
  const clean = w.text.replace(/^[^A-Za-z']+|[^A-Za-z']+$/g, '');
  const ticket = ++asking;
  showNote(s, i, { words: [i], text: clean, loading: true });
  $('wordbox').hidden = false;
  placeWordbox(tag);
  if (!s.warm) {
    if (!lookup) lookup = record({ type: 'lookup', index: i, key: w.key, word: w.text,
      tokens: s.words.map(word => word.text), attempts: 1, shown: false });
    else {
      lookup.attempts++;
      locations.history.save();
      recordChanged();
    }
  }
  const display = note => {
    showNote(s, i, note);
    if (!lookup) return;
    lookup.shown = true;
    lookup.card = { text: note.text, words: note.words, zh: note.zh };
    locations.history.save();
    recordChanged();
  };
  const store = s.warm ? warmNotes : notes;
  const known = store[`${s.id}:${i}`];
  if (known) { display(known); return; }
  api('/api/explain', { sentence: s.id, word: i }).then((note) => {
    note.words.forEach((k) => { store[`${s.id}:${k}`] = note; });
    if (ticket === asking && shown && shown.s === s && shown.i === i && !$('wordbox').hidden) display(note);
  }).catch((error) => {
    if (ticket !== asking || !shown || shown.s !== s || shown.i !== i) return;
    $('wordZh').textContent = error.status === 409 ? '课程已更新，点这里刷新' : '没查到，点这里再试一次';
    $('wordZh').className = 'word-zh retry';
    $('wordZh').onclick = error.status === 409 ? reloadHere : () => askWord(s, i, tag, lookup);
  });
}

/* 把那一行填进单词卡；loading 表示还在查。词亮哪几个按句子的地盘找：正文在 #text，预热配句在 #warmEn */
function showNote(s, i, note) {
  const members = note.words.length > 1 ? note.words : [i];
  const scope = s.warm ? '#warmEn' : '#text';
  const tags = document.querySelectorAll(`${scope} w`);
  document.querySelectorAll(`${scope} w.picked`).forEach((el) => el.classList.remove('picked'));
  members.forEach((k) => tags[k] && tags[k].classList.add('picked'));
  shown = { s, i, note };
  $('wordText').textContent = note.text;
  const pos = note.loading ? '' : note.pos || '';
  $('wordPos').textContent = pos;
  $('wordPos').className = /[一-鿿]/.test(pos) ? 'word-pos cn' : 'word-pos';  // 词组、名字、缩写
  $('wordPos').hidden = !pos;
  $('wordIpa').textContent = note.loading ? '' : note.ipa || '';
  $('wordIpa').hidden = note.loading || !note.ipa;
  $('wordZh').textContent = note.loading ? '正在查' : note.zh;
  $('wordZh').className = note.loading ? 'word-zh loading' : 'word-zh';
  $('wordZh').onclick = null;
  $('wordHard').hidden = !members.some((k) => (lesson.glossary[s.words[k].key] || {}).hard);
  $('wordMore').hidden = true;
  $('wordMoreBtn').hidden = !!note.loading || note.more === false;  // 人名这类不用展开
  $('wordMoreBtn').textContent = '展开';
  $('wordMoreBtn').setAttribute('aria-expanded', 'false');
  if (note.detail) fillMore(note.detail);
  // 单个词先用发音词典里的；词组和词典里没有的，点了再让本地服务现读
  const key = members.length > 1 ? note.text : s.words[i].key;
  $('wordTts').hidden = false;
  $('wordTts').onclick = () => speakKey(key.toLowerCase(), note.text);
  if (!$('wordbox').hidden) placeWordbox(tags[members[0]]);
}

/* 点了「展开」才去查；查过的（这个词组里点哪个词都算）直接显示 */
function loadMore(at) {
  $('moreBody').hidden = true;
  $('moreWait').hidden = false;
  $('moreWait').textContent = '正在查';
  $('moreWait').className = 'more-wait loading';
  $('moreWait').onclick = null;
  api('/api/more', { sentence: at.s.id, word: at.i }).then((detail) => {
    at.note.detail = detail;
    if (shown === at && !$('wordbox').hidden) fillMore(detail);
  }).catch((error) => {
    if (shown !== at) return;
    $('moreWait').textContent = error.status === 409 ? '课程已更新，点这里刷新' : '没查到，点这里再试一次';
    $('moreWait').className = 'more-wait retry';
    $('moreWait').onclick = error.status === 409 ? reloadHere : () => loadMore(at);
  });
}

function fillMore(more) {
  const esc = (t) => String(t || '').replace(/[&<>]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[c]));
  $('moreSenses').innerHTML = (more.senses || []).map((x, k) => (k + 1 === more.used
    ? `<li class="used">${esc(x)}<em>这句用的</em></li>` : `<li>${esc(x)}</li>`)).join('');
  $('moreColl').innerHTML = (more.collocations || [])
    .map((c) => `<li><b>${esc(c.en)}</b><span>${esc(c.zh)}</span></li>`).join('');
  const ex = more.example || {};
  $('moreEx').innerHTML = ex.en ? `<b>${esc(ex.en)}</b><span>${esc(ex.zh)}</span>` : '';
  $('moreWait').hidden = true;
  $('moreBody').hidden = false;
}

/* 优先弹在词的上方，别盖住下面的中文和按钮；空间紧就贴近一点，实在放不下再放下方。
 * 位置只在点开这个词的时候定一次；之后展开、收起、查回来都不挪（owner 2026-09-26：一跳体验很差）。
 * 放不下屏幕时不再挪位置，而是把卡片最高到多少定死，展开的内容在里面滚动（word-more） */
function placeWordbox(tag) {
  const box = $('wordbox');
  box.dataset.for = Array.prototype.indexOf.call(document.querySelectorAll('#text w'), tag);
  const r = tag.getBoundingClientRect();
  const width = box.offsetWidth;
  box.style.left = `${Math.min(window.innerWidth - width - 16, Math.max(16, r.left + r.width / 2 - width / 2))}px`;
  const h = box.offsetHeight;
  const room = r.top - h;
  if (room >= 12) box.style.top = `${room - Math.min(14, room - 4)}px`;
  else if (r.bottom + 14 + h <= window.innerHeight - 12) box.style.top = `${r.bottom + 14}px`;
  else box.style.top = `${Math.max(12, window.innerHeight - h - 12)}px`;
  const top = parseFloat(box.style.top);
  box.style.maxHeight = `${Math.max(180, window.innerHeight - top - 12)}px`;
}

/* 卡片高度变了（查回来了），也不用挪：owner 2026-09-26 定的，展开就原地变高、遮住词也不动。
 * 放不下屏幕时贴着底、里面滚动，位置仍不动（placeWordbox 里定好的 maxHeight 兜着） */

$('wordMoreBtn').onclick = () => {
  const open = $('wordMore').hidden;
  $('wordMore').hidden = !open;
  $('wordMoreBtn').textContent = open ? '收起' : '展开';
  $('wordMoreBtn').setAttribute('aria-expanded', String(open));
  if (open && shown && !shown.note.detail) loadMore(shown);
};

/* 朗读：单个词放备课时从发音词典拷来的谷歌英音；词组和词典里没有的，本地服务让百炼 Emily 现读、存下来（决策 D27）。
 * 不用浏览器自带的朗读：用哪个声音随浏览器和系统变，owner 的 Chrome 挑中的是谷歌的联网声音，
 * 中国大陆不翻墙读不出来（demand.md 的网络约束）。 */
const voice = new Audio();

async function speakKey(key, text) {
  if (!audio.paused) {  // 句子正在放就先停下，两个声音叠在一起听不清
    audio.pause();
    render();
  }
  let file = lesson.tts.files[key];
  if (!file) {
    $('wordTts').classList.add('busy');
    try {
      file = (await api('/api/speak', { key, text })).file;
      lesson.tts.files[key] = file;
    } catch (e) {
      return;
    } finally {
      $('wordTts').classList.remove('busy');
    }
  }
  voice.src = BASE + file;
  voice.play().catch(() => {});
}

/* ---------- 环节进入页（SPEC-011，节目卡） ----------
 * 预热、精听各一张：固定的配图（web/art/，老电台海报那一家）＋环节名＋课名＋一句固定的话。
 * 一课一次，按设备记：预热页跟着「第一次进预热」走，精听页跟着「第一次进播放器」走
 * （预热完了、跳过、这课没预热，都算第一次进播放器）；以后开课直进播放器，不拦天天来的人。
 * 预热页有「直接听课」：两张都算过，直接进播放器。播放器里的小入口再进预热不加门。 */
const INTRO_DONE = 'listen-intro-done';
let introKind = null;
const INTRO = {
  warm: { art: 'art/warmup.jpg', stage: '预热', line: '先让耳朵认识这一集的几个关键词，两三分钟', go: '开始预热' },
  listen: { art: 'art/listen.jpg', stage: '精听', line: '一段一段听，卡住了随时要提示', go: '开始听' },
};
/* 图和页面住一起（web/art/），跟课无关：不加 BASE（那是课程文件夹的路径） */

function introSeen() {
  try { return !!localStorage.getItem(settingKey(INTRO_DONE)); } catch { return true; }  /* 存不了就当看过，别拦 */
}

function showIntro(kind) {
  if (!audio.paused) { audio.pause(); render(); }   // 两个声音不叠着听
  introKind = kind;
  const c = INTRO[kind];
  const art = $('introArt');
  art.onload = () => art.closest('.intro-art').classList.remove('gone');
  art.onerror = () => art.closest('.intro-art').classList.add('gone');   // 图没到：隐掉图，卡照常（R4）
  art.src = c.art;
  $('introStage').textContent = c.stage;
  $('introTitle').textContent = lesson.title || '';
  $('introSource').textContent = lesson.source || '';
  $('introLine').textContent = c.line;
  $('introGo').textContent = c.go;
  $('introSkip').hidden = kind !== 'warm';
  document.body.classList.add('introing');
  $('stageIntro').hidden = false;
  $('introGo').focus();
}

function hideIntro() {
  introKind = null;
  document.body.classList.remove('introing');
  $('stageIntro').hidden = true;
}

$('introGo').onclick = () => {
  const kind = introKind;
  hideIntro();
  if (kind === 'warm') { enterWarmup(); return; }
  try { localStorage.setItem(settingKey(INTRO_DONE), '1'); } catch { /* 存不下：下次再过一次也无妨 */ }
  render();   // 进播放器
};

/* 预热页的「直接听课」：预热算过、两张进入页都算过，直接进播放器 */
$('introSkip').onclick = () => {
  try {
    localStorage.setItem(settingKey(WARM_DONE), '1');
    localStorage.setItem(settingKey(INTRO_DONE), '1');
  } catch { /* 存不下：下次再过一次也无妨 */ }
  hideIntro();
  render();
};

/* ---------- 预热（SPEC-010） ----------
 * 第一次开一课先进：一页一词。词先过耳朵——听完读音，卡片摊开：词去左半边，右半边出这句话，
 * 默认只有声音；听不懂点开先看英文（句中每个词都能点着查，和精听同一套），再点「看中文」
 * （先耳朵、再英文、中文兜底，和播放器 D10 同一条路）。没有原声、没有测验。
 * 一课只自动进一次（R8）：过完或跳过都记在 localStorage，以后开这课直接进播放器；
 * 顶栏的「预热」随时能再看。跳过也记：想看的人走小入口，不想看的人别再被打扰。 */
const WARM_DONE = 'warmup-done';
let warmIdx = 0;
const warmAudio = new Audio();
const warmWords = () => (lesson && lesson.warmup && lesson.warmup.words) || [];
const warmNotes = {};   // 'w<第几个词>:<词序号>' → 那一行：和正文的 notes 同一套，键分开

/* 词按空格拆、key 只留字母数字和撇号——和 pipeline/explain.py 的 warm_sentence 同一条规矩，
 * 两边的词序号才对得上 */
const wNorm = (t) => t.toLowerCase().replace(/\u2019/g, "'").replace(/[^a-z0-9']/g, '');
function warmSentence(wi) {
  const w = warmWords()[wi];
  const words = w.sentence.trim().split(/\s+/).map((t) => ({ text: t, key: wNorm(t) }));
  return { id: `w${wi}`, warm: true, words };   // 摆成正文句子的形状，点词那套直接能用
}

function enterWarmup() {
  if (!audio.paused) { audio.pause(); render(); }   // 两个声音不叠着听
  warmIdx = 0;
  document.body.classList.add('warming');
  $('warmup').hidden = false;
  $('warmSkip').hidden = false;
  $('warmBtn').hidden = true;
  renderWarmup();
}

function exitWarmup() {
  try { localStorage.setItem(settingKey(WARM_DONE), '1'); } catch { /* 存不下：下次再进一次也无妨 */ }
  warmAudio.pause();
  warmAudio.onended = null;
  document.body.classList.remove('warming', 'warm-listening');
  document.querySelectorAll('.warm-listen.playing').forEach((b) => b.classList.remove('playing'));
  $('wordbox').hidden = true;
  $('warmup').hidden = true;
  $('warmSkip').hidden = true;
  $('warmBtn').hidden = !warmWords().length;
  if (!introSeen()) { showIntro('listen'); return; }   // 第一次进播放器：先过一张节目卡（SPEC-011）
  render();
}

/* 一页一词：换词只换内容、卡片不挪（owner 讨厌跳动） */
function renderWarmup() {
  const ws = warmWords();
  const w = ws[warmIdx];
  const last = warmIdx >= ws.length - 1;
  $('warmDots').innerHTML = ws.map((_, i) =>
    `<i class="${i === warmIdx ? 'now' : i < warmIdx ? 'done' : ''}"></i>`).join('');
  $('warmCount').textContent = `${warmIdx + 1} / ${ws.length}`;
  $('warmTerm').textContent = w.term;
  $('warmIpa').textContent = w.ipa || '';
  $('warmIpa').hidden = !w.ipa;
  $('warmZh').textContent = w.zh;
  $('warmTermBtn').classList.add('accent');
  $('warmSentBtn').classList.remove('accent');
  $('warmCard').classList.remove('spread');   // 新的一词：卡片收回去，等听过读音再摊开
  $('warmOpen').hidden = true;
  $('warmReveal').hidden = false;
  $('warmCn').hidden = true;
  $('warmCnBtn').hidden = true;
  $('wordbox').hidden = true;
  $('warmPrev').disabled = warmIdx === 0;
  $('warmNext').textContent = last ? '开始听' : '下一个';
  $('warmNext').classList.toggle('accent', last);
  const word = $('warmWord');             // 内容淡入，位置不动
  word.classList.remove('swap');
  void word.offsetWidth;
  word.classList.add('swap');
}

function warmPlay(btn, file, glowTerm, onEnd) {
  warmAudio.onended = null;
  warmAudio.pause();
  warmAudio.src = BASE + file;
  btn.classList.add('playing');
  if (glowTerm) document.body.classList.add('warm-listening');   // 读音在放：词亮着（调到台了）
  warmAudio.onended = () => {
    btn.classList.remove('playing');
    document.body.classList.remove('warm-listening');
    if (onEnd) onEnd();
  };
  warmAudio.play().catch(() => {
    btn.classList.remove('playing');
    document.body.classList.remove('warm-listening');
  });
}

$('warmTermBtn').onclick = () => {
  const w = warmWords()[warmIdx];
  if (!w) return;
  warmPlay($('warmTermBtn'), w.termAudio, true, () => {
    // 听完读音，词滑去左边、右半边摊开，主操作交给「听这句话」
    if ($('warmup').hidden) return;      // 已经跳走就别再动画面
    $('warmCard').classList.add('spread');
    $('warmTermBtn').classList.remove('accent');
    $('warmSentBtn').classList.add('accent');
  });
};
$('warmSentBtn').onclick = () => {
  const w = warmWords()[warmIdx];
  if (w) warmPlay($('warmSentBtn'), w.sentenceAudio, false);
};
$('warmReveal').onclick = () => {
  const w = warmWords()[warmIdx];
  if (!w) return;
  // 先只给英文（owner 2026-11-03：先看英文，看完英文再看中文）；句中每个词都能点着查
  const toks = w.sentence.trim().split(/\s+/);
  const norm = toks.map(wNorm);
  const tt = w.term.trim().split(/\s+/).map(wNorm);
  let from = -1;   // 关键词整串找得到就整串亮；找不到退到单个词各自亮
  for (let k = 0; k + tt.length <= norm.length; k++) {
    if (tt.every((t, j) => norm[k + j] === t)) { from = k; break; }
  }
  const en = $('warmEn');
  en.innerHTML = '';
  toks.forEach((t, k) => {
    if (k) en.appendChild(document.createTextNode(' '));
    const tag = document.createElement('w');
    tag.textContent = t;
    if (from >= 0 ? k >= from && k < from + tt.length : tt.includes(norm[k])) tag.classList.add('kw');
    tag.onclick = (ev) => warmWord(k, ev.currentTarget);
    en.appendChild(tag);
  });
  $('warmOpen').hidden = false;
  $('warmReveal').hidden = true;
  $('warmCn').hidden = true;
  $('warmCnBtn').hidden = false;
};
$('warmCnBtn').onclick = () => {
  const w = warmWords()[warmIdx];
  if (!w) return;
  $('warmCn').textContent = w.sentenceZh;
  $('warmCn').hidden = false;
  $('warmCnBtn').hidden = true;
};
$('warmPrev').onclick = () => { if (warmIdx > 0) { warmIdx -= 1; renderWarmup(); } };
$('warmNext').onclick = () => {
  if (warmIdx >= warmWords().length - 1) { exitWarmup(); return; }
  warmIdx += 1;
  renderWarmup();
};
$('warmSkip').onclick = exitWarmup;
$('warmBtn').onclick = enterWarmup;      // 播放器里的小入口，随时再看（R8）

/* ---------- 全文：按段列出每一句，点一句只播这一句 ---------- */

function buildFullText() {
  const list = $('fullList');
  list.innerHTML = '';
  parts.forEach((p) => {
    const head = document.createElement('li');
    head.className = `group ${p.kind}`;
    head.innerHTML = '<span class="g-no"></span><span class="g-title"></span>';
    head.querySelector('.g-no').textContent = p.kind === 'section' ? `第 ${p.n} 段` : p.title;
    head.querySelector('.g-title').textContent = p.kind === 'section' ? p.title : '不算正文';
    list.appendChild(head);
    for (let i = p.first; i <= p.last; i++) {
      const s = lesson.sentences[i];
      const li = document.createElement('li');
      li.className = 'line';
      li.dataset.i = i;
      if (s.speaker === OUTSIDE) li.classList.add('outside');
      li.innerHTML = `<span class="t"></span><span class="s"><b class="${cls(s)}"></b></span>`;
      li.querySelector('.t').textContent = clock(s.start - p.t0);
      li.querySelector('b').textContent = s.speaker === OUTSIDE ? '' : s.speaker;
      li.querySelector('.s').appendChild(document.createTextNode(s.text));
      li.onclick = () => playOne(i);  // 只播这一句，方便听开头结尾
      list.appendChild(li);
    }
  });
  markStuck();
}

/* ---------- 按钮和键盘 ---------- */

$('playBtn').onclick = togglePlay;
$('replayBtn').onclick = replayCurrent;
$('prevBtn').onclick = () => playOne(idx - 1);
$('nextBtn').onclick = () => playOne(idx + 1);
/* 段导航（R24，owner 2026-09-26）：点了从那段开头连续播——播放类的动作（R1），和原来点整集条上的一段一样 */
$('prevPartBtn').onclick = () => {
  const k = partOf[idx];
  if (k > 0) playFrom(parts[k - 1].first);
};
$('nextPartBtn').onclick = () => {
  const k = partOf[idx];
  if (k + 1 < parts.length) playFrom(parts[k + 1].first);
};
$('nextSectionBtn').onclick = () => playFrom(nextSection().first);
$('againSectionBtn').onclick = () => playFrom(part().first);
$('textBtn').onclick = () => {
  if ($('text').hidden) showText(); else { hideText(); render(); }
};
$('zhBtn').onclick = () => {
  playback.capture();
  const el = $('zh');
  el.textContent = cur().zh || '（这句没有中文）';
  el.hidden = !el.hidden;
  $('zhBtn').textContent = el.hidden ? '看中文' : '收起中文';
  if (!el.hidden) record({ type: 'showZh' });
};
document.querySelectorAll('.speed-btn').forEach((b) => {
  b.onclick = () => setRate(Number(b.dataset.rate));
});

$('settingsBtn').onclick = (e) => {
  e.stopPropagation();
  const panel = $('settings');
  panel.hidden = !panel.hidden;
  $('settingsBtn').setAttribute('aria-expanded', String(!panel.hidden));
};
$('settings').onclick = (e) => e.stopPropagation();
$('retrySave').onclick = () => {
  if (locations.history.pending) locations.history.save();
  locations.refresh();
  markStuck();
  recordChanged();
};
$('rescueExport').onclick = $('exportBtn').onclick = () => {
  playback.capture();
  const blob = new Blob([JSON.stringify({ lesson: LESSON, ...locations.exportData() }, null, 2)], { type: 'application/json' });
  const link = document.createElement('a');
  link.href = URL.createObjectURL(blob);
  link.download = `listening-${LESSON}.json`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
};
function setDrawer(open) {
  playback?.capture();
  $('fullPanel').hidden = !open;
  $('fullBtn').classList.toggle('on', open);
  document.body.classList.toggle('drawer-open', open);  // 宽屏时播放器往左让开，别被挡住
  const here = document.querySelector('#fullList li.current');
  if (open && here) here.scrollIntoView({ block: 'center' });
}
$('fullBtn').onclick = () => setDrawer($('fullPanel').hidden);
$('fullClose').onclick = () => setDrawer(false);
function closeWord() {
  if ($('wordbox').hidden) return;
  playback?.capture();
  $('wordbox').hidden = true;
}
$('wordClose').onclick = closeWord;

document.addEventListener('click', (e) => {
  if (!$('settings').hidden && !e.target.closest('#settings')) {
    $('settings').hidden = true;
    $('settingsBtn').setAttribute('aria-expanded', 'false');
  }
  if (!$('wordbox').hidden && !e.target.closest('#wordbox') && e.target.tagName !== 'W') {
    closeWord();
  }
});

audio.addEventListener('play', render);
audio.addEventListener('pause', render);

document.addEventListener('keydown', (e) => {
  if (updating || ['INPUT', 'TEXTAREA'].includes(e.target.tagName) || e.ctrlKey || e.metaKey || e.altKey) return;
  if (document.body.classList.contains('introing')) {  // 节目卡上：空格就是那张卡的主按钮
    if (e.key === ' ') {
      e.preventDefault();
      $('introGo').click();
    }
    return;
  }
  if (document.body.classList.contains('warming')) {  // 预热里：空格听当前那个，← → 换词
    if (e.key === ' ') {
      e.preventDefault();
      const main = document.querySelector('.warm-listen.accent') || $('warmNext');
      main.click();
    } else if (e.key === 'ArrowRight') {
      $('warmNext').click();
    } else if (e.key === 'ArrowLeft' && !$('warmPrev').disabled) {
      $('warmPrev').click();
    }
    return;
  }
  const actions = {
    ' ': togglePlay,
    ArrowLeft: () => playOne(idx - 1),
    ArrowRight: () => playOne(idx + 1),
    r: replayCurrent,
    R: replayCurrent,
    t: () => $('textBtn').click(),
    T: () => $('textBtn').click(),
    Escape: () => { closeWord(); $('settings').hidden = true; setDrawer(false); },
  };
  if (actions[e.key]) {
    e.preventDefault();
    actions[e.key]();
  }
});

/* ---------- 换版本、退出（SPEC-008） ----------
 * - 服务换了版本，一直开着的这一页照样能用，只是新做的东西安静地不在，看的人会以为「这个功能没做」。
 *   所以页面记下打开时服务是哪一版，每分钟问一次、切回这个页签马上问一次，换了就在顶上挂一条提示。
 *   不自动刷新：可能正听着（R8，决策 D35）。问不到（服务正在重启）、说不清是哪一版，都不挂。
 * - 「更新」只在体验版里有（R5，决策 D55）：一直在右上角，平时灰着点不动；claude 钉了一版、还没换过去时亮起来。
 *   体验版只有 owner 一个人用，灰着的按钮告诉他「现在就是最新的」；开发版和线上没有这颗按钮。
 *   点了服务停几秒、换完起回来，页面自己刷新，回到刚才那一句。
 * - 「退出」也只在体验版里有（R13，决策 D62）：没有黑窗口以后，「关窗口」这条退路没有了。点了服务停下、不再起来，
 *   这一页留着告诉他下次怎么再开。
 * - 正在备课时「更新」和「退出」服务都拒绝（那一下会把备课拦腰打断）：它那句话照实转给他、挂在顶上，留到他关掉为止，
 *   页面照常用。问版本不冲掉这句话——「更新」被拒以后，页面紧接着就会问一次版本。
 * - 服务报的版本只拿来比，不显示（R9）。
 */

const ASK_EVERY = 60000;
const RESUME = `listening:${LESSON}:resume`;
let myVersion;            // 这一页打开时服务是哪一版：undefined 还没问到，null 说不清
let updating = false;     // 正在换版本或者退出：这一页不再响应播放的按键，也不再问版本
let failedClosed = '';    // 他关掉过的那句「没换成」，同一句不再挂
let refused = '';         // 服务刚拒绝的那句话（正在备课，换不了、退不了）：挂着的时候问版本不动顶上这一条
let quitSent = false;     // 「退出」已经发出去了，别发第二遍

async function askVersion() {
  try {
    const r = await fetch('/api/version', { cache: 'no-store' });
    return r.ok ? await r.json() : null;
  } catch {
    return null;
  }
}

/* 「更新」「退出」都是叫服务停下：发请求，带回状态码和服务说的那句话（换不了、退不了的原因都是人话）。
   联系不上服务时 status 是 0 */
async function postToStop(path) {
  try {
    const r = await fetch(path, { method: 'POST' });
    return { status: r.status, why: (await r.json().catch(() => ({}))).error || '' };
  } catch {
    return { status: 0, why: '' };
  }
}

/* 服务说「现在停不了」：那句话挂到顶上，留到他关掉 */
function showRefusal(why) {
  refused = why;
  $('updateFailedText').textContent = why;
  $('updateFailed').hidden = false;
}

async function checkVersion() {
  if (updating) return;
  const v = await askVersion();
  if (!v || updating) return;                           // 问不到不等于旧了
  const version = v.version || null;
  if (myVersion === undefined) myVersion = version;
  else if (myVersion && version && version !== myVersion) $('stale').hidden = false;  // 挂上就不撤
  const trial = v.copy === 'stable';
  const waiting = trial && Boolean(v.update && v.update.waiting);
  const btn = $('updateBtn');
  btn.hidden = !trial;
  $('quitBtn').hidden = !trial;
  btn.classList.toggle('idle', !waiting);
  btn.setAttribute('aria-disabled', String(!waiting));
  btn.title = waiting ? `有新版本：${v.update.what}\n点一下换过去，几秒钟后页面自己回来。`
    : '现在就是最新的版本。有新版本时这里会亮起来。';
  if (!refused) {                      // 服务刚拒绝的那句话还挂着：别拿「上一次没换成」冲掉它
    const failed = v.failed || '';
    $('updateFailedText').textContent = failed;
    $('updateFailed').hidden = !failed || failed === failedClosed;
  }
}

/* 刷新前记下在哪一句，刷新后回到这一句（只在这个页签里记，关了就没了） */
function reloadHere() {
  try { sessionStorage.setItem(RESUME, JSON.stringify(locations.snapshot(idx))); } catch { /* 从头开始 */ }
  location.reload();
}

function backToPlace() {
  let source;
  try {
    const saved = sessionStorage.getItem(RESUME);
    sessionStorage.removeItem(RESUME);
    source = JSON.parse(saved);
  } catch {
    return;
  }
  const [id] = locations.locate(source);
  const i = lesson.sentences.findIndex((s) => s.id === id);
  if (i >= 0) idx = i;
}

async function update() {
  if ($('updateBtn').classList.contains('idle')) return;   // 灰着：没有新版本，点了什么都不做
  $('updateBtn').disabled = true;
  const r = await postToStop('/api/update');
  if (r.status !== 202) {
    $('updateBtn').disabled = false;
    showRefusal(r.why || '现在换不了。把桌面上的「听力体验版」再双击一次；还不行就告诉 claude。');
    checkVersion();                    // 按钮亮不亮照旧跟着服务走；顶上这句话留着
    return;
  }
  updating = true;
  audio.pause();
  $('wordbox').hidden = true;
  $('updatingTitle').textContent = '正在更新';
  $('updating').classList.remove('off');
  $('updating').hidden = false;
  // 服务先停、再起回来。起回来的标志：中间断过一次，或者报的版本变了（停得太快、一次都没问到断的时候）
  const deadline = Date.now() + 180000;
  let sawDown = false;
  while (Date.now() < deadline) {
    await new Promise((ok) => setTimeout(ok, 1000));
    const v = await askVersion();
    if (!v) { sawDown = true; continue; }
    if (sawDown || v.version !== myVersion) { reloadHere(); return; }
  }
  $('updatingText').textContent = '等了三分钟它还没回来。把桌面上的「听力体验版」再双击一次；还不行就告诉 claude。';
}

async function quit() {
  if (quitSent) return;
  quitSent = true;
  const r = await postToStop('/api/quit');
  if (r.status !== 202) {
    quitSent = false;
    showRefusal(r.why || (r.status ? '现在退不了。告诉 claude。'
      : '联系不上体验版的服务。把桌面上的「听力体验版」再双击一次；还不行就告诉 claude。'));
    return;
  }
  updating = true;                 // 这一页到此为止：不再响应播放的按键，也不再问版本
  audio.pause();
  $('wordbox').hidden = true;
  $('stale').hidden = true;        // 服务都没了，「刷新」「没换成」这些条留着也没用
  refused = '';
  $('updateFailed').hidden = true;
  $('updatingTitle').textContent = '正在退出';
  $('updatingText').textContent = '几秒钟就好。';
  $('updating').hidden = false;
  requestAnimationFrame(() => requestAnimationFrame(() => $('updating').classList.add('off')));  // 等它画出来再断电，看得到声浪落下去
  // 服务停下＝问不到它了
  const deadline = Date.now() + 15000;
  let gone = false;
  while (Date.now() < deadline) {
    await new Promise((ok) => setTimeout(ok, 500));
    if (!(await askVersion())) { gone = true; break; }
  }
  if (gone) {
    $('updatingTitle').textContent = '体验版已经退出';
    $('updatingText').textContent = '下次再用，双击桌面上的「听力体验版」。\n这个页签可以关了。';
    return;
  }
  updating = false;                // 它没退：页面照常用，话照实说
  quitSent = false;
  $('updating').hidden = true;
  showRefusal('它没有退出。先这么用着，回头告诉 claude。');
}

function watchVersion() {
  $('updateBtn').addEventListener('click', update);
  $('quitBtn').addEventListener('click', quit);
  $('staleRefresh').addEventListener('click', reloadHere);
  $('updateFailedClose').addEventListener('click', () => {
    failedClosed = $('updateFailedText').textContent;
    refused = '';                  // 关掉的是服务刚拒绝的那句时，下次问版本才轮到「上一次没换成」那句话
    $('updateFailed').hidden = true;
  });
  checkVersion();
  setInterval(checkVersion, ASK_EVERY);
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible') checkVersion();
  });
}

/* 启动：本地模式直接进播放器。网站（服务报 hosted：线上、体验版都是）先让 library.js 接手——
 * 选哪一课、空库的待机画面、资料库侧边栏都是它的事；它回 false（跳去别的课、或一节课都没有）就不进播放器，
 * 但「更新」「退出」照样要在：体验版里一节课都没有时，也得能点「更新」换到有课的新版本 */
async function startPage() {
  const v = (await askVersion()) || {};   // 问不到当本地模式
  const hosted = Boolean(v.hosted) || v.copy === 'hosted';
  if (hosted && typeof hostedStart === 'function' && (await hostedStart()) === false) {
    watchVersion();
    return;
  }
  boot();
  watchVersion();
}
startPage();
