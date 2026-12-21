/* Derive navigable locations from the same evidence as the model, without embedding source. */
function createLocations(esc,icon){
  function collect(n,links,byId,symbol,transfers=[]){
    const files=new Map();
    function add(site,role){
      if(!site.file)return;
      const line=Number.isInteger(site.line)&&site.line>0?site.line:0;
      if(!files.has(site.file))files.set(site.file,new Map());
      const lines=files.get(site.file);
      if(!lines.has(line))lines.set(line,new Set());
      lines.get(line).add(role);
    }
    const actions={call:"调用",reference:"引用",read:"读取",write:"写入",mutate:"修改内容"};
    function result(){
      const count=[...files.values()].reduce((total,lines)=>total+lines.size,0);
      return {files,count,declaredOnly:n.declaredOnly};
    }
    function uses(record,label){
      for(const site of record.uses)add(site,actions[site.kind]+" · "+label+" ← "+site.who);
    }
    if(symbol){
      add(symbol,"定义 · "+symbol.name);
      if(symbol.record.setterLine)add({file:symbol.file,line:symbol.record.setterLine},"写入器 · "+symbol.name);
      uses(symbol.record,symbol.name);
      return result();
    }
    for(const fn of n.innerFunctions||[])add(fn,"函数定义 · "+fn.name+"()");
    for(const fn of n.functions||[]){
      add(fn,"函数 · "+fn.name+"()");
      uses(fn,fn.name);
    }
    for(const c of n.classes||[]){
      add(c,"类定义 · "+c.name);
      for(const a of c.attributes){
        add({file:c.file,line:a.line},"属性 · "+c.name+"."+a.name);
        if(a.setterLine)add({file:c.file,line:a.setterLine},"属性写入 · "+c.name+"."+a.name);
      }
      for(const m of c.methods)add({file:c.file,line:m.line},"方法 · "+c.name+"."+m.name+"()");
      for(const m of [...c.attributes,...c.methods]){
        uses(m,c.name+"."+m.name);
      }
    }
    for(const site of n.guideSites||[])add(site,site.role);
    for(const site of n.evidence||[]){
      const fn=n.api?.handler||n.handle?.handler;
      const suffix=fn&&site===n.evidence[0]?" · "+fn+"()":"";
      add(site,site.role+suffix);
    }
    for(const e of [...links.used,...links.deps]){
      const from=byId.get(e.source),to=byId.get(e.target);
      switch(e.kind){
        case "http": case "package-link": case "cross":
          add(e,e.label+" · "+from.name+" → "+to.name);break;
        case "import": add(e,"导入 · "+(e.module||to.name));break;
        case "route": add(e,"路由注册 · "+from.name);break;
        case "receiver": if(n!==from)add(e,"接收消息 · "+from.name);break;
        case "access": if(n!==to)add(e,e.label+" · "+to.name);break;
        case "relation":{
          const column=e.label==="外键"?"":"."+e.label;
          add(e,"外键 · "+from.name+column+" → "+to.name);
          break;
        }
        case "business":{
          const flow=from.kind==="flow"?from:to;
          if(n!==flow)add(e,"业务步骤 · "+flow.name+" · "+e.label);
          break;
        }
        case "dependency": break; // Version records belong in the evidence tab.
      }
    }
    for(const site of transfers)add(site,"数据传输 · "+site.label);
    for(const file of n.files||[])if(!files.has(file))add({file},"项目文件");
    return result();
  }

  function page(code,index,size,position){
    if(code.count<=size)return {...code,index:0};
    const rows=[];
    for(const [file,lines] of code.files){
      for(const [line,roles] of [...lines].sort(([a],[b])=>a-b)){
        if(position&&position===file+(line?":"+line:""))index=Math.floor(rows.length/size);
        rows.push({file,line,roles});
      }
    }
    const files=new Map();
    for(const {file,line,roles} of rows.slice(index*size,(index+1)*size)){
      if(!files.has(file))files.set(file,new Map());
      files.get(file).set(line,roles);
    }
    return {...code,files,index};
  }

  function render({files,count,declaredOnly},base){
    if(!count)return declaredOnly?
      "<p>未找到可定位的项目代码。仅发现依赖声明，可在「依据」中查看。</p>":
      "<p>未找到可定位的项目代码。可在「被引用」中查看引入此包的依赖方。</p>";
    return [...files].map(([file,lines])=>{
      const split=file.lastIndexOf("/")+1;
      const url=base?base+"/"+file.split("/").map(encodeURIComponent).join("/"):"";
      const sites=[...lines].sort(([a],[b])=>a-b).map(([line,roles])=>{
        const [primary,...other]=roles;
        const position=esc(file+(line?":"+line:""));
        const href=esc(url+(line?"#L"+line:""));
        const open="在 GitHub 查看 "+position;
        return `<div class="code-site">
          <b>${line?"L"+line:"文件"}</b><span>${esc(primary)}${other.map(s=>`<small>${esc(s)}</small>`).join("")}</span>
          ${base?`<a href="${href}" title="${open}" aria-label="${open}" target="_blank" rel="noopener noreferrer">${icon("external")}</a>`:""}
          <button data-copy-site="${position}" title="复制位置 ${position}" aria-label="复制位置 ${position}">${icon("copy")}</button>
        </div>`;
      }).join("");
      return `<section class="code-file">
        <div class="row">${icon("file")}<strong>${esc(file.slice(split))}</strong></div>
        ${split?`<div class="path">${esc(file.slice(0,split)).replaceAll("/","/<wbr>")}</div>`:""}${sites}
      </section>`;
    }).join("");
  }

  async function copy(button){
    const position=button.dataset.copySite;
    try{
      await navigator.clipboard.writeText(position);
      button.innerHTML=icon("check");button.classList.add("copied");
      button.title="已复制 "+position;
      setTimeout(()=>{
        button.innerHTML=icon("copy");button.classList.remove("copied");
        button.title=button.getAttribute("aria-label");
      },1600);
    }catch{
      const site=button.parentElement;
      let field=site.querySelector("input");
      if(!field){
        field=document.createElement("input");field.readOnly=true;field.value=position;
        field.setAttribute("aria-label","请手动复制代码位置");site.append(field);
      }
      field.focus();field.select();
    }
  }
  return {collect,render,copy,page};
}
