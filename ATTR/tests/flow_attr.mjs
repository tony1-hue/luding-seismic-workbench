import { writeFile, mkdir } from "node:fs/promises";
const RAW = "F:/dsh-lab/workspace/outputs/seismic-transfer/ATTR/shots/_raw/";
await mkdir(RAW, { recursive: true });
const task = await useTaskSpace("seismic-attr");
const page = task.page("p1");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function shot(name, w = 1440, h = 900) {
  const r = await page.cdp("Page.captureScreenshot", { format: "png", clip: { x: 0, y: 0, width: Math.round(w * 1.1), height: Math.round(h * 1.1), scale: 1 }, captureBeyondViewport: false });
  await writeFile(RAW + name, Buffer.from(r.data, "base64"));
}
async function waitCalc(timeout = 30000) {
  await page.waitForFunction(() => !A.loading && A.res, undefined, { timeout });
  await sleep(350);
}
const logs = [];
async function step(name, fn) {
  try { const r = await fn(); logs.push({ name, ok: true, note: r === undefined ? '' : String(r).slice(0, 240) }); }
  catch (e) { logs.push({ name, ok: false, note: String(e.message || e).slice(0, 240) }); }
}
await page.cdp("Emulation.setDeviceMetricsOverride", { width: 1584, height: 990, deviceScaleFactor: 1, mobile: false });
await page.goto("http://127.0.0.1:8791/");
await page.waitForFunction(() => document.querySelectorAll(".block").length > 0 && document.querySelector("#loading").style.display === "none", undefined, { timeout: 30000 });
await sleep(500);
await page.click('#tabbar .tab[data-tab="attr"]');
await page.waitForFunction(() => document.querySelectorAll("#attrMethods .am-item").length === 11 && A.res && !A.loading, undefined, { timeout: 30000 });
await sleep(600);

const state = () => page.evaluate(() => ({ mid: A.mid, source: A.source, status: A.res && A.res.status, panels: A.res && A.res.panels.map((p) => p.type + ':' + (p.id || '')).join(','), frame: [A.frameIdx + 1, A.frames.length], start: A.start, end: A.end, calc: A.calcMs, err: A.error, params: A.params, lock: !!A.refLock, cmp: A.compare, cards: (document.querySelector(".ap-metrics") || {}).innerText ? 'y' : 'n' }));
const names = { autocorr: '01_autocorr', spectrum: '02_spectrum', amplitude: '03_amplitude', complex: '04_complex', snr: '05_snr', resolution: '06_resolution', ar: '07_ar', attenuation: '08_attenuation', coherence: '09_coherence', avo: '10_avo', transform: '11_transform' };

// ---- 真实数据：8 个可用方法 + 3 个缺条件提示 ----
for (const mid of ['autocorr', 'spectrum', 'amplitude', 'complex', 'snr', 'resolution', 'ar', 'attenuation', 'coherence', 'avo', 'transform']) {
  await step('real-' + mid, async () => {
    await page.evaluate((mid) => document.querySelector(`#attrMethods .am-item[data-mid="${mid}"]`).click(), mid);
    await sleep(500); await waitCalc();
    const s = await state();
    if (mid === 'autocorr') {
      // 跳到含 P 的帧
      await page.evaluate(() => attrSetFrame(attrFrameContaining(2000)));
      await waitCalc();
    }
    await shot(`attr_m_${names[mid]}_real_1440.png`);
    return JSON.stringify({ st: s.status, panels: s.panels, frame: s.frame });
  });
}
// 真实数据下缺条件方法的方法列表徽标 + 文本
const realBadges = await page.evaluate(() => [...document.querySelectorAll('#attrMethods .am-item')].map((b) => b.innerText.replace(/\s+/g, ' ')));
logs.push({ name: 'method-badges-real', ok: true, note: realBadges.join(' | ').slice(0, 400) });

// ---- 切换合成实验：11 方法全部可用 ----
await page.evaluate(() => document.querySelector('#attrSourceBtns button[data-src="synthetic"]').click());
await sleep(500); await waitCalc();
logs.push({ name: 'source-synthetic', ok: true, note: JSON.stringify(await state()) });
for (const mid of ['autocorr', 'spectrum', 'amplitude', 'complex', 'snr', 'resolution', 'ar', 'attenuation', 'coherence', 'avo']) {
  await step('synth-' + mid, async () => {
    await page.evaluate((mid) => document.querySelector(`#attrMethods .am-item[data-mid="${mid}"]`).click(), mid);
    await sleep(450); await waitCalc();
    const s = await state();
    if (['attenuation', 'coherence', 'avo', 'ar', 'complex'].includes(mid)) await shot(`attr_m_${names[mid]}_synth_1440.png`);
    return JSON.stringify({ st: s.status, panels: s.panels, frame: s.frame });
  });
}
// transform 两个子页（合成）
await step('synth-transform-stft', async () => {
  await page.evaluate(() => document.querySelector('#attrMethods .am-item[data-mid="transform"]').click());
  await sleep(450); await waitCalc();
  await shot('attr_m_11_transform_stft_synth_1440.png');
  return JSON.stringify(await state());
});
await step('synth-transform-deconv', async () => {
  await page.evaluate(() => document.querySelector('#attrSubTabs button[data-sub="deconv"]').click());
  await sleep(450); await waitCalc();
  const s = await state();
  await shot('attr_m_11_transform_deconv_synth_1440.png');
  return JSON.stringify({ st: s.status, panels: s.panels, params: s.params });
});

// ---- 交互：参数变化 → 恢复默认（对若干方法） ----
async function setParam(pk, val) {
  await page.evaluate(({ pk, val }) => {
    const el = document.querySelector(`#attrParams [data-pk="${pk}"][data-pt="num"]`) || document.querySelector(`#attrParams [data-pk="${pk}"][data-pt="range"]`) || document.querySelector(`#attrParams [data-pk="${pk}"]`);
    if (!el) throw new Error('no param ' + pk);
    if (el.type === 'checkbox') { el.checked = !!val; el.dispatchEvent(new Event('change', { bubbles: true })); return; }
    el.value = val; el.dispatchEvent(new Event('change', { bubbles: true }));
  }, { pk, val });
  await sleep(300); await waitCalc();
}
await step('param-change-autocorr', async () => {
  await page.evaluate(() => document.querySelector('#attrMethods .am-item[data-mid="autocorr"]').click()); await sleep(400); await waitCalc();
  const before = await page.evaluate(() => A.res.metrics.half_lag_s);
  await setParam('max_lag_s', 0.5);
  const after = await page.evaluate(() => ({ p: A.params.max_lag_s, half: A.res.metrics.half_lag_s, c: A.res.cache }));
  await page.evaluate(() => document.querySelector('#apReset').click()); await sleep(400); await waitCalc();
  const back = await page.evaluate(() => A.params.max_lag_s);
  return JSON.stringify({ before, after, back });
});
await step('param-change-ar-order', async () => {
  await page.evaluate(() => document.querySelector('#attrMethods .am-item[data-mid="ar"]').click()); await sleep(400); await waitCalc();
  await setParam('order', 12);
  const a = await page.evaluate(() => ({ o: A.params.order, m: A.res.metrics.val_resid_rms, rms: A.res.metrics.fit_resid_rms, pole: A.res.metrics.max_pole, st: A.res.status }));
  await page.evaluate(() => document.querySelector('#apReset').click()); await sleep(400); await waitCalc();
  return JSON.stringify(a);
});
await step('param-change-attenuation-band', async () => {
  await page.evaluate(() => document.querySelector('#attrMethods .am-item[data-mid="attenuation"]').click()); await sleep(400); await waitCalc();
  const b = await page.evaluate(() => ({ q: A.res.metrics.q, r2: A.res.metrics.r2, n: A.res.metrics.n_valid }));
  await setParam('band_hi', 20);
  const c = await page.evaluate(() => ({ q: A.res.metrics.q, r2: A.res.metrics.r2, n: A.res.metrics.n_valid, st: A.res.status, notes: (A.res.notes || [])[0] }));
  await page.evaluate(() => document.querySelector('#apReset').click()); await sleep(400); await waitCalc();
  return JSON.stringify({ b, c });
});
await step('param-change-snr-window', async () => {
  // 合成：snr 两窗 1s，手动模式可算
  await page.evaluate(() => document.querySelector('#attrMethods .am-item[data-mid="snr"]').click()); await sleep(400); await waitCalc();
  await setParam('mode', 'manual');
  await setParam('sig_s', 0.5);
  const m = await page.evaluate(() => ({ mode: A.params.mode, db: A.res.metrics.snr_db, st: A.res.status, w: A.res.metrics.sig_window }));
  await page.evaluate(() => document.querySelector('#apReset').click()); await sleep(400); await waitCalc();
  return JSON.stringify(m);
});
await step('param-scan-autocorr', async () => {
  await page.evaluate(() => document.querySelector('#attrMethods .am-item[data-mid="autocorr"]').click()); await sleep(400); await waitCalc();
  await page.evaluate(() => document.querySelector('#apScanParam').value = 'max_lag_s');
  await page.evaluate(() => document.querySelector('#apScanRun').click());
  await page.waitForFunction(() => A.scan && A.scan.results && A.scan.results.length >= 2, undefined, { timeout: 30000 });
  await sleep(400);
  const r = await page.evaluate(() => ({ vals: A.scan.values, metric: A.scan.metric, res: A.scan.results.map((x) => [x.value, (x.metrics || {})[A.scan.metric] || null]) }));
  // 点击曲线上一个点
  const clicked = await page.evaluate(() => { const cv = document.querySelector('#apScanCv'); if (!cv || !A.scan._pts) return null; return A.scan._pts.length; });
  return JSON.stringify({ r, clicked });
});

// ---- 真实数据：帧对比 + 参考锁定 + 差值 + 播放/暂停 + 跳帧 ----
await page.evaluate(() => document.querySelector('#attrSourceBtns button[data-src="real"]').click());
await sleep(500); await waitCalc();
await step('frame-flow-real-autocorr', async () => {
  await page.evaluate(() => document.querySelector('#attrMethods .am-item[data-mid="autocorr"]').click()); await sleep(450); await waitCalc();
  await page.evaluate(() => attrSetFrame(attrFrameContaining(2000))); await waitCalc();
  const f0 = await page.evaluate(() => A.frameIdx);
  await shot('attr_02_ref_lock_overlay_1440.png');
  await page.evaluate(() => document.querySelector('#fbLock').click()); await sleep(400); await waitCalc();
  await page.evaluate(() => attrSetFrame(attrFrameContaining(2050))); await waitCalc();
  await sleep(300);
  const s1 = await page.evaluate(() => ({ idx: A.frameIdx, ref: A.refLock && A.refLock.frame, refRes: !!(A.refLock && A.refLock.res), cmp: A.compare }));
  await shot('attr_02_ref_lock_overlay_1440.png');
  // 差值
  await page.evaluate(() => { const el = document.querySelector('#fbCompare'); el.value = 'diff'; el.dispatchEvent(new Event('change', { bubbles: true })); });
  await sleep(500);
  await shot('attr_03_compare_diff_1440.png');
  await page.evaluate(() => { const el = document.querySelector('#fbCompare'); el.value = 'side'; el.dispatchEvent(new Event('change', { bubbles: true })); });
  await sleep(500);
  await shot('attr_04_compare_side_1440.png');
  await page.evaluate(() => { const el = document.querySelector('#fbCompare'); el.value = 'overlay'; el.dispatchEvent(new Event('change', { bubbles: true })); });
  // 播放：4 帧/秒，播放 1.6s 后暂停
  await page.evaluate(() => { const el = document.querySelector('#fbSpeed'); el.value = '4'; el.dispatchEvent(new Event('change', { bubbles: true })); });
  await page.evaluate(() => document.querySelector('#fbPlay').click());
  await sleep(1800);
  await page.evaluate(() => document.querySelector('#fbPlay').click());
  await sleep(600);
  const a = await page.evaluate(() => A.frameIdx);
  await sleep(900);
  const b = await page.evaluate(() => A.frameIdx);
  await page.evaluate(() => document.querySelector('#fbLock').click());
  await sleep(200);
  return JSON.stringify({ f0, s1, playTo: a, afterPause: b, pausedStable: a === b });
});
// 帧对照数值（自动相关 half_lag 在帧 2000 与 2050 附近）
await step('frame-diff-numbers', async () => {
  await page.evaluate(() => attrSetFrame(attrFrameContaining(2000))); await waitCalc();
  const a = await page.evaluate(() => ({ f: A.frameIdx, half: A.res.metrics.half_lag_s, fwhm: A.res.metrics.fwhm_s, ac0: A.res.metrics.ac0 }));
  await page.evaluate(() => { const k = attrFrameContaining(2600); attrSetFrame(k); }); await waitCalc();
  const b = await page.evaluate(() => ({ f: A.frameIdx, half: A.res.metrics.half_lag_s, fwhm: A.res.metrics.fwhm_s }));
  return JSON.stringify({ a, b });
});
// 切换通道 N/E
await step('channel-switch', async () => {
  await page.evaluate(() => document.querySelector('#attrChannelBtns button[data-ch="N"]').click()); await sleep(300); await waitCalc();
  const s = await state();
  await page.evaluate(() => document.querySelector('#attrChannelBtns button[data-ch="Z"]').click()); await sleep(300); await waitCalc();
  return JSON.stringify({ ch: 'N', st: s.status });
});
// 检索：中文请求
await step('search-cn', async () => {
  await page.evaluate(() => { document.querySelector('#attrQ').value = '查找 Z 分量 P 相信噪比低于 5 dB 的漏拾窗'; document.querySelector('#attrFChannel').value = ''; document.querySelector('#attrFPhase').value = ''; document.querySelector('#attrFKind').value = ''; document.querySelector('#attrFVerdict').value = ''; document.querySelector('#attrFDb').value = ''; document.querySelector('#attrSearchBtn').click(); });
  await page.waitForFunction(() => A.search.res && A.search.res.total !== undefined, undefined, { timeout: 20000 });
  await sleep(400);
  const r = await page.evaluate(() => ({ total: A.search.res.total, cond: A.search.res.conditions, notes: A.search.res.notes, first: A.search.res.hits[0] && { row: A.search.res.hits[0].row, db: A.search.res.hits[0].metrics.snr_db } }));
  await shot('attr_05_search_1440.png');
  await page.evaluate(() => document.querySelector('#attrSearchRes .as-item').click());
  await sleep(700); await waitCalc();
  const s = await state();
  return JSON.stringify({ r, after: { row: await page.evaluate(() => A.row), st: s.status } });
});
// 背景超阈检索 → 点击打开
await step('search-bg-over', async () => {
  await page.evaluate(() => { document.querySelector('#attrQ').value = '背景 超阈'; document.querySelector('#attrBtn') ; document.querySelector('#attrSearchBtn').click(); });
  await page.waitForFunction(() => A.search.res && A.search.res.total === 6, undefined, { timeout: 20000 }).catch(() => { });
  await sleep(300);
  const r = await page.evaluate(() => ({ total: A.search.res.total, cond: A.search.res.conditions, rows: A.search.res.hits.map((h) => h.row).slice(0, 8) }));
  return JSON.stringify(r);
});
// 导出（CSV/HTML/PNG 触发下载）
await step('exports', async () => {
  const got = [];
  for (const k of ['png', 'csv', 'html']) {
    try {
      const p = page.waitForEvent("download", { timeout: 8000 });
      await page.evaluate((k) => document.querySelector('#attrExp_' + k).click(), k);
      const d = await p; got.push(k + ':' + (d.suggestedFilename ? d.suggestedFilename() : 'ok'));
    } catch (e) { got.push(k + ':timeout'); }
  }
  return got.join(' ');
});
// 记录特性
const errs = await page.evaluate(() => window.__errs);
console.log(JSON.stringify({ logs, errs }, null, 1));
await shot('attr_06_final_1440.png');
