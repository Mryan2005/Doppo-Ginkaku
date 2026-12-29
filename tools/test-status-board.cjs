/* Exercise the same isolated reply fragment that Codex receives. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const {python, runBrowser, tempRoot} = require('./project-map/browser-check.cjs');

const root = tempRoot('sdf-kanban-');
const project = path.join(root, 'project');
const script = path.resolve(__dirname, '../plugins/software-development-framework/skills/software-development-framework/scripts/design_intake.py');
const env = {...process.env, CODEX_HOME: path.join(root, 'codex')};
function run(args, input) {
  return JSON.parse(python([script, '--project', project, ...args], {env, input, encoding: 'utf8'}));
}
function snapshot(...flags) {
  const report = run(['kanban', ...flags, '--inline-dir', path.join(root, 'views')]);
  const fragment = fs.readFileSync(report.inline.path, 'utf8');
  assert(!/<(?:html|body|head|iframe)\b/i.test(fragment));
  return fragment;
}

runBrowser({root}, async browser => {
  fs.mkdirSync(project);
  const empty = snapshot();
  const {task} = run(['new']);
  const unsafe = '</script><img src="https://invalid.test/" onerror="alert(1)">';
  const items = [
    {source: unsafe, text: '访客历史保留多久？', status: 'pending', focus: {target: '历史记录'}},
    {source: '接口契约', text: '同步查询历史', status: 'confirmed', depends_on: ['R001']},
    ...Array.from({length: 9}, (_, i) => ({source: '需求', text: '查词' + i, status: 'confirmed'})),
    {source: '未选中', text: '备选任务', status: 'pending', kind: 'suggestion'},
  ];
  run(['update', task, '0'], JSON.stringify(items));
  const source = snapshot(task);
  assert(!source.includes('备选任务') && !source.includes(unsafe));
  const page = await browser.newPage({viewport: {width: 1024, height: 850}});
  const errors = [];
  page.setDefaultTimeout(3500);
  page.on('pageerror', e => errors.push(e.message));
  page.on('dialog', d => { errors.push(d.type()); d.dismiss(); });
  await page.route(/^https?:/, r => { errors.push(r.request().url()); return r.abort(); });
  const shell = path.join(root, 'test.html');
  fs.writeFileSync(shell, '<!doctype html><iframe sandbox="allow-scripts" style="border:0;width:100%;height:820px"></iframe>');
  await page.goto(pathToFileURL(shell).href);
  const frame = page.frameLocator('iframe');
  const load = fragment => page.locator('iframe').evaluate((frame, markup) => {
    frame.srcdoc = markup;
  }, fragment);
  await load(empty);
  await frame.getByText('缺少记录').first().waitFor();
  assert.equal(await frame.locator('.lane').count(), 4);
  await load(source);
  await frame.getByText('同步查询历史').waitFor();
  const heads = await frame.locator('.lane h2').allTextContents();
  assert.deepEqual(heads, ['待办10', '有阻塞1', '待复查0', '待验收0']);
  assert.equal(await frame.locator('nav,header,footer,input,select,a,form,img').count(), 0);
  for (const width of [1024, 736, 320]) {
    await page.setViewportSize({width: width + 16, height: 850});
    const position = await frame.locator('.lane').evaluateAll(ls => ls.map(e => e.offsetTop));
    if (width >= 736) assert.equal(new Set(position).size, 1);
    assert(await frame.locator('body').evaluate(b => b.scrollWidth <= b.clientWidth));
  }
  await frame.getByRole('button', {name: /查看更多/}).click();
  assert.equal(await frame.locator('.item').count(), 11);
  await frame.locator('.item').filter({hasText: '同步查询历史'}).click();
  await frame.locator('.related').click();
  assert((await frame.locator('.details').innerText()).includes(unsafe));
  assert.equal(await frame.locator('img').count(), 0);
  await frame.getByText('上一项').click();
  assert.equal(await frame.locator('.details h2').textContent(), '同步查询历史');
  await page.keyboard.press('Escape');
  assert.equal(await frame.locator('.item:focus').count(), 1);
  assert.equal(await frame.locator('.item').count(), 11);
  await load(snapshot(task, '--lane', 'blocked'));
  await frame.locator('.lane:only-child').waitFor();
  await frame.locator('.item').click();
  assert((await frame.locator('.details').innerText()).includes('R001 · 待确认'));
  await frame.getByText('返回看板').click();
  assert.deepEqual(errors, []);
  assert.deepEqual(fs.readdirSync(project), []);
  console.log('Inline Kanban passed at 1024 / 736 / 320 px');
});
