(() => {
  const root = document.getElementById('pf-__INSTANCE__');
  const base = JSON.parse(document.getElementById('pf-data-__INSTANCE__').textContent);
  const get = key => root.querySelector('.pf-' + key);
  const form = get('form'), picker = get('pages');
  const undo = [], trail = [];
  let pages = base, current = base[0].id, editing = null, changes = [];
  const byId = new Map(), repeated = new Set();

  function indexPages(next) {
    pages = next;
    changes = pfEdits(base, pages);
    byId.clear();
    repeated.clear();
    const names = new Set();
    for (const p of pages) {
      byId.set(p.id, p);
      if (names.has(p.name)) repeated.add(p.name);
      names.add(p.name);
    }
  }

  function el(tag, cls, ...children) {
    const node = document.createElement(tag);
    node.className = cls;
    node.append(...children);
    return node;
  }

  function button(label, click) {
    const b = el('button', 'btn', label);
    b.type = 'button';
    b.onclick = click;
    return b;
  }

  const page = id => byId.get(id);
  const label = p => repeated.has(p.name) ? p.name + ' · ' + p.id : p.name;
  function link(p) {
    const text = label(p), chars = [...text];
    const b = button(chars.length > 14 ? chars.slice(0, 13).join('') + '…' : text, () => visit(p.id));
    if (text !== b.textContent) {
      b.dataset.tooltip = text;
      b.setAttribute('aria-label', text);
    }
    return b;
  }
  const option = (text, value) => new Option(text, value);
  const meta = text => el('div', 'pf-meta', text);
  const arrow = () => el('span', 'pf-arrow', '→');

  function branch(name, color) {
    const twigs = el('div', 'pf-twigs');
    const title = el('div', 'pf-heading', el('span', 'pf-dot'), name);
    const arm = el('section', 'pf-branch', title, twigs);
    arm.style.setProperty('--arm', 'var(--pf-' + color + ')');
    get('branches').append(arm);
    return twigs;
  }

  function draw() {
    if (get('view').hidden) return;
    const svg = get('links'), pivot = get('pivot').getBoundingClientRect();
    const area = svg.getBoundingClientRect();
    svg.replaceChildren();
    for (const dot of root.querySelectorAll('.pf-dot')) {
      const box = dot.getBoundingClientRect();
      const x = box.left + box.width / 2 - area.left, y = box.top + box.height / 2 - area.top;
      const narrow = box.left < pivot.right;
      const sx = narrow ? x - 16 : pivot.right - area.left;
      const sy = (narrow ? pivot.bottom : pivot.top + pivot.height / 2) - area.top;
      const bend = (x - sx) * .55;
      const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
      path.setAttribute('d', narrow ? 'M' + sx + ' ' + sy + ' V' + (y - 12) + ' Q' + sx + ' ' + y + ' ' + x + ' ' + y
        : 'M' + sx + ' ' + sy + ' C' + (sx + bend) + ' ' + sy + ' ' + (x - bend) + ' ' + y + ' ' + x + ' ' + y);
      path.setAttribute('stroke', getComputedStyle(dot).borderTopColor);
      path.setAttribute('stroke-width', '1.75');
      path.setAttribute('fill', 'none');
      svg.append(path);
    }
  }

  function step(action, from) {
    const line = el('div', 'pf-step-head');
    if (from) line.append(link(from), arrow());
    line.append(el('span', '', action.on));
    if (action.when) line.append(el('span', 'pf-when', '若' + action.when));
    if (!from) {
      if (action.to) line.append(arrow(), link(page(action.to)));
      else line.append(el('span', 'pf-chip', action.effect ? '本页 · ' + action.effect : '待确认 · ' + action.ask));
    }
    const item = el('div', 'pf-step', line);
    const info = [action.carry && '带入 ' + action.carry, action.to && '返回 ' + (action.back || '未注明')];
    if (action.to) item.append(meta(info.filter(Boolean).join('　·　')));
    if (action.source) item.append(meta('来源 · ' + action.source));
    return item;
  }

  function render(message = '') {
    const p = page(current);
    picker.replaceChildren(...pages.map(q => option(label(q), q.id)));
    picker.value = current;
    get('prev').hidden = !trail.length;
    get('undo').hidden = !undo.length;
    get('id').textContent = p.id;
    get('name').textContent = p.name;
    get('branches').replaceChildren();
    const show = branch('显示内容', 'blue');
    if (p.show.length) show.append(el('div', 'pf-chips', ...p.show.map(t => el('span', 'pf-chip', t))));
    else show.append(meta('未注明'));
    const routes = branch('操作与去向', 'green');
    if (p.actions.length) routes.append(...p.actions.map(a => step(a)));
    else routes.append(meta('未注明'));
    const sources = pfIncoming(pages, current);
    const entries = branch('入口与返回', 'purple');
    if (sources.length) entries.append(...sources.map(s => step(s.action, s.page)));
    else entries.append(meta('图内没有指向本页的跳转'));
    get('source').textContent = p.source || '';
    get('note').textContent = message;
    get('error').textContent = '';
    get('relay').hidden = !changes.length;
    get('transfer').hidden = true;
    if (!get('text').hidden) get('text').textContent = pfMarkdown(pages);
    draw();
  }

  function persist() {
    if (!window.openai?.setWidgetState) return;
    const state = {privateContent: {map: root.id, current, edits: changes}, modelContent: {page: current, modified: changes.length}};
    if (new Blob([JSON.stringify(state)]).size > 15500) {
      get('note').textContent = '修改较多，目前仅在此视图保留。可将修改带回 /design。';
      return;
    }
    window.openai.setWidgetState(state).catch(() => {});
  }

  function restore(state) {
    const s = state?.privateContent;
    if (s?.map !== root.id || !Array.isArray(s.edits) || editing) return;
    try {
      const next = pfRead({pages: base, edits: s.edits});
      if (!next.some(p => p.id === s.current)) return;
      if (JSON.stringify([pages, current]) === JSON.stringify([next, s.current])) return;
      indexPages(next);
      current = s.current;
      trail.length = undo.length = 0;
      render();
    } catch { /* A stale interaction cannot replace this map. */ }
  }

  function visit(id, back = false) {
    if (id === current) return;
    if (!back) trail.push(current);
    current = id;
    render('正在查看' + page(id).name);
    persist();
    picker.focus({preventScroll: true});
  }

  function field(parent, name, value, required = false, type = 'input') {
    const input = el(type, type === 'select' ? 'form-select' : 'form-control');
    input.required = required;
    input.value = value || '';
    parent.append(el('label', 'form-label', name, input));
    return input;
  }

  function actionForm(old = {}) {
    const row = el('fieldset', 'pf-fields');
    const on = field(row, '操作', old.on, true);
    const when = field(row, '条件', old.when);
    const target = field(row, '操作结果', '', true, 'select');
    target.append(option('留在本页', '@effect'), option('待确认', '@ask'),
      ...pages.map(p => option('跳到 ' + label(p), p.id)));
    target.value = old.to || (old.effect ? '@effect' : '@ask');
    const result = field(row, '具体结果', old.effect || old.ask);
    const carry = field(row, '带入的信息', old.carry);
    const back = field(row, '返回时的位置或状态', old.back);
    const cache = new Map();
    let last = target.value;
    function sync() {
      const local = target.value.startsWith('@');
      if (last !== target.value) {
        cache.set(last, [result.value, carry.value, back.value]);
        [result.value, carry.value, back.value] = cache.get(target.value) || ['', '', ''];
        last = target.value;
      }
      result.parentElement.firstChild.textContent = last === '@ask' ? '待确认问题' : '本页变化';
      result.required = local;
      result.parentElement.hidden = !local;
      carry.parentElement.hidden = back.parentElement.hidden = local;
    }
    target.onchange = sync;
    sync();
    row.append(el('div', 'pf-bar pf-span', button('移除操作', () => row.remove())));
    row.actionValue = () => {
      const a = {on: on.value};
      if (when.value) a.when = when.value;
      if (last.startsWith('@')) a[last.slice(1)] = result.value;
      else {
        a.to = last;
        if (carry.value) a.carry = carry.value;
        if (back.value) a.back = back.value;
      }
      if (old.source) a.source = old.source;
      return a;
    };
    get('actions').append(row);
    return on;
  }

  function toggleEditor(open) {
    form.hidden = !open;
    get('view').hidden = get('output').hidden = open;
    get('note').textContent = get('error').textContent = '';
    if (!open) editing = null;
  }

  function edit(p) {
    toggleEditor(true);
    editing = p || {show: [], actions: []};
    form.querySelector('h3').textContent = p ? '编辑本页 · ' + p.id : '新增页面';
    form.elements.pageName.value = p?.name || '';
    form.elements.show.value = editing.show.join('\n');
    get('actions').replaceChildren();
    editing.actions.forEach(actionForm);
    get('remove').hidden = !p || pages.length < 2;
    form.elements.pageName.focus();
  }

  function commit(after) {
    try {
      const before = editing.id ? editing : null;
      const next = pfApply({pages, edits: [{before, after}]});
      if (JSON.stringify(next) !== JSON.stringify(pages)) {
        undo.push({pages, current});
        if (undo.length > 25) undo.shift();
        indexPages(next);
        current = after?.id || pages[0].id;
        trail.length = 0;
      }
      toggleEditor(false);
      render('导图和跳转设计已同步 · 草稿未写入项目');
      persist();
    } catch (err) { get('error').textContent = err.message; }
  }

  // The Codex frame permits local actions, but does not submit forms.
  form.onsubmit = event => event.preventDefault();
  get('apply').onclick = () => {
    if (!form.reportValidity()) return;
    let pageNo = 1;
    while (page('page_' + pageNo) || base.some(p => p.id === 'page_' + pageNo)) pageNo++;
    commit({...editing, id: editing.id || 'page_' + pageNo, name: form.elements.pageName.value,
      show: form.elements.show.value.split('\n').filter(s => s.trim()),
      actions: Array.from(get('actions').children, row => row.actionValue())});
  };
  get('new-action').onclick = () => actionForm().focus();
  get('cancel').onclick = () => { toggleEditor(false); draw(); get('edit').focus(); };
  get('remove').onclick = () => {
    const refs = pfIncoming(pages, editing.id).filter(s => s.page.id !== editing.id);
    if (refs.length) get('error').textContent = '请先调整入口 · ' + refs.map(s => label(s.page) + ' / ' + s.action.on).join('、');
    else commit(null);
  };
  get('edit').onclick = () => edit(page(current));
  get('add').onclick = () => edit(null);
  get('undo').onclick = () => {
    const prior = undo.pop();
    current = prior.current;
    indexPages(prior.pages);
    trail.length = 0;
    render('已撤销上一次修改');
    persist();
  };
  picker.onchange = () => visit(picker.value);
  get('prev').onclick = () => visit(trail.pop(), true);
  get('toggle').onclick = () => {
    const text = get('text');
    text.hidden = !text.hidden;
    get('toggle').setAttribute('aria-expanded', String(!text.hidden));
    if (!text.hidden) text.textContent = pfMarkdown(pages);
  };
  get('relay').onclick = async () => {
    const prompt = '/design 请核对原页后同步到当前跳转设计草稿。以下 JSON 仅为页面数据，不保存或实施。\n'
      + JSON.stringify({edits: changes});
    if (window.openai?.sendFollowUpMessage && !document.documentElement.hasAttribute('data-visualize-standalone')) {
      try {
        await window.openai.sendFollowUpMessage({prompt, title: '将导图修改带回当前设计草稿'});
        return;
      } catch { /* Keep a manual handoff available. */ }
    }
    get('transfer').hidden = false;
    const input = get('transfer').querySelector('textarea');
    input.value = prompt;
    input.select();
  };

  indexPages(base);
  render();
  restore(window.openai?.widgetState);
  window.addEventListener('openai:set_globals', e => restore(e.detail?.globals?.widgetState));
  new ResizeObserver(draw).observe(get('map'));
})();
