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
    const chain=["addFavorite()","POST /api/favorites","submit()","validate()","save_favorite()"];
    const trace=()=>find(".tx-point strong").allTextContents();
    await open('[data-node="api:api.py:6:POST"]');
    assert.deepEqual(await trace(),chain);
    assert.equal(await find(".tx-fields>div").count(),3);
    assert.equal(await find(".tx-arrow").count(),4);
    assert.equal(await find(".tx-site").innerText(),"client.ts:3");
    await find('.tx-arrow[data-edge="2"]').click();
    assert.equal(await find(".tx-site").innerText(),"api.py:8");
    await find(".tx-site").click();
    assert.equal(await find(".matched [data-copy-site]").getAttribute("data-copy-site"),"api.py:8");
    await find("[data-transfers]").click();
    await find('[data-object="1"]').click();
    assert.deepEqual(await trace(),chain.slice().reverse());
    assert.equal(await find(".tx-schema span").innerText(),"favorites");
    await find(".tx-point").first().click();
    assert.equal(await find("#details h1").innerText(),"service");
    await find("#table").click();
    await open('#list [data-pick="table:favorites"]');
    assert.deepEqual(await trace(),chain.slice().reverse());
    await page.keyboard.press("Escape");
    await open('#list [data-pick="stdlib:dataclasses"]');
    assert.match(await find(".tx-empty").innerText(),/暂无可核实/);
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
    const rows=(objectId,pairs)=>pairs.map(([fromFunction,toFunction],i)=>({
      objectId,source:"local:api",target:"local:api",fromFunction,toFunction,
      file:"api.py",line:i+1,kind:"argument",label:"传参",detail:"fixture"
    }));
    const [request,save,write,read,result]=rows("storage",[
      ["submit","service"],["service","save"],["save",""],["","findById"],["findById","service"]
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
    await find(".tx-arrow").last().click();
    await find('[aria-label="下一条依据"]').click();
    assert.equal(await find(".tx-site").innerText(),"api.py:6");
    await find('[data-object="1"]').click();
    assert.deepEqual(await segments(),["ABCA"]);
    assert.equal(await find(".tx-fields code").first().innerText(),"loop");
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
      ["favorites","findById()","service()"],["service()","save()","favorites"],["submit()","service()"]
    ]);
    await find('[data-object="1"]').click();
    assert.deepEqual(await segments(),["ABD","ACD","DE"]);
    assert.equal(await find(".tx-schema span").innerText(),"Favorites");
    // A legacy flow may expose only a component matching an exact API ID or file and line.
    const legacy=JSON.parse(payload),api="api:api.py:6:POST";
    const flow=(id,line,links)=>({
      id:"flow:"+id,name:id,room:"收藏",layers:[1],kind:"flow",declarations:[],
      evidence:[{file:"api.py",line,links,title:id,role:id,next:[]}]
    });
    legacy.data.nodes.push(flow("api",1,[api]),flow("line",7,[]),
      flow("unrelated",3,["local:api"]),flow("explicit",1,[api]));
    const dto=legacy.data.transfers.find(t=>t.source===api&&t.kind==="request");
    legacy.data.transfers.push(
      {...dto,source:"local:api",fromFunction:"unrelated",toFunction:"other",line:4},
      {...dto,source:"local:api",fromFunction:"importItems",toFunction:"submit",flowId:"flow:explicit"});
    await page.route(url+"/flows",r=>r.fulfill({body:html.replace(payload,()=>JSON.stringify(legacy)),contentType:"text/html; charset=utf-8"}));
    await page.goto(url+"/flows");
    for(const id of ["api","line"]){
      await open(`[data-node="flow:${id}"]`);
      assert.deepEqual(await trace(),chain);
      assert.match(await find(".tx-related").innerText(),id==="api"?/API.*关联/:/源码位置.*关联/);
      assert.equal(await find("[data-flow],.tx-origin").count(),0);
      await page.keyboard.press("Escape");
    }
    await open('[data-node="flow:unrelated"]');
    assert.match(await find(".tx-empty").innerText(),/暂无可核实/);
    await page.keyboard.press("Escape");
    await open(`[data-node="${api}"]`);
    assert.deepEqual(await trace(),chain);
    await find('[data-flow="1"]').click();
    assert.match(await find(".tx-related").innerText(),/POST .*关联/);
    assert.deepEqual(await trace(),["importItems()","submit()"]);
    assert.deepEqual(errors,[]);
    console.log("2D, 3D, pan, table, DTO chain, fields, response, source jump, flow evidence and empty state passed.");
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
