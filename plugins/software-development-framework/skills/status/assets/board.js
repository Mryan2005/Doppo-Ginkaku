(() => {
  'use strict';
  const root = document.getElementById('sdf-kanban-__INSTANCE__');
  const data = JSON.parse(document.getElementById('sdf-data-__INSTANCE__').textContent);
  const board = root.querySelector('.lanes');
  const panel = root.querySelector('.details');
  const lanes = {todo: '待办', blocked: '有阻塞', recheck: '待复查', review: '待验收'};
  const reasons = {
    unknown: ['待核实', '核对实现和测试。尚无检查记录，不能确定是否已开发。'],
    pending: ['待确认', '确认这项要求的范围和限制。'],
    dependency: ['前置未定', '先处理阻塞这项工作的前置要求。'],
    failed: ['自测失败', '核对失败用例，修复后在原环境复测。'],
    incomplete: ['检查不全', '补齐未执行、跳过或中断的检查。'],
    stale: ['依据过期', '核对变更，按当前版本重新检查相关路径。'],
    earlier: ['旧版记录', '核实本次修订对已有结果的影响。'],
    tested: ['自测通过', '按当前修订独立验收，核对需求和回归范围。'],
    partial: ['分节通过', '核对剩余范围和整体验收。'],
    open: ['未勾选', '根据清单原文核对实现和测试结果。'],
  };
  const states = {failed: '失败', self_test_passed: '通过', incomplete: '缺测', stale: '已过期',
    independent_history: '历史通过', planned: '已计划', not_run: '未执行', skipped: '已跳过', legacy: '旧记录'};
  const paths = {
    todo: 'M12 3a9 9 0 1 0 .01 0',
    blocked: 'M12 3a9 9 0 1 0 .01 0M8 12h8',
    recheck: 'M20 10a8 8 0 1 0-2 8M20 4v6h-6M12 8v4l3 2',
    review: 'M20 12v6a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h9M8 11l4 4 9-10',
    file: 'M5 3h9l5 5v13H5zM14 3v6h5M9 13h6m-6 4h4',
    link: 'm10 13 4-4m-6 2-3 3a4 4 0 0 0 6 6l3-3m2-4 3-3a4 4 0 0 0-6-6l-3 3',
    folder: 'M3 5h7l2 3h9v11H3z', next: 'm9 6 6 6-6 6',
  };
  function el(tag, cls, ...content) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    node.append(...content);
    return node;
  }
  function icon(name) {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('class', 'glyph');
    svg.setAttribute('aria-hidden', 'true');
    const path = document.createElementNS(svg.namespaceURI, 'path');
    path.setAttribute('d', paths[name]);
    if (name === 'todo') path.setAttribute('stroke-dasharray', '3 3.28');
    svg.append(path);
    return svg;
  }
  function button(cls, action, ...content) {
    const b = el('button', 'cursor-interaction ' + cls, ...content);
    b.type = 'button';
    b.onclick = action;
    return b;
  }
  const cards = data.groups.flatMap(group => {
    const byId = new Map(group.cards.map(c => [c.id, c]));
    for (const c of group.cards) Object.assign(c, {group, byId, unblocks: []});
    for (const c of group.cards) {
      for (const id of c.blocked || []) byId.get(id)?.unblocks.push(c.id);
    }
    return group.cards;
  });
  function label(c) {
    if (data.groups.length < 2) return c.id;
    return (c.group.checklist || c.group.task.slice(0, 8)) + ' / ' + c.id;
  }
  function metadata(c) {
    const facts = el('span', 'facts');
    function add(symbol, text, cls = '') { facts.append(el('span', 'fact ' + cls, icon(symbol), text)); }
    if (c.focus?.target || c.section) add('folder', c.focus?.target || c.section);
    if (c.blocked?.length) add('link', '等待 ' + c.blocked.join('、'), 'impact');
    else if (c.unblocks.length) add('link', '影响 ' + c.unblocks.length + ' 项', 'impact');
    if (c.checks?.length && facts.childElementCount < 2) {
      const passed = c.checks.filter(ch => ch.state === 'self_test_passed').length;
      add('review', passed + '/' + c.checks.length + ' 自测');
    }
    if (!facts.childElementCount) add('file', c.group.checklist || (c.kind === 'guard' ? '约束' : '需求'));
    facts.append(icon('next'));
    return facts;
  }
  function cardNode(c) {
    const meta = el('span', 'meta', el('span', 'id', label(c)), el('span', 'chip', reasons[c.reason][0]));
    const b = button('item', () => { origin = b; show(c); }, meta, el('span', 'title', c.text), metadata(c));
    return b;
  }
  function column(key) {
    const entries = cards.filter(c => c.lane === key);
    const count = data.state === 'unknown' ? '—' : String(entries.length);
    const head = el('h2', '', icon(key), lanes[key], el('span', 'chip', count));
    const lane = el('section', 'lane', head);
    lane.dataset.lane = key;
    board.append(lane);
    if (!entries.length) {
      lane.append(el('p', 'blank', data.state === 'unknown' ? '缺少记录' : '暂无事项'));
      return;
    }
    const stack = el('div', 'stack');
    let offset = 0;
    const more = button('more', draw);
    lane.append(stack, more);
    function draw() {
      const page = entries.slice(offset, offset + 8);
      const nodes = page.map(cardNode);
      stack.append(...nodes);
      if (offset) nodes[0].focus();
      offset += page.length;
      more.hidden = offset >= entries.length;
      more.textContent = '查看更多 · 余 ' + (entries.length - offset) + ' 项';
    }
    draw();
  }

  const trail = [];
  let selected = null;
  let origin = null;
  function evidence(row, name) {
    const facts = [name, 'r' + row.revision, states[row.state] || row.state];
    if (row.state === 'incomplete' && row.outcome) facts.push(states[row.outcome] || row.outcome);
    if (row.previous_state) facts.push('原结果 ' + (states[row.previous_state] || row.previous_state));
    const lines = [facts.join(' · '), row.reason];
    if (row.environment_sha256) lines.push('环境 ' + row.environment_sha256);
    if (row.reference) lines.push('依据 ' + row.reference);
    panel.append(el('p', '', lines.filter(Boolean).join(String.fromCharCode(10))));
  }
  function links(c, name, ids) {
    if (!ids?.length) return;
    const part = el('section', '', el('h3', '', name));
    for (const id of ids) {
      const target = c.byId.get(id);
      if (target) part.append(button('related', () => { trail.push(c); show(target); }, id, target.text, icon('next')));
      else {
        const ref = c.group.references[id];
        const label = {deferred: '已延期', history: '历史通过', advisory: '备选', excluded: '已排除'};
        const status = reasons[ref.reason]?.[0] || label[ref.reason];
        part.append(el('p', '', [id, status, ref.text].filter(Boolean).join(' · ')));
      }
    }
    panel.append(part);
  }
  function show(c, user = true) {
    selected = c;
    board.hidden = !!c;
    panel.hidden = !c;
    panel.replaceChildren();
    if (c) {
      panel.dataset.lane = c.lane;
      const bar = el('div', 'detail-bar', el('span', 'id', label(c)), el('span', 'chip', reasons[c.reason][0]));
      if (trail.length) bar.append(button('', () => show(trail.pop()), '上一项'));
      const close = button('', () => show(null), '返回看板');
      bar.append(close);
      panel.append(bar, el('h2', '', c.text), el('p', '', reasons[c.reason][1]));
      links(c, '等待这些前置项', c.blocked);
      links(c, '受此项阻塞', c.unblocks);
      links(c, '其他依赖', c.depends_on?.filter(id => !c.blocked.includes(id)));
      const source = [c.focus?.target || c.section, c.source].filter(Boolean).join(' · ');
      panel.append(el('section', '', el('h3', '', '来源'), el('p', '', source)));
      for (const check of c.checks || []) evidence(check, check.selector);
      if (c.prior) evidence(c.prior, c.prior.partial ? '分节验收' : '整单验收');
      if (c.group.task) panel.append(el('p', '', '任务 ' + c.group.task + ' · 修订 ' + c.group.revision));
      if (user) close.focus();
    } else {
      trail.length = 0;
      if (user) origin?.focus();
      origin = null;
    }
    if (!user || !window.openai?.setWidgetState) return;
    const privateContent = {board: root.id, selected: cards.indexOf(c)};
    const modelContent = c?.group.task && /^R\d+$/.test(c.id) ?
      {task: c.group.task, revision: c.group.revision, requirement: c.id} : null;
    window.openai.setWidgetState({privateContent, modelContent}).catch(() => {});
  }
  function restore(state) {
    const saved = state?.privateContent;
    if (saved?.board !== root.id || !Number.isInteger(saved.selected)) return;
    const c = cards[saved.selected] || null;
    if (c !== selected) { trail.length = 0; show(c, false); }
  }
  for (const key of data.lane ? [data.lane] : Object.keys(lanes)) column(key);
  root.addEventListener('keydown', e => { if (selected && e.key === 'Escape') show(null); });
  restore(window.openai?.widgetState);
  window.addEventListener('openai:set_globals', e => restore(e.detail?.globals?.widgetState));
})();
