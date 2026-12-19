// Check the reader's entry point and the three report examples from disk, without a server.
const assert = require("node:assert/strict")
const fs = require("node:fs")
const path = require("node:path")
const { pathToFileURL } = require("node:url")
const { chromium } = require("playwright")

async function check() {
  const folder = path.resolve(process.argv[2] || path.join(__dirname, "../results/delivery"))
  const opts = process.env.CHROME_BIN ? { executablePath: process.env.CHROME_BIN } : { channel: "chrome" }
  const browser = await chromium.launch({ ...opts, headless: true, args: ["--disable-gpu"] })
  try {
    const page = await browser.newPage()
    const errors = []
    page.on("pageerror", e => errors.push(e.message))
    page.on("request", r => { if (!r.url().startsWith("file:")) errors.push(r.url()) })
    page.setDefaultTimeout(5000)
    const home = pathToFileURL(path.join(folder, "index.html")).href
    await page.goto(home)
    const targets = await page.locator("a").evaluateAll(links => links.map(a => a.getAttribute("href")))
    assert.equal(targets.length, 12)
    for (const link of targets) {
      const [file] = link.split("#")
      assert.equal(path.basename(file), file)
      assert.ok(fs.statSync(path.join(folder, file)).isFile())
    }
    for (const lang of ["zh-CN", "en"]) {
      assert.equal(await page.locator("html").getAttribute("lang"), lang)
      for (const width of [1200, 850, 812, 700, 390, 320]) {
        await page.setViewportSize({width, height: 950})
        assert.equal(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), 0)
        assert.equal(await page.locator("a:visible").count(), 12)
        assert.equal(await page.locator("footer:visible").count(), 1)
      }
      await page.locator("#switch").click()
    }
    for (const target of targets.filter(x => x.includes("#"))) {
      await page.goto(home)
      await page.locator('a[href="' + target + '"]').click()
      await page.waitForFunction(id => document.querySelector("#detail .tag")?.textContent.includes(id),
                                 target.split("#")[1])
      assert.equal(await page.locator(".q").count(), 1571)
    }
    assert.deepEqual(errors, [])
    console.log("Landing page verified in two languages and six widths. Three direct examples opened offline.")
  } finally {
    await browser.close()
  }
}
check().catch(e => { console.error(e); process.exitCode = 1 })
