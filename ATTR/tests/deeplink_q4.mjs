const task = await (async () => { try { return await useTaskSpace("seismic-attr2"); } catch (e) { return await createTaskSpace("seismic-attr2"); } })();
const page = task.page("p1");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
await page.cdp("Emulation.setDeviceMetricsOverride", { width: 1584, height: 990, deviceScaleFactor: 1, mobile: false });
const url = "http://127.0.0.1:8787/#attr=" + encodeURIComponent(JSON.stringify({s:"r",row:93,ch:"Z",m:"complex",f:38,p:{mask_thr:0.05,edge_frac:0.02,smooth_s:0.05,phase_mode:"unwrapped"},cmp:"diff",lock:{f:37,frame:[1850,2050]}}));
await page.evaluate(() => { window.__errs = []; });
await page.goto("about:blank"); await sleep(400); await page.goto(url);
await page.waitForFunction(() => (typeof A !== 'undefined') && A.init && A.res && !A.loading, undefined, { timeout: 30000 });
await sleep(900);
const r = await page.evaluate(() => ({ tab: (document.querySelector('#tabbar .tab.on') || {}).innerText, mid: A.mid, row: A.row, frame: [A.start, A.end], f: A.frameIdx, p: A.params, lock: A.refLock && A.refLock.frame, refRes: A.refLock && A.refLock.res && A.refLock.res.status, refHz: A.refLock && A.refLock.res && A.refLock.res.metrics.median_inst_hz, cmp: A.compare, curHz: A.res.metrics.median_inst_hz, valid: A.res.metrics.valid_ratio, masked: A.res.metrics.masked_samples, edge: A.res.metrics.edge_samples, oob: A.res.metrics.inst_out_of_band, errs: window.__errs }));
const shot = await page.cdp("Page.captureScreenshot", { format: "png", clip: { x: 0, y: 0, width: 1584, height: 990, scale: 1 }, captureBeyondViewport: false });
const fs = await import("node:fs/promises");
await fs.writeFile("F:/dsh-lab/workspace/outputs/seismic-transfer/ATTR/shots/_raw/b2_09_deeplink_q4.png", Buffer.from(shot.data, "base64"));
console.log(JSON.stringify(r));

