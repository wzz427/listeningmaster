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
    this.saved = {};
    this.unsaved = false;
    this.read();
    this.project();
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

  read() {
    // 同课可能另有页签开着。每次追加前重读，避免旧页把新记录冲掉。
    if (this.unsaved) return;
    try {
      const saved = JSON.parse(localStorage.getItem(this.storageKey)) || {};
      const group = saved[this.lesson.recording];
      if (typeof saved !== 'object' || Array.isArray(saved) ||
          (group && Object.values(group).some(row => !row?.source || !Array.isArray(row.actions?.words)))) {
        this.unsaved = true;
        return;
      }
      this.saved = saved;
    } catch { this.unsaved = true; }
  }

  record(index, patch) {
    this.read();
    const source = this.snapshot(index);
    const group = this.saved[source.recording] ||= {};
    const key = source.timelineVersion + ':' + source.id;
    const old = group[key]?.actions || { replays: 0, sawText: false, sawZh: false, words: [] };
    group[key] = { source, actions: { ...old, ...patch(old) } };
    if (!this.unsaved) {
      try { localStorage.setItem(this.storageKey, JSON.stringify(this.saved)); }
      catch { this.unsaved = true; } // 空间不足时仍可播放、标记、导出本页的记录。
    }
    this.project();
  }

  project() {
    this.marked = new Set();
    this.records = {};
    this.origins = Object.values(this.saved[this.lesson.recording] || {}).map(({ source, actions }) => {
      const sentenceIds = this.locate(source);
      if (actions.replays) sentenceIds.forEach(id => this.marked.add(id));
      // 只有唯一落在一句上的动作才能汇入该句。跨句的原动作只在 origins 中保留一份。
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

  exportData() {
    this.read();
    this.project();
    const { recording, timelineVersion } = this.lesson;
    let legacy = null;
    try { legacy = JSON.parse(localStorage.getItem(this.key)); } catch { /* 旧原件不动 */ }
    return { recording, timelineVersion, records: this.records, origins: this.origins,
      unknown: legacy ? { legacy } : {} };
  }
}
