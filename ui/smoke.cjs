// Run after vite build with playwright-core and Edge installed.
const {chromium}=require("playwright-core")
const assert=require("node:assert/strict")
const path=require("node:path")

async function run(){
  const browser=await chromium.launch({channel:"msedge",headless:true})
  try{
    const page=await browser.newPage({viewport:{width:968,height:645}})
    page.setDefaultTimeout(5000)
    const errors=[]
    page.on("pageerror",e=>{errors.push(e);console.error(e)})
    await page.route("https://pulse.test/**",route=>{
      const file=path.basename(route.request().url())
      return route.fulfill({path:path.join(__dirname,"host/dist",file==="index.html"?"":"assets",file)})
    })
    await page.addInitScript(()=>{
      window.calls=[]
      window.chrome.webview={
        addEventListener(_,fn){this.emit=payload=>fn({data:JSON.stringify(payload)})},
        postMessage(payload){
          const d=JSON.parse(payload)
          calls.push(d)
          if(d.op==="init"){
            this.emit({kind:"library",items:["First","Second","Third"].map((title,i)=>({
              title,artist:"Test",id:String(i),bpm:120,detected_bpm:120,key:"8A",duration:120,energy:60+i,
              eligible:true,state:"Ready",rating:4,peaks:[120,150,125],fingerprint:String(i)})),profile:"Auto",missing:[]})
            this.emit({kind:"crates",crates:[{id:"local",name:"Pair",tracks:["0","2"]}]})
            this.emit({kind:"track",index:0,row:{wave:btoa("xabc".repeat(500)),anchor:0,phase:0,source:"audio",
              cues:[{pad:1,name:"IN",color:"cc0000",ms:500,score:.9}],base:[],segments:[],offsets:[],sections:[]}})
          }
          if(d.op==="check_updates")this.emit({kind:"update",status:"available",tag:"v2.2.0",size:75000000})
          if(d.op==="mix")this.emit({kind:"pairs",pairs:[{out_index:0,in_index:2,tempo_change:0,bars:8,bass:[],blend:{overlap_bars:[]}}]})
        }
      }
    })
    await page.goto("https://pulse.test/index.html")
    if(process.env.PULSE_UI_CAPTURE)await page.screenshot({path:process.env.PULSE_UI_CAPTURE})
    await page.getByLabel("Smart crate").selectOption("smart:duplicates")
    await page.getByText("No matching tracks").waitFor()
    await page.getByLabel("Smart crate").selectOption("smart:favorites")
    assert.equal(await page.locator(".track").count(),3)
    await page.getByLabel("Options for First").click()
    await page.getByText("Rating and tags").click()
    await page.getByLabel("Local tags").fill("warmup")
    await page.getByText("Save details").click()
    assert.equal(await page.evaluate(()=>calls.at(-1).tags),"warmup")
    await page.getByText("Pair",{exact:false}).first().click()
    await page.getByText("Next to save").click()
    const last=()=>page.evaluate(()=>calls.at(-1))
    assert.equal((await last()).index,2)
    await page.getByLabel("Nudge size").selectOption("10 ms")
    await page.getByLabel("Nudge forward").click()
    assert.equal((await last()).ms,510)
    await page.keyboard.press("Control+y")
    assert.equal((await last()).op,"redo")
    await page.getByRole("button",{name:"8",exact:true}).click()
    assert.equal((await last()).end,4000)
    await page.getByRole("tab",{name:"Transitions"}).click()
    await page.getByText("Bass swap",{exact:true}).click()
    assert.deepEqual((await last()).indices,[0,2])
    assert.equal((await last()).eq,true)
    await page.getByText(/Auto Set Builder/).click()
    await page.getByText(/Export set/).click()
    assert.deepEqual((await last()).indices,[0,2])
    await page.getByRole("tab",{name:"Cue editor"}).click()
    await page.getByText("All tracks",{exact:false}).first().click()
    const started=Date.now()
    await page.evaluate(()=>{
      const items=Array.from({length:9997},(_,i)=>({id:"test"+i,title:"Demo "+i,artist:"DJ",
        energy:58,eligible:true,bpm:120,detected_bpm:120,key:"8A",state:"Ready",fingerprint:"f"+i}))
      window.chrome.webview.emit({kind:"append_tracks",items})
    })
    await page.getByText("1–50 of 10000").waitFor()
    assert.equal(await page.locator(".track").count(),50)
    await page.getByLabel("Next tracks").click()
    await page.getByText("51–100 of 10000").waitFor()
    await page.getByLabel("Search library").fill("Demo 9996")
    await page.getByText("Demo 9996",{exact:true}).waitFor()
    assert.equal(await page.locator(".track").count(),1)
    console.log("10,000 synthetic tracks, page and search in",Date.now()-started,"ms")
    await page.getByLabel("More options").click()
    await page.getByText("Check for updates",{exact:true}).click()
    await page.getByText("Install and restart",{exact:true}).click()
    assert.deepEqual(await last(),{op:"install_update"})
    assert.deepEqual(errors,[])
    console.log("Edge interaction checks passed")
  }finally{await browser.close()}
}
run().catch(e=>{console.error(e);process.exitCode=1})
