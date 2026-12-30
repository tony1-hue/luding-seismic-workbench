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
await page.cdp("Emulation.setDeviceMetricsOverride", { width: 1584, height: 990, deviceScaleFactor: 1, mobile: false });
await page.goto("http://127.0.0.1:8791/");
await page.waitForFunction(() => document.querySelectorAll(".block").length > 0 && document.querySelector("#loading").style.display === "none", undefined, { timeout: 30000 });
await sleep(600);
await page.click('#tabbar .tab[data-tab="attr"]');
await sleep(2500);
const info = await page.evaluate(() => ({
  errs: window.__errs, tab: document.querySelector("#tabbar .tab.on") && document.querySelector("#tabbar .tab.on").textContent,
  methods: document.querySelectorAll("#attrMethods .am-item").length,
  header: (document.querySelector("#attrHead") || {}).innerText,
  params: document.querySelectorAll("#attrParams .ap-row").length,
  waveSub: (document.querySelector("#attrStatus") || {}).innerText,
  res: window.A ? { mid: A.mid, status: A.res && A.res.status, panels: A.res && A.res.panels.length, grid: A.grid, frames: A.frames && A.frames.length, calc: A.calcMs } : null,
  frameBar: (document.querySelector("#attrFrameBar") || {}).innerText && document.querySelector("#attrFrameBar").innerText.replace(/\s+/g, " ").slice(0, 160),
  idx: A.windows && A.windows.length,
}));
console.log(JSON.stringify(info, null, 1));
await shot("attr_01_smoke_1440.png");
console.log("done");

