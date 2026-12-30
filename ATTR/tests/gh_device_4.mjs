const task = await useTaskSpace("gh-upload");
const page = task.page("p1");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const code = "E114ABB4";
const r0 = await page.evaluate((code) => {
  const setV = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
  for (let i = 0; i < code.length; i++) {
    const el = document.querySelector(`#user-code-${i}`); if (!el) continue;
    el.focus(); setV.call(el, code[i]);
    el.dispatchEvent(new Event('input', { bubbles: true }));
  }
  const errs = [...document.querySelectorAll('[role="alert"], .error, .flash-error, [class*="error"]')].map(x => (x.innerText || '').trim()).filter(Boolean).slice(0, 4);
  return { vals: [...document.querySelectorAll('input[id^="user-code-"]')].map(i => i.value).join(''), errs };
}, code);
console.log(JSON.stringify(r0));
await sleep(300);
await page.evaluate(() => { const b = [...document.querySelectorAll('button')].find(x => /continue/i.test(x.innerText || '')); if (b) b.click(); });
await sleep(3000);
const next = await page.evaluate(() => ({ url: location.href, title: document.title, h1: (document.querySelector('h1') || {}).innerText || '', body: document.body.innerText.slice(0, 900), btns: [...document.querySelectorAll('button, input[type="submit"]')].map(b => ((b.innerText || b.value || '')).trim()).filter(Boolean).slice(0, 10) }));
console.log(JSON.stringify(next).slice(0, 1600));
const shot = await page.cdp("Page.captureScreenshot", { format: "png" });
const fs = await import("node:fs/promises");
await fs.writeFile("F:/dsh-lab/workspace/outputs/seismic-transfer/ATTR/shots/_gh/gh_device3.png", Buffer.from(shot.data, "base64"));
