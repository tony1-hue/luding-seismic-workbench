const fs = await import("node:fs/promises");
const dev = JSON.parse(await fs.readFile("F:/dsh-lab/B-data/gh_device.json", "utf8"));
const raw = dev.user_code; // e.g. 17E9-9A78
const parts = raw.split("-"); const chars = (parts[0] + parts[1]).split("");
const task = await useTaskSpace("gh-upload");
const page = task.page("p1");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
console.log('code', raw);
const filled = await page.evaluate(({ chars }) => {
  const setV = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
  const boxes = [...document.querySelectorAll('input[name^="user-code-"]')];
  const idx = [0, 1, 2, 3, 5, 6, 7, 8];
  boxes.forEach(b => { if (b.name === 'user-code-4') { setV.call(b, '-'); b.dispatchEvent(new Event('input', { bubbles: true })); } });
  idx.forEach((bi, k) => { const b = document.getElementById('user-code-' + bi); if (b) { setV.call(b, chars[k]); b.dispatchEvent(new Event('input', { bubbles: true })); } });
  return boxes.map(b => b.value).join('');
}, { chars });
console.log('filled join', filled);
await sleep(300);
const bb = await page.evaluate(() => { const b = [...document.querySelectorAll('input[type="submit"], button')].find(x => /continue/i.test(x.value || x.innerText || '')); const r = b.getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2, vis: r.width > 0 }; });
console.log('btn', JSON.stringify(bb));
await page.mouse.click(bb.x, bb.y);
await sleep(3200);
const next = await page.evaluate(() => ({ url: location.href, title: document.title, h1: (document.querySelector('h1') || {}).innerText || '', body: document.body.innerText.slice(0, 800), btns: [...document.querySelectorAll('button, input[type="submit"], a.btn')].map(b => ((b.innerText || b.value || '')).trim()).filter(Boolean).slice(0, 10) }));
console.log('after', JSON.stringify(next).slice(0, 1500));
const shot = await page.cdp("Page.captureScreenshot", { format: "png" });
await fs.writeFile("F:/dsh-lab/workspace/outputs/seismic-transfer/ATTR/shots/_gh/gh_device10.png", Buffer.from(shot.data, "base64"));
