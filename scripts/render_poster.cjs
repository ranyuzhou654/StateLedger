// Print each local poster only after checking the actual browser font metrics.
const { chromium } = require("playwright")
const path = require("node:path")
const { pathToFileURL } = require("node:url")
const assert = require("node:assert/strict")
const root = path.resolve(process.argv[2] || path.join(__dirname, "../docs/poster"))

function inspect() {
  function box(e) { return e.getBoundingClientRect() }
  return [...document.querySelectorAll(".sheet")].map(sheet => {
    const footer = box(sheet.querySelector("footer"))
    const main = box(sheet.querySelector("main"))
    const bounds = box(sheet)
    const blocks = [...sheet.querySelectorAll("section")]
    const tails = [...sheet.querySelectorAll(".column")].map(c => box(c.lastElementChild).bottom)
    if (!tails.length) tails.push(box(blocks.at(-1)).bottom)
    const offending = []
    for (const block of blocks) {
      const edge = box(block)
      for (const el of block.querySelectorAll("table,td,th,svg,svg text,h2,p")) {
        if (!el.getClientRects().length) continue
        const b = box(el)
        if (b.left < edge.left - 2 || b.right > edge.right + 2 || b.bottom > edge.bottom + 2
          || b.top < edge.top - 2 || (el instanceof HTMLElement && el.scrollWidth > el.clientWidth + 2)) {
          offending.push(el.textContent.trim().slice(0, 50))
        }
      }
      if (edge.top < main.top || edge.bottom > footer.top - 6) offending.push(block.querySelector("h2").textContent)
    }
    if (footer.bottom > bounds.bottom + 1 || sheet.scrollWidth > sheet.clientWidth + 1) offending.push("sheet")
    return { free: tails.map(y => Math.round(footer.top - y)), offending }
  })
}

async function render() {
  const opts = process.env.CHROME_BIN ? { executablePath: process.env.CHROME_BIN } : { channel: "chrome" }
  const browser = await chromium.launch({ ...opts, headless: true })
  try {
    const page = await browser.newPage({ viewport: { width: 3200, height: 2280 } })
    const remote = []
    page.on("request", request => { if (!request.url().startsWith("file:")) remote.push(request.url()) })
    await page.emulateMedia({ media: "print" })
    const errors = []
    for (const stem of ["stateledger", "stateledger_zh", "stateledger_a4", "stateledger_a4_zh"]) {
      const file = path.join(root, stem)
      await page.goto(pathToFileURL(file + ".html").href)
      await page.evaluate(() => document.fonts.ready)
      const checks = await page.evaluate(inspect)
      assert.equal(checks.length, stem.includes("_a4") ? 4 : 1)
      console.log(stem, JSON.stringify(checks))
      if (checks.some(r => r.offending.length)) {
        errors.push(stem)
        continue
      }
      assert.deepEqual(remote, [])
      await page.pdf({ path: file + ".pdf", preferCSSPageSize: true, printBackground: true, tagged: true })
      if (stem === "stateledger") {
        await page.locator(".sheet").screenshot({ path: file + ".png" })
      }
    }
    assert.deepEqual(errors, [], "Check the layout and local fonts before printing")
  } finally {
    await browser.close()
  }
}

render().catch(e => { console.error(e); process.exitCode = 1 })
