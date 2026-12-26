// Run against an offline studio with at least two shots. Never start a renderer.
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { resolve, join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { parseArgs } from 'node:util';

const { values: args } = parseArgs({ options: {
  project: { type: 'string' }, studio: { type: 'string' }, 'browser-executable': { type: 'string' },
} });
if (!args.project || !args.studio) throw new Error('请传入 --project 技术工程目录和 --studio 工作台目录');
const project = resolve(args.project);
const ownRequire = createRequire(join(project, 'package.json'));
const { chromium } = ownRequire(join(project, 'node_modules', 'playwright'));
const browser = await chromium.launch({ headless: true, executablePath: args['browser-executable'] });
try {
  const page = await browser.newPage({ viewport: { width: 1366, height: 900 } });
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.goto(pathToFileURL(resolve(args.studio, 'index.html')).href);
  const shots = page.locator('#strip button');
  assert.ok(await shots.count() >= 2, '工作台至少需要两镜');
  await page.locator('#film').evaluate(video => {
    if (video.readyState >= 2) return;
    if (video.error) throw Error(video.error.message);
    return new Promise((done, fail) => {
      video.onloadeddata = () => done();
      video.addEventListener('error', () => fail(Error(video.error.message)), { once: true });
      setTimeout(() => fail(Error('预览加载超时')), 10000);
    });
  });
  const original = await page.evaluate(() => JSON.parse(JSON.stringify(draft)));
  // A round trip through a tool that sorts object keys must preserve the edit.
  const ordered = JSON.stringify(original, (_, item) => item && typeof item === 'object' && !Array.isArray(item)
    ? Object.fromEntries(Object.keys(item).sort().map(key => [key, item[key]])) : item);
  await page.setInputFiles('#file', { name: 'edits.json', mimeType: 'application/json', buffer: Buffer.from(ordered) });
  await page.locator('#message').filter({ hasText: '已读入' }).waitFor();
  assert.ok(await page.isDisabled('#revert'), '字段顺序引起误报');

  const first = shots.first(), next = shots.nth(1);
  const caption = await page.isEnabled('#caption');
  const length = Number(await page.inputValue('#length'));
  if (caption) await page.fill('#caption', '改字');
  else if (length > 1) await page.fill('#length', String(length - 1));
  else throw Error('请选择首镜超过一帧或支持字幕的工程');
  // Do not blur beforehand. The first click must both commit and switch shots.
  await next.click();
  assert.equal(await next.getAttribute('aria-pressed'), 'true');
  await page.click('#undo');
  assert.ok(await page.isDisabled('#revert'));
  const id = await first.getAttribute('data-id');
  await first.dragTo(next);
  assert.equal(await next.getAttribute('data-id'), id);
  await page.click('#undo');
  assert.equal(await first.getAttribute('data-id'), id);
  await page.click('#forth');
  const time = await page.textContent('#time');
  await page.click('#baseView');
  assert.equal(await page.textContent('#time'), time);
  assert.ok(await page.isDisabled('#length'));
  await page.click('#editView');
  for (const width of [1366, 390, 320]) {
    await page.setViewportSize({ width, height: 830 });
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), width);
  }
  assert.deepEqual(errors, []);
  console.log(JSON.stringify({ status: 'pass', browser: browser.version(), shots: original.shots.length, caption }));
} finally {
  await browser.close();
}
