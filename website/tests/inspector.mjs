import assert from "node:assert/strict";
import {spawn} from "node:child_process";
import {mkdtemp,readFile,mkdir,rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {fileURLToPath,pathToFileURL} from "node:url";
import {cleanup,prepareContext,runCommand,saveFailure,stopProcess,waitForInspector} from "./support.mjs";

export async function verifyInspector(browser,shots){
  const root=await mkdtemp(join(tmpdir(),"rf-v03-"));
  const bin=process.env.REBUTTAL_BIN||fileURLToPath(new URL("../../.venv/bin/rebuttal",import.meta.url));
  const demo=fileURLToPath(new URL("../../examples/lightweight_workspace_demo/run.py",import.meta.url));
  let proc,ctx,failure,stdout="",stderr="";
  const errors=[];
  const cli=(...args)=>runCommand(bin,["--project-dir",root,...args]);
  try{
    ctx=await browser.newContext({viewport:{width:1280,height:820}});
    await prepareContext(ctx);
    const page=await ctx.newPage();
    runCommand(join(bin,"..","python"),[demo,"--output",root]);
    cli("share");
    proc=spawn(bin,["--project-dir",root,"ui","--port","0"],{stdio:["ignore","pipe","pipe"]});
    proc.stdout.on("data",chunk=>{stdout=(stdout+chunk).slice(-64_000)});
    proc.stderr.on("data",chunk=>{stderr=(stderr+chunk).slice(-64_000)});
    const origin=await waitForInspector(proc);
    page.on("pageerror",e=>errors.push(e.message));
    await page.goto(origin);await page.getByRole("heading",{name:"Response to R1"}).waitFor();
    assert.equal(await page.locator("#response table tbody tr").count(),2);
    assert.match(await page.locator("#bindings span").getAttribute("title"),/retrieval.csv/);
    // Add a real, target-specific error. R3 must still be copyable on refresh.
    const call={jsonrpc:"2.0",id:1,method:"tools/call",params:{name:"save_draft",arguments:{target:"R1",template_text:"TODO"}}};
    const saved=runCommand(bin,["--project-dir",root,"mcp","serve"],{input:JSON.stringify(call)+"\n",encoding:"utf8"});
    assert.equal(JSON.parse(saved).result.isError,false);
    await page.getByRole("button",{name:"Refresh workspace"}).click();
    await page.waitForFunction(()=>document.getElementById("copy").disabled);
    await page.getByRole("button",{name:"R3",exact:true}).click();
    await page.getByRole("heading",{name:"Response to R3"}).waitFor();
    assert(await page.locator("#copy").isEnabled());
    await ctx.grantPermissions(["clipboard-read","clipboard-write"],{origin});
    await page.locator("#copy").click();
    await page.getByText("Response copied.").waitFor();
    assert.match(await page.evaluate(()=>navigator.clipboard.readText()),/Matched retrieval ablation/);
    if(shots){await mkdir(shots,{recursive:true});await page.screenshot({path:join(shots,"v03-desk.png")})}
    async function select(selector){
      await page.locator(selector).first().evaluate(node=>{const r=document.createRange();r.selectNodeContents(node);getSelection().removeAllRanges();getSelection().addRange(r);document.dispatchEvent(new Event("selectionchange"))});
    }
    await select("#response p");await page.keyboard.press("Control+l");
    assert(await page.locator("#instruction").evaluate(n=>document.activeElement===n));
    await page.getByLabel("Revision request").fill("Shorten this comparison.");
    await page.getByRole("button",{name:"Queue feedback"}).click();
    await page.getByText("Author: Shorten this comparison.").waitFor();
    assert.equal(JSON.parse(await readFile(join(root,".rebuttal/feedback/queue.json"))).length,1);
    assert.match(await page.locator(".live-number").first().getAttribute("title"),/retrieval.csv/);
    await page.setViewportSize({width:375,height:812});
    await page.evaluate(async()=>{getSelection().removeAllRanges();scrollTo(0,0);await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))});
    const panels=await page.locator(".desk>section").evaluateAll(nodes=>nodes.map(n=>n.getBoundingClientRect().toJSON()));
    assert(panels[0].bottom<=panels[1].top+1 && panels[1].bottom<=panels[2].top+1);
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    if(shots){await page.screenshot({path:join(shots,"v03-mobile.png")});await page.locator('section[aria-label="Feedback"]').scrollIntoViewIfNeeded();await page.screenshot({path:join(shots,"v03-mobile-feedback.png")})}
    const network=[];
    page.on("request",r=>{if(/^https?:/.test(r.url()))network.push(r.url())});
    await page.goto(pathToFileURL(join(root,"review-pack.html")).href);
    await select('section[data-target="R1"] article p');
    await page.getByLabel("Comment",{exact:true}).fill("Check the matched settings.");
    await page.getByRole("button",{name:"Add comment",exact:true}).click();
    const download=page.waitForEvent("download");
    await page.getByRole("button",{name:"Export comments JSON"}).click();
    const file=join(root,"advisor-comments.json");await(await download).saveAs(file);
    cli("feedback","import",file);
    assert(JSON.parse(cli("feedback","list")).comments.some(c=>c.instruction==="Check the matched settings."&&c.target==="R1"));
    assert.deepEqual(network,[]);assert.deepEqual(errors,[]);
    const publicPack=new URL("../public/review-demo.html",import.meta.url);
    await page.goto(publicPack.href);
    await page.locator("math").first().waitFor({state:"attached"});
    assert.equal(await page.locator(".math-error").count(),0);
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    assert.deepEqual(network,[]);assert.deepEqual(errors,[]);
    console.log("v0.3 inspector: desktop/mobile, live table, selection queue and offline HTML annotation round trip passed.");
  }catch(error){
    failure=error;
    await saveFailure(ctx?[ctx]:[],error,"inspector",{errors,stdout,stderr,commandStderr:error.stderr?.toString()});
    throw error;
  }finally{
    await cleanup([()=>stopProcess(proc),()=>ctx?.close(),()=>rm(root,{recursive:true,force:true})],failure);
  }
}
