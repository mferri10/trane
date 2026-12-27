// Performance table for a running trane server. Prints markdown.
//
//   node scripts/perf.mjs [base-url] [--api-only] [--no-throttle]
//
// Default base URL: http://localhost:7070. Playwright comes from the npx cache and the chromium build the deploy
// notes name; `--api-only` skips the browser rows. The browser rows never let a track play to its end: the heard
// and edit routes are faked and the audio is paused in a `finally`. The phone rows run on a throttled network
// (4 Mbit/s down, 1 Mbit/s up, 60 ms latency: the tailnet from outside the house); `--no-throttle` lifts it.
// Every KB column is bytes on the wire: the Content-Length of the response as sent, compressed when it was.

const args = process.argv.slice(2);
const H = args.find((a) => a.startsWith('http')) || 'http://localhost:7070';
const apiOnly = args.includes('--api-only');
const throttle = args.includes('--no-throttle') ? null : { offline: false, latency: 60, downloadThroughput: (4e6) / 8, uploadThroughput: (1e6) / 8 };
const PW = '/home/marco/.npm/_npx/9833c18b2d85bc59/node_modules/playwright/index.mjs';
const CHROME = '/home/marco/.cache/ms-playwright/chromium-1234/chrome-linux64/chrome';

const ALBUM = 'kind-of-blue', TRACK = 'so-what', OTHER = 'giant-steps', CONCEPT = 'chorus';
const ms = (t) => Math.round(t);
const kb = (n) => (n / 1024).toFixed(0);
const row = (...cells) => console.log('| ' + cells.join(' | ') + ' |');

async function call(path, headers = {}) {
  const t0 = performance.now();
  const r = await fetch(H + path, { headers: { 'Accept-Encoding': 'gzip, br', ...headers } });
  const body = Buffer.from(await r.arrayBuffer());
  const t = performance.now() - t0;
  const enc = r.headers.get('content-encoding') || 'no';
  // A compressed stream without a Content-Length (the runtime middleware) has no wire count.
  const wire = enc === 'no' ? body.length : Number(r.headers.get('content-length')) || null;
  return { status: r.status, ms: t, raw: body.length, wire, enc };
}

const lib = await (await fetch(H + '/content/library.json')).json();
const thread = lib.threads?.[0]?.id;
const timeline = await (await fetch(H + '/content/timeline.json')).json();
const records = timeline.records.map((r) => r.id);
const covers = lib.covers || {};
const cover = (id, w) => (covers[id] ? `/content/${covers[id][w]}` : `/api/cover/${id}`);

// 1. Warm latency per API call: the second of two calls.
console.log(`\n## API calls, warm (${H})\n`);
row('Call', 'ms', 'raw KB', 'wire KB', 'encoding');
row('---', '---:', '---:', '---:', '---');
const calls = [
  '/content/library.json', '/content/timeline.json', `/content/stop/${ALBUM}.json`, `/content/record/${ALBUM}.json`, `/api/analysis/${ALBUM}/${TRACK}`,
  `/api/evidence/${ALBUM}/${TRACK}`, `/content/concept/${CONCEPT}.json`, cover(ALBUM, '160'), cover(ALBUM, '640'), `/api/cover/${ALBUM}`, '/api/trace', '/api/owned',
];
const warm = {};
for (const c of calls) {
  await call(c);
  const r = await call(c);
  warm[c] = r.ms;
  row(c, ms(r.ms), kb(r.raw), r.wire === null ? 'stream' : kb(r.wire), r.enc);
}
{
  await call(`/audio/${ALBUM}/${TRACK}`, { Range: 'bytes=1000000-1000999' });
  const r = await call(`/audio/${ALBUM}/${TRACK}`, { Range: 'bytes=2000000-2000999' });
  warm.audio = r.ms;
  row('/audio range (1 KB)', ms(r.ms), kb(r.raw), kb(r.wire ?? r.raw), r.enc);
}
const worst = Math.max(...Object.values(warm));
console.log(`\nSlowest warm call: ${ms(worst)} ms.`);

// 2. Parallel calls: six in the shape of a stop page, then every cover of the page at the phone's width.
console.log('\n## Parallel calls\n');
row('Set', 'calls', 'wall ms', 'wire KB');
row('---', '---:', '---:', '---:');
const stopShape = ['/content/timeline.json', '/content/library.json', `/content/stop/${ALBUM}.json`, `/content/record/${ALBUM}.json`, `/content/record/${OTHER}.json`, `/api/evidence/${ALBUM}/${TRACK}`];
for (const [name, set] of [['stop page shape', stopShape], ['three stop pages', [...stopShape, ...stopShape, ...stopShape]], ['all covers, 160', records.map((r) => cover(r, '160'))], ['all covers, 320', records.map((r) => cover(r, '320'))]]) {
  const t0 = performance.now();
  const rs = await Promise.all(set.map((p) => call(p)));
  row(name, set.length, ms(performance.now() - t0), kb(rs.reduce((n, r) => n + (r.wire ?? r.raw), 0)));
}

if (apiOnly) process.exit(0);

// 3. The app on a phone, cold cache, one route per fresh context, the network throttled.
const { chromium, devices } = await import(PW);
const browser = await chromium.launch({ executablePath: CHROME, args: ['--autoplay-policy=no-user-gesture-required'] });
const fake = async (page) => {
  await page.route('**/api/heard/**', (x) => x.fulfill({ status: 200, body: '{}' }));
  await page.route('**/api/edit/**', (x) => x.fulfill({ status: 200, body: '{}' }));
  await page.route('**/api/ask', (x) => x.abort());
  if (throttle) await (await page.context().newCDPSession(page)).send('Network.emulateNetworkConditions', throttle);
};
const ready = () => {
  const a = document.querySelector('app-root');
  return !!a && a.innerText.trim().length > 50 && !/loading…/i.test(a.innerText);
};
// Bytes on the wire per page: the encoded body of every finished response, as the browser counted it.
const meter = (page) => {
  const m = { bytes: 0, n: 0, covers: 0, lastCover: 0, t0: Date.now() };
  page.on('requestfinished', async (q) => {
    m.n++;
    try {
      m.bytes += (await q.sizes()).responseBodySize;
      if (/\/content\/cover\/|\/api\/cover\//.test(q.url())) { m.covers++; m.lastCover = Date.now() - m.t0; }
    } catch { /* aborted */ }
  });
  return m;
};

console.log(`\n## Routes on a phone, cold${throttle ? ` (${throttle.downloadThroughput * 8 / 1e6} Mbit/s, ${throttle.latency} ms)` : ''}\n`);
row('Route', 'content ms', 'idle ms', 'requests', 'wire KB');
row('---', '---:', '---:', '---:', '---:');
const routes = ['#/stops', `#/stops/${ALBUM}`, `#/stops/${ALBUM}?open=${ALBUM}`, `#/album/${ALBUM}/${TRACK}`, `#/stops?p=concept:${CONCEPT}`, '#/threads', thread ? `#/threads/${thread}` : null].filter(Boolean);
for (const r of routes) {
  const ctx = await browser.newContext({ ...devices['Pixel 7'] });
  const page = await ctx.newPage();
  await fake(page);
  const m = meter(page);
  await page.goto(H + '/' + r, { waitUntil: 'load' });
  let content;
  try { await page.waitForFunction(ready, null, { timeout: 60000 }); content = Date.now() - m.t0; } catch { content = 'timeout'; }
  await page.waitForLoadState('networkidle', { timeout: 60000 }).catch(() => {});
  row(r, content, Date.now() - m.t0, m.n, kb(m.bytes));
  await ctx.close();
}

// 4. Desktop page, cold, no throttle: every cover request answered. Covers load lazily, so the measure is the
// last cover response. The byte count is the whole page on the wire.
{
  const ctx = await browser.newContext({ viewport: { width: 1400, height: 900 } });
  const page = await ctx.newPage();
  await fake(page);
  const m = meter(page);
  await page.goto(H + '/#/stops', { waitUntil: 'load' });
  await page.waitForFunction(ready, null, { timeout: 60000 }).catch(() => {});
  await page.waitForLoadState('networkidle', { timeout: 90000 }).catch(() => {});
  console.log(`\nDesktop page, cold: ${m.n} requests, ${kb(m.bytes)} KB on the wire, ${m.covers} covers, the last one answered at ${m.lastCover} ms.`);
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
