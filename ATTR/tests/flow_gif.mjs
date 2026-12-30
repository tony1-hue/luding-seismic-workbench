import { writeFile, mkdir } from "node:fs/promises";
const RAW = "F:/dsh-lab/workspace/outputs/seismic-transfer/ATTR/shots/_gif/";
await mkdir(RAW, { recursive: true });
const task = await (async () => { try { return await useTaskSpace("seismic-attr2"); } catch (e) { return await createTaskSpace("seismic-attr2"); } })();
const page = task.page("p1");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function cap(name) {
  const r = await page.cdp("Page.captureScreenshot", { format: "png", clip: { x: 0, y: 0, width: 1584, height: 990, scale: 1 }, captureBeyondViewport: false });
  await writeFile(RAW + name, Buffer.from(r.data, "base64"));
}
await page.cdp("Emulation.setDeviceMetricsOverride", { width: 1584, height: 990, deviceScaleFactor: 1, mobile: false });
await page.goto("http://127.0.0.1:8787/");
await page.waitForFunction(() => document.querySelectorAll(".block").length > 0 && document.querySelector("#loading").style.display === "none", undefined, { timeout: 30000 });
await sleep(400);
await page.click('#tabbar .tab[data-tab="attr"]');
await page.waitForFunction(() => document.querySelectorAll("#attrMethods .am-item").length === 11 && A.res && !A.loading, undefined, { timeout: 30000 });
await sleep(500);
// 真实数据 · 复地震道（三面板联动 + 参考帧）
await page.evaluate(() => document.querySelector('#attrMethods .am-item[data-mid="complex"]').click());
await sleep(500); await page.waitForFunction(() => !A.loading && A.res, undefined, { timeout: 30000 });
await page.evaluate(() => attrSetFrame(34)); await sleep(600);
await page.waitForFunction(() => !A.loading && A.res, undefined, { timeout: 30000 });
await page.evaluate(() => document.querySelector('#fbLock').click()); await sleep(400);
await page.evaluate(() => { const el = document.querySelector('#fbSpeed'); el.value = '2'; el.dispatchEvent(new Event('change', { bubbles: true })); });
await sleep(300);
await cap("g00.png");
await page.evaluate(() => document.querySelector('#fbPlay').click());
const stamps = [];
for (let i = 1; i <= 9; i++) {
  await sleep(520);
  stamps.push(await page.evaluate(() => ({ f: A.frameIdx + 1, st: A.res && A.res.status, lock: !!A.refLock })));
  await cap('g' + String(i).padStart(2, '0') + '.png');
}
await page.evaluate(() => document.querySelector('#fbPlay').click());
await sleep(500);
// 参数变化（复地震道包络阈值 0.05 → 0.2），随后恢复
await page.evaluate(() => { const el = document.querySelector('#attrParams [data-pk="mask_thr"][data-pt="num"]'); el.value = 0.2; el.dispatchEvent(new Event('change', { bubbles: true })); });
await sleep(700); await page.waitForFunction(() => !A.loading && A.res, undefined, { timeout: 30000 });
await cap("g10.png");
const afterParam = await page.evaluate(() => ({ mask: A.params.mask_thr, valid: A.res.metrics.valid_ratio, st: A.res.status }));
await page.evaluate(() => document.querySelector('#apReset').click()); await sleep(700);
await page.waitForFunction(() => !A.loading && A.res, undefined, { timeout: 30000 });
await cap("g11.png");
await sleep(300);
const errs = await page.evaluate(() => window.__errs);
console.log(JSON.stringify({ stamps, afterParam, errs }));

