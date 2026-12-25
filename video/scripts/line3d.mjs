// Footage of line L2 running in Open Industry Project, taken from the app's own window through its debugging port.
// Start the desktop app on a copy of factory/l2 first (video/README.md), then: node video/scripts/line3d.mjs
import { execFileSync } from "node:child_process";
import { unlinkSync } from "node:fs";
import puppeteer from "puppeteer-core";

const out = new URL("../public/", import.meta.url).pathname;
const wait = (s) => new Promise((r) => setTimeout(r, s * 1000));

// Camera and the point it looks at, in metres: the belt runs along +x from the feed.
const shots = {
  "line-overview": { px: -0.3, py: 3.2, pz: 5.2, tx: 4.2, ty: 0.5, tz: 0 },
  "line-stations": { px: 1.6, py: 1.9, pz: 2.2, tx: 3.3, ty: 0.85, tz: 0 },
};

const browser = await puppeteer.connect({
  browserURL: "http://127.0.0.1:9333",
  defaultViewport: null,
});
const page = (await browser.pages())[0];

for (const [name, pose] of Object.entries(shots)) {
  await page.evaluate((pose) => {
    const key = "oip-web/viewport-state";
    const saved = JSON.parse(localStorage.getItem(key));
    localStorage.setItem(
      key,
      JSON.stringify(
        saved.map((s) => ({
          ...s,
          pose,
          projection: "perspective",
          auto: false,
        })),
      ),
    );
    Storage.prototype.setItem = () => {}; // or leaving the page writes the old camera back
  }, pose);
  await page.reload();
  await wait(9);
  await page.evaluate(() =>
    document
      .querySelector(
        'button[title^="Start Simulation"], button[aria-label^="Start Simulation"]',
      )
      .click(),
  );
  await wait(170); // the first unit jams for a minute; after that the stations fill
  // Leave only the 3D view: hide everything that is not the canvas or one of its parents.
  const clip = await page.evaluate(() => {
    const canvas = [...document.querySelectorAll("canvas")].sort(
      (a, b) => b.clientWidth * b.clientHeight - a.clientWidth * a.clientHeight,
    )[0];
    for (let el = canvas; el.parentElement; el = el.parentElement) {
      for (const other of el.parentElement.children)
        if (other !== el) other.style.visibility = "hidden";
    }
    const r = canvas.getBoundingClientRect();
    return {
      x: r.x,
      y: r.y,
      width: Math.floor(r.width / 2) * 2,
      height: Math.floor(r.height / 2) * 2,
    };
  });
  const recorder = await page.screencast({
    path: `${out}${name}.webm`,
    crop: clip,
  });
  await wait(20);
  await recorder.stop();
  // The recording has no length in its header; the video tool needs one.
  execFileSync("ffmpeg", [
    "-loglevel",
    "error",
    "-y",
    "-i",
    `${out}${name}.webm`,
    "-crf",
    "18",
    "-pix_fmt",
    "yuv420p",
    `${out}${name}.mp4`,
  ]);
  unlinkSync(`${out}${name}.webm`);
  console.log(name, clip);
}
browser.disconnect();
