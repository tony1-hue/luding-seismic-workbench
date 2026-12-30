import { writeFile } from "node:fs/promises";
const RAW = "F:/dsh-lab/workspace/outputs/seismic-transfer/ATTR/shots/_raw/";
const task = await (async () => { try { return await useTaskSpace("seismic-attr2"); } catch (e) { return await createTaskSpace("seismic-attr2"); } })();
const page = task.page("p1");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function shot(name) {
  const r = await page.cdp("Page.captureScreenshot", { format: "png", clip: { x: 0, y: 0, width: 1584, height: 990, scale: 1 }, captureBeyondViewport: false });
  await writeFile(RAW + name, Buffer.from(r.data, "base64"));
}
async function waitCalc() { await page.waitForFunction(() => !A.loading && A.res, undefined, { timeout: 30000 }); await sleep(340); }
await page.cdp("Emulation.setDeviceMetricsOverride", { width: 1584, height: 990, deviceScaleFactor: 1, mobile: false });
await page.goto("http://127.0.0.1:8787/");
await page.waitForFunction(() => document.querySelectorAll(".block").length > 0 && document.querySelector("#loading").style.display === "none", undefined, { timeout: 30000 });
await sleep(400);
await page.click('#tabbar .tab[data-tab="attr"]');
await page.waitForFunction(() => document.querySelectorAll("#attrMethods .am-item").length === 11 && A.res && !A.loading, undefined, { timeout: 30000 });
await sleep(500);
await page.evaluate(() => attrOpenRow(93)); await sleep(600); await waitCalc();
await page.evaluate(() => document.querySelector('#attrMethods .am-item[data-mid="complex"]').click()); await sleep(450); await waitCalc();
await page.evaluate(() => attrSetFrame(attrFrameContaining(2000))); await waitCalc();
await page.evaluate(() => document.querySelector('#fbLock').click()); await sleep(350); await waitCalc();
await page.evaluate(() => attrSetFrame(attrFrameContaining(2050))); await waitCalc();
await shot('attr_02_ref_lock_overlay_1440.png');
const out = {};
out.overlay = await page.evaluate(() => ({ cur: [A.start, A.end], ref: A.refLock.frame, cmpHit: A.res.metrics.valid_ratio, cmpRef: A.refLock.res.metrics.valid_ratio }));
for (const mode of ['diff', 'side']) {
  await page.evaluate((mode) => { const el = document.querySelector('#fbCompare'); el.value = mode; el.dispatchEvent(new Event('change', { bubbles: true })); }, mode);
  await sleep(550);
  await shot(mode === 'diff' ? 'attr_03_compare_diff_1440.png' : 'attr_04_compare_side_1440.png');
  out[mode] = await page.evaluate(() => A.compare);
}
await page.evaluate(() => { const el = document.querySelector('#fbCompare'); el.value = 'overlay'; el.dispatchEvent(new Event('change', { bubbles: true })); });
await sleep(400);
await shot('attr_06_final_1440.png');
out.errs = await page.evaluate(() => window.__errs);
out.stack = await page.evaluate(() => (window.__stacks || []));
console.log(JSON.stringify(out));

