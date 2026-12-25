/* SPEC-001 R25～28、SPEC-009 R12，D68、D69。进度只认录音上真正播过的区间。
 * 每页只写自己的那份，重试覆盖同一份。不同页追加不会互相抹掉，换版不改原件。 */
function mergePlayed(ranges) {
  const merged = [];
  for (const [a, b] of [...ranges].sort((x, y) => x[0] - y[0])) {
    const prev = merged.at(-1);
    if (prev && prev[1] >= a) prev[1] = Math.max(prev[1], b);
    else merged.push([a, b]);
  }
  return merged;
}

function coversSentence(ranges, a, b) {
  const margin = Math.min(.05, (b - a) * .05);
  return ranges.some(([x, y]) => x <= a + margin && y >= b - margin);
}

function listeningProgress(bounds, played) {
  const ranges = mergePlayed(played);
  let started = false;
  let completedSentences = 0;
  let totalSentences = 0;
  const sections = bounds.map((rows, i) => {
    let count = 0, firstMissingStart = null;
    for (const [a, b] of rows) {
      if (ranges.some(([x, y]) => x < b && y > a)) started = true;
      if (coversSentence(ranges, a, b)) count++;
      else firstMissingStart ??= a;
    }
    totalSentences += rows.length;
    completedSentences += count;
    return { number: i + 1, total: rows.length, count, firstMissingStart, complete: count > 0 && count === rows.length };
  });
  const completedSections = sections.filter(s => s.complete).length;
  const complete = totalSentences > 0 && completedSentences === totalSentences;
  return { state: complete ? 'complete' : started ? 'started' : 'empty',
    sections, completedSections, completedSentences, totalSentences };
}

function historyPrefix(key, lesson) {
  return key + ':history:' + (lesson.privateScope || 'public') + ':' + lesson.recording + ':';
}

// 只认自己认识的格式。任何一条损坏都不能让其他页面或其他课无法打开。
function validSession(data) {
  const rangeOK = (a, b) => Number.isFinite(a) && a >= 0 && Number.isFinite(b) && a < b;
  if (data?.format !== 1 || !data.timelineVersion || !Array.isArray(data.played) ||
      !data.played.every(r => Array.isArray(r) && rangeOK(r[0], r[1])) ||
      !Array.isArray(data.events)) return false;
  return data.events.every(e => {
    if (!Number.isFinite(e?.at) || !Number.isInteger(e.id)) return false;
    if (e.type === 'play') return rangeOK(e.start, e.end) && rangeOK(e.sentenceStart, e.sentenceEnd)
      && Number.isFinite(e.rate);
    const source = data.sources?.[e.id];
    return ['showText', 'showZh', 'replay', 'lookup'].includes(e.type) &&
      source?.id === e.id && typeof source.text === 'string' && rangeOK(source.start, source.end) &&
      (e.type !== 'lookup' || (Array.isArray(e.tokens) && e.tokens.every(w => typeof w === 'string')
        && Number.isInteger(e.index) && typeof e.key === 'string'));
  });
}

function readHistory(prefix, ownKey) {
  const sessions = [];
  const invalid = [];
  let failed = false;
  try {
    for (const key of Object.keys(localStorage)) {
      if (!key.startsWith(prefix) || key === ownKey) continue;
      const raw = localStorage.getItem(key);
      if (raw === null) continue;
      try {
        const data = JSON.parse(raw);
        if (validSession(data)) { sessions.push(data); continue; }
      } catch { /* 原件保留供导出 */ }
      invalid.push(raw);
    }
  } catch { failed = true; }
  return { sessions, invalid, failed };
}

class ListeningHistory {
  constructor(lesson, key) {
    this.prefix = historyPrefix(key, lesson);
    this.storageKey = this.prefix + Array.from(crypto.getRandomValues(new Uint32Array(4))).join('-');
    this.data = { format: 1, timelineVersion: lesson.timelineVersion, lessonVersion: lesson.lessonVersion,
      played: [], sources: {}, events: [] };
    this.pending = false;
  }

  read() {
    const result = readHistory(this.prefix, this.storageKey);
    this.failed = result.failed;
    if (!this.failed || !this.sessions) {
      this.sessions = [...result.sessions, this.data];
      this.invalid = result.invalid;
    }
  }

  ranges() {
    return mergePlayed(this.sessions.flatMap(s => s.played));
  }

  save() {
    try {
      localStorage.setItem(this.storageKey, JSON.stringify(this.data));
      this.pending = false;
    } catch { this.pending = true; }
  }
}

// 每次跳转前截断，变速和提示变化时分开。只截取媒体确认播过的范围，不把挪动游标算作听过。
class PlaybackLog {
  constructor(media, locations, hints, changed) {
    this.media = media;
    this.locations = locations;
    this.history = locations.history;
    this.hints = hints;
    this.changed = changed;
    media.addEventListener('pause', () => { if (media.paused) this.end(); });
    media.addEventListener('timeupdate', () => {
      if (this.run && media.currentTime - this.run.cursor >= 1) this.capture();
    });
    window.addEventListener('pagehide', () => this.capture());
    document.addEventListener('visibilitychange', () => {
      if (document.hidden) this.capture();
    });
  }

  begin(seconds, mode, replay) {
    this.run = { cursor: seconds, mode, replay, ranges: [], clean: true };
  }

  capture() {
    const run = this.run;
    if (!run || this.media.seeking) return;
    const t = this.media.currentTime;
    const played = this.media.played;
    const rate = this.media.playbackRate;
    const hints = this.hints();
    const data = this.history.data;
    const intervals = [];
    for (let i = 0; i < played.length; i++) {
      const start = Math.max(run.cursor, played.start(i));
      const end = Math.min(t, played.end(i));
      if (end > start) intervals.push([start, end]);
    }
    if (!intervals.length) return;
    run.cursor = intervals.at(-1)[1];
    data.played = mergePlayed(data.played.concat(intervals));
    for (const [a, b] of intervals) {
      for (const row of this.locations.rows) {
        if (row.start >= b) break;
        if (row.end <= a) continue;
        const start = Math.max(row.start, a), end = Math.min(row.end, b);
        const previous = data.events.at(-1);
        if (previous && previous === run.last && previous.id === row.id && previous.end === start &&
            previous.rate === rate && previous.hints === hints) {
          previous.end = end;
        } else {
          run.last = { type: 'play', at: Date.now(), id: row.id, mode: run.mode,
            start, end, rate, hints, sentenceStart: row.start, sentenceEnd: row.end };
          data.events.push(run.last);
        }
        if (run.replay && row.id === run.replay.id) {
          run.ranges = mergePlayed([...run.ranges, [start, end]]);
          run.clean &&= rate === 1 && !hints;
          run.replay.completed = coversSentence(run.ranges, row.start, row.end);
          run.replay.unassisted = run.replay.completed && run.clean && run.replay.afterText;
        }
      }
    }
    this.history.save();
    this.changed();
  }

  end() {
    this.capture();
    this.run = null;
  }
}
