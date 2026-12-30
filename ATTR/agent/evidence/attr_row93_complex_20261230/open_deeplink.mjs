const url = "http://127.0.0.1:8787/#attr=%7B%22s%22%3A%22r%22%2C%22row%22%3A93%2C%22ch%22%3A%22Z%22%2C%22m%22%3A%22complex%22%2C%22f%22%3A38%2C%22p%22%3A%7B%22mask_thr%22%3A0.05%2C%22edge_frac%22%3A0.02%2C%22smooth_s%22%3A0.05%2C%22phase_mode%22%3A%22unwrapped%22%7D%2C%22cmp%22%3A%22diff%22%2C%22lock%22%3A%7B%22f%22%3A37%2C%22frame%22%3A%5B1850%2C2050%5D%7D%7D";
const task = await createTaskSpace("attr-row93-complex");
const page = task.page("p1");
await page.goto(url);
// wait until the page has rendered the restored state
await page.waitForFunction(() => {
  const t = document.body ? document.body.innerText : "";
  return t.includes("93") && (t.includes("复地震道") || t.includes("Complex") || t.includes("complex"));
}, undefined, { timeout: 15000 });
const info = await page.evaluate(() => ({
  href: location.href,
  hash: location.hash,
  title: document.title,
  text: document.body.innerText.slice(0, 4000),
}));
console.log(JSON.stringify(info, null, 2));
const shot = await page.screenshot({ path: "F:/dsh-lab/workspace/outputs/seismic-transfer/evidence/attr_row93_complex_20261230/deeplink_frame38.png", fullPage: true });
console.log("screenshot=" + shot);
await task.finish({ keep: [] });
