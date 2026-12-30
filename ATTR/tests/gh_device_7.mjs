const fs = await import("node:fs/promises");
const task = await useTaskSpace("gh-upload");
const page = task.page("p1");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const info = await page.evaluate(() => {
  const all = [...document.querySelectorAll('button, input[type="submit"], a.btn, [role="button"]')];
  return all.map((b, i) => { const r = b.getBoundingClientRect(); return { i, tag: b.tagName, type: b.type || '', text: (b.innerText || b.value || '').trim().slice(0, 30), id: b.id, cls: b.className.slice(0, 40), box: [Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height)] }; });
});
console.log(JSON.stringify(info));
const clicked = await page.evaluate(() => {
  const cand = [...document.querySelectorAll('button, input[type="submit"]')].find(b => /continue/i.test((b.innerText || b.value || '')));
  if (cand) { cand.click(); return cand.tagName + ':' + (cand.value || cand.innerText || '').trim(); }
  return null;
});
console.log('clicked', clicked);
await sleep(3500);
const next = await page.evaluate(() => ({ url: location.href, title: document.title, h1: (document.querySelector('h1') || {}).innerText || '', body: document.body.innerText.slice(0, 900), btns: [...document.querySelectorAll('button, input[type="submit"], a.btn')].map(b => ((b.innerText || b.value || '')).trim()).filter(Boolean).slice(0, 12) }));
console.log("after", JSON.stringify(next).slice(0, 1800));
const shot = await page.cdp("Page.captureScreenshot", { format: "png" });
await fs.writeFile("F:/dsh-lab/workspace/outputs/seismic-transfer/ATTR/shots/_gh/gh_device7.png", Buffer.from(shot.data, "base64"));
