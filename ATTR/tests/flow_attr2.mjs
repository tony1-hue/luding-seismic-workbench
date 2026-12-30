import { writeFile, mkdir } from "node:fs/promises";
const RAW = "F:/dsh-lab/workspace/outputs/seismic-transfer/ATTR/shots/_raw/";
const EXP = "F:/dsh-lab/workspace/outputs/seismic-transfer/ATTR/exports/";
await mkdir(RAW, { recursive: true }); await mkdir(EXP, { recursive: true });
const task = await useTaskSpace("seismic-attr");
const page = task.page("p1");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function shot(name, w = 1440, h = 900) {
  const r = await page.cdp("Page.captureScreenshot", { format: "png", clip: { x: 0, y: 0, width: Math.round(w * 1.1), height: Math.round(h * 1.1), scale: 1 }, captureBeyondViewport: false });
  await writeFile(RAW + name, Buffer.from(r.data, "base64"));
}
async function waitCalc() { await page.waitForFunction(() => !A.loading && A.res, undefined, { timeout: 30000 }); await sleep(300); }
const logs = [];
const step = async (name, fn) => { try { const r = await fn(); logs.push({ name, ok: true, note: r === undefined ? '' : String(r).slice(0, 260) }); } catch (e) { logs.push({ name, ok: false, note: String(e.message || e).slice(0, 260) }); } };
await page.cdp("Emulation.setDeviceMetricsOverride", { width: 1584, height: 990, deviceScaleFactor: 1, mobile: false });
await page.goto("http://127.0.0.1:8791/");
await page.waitForFunction(() => document.querySelectorAll(".block").length > 0 && document.querySelector("#loading").style.display === "none", undefined, { timeout: 30000 });
await sleep(400);
await page.click('#tabbar .tab[data-tab="attr"]');
await page.waitForFunction(() => document.querySelectorAll("#attrMethods .am-item").length === 11 && A.res && !A.loading, undefined, { timeout: 30000 });
await sleep(600);

await step('badges', async () => page.evaluate(() => [...document.querySelectorAll('#attrMethods .am-item')].map((b) => b.innerText.replace(/\s+/g, ' ')).join(' | ')));

await step('search-cn', async () => {
  await page.evaluate(() => { document.querySelector('#attrQ').value = '查找 Z 分量 P 相信噪比低于 5 dB 的漏拾窗'; document.querySelector('#attrSearchBtn').click(); });
  await page.waitForFunction(() => A.search.res && A.search.res.total !== undefined, undefined, { timeout: 20000 });
  await sleep(300);
  const r = await page.evaluate(() => ({ total: A.search.res.total, cond: A.search.res.conditions, first: A.search.res.hits[0] && { row: A.search.res.hits[0].row, db: A.search.res.hits[0].metrics.snr_db, station: A.search.res.hits[0].station }, notes: A.search.res.notes }));
  await shot('attr_05_search_1440.png');
  await page.evaluate(() => document.querySelector('#attrSearchRes .as-item').click());
  await sleep(800); await waitCalc();
  return JSON.stringify({ r, after: await page.evaluate(() => ({ row: A.row, st: A.res.status, ch: A.channel, pair: A.res.wave.wave3 ? A.res.wave.wave3.channels.length : 0 })) });
});
await step('search-bg-over', async () => {
  await page.evaluate(() => { document.querySelector('#attrQ').value = '背景 超阈'; document.querySelector('#attrSearchBtn').click(); });
  await page.waitForFunction(() => A.search.res && A.search.res.total === 6, undefined, { timeout: 20000 });
  return await page.evaluate(() => JSON.stringify({ total: A.search.res.total, rows: A.search.res.hits.map((h) => h.row) }));
});
await step('search-empty', async () => {
  await page.evaluate(() => { document.querySelector('#attrQ').value = 'Z 相 SNR 低于 -50 dB 的超阈'; document.querySelector('#attrSearchBtn').click(); });
  await sleep(600);
  return await page.evaluate(() => JSON.stringify({ total: A.search.res.total, html: document.querySelector('#attrSearchRes').innerText.slice(0, 80) }));
});
// 回到默认行 93
await page.evaluate(() => attrOpenRow(93)); await sleep(600); await waitCalc();

await step('wave-click-window', async () => {
  const box = await page.evaluate(() => { const r = document.querySelector('#attrWave').getBoundingClientRect(); return { x: r.left, y: r.top, w: r.width, h: r.height }; });
  // 点击波形 1/3 处 → 跳到对应帧
  await page.mouse.click(box.x + box.w * 0.34, box.y + box.h * 0.5);
  await sleep(500); await waitCalc();
  const a = await page.evaluate(() => ({ idx: A.frameIdx, start: A.start, end: A.end }));
  // 框选缩放
  await page.mouse.move(box.x + box.w * 0.25, box.y + box.h * 0.5); await page.mouse.down();
  await page.mouse.move(box.x + box.w * 0.55, box.y + box.h * 0.5, { steps: 5 }); await page.mouse.up();
  await sleep(300);
  const z = await page.evaluate(() => A.waveZoom && A.waveZoom.map((v) => Math.round(v)));
  // 双击复位
  await page.mouse.dblclick(box.x + box.w * 0.4, box.y + box.h * 0.5);
  await sleep(300);
  const z2 = await page.evaluate(() => A.waveZoom);
  await page.mouse.move(box.x + box.w * 0.4, box.y + box.h * 0.5); await sleep(200);
  const tip = await page.evaluate(() => { const t = document.querySelector('#attrWaveTip'); return t.hidden ? 'hidden' : t.innerText.replace(/\n/g, ' | ').slice(0, 120); });
  await shot('attr_07_wave_zoom_tip_1440.png');
  return JSON.stringify({ a, z, z2, tip });
});

await step('export-csv-html-png', async () => {
  const got = [];
  for (const k of ['csv', 'png', 'html']) {
    try {
      const p = page.waitForEvent('download', { timeout: 15000 });
      await page.evaluate((k) => document.querySelector('#attrExp_' + k).click(), k);
      const d = await p; const fn = d.suggestedFilename ? d.suggestedFilename() : ('dl_' + k);
      await d.saveAs(EXP + (fn.split('/').pop().split('\\').pop()));
      got.push(k + ':' + fn);
    } catch (e) { got.push(k + ':ERR ' + String(e.message).slice(0, 60)); }
  }
  return got.join(' ');
});

await step('snr-manual-synthetic', async () => {
  await page.evaluate(() => document.querySelector('#attrSourceBtns button[data-src="synthetic"]').click()); await sleep(400); await waitCalc();
  await page.evaluate(() => document.querySelector('#attrMethods .am-item[data-mid="snr"]').click()); await sleep(400); await waitCalc();
  const set = async (pk, val) => { await page.evaluate(({ pk, val }) => { const el = document.querySelector(`#attrParams [data-pk="${pk}"][data-pt="num"]`) || document.querySelector(`#attrParams [data-pk="${pk}"]`); if (el.type === 'checkbox') { el.checked = !!val; } else if (el.tagName === 'SELECT') { el.value = val; } else { el.value = val; } el.dispatchEvent(new Event('change', { bubbles: true })); }, { pk, val }); await sleep(250); await waitCalc(); };
  await set('mode', 'manual'); await set('m_noise0', 1.0); await set('m_noise1', 2.0); await set('m_sig0', 3.0); await set('m_sig1', 4.0);
  const m = await page.evaluate(() => ({ mode: A.params.mode, db: A.res.metrics.snr_db, st: A.res.status, w: A.res.metrics.sig_window, nw: A.res.metrics.noise_window }));
  await page.evaluate(() => document.querySelector('#apReset').click()); await sleep(300); await waitCalc();
  return JSON.stringify(m);
});

await step('coherence-click', async () => {
  await page.evaluate(() => document.querySelector('#attrMethods .am-item[data-mid="coherence"]').click()); await sleep(450); await waitCalc();
  const before = await page.evaluate(() => ({ il: A.params.il, xl: A.params.xl, coh: A.res.metrics.coh_center }));
  await page.evaluate(() => attrSetFrame(attrFrameContaining(250))); await waitCalc();
  const g = await page.evaluate(() => { const gg = (A.panelGeom || []).find((x) => x.id === 'slice'); const r = document.querySelector('#attrChart').getBoundingClientRect(); return gg ? { x: r.left + gg.L + gg.pw * (4 / 7) + 2, y: r.top + gg.T + gg.ph * (4 / 7) + 2 } : null; });
  if (g) { await page.mouse.click(g.x, g.y); await sleep(500); await waitCalc(); }
  const after = await page.evaluate(() => ({ il: A.params.il, xl: A.params.xl, coh: A.res.metrics.coh_center, slice: A.res.metrics.center_sample }));
  await shot('attr_08_coherence_click_1440.png');
  return JSON.stringify({ before, g: !!g, after });
});

await step('stft-click', async () => {
  await page.evaluate(() => document.querySelector('#attrMethods .am-item[data-mid="transform"]').click()); await sleep(450); await waitCalc();
  const before = await page.evaluate(() => ({ tsel: A.params.t_sel, t: A.res.metrics.t_sel }));
  const g = await page.evaluate(() => { const gg = (A.panelGeom || []).find((x) => x.id === 'stft'); const r = document.querySelector('#attrChart').getBoundingClientRect(); return gg ? { x: r.left + gg.L + gg.pw * 0.25, y: r.top + gg.T + gg.ph * 0.5 } : null; });
  if (g) { await page.mouse.click(g.x, g.y); await sleep(500); await waitCalc(); }
  const after = await page.evaluate(() => ({ tsel: A.params.t_sel, t: A.res.metrics.t_sel }));
  await shot('attr_09_stft_click_1440.png');
  return JSON.stringify({ before, g: !!g, after });
});

await step('deconv-synth-peaks', async () => {
  await page.evaluate(() => document.querySelector('#attrSubTabs button[data-sub="deconv"]').click()); await sleep(450); await waitCalc();
  const r = await page.evaluate(() => ({ st: A.res.status, frame: [A.start, A.end], frames: A.frames.length, peaks: A.res.metrics.peaks && A.res.metrics.peaks.slice(0, 3), recon: A.res.metrics.recon_err_rms, panels: A.res.panels.map((p) => p.id) }));
  await shot('attr_10_deconv_synth_1440.png');
  // 改 reg 参数（0.01 → 0.001）
  await page.evaluate(() => { const el = document.querySelector('#attrParams [data-pk="reg"][data-pt="num"]'); el.value = 0.001; el.dispatchEvent(new Event('change', { bubbles: true })); });
  await sleep(300); await waitCalc();
  const r2 = await page.evaluate(() => ({ reg: A.params.reg, peaks: A.res.metrics.peaks && A.res.metrics.peaks.slice(0, 2), recon: A.res.metrics.recon_err_rms, peak200: A.res.metrics.peaks && A.res.metrics.peaks.find((p) => p.index_in_frame === 200) }));
  await page.evaluate(() => document.querySelector('#apReset').click()); await sleep(300); await waitCalc();
  return JSON.stringify({ r, r2 });
});

// 1280 & 1920
await step('sizes', async () => {
  await page.evaluate(() => document.querySelector('#attrSourceBtns button[data-src="real"]').click()); await sleep(400); await waitCalc();
  await page.evaluate(() => attrOpenRow(93)); await sleep(500); await waitCalc();
  await page.evaluate(() => document.querySelector('#attrMethods .am-item[data-mid="complex"]').click()); await sleep(400); await waitCalc();
  await page.evaluate(() => attrSetFrame(attrFrameContaining(2000))); await waitCalc();
  await page.cdp('Emulation.setDeviceMetricsOverride', { width: 1408, height: 792, deviceScaleFactor: 1, mobile: false }); await sleep(400);
  await page.evaluate(() => { drawAttrWave(); drawAttrChart(); }); await sleep(300);
  await shot('attr_11_complex_1280.png', 1280, 720);
  const m1280 = await page.evaluate(() => ({ iw: innerWidth, docW: document.documentElement.scrollWidth, rightVisible: !!document.querySelector('.attr-right').offsetParent }));
  await page.cdp('Emulation.setDeviceMetricsOverride', { width: 2112, height: 1188, deviceScaleFactor: 1, mobile: false }); await sleep(400);
  await page.evaluate(() => { drawAttrWave(); drawAttrChart(); }); await sleep(300);
  await shot('attr_12_complex_1920.png', 1920, 1080);
  const m1920 = await page.evaluate(() => ({ iw: innerWidth, docW: document.documentElement.scrollWidth }));
  await page.cdp('Emulation.setDeviceMetricsOverride', { width: 1584, height: 990, deviceScaleFactor: 1, mobile: false }); await sleep(300);
  await page.evaluate(() => { drawAttrWave(); drawAttrChart(); });
  return JSON.stringify({ m1280, m1920 });
});
const errs = await page.evaluate(() => window.__errs);
console.log(JSON.stringify({ logs, errs }, null, 1));
