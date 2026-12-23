/* Run with Playwright and Chrome. Only synthetic data and a loopback echo endpoint are used. */
const assert=require("node:assert/strict");
const fs=require("node:fs"),path=require("node:path");
const {runBrowser,tempRoot,python,cli}=require("./browser-check.cjs");
const {pathToFileURL}=require("node:url");
const http=require("node:http");
const {once}=require("node:events");

const root=tempRoot("map-view-");
const requests=[];
const server=http.createServer(async(req,res)=>{
  res.setHeader("Access-Control-Allow-Origin","*");
  res.setHeader("Access-Control-Allow-Methods","GET,HEAD,POST");
  res.setHeader("Access-Control-Allow-Headers","Content-Type,X-Demo");
  if(req.method==="OPTIONS"){res.writeHead(204);res.end();return}
  let body="";
  for await(const chunk of req)body+=chunk;
  requests.push([req.method,req.url,req.headers["x-demo"],body,req.headers["content-type"]]);
  res.setHeader("Access-Control-Expose-Headers","X-Echo");
  res.setHeader("X-Echo","private-response-42");
  if(req.url==="/notes/pending"){
    res.once("close",()=>server.emit("aborted-stream"));
    res.write("x".repeat(2048));
    return;
  }
  if(req.url==="/notes/missing"){
    res.writeHead(404,{"Content-Type":"text/plain"});
    res.end("<b>missing</b>");
    return;
  }
  if(req.url==="/notes/redirect"){res.writeHead(307,{Location:"/redirected"});res.end();return}
  if(req.url==="/notes/large"){res.end("t".repeat(200001));return}
  res.setHeader("Content-Type","application/json");
  res.writeHead(201);res.end(JSON.stringify({text:"<b>echo</b>"}));
});

function fixture(){
  fs.writeFileSync(path.join(root,"api.py"),`import sqlite3
@app.post('/notes/<key>')
def add_note(key):
    data = request.get_json()
    if 'title' not in data:
        return jsonify({'error':'required'}), 400
    db = sqlite3.connect('records.db')
    db.execute('INSERT INTO notes(title) VALUES (?)', (data['title'],))
    return jsonify({'ok':True}), 201

@app.route('/notes/<key>',methods=['GET','HEAD'])
def read_note(key):
    return jsonify({'mode':request.args.get('mode'),'demo':request.headers.get('X-Demo')}), 200

def outer():
    def inner_lookup():
        return 42
    return inner_lookup()
`);
  fs.writeFileSync(path.join(root,"requirements.txt"),"only-declared==1.2.3");
  fs.writeFileSync(path.join(root,"schema #1 & 2.sql"),"CREATE TABLE notes(id INTEGER PRIMARY KEY,title TEXT NOT NULL);");
  fs.writeFileSync(path.join(root,"bridge.cpp"),`bool Window::nativeEvent(const QByteArray &type, void *message, qintptr *result) {
    auto msg = static_cast<MSG *>(message);
    if (msg->message == WM_COPYDATA) return true;
    return false;
}
Q_DECL_EXPORT BookHandle book_create();
Q_DECL_EXPORT int book_query(BookHandle h, const char *key);
Q_DECL_EXPORT void book_close(BookHandle h);
`);
  fs.writeFileSync(path.join(root,"book.py"),`class Record:
    key: str

class Notebook(Record):
    def __init__(self, token="internal-default-42"):
        self.pages = []
    async def get_page(self, i: int) -> str:
        return self.pages[i]

class Reader:
    async def first(self, book: Notebook):
        return await book.get_page(0)
    def register(self, book: Notebook):
        remember(book.get_page)
`);
  for(const folder of ["one","two"]){
    fs.mkdirSync(path.join(root,folder));
    fs.writeFileSync(path.join(root,folder,"use.py"),`from book import Notebook
class Loader:
    def fill(self, book: Notebook):
        book.pages.append("private-entry")
`);
  }
  const direct=python([cli,"html","--output","direct map.html"],
    {cwd:root,encoding:"utf8"}).trim();
  assert.equal(direct,path.join(root,"direct map.html"));
  const scan=JSON.parse(python([cli,"--project",root,"scan"]));
  const book=scan.nodes.find(n=>n.id==="local:book");
  const notes=path.join(root,"classes.json");
  const step=(line,title,extra={})=>({file:"api.py",line,title,text:title,...extra});
  const business=[{room:"笔记",name:"保存笔记",summary:"校验标题后写入笔记。",steps:[
    step(3,"提交笔记"),
    step(5,"有标题？",{text:"检查 <b>标题</b>",next:[{to:3,label:"无"},{to:4,label:"有"}]}),
    step(6,"拒绝保存",{next:[],outcome:"failure"}),
    step(8,"写入笔记",{links:["table:notes"]}),
    step(9,"保存成功",{outcome:"success"})
  ]},{room:"笔记",name:"循环示例",summary:"测试回边",steps:[
    step(1,"检查"),step(2,"还有？",{next:[{to:1,label:"继续"},{to:3,label:"完成"}]}),step(3,"结束")
  ]},{room:"笔记",name:"合流示例",summary:"两路合流后返回",steps:[
    step(1,"进入"),step(2,"已缓存？",{next:[{to:3,label:"是"},{to:5,label:"否"}]}),
    step(3,"读取缓存"),step(4,"核对版本",{next:[{to:7}]}),
    step(5,"加载记录"),step(6,"更新缓存"),step(7,"汇总结果"),
    step(8,"编码响应"),step(9,"成功返回",{outcome:"success"})
  ]}];
  fs.writeFileSync(notes,JSON.stringify({architecture:scan.architecture.stamp,business,notes:[{id:book.id,stamp:book.stamp,what:"书本",role:"记录页面",
    classes:{"book.py:1":"保存记录的主键。","book.py:4":"按页码查阅 <b>正文</b>。"},
    members:{"book.py:7:get_page":"返回指定页的 <em>正文</em>。","book.py:6:pages":"保存全部页面。"}}]}));
  function page(name,...extra){
    const out=path.join(root,name+".html");
    python([cli,"--project",root,"--notes",notes,"export","--output",out,...extra]);
    return pathToFileURL(out).href;
  }
  return {direct:pathToFileURL(direct).href,plan:page("plan","--view","2d"),url:page("pinned","--github","example/demo@"+"a".repeat(40)),offline:page("offline")};
}

async function exerciseDirect(browser,url){
  const page=await browser.newPage({viewport:{width:1440,height:900}});
  const problems=[];
  page.on("pageerror",e=>problems.push(e.message));
  page.on("request",req=>{if(!req.url().startsWith("file:"))problems.push(req.url())});
  page.setDefaultTimeout(6000);
  await page.goto(url);
  await page.locator("#viewport canvas").waitFor();
  assert.equal(await page.locator("#mode").textContent(),"离线快照");
  const sidebar=page.locator("#sidebar"),stage=page.locator("#stage");
  const fold=page.getByRole("button",{name:"收起侧栏",exact:true});
  const unfold=page.getByRole("button",{name:"展开侧栏",exact:true});
  const width=(await stage.boundingBox()).width;
  await fold.click();
  assert.ok(await sidebar.isHidden());
  assert.ok((await stage.boundingBox()).width>width);
  assert.equal(await page.locator("#expand").getAttribute("aria-expanded"),"false");
  assert.ok(await unfold.evaluate(b=>b===document.activeElement));
  await page.locator("#table").click();
  assert.ok(await sidebar.isHidden());
  await unfold.click();
  assert.equal((await stage.boundingBox()).width,width);
  assert.ok(await fold.evaluate(b=>b===document.activeElement));
  await page.locator("#twoD").click();
  await page.locator("#expand").click();
  await unfold.click();
  assert.equal(await page.locator("#expand").getAttribute("aria-expanded"),"true");
  await page.locator("#threeD").click();
  await fold.click();
  await page.locator("#query").fill("add_note");
  await page.locator('[data-result="api"]').click();
  assert.equal(await page.locator("#details h1").textContent(),"POST /notes/<key>");
  assert.ok(await sidebar.isVisible());
  await fold.click();
  await page.keyboard.press("Enter");
  assert.ok(await sidebar.isVisible());
  assert.equal(await page.locator("#details h1").textContent(),"POST /notes/<key>");
  await page.locator("#quick-link").click();
  await page.locator("#quick-view .quick-preview").waitFor();
  await page.locator("#map-link").click();
  await page.locator("#table").click();
  await page.locator('#list [data-pick="table:notes"]').waitFor();
  assert.deepEqual(problems,[]);
  await page.close();
}

async function exercisePlan(browser,{plan,url}){
  const page=await browser.newPage({viewport:{width:1440,height:900},offline:true});
  const problems=[];
  const f=s=>page.locator(s),cells=f("#plan .plan-cell"),lines=f(".plan-link");
  page.on("pageerror",e=>problems.push(e.message));
  page.on("request",req=>{if(!req.url().startsWith("file:"))problems.push(req.url())});
  page.setDefaultTimeout(5000);
  await page.goto(plan);
  assert.equal(await f("#viewport canvas").count(),0);
  assert.equal(await f("#twoD").getAttribute("aria-pressed"),"true");
  assert.equal(await f(".plan-floor").count(),4);
  assert.equal(await lines.count(),0);
  const count=await cells.count();
  assert.equal(count,await page.evaluate(()=>JSON.parse(document.getElementById("projectData").textContent).data.nodes.length));
  await f("#query").fill("table:notes");
  await f("#query").press("Enter");
  assert.equal(await f(".plan-cell.chosen").getAttribute("data-node"),"table:notes");
  assert.equal(await lines.count(),0);
  await f('.plan-cell[data-node="table:notes"]').click();
  assert.ok(await f('.plan-link[data-from="local:api"][data-to="table:notes"]').count());
  assert.ok(await f(".plan-cell.dimmed").count());
  assert.ok(await f("#sql").isVisible());
  await f("#table").click();
  assert.ok(await f("#list .selected").isVisible());
  await f("#threeD").click();
  assert.equal(await f("#viewport canvas").getAttribute("data-selected"),"table:notes");
  await f("#twoD").click();
  assert.ok(await lines.count()>0);
  await f('#plan [data-node="flow:0"]').click();
  assert.ok(await f("#flow-slot").isVisible());
  await f('[data-tab="code"]').click();
  assert.ok(await f(".code-site").count()>0);
  await f("#quick-link").click();
  await f("#quick-view").waitFor();
  await f("#map-link").click();
  await f("#plan").waitFor();
  assert.equal(await f(".plan-cell.chosen").getAttribute("data-node"),"flow:0");
  await page.keyboard.press("Escape");
  assert.equal(await lines.count(),0);
  await f('#plan .plan-door[data-visit="2"]').click();
  assert.equal(await cells.count(),1);
  await f("#leave-room").click();
  await f('#plan [data-layer="2"]').click();
  assert.equal(await cells.count(),1);
  await f("#reset").click();
  assert.equal(await cells.count(),count);
  const scale=()=>f("#plan-fit").textContent();
  const auto=await scale();
  await f("#plus").click();
  assert.notEqual(await scale(),auto);
  const transform=()=>f("#plan-world").evaluate(el=>el.style.transform);
  const before=await transform();
  const cell=await cells.first().boundingBox();
  await page.mouse.move(cell.x+cell.width/2,cell.y+cell.height/2);
  await page.mouse.down();
  await page.mouse.move(cell.x+cell.width/2+32,cell.y+cell.height/2+28,{steps:4});
  await page.mouse.up();
  assert.notEqual(await transform(),before);
  assert.equal(await f(".plan-cell.chosen").count(),0);
  await f("#plan-fit").click();
  assert.equal(await scale(),auto);

  // Switching from a 3D default and exporting must give a file that starts without WebGL.
  await page.goto(url);
  await f("#twoD").click();
  const waiting=page.waitForEvent("download");
  await f("#export").click();
  const saved=path.join(root,"saved-plan.html");
  await (await waiting).saveAs(saved);
  await page.addInitScript(()=>{HTMLCanvasElement.prototype.getContext=()=>null});
  await page.goto(pathToFileURL(saved).href);
  await cells.first().waitFor();
  assert.equal(await f("#viewport canvas").count(),0);
  assert.equal(await f("#threeD").isDisabled(),false);
  await f("#threeD").click();
  assert.equal(await f("#threeD").isDisabled(),true);
  assert.ok(await f("#plan").isVisible());
  await f('#plan [data-node="local:book"]').click();
  assert.ok(await f("#class-view").isVisible());
  assert.deepEqual(problems,[]);
  await page.close();
}

async function exerciseSearch(browser,url){
  const page=await browser.newPage({viewport:{width:1366,height:768}});
  const issues=[];
  page.on("pageerror",e=>issues.push(e.message));
  page.on("request",req=>{if(!req.url().startsWith("file:"))issues.push(req.url())});
  page.setDefaultTimeout(5000);
  await page.goto(url);
  const f=s=>page.locator(s),input=f("#query"),type=f("#search-type"),hits=f("#search-list [data-result]");
  const enter=async q=>{await input.fill(q);await input.press("Enter")};
  for(const selector of ["#search-type","#query","#run-search"])assert.ok(await f(selector).isVisible());
  assert.ok((await input.boundingBox()).width>210);
  await page.keyboard.press("/");
  assert.equal(await input.getAttribute("aria-expanded"),"true");
  await type.selectOption("interface");
  assert.equal(await hits.count(),6);
  await f('[data-scope="handle"]').click();
  assert.equal(await hits.count(),3);
  await input.fill("Qt HWND 0x004a");
  await f("#run-search").click();
  assert.equal(await hits.count(),1);
  await hits.first().click();
  assert.equal(await f("#details h1").textContent(),"WM_COPYDATA");
  await page.keyboard.press("Control+k");
  assert.ok(await input.evaluate(el=>document.activeElement===el));
  await input.fill("句柄：BookHandle book_create");
  assert.equal(await type.inputValue(),"handle");
  assert.equal(await hits.count(),2);
  await f("#clear-search").click();
  assert.equal(await hits.count(),3);
  await input.fill("missing <b>item</b>");
  assert.equal(await hits.count(),0);
  assert.equal(await f("#search-list b").count(),0);
  await input.press("Escape");
  assert.equal(await input.getAttribute("aria-expanded"),"false");
  assert.equal(await f("#details h1").textContent(),"WM_COPYDATA");
  await input.fill("add_note");
  assert.equal(await f('[data-result="api"]').count(),1);
  assert.equal(await f('[data-result="function"]').count(),1);
  await enter("API:POST /notes title");
  assert.equal(await f("#details h1").textContent(),"POST /notes/<key>");
  await enter("函数：add_note()");
  assert.equal(await f("#details h1").textContent(),"add_note()");
  await enter("函数：inner_lookup");
  assert.match(await f(".code-site.matched a").getAttribute("href"),/api\.py#L16$/);
  await input.fill("类：Loader");
  assert.equal(await hits.count(),2);
  const sites=await hits.locator("small").allTextContents();
  assert.deepEqual(sites.sort(),["one/use.py:2","two/use.py:2"]);
  await input.press("ArrowDown");
  const site=await f('[data-result][aria-selected="true"] small').textContent();
  await input.press("Enter");
  assert.equal(await f(".class-heading button").getAttribute("data-jump-site"),site);
  await input.fill("方法：Reader.");
  assert.equal(await hits.count(),2);
  await enter("方法：Reader.register");
  assert.match(await f(".class-member.matched").textContent(),/register/);
  await enter("属性：Notebook.pages");
  assert.equal(await f(".class-member.matched code").textContent(),"pages");
  await enter("流程：拒绝保存");
  assert.equal(await f(".flow-info strong").textContent(),"拒绝保存");
  await enter("数据表：title TEXT");
  assert.match(await f("#sql").textContent(),/CREATE TABLE notes/);
  await enter("包：1.2.3");
  assert.equal(await f("#details h1").textContent(),"only-declared");
  await f("#filters").click();
  await input.click();
  assert.ok(await f("#filter-pop").isHidden());
  assert.deepEqual(issues,[]);
  await page.close();
}

async function exerciseApi(page,codeSites){
  const find=s=>page.locator(s),dialog=find("#api-dialog"),launch=find("#debug");
  const address=find("#baseUrl"),arg=find("[data-arg]"),body=find("#body");
  const send=find("#send"),result=find("#result"),output=find("#response");
  const rows=kind=>find(`.api-pair[data-kind="${kind}"]`),query=rows("query"),header=rows("header");
  const tab=name=>find(`[data-api-tab="${name}"]`).click();
  const method=name=>page.getByRole("button",{name,exact:true}).click();
  const api="http://127.0.0.1:"+server.address().port;
  const selected=()=>find("#viewport canvas").getAttribute("data-selected");
  const before=await selected();
  const checkError=async message=>{
    await send.click();
    assert.match(await result.textContent(),message);
    assert.ok(await output.isHidden());
  };
  await launch.click();
  assert.ok(await dialog.evaluate(el=>el.matches(":modal")));
  assert.ok((await dialog.boundingBox()).width>1000);
  const left=await find(".api-request").boundingBox(),right=await find(".api-reply").boundingBox();
  assert.ok(left.x+left.width<=right.x+1);
  assert.match(await find(".api-footer").textContent(),/写请求/);
  await find("[data-api-expand]").click();
  assert.ok(await dialog.evaluate(el=>el.classList.contains("api-max")));
  await find("[data-api-expand]").click();
  for(const invalid of ["file:///not-a-service",api+"?name=value",api+"#part",api.replace("//","//name@")]){
    await address.fill(invalid);
    await checkError(/检查地址/);
  }
  await address.fill(api+"/prefix/");
  await arg.fill("..");
  await checkError(/路径参数/);
  await arg.fill("a/b");
  await query.locator("[data-key]").fill("mode");
  await checkError(/查询参数/);
  await query.locator("[data-value]").fill("test");
  await find("[data-add=query]").click();
  await query.last().locator("[data-key]").fill("mode");
  await query.last().locator("[data-value]").fill("a &+%#=粤");
  await find("[data-add=query]").click();
  await query.last().locator("[data-key]").fill("ignore");
  await query.last().locator("[data-value]").fill("private-query-42");
  await query.last().locator("[data-enabled]").uncheck();
  const preview="/notes/a%2Fb?mode=test&mode=a+%26%2B%25%23%3D%E7%B2%A4";
  assert.equal(await find(".api-preview").textContent(),preview);
  await query.last().locator("[data-remove]").click();
  assert.equal(await query.count(),2);
  await tab("headers");
  await header.locator("[data-value]").fill("private-header-42");
  await tab("params");
  await checkError(/请求头/);
  await header.locator("[data-key]").fill("bad name");
  await checkError(/请求头/);
  await header.locator("[data-key]").fill("X-Demo");
  await find("[data-add=header]").click();
  await header.last().locator("[data-key]").fill("X-Demo");
  await header.last().locator("[data-value]").fill("private-disabled-42");
  await header.last().locator("[data-enabled]").uncheck();
  await tab("body");
  assert.deepEqual(JSON.parse(await body.inputValue()),{title:""});
  await page.setViewportSize({width:844,height:390});
  assert.ok((await body.boundingBox()).height>=110);
  assert.ok((await find(".api-request").boundingBox()).x<(await find(".api-reply").boundingBox()).x);
  await page.setViewportSize({width:1440,height:900});
  await body.fill("{");
  await tab("params");
  await checkError(/JSON/);
  assert.equal(await body.getAttribute("aria-invalid"),"true");
  await body.fill('{"title":"private-value-42","id":9007199254740993}');
  await find("[data-format]").click();
  const formatted='{\n  "title": "private-value-42",\n  "id": 9007199254740993\n}';
  assert.equal(await body.inputValue(),formatted);
  assert.equal(await find(".api-numbers").textContent(),"1\n2\n3\n4");
  await page.keyboard.press("Escape");
  await dialog.waitFor({state:"hidden"});
  assert.equal(await selected(),before);
  assert.ok(await launch.evaluate(b=>b===document.activeElement));
  await codeSites(["api.py:2","api.py:3"]);
  assert.match(await find("#refs").textContent(),/路由注册.*处理函数.*add_note\(\)/s);
  await launch.click();
  assert.equal(await body.inputValue(),formatted);
  assert.deepEqual(requests,[]);
  await body.press("Control+Enter");
  await output.waitFor();
  assert.match(await result.textContent(),/HTTP 201 .*ms/s);
  assert.match(await output.textContent(),/\n.*<b>echo<\/b>/);
  assert.equal(await find("#response b").count(),0);
  assert.deepEqual(requests,[["POST","/prefix"+preview,"private-header-42",formatted,"application/json"]]);
  await find("[data-raw]").click();
  assert.equal(await output.textContent(),'{"text":"<b>echo</b>"}');
  await find("[data-copy-response]").click();
  await page.waitForFunction(()=>document.querySelector("[data-copy-response]").textContent==="已复制");
  assert.equal(await page.evaluate(()=>navigator.clipboard.readText()),await output.textContent());
  await find("[data-api-response=headers]").click();
  assert.match(await output.textContent(),/x-echo: private-response-42/);
  await find("[data-api-close]").click();
  assert.equal(await selected(),before);
  const download=page.waitForEvent("download");
  await find("#export").click();
  const contents=fs.readFileSync(await (await download).path(),"utf8");
  assert.doesNotMatch(contents,/private-[a-z]+-42|internal-default-42|<b>echo/);
  assert.ok(!contents.includes(api+"/prefix/"));

  await method("GET");
  assert.equal(await dialog.locator("input,textarea,#response").count(),0);
  await launch.click();
  assert.equal(await address.inputValue(),"");
  assert.equal(await body.count(),0);
  assert.equal(await query.locator("[data-key]").inputValue(),"mode");
  assert.ok(!await query.locator("[data-enabled]").isChecked());
  assert.equal(await header.locator("[data-key]").inputValue(),"X-Demo");
  assert.ok(!await header.locator("[data-enabled]").isChecked());
  await address.fill(api);
  await arg.fill("pending");
  await arg.press("Enter");
  assert.equal(requests.length,1);

  // Abort while streaming. A retry can start before the previous fetch settles.
  await page.clock.install();
  for(const action of ["cancel","close","timeout","retry"]){
    const receiving=page.waitForResponse(api+"/notes/pending");
    await send.click();
    await receiving;
    assert.ok(await address.isDisabled());
    const stop={
      cancel:()=>find("#cancel").click(),
      close:()=>page.keyboard.press("Escape"),
      timeout:()=>page.clock.fastForward(15001),
      retry:()=>dialog.evaluate(el=>{
        el.querySelector("#cancel").click();
        el.querySelector("[data-arg]").value="missing";
        el.querySelector("#send").click();
      })
    };
    await Promise.all([once(server,"aborted-stream",{signal:AbortSignal.timeout(5000)}),stop[action]()]);
    if(action==="retry")break;
    if(action==="close"){
      await dialog.waitFor({state:"hidden"});
      await launch.click();
      assert.equal(await arg.inputValue(),"pending");
    }
    assert.match(await result.textContent(),action==="timeout"?/超时/:/取消/);
    assert.ok(await address.isEnabled());
    assert.ok(await dialog.evaluate(el=>el.contains(document.activeElement)));
  }
  await output.waitFor();
  assert.match(await result.textContent(),/HTTP 404/);
  assert.equal(await output.textContent(),"<b>missing</b>");
  assert.equal(await find("#response b").count(),0);
  assert.deepEqual(requests.at(-1),["GET","/notes/missing",undefined,"",undefined]);
  await arg.fill("redirect");
  await arg.press("Meta+Enter");
  await find(".api-shell[data-state=error]").waitFor();
  assert.match(await result.textContent(),/重定向/);
  assert.ok(!requests.some(([,url])=>url==="/redirected"));
  await arg.fill("large");
  await send.click();
  await output.waitFor();
  const large=await output.textContent();
  assert.ok(large.endsWith("\n… 已截断")&&large.indexOf("\n")===200000);
  await find("[data-api-close]").click();
  await method("HEAD");
  await launch.click();
  assert.equal(await body.count(),0);
  await address.fill(api);
  await arg.fill("head");
  await query.locator("[data-value]").fill("auto");
  assert.ok(await query.locator("[data-enabled]").isChecked());
  await send.click();
  await output.waitFor();
  assert.match(await output.textContent(),/空响应/);
  assert.deepEqual(requests.at(-1),["HEAD","/notes/head?mode=auto",undefined,"",undefined]);
  await page.setViewportSize({width:390,height:844});
  assert.ok(await dialog.evaluate(el=>el.scrollWidth<=el.clientWidth&&el.clientWidth<=innerWidth));
  await find("[data-api-close]").click();
}

async function exercise(browser,{url,offline}){
  const context=await browser.newContext({viewport:{width:1440,height:900},permissions:["clipboard-read","clipboard-write"]});
  const page=await context.newPage();
  page.setDefaultTimeout(7000);
  const errors=[];
  page.on("pageerror",e=>errors.push(e.message));
  await page.goto(url);
  const find=s=>page.locator(s);
  const canvas=find("#viewport canvas");
  const attr=k=>canvas.getAttribute("data-"+k);
  const search=async text=>{
    await find("#query").fill(text);
    await find("#pop [data-pick]").first().click();
  };
  const codeSites=async expected=>{
    const button=find('[data-tab="code"]');
    await button.click();
    assert.equal(await button.getAttribute("aria-pressed"),"true");
    assert.equal(await button.locator("b").textContent(),String(expected.length));
    const sites=await find("[data-copy-site]").evaluateAll(all=>all.map(b=>b.dataset.copySite));
    assert.deepEqual(sites,expected);
  };
  assert.equal(await attr("edges"),"0");
  const count=Number(await attr("boxes"));
  assert.ok(count>=6);
  await search("table:notes");
  const sql=await find("#sql").textContent();
  assert.equal(sql,"CREATE TABLE notes (\n  id INTEGER PRIMARY KEY,\n  title TEXT NOT NULL\n);");
  assert.equal(await attr("edges"),"0");
  await find("#copySql").click();
  await page.waitForFunction(()=>document.getElementById("copySql").textContent==="已复制");
  assert.equal(await page.evaluate(()=>navigator.clipboard.readText()),sql);
  await codeSites(["api.py:8","schema #1 & 2.sql:1"]);
  assert.equal(await find(".code-site a").last().getAttribute("href"),
    "https://github.com/example/demo/blob/"+"a".repeat(40)+"/schema%20%231%20%26%202.sql#L1");
  await find("[data-copy-site]").last().click();
  await find(".code-site .copied").waitFor();
  assert.equal(await page.evaluate(()=>navigator.clipboard.readText()),"schema #1 & 2.sql:1");
  assert.equal(await attr("edges"),"0");
  await find('[data-tab="used"]').click();
  const roomCount=Number(await attr("rooms"));
  assert.ok(roomCount>=4);
  await find("#details [data-visit]").click();
  assert.equal(await attr("rooms"),"1");
  assert.equal(await attr("boxes"),"1");
  assert.equal(await attr("edges"),"0");
  assert.equal(await find("#sql").textContent(),sql);
  await page.keyboard.press("Escape");
  assert.equal(await find("#details [data-pick]").count(),1);
  await find("#leave-room").click();
  assert.equal(await attr("rooms"),String(roomCount));
  assert.equal(Number(await attr("boxes")),count);
  await find(".floor").nth(2).click();
  assert.equal(await attr("boxes"),"1");
  const rect=await canvas.boundingBox();
  for(let y=.50;y<.64;y+=.01){
    await page.mouse.move(rect.x+rect.width*.54,rect.y+rect.height*y);
    if(await find("#tip").isVisible())break;
  }
  assert.match(await find("#tip").textContent(),/notes/);
  assert.equal(await attr("edges"),"0");
  await page.mouse.down();
  await page.mouse.up();
  assert.equal(await attr("selected"),"table:notes");
  await find(".floor").click();
  assert.ok(Number(await attr("edges"))>0);
  assert.equal(Number(await attr("ghosts")),count-1);
  await find("#details [data-visit]").click();
  assert.equal(await attr("rooms"),"1");
  assert.equal(await attr("selected"),"table:notes");
  await find("#leave-room").click();
  assert.ok(Number(await attr("edges"))>0);
  assert.equal(await attr("selected"),"table:notes");
  await page.keyboard.press("Escape");
  assert.equal(await attr("edges"),"0");
  assert.equal(await attr("ghosts"),"0");
  await find("#reset").click();
  await find("#explode").click();
  await find("#reset").click();
  assert.equal(await attr("boxes"),String(count));
  await search("保存笔记");
  assert.equal(await find(".flow-node").count(),5);
  assert.equal(await find(".flow-edge").count(),4);
  assert.equal(await find(".flow-edge[data-from='3']").count(),0);
  await find(".flow-node.decision").click();
  assert.equal(await find(".flow-info p").textContent(),"检查 <b>标题</b>");
  assert.equal(await find(".flow-info p b").count(),0);
  assert.equal(await find(".flow-edge.current").count(),2);
  await find("[data-expand-flow]").click();
  assert.equal(await find("#flow-dialog[open] .flow-node").count(),5);
  await find('[data-flow-mode="general"]').click();
  assert.equal(await find(".flow-node").count(),4);
  await find("[data-mermaid]").click();
  await find('[data-mermaid]:has-text("已复制")').waitFor();
  assert.ok((await page.evaluate(()=>navigator.clipboard.readText())).includes('N2 -->|"无"| N3'));
  assert.equal(await find(".flow-edge.current").count(),2);
  await find("[data-go-step='4']").click();
  assert.equal(await find(".flow-node.success").getAttribute("aria-pressed"),"true");
  assert.equal(await find(".flow-members button").count(),2);
  await find("[data-detail-step='4']").click();
  assert.equal(await find(".flow-info strong").textContent(),"写入笔记");
  assert.equal(await find(".flow-node").count(),5);
  await find(".flow-node.decision").click();
  const zoom=await find("[data-zoom=fit]").textContent();
  await find("[data-zoom=in]").click();
  assert.notEqual(await find("[data-zoom=fit]").textContent(),zoom);
  await find("[data-zoom=fit]").click();
  assert.equal(await find("[data-zoom=fit]").textContent(),zoom);
  await find("[data-go-step='3']").click();
  assert.equal(await find(".flow-node.failure").getAttribute("aria-pressed"),"true");
  await page.keyboard.press("Escape");
  await find("#flow-slot .flow-node.failure").waitFor();
  assert.equal(await attr("selected"),"flow:0");
  await find(".flow-node.decision").press("Enter");
  await find("[data-go-step='4']").click();
  await find('[data-flow-mode="general"]').click();
  assert.equal(await find(".flow-node.success").getAttribute("aria-pressed"),"true");
  await find('[data-flow-mode="detail"]').click();
  assert.equal(await find(".flow-info strong").textContent(),"写入笔记");
  await find(".flow-targets button").click();
  assert.equal(await attr("selected"),"table:notes");
  await find("[data-back]").click();
  assert.equal(await find(".flow-info strong").textContent(),"写入笔记");
  await find("[data-expand-flow]").click();
  await find(".flow-site").click();
  assert.equal(await find(".code-site.matched button").getAttribute("data-copy-site"),"api.py:8");
  assert.equal(await find("#flow-dialog[open]").count(),0);
  await search("Notebook.get_page");
  assert.equal(await attr("selected"),"local:book");
  assert.equal(await attr("edges"),"0");
  assert.equal(await find("#choose-class").inputValue(),"book.py:4");
  assert.equal(await find(".class-purpose").textContent(),"按页码查阅 <b>正文</b>。");
  assert.equal(await find(".class-purpose b").count(),0);
  assert.match(await find(".class-member.matched").textContent(),/异步.*get_page\(i: int\) -> str/);
  assert.equal(await find(".member-info p").textContent(),"返回指定页的 <em>正文</em>。");
  assert.equal(await find(".member-info em").count(),0);
  assert.equal(await find("[data-use=call] .caller-name").textContent(),"Reader.first()");
  assert.equal(await find("[data-use=reference] .caller-name").textContent(),"Reader.register()");
  await find("[data-use=call] .caller-name").click();
  assert.match(await find(".class-member.matched").textContent(),/first/);
  assert.match(await find(".member-info").textContent(),/未发现可确认的直接调用/);
  await find("[data-back]").click();
  await find("[data-use=call] [data-jump-site]").click();
  assert.match(await find(".code-site.matched a").getAttribute("href"),/book\.py#L12$/);
  await find(".member-info .row [data-jump-site]").click();
  assert.match(await find(".code-site.matched a").getAttribute("href"),/book\.py#L7$/);
  await find(".base-link").click();
  assert.equal(await find(".class-purpose").textContent(),"保存记录的主键。");
  await find("#choose-class").selectOption("book.py:4");
  assert.equal(await find(".attributes .class-member code").textContent(),"pages");
  await find(".attributes .class-member").click();
  assert.equal(await find(".member-info p").textContent(),"保存全部页面。");
  assert.equal(await find("[data-use=read] .caller-name").textContent(),"Notebook.get_page()");
  assert.equal(await find("[data-use=write] .caller-name").textContent(),"Notebook.__init__()");
  assert.deepEqual(await find("[data-use=mutate] .use-sites small").allTextContents(),["one/use.py","two/use.py"]);
  await find("[data-use=mutate] .caller-name").last().click();
  assert.equal(await attr("selected"),"local:two/use");
  assert.equal(await find(".headline .grow").textContent(),"Loader.fill()");
  await find("[data-back]").click();
  assert.equal(await find(".headline .grow").textContent(),"Notebook.pages");
  await find(".class-member.matched").press("Enter");
  assert.equal(await find(".member-info").count(),0);
  await find(".class-heading button").click();
  assert.equal(await find(".code-site.matched button").getAttribute("data-copy-site"),"book.py:4");
  await search("dist:only-declared");
  assert.equal(await find("#class-view").count(),0);
  await codeSites([]);
  assert.match(await find("#refs").textContent(),/未找到可定位的项目代码/);
  await find('[data-tab="refs"]').click();
  assert.match(await find("#refs").textContent(),/requirements.txt:1/);
  await search("stdlib:sqlite3");
  await codeSites(["api.py:1"]);
  await search("Window::nativeEvent");
  await codeSites(["bridge.cpp:3"]);
  assert.equal(await find("#details h1").textContent(),"WM_COPYDATA");
  const receiver=await find("#handle-info").textContent();
  assert.match(receiver,/HWND/);
  assert.match(receiver,/Window::nativeEvent\(\)/);
  assert.match(receiver,/0x004A/);
  assert.equal(await find("#debug, #send").count(),0);
  await find("#details [data-visit]").click();
  assert.equal(await attr("boxes"),"3");
  assert.equal(await attr("rooms"),"1");
  await search("book_query");
  await codeSites(["bridge.cpp:6","bridge.cpp:7","bridge.cpp:8"]);
  assert.match(await find("#refs").textContent(),/book_create\(\).*book_query\(\).*book_close\(\)/s);
  assert.equal(await find("#handle-info pre").textContent(),"int book_query(\n  BookHandle h,\n  const char *key\n)");
  assert.match(await find("#handle-info").textContent(),/book_create\(\).*book_close\(\)/s);
  assert.equal(await find("#debug, #send").count(),0);
  await find("#leave-room").click();
  await page.keyboard.press("Escape");
  await search("add_note");
  assert.equal(await find("#details h1").textContent(),"POST /notes/<key>");
  assert.equal(await find("#details code").textContent(),"add_note()");
  await page.getByRole("button",{name:"GET",exact:true}).click();
  assert.equal(await find("#details code").textContent(),"read_note()");
  await page.getByRole("button",{name:"POST",exact:true}).click();
  await find("#details [data-visit]").click();
  assert.equal(await attr("boxes"),"3");
  assert.equal(await attr("rooms"),"1");
  await exerciseApi(page,codeSites);
  await search("table:notes");
  assert.equal(await find("#sql").textContent(),sql);
  await codeSites(["api.py:8","schema #1 & 2.sql:1"]);
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await search("pages");
  assert.equal(await find(".attributes .matched code").textContent(),"pages");
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await page.addInitScript(()=>{
    Object.defineProperty(navigator,"clipboard",{value:undefined});
    const get=HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext=function(k,...args){
      return k.startsWith("webgl")?null:get.call(this,k,...args);
    };
  });
  await page.goto(offline);
  assert.ok(await find("#list").isVisible());
  assert.equal(await find("[data-visit]").count(),0);
  await find('#list [data-pick="table:notes"]').click();
  assert.equal(await find("#sql").textContent(),sql);
  await codeSites(["api.py:8","schema #1 & 2.sql:1"]);
  assert.equal(await find(".code-site a").count(),0);
  await find("[data-copy-site]").first().click();
  assert.equal(await find(".code-site input").inputValue(),"api.py:8");
  await search("合流示例");
  assert.equal(await find('[data-flow-mode="general"]').getAttribute("aria-pressed"),"true");
  assert.equal(await find(".flow-node").count(),6);
  await find("[data-mermaid]").click();
  const general=await find(".flow-source").inputValue();
  assert.ok(general.startsWith("```mermaid\nflowchart TD"));
  assert.ok(general.includes('N2 -->|"是"| N3'));
  assert.equal(general.match(/--> N5/g).length,2);
  assert.equal(await find('.flow-edge[data-to="5"]').count(),2);
  await find('[data-step="3"]').click();
  await find('[data-detail-step="4"]').click();
  assert.equal(await find(".flow-node").count(),9);
  await find("[data-mermaid]").click();
  assert.ok((await find(".flow-source").inputValue()).includes("N4 --> N7"));
  assert.equal(await find(".flow-info strong").textContent(),"核对版本");
  await find('[data-go-step="7"]').click();
  assert.equal(await find(".flow-info strong").textContent(),"汇总结果");
  await search("循环示例");
  await find("[data-expand-flow]").click();
  await find('[data-flow-mode="general"]').click();
  assert.equal(await find(".flow-edge.loop[data-to='1']").count(),1);
  await find("[data-mermaid]").click();
  assert.ok((await find(".flow-source").inputValue()).includes('N2 -->|"继续"| N1'));
  await find("[data-step='2']").click();
  await find("[data-go-step='1']").click();
  assert.equal(await find(".flow-info strong").textContent(),"检查");
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await find("[data-close-flow]").click();
  await search("Notebook");
  assert.equal(await find(".methods .class-member").count(),2);
  await find(".attributes .class-member").click();
  await find("[data-use=mutate] .use-sites button").first().click();
  assert.equal(await find(".code-site.matched [data-copy-site]").getAttribute("data-copy-site"),"one/use.py:4");
  assert.equal(await find(".code-site a").count(),0);
  assert.deepEqual(errors,[]);
  await context.close();
}

runBrowser({root,server},async browser=>{
  const url=fixture();
  await new Promise(resolve=>server.listen(0,"127.0.0.1",resolve));
  await exerciseDirect(browser,url.direct);
  await exercisePlan(browser,url);
  await exerciseSearch(browser,url.url);
  await exercise(browser,url);
  console.log("Direct offline HTML, 2D plans, project-wide search, 3D, room navigation, business flowcharts, class details, source locations, window and library interfaces, SQL clipboard, API validation, echo, cancellation and retry, export privacy, mobile and WebGL fallback passed.");
});
