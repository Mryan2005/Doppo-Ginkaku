/* Verify the actual offline viewer. No app or external network is needed. */
const {chromium}=require("playwright");
const assert=require("node:assert/strict");
const {execFileSync}=require("node:child_process");
const path=require("node:path");

(async()=>{
  const html=execFileSync(process.env.PYTHON||"python3",
    ["-B",path.resolve(__dirname,"../../tests/test_project_map_clients.py")],{encoding:"utf8"});
  const browser=await chromium.launch({executablePath:process.env.CHROME||undefined,
    args:["--enable-unsafe-swiftshader"],headless:true});
  try{
    const page=await browser.newPage({viewport:{width:1440,height:900}});
    const errors=[],url="http://127.0.0.1/map";
    page.setDefaultTimeout(5000);
    page.on("pageerror",e=>errors.push(e.message));
    await page.route("**/*",route=>{
      if(route.request().url()===url)return route.fulfill({body:html,contentType:"text/html; charset=utf-8"});
      errors.push(route.request().url());
      return route.abort();
    });
    await page.goto(url);
    const find=s=>page.locator(s);
    const open=async selector=>{
      await find(selector).click({button:"right"});
      await find('#node-menu [data-action="transfer"]').click();
    };
    const chain=["POST /api/favorites","submit()","validate()","save_favorite()"];
    const trace=()=>find(".tx-point strong").allTextContents();
    const single=async id=>{
      assert.equal(await find(".tx-single .tx-point").count(),1);
      assert.equal(await find(".tx-origin").getAttribute("data-locate"),id);
      assert.equal(await find(".tx-arrow,.tx-ports,.tx-site,.tx-empty").count(),0);
      await find(".tx-point").press("Enter");
      assert.ok(await find("#transfer-dialog").isVisible());
      assert.equal(await find(".tx-locate").getAttribute("data-locate"),id);
    };
    const api="api:api.py:6:POST",box=`[data-node="${api}"]`,card=`.tx-point[data-locate="${api}"]`;
    const debug=find("#api-dialog"),dialog=find("#transfer-dialog");
    const inDebug=find("#api-dialog [data-transfers]");
    const chosen=()=>find("#plan [data-node][aria-pressed=true]").getAttribute("data-node");
    const detail=find(".tx-node-title strong");
    const ports=()=>find(".tx-ports>div").evaluateAll(rows=>rows.map(row=>[...row.children].map(el=>el.textContent)));
    const selectedPoint=async(id,site,neighbors)=>{
      assert.ok(await dialog.isVisible());
      assert.equal(await find(".tx-point.tx-origin").getAttribute("data-locate"),id);
      assert.equal(await find(".tx-point[aria-pressed=true]").getAttribute("data-locate"),id);
      assert.equal(await detail.textContent(),await find(".tx-origin strong").textContent());
      assert.equal(await find(".tx-node-floor").textContent(),await find(".tx-origin .tx-floor").textContent());
      assert.equal(await find(".tx-ports>div").count(),neighbors);
      assert.ok(await find(".tx-locate").isVisible());
      assert.equal(await find(".tx-locate").getAttribute("data-locate"),id);
      assert.equal(await find(".tx-arrow.tx-adjacent").count(),neighbors);
      assert.equal(await find(".tx-arrow.tx-adjacent[aria-pressed=true]").count(),1);
      assert.equal(await find(".tx-site").innerText(),site);
    };
    // Both launchers must open the same full path. Arrow clicks must not change the underlying map.
    await find(box).click();
    await find("#details .api-actions #debug + [data-transfers]").click();
    assert.deepEqual(await trace(),chain);
    await selectedPoint(api,"api.py:7",1);
    assert.match(await find(".tx-node-title small").innerText(),/处理函数 submit\(\)/);
    await find('.tx-arrow[data-edge="2"]').click();
    assert.equal(await find(".tx-node,.tx-origin,.tx-adjacent,.tx-locate[data-locate]").count(),0);
    assert.ok(await find(".tx-locate").isHidden());
    await page.keyboard.press("Escape");
    // Explicitly opening a verified client still allows inspecting its call site.
    await open('[data-node="local:client.ts"]');
    assert.deepEqual(await trace(),["addFavorite()",...chain]);
    await find(".tx-point").first().press("Space");
    await selectedPoint("local:client.ts","client.ts:3",1);
    assert.deepEqual(await ports(),[["传出",chain[0],"前端请求"]]);
    assert.match(await find(".tx-node-title small").innerText(),/client\.ts.*前端调用/);
    await find('[data-object="1"]').click();
    assert.deepEqual(await trace(),["addFavorite()",...chain]);
    assert.deepEqual(await ports(),[["传入",chain[0],"前端响应"]]);
    await page.keyboard.press("Escape");
    await open(box);
    // Two different functions in the same module must not share a selection.
    await find(".tx-point strong").nth(1).click();
    await selectedPoint("local:api","api.py:7",2);
    assert.equal(await detail.textContent(),chain[1]);
    assert.equal(await find(".tx-signature").innerText(),"submit(dto: FavoriteDTO) -> Favorite");
    await find(".tx-point").nth(2).press("Enter");
    await selectedPoint("local:api","api.py:8",2);
    assert.equal(await detail.textContent(),chain[2]);
    assert.equal(await find(".tx-node p").count(),0);
    assert.deepEqual(await ports(),[["传入",chain[1],"传参"],["传出",chain[3],"传参"]]);
    await find('.tx-arrow[data-edge="2"]').click();
    await selectedPoint("local:api","api.py:13",2);
    assert.deepEqual(await trace(),chain);
    assert.equal(await chosen(),api);
    await find(card).click();
    await selectedPoint(api,"api.py:7",1);
    assert.equal(await find(".tx-direction b").innerText(),"请求");
    await page.keyboard.press("Escape");
    assert.equal(await chosen(),api);
    assert.equal(await find("#details h1").innerText(),chain[0]);

    // Only explicit map navigation can close the inspector. Keep draft, selection and focus on Escape.
    await find("#debug").click();
    const draft='{"folder":"unsubmitted"}',query=find('[data-pairs="query"]');
    await find("#baseUrl").fill(url);
    await find('[data-api-tab="params"]').click();
    await query.locator("[data-key]").fill("mode");
    await query.locator("[data-value]").fill("preview");
    await find('[data-api-tab="body"]').click();
    await find("#body").fill(draft);
    await inDebug.click();
    assert.ok(await debug.isVisible());
    assert.deepEqual(await trace(),chain);
    await selectedPoint(api,"api.py:7",1);
    await find('[data-object="1"]').click();
    await find(".tx-arrow").first().click();
    await find(card).press("Enter");
    await selectedPoint(api,"api.py:8",1);
    assert.equal(await find(".tx-direction b").innerText(),"响应");
    // Selecting the return object preserves the API entry and the original response evidence.
    assert.deepEqual(await trace(),chain);
    assert.deepEqual(await find(".tx-arrow span").allTextContents(),["请求","调用","调用"]);
    assert.equal(await find(".tx-path .tx-origin").getAttribute("data-locate"),api);
    assert.match(await find(".tx-result").innerText(),/Favorite/);
    assert.match(await find(".tx-direction").innerText(),/submit\(\).*POST \/api\/favorites/s);
    await page.keyboard.press("Escape");
    assert.ok(await dialog.isHidden());
    assert.ok(await inDebug.evaluate(e=>e===document.activeElement));
    assert.ok(await find("#body").isVisible());
    assert.equal(await find("#body").inputValue(),draft);
    assert.equal(await query.locator("[data-value]").inputValue(),"preview");
    assert.equal(await find("#baseUrl").inputValue(),url);
    assert.equal(await find(".api-shell").getAttribute("data-state"),"empty");
    assert.equal(await chosen(),api);
    await inDebug.click();
    await dialog.locator("[data-close]").click();
    assert.ok(await debug.isVisible());
    await inDebug.click();
    await find(card).click();
    await find(".tx-site").click();
    assert.equal(await find("dialog[open]").count(),0);
    assert.equal(await find(".matched [data-copy-site]").getAttribute("data-copy-site"),"api.py:7");
    assert.deepEqual(errors,[]);
    await page.reload();
    await open(box);
    assert.deepEqual(await trace(),chain);
    assert.equal(await find(".tx-fields>div").count(),3);
    assert.equal(await find(".tx-arrow").count(),3);
    assert.equal(await find(".tx-site").innerText(),"api.py:7");
    await find('.tx-arrow[data-edge="1"]').click();
    assert.equal(await find(".tx-site").innerText(),"api.py:8");
    await find(".tx-site").click();
    assert.equal(await find(".matched [data-copy-site]").getAttribute("data-copy-site"),"api.py:8");
    await find("#details [data-transfers]").click();
    await find('[data-object="1"]').click();
    assert.deepEqual(await trace(),chain);
    assert.equal(await find(".tx-schema span").innerText(),"favorites");
    await find(".tx-point").last().click();
    await selectedPoint("local:service","api.py:13",1);
    assert.deepEqual(await ports(),[["传出",chain[2],"返回"]]);
    await find(".tx-locate").click();
    assert.equal(await find("#details h1").innerText(),"service");
    await find("#table").click();
    await open('#list [data-pick="table:favorites"]');
    assert.deepEqual(await trace(),chain);
    await page.keyboard.press("Escape");
    await open('#list [data-pick="stdlib:dataclasses"]');
    await single("stdlib:dataclasses");
    await page.keyboard.press("Escape");
    await page.goto(url);
    await page.reload();
    await find("#threeD").click();
    await find("#viewport canvas").waitFor();
    // Pick an actual API box in this fixed-size model. Right-drag must remain a pan.
    await page.mouse.move(726,364);
    await page.mouse.click(726,364,{button:"right"});
    await find('#node-menu [data-action="transfer"]').click();
    assert.deepEqual(await trace(),chain);
    await page.keyboard.press("Escape");
    await page.mouse.move(726,364);
    await page.mouse.down({button:"right"});
    await page.mouse.move(755,380,{steps:4});
    await page.mouse.up({button:"right"});
    assert.equal(await find("#node-menu").isVisible(),false);
    // Exercise the same viewer with a fork, join, cycle, and same-name types with different IDs.
    const payload=await find("#projectData").textContent();
    const report=JSON.parse(payload);
    const types=["fork","loop","return","long","storage"].map((id,i)=>({
      id,name:"DTO",file:"models.py",line:i+1,fields:[{name:id,type:"str"}]
    }));
    types[0].table="Favorites";
    const module=report.data.nodes.find(n=>n.id==="local:api");
    module.summary="模块说明 <b>原文</b>";
    module.functions.push({...module.functions[0],id:"second-submit"});
    module.classes=[{id:"Store",name:"Store",file:"api.py",line:1,bases:[],attributes:[],methods:[
      {id:"save",name:"save",line:2,signature:"save(value: <DTO>)",purpose:"写入收藏",uses:[]}
    ]}];
    Object.assign(report.data.nodes.find(n=>n.id==="table:favorites"),{
      ai:{what:"收藏记录"},columns:[{name:"id"},{name:"owner"}]
    });
    const rows=(objectId,pairs)=>pairs.map(([fromFunction,toFunction],i)=>({
      objectId,source:"local:api",target:"local:api",fromFunction,toFunction,
      file:"api.py",line:i+1,kind:"argument",label:"传参",detail:"fixture"
    }));
    const [request,save,write,read,result]=rows("storage",[
      ["submit","service"],["service","Store.save"],["Store.save",""],["","findById"],["findById","service"]
    ]);
    Object.assign(report.data,{transferObjects:types,transfers:[
      ...rows("fork",["AB","AC","BD","CD","DE","DE"]),...rows("loop",["AB","BC","CA"]),
      ...rows("return",["AB","BC","CB","BA"]),
      ...rows("long",["AB",["B","createFavoriteWithLongName"],["createFavoriteWithLongName","D"],"DE","EF"]),
      request,save,{...write,target:"table:favorites",kind:"write",label:"写入"},
      {...read,source:"table:favorites",kind:"read",label:"读取"},result
    ]});
    await page.route(url+"/paths",r=>r.fulfill({body:html.replace(payload,()=>JSON.stringify(report)),contentType:"text/html; charset=utf-8"}));
    await page.goto(url+"/paths");
    await open('[data-node="local:api"]');
    const segments=()=>find(".tx-path").evaluateAll(list=>list.map(row=>
      [...row.querySelectorAll("strong")].map(el=>el.innerText[0]).join("")));
    assert.deepEqual(await segments(),["ABD","ACD","DE"]);
    await find(".tx-path").nth(1).locator(".tx-point").last().click();
    await selectedPoint("local:api","api.py:4",1);
    assert.deepEqual(await ports(),[["传入","C()","传参"]]);
    assert.equal(await find(".tx-node p").innerText(),"所属模块 · 模块说明 <b>原文</b>");
    assert.equal(await find(".tx-node p b").count(),0);
    await find(".tx-path").last().locator(".tx-point").first().click();
    await selectedPoint("local:api","api.py:5",1);
    assert.deepEqual(await ports(),[["传出","E()","传参"]]);
    await find(".tx-arrow").last().click();
    await find('[aria-label="下一条依据"]').click();
    await selectedPoint("local:api","api.py:6",1);
    await find('[data-object="1"]').click();
    assert.deepEqual(await segments(),["ABCA"]);
    assert.equal(await find(".tx-fields code").first().innerText(),"loop");
    await selectedPoint("local:api","api.py:1",1);
    assert.deepEqual(await ports(),[["传出","B()","传参"]]);
    await find(".tx-point").last().click();
    await selectedPoint("local:api","api.py:3",1);
    assert.deepEqual(await ports(),[["传入","C()","传参"]]);
    await find('[data-object="2"]').click();
    assert.deepEqual(await segments(),["ABC","CBA"]);
    await page.setViewportSize({width:1280,height:800});
    await find('[data-object="3"]').click();
    assert.equal(await find(".tx-point").count(),6);
    for(const el of await find(".tx-path,.tx-point strong").all()){
      assert.ok(await el.evaluate(e=>e.scrollWidth<=e.clientWidth+1&&e.scrollHeight<=e.clientHeight+1));
    }
    await page.keyboard.press("Escape");
    await open('[data-node="table:favorites"]');
    assert.deepEqual(await find(".tx-path").evaluateAll(list=>list.map(row=>
      [...row.querySelectorAll("strong")].map(el=>el.textContent))),[
      ["favorites","findById()","service()"],["service()","Store.save()","favorites"],["submit()","service()"]
    ]);
    await selectedPoint("table:favorites","api.py:4",1);
    assert.deepEqual(await ports(),[["传出","findById()","读取"]]);
    await find(".tx-path").nth(1).locator(".tx-point").last().click();
    await selectedPoint("table:favorites","api.py:3",1);
    assert.equal(await find(".tx-node p").innerText(),"收藏记录");
    assert.match(await find(".tx-node-title small").innerText(),/2 列/);
    assert.deepEqual(await ports(),[["传入","Store.save()","写入"]]);
    await find(".tx-path").nth(1).locator(".tx-point").nth(1).click();
    assert.equal(await find(".tx-signature").innerText(),"save(value: <DTO>)");
    assert.equal(await find(".tx-node p").innerText(),"写入收藏");
    await find(".tx-path").last().locator(".tx-point").first().click();
    assert.equal(await detail.textContent(),"submit()");
    assert.equal(await find(".tx-signature").count(),0); // Ambiguous symbol, no guessed signature.
    await find('[data-object="1"]').click();
    assert.deepEqual(await segments(),["ABD","ACD","DE"]);
    assert.equal(await find(".tx-schema span").innerText(),"Favorites");
    assert.equal(await find(".tx-origin,.tx-node").count(),0);
    assert.ok(await find(".tx-locate").isHidden());
    await page.setViewportSize({width:375,height:500});
    await find(".tx-point").first().click();
    assert.ok(await dialog.evaluate(e=>{
      const node=e.querySelector(".tx-node").getBoundingClientRect();
      return e.scrollWidth<=e.clientWidth&&node.top>=e.querySelector(".tx-header").getBoundingClientRect().bottom-1
        &&node.bottom<=e.getBoundingClientRect().bottom+1;
    }));
    await page.setViewportSize({width:1280,height:800});
    // A legacy flow may expose only a component matching an exact API ID or file and line.
    const legacy=JSON.parse(payload);
    const flow=(id,line,links)=>({
      id:"flow:"+id,name:id,room:"收藏",layers:[1],kind:"flow",declarations:[],
      evidence:[{file:"api.py",line,links,title:id,role:id,next:[]}]
    });
    legacy.data.nodes.push(flow("api",1,[api]),flow("line",7,[]),
      flow("unrelated",3,["local:api"]),flow("explicit",1,[api]),
      {...flow("actual",1,[]),summary:"核对收藏内容"});
    const dto=legacy.data.transfers.find(t=>t.source===api&&t.kind==="request");
    legacy.data.transfers.push(
      {...dto,source:"local:api",fromFunction:"unrelated",toFunction:"other",line:4},
      {...dto,source:"local:api",fromFunction:"importItems",toFunction:"submit",flowId:"flow:explicit"},
      {...dto,source:"flow:actual",flowId:"flow:actual"});
    await page.route(url+"/flows",r=>r.fulfill({body:html.replace(payload,()=>JSON.stringify(legacy)),contentType:"text/html; charset=utf-8"}));
    await page.goto(url+"/flows");
    for(const id of ["api","line"]){
      await open(`[data-node="flow:${id}"]`);
      assert.deepEqual(await trace(),chain);
      assert.match(await find(".tx-related").innerText(),id==="api"?/API.*关联/:/源码位置.*关联/);
      assert.equal(await find("[data-flow],.tx-origin").count(),0);
      assert.ok(await find(".tx-locate").isHidden());
      await find(card).click();
      await selectedPoint(api,"api.py:7",1);
      assert.deepEqual(await trace(),chain);
      assert.ok(await find(".tx-related").isVisible());
      await page.keyboard.press("Escape");
    }
    await open('[data-node="flow:unrelated"]');
    await single("flow:unrelated");
    await page.keyboard.press("Escape");
    await open('[data-node="flow:actual"]');
    await find(".tx-point").last().click();
    await find(".tx-point").first().press("Enter");
    await selectedPoint("flow:actual","api.py:7",1);
    assert.equal(await find(".tx-node-floor").innerText(),"L3");
    assert.equal(await find(".tx-node p").innerText(),"核对收藏内容");
    await page.keyboard.press("Escape");
    await open(box);
    assert.deepEqual(await trace(),chain);
    await find('[data-flow="1"]').click();
    assert.match(await find(".tx-related").innerText(),/POST .*关联/);
    assert.deepEqual(await trace(),["importItems()","submit()"]);
    assert.ok(await find(".tx-locate").isHidden());
    assert.equal(await find(".tx-origin,.tx-node").count(),0);

    // Two occurrences of one API and a different endpoint share the second page of a named flow.
    const multi=JSON.parse(payload),peer="api:api.py:10:POST",flowId="flow:review",empty="api:api.py:12:ANY";
    const endpoint=multi.data.nodes.find(n=>n.id===api);
    multi.data.nodes.push(flow("review",7,[api,peer]),{...endpoint,id:peer,name:"POST /review",
      api:{...endpoint.api,path:"/review",handler:"review"}},
      {...endpoint,id:empty,name:"ANY /ping",api:{...endpoint.api,path:"/ping",handler:"ping",method:"ANY"}});
    const response=multi.data.transfers.find(t=>t.target===api&&t.kind==="response");
    const {objectId}=response;
    const schema=multi.data.transferObjects.find(t=>t.id===objectId);
    schema.fields.push(...Array.from({length:8},(_,i)=>({name:"field"+i,type:"str"})));
    multi.data.transfers.push(...[
      ...[1,2,3,4].map(line=>({...response,fromFunction:"reply"+line,line})),
      {...dto,objectId,toFunction:"accept"},
      ...rows(objectId,[["accept","check"],["check","approve"],["approve","review"]]),
      {...response,fromFunction:"review",target:peer,line:11}
    ].map(t=>({...t,flowId})));
    await page.route(url+"/multi",r=>r.fulfill({body:html.replace(payload,()=>JSON.stringify(multi)),contentType:"text/html; charset=utf-8"}));
    await page.goto(url+"/multi");
    await find(box).click();
    await find("#debug").click();
    await inDebug.click();
    await find('[data-object="1"]').click();
    await find('[data-flow="1"]').click();
    assert.deepEqual(await find(".tx-path").first().locator(".tx-point strong").allTextContents(),
      ["POST /api/favorites","reply1()"]);
    await find(".tx-path").first().locator(".tx-point").last().click();
    assert.equal(await detail.textContent(),"reply1()");
    await find('[aria-label="下一页"]').click();
    await selectedPoint(api,"api.py:4",1);
    assert.equal(await find(card).count(),2);
    await find(card).first().click();
    await selectedPoint(api,"api.py:4",1);
    await find(card).last().click();
    await selectedPoint(api,"api.py:7",1);
    const lane=find(".tx-path").last();
    assert.equal(await lane.locator(".tx-origin").count(),1);
    await page.setViewportSize({width:760,height:940});
    const before=await trace(),fields=find(".tx-fields");
    await lane.evaluate(e=>{e.scrollLeft=e.scrollWidth});
    await fields.evaluate(e=>{e.scrollTop=24});
    const offset=await lane.evaluate(e=>e.scrollLeft);
    assert.ok(offset>0);
    await lane.locator(".tx-point").nth(4).click();
    await selectedPoint("local:api","api.py:3",2);
    assert.equal(await lane.evaluate(e=>e.scrollLeft),offset);
    assert.equal(await fields.evaluate(e=>e.scrollTop),24);
    await lane.locator(".tx-point").last().click();
    await selectedPoint(peer,"api.py:11",1);
    assert.deepEqual(await trace(),before);
    assert.equal(await lane.evaluate(e=>e.scrollLeft),offset);
    assert.equal(await fields.evaluate(e=>e.scrollTop),24);
    assert.equal(await find('[data-object][aria-pressed=true]').innerText(),"Favorite");
    assert.equal(await find('[data-flow][aria-pressed=true]').innerText(),"review");
    assert.ok(await find('[aria-label="下一页"]').isDisabled());
    assert.equal(await chosen(),api);
    assert.ok(await debug.isVisible());
    await find(".tx-locate").click();
    assert.equal(await find("dialog[open]").count(),0);
    assert.equal(await chosen(),peer);
    assert.equal(await find("#details h1").innerText(),"POST /review");
    // A long path can end outside the initial viewport. Reveal the selected L4 on first open.
    await find("#details .api-actions [data-transfers]").click();
    assert.ok(await find(".tx-origin").evaluate(e=>{
      const card=e.getBoundingClientRect(),lane=e.parentElement.getBoundingClientRect();
      return card.left>=lane.left-1&&card.right<=lane.right+1;
    }));
    await page.keyboard.press("Escape");
    await page.setViewportSize({width:1280,height:800});
    await find(`[data-node="${empty}"]`).click();
    assert.equal(await find("#debug").count(),0);
    await find("#details .api-actions [data-transfers]").click();
    await single(empty);
    assert.deepEqual(await trace(),["ANY /ping"]);
    await page.keyboard.press("Escape");
    assert.equal(await chosen(),empty);
    // Only a handler response exists. The path starts at the API. No made-up browser or request DTO.
    const backend=JSON.parse(payload),index=backend.data.nodes.find(n=>n.id===api);
    index.name="GET /api/info";
    Object.assign(index.api,{method:"GET",path:"/api/info",handler:"InfoController.info",
      statuses:[200],fields:[],output:[]});
    const info=flow("info",7,[api]);
    info.evidence[0].next=[{to:2,label:""}];
    info.evidence.push({file:"api.py",line:8,title:"返回信息",role:"返回版本信息",outcome:"success",next:[],links:[]});
    backend.data.nodes=backend.data.nodes.filter(n=>n.room!=="前端调用");
    backend.data.nodes.push(info);
    backend.data.transfers=[{...response,flowId:info.id,source:info.id,fromFunction:"info"}];
    await page.route(url+"/backend",r=>r.fulfill({body:html.replace(payload,()=>JSON.stringify(backend)),contentType:"text/html; charset=utf-8"}));
    await page.goto(url+"/backend");
    await open(box);
    assert.deepEqual(await trace(),["GET /api/info","info()"]);
    assert.deepEqual(await find(".tx-floor").allTextContents(),["L4","L3"]);
    assert.doesNotMatch(await dialog.innerText(),/前端/);
    assert.equal(await find(".tx-arrow span").innerText(),"请求");
    await selectedPoint(api,"api.py:8",1);
    assert.match(await find(".tx-result").innerText(),/HTTP 200.*返回版本信息/s);
    await find(".tx-point").last().click();
    await selectedPoint(info.id,"api.py:8",1);
    assert.deepEqual(await ports(),[["传出",index.name,"响应"]]);
    assert.equal(await find(".tx-direction b").innerText(),"响应");
    await find(".tx-result .tx-source").click();
    assert.equal(await find(".matched [data-copy-site]").getAttribute("data-copy-site"),"api.py:8");
    await open('[data-node="flow:info"]');
    assert.deepEqual(await trace(),["GET /api/info","info()"]);
    await selectedPoint(info.id,"api.py:8",1);
    await page.keyboard.press("Escape");
    // A route key is a single value, not a DTO. The HTTP outcome never adds a reverse edge.
    const deletion=JSON.parse(payload),data=deletion.data;
    const route=data.nodes.find(n=>n.id===api),table=data.nodes.find(n=>n.id==="table:favorites");
    route.name="DELETE /favorites/{id}";
    Object.assign(route.api,{method:"DELETE",path:"/favorites/{id}",handler:"Controller.remove",
      routeArgs:["id"],statuses:[204],output:[],fields:[]});
    const removal=flow("remove",7,[api]);
    removal.evidence[0].next=[{to:2,label:""}];
    removal.evidence.push({file:"api.py",line:9,role:"done",title:"204",outcome:"success",next:[],links:[]});
    data.nodes.push(removal,{...table,id:"table:unlinked",name:"unlinked",columns:["id INT PRIMARY KEY","tag VARCHAR(80)"],
      evidence:[{file:"models.py",line:4,role:"映射"}]});
    data.transferObjects=[{id:"key",name:"id",valueKind:"path",valueType:"int",file:"api.py",line:7}];
    data.transfers=[
      [api,removal.id,"","remove",7,"request","请求"],
      [removal.id,"local:api","remove","remove",8,"argument","传参"],
      ["local:api","local:service","remove","deleteById",12,"argument","传参"],
      ["local:service",table.id,"deleteById","",13,"delete","删除"]
    ].map(([source,target,fromFunction,toFunction,line,kind,label])=>({
      objectId:"key",source,target,fromFunction,toFunction,file:"api.py",line,kind,label,flowId:removal.id,detail:"test"
    }));
    await page.route(url+"/delete",r=>r.fulfill({body:html.replace(payload,()=>JSON.stringify(deletion)),contentType:"text/html; charset=utf-8"}));
    await page.goto(url+"/delete");
    await open(box);
    assert.deepEqual(await trace(),[route.name,"remove()","remove()","deleteById()","favorites"]);
    assert.equal(await find(".tx-path").count(),1);
    assert.equal(await find(".tx-arrow").count(),4);
    assert.deepEqual(await find(".tx-value code").allTextContents(),["id","int"]);
    assert.match(await find(".tx-result").innerText(),/HTTP 204.*无响应体/s);
    await find(".tx-point").nth(2).click();
    assert.match(await find(".tx-direction").innerText(),/Controller\.remove\(\)/);
    await find(".tx-point").last().click();
    assert.equal(await find(".tx-direction b").innerText(),"删除");
    await find(".tx-result .tx-source").click();
    assert.equal(await find(".matched [data-copy-site]").getAttribute("data-copy-site"),"api.py:9");
    await open('[data-node="table:unlinked"]');
    await single("table:unlinked");
    assert.equal(await find(".tx-result").count(),0);
    assert.deepEqual(await find(".tx-columns code").allTextContents(),["id INT PRIMARY KEY","tag VARCHAR(80)"]);
    await find(".tx-sources .tx-source").first().click();
    assert.equal(await find(".matched [data-copy-site]").getAttribute("data-copy-site"),"models.py:4");
    assert.deepEqual(errors,[]);
    console.log("2D, 3D, pan, table, DTO chain, fields, response, source jump, flow evidence, empty state, API launchers, draft and L1–L4 node details passed.");
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
