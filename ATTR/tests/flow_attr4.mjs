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
async function waitCalc() { await page.waitForFunction(() => !A.loading && A.res, undefined, { timeout: 30000 }); await sleep(320); }
const logs = [];
const step = async (name, fn) => { try { const r = await fn(); logs.push({ name, ok: true, note: r === undefined ? '' : String(r).slice(0, 280) }); } catch (e) { logs.push({ name, ok: false, note: String(e.message || e).slice(0, 280) }); } };
await page.cdp("Emulation.setDeviceMetricsOverride", { width: 1584, height: 990, deviceScaleFactor: 1, mobile: false });
await page.goto("http://127.0.0.1:8791/");
await page.waitForFunction(() => document.querySelectorAll(".block").length > 0 && document.querySelector("#loading").style.display === "none", undefined, { timeout: 30000 });
await sleep(400);
await page.click('#tabbar .tab[data-tab="attr"]');
await page.waitForFunction(() => document.querySelectorAll("#attrMethods .am-item").length === 11 && A.res && !A.loading, undefined, { timeout: 30000 });
await sleep(500);
const pick = 'transform';
await step('real-methods', async () => {
  const out = {};
  for (const mid of ['autocorr', 'spectrum', 'amplitude', 'complex', 'snr', 'resolution', 'ar', 'transform']) {
    await page.evaluate((mid) => document.querySelector(`#attrMethods .am-item[data-mid="${mid}"]`).click(), mid);
    await sleep(420); await waitCalc();
    out[mid] = await page.evaluate(() => ({ st: A.res.status, panels: A.res.panels.length, frame: [A.start, A.end], f: (A.frameIdx + 1) + '/' + A.frames.length, m: A.res.metrics.snr_db !== undefined ? A.res.metrics.snr_db : (A.res.metrics.half_lag_s !== undefined ? A.res.metrics.half_lag_s : undefined) }));
    if (mid === 'snr') await shot('attr_m_05_snr_real_1440.png');
  }
  return JSON.stringify(out);
});
await step('snr-real-window-placement', async () => {
  await page.evaluate(() => document.querySelector('#attrMethods .am-item[data-mid="snr"]').click()); await sleep(420); await waitCalc();
  return await page.evaluate(() => JSON.stringify({ st: A.res.status, db: A.res.metrics.snr_db, sig: A.res.metrics.sig_window, noise: A.res.metrics.noise_window, frame: [A.start, A.end], phase: A.res.metrics.phase }));
});
await step('synth-snr', async () => {
  await page.evaluate(() => document.querySelector('#attrSourceBtns button[data-src="synthetic"]').click()); await sleep(450); await waitCalc();
  await page.evaluate(() => document.querySelector('#attrMethods .am-item[data-mid="snr"]').click()); await sleep(420); await waitCalc();
  const r = await page.evaluate(() => ({ st: A.res.status, db: A.res.metrics.snr_db, frame: [A.start, A.end] }));
  await shot('attr_m_05_snr_synth_1440.png');
  return JSON.stringify(r);
});
await step('synth-deconv', async () => {
  await page.evaluate(() => document.querySelector('#attrMethods .am-item[data-mid="transform"]').click()); await sleep(420); await waitCalc();
  const stft = await page.evaluate(() => ({ st: A.res.status, frame: [A.start, A.end], cols: A.res.metrics.n_time, df: A.res.metrics.df_hz }));
  await shot('attr_m_11_transform_stft_synth_1440.png');
  await page.evaluate(() => document.querySelector('#attrSubTabs button[data-sub="deconv"]').click());
  await sleep(700); await waitCalc(); await sleep(400);
  const r = await page.evaluate(() => ({ st: A.res.status, frame: [A.start, A.end], frames: A.frames.length, peaks: (A.res.metrics.peaks || []).slice(0, 5).map((p) => [p.index_in_frame, p.value]), p200: (A.res.metrics.peaks || []).filter((p) => p.index_in_frame === 200)[0], p400: (A.res.metrics.peaks || []).filter((p) => p.index_in_frame === 400)[0], recon: A.res.metrics.recon_err_rms, edge: A.res.metrics.edge_note }));
  await shot('attr_m_11_transform_deconv_synth_1440.png');
  // 改变正则（reg 0.01 → 0.001）：峰值与残差应变化
  await page.evaluate(() => { const el = document.querySelector('#attrParams [data-pk="reg"][data-pt="num"]'); el.value = 0.001; el.dispatchEvent(new Event('change', { bubbles: true })); });
  await sleep(350); await waitCalc();
  const r2 = await page.evaluate(() => ({ reg: A.params.reg, p200: (A.res.metrics.peaks || []).filter((p) => p.index_in_frame === 200)[0], recon: A.res.metrics.recon_err_rms }));
  await page.evaluate(() => document.querySelector('#apReset').click()); await sleep(300); await waitCalc();
  return JSON.stringify({ stft, r, r2 });
});
await step('synth-11-status', async () => {
  const out = {};
  for (const mid of ['autocorr', 'spectrum', 'amplitude', 'complex', 'snr', 'resolution', 'ar', 'attenuation', 'coherence', 'avo']) {
    await page.evaluate((mid) => document.querySelector(`#attrMethods .am-item[data-mid="${mid}"]`).click(), mid);
    await sleep(400); await waitCalc();
    out[mid] = await page.evaluate(() => A.res.status + ':' + A.res.panels.length + '@' + (A.frameIdx + 1) + '/' + A.frames.length);
  }
  return JSON.stringify(out);
});
// 导出 PNG（单次下载）
await step('export-png', async () => {
  await page.evaluate(() => document.querySelector('#attrSourceBtns button[data-src="real"]').click()); await sleep(450); await waitCalc();
  await page.evaluate(() => attrOpenRow(93)); await sleep(500); await waitCalc();
  await page.evaluate(() => document.querySelector('#attrMethods .am-item[data-mid="complex"]').click()); await sleep(450); await waitCalc();
  const p = page.waitForEvent('download', { timeout: 20000 });
  await page.evaluate(() => document.querySelector('#attrExp_png').click());
  const d = await p; const fn = (d.suggestedFilename ? d.suggestedFilename() : 'attr.png').split('/').pop();
  await d.saveAs(EXP + fn);
  return fn;
});
const errs = await page.evaluate(() => window.__errs);
console.log(JSON.stringify({ logs, errs }, null, 1));
