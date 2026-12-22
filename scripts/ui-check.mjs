// Drives the interface in Microsoft Edge: layers, corners, own templates, batch and export,
// and layout and contrast in both languages and themes.
// Usage: npm install --no-save playwright-core, then node scripts/ui-check.mjs [--screenshots] (writes docs/screenshots)
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";

const root = path.join(import.meta.dirname, "..");
// PLAYWRIGHT_CORE may point to a copy that is installed somewhere else.
const custom = process.env.PLAYWRIGHT_CORE;
const { chromium } = await import(custom ? pathToFileURL(path.join(custom, "index.mjs")).href : "playwright-core");
const shots = process.argv.includes("--screenshots") ? path.join(root, "docs/screenshots") : null;
fs.mkdirSync(path.join(root, "build"), { recursive: true });
const work = fs.mkdtempSync(path.join(root, "build", "ui-check-"));

const python = process.env.PYTHON ?? "python";
// Test pictures: a photo of a box with a fold, and a plain artwork.
const made = spawn(python, ["-c", `
from PIL import Image, ImageDraw, ImageFilter
import sys
from pathlib import Path
out = Path(sys.argv[1])
photo = Image.new("RGB", (1200, 900), (92, 116, 104))
draw = ImageDraw.Draw(photo)
draw.polygon([(250, 150), (950, 110), (980, 800), (230, 780)], fill=(226, 222, 214))
draw.line([(600, 130), (620, 790)], fill=(150, 146, 140), width=26)
draw.line([(240, 470), (965, 430)], fill=(180, 176, 170), width=14)
photo.filter(ImageFilter.GaussianBlur(5)).save(out / "box.jpg", quality=95)
Image.new("RGBA", (400, 300), (220, 30, 60, 255)).save(out / "çıkartma.png")
(out / "broken.png").write_bytes(b"not a picture")
`, work], { cwd: root, stdio: "inherit" });
assert.equal(await new Promise((resolve) => made.once("exit", resolve)), 0);

const server = spawn(python, ["-m", "mockupforge.server", "--port", "0"], {
  cwd: root,
  env: { ...process.env, MOCKUPFORGE_DATA_DIR: path.join(work, "data"), MOCKUPFORGE_QUIET: "1" }
});
server.stderr.pipe(process.stderr);
const url = await new Promise((resolve, reject) => {
  server.stdout.on("data", (chunk) => {
    const match = /running at (\S+)/.exec(String(chunk));
    if (match) resolve(match[1]);
  });
  server.once("exit", () => reject(new Error("The server stopped.")));
});

const browser = await chromium.launch({ channel: "msedge" });
const problems = [];
const step = async (name, run) => {
  await run();
  console.log(`ok   ${name}`);
};

/** Finds text that is hard to read, cut off, outside the window or not translated. */
const inspect = (page) =>
  page.evaluate(() => {
    const found = [];
    const canvas = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
    const rgba = (color) => {
      canvas.clearRect(0, 0, 1, 1);
      canvas.fillStyle = color;
      canvas.fillRect(0, 0, 1, 1);
      const [r, g, b, a] = canvas.getImageData(0, 0, 1, 1).data;
      return [r, g, b, a / 255];
    };
    const over = (top, below) => [0, 1, 2].map((i) => top[i] * top[3] + below[i] * (1 - top[3]));
    const background = (element) => {
      const layers = [];
      for (let e = element; e; e = e.parentElement) {
        layers.push(rgba(getComputedStyle(e).backgroundColor));
        if (layers.at(-1)[3] === 1) break;
      }
      return layers.reverse().reduce((below, top) => over(top, below), [255, 255, 255]);
    };
    const luminance = (rgb) => {
      const [r, g, b] = rgb.map((v) => (v / 255 <= 0.04045 ? v / 255 / 12.92 : ((v / 255 + 0.055) / 1.055) ** 2.4));
      return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    };
    for (const element of document.body.querySelectorAll("*")) {
      const box = element.getBoundingClientRect();
      if (box.width === 0 || element.tagName === "OPTION") continue;
      if (/^(BUTTON|INPUT|SELECT)$/.test(element.tagName)) {
        const name = element.getAttribute("aria-label") || element.labels?.[0]?.textContent || element.textContent;
        if (!name.trim()) found.push(`no name: ${element.id || element.outerHTML.slice(0, 60)}`);
      }
      if (box.right > innerWidth + 1) found.push(`outside: ${element.id || element.className || element.tagName}`);
      const text = [...element.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent.trim()).join("");
      if (!text || element.matches(":disabled")) continue;
      if (/^[a-z]+\.\w+$/.test(text) && element.dataset.i18n) found.push(`not translated: ${text}`);
      const below = background(element);
      const [a, b] = [luminance(over(rgba(getComputedStyle(element).color), below)), luminance(below)];
      const ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
      if (ratio < 4.5) found.push(`contrast ${ratio.toFixed(2)}: ${text.slice(0, 40)}`);
      const clips = getComputedStyle(element).overflowX === "hidden" && !element.title; // A title shows the full text
      if (clips && element.scrollWidth > element.clientWidth + 1) found.push(`cut off: ${text.slice(0, 40)}`);
    }
    if (document.documentElement.scrollWidth > innerWidth) found.push("page scrolls sideways");
    return found;
  });

try {
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, acceptDownloads: true, locale: "en-US" });
  const page = await context.newPage();
  page.setDefaultTimeout(15000);
  page.on("pageerror", (err) => problems.push(`page error: ${err.message}`));
  page.on("console", (msg) => {
    if (/Content Security Policy/.test(msg.text())) problems.push(msg.text());
  });
  page.on("dialog", (dialog) => dialog.accept());

  const button = (name, exact = true) => page.getByRole("button", { name, exact });
  const nav = (name) => page.locator(".nav-tabs").getByRole("button", { name }).click();
  const toast = (text) => page.locator("#toast", { hasText: text }).waitFor();
  const open = async (query) => {
    await page.goto(`${url}/?${query}`);
    await rendered();
  };
  const rendered = () => page.locator("#stage-canvas[aria-busy=false]").waitFor({ state: "attached" });
  /** Reads one pixel (0..1) of the finished preview. */
  const pixel = async (x, y) => {
    await rendered();
    return page.evaluate(([px, py]) => {
      const canvas = document.getElementById("stage-canvas");
      return [...canvas.getContext("2d").getImageData(px * canvas.width, py * canvas.height, 1, 1).data].slice(0, 3);
    }, [x, y]);
  };
  const isRed = ([r, g, b]) => r > 150 && g < 90 && b < 110;

  await open("lang=en&theme=light&template=poster");
  await page.getByLabel("Show Corners").uncheck();

  await step("own artwork replaces the placeholder, layers can be hidden, moved and removed", async () => {
    await page.locator("#input-design-file").setInputFiles(path.join(work, "çıkartma.png"));
    await page.locator(".layer-name", { hasText: "çıkartma.png" }).waitFor();
    assert.equal(await page.locator(".layer").count(), 1);
    assert.ok(isRed(await pixel(0.5, 0.5)));
    await page.getByLabel("Show çıkartma.png").uncheck();
    assert.ok(!isRed(await pixel(0.5, 0.5)));
    await page.getByLabel("Show çıkartma.png").check();
    await button("Add Built-in Emblem").click();
    assert.ok(!isRed(await pixel(0.44, 0.52))); // The emblem's mountain covers the red artwork
    await button("Move sample-emblem.png down").click();
    assert.ok(isRed(await pixel(0.44, 0.52)));
    await button("Remove sample-emblem.png").click();
    assert.equal(await page.locator(".layer").count(), 1);
  });

  await step("a file that is not a picture is explained", async () => {
    await page.locator("#input-design-file").setInputFiles(path.join(work, "broken.png"));
    await toast("not a readable PNG");
    assert.equal(await page.locator(".layer").count(), 1);
  });

  await step("before / after shows the blank product", async () => {
    await page.locator("#rng-split").fill("0");
    assert.ok(!isRed(await pixel(0.5, 0.5)));
    await page.locator("#rng-split").fill("100");
  });

  await step("a corner moves with mouse and keyboard, never into an impossible shape", async () => {
    await page.getByLabel("Show Corners").check();
    const box = await page.locator("#stage-canvas").boundingBox();
    const at = (x, y) => [box.x + x * box.width, box.y + y * box.height];
    const sent = [];
    page.on("request", (req) => req.url().endsWith("/api/render") && sent.push(req.postDataJSON().quad));
    await page.mouse.move(...at(0.25, 0.17));
    await page.mouse.down();
    await page.mouse.move(...at(0.35, 0.3), { steps: 5 });
    await page.mouse.up();
    await pixel(0, 0);
    assert.ok(Math.abs(sent.at(-1)[0][0] - 0.35) < 0.01 && Math.abs(sent.at(-1)[0][1] - 0.3) < 0.01);
    await page.locator("#stage-canvas").press("Shift+ArrowRight");
    await pixel(0, 0);
    assert.ok(Math.abs(sent.at(-1)[0][0] - 0.3625) < 0.01);
    await page.mouse.move(...at(0.3625, 0.3));
    await page.mouse.down();
    await page.mouse.move(...at(0.95, 0.95), { steps: 20 });
    await page.mouse.up();
    await pixel(0, 0);
    assert.ok(sent.at(-1)[0][0] < 0.8);
    assert.ok(await page.locator("#toast.error").isHidden() || !(await page.locator("#toast").innerText()).includes("cannot"));
    await button("Reset Corners").click();
    await page.getByLabel("Show Corners").uncheck();
  });

  await step("the poster frame takes on a chosen color and can be reset", async () => {
    const before = await pixel(0.18, 0.7);
    await button("Terracotta Clay").click();
    const [r, g] = await pixel(0.18, 0.7);
    assert.ok(r > 150 && g < 110, `frame color ${r},${g}`);
    await button("Original").click();
    assert.deepEqual(await pixel(0.18, 0.7), before);
  });

  await step("a file with own size and DPI is downloaded", async () => {
    await page.locator("#out-preset").selectOption("custom");
    await page.locator("#out-width").fill("1200");
    await page.locator("#out-height").fill("900");
    await page.locator("#out-format").selectOption("JPEG");
    const [download] = await Promise.all([page.waitForEvent("download"), button("Download Mockup").click()]);
    assert.equal(download.suggestedFilename(), "mockupforge-poster-custom.jpg");
    const data = fs.readFileSync(await download.path());
    assert.equal(data.readUInt16BE(0), 0xffd8);
  });

  await step("a template is made from a photo with a drawn mask, exported, deleted and imported", async () => {
    await nav("My Templates");
    await page.locator("#input-tpl-photo").setInputFiles(path.join(work, "box.jpg"));
    await page.locator("#tpl-canvas").waitFor();
    await page.getByLabel("Name", { exact: true }).fill("Karton kutu");
    await page.getByLabel("Product mask").selectOption("draw");
    const box = await page.locator("#tpl-canvas").boundingBox();
    for (const [x, y] of [[250, 150], [950, 110], [980, 800], [230, 780]]) {
      await page.mouse.click(box.x + (x / 1200) * box.width, box.y + (y / 900) * box.height);
    }
    if (shots) await page.screenshot({ path: path.join(shots, "my-templates-light-en.png") });
    problems.push(...(await inspect(page)).map((p) => `creator: ${p}`));
    await button("Save Template").click();
    await toast("saved");
    assert.ok(isRed(await pixel(0.4, 0.45)));
    assert.equal(await button("Terracotta Clay").isDisabled(), false);
    await nav("My Templates");
    const [download] = await Promise.all([page.waitForEvent("download"), button("Export: Karton kutu").click()]);
    assert.equal(download.suggestedFilename(), "Karton-kutu.mfpack");
    const pack = path.join(work, "copy.mfpack");
    await download.saveAs(pack);
    await button("Delete: Karton kutu").click();
    await page.getByText("No own templates yet.").waitFor();
    await page.locator("#input-tpl-import").setInputFiles(path.join(work, "broken.png"));
    await toast("not a usable template package");
    await page.locator("#input-tpl-import").setInputFiles(pack);
    await toast("imported");
    await button("Open: Karton kutu").click();
    assert.ok(isRed(await pixel(0.4, 0.45)));
  });

  await step("a batch shows progress, downloads the ZIP and can be cancelled", async () => {
    await nav("Batch Matrix");
    await page.locator("#input-batch-files").setInputFiles([path.join(work, "çıkartma.png"), path.join(work, "çıkartma.png")]);
    await page.getByText("çıkartma.png, çıkartma.png").waitFor();
    assert.equal(await page.locator("#batch-count").innerText(), "8");
    await page.getByRole("checkbox", { name: "Navy Ink" }).uncheck();
    assert.equal(await page.locator("#batch-count").innerText(), "4");
    const [download] = await Promise.all([page.waitForEvent("download"), button("Generate ZIP").click()]);
    assert.ok(fs.statSync(await download.path()).size > 100_000);
    await page.getByText("Finished: 4 of 4").waitFor();
    // Switching the language must not bring back the hint about the emblem.
    await button("Türkçe").click();
    await page.getByText("çıkartma.png, çıkartma.png").waitFor();
    await button("English").click();
    await page.locator("#batch-preset").selectOption("studio_square");
    await button("Generate ZIP").click();
    await button("Cancel").click();
    await page.getByText("Cancelled.").waitFor();
  });

  await step("language and theme are remembered", async () => {
    await button("Türkçe").click();
    await button("Koyu").click();
    await page.goto(url);
    await rendered();
    assert.equal(await page.locator("html").getAttribute("lang"), "tr");
    assert.equal(await page.locator("html").getAttribute("data-theme"), "dark");
  });

  await step("nothing is unreadable, cut off or untranslated", async () => {
    for (const width of [1440, 390]) {
      await page.setViewportSize({ width, height: 1000 });
      for (const lang of ["en", "tr"]) {
        for (const theme of ["light", "dark"]) {
          await open(`lang=${lang}&theme=${theme}&template=tshirt`);
          await page.locator("#out-preset").selectOption("custom");
          for (const view of ["studio", "batch", "creator"]) {
            await page.locator(`[data-tab=${view}]`).click();
            const found = await inspect(page);
            problems.push(...found.map((p) => `${view} ${width} ${lang} ${theme}: ${p}`));
          }
        }
      }
    }
  });

  if (shots) {
    await page.setViewportSize({ width: 1440, height: 1000 });
    for (const [file, query, view] of [
      ["studio-light-en", "lang=en&theme=light&template=tshirt", "studio"],
      ["studio-dark-tr", "lang=tr&theme=dark&template=mug", "studio"],
      ["studio-poster-perspective", "lang=en&theme=light&template=poster", "studio"],
      ["batch-dark-tr", "lang=tr&theme=dark", "batch"]
    ]) {
      await open(query);
      await page.locator(`[data-tab=${view}]`).click();
      await rendered();
      await page.screenshot({ path: path.join(shots, `${file}.png`) });
    }
  }
  assert.deepEqual([...new Set(problems)], []);
  console.log("All interface checks passed.");
} finally {
  await browser.close();
  server.kill();
  await new Promise((resolve) => (server.exitCode === null && server.signalCode === null ? server.once("exit", resolve) : resolve()));
  fs.rmSync(work, { recursive: true, force: true });
}
