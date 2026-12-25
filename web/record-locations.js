/* SPEC-001 R9。来源永远指向学生当时听的录音和原句，重切时只重算显示位置。
 * 不能把今天的句号写回昨天的记录，否则拆句后再并句会把一次动作算成两次。 */
class RecordLocations {
  constructor(lesson, key) {
    this.lesson = lesson;
    this.key = key;
    this.storageKey = key + ':origins';
    this.rows = lesson.sentences;
    this.stream = [];
    this.offsets = [];
    this.rows.forEach((row, index) => {
      this.offsets.push(this.stream.length);
      for (const word of this.tokens(row.text)) this.stream.push({ word, index });
    });
    this.offsets.push(this.stream.length);
    this.history = new ListeningHistory(lesson, key);
    this.refresh();
  }

  tokens(text) {
    return text.toLowerCase().replaceAll('’', "'").match(/[a-z0-9]+(?:'[a-z0-9]+)*/g) || [];
  }

  context(start, end) {
    const words = (a, b) => this.stream.slice(a, b).map(t => t.word).join(' ');
    return { before: words(Math.max(0, start - 3), start), after: words(end, end + 3) };
  }

  snapshot(index) {
    const { id, text, start, end, speaker } = this.rows[index];
    const { recording, timelineVersion, engine } = this.lesson;
    return { recording, timelineVersion, engine, id, text, start, end, speaker,
      ...this.context(this.offsets[index], this.offsets[index + 1]) };
  }

  locate(source) {
    if (!source || !source.recording || source.recording !== this.lesson.recording ||
        !source.timelineVersion || typeof source.text !== 'string' ||
        !Number.isFinite(source.start) || !Number.isFinite(source.end) || source.start >= source.end) return [];
    if (source.timelineVersion === this.lesson.timelineVersion) {
      const s = this.rows.find(row => row.id === source.id);
      return s && s.start === source.start && s.end === source.end && s.text === source.text ? [s.id] : [];
    }
    // D69：邻句校订不能使唯一、同一时刻的同一句原话失去位置。
    const exact = this.rows.filter(row => row.start === source.start && row.end === source.end &&
      row.text === source.text && source.speaker && row.speaker === source.speaker);
    if (exact.length) return exact.length === 1 ? [exact[0].id] : [];
    // 以连续词序检查前后文，允许句号移动和重新断句。时间与文字均须吻合。
    const words = this.tokens(source.text);
    if (!words.length) return [];
    let found = [];
    for (let i = 0; i + words.length <= this.stream.length; i++) {
      const first = this.stream[i].index;
      const last = this.stream[i + words.length - 1].index;
      const a = this.rows[first], b = this.rows[last];
      if (a.start >= source.end) break;
      if (a.end <= source.start || b.start >= source.end) continue;
      const overlap = Math.min(b.end, source.end) - Math.max(a.start, source.start);
      if (overlap < (source.end - source.start) / 2) continue;
      if (!words.every((word, k) => word === this.stream[i + k].word)) continue;
      const { before, after } = this.context(i, i + words.length);
      if (before !== source.before || after !== source.after) continue;
      if (found.length) return [];  // 同一时间范围有两种解释，宁可不标。
      found = this.rows.slice(first, last + 1).map(s => s.id);
    }
    return found;
  }

  // 旧版两种文件都只读，不把仅有编号的动作强行配给新版。
  refresh() {
    this.history.read();
    this.unknown = {};
    this.old = [];
    this.readFailed = this.history.failed;
    const read = (key, name) => {
      let raw;
      try { raw = localStorage.getItem(key); }
      catch { this.readFailed = true; return null; }
      if (raw === null) return null;
      try {
        const parsed = JSON.parse(raw);
        if (parsed !== null) return parsed;
        this.unknown[name] = raw;
        this.damaged = true;
        return null;
      }
      catch { this.unknown[name] = raw; this.damaged = true; return null; }
    };
    this.damaged = !!this.history.invalid.length;
    if (this.damaged) this.unknown.sessions = this.history.invalid;
    const legacy = read(this.key, 'legacy');
    if (legacy !== null) this.unknown.legacy = legacy;
    const done = read(this.key + ':done', 'done');
    if (done !== null) this.unknown.done = done;
    const saved = read(this.storageKey, 'origins');
    if (saved !== null) {
      const group = saved?.[this.lesson.recording];
      const object = value => value && typeof value === 'object' && !Array.isArray(value);
      if (!object(saved) || Object.keys(saved).some(id => !/^[a-f0-9]{64}$/.test(id)) ||
          (group !== undefined && !object(group))) {
        this.unknown.origins = saved;
        this.damaged = true;
      } else {
        for (const row of Object.values(group || {})) {
          const a = row?.actions;
          if (row?.source?.recording === this.lesson.recording && Array.isArray(a?.words) &&
              Number.isInteger(a.replays) && a.replays >= 0) this.old.push(row);
          else {
            (this.unknown.invalidRows ||= []).push(row);
            this.damaged = true;
          }
        }
      }
    }
    this.project();
  }

  record(index, details) {
    const data = this.history.data;
    const { id } = this.rows[index];
    data.sources[id] ||= this.snapshot(index);
    const event = { at: Date.now(), id, ...details };
    data.events.push(event);
    this.history.save();
    this.project();
    return event;
  }

  // 只在原句的词序能唯一、逐词复原时提供新位置。单词跨句拆分时保留点击时的词卡。
  wordPosition(event, sentenceIds) {
    const words = this.rows.filter(s => sentenceIds.includes(s.id)).flatMap(s =>
      (s.words || []).map((w, index) => ({ id: s.id, index, text: w.text })));
    const tokens = event.tokens;
    if (!tokens?.length || tokens[event.index] !== event.word) return null;
    const matches = [];
    for (let i = 0; i + tokens.length <= words.length; i++) {
      if (tokens.every((word, k) => word === words[i + k].text)) matches.push(i);
    }
    if (matches.length !== 1) return null;
    const { id, index } = words[matches[0] + event.index];
    return { id, index };
  }

  project() {
    const groups = new Map();
    const groupFor = source => {
      const key = source.timelineVersion + ':' + source.id;
      if (!groups.has(key)) groups.set(key, { source, actions: {
        replays: 0, sawText: false, sawZh: false, words: [],
      } });
      return groups.get(key);
    };
    for (const row of this.old) groupFor(row.source).actions = { ...row.actions, words: [...row.actions.words] };
    for (const session of this.history.sessions) {
      for (const e of session.events) {
        if (e.type === 'play') continue;
        const a = groupFor(session.sources[e.id]).actions;
        if (e.type === 'replay') a.replays++;
        if (e.type === 'showText') a.sawText = true;
        if (e.type === 'showZh') a.sawZh = true;
        if (e.type === 'lookup' && !a.words.includes(e.key)) a.words.push(e.key);
      }
    }
    this.marked = new Set();
    this.records = {};
    this.origins = [...groups.values()].map(({ source, actions }) => {
      const sentenceIds = this.locate(source);
      if (actions.replays) sentenceIds.forEach(id => this.marked.add(id));
      // 跨句原动作只在 origins 中保留一份。
      if (sentenceIds.length === 1) {
        const id = sentenceIds[0];
        const old = this.records[id] || { replays: 0, words: [] };
        this.records[id] = { replays: old.replays + actions.replays,
          sawText: old.sawText || actions.sawText, sawZh: old.sawZh || actions.sawZh,
          words: [...new Set(old.words.concat(actions.words))] };
      }
      return { source, actions, sentenceIds, status: sentenceIds.length ? 'located' : 'unknown' };
    });
  }

  progress() {
    return listeningProgress(this.bounds || [], this.history.ranges());
  }

  exportData() {
    this.refresh();
    const { recording, timelineVersion, lessonVersion } = this.lesson;
    const events = this.history.sessions.flatMap(session => session.events.map(e => {
      const { id, tokens, sentenceStart, sentenceEnd, ...details } = e;
      const source = e.type === 'play' ? { id, start: sentenceStart, end: sentenceEnd,
        recording, timelineVersion: session.timelineVersion } : session.sources[id];
      if (e.type === 'lookup') details.currentPosition = this.wordPosition(e, this.locate(source));
      return { ...details, source, lessonVersion: session.lessonVersion };
    })).sort((a, b) => a.at - b.at);
    return { formatVersion: 2, recording, timelineVersion, lessonVersion,
      played: this.history.ranges(), progress: this.progress(), events,
      records: this.records, origins: this.origins, unknown: this.unknown, unsaved: this.history.pending };
  }
}
