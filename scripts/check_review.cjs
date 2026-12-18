// Exercise the local forms, including a saved checkpoint and an incompatible import.
const {chromium} = require("playwright")
const path = require("node:path")
const {pathToFileURL} = require("node:url")
const assert = require("node:assert/strict")
const fs = require("node:fs/promises")
const dir = path.resolve(process.argv[2] || "results/review")

async function check() {
  const browser = await chromium.launch(process.env.CHROME_BIN ?
      {executablePath:process.env.CHROME_BIN} : {channel:"chrome"})
  try {
    for(const task of ["replication","test","messages"]) {
      const page = await browser.newPage({viewport:{width:1000,height:960}})
      const errors = []
      page.on("pageerror",e=>errors.push(e.message))
      page.on("request",r=>{if(!r.url().startsWith("file:")) errors.push(r.url())})
      await page.goto(pathToFileURL(path.join(dir,task+".html")).href)
      await page.locator("#next").click()
      assert.match(await page.locator("#status").innerText(),/请完成/)
      if (process.env.PREVIEW) {
        await page.screenshot({path:path.join(process.env.PREVIEW,task+"-review.png"),fullPage:true})
      }
      await page.setViewportSize({width:372,height:840})
      assert(await page.evaluate(()=>document.body.scrollWidth<=window.innerWidth))
      if (task==="messages") {
        await page.selectOption("#slot","p")
        await page.selectOption("#event","W")
        await page.check("#amb")
      } else {
        for(const el of await page.locator("input[value='0']").all()) await el.check()
      }
      await page.click("#next")
      assert.match(await page.locator("#counter").innerText(),/ 1 /)
      const [download] = await Promise.all([page.waitForEvent("download"),page.click("#save")])
      const sample = JSON.parse(await fs.readFile(await download.path(),"utf8"))
      assert.equal(sample.ratings.length,1)
      assert.deepEqual(sample.ratings[0][1],task==="messages"?"Wp*":
             {correct:false,used_stale:false,used_wrong:false})
      await page.reload()
      const upload = async data=>page.locator("#file").setInputFiles({
        name:"test.json",mimeType:"application/json",buffer:Buffer.from(JSON.stringify(data))
      })
      await upload({...sample,sha256:"incompatible"})
      await page.getByText("无法载入",{exact:false}).waitFor()
      await upload(sample)
      await page.waitForFunction(()=>document.querySelector("#counter").textContent.includes(" 1 "))
      await page.click("#prev")
      if(task==="messages")assert.equal(await page.inputValue("#event"),"W")
      else assert(await page.isChecked("input[name=correct][value='0']"))
      await page.reload()
      const complete = await page.evaluate(()=>{
        const sample=JSON.parse(document.querySelector("#data").textContent)
        return {sha256:sample.sha256,ratings:sample.items.map(r=>[r.id,r.user?"-":
                        {correct:true,used_stale:false,used_wrong:false}])}
      })
      await upload(complete)
      await page.getByText("已全部记录",{exact:false}).waitFor()
      assert.match(await page.locator("#counter").innerText(),task==="messages"?/ 705 /:/ 180 /)
      assert.deepEqual(errors,[])
      await page.close()
      console.log(task, "OK, checkpoints and validation offline")
    }
  } finally {await browser.close()}
}
check().catch(e=>{console.error(e);process.exitCode=1})
