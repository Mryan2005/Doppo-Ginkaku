/* Run with Playwright and Chrome. Only synthetic data and a loopback echo endpoint are used. */
const {chromium}=require("playwright");
const assert=require("node:assert/strict");
const {execFileSync}=require("node:child_process");
const fs=require("node:fs"),os=require("node:os"),path=require("node:path");
const {pathToFileURL}=require("node:url");
const http=require("node:http");

const root=fs.mkdtempSync(path.join(os.tmpdir(),"map-view-"));
const cli=path.resolve(__dirname,"../../plugins/software-development-framework/skills/project-map/scripts/project_map.py");
const requests=[];
const server=http.createServer(async(req,res)=>{
  res.setHeader("Access-Control-Allow-Origin","*");
  res.setHeader("Access-Control-Allow-Methods","GET,POST");
  res.setHeader("Access-Control-Allow-Headers","Content-Type,X-Demo");
  if(req.method==="OPTIONS"){res.writeHead(204);res.end();return}
  let body="";
  for await(const chunk of req)body+=chunk;
  requests.push([req.method,req.url,req.headers["x-demo"],body]);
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

@app.get('/notes/<key>')
def read_note(key):
    return jsonify({'ok':True}), 200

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
  const direct=execFileSync(process.env.PYTHON||"python3",["-B",cli,"html","--output","direct map.html"],
    {cwd:root,encoding:"utf8"}).trim();
  assert.equal(direct,path.join(root,"direct map.html"));
  const scan=JSON.parse(execFileSync(process.env.PYTHON||"python3",["-B",cli,"--project",root,"scan"]));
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
  ]}];
  fs.writeFileSync(notes,JSON.stringify({architecture:scan.architecture.stamp,business,notes:[{id:book.id,stamp:book.stamp,what:"书本",role:"记录页面",
    classes:{"book.py:1":"保存记录的主键。","book.py:4":"按页码查阅 <b>正文</b>。"},
    members:{"book.py:7:get_page":"返回指定页的 <em>正文</em>。","book.py:6:pages":"保存全部页面。"}}]}));
  function page(name,...extra){
    const out=path.join(root,name+".html");
    execFileSync(process.env.PYTHON||"python3",["-B",cli,"--project",root,"--notes",notes,"export","--output",out,...extra]);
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
  assert.equal(await hits.count(),5);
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
  assert.equal(await attr("boxes"),"2");
  assert.equal(await attr("rooms"),"1");
  await find("#debug summary").click();
  await find("#baseUrl").fill("file:///not-a-service");
  await find("#send").click();
  assert.match(await find("#result").textContent(),/检查地址/);
  await find("#baseUrl").fill("http://127.0.0.1:"+server.address().port);
  await find("[data-arg]").fill("a/b");
  await find("#qs").fill("mode=test");
  await find("#headers").fill('{"X-Demo":"private-header-42"}');
  await find("#body").fill('{"title":"private-value-42"}');
  await codeSites(["api.py:2","api.py:3"]);
  assert.match(await find("#refs").textContent(),/路由注册.*处理函数.*add_note\(\)/s);
  assert.equal(await find("#body").inputValue(),'{"title":"private-value-42"}');
  assert.deepEqual(requests,[]);
  await find("#send").click();
  await find("#response").waitFor({state:"visible"});
  assert.match(await find("#result").textContent(),/HTTP 201 .*ms/);
  assert.match(await find("#response").textContent(),/<b>echo<\/b>/);
  assert.equal(await find("#response b").count(),0);
  assert.deepEqual(requests,[["POST","/notes/a%2Fb?mode=test","private-header-42",'{"title":"private-value-42"}']]);
  const download=page.waitForEvent("download");
  await find("#export").click();
  const contents=fs.readFileSync(await (await download).path(),"utf8");
  assert.doesNotMatch(contents,/private-header-42|private-value-42|internal-default-42|<b>echo/);
  await page.setViewportSize({width:390,height:844});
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
  await search("循环示例");
  await find("[data-expand-flow]").click();
  assert.equal(await find(".flow-edge.loop[data-to='1']").count(),1);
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

(async()=>{
  let browser;
  try{
    const url=fixture();
    await new Promise(resolve=>server.listen(0,"127.0.0.1",resolve));
    browser=await chromium.launch({executablePath:process.env.CHROME||undefined,headless:true,
      args:["--enable-unsafe-swiftshader","--disable-dev-shm-usage"]});
    await exerciseDirect(browser,url.direct);
    await exercisePlan(browser,url);
    await exerciseSearch(browser,url.url);
    await exercise(browser,url);
    console.log("Direct offline HTML, 2D plans, project-wide search, 3D, room navigation, business flowcharts, class details, source locations, window and library interfaces, SQL clipboard, API echo, export privacy, mobile and WebGL fallback passed.");
  }finally{
    if(browser)await browser.close();
    server.close();fs.rmSync(root,{recursive:true,force:true});
  }
})().catch(e=>{console.error(e);process.exitCode=1});
