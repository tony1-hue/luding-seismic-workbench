const task = await useTaskSpace("gh-upload");
const page = task.page("p1");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const r = await page.evaluate(() => {
  const b = [...document.querySelectorAll('button, input[type="submit"]')].find(x => /authorize github/i.test((x.innerText || x.value || '').trim()));
  if (!b) return 'no button';
  const f = b.closest('form');
  return { type: b.type, formAction: f ? f.getAttribute('action') : null, inputs: f ? [...f.querySelectorAll('input')].map(i => i.name + '=' + String(i.value).slice(0, 12)) : [] };
});
console.log(JSON.stringify(r));
await page.evaluate(() => {
  const b = [...document.querySelectorAll('button, input[type="submit"]')].find(x => /authorize github/i.test((x.innerText || x.value || '').trim()));
  if (b) { if (b.closest('form')) b.closest('form').requestSubmit(b); else b.click(); }
});
await sleep(3500);
const n = await page.evaluate(() => ({ url: location.href, h1: (document.querySelector('h1') || {}).innerText || '', body: document.body.innerText.slice(0, 500) }));
console.log('after', JSON.stringify(n).slice(0, 700));
