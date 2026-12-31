#!/usr/bin/env node
/** Produce a read-only design or one self-contained Codex visual outside the project. */
import {spawnSync} from 'node:child_process';
import {createHash, randomUUID} from 'node:crypto';
import {existsSync, mkdirSync, readFileSync, realpathSync, writeFileSync} from 'node:fs';
import {dirname, isAbsolute, join, relative, resolve, sep} from 'node:path';
import {fileURLToPath} from 'node:url';
import {parseArgs} from 'node:util';
import {pfApply, pfMarkdown} from './model.mjs';

const read = name => readFileSync(new URL(name, import.meta.url), 'utf8');

function outline(file, sheets) {
  if (file && sheets !== undefined) throw Error('只指定一份导图来源。');
  if (!file && sheets === undefined) return null;
  const reader = fileURLToPath(new URL('read_xmind.py', import.meta.url));
  const result = spawnSync(process.platform === 'win32' ? 'python' : 'python3',
    ['-I', '-B', reader, '--markdown', '--', file || '-'],
    {input: sheets === undefined ? '' : JSON.stringify({sheets}), encoding: 'utf8', maxBuffer: 16 * 1024 * 1024});
  if (result.error) throw result.error;
  if (result.status !== 0) throw Error(result.stderr.trim() || '无法读取导图。');
  return result.stdout.trimEnd().replace(/^(#+) /gm, '#$1 ') + '\n\n';
}

const stamp = body => createHash('sha256').update(body).digest('hex');

function locate(doc, start, mid, end, editing) {
  // Count only section markers. Quoted UI strings can themselves contain comment text.
  const marks = [...doc.matchAll(/^<!-- (?:\/?page-flow|transitions) [^\r\n]*/gm)]
    .filter(([line]) => line.startsWith(start) || line === mid || line === end);
  const [open, divider, close] = marks;
  if (marks.length && (marks.length !== 3 || !open[0].startsWith(start) || divider[0] !== mid || close[0] !== end))
    throw Error('导图标记不完整或重复，请核对设计小节。');
  if (!open && editing && /^<!-- page-flow /m.test(doc))
    throw Error('当前设计稿中找不到要修改的导图小节，请核对编号。');
  return marks;
}

// Emit the whole candidate on stdout. Only /design publishes the reviewed Markdown.
function candidate({section, document, map}, pages, {sheets, pages: basePages, edits}) {
  if (!/^[\p{L}\p{N}_]+(?:[.-][\p{L}\p{N}_]+)*$/u.test(section))
    throw Error('请使用稳定的需求编号或小节名。');
  if (document && !/\.md$/i.test(document)) throw Error('请传入 Markdown 设计文稿。');
  const doc = document ? new TextDecoder('utf-8', {fatal: true, ignoreBOM: true}).decode(readFileSync(document)) : '';
  const nl = doc.includes('\r\n') ? '\r\n' : '\n';
  const start = '<!-- page-flow ' + section + ' ';
  const mid = '<!-- transitions ' + section + ' -->';
  const end = '<!-- /page-flow ' + section + ' -->';
  const heading = '## 页面设计 · ' + section + '\n\n';
  const [open, divider, close] = locate(doc, start, mid, end, edits?.length);
  let source = '', prefix = doc, suffix = nl;
  if (open) {
    const i = open.index, j = close.index;
    const first = doc.indexOf('\n', i) + 1;
    const prior = doc.slice(first, j).replaceAll('\r\n', '\n');
    if (open[0] !== start + stamp(prior) + ' -->')
      throw Error('导图小节已人工修改，请先核对差异。');
    // Even a flattened preview must not replace a newer design without a verified baseline.
    const previous = doc.slice(divider.index + mid.length, j).replaceAll('\r\n', '\n');
    if (previous !== '\n\n' + navigation(basePages))
      throw Error('跳转设计与旧稿不一致，请以最新 pages 和 edits 合稿。');
    source = doc.slice(first, divider.index).replaceAll('\r\n', '\n').slice(heading.length);
    prefix = doc.slice(0, i);
    suffix = doc.slice(j + end.length);
  } else if (doc) prefix += (doc.endsWith('\n') ? '' : nl) + nl;
  const body = heading + (outline(map, sheets) ?? source) + mid + '\n\n' + navigation(pages);
  const block = start + stamp(body) + ' -->\n' + body + end;
  return prefix + block.replaceAll('\n', nl) + suffix;
}

function navigation(pages) {
  return pfMarkdown(pages).replace(/^(#+) /gm, '##$1 ');
}

function inline(pages, dir) {
  const id = randomUUID().replaceAll('-', '').slice(0, 12);
  const data = JSON.stringify(pages).replaceAll('<', '\\u003c');
  const html = read('../assets/flow.html')
    .replace('/*STYLE*/', () => read('../assets/flow.css'))
    .replace('/*MODEL*/', () => read('model.mjs'))
    .replace('/*EDITOR*/', () => read('../assets/flow.js'))
    .replaceAll('__INSTANCE__', id)
    .replace('<!--PAGES-->', () => data);
  if (Buffer.byteLength(html) >= 1_000_000)
    throw Error('导图过大，请按用户流程分批，保留跨页目标和来源。');

  const target = resolve(dir);
  const rel = relative(realpathSync('.'), target);
  if (!isAbsolute(dir) || !(isAbsolute(rel) || rel === '..' || rel.startsWith('..' + sep)))
    throw Error('请指定本线程在项目外的可视化目录绝对路径。');
  let ancestor = target;
  while (!existsSync(ancestor)) ancestor = dirname(ancestor);
  if (realpathSync(ancestor) !== ancestor) throw Error('可视化目录不能经过符号链接。');
  mkdirSync(target, {recursive: true, mode: 0o700});
  if (realpathSync(target) !== target) throw Error('可视化目录不能经过符号链接。');
  const path = join(target, 'page-flow-' + id + '.html');
  writeFileSync(path, html, {flag: 'wx', mode: 0o600});
  return {inline: {path}, pages: pages.length};
}

try {
  const {values} = parseArgs({options: {
    'inline-dir': {type: 'string'}, 'no-save': {type: 'boolean'}, json: {type: 'boolean'},
    section: {type: 'string'}, document: {type: 'string'}, map: {type: 'string'}
  }});
  const dir = values['inline-dir'];
  if (dir !== undefined && (!dir || values['no-save'] || values.json))
    throw Error('--inline-dir cannot be combined with --no-save or --json.');
  if (values.document === '' || values.map === '') throw Error('设计稿和导图路径不能为空。');
  const {sheets, ...data} = JSON.parse(readFileSync(0, 'utf8').replace(/^\uFEFF/, ''));
  if ((values.document || values.map || sheets !== undefined) && !values.section)
    throw Error('导图原文和设计稿需指定 --section。');
  if (values.section !== undefined && (dir || values.json))
    throw Error('--section 只生成 Markdown。');
  const pages = pfApply(data);
  if (dir) console.log(JSON.stringify(inline(pages, dir)));
  else if (values.json) console.log(JSON.stringify({pages}));
  else if (values.section !== undefined) process.stdout.write(candidate(values, pages, {sheets, ...data}));
  else process.stdout.write(pfMarkdown(pages));
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
}
