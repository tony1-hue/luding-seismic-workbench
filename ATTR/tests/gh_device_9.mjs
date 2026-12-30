const fs = await import("node:fs/promises");
const dev = JSON.parse(await fs.readFile("F:/dsh-lab/B-data/gh_device.json", "utf8"));
const code = dev.user_code.replace("-", "");
const task = await useTaskSpace("gh-upload");
const page = task.page("p1");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
await page.goto("https://github.com/login/device?skip_account_picker=true");
await sleep(2200);
console.log('h1', await page.evaluate(() => (document.querySelector('h1') || {}).innerText || ''), 'code', dev.user_code);
await page.evaluate(() => { const setV = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set; for (const el of document.querySelectorAll('input[id^="user-code-"]')) { setV.call(el, ''); el.dispatchEvent(new Event('input', { bubbles: true })); } });
await sleep(200);
const bb0 = await page.evaluate(() => { const el = document.querySelector('#user-code-0'); const r = el.getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2 }; });
await page.mouse.click(bb0.x, bb0.y);
await sleep(200);
for (const ch of code) {
  await page.cdp("Input.dispatchKeyEvent", { type: "keyDown", text: ch, key: ch, windowsVirtualKeyCode: ch.toUpperCase().charCodeAt(0), nativeVirtualKeyCode: ch.toUpperCase().charCodeAt(0) });
  await page.cdp("Input.dispatchKeyEvent", { type: "keyUp", key: ch, windowsVirtualKeyCode: ch.toUpperCase().charCodeAt(0), nativeVirtualKeyCode: ch.toUpperCase().charCodeAt(0) });
  await sleep(120);
}
const vals = await page.evaluate(() => [...document.querySelectorAll('input[id^="user-code-"]')].map(i => i.value).join(''));
console.log('vals', vals);
const bb = await page.evaluate(() => { const b = [...document.querySelectorAll('input[type="submit"], button')].find(x => /continue/i.test(x.value || x.innerText || '')); const r = b.getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2 }; });
await page.mouse.click(bb.x, bb.y);
await sleep(3200);
const next = await page.evaluate(() => ({ url: location.href, h1: (document.querySelector('h1') || {}).innerText || '', body: document.body.innerText.slice(0, 700), btns: [...document.querySelectorAll('button, input[type="submit"], a.btn')].map(b => ((b.innerText || b.value || '')).trim()).filter(Boolean).slice(0, 10) }));
console.log('after', JSON.stringify(next).slice(0, 1400));
const shot = await page.cdp("Page.captureScreenshot", { format: "png" });
await fs.writeFile("F:/dsh-lab/workspace/outputs/seismic-transfer/ATTR/shots/_gh/gh_device9.png", Buffer.from(shot.data, "base64"));
