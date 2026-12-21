/* One high-degree module and many similarly named classes. No network or source execution. */
const {chromium}=require("playwright");
const assert=require("node:assert/strict");
const {execFileSync}=require("node:child_process");
const fs=require("node:fs"),os=require("node:os"),path=require("node:path");
const {pathToFileURL}=require("node:url");
const cli=path.resolve(__dirname,"../../plugins/software-development-framework/skills/project-map/scripts/project_map.py");
const root=fs.mkdtempSync(path.join(os.tmpdir(),"project-reading-"));
const count=1200;

function run(...args){
  return execFileSync(process.env.PYTHON||"python3",["-B",cli,"--project",root,...args],
    {maxBuffer:64*1024*1024});
}

function fixture(){
  const imports=[];
  for(let i=0;i<count;i++){
    const id=String(i).padStart(4,"0");
    fs.writeFileSync(path.join(root,"task_"+id+".py"),`class Job${id}:
    def finish(self):
        return True
`+(i<100?`
from task_1199 import Job1199

def forward_${id}():
    return Job1199().finish()
`:""));
    imports.push("import task_"+id);
  }
  fs.writeFileSync(path.join(root,"main.py"),imports.join("\n")+`
@app.post("/jobs")
def submit():
    return task_1199.Job1199().finish()
`);
  const scan=run("scan"),business=run("business"),intro=run("read");
  const index=JSON.parse(intro);
  const targeted=run("read","--query","Job1199.finish()");
  const method=JSON.parse(targeted);
  assert.equal(index.items.length,8);
  assert.equal(index.items[0].handler,"submit");
  assert.equal(index.counts.class,count);
  assert.equal(method.items[0].id,"task_1199.py:2:finish");
  assert.ok(intro.length*20<scan.length);
  console.log(JSON.stringify({files:index.files,classes:index.counts.class,
    bytes:{scan:scan.length,business:business.length,read:intro.length,targeted:targeted.length}}));
  const notes=path.join(root,"guide.json");
  const stops=[
    {id:"flow:0",step:2,why:"检查返回结果。"},
    {id:method.items[0].id,why:"检查完成条件。"},
    {id:"function:main.py:"+(count+2),why:"回到入口。"}
  ];
  fs.writeFileSync(notes,JSON.stringify({architecture:index.architecture,
    business:[{room:"任务",name:"提交任务",summary:"完成最后一项任务",steps:[
      {file:"main.py",line:count+2,text:"接收请求",links:[index.items[0].id]},
      {file:"main.py",line:count+3,text:"完成任务",links:["local:task_1199"]}
    ]}],
    guide:{summary:"任务处理 <b>服务</b>",paths:[
      {question:"谁来收尾？",answer:"最后一个任务。",stops},
      {question:"入口在哪里？",answer:"从 submit() 开始。",stops:[stops[2]]}
    ]}
  }));
  const out=path.join(root,"map.html");
  run("--notes",notes,"export","--output",out);
  return pathToFileURL(out).href;
}

async function exercise(browser,url){
  const page=await browser.newPage({viewport:{width:1440,height:900}});
  page.setDefaultTimeout(6000);
  const errors=[];
  page.on("pageerror",e=>{errors.push(e.message);console.error(e.message)});
  page.on("request",r=>{if(!r.url().startsWith("file:"))errors.push(r.url())});
  const f=s=>page.locator(s);
  const stat=async key=>Number(await f("#viewport canvas").getAttribute("data-"+key));
  async function pick(q){
    await f("#query").fill(q);
    await f("#pop [data-pick]").first().click();
  }
  await page.goto(url);
  assert.equal(await stat("boxes"),3);
  assert.equal(await stat("edges"),0);
  await f("#twoD").click();
  assert.equal(await f(".plan-cluster").count(),3);
  await f('#plan .plan-door[data-visit="3"][data-name="项目模块"]').click();
  assert.equal(await f(".plan-cell").count(),24);
  await f('[data-map-page="1"]').click();
  assert.equal(await f(".plan-cell").count(),24);
  await f("#leave-room").click();
  await pick("local:main");
  assert.equal(await f(".plan-cell").count(),21);
  assert.equal(await f(".plan-link").count(),0);
  await f('#plan [data-node="local:main"]').click();
  assert.equal(await f(".plan-link").count(),20);
  await f('[data-map-page="1"]').click();
  assert.equal(await f(".plan-link").count(),20);
  await f("#reset").click();
  await f("#threeD").click();
  assert.equal(await f("#details .read-card, #details .read-intro").count(),0);
  assert.equal(await f("#details h1").textContent(),"项目概览");
  await f("#quick-link").click();
  await f("#quick-view").waitFor();
  assert.equal(page.url(),url+"#quick-start");
  assert.ok(await f("#map-view").isHidden());
  assert.equal(await f(".read-intro p").textContent(),"任务处理 <b>服务</b>");
  assert.equal(await f(".read-intro p b").count(),0);
  await f(".read-card").nth(1).click();
  await f(".read-card:nth-of-type(2)[aria-current]").waitFor();
  assert.equal(page.url(),url+"#quick-start/2");
  assert.equal(await f(".read-answer").textContent(),"从 submit() 开始。");
  await page.goBack();
  await f(".read-card:first-of-type[aria-current]").waitFor();
  assert.equal(await f(".read-answer").textContent(),"最后一个任务。");
  await page.goForward();
  await f(".read-card:nth-of-type(2)[aria-current]").waitFor();
  await page.reload();
  assert.equal(await f("#viewport canvas").count(),0);
  assert.equal(await f(".read-answer").textContent(),"从 submit() 开始。");
  const pendingDownload=page.waitForEvent("download");
  await f("#export").click();
  const snapshot=path.join(root,"exported.html");
  await (await pendingDownload).saveAs(snapshot);
  const exported=await browser.newPage();
  await exported.goto(pathToFileURL(snapshot).href+"#quick-start/2");
  assert.equal(await exported.locator(".read-answer").textContent(),"从 submit() 开始。");
  await exported.close();
  await f("#map-link").click();
  await f("#map-view").waitFor();
  await f('#details [data-visit="3"]').click();
  assert.equal(await stat("boxes"),24);
  const first=await f("#details [data-pick]").first().textContent();
  await f('[data-map-page="1"]').click();
  const secondPage=await f("#details [data-pick]").first().textContent();
  assert.notEqual(secondPage,first);
  await f("#quick-link").click();
  await f("#quick-view").waitFor();
  await page.keyboard.press("Escape");
  await f("#map-view").waitFor();
  assert.equal(await f("#details [data-pick]").first().textContent(),secondPage);
  await pick("Job1199.finish()");
  assert.equal(await f(".class-member.matched").count(),1);
  assert.equal(await f("#viewport canvas").getAttribute("data-selected"),"local:task_1199");
  assert.equal(await stat("boxes"),1);
  await f(".member-info .trace-open").click();
  assert.deepEqual(await f(".trace-counts strong").allTextContents(),["101","1","0"]);
  assert.equal(await f('[data-impact-group="direct"] .trace-use').count(),8);
  await f('[data-impact-group="direct"] [data-impact-page="1"]').click();
  assert.equal(await f('[data-impact-group="direct"] .trace-use').count(),8);
  await f('[data-back]').click();
  assert.equal(await f('[data-use="call"] .member-use').count(),48);
  await f('[data-use-page="1"]').click();
  assert.match(await f('[data-use="call"] .caller-name').first().textContent(),/forward_00(47|48)/);
  await f('[data-use-page="2"]').click();
  assert.ok(await f('[data-use="call"] .member-use').count()<=5);
  await f("#reset").click();
  await f("#query").fill("Job");
  assert.equal(await f("#pop .class-hit").count(),24);
  await f('[data-search-page="1"]').click();
  assert.match(await f("#pop .class-hit").first().textContent(),/Job0024/);
  await pick("local:main");
  assert.equal(await stat("boxes"),21);
  assert.equal(await stat("ghosts"),20);
  assert.equal(await stat("edges"),0);
  await f('[data-map-page="1"]').click();
  assert.equal(await stat("boxes"),21);
  await f('[data-tab="deps"]').click();
  assert.equal(await f("#refs [data-pick]").count(),96);
  await f('[data-ref-page="1"]').click();
  assert.equal(await f("#refs [data-pick]").first().getAttribute("data-pick"),"local:task_0096");
  await f('[data-tab="code"]').click();
  assert.equal(await f("#refs [data-copy-site]").count(),96);
  const total=Number(await f('[data-tab="code"] b').textContent());
  const sites=[];
  for(let part=0;part<Math.ceil(total/96);part++){
    if(part)await f('[data-ref-page="'+part+'"]').click();
    sites.push(...await f("#refs [data-copy-site]").evaluateAll(rows=>rows.map(r=>r.dataset.copySite)));
  }
  assert.equal(sites.length,total);
  assert.equal(new Set(sites).size,total);
  for(let i=1;i<=count;i++)assert.ok(sites.includes("main.py:"+i));
  await f('[data-tab="refs"]').click();
  assert.equal(await f("#refs .lineitem").count(),96);
  await f('#table').click();
  assert.equal(await f("#list tbody tr").count(),96);
  await f('[data-map-page="1"]').click();
  assert.equal(await f("#list tr.selected").count(),0);
  await f("#threeD").click();
  await f("#query").fill("收尾");
  await f("#query").press("Enter");
  await f("#quick-view").waitFor();
  assert.equal(await f(".read-stops li").count(),3);
  assert.equal(await f(".read-answer").textContent(),"最后一个任务。");
  await f('[data-start-read]').click();
  assert.equal(await stat("boxes"),3);
  assert.equal(await stat("edges"),0);
  assert.equal(await f(".flow-site").getAttribute("data-jump-site"),"main.py:1203");
  await f("[data-expand-flow]").click();
  await page.goBack();
  await f("#quick-view").waitFor();
  assert.ok(await f("#flow-dialog").isHidden());
  await page.goForward();
  await f("#map-view").waitFor();
  assert.equal(await f(".flow-site").getAttribute("data-jump-site"),"main.py:1203");
  await f('[data-stop="1"]').click();
  assert.equal(await f(".class-member.matched").getAttribute("data-inspect-member"),"task_1199.py:2:finish");
  await f('[data-stop="2"]').click();
  assert.equal(await f("#impact h1").textContent(),"submit()");
  await f(".trace-definition .trace-line").click();
  assert.equal(await f(".code-site.matched button").getAttribute("data-copy-site"),"main.py:1202");
  const bounds=await f(".read-nav").boundingBox();
  assert.ok(bounds.y>=0&&bounds.y+bounds.height<=900);
  await f("[data-back]").click();
  assert.equal(await f(".class-member.matched").count(),1);
  await f('[data-read-home]').click();
  await f('[data-stop-site="0"]').click();
  assert.equal(await f(".code-site.matched button").getAttribute("data-copy-site"),"main.py:1203");
  await f('[data-read-home]').click();
  await f("#map-link").click();
  await f(".code-site.matched").waitFor();
  assert.equal(await f(".code-site.matched button").getAttribute("data-copy-site"),"main.py:1203");
  await f("[data-home]").click();
  assert.equal(await stat("boxes"),3);
  await page.setViewportSize({width:390,height:844});
  await f('#details [data-visit="3"]').click();
  assert.equal(await page.evaluate(()=>document.body.scrollWidth<=innerWidth),true);
  assert.equal(await page.evaluate(()=>document.getElementById("room-tools").getBoundingClientRect().bottom<=
    document.getElementById("map-page").getBoundingClientRect().top),true);
  await page.addInitScript(()=>{HTMLCanvasElement.prototype.getContext=()=>null});
  await page.reload();
  assert.equal(await f("#threeD").isDisabled(),true);
  assert.equal(await f("#list tbody tr").count(),96);
  await page.setViewportSize({width:1280,height:800});
  await f("#quick-link").click();
  await f('[data-stop="1"]').click();
  assert.equal(await f("#list tbody tr").count(),3);
  assert.equal(await f(".class-member.matched").count(),1);
  assert.deepEqual(errors,[]);
}

async function exerciseImpact(browser){
  const folder=path.join(root,"isolated");
  fs.mkdirSync(folder);
  fs.writeFileSync(path.join(folder,"store.py"),`def save(secret="private-default"):
    return True
`);
  fs.writeFileSync(path.join(folder,"app.py"),`from store import save as write
def perform():
    return write()

@app.post("/jobs")
def create():
    return perform()

@app.get("/hooks")
def hook():
    register(write)
`);
  fs.writeFileSync(path.join(folder,"test_app.py"),"from app import perform\n"+
    Array.from({length:7},(_,i)=>"def test_save_"+i+"(): perform()\n").join(""));
  const out=path.join(root,"trace.html");
  execFileSync(process.env.PYTHON||"python3",["-B",cli,"--project",folder,"export","--output",out]);
  assert.ok(!fs.readFileSync(out,"utf8").includes("private-default"));
  const page=await browser.newPage({viewport:{width:1440,height:900}});
  page.setDefaultTimeout(5000);
  const issues=[];
  page.on("pageerror",e=>issues.push(e.message));
  page.on("request",r=>{if(!r.url().startsWith("file:"))issues.push(r.url())});
  const f=s=>page.locator(s);
  await page.goto(pathToFileURL(out).href+"#quick-start/99");
  assert.equal(await f(".read-card").count(),0);
  await f(".quick-preview [data-pick]").first().click();
  await f("#details [data-home]").click();
  await f("#query").fill("save()");
  await f("#query").press("Enter");
  assert.equal(await f("#impact h1").textContent(),"save()");
  assert.deepEqual(await f(".trace-counts strong").allTextContents(),["1","1","7"]);
  assert.equal(await f('[data-impact-group="references"] .trace-use').count(),1);
  assert.equal(await f(".trace-path").count(),6);
  assert.equal(await f(".trace-path[open] li").count(),3);
  assert.equal(await f('[data-tab="code"] b').textContent(),"3");
  await f('[data-impact-group="entries"] [data-impact-page="1"]').click();
  assert.equal(await f(".trace-path").count(),2);
  assert.match(await f(".trace-path[open] summary").textContent(),/test_save/);
  await f('[data-impact-group="entries"] [data-impact-page="0"]').click();
  await f(".trace-path[open] .trace-line").first().click();
  assert.equal(await f("#impact h1").textContent(),"perform()");
  assert.equal(await f(".code-site.matched button").getAttribute("data-copy-site"),"app.py:7");
  await f("[data-back]").click();
  await f(".trace-path[open] .trace-open").click();
  assert.equal(await f("#details h1").textContent(),"POST /jobs");
  await f("#details .trace-open").first().click();
  assert.equal(await f("#impact h1").textContent(),"create()");
  assert.equal(await f('[data-impact-group="outgoing"] .trace-symbol').textContent(),"perform");
  await page.setViewportSize({width:390,height:844});
  await f('[data-impact-group="outgoing"] .trace-symbol').click();
  assert.equal(await page.evaluate(()=>document.body.scrollWidth<=innerWidth),true);
  assert.deepEqual(issues,[]);
  await page.close();
}

(async()=>{
  let browser;
  try{
    const url=fixture();
    browser=await chromium.launch({executablePath:process.env.CHROME||undefined,headless:true,
      args:["--enable-unsafe-swiftshader","--disable-dev-shm-usage"]});
    await exercise(browser,url);
    await exerciseImpact(browser);
    console.log("Large project navigation, focused reading, source paging, mobile, fallback and API/test impact paths passed.");
  }finally{
    if(browser)await browser.close();
    fs.rmSync(root,{recursive:true,force:true});
  }
})().catch(e=>{console.error(e);process.exitCode=1});
