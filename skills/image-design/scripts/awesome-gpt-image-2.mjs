#!/usr/bin/env node

import { mkdir, readFile, readdir, rename, writeFile } from 'node:fs/promises';
import { get as httpGet } from 'node:http';
import { get as httpsGet } from 'node:https';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const scriptFile = fileURLToPath(import.meta.url);
const skillDir = dirname(dirname(scriptFile));
const repositoryRoot = resolve(skillDir, '..', '..');
const defaultCacheDir = resolve(repositoryRoot, '.cache', 'awesome-gpt-image-2');
const sourceManifestFile = resolve(skillDir, 'references', 'awesome-gpt-image-2-source.json');

function parseArgs(argv) {
  const [command, ...rest] = argv;
  const options = {};
  for (let index = 0; index < rest.length; index += 1) {
    const argument = rest[index];
    if (!argument.startsWith('--')) continue;
    const key = argument.slice(2);
    const value = rest[index + 1];
    if (value && !value.startsWith('--')) {
      options[key] = value;
      index += 1;
    } else {
      options[key] = true;
    }
  }
  return { command, options };
}

function localizedText(value) {
  if (!value) return '';
  if (typeof value === 'string') return value;
  if (Array.isArray(value)) return value.map(localizedText).join(' ');
  return Object.values(value).map(localizedText).join(' ');
}

function lexicalQueryTerms(normalized) {
  const terms = new Set(normalized.match(/[a-z0-9][a-z0-9-]{1,}/g) || []);
  const chineseRuns = normalized.match(/[\p{Script=Han}]+/gu) || [];
  for (const run of chineseRuns) {
    if (run.length <= 4) terms.add(run);
    for (let size = 2; size <= Math.min(4, run.length); size += 1) {
      for (let start = 0; start <= run.length - size; start += 1) {
        terms.add(run.slice(start, start + size));
      }
    }
  }
  return terms;
}

function queryTerms(query) {
  const normalized = query.toLocaleLowerCase('zh-CN');
  const terms = lexicalQueryTerms(normalized);
  const synonymGroups = [
    ['产品', '商品', '电商', '包装', '香水', '美妆', '护肤', '饮料', '食品', 'product', 'commerce', 'packaging'],
    ['海报', '封面', 'kv', 'poster', 'cover'],
    ['信息图', '图解', '流程图', '技术', 'rag', 'infographic', 'diagram', 'chart', 'tech'],
    ['界面', '仪表盘', '截图', 'ui', 'dashboard', 'interface'],
    ['品牌', '标志', '触点', 'brand', 'logo', 'identity'],
    ['角色', '人物', '设定表', 'character', 'pose'],
    ['文档', '出版', '白皮书', '手册', 'document', 'publishing']
  ];
  for (const group of synonymGroups) {
    if (group.some((term) => normalized.includes(term))) {
      for (const term of group) terms.add(term);
    }
  }
  return [...terms];
}

function specificQueryTerms(query) {
  const genericPhrases = [
    '图片', '图像', '设计', '风格', '产品', '商品', '电商', '包装', '广告',
    '海报', '封面', '产品海报', '商品海报', '电商海报', '中文海报',
    '信息图', '技术信息图', '图解', '技术', '品牌', '界面', '截图',
    '角色', '人物', '文档', '出版', '摄影', '插画', 'image', 'design',
    'style', 'product', 'poster', 'cover', 'brand', 'ui', 'document'
  ];
  return [...lexicalQueryTerms(query.toLocaleLowerCase('zh-CN'))]
    .filter((term) => !genericPhrases.some((phrase) => phrase.includes(term)));
}

function scoreText(text, terms) {
  const haystack = text.toLocaleLowerCase('zh-CN');
  return terms.reduce((score, term) => score + (haystack.includes(term) ? 1 : 0), 0);
}

function templateIntentBoost(query, template) {
  const normalized = query.toLocaleLowerCase('zh-CN');
  const routes = [
    { category: 'Products & E-commerce', weight: 8, terms: ['产品', '商品', '电商', '包装', '香水', '美妆', '护肤', '食品', '饮料', 'product', 'e-commerce'] },
    { category: 'Charts & Infographics', weight: 8, terms: ['信息图', '图解', '流程图', '技术图', 'rag', 'infographic', 'diagram', 'chart'] },
    { category: 'UI & Interfaces', weight: 8, terms: ['界面', '仪表盘', '截图', 'ui', 'dashboard', 'interface'] },
    { category: 'Brand & Logos', weight: 8, terms: ['品牌', '标志', '触点', 'logo', 'identity'] },
    { category: 'Architecture & Spaces', weight: 8, terms: ['建筑', '室内', '空间', 'architecture', 'interior'] },
    { category: 'Photography & Realism', weight: 8, terms: ['摄影', '写真', '照片', 'photography', 'realistic'] },
    { category: 'Illustration & Art', weight: 8, terms: ['插画', '绘画', '水彩', 'illustration', 'painting'] },
    { category: 'Characters & People', weight: 8, terms: ['角色', '人物设定', '动作表', 'character', 'pose'] },
    { category: 'History & Classical Themes', weight: 8, terms: ['历史', '古风', '朝代', '长卷', 'history', 'classical'] },
    { category: 'Documents & Publishing', weight: 8, terms: ['文档', '出版', '白皮书', '手册', 'document', 'publishing'] },
    { category: 'Posters & Typography', weight: 4, terms: ['海报', '封面', '字体', 'poster', 'cover', 'typography'] }
  ];
  return routes.reduce((score, route) => {
    const matchesIntent = route.terms.some((term) => normalized.includes(term));
    return score + (matchesIntent && template.category === route.category ? route.weight : 0);
  }, 0);
}

function findByValue(items, values) {
  const wanted = new Set(values || []);
  return (items || []).filter((item) => wanted.has(item.value));
}

function templateSearchText(template, library, casesById) {
  const styles = findByValue(library.styles, template.styles);
  const scenes = findByValue(library.scenes, template.scenes);
  const category = (library.categories || []).find((item) => item.value === template.category);
  const examples = (template.exampleCases || []).map((id) => casesById.get(Number(id))).filter(Boolean);
  return [template, category, styles, scenes, examples].map(localizedText).join(' ');
}

function summarizeTemplate(template, score, library, commit) {
  const templateDocument = library.templateDocument || 'docs/templates.md';
  const revision = commit || 'main';
  return {
    id: template.id,
    score,
    title: template.title,
    category: template.category,
    anchor: template.anchor || '',
    localTemplateFile: 'templates.md',
    templateSource: template.anchor && library.repository
      ? `${library.repository}/blob/${revision}/${templateDocument}#${template.anchor}`
      : '',
    styles: template.styles || [],
    scenes: template.scenes || [],
    useWhen: template.useWhen,
    guidance: template.guidance,
    pitfalls: template.pitfalls,
    exampleCases: template.exampleCases || []
  };
}

function summarizeCase(item, score) {
  const sourceUrl = String(item.sourceUrl || '').trim();
  const prompt = String(item.promptPreview || item.prompt || '').replace(/\s+/g, ' ').trim();
  return {
    id: Number(item.id),
    score,
    title: item.title,
    category: item.category,
    styles: item.styles || [],
    scenes: item.scenes || [],
    promptExcerpt: prompt.slice(0, 360),
    source: {
      label: item.sourceLabel || '',
      url: sourceUrl,
      status: sourceUrl ? 'linked' : 'missing'
    },
    libraryUrl: item.githubUrl || ''
  };
}

function scoreCase(item, terms, specificTerms, preferredCategory) {
  const titleScore = scoreText(localizedText(item.title), terms) * 3;
  const promptScore = scoreText(localizedText([item.promptPreview, item.prompt]), terms);
  const metadataScore = scoreText(localizedText([item.category, item.styles, item.scenes]), terms) * 2;
  const categoryScore = preferredCategory && item.category === preferredCategory ? 6 : 0;
  const specificTitleScore = scoreText(localizedText(item.title), specificTerms) * 6;
  const specificPromptScore = scoreText(localizedText([item.promptPreview, item.prompt]), specificTerms) * 3;
  return titleScore + promptScore + metadataScore + categoryScore + specificTitleScore + specificPromptScore;
}

async function loadData(dataDir) {
  const stylePath = resolve(dataDir, 'style-library.json');
  const casesPath = resolve(dataDir, 'cases.json');
  let libraryText;
  let casesText;
  try {
    [libraryText, casesText] = await Promise.all([
      readFile(stylePath, 'utf8'),
      readFile(casesPath, 'utf8')
    ]);
  } catch (error) {
    if (error?.code === 'ENOENT') {
      throw new Error(`素材库尚未同步。运行：node "${scriptFile}" sync --cache-dir "${resolve(dataDir)}"`);
    }
    throw error;
  }
  const library = JSON.parse(libraryText);
  const casesDocument = JSON.parse(casesText);
  if (!Array.isArray(library.templates) || !Array.isArray(casesDocument.cases)) {
    throw new Error('素材库数据结构无效：缺少 templates 或 cases 数组。');
  }
  let cacheMetadata = null;
  try {
    cacheMetadata = JSON.parse(await readFile(resolve(dataDir, 'cache-meta.json'), 'utf8'));
  } catch (error) {
    if (error?.code !== 'ENOENT') throw new Error('素材库 cache-meta.json 无效。');
  }
  return { library, casesDocument, cacheMetadata };
}

function dataDirFromOptions(options) {
  return resolve(options['data-dir'] || options['cache-dir'] || defaultCacheDir);
}

async function readSourceManifest() {
  const manifest = JSON.parse(await readFile(sourceManifestFile, 'utf8'));
  if (!/^[0-9a-f]{40}$/.test(manifest.commit || '')) {
    throw new Error('上游素材清单缺少固定的 40 位 commit。');
  }
  if (!Array.isArray(manifest.files) || manifest.files.length !== 3) {
    throw new Error('上游素材清单必须只包含三个文本文件。');
  }
  const allowed = new Set(['style-library.json', 'cases.json', 'templates.md']);
  for (const file of manifest.files) {
    if (!allowed.has(file.name) || /\.(png|jpe?g|webp|gif|svg)$/i.test(file.upstreamPath || '')) {
      throw new Error(`不允许同步的素材文件：${file.name || file.upstreamPath}`);
    }
  }
  return manifest;
}

async function validateCacheDestination(cacheDir, manifest) {
  let names;
  try {
    names = await readdir(cacheDir);
  } catch (error) {
    if (error?.code === 'ENOENT') return;
    throw error;
  }
  if (names.length === 0) return;
  if (!names.includes('cache-meta.json')) {
    throw new Error(`拒绝覆盖未标记为 ${manifest.name} 缓存的目录：${cacheDir}`);
  }
  let metadata;
  try {
    metadata = JSON.parse(await readFile(resolve(cacheDir, 'cache-meta.json'), 'utf8'));
  } catch {
    throw new Error(`拒绝覆盖元数据无效的缓存目录：${cacheDir}`);
  }
  if (metadata.name !== manifest.name) {
    throw new Error(`拒绝覆盖其他用途的缓存目录：${cacheDir}`);
  }
  const allowedNames = new Set([...manifest.files.map((file) => file.name), 'cache-meta.json']);
  const unexpected = names.filter((name) => !allowedNames.has(name));
  if (unexpected.length > 0) {
    throw new Error(`拒绝覆盖包含额外文件的缓存目录：${unexpected.join(', ')}`);
  }
}

function validateSyncedText(files) {
  const library = JSON.parse(files.get('style-library.json'));
  const casesDocument = JSON.parse(files.get('cases.json'));
  const templates = files.get('templates.md');
  if (!Array.isArray(library.templates) || library.templates.length === 0) {
    throw new Error('同步失败：style-library.json 缺少 templates。');
  }
  if (!Array.isArray(casesDocument.cases) || casesDocument.cases.length === 0) {
    throw new Error('同步失败：cases.json 缺少 cases。');
  }
  if (typeof templates !== 'string' || templates.trim().length < 10) {
    throw new Error('同步失败：templates.md 为空。');
  }
}

function requestText(url) {
  return new Promise((resolveRequest, rejectRequest) => {
    const parsed = new URL(url);
    const request = (parsed.protocol === 'http:' ? httpGet : httpsGet)(parsed, {
      agent: false,
      headers: {
        connection: 'close',
        'user-agent': 'aigc-image-design-style-library'
      }
    }, (response) => {
      const chunks = [];
      response.on('data', (chunk) => chunks.push(chunk));
      response.on('end', () => {
        const status = response.statusCode || 0;
        if (status < 200 || status >= 300) {
          const error = new Error(`HTTP ${status}`);
          error.code = `HTTP_${status}`;
          error.retryable = status >= 500;
          rejectRequest(error);
          return;
        }
        resolveRequest(Buffer.concat(chunks).toString('utf8'));
      });
    });
    request.setTimeout(12_000, () => {
      const error = new Error('request timed out');
      error.code = 'ETIMEDOUT';
      request.destroy(error);
    });
    request.on('error', rejectRequest);
  });
}

async function downloadText(url, attempts = 3) {
  const transientCodes = new Set(['ECONNRESET', 'ETIMEDOUT', 'EAI_AGAIN', 'ECONNREFUSED']);
  let lastError;
  for (let attempt = 1; attempt <= attempts; attempt += 1) {
    try {
      return await requestText(url);
    } catch (error) {
      lastError = error;
      const retryable = error.retryable || transientCodes.has(error.code);
      if (!retryable || attempt === attempts) break;
      await new Promise((resolveDelay) => setTimeout(resolveDelay, attempt * 100));
    }
  }
  throw lastError;
}

async function readSyncSource(manifest, file, sourceDir, rawBase) {
  if (sourceDir) return readFile(resolve(sourceDir, file.name), 'utf8');
  const url = `${rawBase}/${manifest.commit}/${file.upstreamPath}`;
  try {
    return await downloadText(url);
  } catch (error) {
    throw new Error(`同步失败：${file.name}（${error.code || error.message}）。`);
  }
}

async function sync(options) {
  const manifest = await readSourceManifest();
  const cacheDir = resolve(options['cache-dir'] || defaultCacheDir);
  await validateCacheDestination(cacheDir, manifest);
  const sourceDir = options['source-dir'] ? resolve(options['source-dir']) : '';
  const rawBase = String(options['raw-base'] || manifest.rawBase).replace(/\/$/, '');
  const entries = await Promise.all(manifest.files.map(async (file) => [
    file.name,
    await readSyncSource(manifest, file, sourceDir, rawBase)
  ]));
  const contents = new Map(entries);
  validateSyncedText(contents);

  await mkdir(cacheDir, { recursive: true });
  const temporaryFiles = [];
  for (const file of manifest.files) {
    const temporary = resolve(cacheDir, `.${file.name}.${process.pid}.tmp`);
    await writeFile(temporary, contents.get(file.name), 'utf8');
    temporaryFiles.push({ temporary, target: resolve(cacheDir, file.name) });
  }
  const metadata = {
    name: manifest.name,
    repository: manifest.repository,
    commit: manifest.commit,
    syncedAt: new Date().toISOString(),
    source: sourceDir ? 'local-mirror' : 'pinned-upstream',
    files: manifest.files.map((file) => file.name),
    rights: {
      repositoryLicense: manifest.license,
      defaultUse: manifest.defaultUse,
      disclaimer: manifest.disclaimer
    }
  };
  const metadataTemporary = resolve(cacheDir, `.cache-meta.json.${process.pid}.tmp`);
  await writeFile(metadataTemporary, `${JSON.stringify(metadata, null, 2)}\n`, 'utf8');
  temporaryFiles.push({ temporary: metadataTemporary, target: resolve(cacheDir, 'cache-meta.json') });
  for (const file of temporaryFiles) await rename(file.temporary, file.target);

  process.stdout.write(`${JSON.stringify({ ...metadata, cacheDir }, null, 2)}\n`);
}

async function search(options) {
  const query = String(options.query || '').trim();
  if (!query) throw new Error('search 需要 --query。');
  const limit = Math.max(1, Math.min(10, Number.parseInt(options.limit || '3', 10) || 3));
  const dataDir = dataDirFromOptions(options);
  const { library, casesDocument, cacheMetadata } = await loadData(dataDir);
  const cases = casesDocument.cases;
  const casesById = new Map(cases.map((item) => [Number(item.id), item]));
  const terms = queryTerms(query);
  const specificTerms = specificQueryTerms(query);

  const templates = library.templates
    .map((item, index) => ({
      item,
      index,
      score: scoreText(templateSearchText(item, library, casesById), terms) + templateIntentBoost(query, item)
    }))
    .filter(({ score }) => score > 0)
    .sort((left, right) => right.score - left.score || left.index - right.index)
    .slice(0, limit)
    .map(({ item, score }) => summarizeTemplate(item, score, library, cacheMetadata?.commit));
  const preferredCategory = templates[0]?.category || '';

  const matchedCases = cases
    .map((item, index) => ({ item, index, score: scoreCase(item, terms, specificTerms, preferredCategory) }))
    .filter(({ score }) => score > 0)
    .sort((left, right) => right.score - left.score || left.index - right.index)
    .slice(0, limit)
    .map(({ item, score }) => summarizeCase(item, score));

  const output = {
    query,
    source: {
      repository: library.repository || casesDocument.repository || '',
      commit: cacheMetadata?.commit || '',
      dataDir
    },
    rights: {
      defaultUse: 'research-reference',
      commercialUse: 'verify-original-rights',
      note: '案例可能来自第三方社区；保留来源链接，商业复用前核验原作者授权。'
    },
    templates,
    cases: matchedCases
  };

  process.stdout.write(`${JSON.stringify(output, null, 2)}\n`);
}

async function showCase(options) {
  const id = Number.parseInt(options.id || '', 10);
  if (!Number.isInteger(id)) throw new Error('show-case 需要数字 --id。');
  const dataDir = dataDirFromOptions(options);
  const { casesDocument, cacheMetadata } = await loadData(dataDir);
  const item = casesDocument.cases.find((candidate) => Number(candidate.id) === id);
  if (!item) throw new Error(`未找到案例 ${id}。`);
  const sourceUrl = String(item.sourceUrl || '').trim();
  const output = {
    source: {
      repository: casesDocument.repository || '',
      commit: cacheMetadata?.commit || '',
      dataDir
    },
    case: {
      id,
      title: item.title,
      category: item.category,
      styles: item.styles || [],
      scenes: item.scenes || [],
      prompt: item.prompt || '',
      source: {
        label: item.sourceLabel || '',
        url: sourceUrl,
        status: sourceUrl ? 'linked' : 'missing'
      },
      libraryUrl: item.githubUrl || '',
      rights: {
        defaultUse: 'research-reference',
        commercialUse: 'unknown',
        note: sourceUrl
          ? '沿原始链接核验作者与授权后再决定是否商业复用。'
          : '缺少原始链接，不应直接用于商业复用或再分发。'
      }
    }
  };
  process.stdout.write(`${JSON.stringify(output, null, 2)}\n`);
}

async function main() {
  const { command, options } = parseArgs(process.argv.slice(2));
  if (command === 'search') {
    await search(options);
    return;
  }
  if (command === 'show-case') {
    await showCase(options);
    return;
  }
  if (command === 'sync') {
    await sync(options);
    return;
  }
  throw new Error('用法：awesome-gpt-image-2.mjs <sync|search|show-case> [参数]');
}

main().catch((error) => {
  process.stderr.write(`${error.message}\n`);
  process.exitCode = 2;
});
