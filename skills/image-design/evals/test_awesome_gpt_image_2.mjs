import assert from 'node:assert/strict';
import { spawn, spawnSync } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import test from 'node:test';

const evalDir = dirname(fileURLToPath(import.meta.url));
const skillDir = dirname(evalDir);
const cli = join(skillDir, 'scripts', 'awesome-gpt-image-2.mjs');
const fixtureDir = join(evalDir, 'fixtures', 'awesome-gpt-image-2');

function run(args) {
  return spawnSync(process.execPath, [cli, ...args], {
    cwd: skillDir,
    encoding: 'utf8'
  });
}

function runAsync(args) {
  return new Promise((resolve) => {
    const child = spawn(process.execPath, [cli, ...args], {
      cwd: skillDir,
      stdio: ['ignore', 'pipe', 'pipe']
    });
    let stdout = '';
    let stderr = '';
    child.stdout.setEncoding('utf8');
    child.stderr.setEncoding('utf8');
    child.stdout.on('data', (chunk) => { stdout += chunk; });
    child.stderr.on('data', (chunk) => { stderr += chunk; });
    child.on('close', (status) => resolve({ status, stdout, stderr }));
  });
}

test('中文产品海报意图能找到模板和保留来源的案例', () => {
  const result = run([
    'search',
    '--query', '东方木质香水产品海报',
    '--data-dir', fixtureDir,
    '--format', 'json',
    '--limit', '2'
  ]);

  assert.equal(result.status, 0, result.stderr);
  const output = JSON.parse(result.stdout);
  assert.equal(output.templates[0].id, 'product-commerce-visual');
  assert.equal(output.templates[0].anchor, 'tpl-product');
  assert.equal(output.templates[0].localTemplateFile, 'templates.md');
  assert.equal(output.cases[0].id, 519);
  assert.equal(output.cases[0].source.url, 'https://example.com/case-519');
  assert.equal(output.rights.defaultUse, 'research-reference');
});

test('查看缺少原始链接的案例时明确标记授权未知', () => {
  const result = run([
    'show-case',
    '--id', '355',
    '--data-dir', fixtureDir,
    '--format', 'json'
  ]);

  assert.equal(result.status, 0, result.stderr);
  const output = JSON.parse(result.stdout);
  assert.equal(output.case.id, 355);
  assert.equal(output.case.source.status, 'missing');
  assert.equal(output.case.rights.commercialUse, 'unknown');
  assert.equal(output.case.prompt, '让准确标题成为海报主视觉。');
});

test('未同步素材库时给出恢复命令且不创建伪缓存', () => {
  const parent = mkdtempSync(join(tmpdir(), 'aigc-style-library-test-'));
  const missingCache = join(parent, 'missing-cache');
  try {
    const result = run([
      'search',
      '--query', '技术信息图',
      '--cache-dir', missingCache,
      '--format', 'json'
    ]);

    assert.equal(result.status, 2);
    assert.match(result.stderr, /sync --cache-dir/);
    assert.equal(existsSync(missingCache), false);
  } finally {
    rmSync(parent, { recursive: true, force: true });
  }
});

test('同步只缓存经过校验的文本素材并记录固定版本', () => {
  const parent = mkdtempSync(join(tmpdir(), 'aigc-style-library-sync-'));
  const cacheDir = join(parent, 'cache');
  try {
    const result = run([
      'sync',
      '--source-dir', fixtureDir,
      '--cache-dir', cacheDir,
      '--format', 'json'
    ]);

    assert.equal(result.status, 0, result.stderr);
    const output = JSON.parse(result.stdout);
    assert.match(output.commit, /^[0-9a-f]{40}$/);
    assert.deepEqual(
      readdirSync(cacheDir).sort(),
      ['cache-meta.json', 'cases.json', 'style-library.json', 'templates.md']
    );
    assert.equal(output.files.some((file) => /\.(png|jpe?g|webp|gif)$/i.test(file)), false);
  } finally {
    rmSync(parent, { recursive: true, force: true });
  }
});

test('重复同步保持幂等且不增加缓存文件', () => {
  const parent = mkdtempSync(join(tmpdir(), 'aigc-style-library-resync-'));
  const cacheDir = join(parent, 'cache');
  const args = ['sync', '--source-dir', fixtureDir, '--cache-dir', cacheDir, '--format', 'json'];
  try {
    const first = run(args);
    assert.equal(first.status, 0, first.stderr);
    const second = run(args);
    assert.equal(second.status, 0, second.stderr);
    assert.deepEqual(
      readdirSync(cacheDir).sort(),
      ['cache-meta.json', 'cases.json', 'style-library.json', 'templates.md']
    );
  } finally {
    rmSync(parent, { recursive: true, force: true });
  }
});

test('上游连接首次重置后同步会用新连接有限重试', async () => {
  const parent = mkdtempSync(join(tmpdir(), 'aigc-style-library-retry-'));
  const cacheDir = join(parent, 'cache');
  const fixtureByPath = new Map([
    ['/data/style-library.json', readFileSync(join(fixtureDir, 'style-library.json'))],
    ['/data/cases.json', readFileSync(join(fixtureDir, 'cases.json'))],
    ['/docs/templates.md', readFileSync(join(fixtureDir, 'templates.md'))]
  ]);
  let shouldReset = true;
  let requestCount = 0;
  const server = createServer((request, response) => {
    requestCount += 1;
    if (shouldReset) {
      shouldReset = false;
      request.socket.destroy();
      return;
    }
    const suffix = [...fixtureByPath.keys()].find((path) => request.url.endsWith(path));
    if (!suffix) {
      response.writeHead(404).end();
      return;
    }
    response.writeHead(200, { 'content-type': suffix.endsWith('.json') ? 'application/json' : 'text/markdown' });
    response.end(fixtureByPath.get(suffix));
  });
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  const { port } = server.address();
  try {
    const result = await runAsync([
      'sync',
      '--raw-base', `http://127.0.0.1:${port}`,
      '--cache-dir', cacheDir,
      '--format', 'json'
    ]);

    assert.equal(result.status, 0, result.stderr);
    assert.equal(requestCount, 4);
    assert.equal(existsSync(join(cacheDir, 'cases.json')), true);
  } finally {
    await new Promise((resolve) => server.close(resolve));
    rmSync(parent, { recursive: true, force: true });
  }
});

test('同步拒绝覆盖没有本素材库标记的自定义目录', () => {
  const parent = mkdtempSync(join(tmpdir(), 'aigc-style-library-foreign-'));
  const cacheDir = join(parent, 'cache');
  const existingFile = join(cacheDir, 'style-library.json');
  mkdirSync(cacheDir);
  writeFileSync(existingFile, 'user-owned-data', 'utf8');
  try {
    const result = run([
      'sync',
      '--source-dir', fixtureDir,
      '--cache-dir', cacheDir,
      '--format', 'json'
    ]);

    assert.equal(result.status, 2);
    assert.match(result.stderr, /拒绝覆盖/);
    assert.equal(readFileSync(existingFile, 'utf8'), 'user-owned-data');
  } finally {
    rmSync(parent, { recursive: true, force: true });
  }
});
