const task = await useTaskSpace("gh-upload");
const page = task.page("p1");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const info = await page.evaluate(() => ({ url: location.href, inputs: [...document.querySelectorAll('input')].map(i => ({ id: i.id, name: i.name, type: i.type, ph: i.placeholder, auto: i.autocomplete })).slice(0, 12) }));
console.log(JSON.stringify(info).slice(0, 700));
await page.evaluate(() => {
  const el = document.querySelector('#oauth_device_code, input[name="oauth_device_code"], input[name="device_code"], input[type="text"], input:not([type])');
  if (el) { el.focus(); el.value = 'E114-ABB4'; el.dispatchEvent(new Event('input', { bubbles: true })); el.dispatchEvent(new Event('change', { bubbles: true })); }
});
await sleep(300);
// 点击 Continue
await page.evaluate(() => { const b = [...document.querySelectorAll('button')].find(x => /continue/i.test(x.innerText || '')); if (b) b.click(); });
await sleep(2200);
const next = await page.evaluate(() => ({ url: location.href, title: document.title, h1: (document.querySelector('h1') || {}).innerText || '', body: document.body.innerText.slice(0, 700), btns: [...document.querySelectorAll('button, input[type="submit"]')].map(b => ((b.innerText || b.value || '')).trim()).filter(Boolean).slice(0, 8) }));
console.log(JSON.stringify(next).slice(0, 1400));
const shot = await page.cdp("Page.captureScreenshot", { format: "png" });
const fs = await import("node:fs/promises");
await fs.writeFile("F:/dsh-lab/workspace/outputs/seismic-transfer/ATTR/shots/_gh/gh_device2.png", Buffer.from(shot.data, "base64"));
