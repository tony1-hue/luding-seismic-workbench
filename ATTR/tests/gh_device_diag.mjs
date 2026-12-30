const fs = await import("node:fs/promises");
const dev = JSON.parse(await fs.readFile("F:/dsh-lab/B-data/gh_device.json", "utf8"));
const task = await useTaskSpace("gh-upload");
const page = task.page("p1");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
await page.goto("https://github.com/login/device?skip_account_picker=true");
await sleep(2200);
const info = await page.evaluate(() => {
  const forms = [...document.querySelectorAll('form')].map(f => ({ action: f.getAttribute('action'), method: f.getAttribute('method'), id: f.id, inputs: [...f.querySelectorAll('input,button')].map(i => ({ tag: i.tagName, type: i.type, name: i.name, id: i.id, value: (i.value || '').slice(0, 40), cls: (i.className || '').toString().slice(0, 30), hidden: i.type === 'hidden' })) }));
  return { h1: (document.querySelector('h1') || {}).innerText, forms };
});
console.log(JSON.stringify(info).slice(0, 1500));
