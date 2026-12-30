import { writeFile, mkdir } from "node:fs/promises";
const RAW = "F:/dsh-lab/workspace/outputs/seismic-transfer/ATTR/shots/_raw/";
await mkdir(RAW, { recursive: true });
const task = await useTaskSpace("seismic-attr2");
const page = task.page("p1");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const logs = [];
const step = async (name, fn) => { try { const r = await fn(); logs.push({ name, ok: true, note: r === undefined ? '' : String(r).slice(0, 400) }); } catch (e) { logs.push({ name, ok: false, note: String(e.message || e).slice(0, 300) }); } };
async function waitCalc() { await page.waitForFunction(() => !A.loading, undefined, { timeout: 40000 }); await sleep(300); }
await page.cdp("Emulation.setDeviceMetricsOverride", { width: 1584, height: 990, deviceScaleFactor: 1, mobile: false });
await page.goto("http://127.0.0.1:8787/");
await page.evaluate(() => { window.__errs = []; window.addEventListener('error', (e) => window.__errs.push(String(e.message))); window.addEventListener('unhandledrejection', (e) => window.__errs.push('REJ ' + String(e.reason && e.reason.message || e.reason))); });
await page.waitForFunction(() => document.querySelectorAll(".block").length > 0 && document.querySelector("#loading").style.display === "none", undefined, { timeout: 30000 });
await sleep(400);
await page.click('#tabbar .tab[data-tab="attr"]');
await page.waitForFunction(() => document.querySelectorAll("#attrMethods .am-item").length === 11 && A.res && !A.loading, undefined, { timeout: 30000 });
await sleep(600);

await step('slow-out-of-order', async () => {
  // 让第一个 /api/attr/compute 慢 1.4 s，第二个立即返回；先切到帧 A 再立即切到帧 B，最终结果必须是 B
  await page.evaluate(() => {
    const of = window.fetch; window.__delayN = 1;
    window.fetch = function (u, o) {
      if (String(u).includes('/api/attr/compute') && window.__delayN > 0) { window.__delayN--; return new Promise((res) => setTimeout(() => res(of(u, o)), 1400)); }
      return of(u, o);
    };
  });
  await page.evaluate(() => { attrTogglePlay(false); attrSetFrame(attrFrameContaining(2000)); });
  await sleep(80);
  await page.evaluate(() => { attrSetFrame(attrFrameContaining(2600)); });
  await page.waitForFunction(() => !A.loading && A.res && A.res.frame && A.res.frame.start === 2550, undefined, { timeout: 20000 }).catch(() => { });
  await sleep(1600);
  const r = await page.evaluate(() => ({ frame: A.frameIdx, start: A.start, end: A.end, resFrame: A.res.frame, status: A.res.status, reqCount: A.reqCount, errs: window.__errs }));
  await page.evaluate(() => { window.fetch = window.__fetchOrig || window.fetch; });
  const expectStart = r.start;
  return JSON.stringify({ r, okResMatches: r.resFrame && r.resFrame.start === expectStart });
});

await step('offline-recovery', async () => {
  const before = await page.evaluate(() => ({ st: A.res.status, frame: A.frameIdx, start: A.start }));
  await page.evaluate(() => { window.__of2 = window.fetch; window.fetch = function (u, o) { if (String(u).includes('/api/attr/compute')) return Promise.reject(new TypeError('Failed to fetch (simulated offline)')); return window.__of2(u, o); }; });
  await page.evaluate(() => { attrSetFrame(attrFrameContaining(3000)); });
  await page.waitForFunction(() => !A.loading && A.error, undefined, { timeout: 10000 });
  const during = await page.evaluate(() => ({ error: A.error, loading: A.loading, oldResStillShown: A.res && A.res.frame, statusEl: (document.querySelector('#attrStatus') || {}).innerText }));
  await page.evaluate(() => { window.fetch = window.__of2; drawAttrStatus(); });
  await page.evaluate(() => { A.error = null; attrCompute('recover'); });
  await waitCalc();
  const after = await page.evaluate(() => ({ st: A.res.status, frame: A.frameIdx, start: A.start, resFrame: A.res.frame, error: A.error, loading: A.loading }));
  return JSON.stringify({ before, during, after });
});

await step('timings', async () => {
  // 冷/热耗时：同一请求重复两次（热命中）；另换一个未访问帧（冷）
  const r = await page.evaluate(async () => {
    const base = { source: 'real', method: 'complex', row: 93, channel: 'Z', start: 2000, end: 2200, params: {} };
    const call = async (start, end) => { const t = performance.now(); const res = await (await fetch('/api/attr/compute', { method: 'POST', headers: { 'X-Workbench-Request': 'v2', 'Content-Type': 'application/json' }, body: JSON.stringify(Object.assign({}, base, { start, end })) })).json(); return { ms: Math.round(performance.now() - t), cache: res.cache, srvMs: res.timingMs }; };
    const cold = await call(2710, 2910);
    const warm = await call(2710, 2910);
    const out = { cold, warm };
    for (const m of ['autocorr', 'spectrum', 'complex', 'ar', 'transform']) {
      const t = performance.now();
      const res = await (await fetch('/api/attr/compute', { method: 'POST', headers: { 'X-Workbench-Request': 'v2', 'Content-Type': 'application/json' }, body: JSON.stringify({ source: 'real', method: m, row: 93, channel: 'Z', start: 1850, end: 2050, params: {} }) })).json();
      out[m] = { ms: Math.round(performance.now() - t), srv: res.timingMs, cache: res.cache, status: res.status };
    }
    return out;
  });
  return JSON.stringify(r);
});

await step('playback-long', async () => {
  await page.evaluate(() => { document.querySelector('#attrMethods .am-item[data-mid="complex"]').click(); });
  await sleep(500); await waitCalc();
  await page.evaluate(() => { attrSetFrame(attrFrameContaining(1800)); });
  await waitCalc();
  await page.evaluate(() => { A.loop = true; const el = document.querySelector('#fbSpeed'); el.value = '4'; el.dispatchEvent(new Event('change', { bubbles: true })); if (!A.playing) document.querySelector('#fbPlay').click(); });
  const t0 = await page.evaluate(() => ({ req: A.reqCount, heap: performance.memory ? performance.memory.usedJSHeapSize : null, frame: A.frameIdx }));
  const samples = [];
  for (let i = 0; i < 10; i++) { await sleep(2000); samples.push(await page.evaluate(() => ({ req: A.reqCount, frame: A.frameIdx, loading: A.loading, heap: performance.memory ? performance.memory.usedJSHeapSize : null, logs: A.log.length }))); }
  await page.evaluate(() => { if (A.playing) document.querySelector('#fbPlay').click(); });
  await sleep(500);
  const t1 = await page.evaluate(() => ({ req: A.reqCount, heap: performance.memory ? performance.memory.usedJSHeapSize : null, frame: A.frameIdx, playing: A.playing, logs: A.log.length }));
  return JSON.stringify({ t0, samples, t1, reqDelta: t1.req - t0.req, heapMB: [t0.heap && Math.round(t0.heap / 1048576), t1.heap && Math.round(t1.heap / 1048576)] });
});

await step('prefetch-missing-note', async () => '未实现显式预取：播放按请求返回推进（慢请求期间跳过 tick，不堆积）。记录为剩余项。');

await step('other-tabs', async () => {
  const out = {};
  for (const tab of ['explore', 'train', 'threshold', 'env', 'accept']) {
    await page.evaluate((tab) => document.querySelector(`#tabbar .tab[data-tab="${tab}"]`).click(), tab);
    await sleep(700);
    out[tab] = await page.evaluate((tab) => { const v = document.querySelector('#view-' + tab); return { hidden: v ? v.hidden : null, textLen: v ? v.innerText.length : 0, errs: (window.__errs || []).length }; }, tab);
  }
  await page.evaluate(() => document.querySelector('#tabbar .tab[data-tab="attr"]').click());
  await sleep(500);
  return JSON.stringify(out);
});
const errs = await page.evaluate(() => window.__errs);
console.log(JSON.stringify({ logs, errs }, null, 1));
