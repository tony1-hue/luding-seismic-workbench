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
async function waitCalc() { await page.waitForFunction(() => !A.loading && A.res, undefined, { timeout: 30000 }); await sleep(320); }
const logs = [];
const step = async (name, fn) => { try { const r = await fn(); logs.push({ name, ok: true, note: r === undefined ? '' : String(r).slice(0, 260) }); } catch (e) { logs.push({ name, ok: false, note: String(e.message || e).slice(0, 260) }); } };
await page.cdp("Emulation.setDeviceMetricsOverride", { width: 1584, height: 990, deviceScaleFactor: 1, mobile: false });
await page.goto("http://127.0.0.1:8791/");
await page.waitForFunction(() => document.querySelectorAll(".block").length > 0 && document.querySelector("#loading").style.display === "none", undefined, { timeout: 30000 });
await sleep(400);
await page.click('#tabbar .tab[data-tab="attr"]');
await page.waitForFunction(() => document.querySelectorAll("#attrMethods .am-item").length === 11 && A.res && !A.loading, undefined, { timeout: 30000 });
await sleep(600);
const names = { autocorr: '01_autocorr', spectrum: '02_spectrum', amplitude: '03_amplitude', complex: '04_complex', snr: '05_snr', resolution: '06_resolution', ar: '07_ar', attenuation: '08_attenuation', coherence: '09_coherence', avo: '10_avo', transform: '11_transform' };

await step('wave3-channels', async () => page.evaluate(() => JSON.stringify({ n: (A.res.wave3 && A.res.wave3.channels || []).map((c) => c.name), sel: A.res.wave3 && A.res.wave3.selected })));

await step('wave-interactions', async () => {
  const box = await page.evaluate(() => { const r = document.querySelector('#attrWave').getBoundingClientRect(); return { x: r.left, y: r.top, w: r.width, h: r.height }; });
  await page.mouse.click(box.x + box.w * 0.36, box.y + box.h * 0.5);
  await sleep(450); await waitCalc();
  const a = await page.evaluate(() => ({ idx: A.frameIdx, start: A.start, end: A.end }));
  await page.mouse.move(box.x + box.w * 0.25, box.y + box.h * 0.5); await page.mouse.down();
  await page.mouse.move(box.x + box.w * 0.55, box.y + box.h * 0.5, { steps: 5 }); await page.mouse.up();
  await sleep(300);
  const z = await page.evaluate(() => A.waveZoom && A.waveZoom.map((v) => Math.round(v)));
  await shot('attr_13_wave_zoom_1440.png');
  await page.evaluate(() => document.querySelector('#attrWave').dispatchEvent(new MouseEvent('dblclick', { bubbles: true })));
  await sleep(300);
  const z2 = await page.evaluate(() => A.waveZoom);
  await page.mouse.move(box.x + box.w * 0.4, box.y + box.h * 0.55); await sleep(250);
  const tip = await page.evaluate(() => { const t = document.querySelector('#attrWaveTip'); return t.hidden ? 'hidden' : t.innerText.replace(/\n/g, ' | ').replace(/<[^>]+>/g, '').slice(0, 140); });
  return JSON.stringify({ a, z, z2, tip });
});
await step('wheel-zoom', async () => {
  const box = await page.evaluate(() => { const r = document.querySelector('#attrWave').getBoundingClientRect(); return { x: r.left, y: r.top, w: r.width, h: r.height }; });
  await page.mouse.move(box.x + box.w * 0.4, box.y + box.h * 0.5);
  await page.evaluate(() => { const cv = document.querySelector('#attrWave'); const r = cv.getBoundingClientRect(); cv.dispatchEvent(new WheelEvent('wheel', { deltaY: -120, clientX: r.left + r.width * 0.4, clientY: r.top + r.height / 2, bubbles: true, cancelable: true })); });
  await sleep(200);
  const z = await page.evaluate(() => A.waveZoom && A.waveZoom.map((v) => Math.round(v)));
  await page.evaluate(() => { A.waveZoom = null; drawAttrWave(); });
  return JSON.stringify({ z });
});

// 屏幕尺寸与抽屉
await step('viewport-1280-drawer', async () => {
  await page.cdp('Emulation.setDeviceMetricsOverride', { width: 1408, height: 792, deviceScaleFactor: 1, mobile: false }); await sleep(500);
  await page.evaluate(() => { drawAttrWave(); drawAttrChart(); });
  const closed = await page.evaluate(() => ({ rightOffsetParent: !!document.querySelector('.attr-right').offsetParent, drawerBtn: !!document.querySelector('#attrDrawerBtn').offsetParent, docW: document.documentElement.scrollWidth, iw: innerWidth }));
  await shot('attr_14_1280.png', 1280, 720);
  await page.evaluate(() => document.querySelector('#attrDrawerBtn').click()); await sleep(300);
  const opened = await page.evaluate(() => document.querySelector('.attr-right').classList.contains('open'));
  await shot('attr_15_1280_drawer.png', 1280, 720);
  await page.evaluate(() => document.querySelector('#attrDrawerBtn').click());
  await page.cdp('Emulation.setDeviceMetricsOverride', { width: 2112, height: 1188, deviceScaleFactor: 1, mobile: false }); await sleep(500);
  await page.evaluate(() => { drawAttrWave(); drawAttrChart(); });
  await shot('attr_16_1920.png', 1920, 1080);
  const big = await page.evaluate(() => ({ docW: document.documentElement.scrollWidth, iw: innerWidth }));
  await page.cdp('Emulation.setDeviceMetricsOverride', { width: 1584, height: 990, deviceScaleFactor: 1, mobile: false }); await sleep(500);
  await page.evaluate(() => { drawAttrWave(); drawAttrChart(); });
  return JSON.stringify({ closed, opened, big });
});

// 真实数据 8 方法截图（刷新）
await page.evaluate(() => document.querySelector('#attrSourceBtns button[data-src="real"]').click()); await sleep(400); await waitCalc();
await page.evaluate(() => attrOpenRow(93)); await sleep(500); await waitCalc();
for (const mid of ['autocorr', 'spectrum', 'amplitude', 'complex', 'snr', 'resolution', 'ar', 'transform']) {
  await step('shot-real-' + mid, async () => {
    await page.evaluate((mid) => document.querySelector(`#attrMethods .am-item[data-mid="${mid}"]`).click(), mid);
    await sleep(450); await waitCalc();
    if (A_mid_is_frame()) { /* noop */ }
    await page.evaluate(() => { const w = A.rowMap[A.row]; if (w && w.P >= 0) { const k = attrFrameContaining(w.P); if (A.grid && A.grid.mode !== 'single') attrSetFrame(k); } });
    await sleep(380); await waitCalc();
    await shot(`attr_m_${names[mid]}_real_1440.png`);
    return await page.evaluate(() => A.res.status + ' panels=' + A.res.panels.length + ' frame=' + (A.frameIdx + 1) + '/' + A.frames.length);
  });
}
function A_mid_is_frame() { return false; }
// 合成 11 方法截图
await page.evaluate(() => document.querySelector('#attrSourceBtns button[data-src="synthetic"]').click()); await sleep(450); await waitCalc();
for (const mid of ['autocorr', 'spectrum', 'amplitude', 'complex', 'snr', 'resolution', 'ar', 'attenuation', 'coherence', 'avo']) {
  await step('shot-synth-' + mid, async () => {
    await page.evaluate((mid) => document.querySelector(`#attrMethods .am-item[data-mid="${mid}"]`).click(), mid);
    await sleep(450); await waitCalc();
    if (mid === 'coherence') await page.evaluate(() => attrSetFrame(attrFrameContaining(330))); else if (mid !== 'attenuation' && mid !== 'avo') await page.evaluate(() => attrSetFrame(2));
    if (mid === 'coherence') { await waitCalc(); }
    await shot(`attr_m_${names[mid]}_synth_1440.png`);
    return await page.evaluate(() => A.res.status + ' panels=' + A.res.panels.length + ' frame=' + A.frameIdx + '/' + A.frames.length);
  });
}
await step('shot-synth-transform', async () => {
  await page.evaluate(() => document.querySelector('#attrMethods .am-item[data-mid="transform"]').click()); await sleep(450); await waitCalc();
  await shot('attr_m_11_transform_stft_synth_1440.png');
  await page.evaluate(() => document.querySelector('#attrSubTabs button[data-sub="deconv"]').click());
  await sleep(600); await waitCalc(); await sleep(300);
  const r = await page.evaluate(() => ({ st: A.res.status, frame: [A.start, A.end], peaks: (A.res.metrics.peaks || []).slice(0, 4).map((p) => [p.index_in_frame, p.value]), recon: A.res.metrics.recon_err_rms, top: (A.res.metrics.peaks || []).filter((p) => p.index_in_frame === 200)[0] }));
  await shot('attr_m_11_transform_deconv_synth_1440.png');
  await page.evaluate(() => { const el = document.querySelector('#attrParams [data-pk="reg"][data-pt="num"]'); el.value = 0.001; el.dispatchEvent(new Event('change', { bubbles: true })); });
  await sleep(350); await waitCalc();
  const r2 = await page.evaluate(() => ({ reg: A.params.reg, peak200: (A.res.metrics.peaks || []).filter((p) => p.index_in_frame === 200)[0], recon: A.res.metrics.recon_err_rms, top: (A.res.metrics.peaks || []).slice(0, 2).map((p) => [p.index_in_frame, p.value]) }));
  await page.evaluate(() => document.querySelector('#apReset').click()); await sleep(300); await waitCalc();
  return JSON.stringify({ r, r2 });
});
const errs = await page.evaluate(() => window.__errs);
console.log(JSON.stringify({ logs, errs }, null, 1));
