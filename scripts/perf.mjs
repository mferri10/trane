// Performance table for a running trane server. Prints markdown.
//
//   node scripts/perf.mjs [base-url] [--api-only]
//
// Default base URL: http://localhost:7070. Playwright comes from the npx cache and the chromium build the deploy
// notes name; `--api-only` skips the browser rows. The browser rows never let a track play to its end: the heard
// and edit routes are faked and the audio is paused in a `finally`.

const args = process.argv.slice(2);
const H = args.find((a) => a.startsWith('http')) || 'http://localhost:7070';
const apiOnly = args.includes('--api-only');
const PW = '/home/marco/.npm/_npx/9833c18b2d85bc59/node_modules/playwright/index.mjs';
const CHROME = '/home/marco/.cache/ms-playwright/chromium-1234/chrome-linux64/chrome';

const ALBUM = 'kind-of-blue', TRACK = 'so-what', OTHER = 'giant-steps', CONCEPT = 'chorus';
const ms = (t) => Math.round(t);
const kb = (n) => (n / 1024).toFixed(0);
const row = (...cells) => console.log('| ' + cells.join(' | ') + ' |');

async function call(path, headers = {}) {
  const t0 = performance.now();
  const r = await fetch(H + path, { headers: { 'Accept-Encoding': 'gzip', ...headers } });
  const body = Buffer.from(await r.arrayBuffer());
  const t = performance.now() - t0;
  const wire = r.headers.get('content-encoding') === 'gzip' ? Number(r.headers.get('content-length')) || null : body.length;
  return { status: r.status, ms: t, raw: body.length, wire, gzip: r.headers.get('content-encoding') === 'gzip' };
}

const lib = await (await fetch(H + '/content/library.json')).json();
const thread = lib.threads?.[0]?.id;
const timeline = await (await fetch(H + '/content/timeline.json')).json();
const records = timeline.records.map((r) => r.id);

// 1. Warm latency per API call: the second of two calls. Wire bytes are the gzip body when the server compresses.
console.log(`\n## API calls, warm (${H})\n`);
row('Call', 'ms', 'raw KB', 'wire KB', 'gzip');
row('---', '---:', '---:', '---:', '---');
const calls = [
  '/content/library.json', '/content/timeline.json', `/content/stop/${ALBUM}.json`, `/content/record/${ALBUM}.json`, `/api/analysis/${ALBUM}/${TRACK}`,
  `/api/evidence/${ALBUM}/${TRACK}`, `/content/concept/${CONCEPT}.json`, `/api/cover/${ALBUM}`, '/api/trace', '/api/owned',
];
const warm = {};
for (const c of calls) {
  await call(c);
  const r = await call(c);
  warm[c] = r.ms;
  row(c, ms(r.ms), kb(r.raw), r.wire === null ? 'stream' : kb(r.wire), r.gzip ? 'yes' : 'no');
}
{
  await call(`/audio/${ALBUM}/${TRACK}`, { Range: 'bytes=1000000-1000999' });
  const r = await call(`/audio/${ALBUM}/${TRACK}`, { Range: 'bytes=2000000-2000999' });
  warm.audio = r.ms;
  row('/audio range (1 KB)', ms(r.ms), kb(r.raw), kb(r.wire ?? r.raw), r.gzip ? 'yes' : 'no');
}
const worst = Math.max(...Object.values(warm));
console.log(`\nSlowest warm call: ${ms(worst)} ms.`);

// 2. Parallel calls: six in the shape of a stop page, then the timeline's covers.
console.log('\n## Parallel calls\n');
row('Set', 'calls', 'wall ms');
row('---', '---:', '---:');
const stopShape = ['/content/timeline.json', '/content/library.json', `/content/stop/${ALBUM}.json`, `/content/record/${ALBUM}.json`, `/content/record/${OTHER}.json`, `/api/evidence/${ALBUM}/${TRACK}`];
for (const [name, set] of [['stop page shape', stopShape], ['three stop pages', [...stopShape, ...stopShape, ...stopShape]], ['all covers', records.map((r) => `/api/cover/${r}`)]]) {
  const t0 = performance.now();
  await Promise.all(set.map((p) => call(p)));
  row(name, set.length, ms(performance.now() - t0));
}

if (apiOnly) process.exit(0);

// 3. The app on a phone, cold cache, one route per fresh context.
const { chromium, devices } = await import(PW);
const browser = await chromium.launch({ executablePath: CHROME, args: ['--autoplay-policy=no-user-gesture-required'] });
const fake = async (page) => {
  await page.route('**/api/heard/**', (x) => x.fulfill({ status: 200, body: '{}' }));
  await page.route('**/api/edit/**', (x) => x.fulfill({ status: 200, body: '{}' }));
  await page.route('**/api/ask', (x) => x.abort());
};
const ready = () => {
  const a = document.querySelector('app-root');
  return !!a && a.innerText.trim().length > 50 && !/loading…/i.test(a.innerText);
};

console.log('\n## Routes on a phone, cold\n');
row('Route', 'content ms', 'idle ms', 'requests', 'KB');
row('---', '---:', '---:', '---:', '---:');
const routes = ['#/', `#/stop/${ALBUM}`, `#/album/${ALBUM}`, `#/album/${ALBUM}/${TRACK}`, `#/concept/${CONCEPT}`, thread ? `#/thread/${thread}` : null].filter(Boolean);
for (const r of routes) {
  const ctx = await browser.newContext({ ...devices['Pixel 7'] });
  const page = await ctx.newPage();
  await fake(page);
  let bytes = 0, n = 0;
  page.on('requestfinished', async (q) => { n++; try { bytes += Number((await q.response())?.headers()['content-length'] || 0) || (await (await q.response()).body()).length; } catch { /* aborted */ } });
  const t0 = Date.now();
  await page.goto(H + '/' + r, { waitUntil: 'load' });
  let content;
  try { await page.waitForFunction(ready, null, { timeout: 60000 }); content = Date.now() - t0; } catch { content = 'timeout'; }
  await page.waitForLoadState('networkidle', { timeout: 60000 }).catch(() => {});
  row(r, content, Date.now() - t0, n, kb(bytes));
  await ctx.close();
}

// 4. Desktop index: every cover request answered. Covers load lazily, so the measure is the last cover response.
{
  const ctx = await browser.newContext({ viewport: { width: 1400, height: 900 } });
  const page = await ctx.newPage();
  await fake(page);
  let covers = 0, last = 0;
  const t0 = Date.now();
  page.on('requestfinished', (q) => { if (q.url().includes('/api/cover/')) { covers++; last = Date.now() - t0; } });
  await page.goto(H + '/#/', { waitUntil: 'load' });
  await page.waitForFunction(ready, null, { timeout: 60000 }).catch(() => {});
  await page.waitForLoadState('networkidle', { timeout: 90000 }).catch(() => {});
  console.log(`\nDesktop index: ${covers} covers, the last one answered at ${last} ms.`);
  await ctx.close();
}

// 5. Seek to an unbuffered point while the server answers a stop page's calls.
{
  const ctx = await browser.newContext({ ...devices['Pixel 7'] });
  const page = await ctx.newPage();
  await fake(page);
  await page.goto(H + `/#/album/${ALBUM}/${TRACK}`, { waitUntil: 'load' });
  await page.waitForSelector('#play', { timeout: 60000 });
  try {
    await page.click('#play');
    await page.waitForFunction(() => { const a = document.querySelector('audio'); return a && !a.paused && a.currentTime > 0.5; }, null, { timeout: 45000 });
    const r = await page.evaluate(async (busyCalls) => {
      const au = document.querySelector('audio');
      const seekTo = async (to) => {
        au.currentTime = to;
        const p0 = performance.now();
        while (au.currentTime < to + 0.05) { if (performance.now() - p0 > 15000) return 'stuck'; await new Promise((f) => setTimeout(f, 20)); }
        return Math.round(performance.now() - p0);
      };
      const quiet = await seekTo(300);
      const busy = Promise.all(busyCalls.map((u) => fetch(u)));
      await new Promise((f) => setTimeout(f, 100));
      const during = await seekTo(480);
      await busy;
      return { quiet, during };
    }, stopShape);
    console.log(`\nSeek to an unbuffered point: ${r.quiet} ms quiet, ${r.during} ms while six API calls run.`);
  } finally {
    await page.evaluate(() => document.querySelector('audio')?.pause()).catch(() => {});
    await ctx.close();
  }
}
await browser.close();
