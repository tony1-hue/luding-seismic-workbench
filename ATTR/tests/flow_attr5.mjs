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
async function waitCalc() { await page.waitForFunction(() => !A.loading && A.res, undefined, { timeout: 30000 }); await sleep(340); }
const logs = [];
const step = async (name, fn) => { try { const r = await fn(); logs.push({ name, ok: true, note: r === undefined ? '' : String(r).slice(0, 300) }); } catch (e) { logs.push({ name, ok: false, note: String(e.message || e).slice(0, 300) }); } };
await page.cdp("Emulation.setDeviceMetricsOverride", { width: 1584, height: 990, deviceScaleFactor: 1, mobile: false });
await page.goto("http://127.0.0.1:8791/");
await page.waitForFunction(() => document.querySelectorAll(".block").length > 0 && document.querySelector("#loading").style.display === "none", undefined, { timeout: 30000 });
await sleep(400);
await page.click('#tabbar .tab[data-tab="attr"]');
await page.waitForFunction(() => document.querySelectorAll("#attrMethods .am-item").length === 11 && A.res && !A.loading, undefined, { timeout: 30000 });
await sleep(500);
await step('meta-version', async () => page.evaluate(() => JSON.stringify({ algo: A.meta.algorithmVersion, demo: A.meta.dataVersion.demoSha, syn: A.meta.synthetic.info })));

await page.evaluate(() => document.querySelector('#attrSourceBtns button[data-src="synthetic"]').click()); await sleep(500); await waitCalc();

await step('synth-coherence', async () => {
  await page.evaluate(() => document.querySelector('#attrMethods .am-item[data-mid="coherence"]').click()); await sleep(450); await waitCalc();
  await page.evaluate(() => attrSetFrame(attrFrameContaining(390))); await waitCalc();
  const a = await page.evaluate(() => ({ st: A.res.status, il: A.params.il, xl: A.params.xl, center: A.res.metrics.center_grid, coh: A.res.metrics.coh_center, slice: A.res.metrics.center_sample, frame: [A.start, A.end] }));
  await shot('attr_m_09_coherence_synth_1440.png');
  // 点击热图 (il=5,xl=5) → 选 (3,3)
  const g = await page.evaluate(() => { const gg = (A.panelGeom || []).find((x) => x.id === 'slice'); const r = document.querySelector('#attrChart').getBoundingClientRect(); return gg ? { x: r.left + gg.L + gg.pw * (1 / 7) + 2, y: r.top + gg.T + gg.ph * (1 / 7) + 2 } : null; });
  if (g) { await page.mouse.click(g.x, g.y); await sleep(450); await waitCalc(); }
  const b = await page.evaluate(() => ({ il: A.params.il, xl: A.params.xl, coh: A.res.metrics.coh_center }));
  return JSON.stringify({ a, clicked: !!g, b });
});
await step('synth-attenuation', async () => {
  await page.evaluate(() => document.querySelector('#attrMethods .am-item[data-mid="attenuation"]').click()); await sleep(450); await waitCalc();
  await shot('attr_m_08_attenuation_synth_1440.png');
  return await page.evaluate(() => JSON.stringify({ q: A.res.metrics.q, r2: A.res.metrics.r2, n: A.res.metrics.n_valid }));
});
await step('synth-avo', async () => {
  await page.evaluate(() => document.querySelector('#attrMethods .am-item[data-mid="avo"]').click()); await sleep(450); await waitCalc();
  const a = await page.evaluate(() => ({ A: A.res.metrics.intercept, B: A.res.metrics.gradient, n: A.res.metrics.n_used }));
  await shot('attr_m_10_avo_synth_1440.png');
  // 剔除一个角度（15°）
  await page.evaluate(() => { const el = document.querySelector('#attrParams [data-pk="exclude"][data-pt="num"]'); el.value = 15; el.dispatchEvent(new Event('change', { bubbles: true })); });
  await sleep(320); await waitCalc();
  const b = await page.evaluate(() => ({ n: A.res.metrics.n_used, excl: A.res.metrics.excluded, A: A.res.metrics.intercept, B: A.res.metrics.gradient, st: A.res.status }));
  await page.evaluate(() => document.querySelector('#apReset').click()); await sleep(300); await waitCalc();
  return JSON.stringify({ a, b });
});
await step('synth-deconv-refresh', async () => {
  await page.evaluate(() => document.querySelector('#attrMethods .am-item[data-mid="transform"]').click()); await sleep(450); await waitCalc();
  await shot('attr_m_11_transform_stft_synth_1440.png');
  await page.evaluate(() => document.querySelector('#attrSubTabs button[data-sub="deconv"]').click()); await sleep(700); await waitCalc(); await sleep(300);
  const r = await page.evaluate(() => ({ st: A.res.status, frame: [A.start, A.end], frames: A.frames.length, p200: (A.res.metrics.peaks || []).filter((p) => p.index_in_frame === 200)[0], p400: (A.res.metrics.peaks || []).filter((p) => p.index_in_frame === 400)[0], recon: A.res.metrics.recon_err_rms }));
  await shot('attr_m_11_transform_deconv_synth_1440.png');
  return JSON.stringify(r);
});
await step('html-export', async () => {
  const p = page.waitForEvent('download', { timeout: 20000 });
  await page.evaluate(() => document.querySelector('#attrExp_html').click());
  const d = await p; const fn = (d.suggestedFilename ? d.suggestedFilename() : 'attr.html').split('/').pop();
  await d.saveAs(EXP + fn);
  return fn;
});
const errs = await page.evaluate(() => window.__errs);
console.log(JSON.stringify({ logs, errs }, null, 1));
