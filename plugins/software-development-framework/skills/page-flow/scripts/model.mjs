// Node and the inline browser editor share the same schema and comparison order.
function pfFields(value, names, path) {
  if (!value || typeof value !== 'object' || Array.isArray(value))
    throw new Error(`${path} 应为对象`);
  for (const key of Object.keys(value))
    if (!names.includes(key)) throw new Error(`${path} 存在未知字段 ${key}`);
}

function pfArray(value, path) {
  if (!Array.isArray(value)) throw new Error(`${path} 应为数组`);
  return value;
}

function pfLine(value, path, id = false) {
  if (typeof value !== 'string' || !value.trim() || /[\x00-\x1f\x7f-\x9f\u2028\u2029]/u.test(value))
    throw new Error(`${path} 应为非空单行文字`);
  if (id && !/^[a-zA-Z][a-zA-Z0-9_]*$/.test(value))
    throw new Error(`${path} 须以英文字母开头，只允许英文字母、数字和下划线`);
  return value;
}

function pfAction(value, path) {
  const optional = ['when', 'to', 'carry', 'back', 'effect', 'ask', 'source'];
  pfFields(value, ['on', ...optional], path);
  const action = {on: pfLine(value.on, path + '.on')};
  for (const key of optional)
    if (Object.hasOwn(value, key)) action[key] = pfLine(value[key], path + '.' + key, key === 'to');
  if ([action.to, action.effect, action.ask].filter(Boolean).length !== 1)
    throw new Error(`${path} 须且只能填写 to、effect、ask 中的一项`);
  if (!action.to && (action.carry || action.back))
    throw new Error(`${path} 只有指定跳转目标 to 时才能填写 carry 或 back`);
  return action;
}

function pfPage(value, path) {
  pfFields(value, ['id', 'name', 'source', 'show', 'actions'], path);
  const page = {id: pfLine(value.id, path + '.id', true), name: pfLine(value.name, path + '.name')};
  if (Object.hasOwn(value, 'source')) page.source = pfLine(value.source, path + '.source');
  const {show = [], actions = []} = value;
  page.show = Array.from(pfArray(show, path + '.show'), (s, i) => pfLine(s, `${path}.show[${i}]`));
  page.actions = Array.from(pfArray(actions, path + '.actions'), (a, i) => pfAction(a, `${path}.actions[${i}]`));
  return page;
}

function pfSame(a, b) {
  return JSON.stringify(a) === JSON.stringify(b);
}

export function pfRead(input) {
  pfFields(input, ['pages', 'edits'], '输入');
  const {pages, edits = []} = input;
  const index = new Map();
  for (const [i, value] of pfArray(pages, 'pages').entries()) {
    const page = pfPage(value, `pages[${i}]`);
    if (index.has(page.id)) throw new Error(`页面 ID 重复 ${page.id}`);
    index.set(page.id, page);
  }
  if (!index.size) throw new Error('pages 至少需要一个页面');

  // Work on a private copy. A batch may add a target after a link to it.
  const touched = new Set();
  for (const [i, edit] of pfArray(edits, 'edits').entries()) {
    const path = `edits[${i}]`;
    pfFields(edit, ['before', 'after'], path);
    const before = edit.before === null ? null : pfPage(edit.before, path + '.before');
    const after = edit.after === null ? null : pfPage(edit.after, path + '.after');
    if (!before && !after) throw new Error(`${path} 的 before 和 after 不可同时为空`);
    if (before && after && before.id !== after.id) throw new Error(`${path} 的页面 ID 不一致`);
    const id = (before || after).id;
    if (touched.has(id)) throw new Error(`edits 重复修改页面 ${id}`);
    touched.add(id);
    if (!pfSame(index.get(id) ?? null, before)) {
      const reason = !before ? '该 ID 已存在' : index.has(id) ? '页面已被修改' : '页面已被删除';
      throw new Error(`页面 ${id} 的基线冲突，${reason}，请根据最新内容重新编辑`);
    }
    if (after) index.set(id, after);
    else index.delete(id);
  }
  if (!index.size) throw new Error('不能删除所有页面');
  for (const {id, actions} of index.values())
    for (const {on, to} of actions)
      if (to && !index.has(to)) throw new Error(`页面 ${id} 的动作「${on}」指向不存在的页面 ${to}`);
  return [...index.values()];
}

function pfEdited(source) {
  return source === '本轮编辑' || (source.startsWith('本轮编辑（原始出处为 ') && source.endsWith('）'));
}

function pfEditSource(source) {
  if (!source) return '本轮编辑';
  return pfEdited(source) ? source : `本轮编辑（原始出处为 ${source}）`;
}

export function pfApply(input) {
  const pages = pfRead(input);
  if (!input.edits?.length) return pages;
  const originals = new Map();
  for (const {before, after} of input.edits)
    if (after) originals.set(after.id, before && pfPage(before, 'before'));
  return pages.map(page => {
    const prior = originals.get(page.id);
    if (prior === undefined || pfSame(prior, page)) return page;

    // Actions have no ID. Count exact matches so moves keep their source and copies are marked.
    const remaining = new Map();
    for (const action of prior?.actions ?? []) {
      const key = JSON.stringify(action);
      remaining.set(key, (remaining.get(key) ?? 0) + 1);
    }
    for (const action of page.actions) {
      const key = JSON.stringify(action);
      if (remaining.get(key)) remaining.set(key, remaining.get(key) - 1);
      else action.source = pfEditSource(action.source);
    }
    const {id, name, show, actions} = page;
    return {id, name, source: pfEditSource(page.source ?? prior?.source), show, actions};
  });
}

export function pfIncoming(pages, id) {
  return pages.flatMap(page => (page.actions ?? []).filter(a => a.to && a.to === id).map(action => ({page, action})));
}

export function pfEdits(basePages, nowPages) {
  const byId = pages => new Map(pfRead({pages}).map(page => [page.id, page]));
  const base = byId(basePages), now = byId(nowPages);
  const edits = [];
  for (const id of new Set([...base.keys(), ...now.keys()])) {
    const before = base.get(id) ?? null, after = now.get(id) ?? null;
    if (!pfSame(before, after)) edits.push({before, after});
  }
  return edits;
}

// Show ASCII punctuation in full width inside Mermaid. Code spans retain the original.
function pfLabel(text) {
  return text.replace(/[!-~]/g, c => /\w/.test(c) ? c : String.fromCharCode(c.charCodeAt(0) + 0xfee0));
}

function pfCode(text) {
  let width = 1;
  for (const run of text.matchAll(/`+/g)) width = Math.max(width, run[0].length + 1);
  const fence = '`'.repeat(width);
  return fence + (/^[` ]|[` ]$/.test(text) ? ' ' + text + ' ' : text) + fence;
}

export function pfMarkdown(pages) {
  const list = pfRead({pages});
  const lines = ['# 页面跳转图', '', '```mermaid', 'flowchart LR'];
  const refs = new Map();
  for (const {id, name} of list) {
    refs.set(id, {title: `${pfCode(id)} · ${pfCode(name)}`, incoming: []});
    lines.push(`  P_${id}["${id} · ${pfLabel(name)}"]`);
  }
  for (const page of list) {
    for (const action of page.actions) {
      const {on, when, to} = action;
      if (!to) continue;
      refs.get(to).incoming.push({page, action});
      lines.push(`  P_${page.id} -->|"${pfLabel(on)}${when ? '（' + pfLabel(when) + '）' : ''}"| P_${to}`);
    }
  }
  lines.push('```');
  const trigger = a => pfCode(a.on) + (a.when ? '，条件为 ' + pfCode(a.when) : '');
  for (const {id, source, show, actions} of list) {
    const {title, incoming} = refs.get(id);
    lines.push('', `## ${title}`, '',
      source ? (pfEdited(source) ? '- 页面来源为 ' : '- 页面依据为 ') + pfCode(source) : '- 未记录页面依据。',
      show.length ? '- 显示内容包括 ' + show.map(pfCode).join('、') : '- 未记录显示内容。', '', '### 动作与结果', '');
    if (!actions.length) lines.push('未记录动作。');
    for (const a of actions) {
      const result = a.to ? '跳转到 ' + refs.get(a.to).title
        : a.effect ? '原地操作 ' + pfCode(a.effect) : '待确认 ' + pfCode(a.ask);
      lines.push(`- 操作 ${trigger(a)}，${result}` + (a.carry ? '，携带 ' + pfCode(a.carry) : '')
        + (a.source ? (pfEdited(a.source) ? '，来源为 ' : '，依据 ') + pfCode(a.source) : ''));
    }
    lines.push('', '### 按来源返回', '');
    if (!incoming.length) lines.push('未记录来自其他页面的跳转。');
    for (const {page, action} of incoming)
      lines.push(`- 来自 ${refs.get(page.id).title} 的操作 ${trigger(action)}，` +
        (action.back ? '返回位置为 ' + pfCode(action.back) : '未记录返回位置。'));
  }
  return lines.join('\n') + '\n';
}
