/* Exercise a synthetic static map entirely in memory, including an offline reload. */
const {chromium}=require("playwright");
const assert=require("node:assert/strict");
const {execFileSync}=require("node:child_process");
const path=require("node:path");

(async()=>{
  const html=execFileSync(process.env.PYTHON||"python3",
    ["-B",path.resolve(__dirname,"../../tests/test_project_map_android.py")],{encoding:"utf8"});
  const browser=await chromium.launch({executablePath:process.env.CHROME||undefined,headless:true});
  try{
    const page=await browser.newPage({viewport:{width:1300,height:920}});
    const errors=[];
    const url="http://127.0.0.1/map";
    page.setDefaultTimeout(5000);
    page.on("pageerror",e=>errors.push(e.message));
    await page.route("**/*",route=>{
      if(route.request().url()===url)return route.fulfill({body:html,contentType:"text/html; charset=utf-8"});
      errors.push(route.request().url());
      return route.abort();
    });
    await page.goto(url+"#L4/local:MainActivity");
    await page.reload();
    const find=s=>page.locator(s);
    assert.equal(await find("#details h1").textContent(),"MainActivity");
    await find(".android-frame img").evaluate(img=>img.decode());
    await page.getByLabel("预览布局").selectOption("search");
    await page.getByLabel("预览语言").selectOption("en");
    await find(".android-preview button").click();
    assert.equal(await find("dialog .android-frame img").getAttribute("alt"),"search · en");
    await page.keyboard.press("Escape");
    await find(".android-preview img").waitFor();
    assert.match(await find(".android-content small").textContent(),/search.xml .*<\/script>/);
    await page.setViewportSize({width:375,height:740});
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
    console.log("Android deep links, offline previews, layout, locale, zoom, mobile and layer filtering passed.");
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
