import { writeFile, mkdir } from "node:fs/promises";
const RAW = "F:/dsh-lab/workspace/outputs/seismic-transfer/ATTR/shots/_raw/";
const EXP = "F:/dsh-lab/workspace/outputs/seismic-transfer/ATTR/exports/";
await mkdir(RAW, { recursive: true }); await mkdir(EXP, { recursive: true });
const task = await (async () => { try { return await useTaskSpace("seismic-attr2"); } catch (e) { return await createTaskSpace("seismic-attr2"); } })();
const page = task.page("p1");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function shot(name) {
  const r = await page.cdp("Page.captureScreenshot", { format: "png", clip: { x: 0, y: 0, width: 1584, height: 990, scale: 1 }, captureBeyondViewport: false });
  await writeFile(RAW + name, Buffer.from(r.data, "base64"));
}
async function waitCalc() { await page.waitForFunction(() => !A.loading && A.res, undefined, { timeout: 40000 }); await sleep(380); }
const logs = [];
const step = async (name, fn) => { try { const r = await fn(); logs.push({ name, ok: true, note: r === undefined ? '' : String(r).slice(0, 300) }); } catch (e) { logs.push({ name, ok: false, note: String(e.message || e).slice(0, 300) }); } };
await page.cdp("Emulation.setDeviceMetricsOverride", { width: 1584, height: 990, deviceScaleFactor: 1, mobile: false });
await page.goto("http://127.0.0.1:8787/");
await page.evaluate(() => { window.__errs = []; window.addEventListener('error', (e) => window.__errs.push(String(e.message))); window.addEventListener('unhandledrejection', (e) => window.__errs.push('REJ ' + String(e.reason && e.reason.message || e.reason))); });
await page.waitForFunction(() => document.querySelectorAll(".block").length > 0 && document.querySelector("#loading").style.display === "none", undefined, { timeout: 30000 });
await sleep(400);
await page.click('#tabbar .tab[data-tab="attr"]');
await page.waitForFunction(() => document.querySelectorAll("#attrMethods .am-item").length === 11 && A.res && !A.loading, undefined, { timeout: 30000 });
await sleep(700);

await step('meta', async () => page.evaluate(() => JSON.stringify({ alg: A.meta.algorithmVersion, syn: A.meta.dataVersion, mid: A.mid, idx: A.meta.index.n, hash: location.hash.slice(0, 120) })));

// 1) 悬停读数 + 图例显隐
await step('hover-tip', async () => {
  const box = await page.evaluate(() => { const c = document.querySelector('#attrChart'); const r = c.getBoundingClientRect(); const g = (A.lineGeoms || [])[0]; return g ? { x: r.left + g.L + g.pw * 0.5, y: r.top + g.T + g.ph * 0.5 } : null; });
  if (!box) return 'no line geom';
  await page.mouse.move(box.x, box.y); await sleep(300);
  const t = await page.evaluate(() => { const el = document.querySelector('#attrChartTip'); return { hidden: el.hidden, text: el.innerText.replace(/\s+/g, ' ').slice(0, 160) }; });
  await shot('b2_01_hover_tip_1440.png');
  return JSON.stringify(t);
});
await step('legend-toggle', async () => {
  const r = await page.evaluate(() => {
    const lh = (A.legendHits || [])[0]; if (!lh) return 'no legend hit';
    const cv = document.querySelector('#attrChart').getBoundingClientRect();
    return { x: cv.left + (lh.x0 + lh.x1) / 2, y: cv.top + (lh.y0 + lh.y1) / 2, key: lh.key };
  });
  if (typeof r === 'string') return r;
  await page.mouse.click(r.x, r.y); await sleep(300);
  const off = await page.evaluate((k) => A.hidSeries.has(k), r.key);
  await shot('b2_02_legend_off_1440.png');
  await page.mouse.click(r.x, r.y); await sleep(250);
  const on = await page.evaluate((k) => A.hidSeries.has(k), r.key);
  return JSON.stringify({ key: r.key, off, backOn: !on });
});

// 2) 固定坐标
await step('axis-fix', async () => {
  await page.evaluate(() => document.querySelector('#attrMethods .am-item[data-mid="autocorr"]').click()); await sleep(400); await waitCalc();
  await page.evaluate(() => document.querySelector('#fbAxis').click()); await sleep(250);
  await page.evaluate(() => attrSetFrame(attrFrameContaining(2000))); await waitCalc();
  const a = await page.evaluate(() => JSON.stringify(A._axis && A._axis.d));
  await page.evaluate(() => attrSetFrame(attrFrameContaining(2600))); await waitCalc();
  const b = await page.evaluate(() => JSON.stringify(A._axis && A._axis.d));
  await page.evaluate(() => document.querySelector('#fbAxisReset').click()); await sleep(250);
  const c = await page.evaluate(() => JSON.stringify(A._axis && A._axis.d));
  await page.evaluate(() => { if (A.axisFix) document.querySelector('#fbAxis').click(); }); await sleep(150);
  return JSON.stringify({ sameAxis: a === b, before: JSON.parse(a || '{}'), resetDiff: c !== b });
});

// 3) 通道对比
await step('channel-compare', async () => {
  await page.evaluate(() => document.querySelector('#attrMethods .am-item[data-mid="complex"]').click()); await sleep(450); await waitCalc();
  await page.evaluate(() => attrSetFrame(attrFrameContaining(2000))); await waitCalc();
  await page.evaluate(() => document.querySelector('#attrCmpChBtns button[data-ch="N"]').click()); await sleep(400); await waitCalc();
  await page.evaluate(() => document.querySelector('#attrCmpChBtns button[data-ch="E"]').click()); await sleep(400); await waitCalc();
  const r = await page.evaluate(() => ({ cmp: Object.keys(A.cmpRes || {}), N: A.cmpRes && A.cmpRes.N && A.cmpRes.N.status, E: A.cmpRes && A.cmpRes.E && A.cmpRes.E.status, nValid: A.cmpRes && A.cmpRes.N && A.cmpRes.N.metrics && A.cmpRes.N.metrics.valid_ratio, curValid: A.res.metrics.valid_ratio, tableText: (document.querySelector('.ap-metrics') || {}).innerText && [...document.querySelectorAll('.ap-metrics')].map((t) => t.innerText.split('\n')[0]).join(' | ').slice(0, 120) }));
  await shot('b2_03_channel_compare_1440.png');
  return JSON.stringify(r);
});

// 4) SNR 色带拖动
await step('snr-drag-band', async () => {
  await page.evaluate(() => document.querySelector('#attrMethods .am-item[data-mid="snr"]').click()); await sleep(450); await waitCalc();
  const before = await page.evaluate(() => ({ db: A.res.metrics.snr_db, sig: A.res.metrics.sig_window, noise: A.res.metrics.noise_window, mode: A.res.metrics.mode, pr: A.res.metrics.power_ratio }));
  const g = await page.evaluate(() => { const cv = document.querySelector('#attrWave'); const r = cv.getBoundingClientRect(); const bg = (A.snrBandGeom || []).find((b) => b.key === 'signal'); return bg ? { x: r.left + bg.xb, y: r.top + r.height * 0.5 } : null; });
  if (!g) return 'no band geom';
  await page.mouse.move(g.x, g.y); await sleep(200);
  await page.mouse.down(); await sleep(100);
  await page.mouse.move(g.x + 40, g.y, { steps: 6 }); await sleep(150);
  const mid = await page.evaluate(() => ({ mode: A.params.mode, s1: A.params.m_sig1, drag: !!A.dragBand }));
  await shot('b2_04_snr_drag_1440.png');
  await page.mouse.up(); await sleep(400); await waitCalc();
  const after = await page.evaluate(() => ({ db: A.res.metrics.snr_db, sig: A.res.metrics.sig_window, mode: A.res.metrics.mode, pr: A.res.metrics.power_ratio, status: A.res.status, p: { m_sig0: A.params.m_sig0, m_sig1: A.params.m_sig1 } }));
  await shot('b2_05_snr_after_drag_1440.png');
  // 复位默认（auto）
  await page.evaluate(() => document.querySelector('#apReset').click()); await sleep(350); await waitCalc();
  return JSON.stringify({ before, mid, after, restored: await page.evaluate(() => A.params.mode + ':' + A.res.metrics.mode + ':' + A.res.metrics.snr_db) });
});

// 5) 自定义帧宽/步长
await step('custom-frame', async () => {
  await page.evaluate(() => document.querySelector('#attrMethods .am-item[data-mid="autocorr"]').click()); await sleep(400); await waitCalc();
  await page.evaluate(() => { document.querySelector('#fbW').value = 3; document.querySelector('#fbS').value = 1; document.querySelector('#fbApply').click(); });
  await sleep(600); await waitCalc();
  const a = await page.evaluate(() => ({ grid: A.grid && { w: A.grid.width, s: A.grid.step }, frames: A.frames.length, cur: [A.start, A.end], custom: A.customGrid }));
  await page.evaluate(() => document.querySelector('#fbDefault').click()); await sleep(600); await waitCalc();
  const b = await page.evaluate(() => ({ grid: A.grid && { w: A.grid.width, s: A.grid.step }, frames: A.frames.length, custom: A.customGrid }));
  return JSON.stringify({ a, b });
});

// 6) 参数扫描按序播放
await step('scan-play', async () => {
  await page.evaluate(() => document.querySelector('#attrMethods .am-item[data-mid="ar"]').click()); await sleep(450); await waitCalc();
  await page.evaluate(() => { const el = document.querySelector('#apScanParam'); el.value = 'order'; el.dispatchEvent(new Event('change', { bubbles: true })); });
  await page.evaluate(() => document.querySelector('#apScanRun').click());
  await page.waitForFunction(() => A.scan && A.scan.results && A.scan.results.length >= 3, undefined, { timeout: 30000 });
  await page.evaluate(() => document.querySelector('#apScanPlay').click());
  await sleep(900);
  const mid = await page.evaluate(() => ({ playing: A.scanPlaying, order: A.params.order }));
  await sleep(5200);
  const fin = await page.evaluate(() => ({ playing: A.scanPlaying, order: A.params.order, vals: A.scan.values, timer: !!A.scanTimer }));
  await page.evaluate(() => document.querySelector('#apReset').click()); await sleep(350); await waitCalc();
  return JSON.stringify({ mid, fin });
});

// 7) 合成：AVO 摆动道集 + 角度范围 + 衰减波形/理论
await page.evaluate(() => document.querySelector('#attrSourceBtns button[data-src="synthetic"]').click()); await sleep(500); await waitCalc();
await step('synth-avo', async () => {
  await page.evaluate(() => document.querySelector('#attrMethods .am-item[data-mid="avo"]').click()); await sleep(450); await waitCalc();
  const a = await page.evaluate(() => ({ st: A.res.status, types: A.res.panels.map((p) => p.type + ':' + p.id), pick: A.res.panels[0].pickIndex, hl: A.res.panels[0].highlight, A: A.res.metrics.intercept, B: A.res.metrics.gradient }));
  await shot('b2_06_avo_wiggle_1440.png');
  await page.evaluate(() => { const el = document.querySelector('#attrParams [data-pk="ang_hi"][data-pt="num"]'); el.value = 10; el.dispatchEvent(new Event('change', { bubbles: true })); });
  await sleep(350); await waitCalc();
  const b = await page.evaluate(() => ({ st: A.res.status, n: A.res.metrics.n_used, note: (A.res.notes || [''])[0].slice(0, 90) }));
  await page.evaluate(() => document.querySelector('#apReset').click()); await sleep(300); await waitCalc();
  return JSON.stringify({ a, b });
});
await step('synth-attenuation', async () => {
  await page.evaluate(() => document.querySelector('#attrMethods .am-item[data-mid="attenuation"]').click()); await sleep(450); await waitCalc();
  const a = await page.evaluate(() => ({ st: A.res.status, panels: A.res.panels.map((p) => p.type + ':' + p.id), src: A.res.metrics.src, q: A.res.metrics.q, qt: A.res.metrics.q_theory, qw: A.res.metrics.q_wave, diff: A.res.metrics.q_wave_minus_theory, r2: A.res.metrics.r2, n: A.res.metrics.n_valid }));
  await shot('b2_07_attenuation_waves_1440.png');
  await page.evaluate(() => { const el = document.querySelector('#attrParams [data-pk="src"]'); el.value = 'theory'; el.dispatchEvent(new Event('change', { bubbles: true })); });
  await sleep(350); await waitCalc();
  const b = await page.evaluate(() => ({ src: A.res.metrics.src, q: A.res.metrics.q, n: A.res.metrics.n_valid, panels: A.res.panels.map((p) => p.id) }));
  await page.evaluate(() => document.querySelector('#apReset').click()); await sleep(300); await waitCalc();
  return JSON.stringify({ a, b });
});
await step('real-attenuation-insufficient', async () => {
  await page.evaluate(() => document.querySelector('#attrSourceBtns button[data-src="real"]').click()); await sleep(450); await waitCalc();
  await page.evaluate(() => document.querySelector('#attrMethods .am-item[data-mid="attenuation"]').click()); await sleep(450); await waitCalc();
  return await page.evaluate(() => A.res.status + ' | ' + (A.res.notes || [''])[0].slice(0, 80));
});

// 8) URL 状态恢复（深链）
await step('url-deeplink', async () => {
  await page.evaluate(() => attrOpenRow(93)); await sleep(500); await waitCalc();
  await page.evaluate(() => document.querySelector('#attrMethods .am-item[data-mid="complex"]').click()); await sleep(450); await waitCalc();
  await page.evaluate(() => attrSetFrame(attrFrameContaining(2000))); await waitCalc();
  await page.evaluate(() => document.querySelector('#fbLock').click()); await sleep(300); await waitCalc();
  await page.evaluate(() => attrSetFrame(attrFrameContaining(2050))); await waitCalc();
  await page.evaluate(() => { const el = document.querySelector('#fbCompare'); el.value = 'diff'; el.dispatchEvent(new Event('change', { bubbles: true })); }); await sleep(400);
  await page.evaluate(() => { const el = document.querySelector('#attrParams [data-pk="mask_thr"][data-pt="num"]'); el.value = 0.1; el.dispatchEvent(new Event('change', { bubbles: true })); }); await sleep(350); await waitCalc();
  const st = await page.evaluate(() => ({ mid: A.mid, frame: A.frameIdx, start: A.start, end: A.end, mask: A.params.mask_thr, ref: A.refLock && A.refLock.frame, cmp: A.compare, hash: location.hash.length }));
  const url = await page.evaluate(() => attrStateUrl());
  // 新开页面恢复
  const p2 = await page.constructor;
  await page.goto(url);
  await page.waitForFunction(() => document.querySelector("#attrMethods .am-item") && A.init && A.res && !A.loading, undefined, { timeout: 30000 });
  await sleep(600);
  await page.evaluate(() => document.querySelectorAll('#tabbar .tab').forEach((b) => { if (b.dataset.tab === 'attr') b.click(); }));
  await sleep(900);
  const st2 = await page.evaluate(() => ({ mid: A.mid, frame: A.frameIdx, start: A.start, end: A.end, mask: A.params.mask_thr, ref: A.refLock && A.refLock.frame, refRes: !!(A.refLock && A.refLock.res), cmp: A.compare, st: A.res && A.res.status }));
  await shot('b2_08_deeplink_restore_1440.png');
  return JSON.stringify({ before: st, after: st2, urlLen: url.length });
});
await step('csv-export', async () => {
  const p = page.waitForEvent('download', { timeout: 20000 });
  await page.evaluate(() => document.querySelector('#attrExp_csv').click());
  const d = await p; const fn = d.suggestedFilename ? d.suggestedFilename() : 'attr.csv';
  await d.saveAs(EXP + fn.split('/').pop());
  return fn;
});
const errs = await page.evaluate(() => window.__errs);
console.log(JSON.stringify({ logs, errs }, null, 1));


