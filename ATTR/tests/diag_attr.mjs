const task = await useTaskSpace("seismic-attr");
const page = task.page("p1");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
await page.cdp("Emulation.setDeviceMetricsOverride", { width: 1584, height: 990, deviceScaleFactor: 1, mobile: false });
await page.goto("http://127.0.0.1:8791/");
await page.evaluate(() => { window.__stack = []; window.addEventListener('error', (e) => window.__stack.push(String(e.message) + ' @ ' + (e.error && e.error.stack ? e.error.stack.split('\n').slice(0, 4).join(' | ') : ''))); window.addEventListener('unhandledrejection', (e) => window.__stack.push('REJ ' + String(e.reason && e.reason.stack || e.reason).slice(0, 400))); });
await page.waitForFunction(() => document.querySelectorAll(".block").length > 0 && document.querySelector("#loading").style.display === "none", undefined, { timeout: 30000 });
await sleep(400);
await page.click('#tabbar .tab[data-tab="attr"]');
await page.waitForFunction(() => document.querySelectorAll("#attrMethods .am-item").length === 11 && A.res && !A.loading, undefined, { timeout: 30000 });
await sleep(500);
const res = {};
for (const src of ['real', 'synthetic']) {
  await page.evaluate((src) => document.querySelector(`#attrSourceBtns button[data-src="${src}"]`).click(), src); await sleep(500);
  await page.waitForFunction(() => !A.loading && A.res, undefined, { timeout: 30000 });
  for (const mid of ['autocorr', 'spectrum', 'amplitude', 'complex', 'snr', 'resolution', 'ar', 'attenuation', 'coherence', 'avo', 'transform']) {
    await page.evaluate((mid) => document.querySelector(`#attrMethods .am-item[data-mid="${mid}"]`).click(), mid);
    await sleep(380); await page.waitForFunction(() => !A.loading && A.res, undefined, { timeout: 30000 });
    res[src + '-' + mid] = await page.evaluate(() => A.res.status + '/' + A.res.panels.length);
    if (mid === 'transform') {
      await page.evaluate(() => document.querySelector('#attrSubTabs button[data-sub="deconv"]').click()); await sleep(600);
      await page.waitForFunction(() => !A.loading && A.res, undefined, { timeout: 30000 });
      res[src + '-deconv'] = await page.evaluate(() => A.res.status + '/' + A.res.panels.length);
    }
    if (mid === 'coherence') {
      await page.evaluate(() => attrSetFrame(attrFrameContaining(390))); await sleep(500);
      await page.waitForFunction(() => !A.loading && A.res, undefined, { timeout: 30000 });
    }
  }
}
const stacks = await page.evaluate(() => window.__stack);
console.log(JSON.stringify({ res, stacks }, null, 1));
