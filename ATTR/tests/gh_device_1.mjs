const task = await useTaskSpace("gh-upload");
const page = task.page("p1");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
await page.goto("https://github.com/login/device");
await sleep(1800);
const before = await page.evaluate(() => ({ url: location.href, title: document.title, inputs: [...document.querySelectorAll('input')].map(i => ({ id: i.id, name: i.name, type: i.type, ph: i.placeholder })).slice(0, 8), btn: [...document.querySelectorAll('button')].map(b => (b.innerText || '').trim()).slice(0, 6) }));
console.log(JSON.stringify(before).slice(0, 600));
// 填设备码
const inputSel = 'input#oauth_device_code, input[name="oauth_device_code"], input[name="code"], input[type="text"]';
await page.evaluate((sel) => { const el = document.querySelector(sel); if (el) { el.focus(); el.value = "E114-ABB4"; el.dispatchEvent(new Event('input', { bubbles: true })); } }, inputSel);
await sleep(300);
// 提交表单
await page.evaluate(() => { const f = document.querySelector('form'); if (f) f.submit ? f.submit() : f.requestSubmit(); });
await sleep(2500);
const after = await page.evaluate(() => ({ url: location.href, title: document.title, h1: (document.querySelector('h1') || {}).innerText || '', btns: [...document.querySelectorAll('button, input[type="submit"]')].map(b => ((b.innerText || b.value || '')).trim()).filter(Boolean).slice(0, 10), body: document.body.innerText.slice(0, 500) }));
console.log(JSON.stringify(after).slice(0, 1200));
