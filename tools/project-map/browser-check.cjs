const {chromium}=require("playwright");
const {execFileSync}=require("node:child_process");
const fs=require("node:fs"),os=require("node:os"),path=require("node:path");

const cli=path.resolve(__dirname,"../../plugins/software-development-framework/skills/project-map/scripts/project_map.py");
const tempRoot=prefix=>fs.mkdtempSync(path.join(os.tmpdir(),prefix));
const python=(args,options)=>execFileSync(process.env.PYTHON||"python3",["-B",...args],options);

function runBrowser({root,server},exercise){
  const args=["--enable-unsafe-swiftshader"];
  if(root)args.push("--disable-dev-shm-usage");
  async function run(){
    try{
      const browser=await chromium.launch({executablePath:process.env.CHROME||undefined,headless:true,args});
      try{
        await exercise(browser);
      }finally{
        await browser.close();
      }
    }finally{
      if(server)server.close();
      if(root)fs.rmSync(root,{recursive:true,force:true});
    }
  }
  run().catch(e=>{console.error(e);process.exitCode=1});
}

function runMemoryMap(name,viewport,exercise){
  runBrowser({},async browser=>{
    const html=python([path.resolve(__dirname,`../../tests/test_project_map_${name}.py`)],{encoding:"utf8"});
    const page=await browser.newPage({viewport});
    const errors=[],url="http://127.0.0.1/map";
    page.setDefaultTimeout(5000);
    page.on("pageerror",e=>errors.push(e.message));
    await page.route("**/*",route=>{
      if(route.request().url()===url)return route.fulfill({body:html,contentType:"text/html; charset=utf-8"});
      errors.push(route.request().url());
      return route.abort();
    });
    await exercise({page,url,html,errors,find:s=>page.locator(s)});
  });
}

module.exports={runBrowser,runMemoryMap,tempRoot,python,cli};
