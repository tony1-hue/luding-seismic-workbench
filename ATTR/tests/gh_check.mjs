const task = await createTaskSpace("gh-upload");
const page = task.page("p1");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
await page.cdp("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
await page.goto("https://github.com/");
await sleep(2500);
const info = await page.evaluate(() => ({
  title: document.title, url: location.href,
  hasSignIn: !!document.querySelector('a[href="/login"]'),
  hasDashboard: !!document.querySelector('a[href="/dashboard"]'),
  headerLinks: [...document.querySelectorAll('header a')].slice(0, 12).map(a => (a.getAttribute('href') || '') + ':' + (a.innerText || '').trim().slice(0, 20)),
  meta: (document.querySelector('meta[name="user-login"]') || {}).content || null,
  flash: (document.querySelector('.flash') || {}).innerText || '',
}));
console.log(JSON.stringify(info));
const shot = await page.cdp("Page.captureScreenshot", { format: "png" });
const fs = await import("node:fs/promises");
await fs.mkdir("F:/dsh-lab/workspace/outputs/seismic-transfer/ATTR/shots/_gh", { recursive: true });
await fs.writeFile("F:/dsh-lab/workspace/outputs/seismic-transfer/ATTR/shots/_gh/gh_home.png", Buffer.from(shot.data, "base64"));
