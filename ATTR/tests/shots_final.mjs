import { writeFile, mkdir } from "node:fs/promises";
const RAW = "F:/dsh-lab/workspace/outputs/seismic-transfer/ATTR/shots/_raw/";
await mkdir(RAW, { recursive: true });
const task = await (async () => { try { return await useTaskSpace("seismic-attr2"); } catch (e) { return await createTaskSpace("seismic-attr2"); } })();
const page = task.page("p1");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function shot(name, w = 1440, h = 900) {
  const r = await page.cdp("Page.captureScreenshot", { format: "png", clip: { x: 0, y: 0, width: Math.round(w * 1.1), height: Math.round(h * 1.1), scale: 1 }, captureBeyondViewport: false });
  await writeFile(RAW + name, Buffer.from(r.data, "base64"));
}
async function waitCalc() { await page.waitForFunction(() => !A.loading && A.res, undefined, { timeout: 30000 }); await sleep(350); }
const logs = [];
const step = async (name, fn) => { try { const r = await fn(); logs.push({ name, ok: true, note: r === undefined ? '' : String(r).slice(0, 200) }); } catch (e) { logs.push({ name, ok: false, note: String(e.message || e).slice(0, 200) }); } };
const names = { autocorr: '01_autocorr', spectrum: '02_spectrum', amplitude: '03_amplitude', complex: '04_complex', snr: '05_snr', resolution: '06_resolution', ar: '07_ar', attenuation: '08_attenuation', coherence: '09_coherence', avo: '10_avo', transform: '11_transform' };
await page.cdp("Emulation.setDeviceMetricsOverride", { width: 1584, height: 990, deviceScaleFactor: 1, mobile: false });
await page.goto("http://127.0.0.1:8787/");
await page.waitForFunction(() => document.querySelectorAll(".block").length > 0 && document.querySelector("#loading").style.display === "none", undefined, { timeout: 30000 });
await sleep(400);
await page.click('#tabbar .tab[data-tab="attr"]');
await page.waitForFunction(() => document.querySelectorAll("#attrMethods .am-item").length === 11 && A.res && !A.loading, undefined, { timeout: 30000 });
await sleep(500);
await page.evaluate(() => attrOpenRow(93)); await sleep(600); await waitCalc();

for (const mid of ['autocorr', 'spectrum', 'amplitude', 'complex', 'snr', 'resolution', 'ar', 'transform']) {
  await step('real-' + mid, async () => {
    await page.evaluate((mid) => document.querySelector(`#attrMethods .am-item[data-mid="${mid}"]`).click(), mid);
    await sleep(450); await waitCalc();
    await shot(`attr_m_${names[mid]}_real_1440.png`);
    return await page.evaluate(() => A.res.status + ' ' + A.res.panels.map((p) => p.type + ':' + p.id).join(',') + ' f=' + (A.frameIdx + 1) + '/' + A.frames.length + ' [' + A.start + ',' + A.end + ')');
  });
}
// 参考帧 + 叠加/差值/并排
await step('ref-compare', async () => {
  await page.evaluate(() => document.querySelector('#attrMethods .am-item[data-mid="complex"]').click()); await sleep(450); await waitCalc();
  await page.evaluate(() => attrSetFrame(attrFrameContaining(2000))); await waitCalc();
  await page.evaluate(() => document.querySelector('#fbLock').click()); await sleep(350); await waitCalc();
  await page.evaluate(() => attrSetFrame(attrFrameContaining(2050))); await waitCalc(); await sleep(350);
  await shot('attr_02_ref_lock_overlay_1440.png');
  await page.evaluate(() => { const el = document.querySelector('#fbCompare'); el.value = 'diff'; el.dispatchEvent(new Event('change', { bubbles: true })); }); await sleep(500);
  await shot('attr_03_compare_diff_1440.png');
  await page.evaluate(() => { const el = document.querySelector('#fbCompare'); el.value = 'side'; el.dispatchEvent(new Event('change', { bubbles: true })); }); await sleep(500);
  await shot('attr_04_compare_side_1440.png');
  await page.evaluate(() => { const el = document.querySelector('#fbCompare'); el.value = 'overlay'; el.dispatchEvent(new Event('change', { bubbles: true })); }); await sleep(300);
  const s = await page.evaluate(() => ({ cur: [A.start, A.end], ref: A.refLock.frame, refRes: A.refLock.res && A.refLock.res.status, curValid: A.res.metrics.valid_ratio, refValid: A.refLock.res.metrics.valid_ratio, curMed: A.res.metrics.median_inst_hz, refMed: A.refLock.res.metrics.median_inst_hz }));
  await page.evaluate(() => document.querySelector('#fbLock').click()); await sleep(250);
  return JSON.stringify(s);
});
// 检索
await step('search', async () => {
  await page.evaluate(() => { document.querySelector('#attrQ').value = '查找 Z 分量 P 相信噪比低于 5 dB 的漏拾窗'; document.querySelector('#attrSearchBtn').click(); });
  await page.waitForFunction(() => A.search.res && A.search.res.total === 5, undefined, { timeout: 20000 });
  await sleep(400);
  await shot('attr_05_search_1440.png');
  return await page.evaluate(() => JSON.stringify({ total: A.search.res.total, cond: A.search.res.conditions, rows: A.search.res.hits.map((h) => h.row) }));
});
// 合成
await page.evaluate(() => document.querySelector('#attrSourceBtns button[data-src="synthetic"]').click()); await sleep(500); await waitCalc();
for (const mid of ['autocorr', 'spectrum', 'amplitude', 'complex', 'snr', 'resolution', 'ar']) {
  await step('synth-' + mid, async () => {
    await page.evaluate((mid) => document.querySelector(`#attrMethods .am-item[data-mid="${mid}"]`).click(), mid);
    await sleep(420); await waitCalc();
    await shot(`attr_m_${names[mid]}_synth_1440.png`);
    return await page.evaluate(() => A.res.status + ' ' + A.res.panels.length + ' f=' + (A.frameIdx + 1) + '/' + A.frames.length);
  });
}
await step('synth-attenuation', async () => {
  await page.evaluate(() => document.querySelector('#attrMethods .am-item[data-mid="attenuation"]').click()); await sleep(450); await waitCalc();
  await shot('attr_m_08_attenuation_synth_1440.png');
  return await page.evaluate(() => 'Q=' + A.res.metrics.q + ' R2=' + A.res.metrics.r2);
});
await step('synth-coherence', async () => {
  await page.evaluate(() => document.querySelector('#attrMethods .am-item[data-mid="coherence"]').click()); await sleep(450); await waitCalc();
  await page.evaluate(() => attrSetFrame(attrFrameContaining(390))); await waitCalc();
  const a = await page.evaluate(() => ({ st: A.res.status, il: A.params.il, xl: A.params.xl, coh: A.res.metrics.coh_center, slice: A.res.metrics.center_sample, f: A.frameIdx + 1 }));
  await shot('attr_m_09_coherence_synth_1440.png');
  return JSON.stringify(a);
});
await step('synth-avo', async () => {
  await page.evaluate(() => document.querySelector('#attrMethods .am-item[data-mid="avo"]').click()); await sleep(450); await waitCalc();
  await shot('attr_m_10_avo_synth_1440.png');
  return await page.evaluate(() => 'A=' + A.res.metrics.intercept + ' B=' + A.res.metrics.gradient);
});
await step('synth-transform', async () => {
  await page.evaluate(() => document.querySelector('#attrMethods .am-item[data-mid="transform"]').click()); await sleep(450); await waitCalc();
  await shot('attr_m_11_transform_stft_synth_1440.png');
  await page.evaluate(() => document.querySelector('#attrSubTabs button[data-sub="deconv"]').click()); await sleep(700); await waitCalc(); await sleep(300);
  await shot('attr_m_11_transform_deconv_synth_1440.png');
  return await page.evaluate(() => JSON.stringify({ st: A.res.status, frame: [A.start, A.end], p200: (A.res.metrics.peaks || []).some((p) => p.index_in_frame === 200), p400: (A.res.metrics.peaks || []).some((p) => p.index_in_frame === 400) }));
});
// 真实数据 1280 / 1920
await page.evaluate(() => document.querySelector('#attrSourceBtns button[data-src="real"]').click()); await sleep(450); await waitCalc();
await page.evaluate(() => attrOpenRow(93)); await sleep(500); await waitCalc();
await page.evaluate(() => document.querySelector('#attrMethods .am-item[data-mid="complex"]').click()); await sleep(450); await waitCalc();
await step('1280', async () => {
  await page.cdp('Emulation.setDeviceMetricsOverride', { width: 1408, height: 792, deviceScaleFactor: 1, mobile: false }); await sleep(500);
  await page.evaluate(() => { drawAttrWave(); drawAttrChart(); }); await sleep(300);
  await shot('attr_14_1280.png', 1280, 720);
  const a = await page.evaluate(() => ({ rightShown: !!document.querySelector('.attr-right').offsetParent, docW: document.documentElement.scrollWidth, iw: innerWidth }));
  await page.evaluate(() => document.querySelector('#attrDrawerBtn').click()); await sleep(300);
  await shot('attr_15_1280_drawer.png', 1280, 720);
  await page.evaluate(() => document.querySelector('#attrDrawerBtn').click()); await sleep(200);
  return JSON.stringify(a);
});
await step('1920', async () => {
  await page.cdp('Emulation.setDeviceMetricsOverride', { width: 2112, height: 1188, deviceScaleFactor: 1, mobile: false }); await sleep(500);
  await page.evaluate(() => { drawAttrWave(); drawAttrChart(); }); await sleep(300);
  await shot('attr_16_1920.png', 1920, 1080);
  const a = await page.evaluate(() => ({ docW: document.documentElement.scrollWidth, iw: innerWidth }));
  await page.cdp('Emulation.setDeviceMetricsOverride', { width: 1584, height: 990, deviceScaleFactor: 1, mobile: false }); await sleep(400);
  await page.evaluate(() => { drawAttrWave(); drawAttrChart(); });
  return JSON.stringify(a);
});
const errs = await page.evaluate(() => window.__errs);
console.log(JSON.stringify({ logs, errs }, null, 1));

