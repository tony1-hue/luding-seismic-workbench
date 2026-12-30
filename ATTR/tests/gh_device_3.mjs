const task = await useTaskSpace("gh-upload");
const page = task.page("p1");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const code = "E114ABB4";
await page.evaluate((code) => {
  for (let i = 0; i < code.length; i++) {
    const el = document.querySelector(`#user-code-${i}`);
    if (!el) continue;
    el.focus(); el.value = code[i];
    el.dispatchEvent(new Event('input', { bubbles: true }));
    el.dispatchEvent(new Event('change', { bubbles: true }));
    el.dispatchEvent(new KeyboardEvent('keyup', { bubbles: true, key: code[i] }));
  }
}, code);
await sleep(500);
const vals = await page.evaluate(() => [...document.querySelectorAll('input[id^="user-code-"]')].map(i => i.value).join(''));
console.log('filled:', vals);
await page.evaluate(() => { const b = [...document.querySelectorAll('button')].find(x => /continue/i.test(x.innerText || '')); if (b) b.click(); });
await sleep(2600);
const next = await page.evaluate(() => ({ url: location.href, title: document.title, h1: (document.querySelector('h1') || {}).innerText || '', body: document.body.innerText.slice(0, 800), btns: [...document.querySelectorAll('button, input[type="submit"]')].map(b => ((b.innerText || b.value || '')).trim()).filter(Boolean).slice(0, 10) }));
console.log(JSON.stringify(next).slice(0, 1500));
