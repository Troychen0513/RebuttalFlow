// Capture the real public desk and share file. No model calls or network access.
import {spawn, execFileSync} from "node:child_process";
import {mkdir, mkdtemp, copyFile, readFile, writeFile, rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {resolve, join} from "node:path";
import {fileURLToPath, pathToFileURL} from "node:url";
import {createInterface} from "node:readline";
import {chromium} from "playwright";

const repo=fileURLToPath(new URL("../../",import.meta.url)), bin=join(repo,".venv/bin/rebuttal");
const dest=resolve(process.argv[2]), root=await mkdtemp(join(tmpdir(),"public-review-"));
const frames=join(root,"frames"); await mkdir(frames);
const run=(...args)=>execFileSync(bin,["--project-dir",root,...args],{encoding:"utf8"});
let browser, service, closed;
try {
  if(process.argv[3]) await copyFile(resolve(process.argv[3]),join(root,"paper.pdf"));
  execFileSync(join(repo,".venv/bin/python"),[join(repo,"examples/public_evidence_audit/review_pack.py"),root]);
  const csv=join(root,"published-table-3.csv"), full=await readFile(csv,"utf8");
  await writeFile(csv,full.split(/(?<=\n)/).filter(row=>!row.startsWith("HanZi,")).join("")); run("metric","sync");
  service=spawn(bin,["--project-dir",root,"ui"],{stdio:["ignore","pipe","inherit"]});
  closed=new Promise(r=>service.once("exit",r));
  const line=await new Promise(r=>createInterface({input:service.stdout}).once("line",r));
  const origin=line.split(" ").at(-1);
  browser=await chromium.launch({channel:process.env.BROWSER_CHANNEL||"chrome"});
  const page=await browser.newPage({viewport:{width:1220,height:790},deviceScaleFactor:1});
  let i=0; const shot=async()=>{await page.screenshot({path:join(frames,String(++i).padStart(2,"0")+".png")})};
  await page.goto(origin);await page.locator("#response table").waitFor(); await shot();
  if(process.argv[3]){
    await page.getByRole("link",{name:"p.8 Table 3"}).click();
    await page.waitForFunction(()=>document.querySelector("#pdf-frame").src.endsWith("#page=8"));
    await page.waitForTimeout(500);await shot();await page.locator("#close-pdf").click();
  }
  await writeFile(csv,full);await page.locator("#reload").click();await page.getByText("Run metric sync: T3").waitFor();await shot();
  run("metric","sync");await page.locator("#reload").click();await page.locator("#response").getByText("HanZi",{exact:true}).waitFor();await shot();
  await page.getByRole("button",{name:"common",exact:true}).click();await page.locator("#response math").waitFor({state:"attached"});await shot();
  await page.goto(pathToFileURL(join(root,"review-pack.html")).href);await page.locator("math").waitFor({state:"attached"});await shot();
  const passage=page.locator('#review-common article .passage p').first();
  await passage.evaluate(el=>{const range=new Range();range.selectNodeContents(el);getSelection().removeAllRanges();getSelection().addRange(range);document.dispatchEvent(new Event("selectionchange"))});
  await page.getByLabel("Comment",{exact:true}).fill("Keep the distinction between published values and an independent rerun.");
  await shot();await page.locator("#add").click();await shot();
  const download=page.waitForEvent("download");await page.locator("#download").click();
  const json=join(root,"comments.json");await(await download).saveAs(json);run("feedback","import",json);
  await page.goto(origin);await page.getByRole("button",{name:"common",exact:true}).click();await page.locator("#comments .feedback-note").first().waitFor();await shot();
  execFileSync("python3",["-c",`from PIL import Image
import pathlib,sys
frames=[Image.open(p).convert("RGB").resize((976,632),Image.Resampling.LANCZOS) for p in sorted(pathlib.Path(sys.argv[1]).glob("*.png"))]
ticks,rest=divmod(4000,len(frames))
frames[0].save(sys.argv[2],save_all=True,append_images=frames[1:],duration=[10*(ticks+(i<rest)) for i in range(len(frames))],loop=0,optimize=True)`,frames,dest]);
  console.log(i+" recorded UI states, 40 seconds: "+dest);
} finally {
  if(browser) await browser.close(); if(service){service.kill();await closed}
  await rm(root,{recursive:true,force:true});
}
