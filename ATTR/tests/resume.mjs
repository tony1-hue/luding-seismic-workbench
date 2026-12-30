const task = await takeOverTaskSpace("seismic-attr");
const page = task.page("p1");
console.log("url", page.url && page.url());
console.log("state", JSON.stringify(await page.evaluate(() => ({ errs: window.__errs, res: A.res && A.res.status }))));
