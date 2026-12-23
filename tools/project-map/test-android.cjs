/* Exercise a synthetic static map entirely in memory, including an offline reload. */
const assert=require("node:assert/strict");
const {runMemoryMap}=require("./browser-check.cjs");

runMemoryMap("android",{width:1300,height:920},async({page,url,errors,find})=>{
  await page.goto(url+"#L4/local:MainActivity");
  await page.reload();
  assert.equal(await find("#details h1").textContent(),"MainActivity");
  await find(".android-frame img").evaluate(img=>img.decode());
  await page.getByLabel("预览布局").selectOption("search");
  await page.getByLabel("预览语言").selectOption("en");
  await find(".android-preview button").click();
  assert.equal(await find("dialog .android-frame img").getAttribute("alt"),"search · en");
  await page.keyboard.press("Escape");
  await find(".android-preview img").waitFor();
  assert.match(await find(".android-content small").textContent(),/search.xml .*<\/script>/);
  await page.getByLabel("预览布局").selectOption("alerts");
  const inbox=find(".android-inbox"),state=page.getByLabel("通知状态");
  assert.equal(await inbox.locator("article").count(),2);
  assert.equal(await inbox.locator("i").count(),1);
  assert.equal(await inbox.locator("i").getAttribute("aria-label"),"Unread");
  assert.equal(await inbox.locator("b").first().textContent(),"Build <img src=x>");
  assert.match(await inbox.innerText(),/Unread: 1/);
  await state.selectOption("read");
  assert.equal(await inbox.locator("i").count(),0);
  assert.match(await inbox.innerText(),/Unread: 0/);
  await find(".android-preview button").click();
  await page.getByLabel("预览语言").selectOption("zh");
  assert.match(await inbox.innerText(),/0 条未读/);
  await state.selectOption("empty");
  assert.equal(await inbox.innerText(),"收件箱为空");
  await page.keyboard.press("Escape");
  await find(".android-preview .android-inbox").waitFor();
  assert.equal(await state.inputValue(),"empty");
  await page.getByLabel("预览布局").selectOption("search");
  assert.equal(await state.isVisible(),false);
  await page.getByLabel("预览语言").selectOption("en");
  const open=async selector=>{
    await find(selector).click({button:"right"});
    await find('#node-menu [data-action="transfer"]').click();
  };
  const steps=()=>find(".tx-point strong").allTextContents();
  const ids=["local:MainActivity","flow:0","local:Store","table:items"];
  await find('.plan-label[data-layer="0"]').click();
  // Hit the actual boxes in the fixed-size 3D scene, in the same order as the 2D buttons.
  const centers=[[560,370],[563,488],[508,714],[449,595]];
  for(const view of ["twoD","table","threeD"]){
    await find("#"+view).click();
    for(const [i,id] of ids.entries()){
      if(view==="threeD"){
        await page.mouse.click(...centers[i],{button:"right"});
        await find('#node-menu [data-action="transfer"]').click();
      }else await open(view==="twoD"?`#plan [data-node="${id}"]`:`#list [data-pick="${id}"]`);
      assert.deepEqual(await steps(),["MainActivity.add()","添加收藏","Store.save()","items"]);
      assert.deepEqual(await find(".tx-floor").allTextContents(),["L4","L3","L1","L2"]);
      assert.equal(await find(".tx-origin").getAttribute("data-locate"),id);
      assert.equal(await find('[data-flow][aria-pressed=true]').innerText(),"添加收藏");
      await page.keyboard.press("Escape");
    }
  }
  await find("#twoD").click();
  await open('[data-node="local:Store"]');
  assert.equal(await find("[data-object]").count(),1);
  await find('[data-flow="1"]').click();
  assert.deepEqual(await steps(),["MainActivity.importItems()","Store.save()","items"]);
  await find(".tx-arrow").last().click();
  assert.equal(await find(".tx-site").innerText(),"Store.kt:7");
  assert.equal(await find('[aria-label="下一条依据"]').count(),0);
  await find(".tx-site").click();
  assert.equal(await find(".matched [data-copy-site]").getAttribute("data-copy-site"),"Store.kt:7");
  await open('[data-node="flow:1"]');
  assert.match(await find(".tx-related").innerText(),/导入收藏.*关联/);
  assert.deepEqual(await steps(),["MainActivity.importItems()","Store.save()","items"]);
  await page.keyboard.press("Escape");
  await open('[data-node="source:values"]');
  assert.match(await find(".tx-intro small").last().innerText(),/<b>没有对象传递<\/b>/);
  assert.equal(await find(".tx-intro small b,.tx-arrow,.tx-empty").count(),0);
  assert.equal(await find(".tx-single .tx-origin").getAttribute("data-locate"),"source:values");
  await page.keyboard.press("Escape");
  await find('[data-node="local:MainActivity"]').click();
  await page.getByLabel("预览语言").selectOption("en");
  await page.setViewportSize({width:375,height:740});
  await find("[data-transfers]").click();
  assert.ok(await find("#transfer-dialog").evaluate(e=>e.scrollWidth<=e.clientWidth));
  await page.keyboard.press("Escape");
  await find("#table").click();
  assert.equal(await page.getByLabel("预览语言").inputValue(),"en");
  assert.equal(await page.getByLabel("预览布局").inputValue(),"search");
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await page.goto(url+"#L2");
  await find('#list [data-pick="source:values"]').waitFor();
  assert.equal(await find("#list [data-pick]").count(),2);
  await page.goto(url+"#L4/unknown");
  await find('#list [data-pick="local:Store"]').waitFor();
  assert.equal(await find(".android-preview").count(),0);
  assert.deepEqual(errors,[]);
  console.log("Android previews, layout, locale, zoom, mobile, four floors, flow isolation and source jumps passed.");
});
