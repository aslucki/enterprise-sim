// Screenshots of the running ERPNext for the video. Read-only apart from logging in.
// node --env-file=infra/erpnext/.env video/scripts/capture.mjs
import puppeteer from "puppeteer-core";

const base = `http://localhost:${process.env.ERP_PORT || 8080}`;
const out = new URL("../public/", import.meta.url).pathname;
const browser = await puppeteer.launch({
  executablePath: "/usr/bin/google-chrome",
  headless: true,
});
const page = await browser.newPage();
await page.setViewport({ width: 1600, height: 900, deviceScaleFactor: 1.5 });
// The containers may run on the computer's clock; "overdue" is judged by the browser, so give it the company's date.
await page.evaluateOnNewDocument((at) => {
  const offset = at - Date.now();
  const Real = Date;
  globalThis.Date = class extends Real {
    constructor(...args) {
      super(...(args.length ? args : [Real.now() + offset]));
    }
    static now() {
      return Real.now() + offset;
    }
  };
}, Date.parse("2026-09-04T08:00:00"));
await page.goto(`${base}/login`);
const status = await page.evaluate(async (pwd) => {
  const r = await fetch("/api/method/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ usr: "Administrator", pwd }),
  });
  return r.status;
}, process.env.ADMIN_PASSWORD);
if (status !== 200) throw new Error(`login failed: ${status}`);

async function latest(doctype) {
  return page.evaluate(async (d) => {
    const r = await fetch(
      `/api/resource/${d}?filters=[["docstatus","=",1]]&order_by=creation desc&limit_page_length=1`,
    );
    return (await r.json()).data[0].name;
  }, doctype);
}

async function shot(path, name) {
  await page.goto(base + path, { waitUntil: "networkidle2", timeout: 60000 });
  await new Promise((r) => setTimeout(r, 6000));
  await page.screenshot({ path: `${out}${name}.png` });
}

await shot("/app/sales-order", "sales-orders");
await shot(
  `/app/purchase-order/${await latest("Purchase Order")}`,
  "purchase-order",
);
await shot("/app/work-order", "work-orders");
await browser.close();
