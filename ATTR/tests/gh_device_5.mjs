const fs = await import("node:fs/promises");
const dev = JSON.parse(await fs.readFile("F:/dsh-lab/B-data/gh_device.json", "utf8"));
const code = dev.user_code.replace("-", "");
const task = await useTaskSpace("gh-upload");
const page = task.page("p1");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
await page.goto("https://github.com/login/device");
await sleep(1800);
let st = await page.evaluate(() => ({ url: location.href, h1: (document.querySelector('h1') || {}).innerText || '', body: document.body.innerText.slice(0, 200) }));
console.log("step1", JSON.stringify(st).slice(0, 300));
if (!/Authorize your device/i.test(st.h1)) {
  // 可能需要 Verify Session 确认
  const hasVerify = await page.evaluate(() => [...document.querySelectorAll('input[type="submit"], button')].some(b => /verify|continue/i.test(b.value || b.innerText || '')));
  if (hasVerify) { await page.evaluate(() => { const b = [...document.querySelectorAll('input[type="submit"], button')].find(x => /verify|continue/i.test(x.value || x.innerText || '')); if (b) b.click(); }); await sleep(2000); }
  st = await page.evaluate(() => ({ url: location.href, h1: (document.querySelector('h1') || {}).innerText || '' }));
  console.log("step2", JSON.stringify(st).slice(0, 300));
}
// 真实键盘输入：逐格点击 + Input.insertText
for (let i = 0; i < code.length; i++) {
  await page.click(`#user-code-${i}`);
  await page.cdp("Input.insertText", { text: code[i] });
  await sleep(120);
}
const vals = await page.evaluate(() => [...document.querySelectorAll('input[id^="user-code-"]')].map(i => i.value).join(''));
console.log("typed", vals);
// 真实点击 Continue 按钮
const bb = await page.evaluate(() => { const b = [...document.querySelectorAll('button')].find(x => /continue/i.test(x.innerText || '')); if (!b) return null; const r = b.getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2 }; });
console.log("btn", JSON.stringify(bb));
if (bb) { await page.mouse.click(bb.x, bb.y); }
await sleep(3000);
const next = await page.evaluate(() => ({ url: location.href, title: document.title, h1: (document.querySelector('h1') || {}).innerText || '', body: document.body.innerText.slice(0, 700) }));
console.log("after", JSON.stringify(next).slice(0, 1200));
const shot = await page.cdp("Page.captureScreenshot", { format: "png" });
await fs.writeFile("F:/dsh-lab/workspace/outputs/seismic-transfer/ATTR/shots/_gh/gh_device5.png", Buffer.from(shot.data, "base64"));
