/* Independent roots, one offline map. No requests to the projects being mapped. */
const assert=require("node:assert/strict");
const fs=require("node:fs"),path=require("node:path");
const {runBrowser,tempRoot,python}=require("./browser-check.cjs");
const {pathToFileURL}=require("node:url");

const root=tempRoot("multi-map-");
runBrowser({root},async browser=>{
  const file=path.join(root,"map.html");
  fs.writeFileSync(file,python([
    path.resolve(__dirname,"../../tests/test_project_map_multi.py"),"--demo"],{maxBuffer:5000000}));
  const page=await browser.newPage({viewport:{width:1440,height:900}});
  const errors=[],requests=[];
  page.on("pageerror",e=>{console.error(e);errors.push(e.message)});
  page.on("request",r=>{if(!r.url().startsWith("file:"))requests.push(r.url())});
  page.setDefaultTimeout(5000);
  const f=s=>page.locator(s);
  const lines=f(".plan-link"),canvas=f("#viewport canvas");
  const cell=id=>f(`.plan-cell[data-node="${id}"]`);
  const shot=async name=>{
    if(process.env.MAP_SCREENSHOTS)await page.screenshot({path:path.join(process.env.MAP_SCREENSHOTS,name+".png")});
  };
  await page.goto(pathToFileURL(file).href);
  await f('[data-project="p1"]').waitFor();
  assert.equal(await f("[data-project]").count(),3);
  assert.equal(await lines.count(),0);
  assert.equal(await f(".project-route").count(),0);
  await shot("initial");
  const client="p1:local:favorites.ts",api="p2:api:main.py:11:POST";
  await cell(client).hover();
  assert.equal(await lines.count(),0);
  await cell(client).click();
  assert.equal(await lines.count(),1);
  assert.equal(await lines.getAttribute("data-from"),client);
  assert.equal(await lines.getAttribute("data-to"),api);
  assert.equal(await lines.getAttribute("marker-end"),"url(#plan-out)");
  assert.match(await f(".project-route").textContent(),/词典前端.*词典服务/s);
  await shot("node");
  await cell(api).click();
  assert.equal(await lines.count(),2);
  assert.equal(await f(`.plan-link[data-from="${client}"]`).getAttribute("marker-end"),"url(#plan-in)");
  await f("#twoD").click();
  await f("#threeD").click();
  assert.equal(await canvas.getAttribute("data-selected"),api);
  assert.equal(await canvas.getAttribute("data-edges"),"2");
  assert.equal(await canvas.getAttribute("data-rails"),"1"); // one inter-building railway and one ordinary local arrow
  assert.equal(await canvas.getAttribute("data-local-arrows"),"1");
  await page.keyboard.press("Escape");
  assert.equal(await canvas.getAttribute("data-edges"),"0");
  await f('[data-project="p2"]').click();
  assert.equal(await canvas.getAttribute("data-edges"),"3");
  assert.equal(await f(".project-route").count(),3);
  await page.waitForFunction(()=>document.querySelector("canvas")?.width>200);
  await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
  await shot("model");
  assert.equal(await canvas.getAttribute("data-buildings"),"3");
  assert.equal(await canvas.getAttribute("data-rails"),"2");
  assert.equal(await canvas.getAttribute("data-local-arrows"),"0");
  const station=f('[data-building="p1"]');
  const frame=await canvas.boundingBox();
  // Use actual WebGL hit testing. Look around the left station rather than relying on a single pixel.
  async function findHit(x,y,dx,dy,re){
    for(let i=0;i<=10;i++){
      await page.mouse.move(frame.x+frame.width*(x+i*dx),frame.y+frame.height*(y+i*dy));
      if(await f("#tip").isVisible()&&re.test(await f("#tip").textContent()))return;
    }
    assert.fail("No visible hit for "+re);
  }
  await findHit(.32,.56,0,.016,/→/);
  await page.mouse.down();await page.mouse.up();
  assert.match(await f(".rail-info").innerText(),/HTTP.*\.ts:\d/s);
  assert.equal(await f(".rail-info .project-route").count(),2);
  await page.keyboard.press("Escape");
  await station.dblclick();
  assert.equal(await canvas.getAttribute("data-focus"),"p1");
  await page.keyboard.press("Escape");
  assert.equal(await canvas.getAttribute("data-focus"),"");
  await findHit(.17,.45,0,.012,/favorites\.ts/);
  await page.mouse.down();await page.mouse.up();
  assert.equal(await canvas.getAttribute("data-selected"),client);
  assert.equal(await canvas.getAttribute("data-edges"),"1");
  await f("#details [data-transfers]").first().click();
  await f("[data-ride]").first().click();
  assert.equal(await canvas.getAttribute("data-train"),"true");
  assert.equal(await canvas.getAttribute("data-edges"),"2");
  assert.equal(await canvas.getAttribute("data-rails"),"1");
  await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
  if(process.env.MAP_SCREENSHOTS)await page.waitForTimeout(850);
  await shot("train");
  await page.keyboard.press("Escape");
  assert.equal(await canvas.getAttribute("data-rails"),"0");
  assert.equal(await canvas.getAttribute("data-train"),"false");
  await f('[data-project="p2"]').click();
  await f("#twoD").click();
  assert.equal(await lines.count(),3);
  await shot("project");
  await f('[data-project="p3"]').click();
  assert.equal(await lines.count(),1);
  assert.equal(await lines.getAttribute("data-to"),"p3:local:dictionary_core");
  await f("#plan").click({position:{x:12,y:15}});
  assert.equal(await lines.count(),0);
  for(const id of [client,api]){
    await cell(id).click({button:"right"});
    await f('#node-menu [data-action="transfer"]').click();
    const first=f("#transfer-dialog .tx-point").first();
    assert.equal(await first.getAttribute("data-locate"),id);
    if(id===client)assert.match(await first.innerText(),/前端/);
    await page.keyboard.press("Escape");
  }
  await f("#query").fill("词典前端 favorites");
  await f('[data-result][data-pick="p1:local:favorites.ts"]').click();
  assert.equal(await lines.count(),0);
  await cell(client).click();
  assert.equal(await lines.count(),1);
  await f('[data-tab="code"]').click();
  assert.equal(await f("#refs [data-copy-site]").first().getAttribute("data-copy-site"),"词典前端/favorites.ts:2");
  await f('[data-home]').click();
  assert.equal(await lines.count(),0);
  await f('#plan .plan-door').filter({hasText:"词典前端"}).click();
  await cell(client).click();
  assert.equal(await lines.count(),1);
  await f("#table").click();
  assert.match(await f("#list").textContent(),/公共组件/);
  await f("#twoD").click();
  await f("#reset").click();
  assert.equal(await lines.count(),0);
  assert.deepEqual(errors,[]);
  assert.deepEqual(requests,[]);
  console.log("Multi-project map passed: project and node arrows, reset, rooms, 2D, 3D, search, evidence and offline operation.");
});
