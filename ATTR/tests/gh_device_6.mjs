const fs = await import("node:fs/promises");
const dev = JSON.parse(await fs.readFile("F:/dsh-lab/B-data/gh_device.json", "utf8"));
const code = dev.user_code.replace("-", "");
const task = await useTaskSpace("gh-upload");
const page = task.page("p1");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let st = await page.evaluate(() => ({ url: location.href, h1: (document.querySelector('h1') || {}).innerText || '', vals: [...document.querySelectorAll('input[id^="user-code-"]')].map(i => i.value).join('') }));
console.log("state", JSON.stringify(st));
if (!/Authorize your device/i.test(st.h1)) {
  await page.goto("https://github.com/login/device?skip_account_picker=true"); await sleep(2000);
  st = await page.evaluate(() => ({ url: location.href, h1: (document.querySelector('h1') || {}).innerText || '', vals: [...document.querySelectorAll('input[id^="user-code-"]')].map(i => i.value).join('') }));
  console.log("state2", JSON.stringify(st));
}
// 清空
await page.evaluate(() => { const setV = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set; for (const el of document.querySelectorAll('input[id^="user-code-"]')) { setV.call(el, ''); el.dispatchEvent(new Event('input', { bubbles: true })); } });
await sleep(200);
// 真实点击第一格
try { await page.click('#user-code-0'); } catch (e) { console.log('click0 err', String(e.message).slice(0, 80)); }
await sleep(200);
for (const ch of code) { await page.cdp("Input.insertText", { text: ch }); await sleep(140); }
const vals = await page.evaluate(() => [...document.querySelectorAll('input[id^="user-code-"]')].map(i => i.value).join(''));
console.log("typed", vals);
const bb = await page.evaluate(() => { const b = [...document.querySelectorAll('button')].find(x => /continue/i.test(x.innerText || '')); if (!b) return null; const r = b.getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2, vis: r.width > 0 }; });
console.log("btn", JSON.stringify(bb));
if (bb && bb.vis) await page.mouse.click(bb.x, bb.y);
await sleep(3000);
const next = await page.evaluate(() => ({ url: location.href, title: document.title, h1: (document.querySelector('h1') || {}).innerText || '', body: document.body.innerText.slice(0, 800), btns: [...document.querySelectorAll('button, input[type="submit"], a.btn')].map(b => ((b.innerText || b.value || '')).trim()).filter(Boolean).slice(0, 10) }));
console.log("after", JSON.stringify(next).slice(0, 1500));
const shot = await page.cdp("Page.captureScreenshot", { format: "png" });
await fs.writeFile("F:/dsh-lab/workspace/outputs/seismic-transfer/ATTR/shots/_gh/gh_device6.png", Buffer.from(shot.data, "base64"));
