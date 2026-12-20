/* Keep source symbols inside their existing package. Imports and prose never imply calls. */
function createImpactView(nodes,esc,icon){
  const symbols=new Map(),handlers=new Map(),outgoing=new Map(),pages=new Map();
  const labels={call:"调用",read:"读取",write:"写入",mutate:"修改内容",reference:"函数引用"};
  const kindName={function:"函数",method:"方法",attribute:"属性"};
  function add(owner,record,file,name,kind){
    const symbol={owner,record,file,name,kind,id:record.id,line:record.line};
    symbols.set(record.id,symbol);
    for(const key of record.apiIds||[])handlers.set(key,record.id);
    for(const site of record.uses){
      const caller=site.callerId||site.functionId;
      if(!caller||site.kind==="reference")continue;
      if(!outgoing.has(caller))outgoing.set(caller,[]);
      outgoing.get(caller).push({symbol,site});
    }
  }
  for(const owner of nodes.values()){
    for(const fn of owner.functions||[])add(owner,fn,fn.file,fn.name,"function");
    for(const c of owner.classes||[]){
      for(const m of c.methods)add(owner,m,c.file,c.name+"."+m.name,"method");
      for(const a of c.attributes)add(owner,a,c.file,c.name+"."+a.name,"attribute");
    }
  }
  // Keep one shortest witness for each reachable entry. A recursive call cannot revisit a symbol.
  let last;
  function trace(id){
    if(last?.id===id)return last;
    const start=symbols.get(id),queue=[start],parents=new Map([[id,null]]);
    const entries=[],ids=new Set();
    for(let i=0;i<queue.length;i++){
      const symbol=queue[i];
      ids.add(symbol.owner.id);
      for(const key of symbol.record.apiIds||[]){
        entries.push({symbol,api:nodes.get(key)});
        ids.add(key);
      }
      if(symbol.record.testCandidate)entries.push({symbol});
      for(const site of symbol.record.uses){
        const caller=symbols.get(site.callerId||site.functionId);
        if(site.kind==="reference"||!caller||caller.kind==="attribute"||parents.has(caller.id))continue;
        parents.set(caller.id,{symbol,site});queue.push(caller);
      }
    }
    return last={id,start,parents,entries,ids};
  }

  function section(key,rows,render,size=8){
    if(!rows.length)return "";
    function show(page){
      const controls=pageControls(icon,page,Math.ceil(rows.length/size),"impact-page");
      return (controls?`<div class="row page-nav">${controls}</div>`:"")+
        rows.slice(page*size,page*size+size).map(render).join("");
    }
    pages.set(key,show);
    return `<div data-impact-group="${key}">${show(0)}</div>`;
  }
  function changePage(button){
    const host=button.closest("[data-impact-group]");
    host.innerHTML=pages.get(host.dataset.impactGroup)(Number(button.dataset.impactPage));
    host.querySelector(".page-nav").scrollIntoView({block:"nearest"});
  }
  function jump(symbol,site){
    const position=site.file+":"+site.line;
    return `<button class="trace-line" data-impact-site="${esc(symbol.id)}" data-position="${esc(position)}"
      title="定位 ${esc(position)}">${icon("file")}${esc(site.file.split("/").pop())} · L${site.line}</button>`;
  }
  function link(symbol,label){
    return `<button class="trace-symbol" data-impact="${esc(symbol.id)}" title="查看 ${esc(symbol.file)}">${esc(label||symbol.name)}${icon("right")}</button>`;
  }
  function route({symbol,api},parents,open){
    const target=api?`<button class="trace-open" data-pick="${esc(api.id)}">查看 API 详情 ${icon("right")}</button>`:"";
    const title=api?api.api.path:symbol.name;
    const steps=[];
    let current=symbol;
    while(current){
      const next=parents.get(current.id);
      const site=next?jump(next.symbol,next.site):jump(current,current);
      steps.push(`<li><div>${next?link(current):`<b>${esc(current.name)}</b>`}
        <small>${next?labels[next.site.kind]:"定义"}</small></div>${site}</li>`);
      if(steps.length===12&&next){
        steps.push(`<li>继续查看 ${link(next.symbol)}</li>`);break;
      }
      current=next?.symbol;
    }
    return `<details class="trace-path" ${open?"open":""}>
      <summary><span>${esc(api?api.api.method:"测试")}</span>${esc(title)}</summary>
      <ol>${steps.join("")}</ol>${target}</details>`;
  }
  function detail(id){
    pages.clear();
    const {start:s,entries,parents}=trace(id),r=s.record;
    const apis=entries.filter(e=>e.api),tests=entries.filter(e=>!e.api);
    const direct=r.uses.filter(u=>u.kind!=="reference"),refs=r.uses.filter(u=>u.kind==="reference");
    const next=outgoing.get(id)||[];
    function caller(site){
      const source=symbols.get(site.functionId||site.callerId);
      return `<div class="trace-use"><div>${source?link(source,site.who):esc(site.who)}<small>${labels[site.kind]}</small></div>${jump(s,site)}</div>`;
    }
    function group(key,title,rows,render){
      return rows.length?`<section class="block"><h2>${title} <small>${rows.length}</small></h2>
        ${section(key,rows,render)}</section>`:"";
    }
    return `<section id="impact">
      <div class="trace-kind row"><button data-pick="${esc(s.owner.id)}">${icon("cube")}${esc(s.owner.name)}</button>${kindName[s.kind]}</div>
      <h1>${esc(s.name)}${r.signature?"()":""}</h1>
      <div class="trace-definition">${r.signature&&(r.isAsync||r.signature!==s.name+"()")?`<code>${r.isAsync?"async ":""}${esc(r.signature)}</code>`:""}${jump(s,s)}</div>
      ${r.purpose?`<p>${esc(r.purpose)}</p>`:""}
      <h2 class="row">${icon("flow")}修改前检查</h2>
      <div class="trace-counts">${[[direct.length,s.kind==="attribute"?"读写位置":"直接调用点"],[apis.length,"关联 API"],[tests.length,"候选测试"]].map(
        ([count,label])=>`<div><strong>${count}</strong>${label}</div>`).join("")}</div>
      <p class="meta">${entries.length?"每个入口展示一条最短静态路径。":"暂未追到 API 或候选测试。"}动态调用可能遗漏，函数引用单独列出。${tests.length?"测试按名称识别，尚未验证覆盖。":""}</p>
      ${section("entries",entries,(entry,i)=>route(entry,parents,i===0),6)}
      ${group("direct",s.kind==="attribute"?"谁在读写":"谁直接调用",direct,caller)}
      ${group("references","函数引用及回调候选",refs,caller)}
      ${group("outgoing","它调用或读写了什么",next,({symbol,site})=>
        `<div class="trace-use"><div>${link(symbol)}<small>${labels[site.kind]}</small></div>${jump(symbol,site)}</div>`)}
      <p class="meta">下方「相关代码」列出此符号的定义和使用位置。</p>
    </section>`;
  }
  function list(owner){
    const fns=owner.functions;
    if(!fns?.length)return "";
    return `<section class="block trace-functions"><h2>模块函数 <small>${fns.length}</small></h2>
      ${section("functions",fns,fn=>`<button class="linkrow" data-impact="${esc(fn.id)}"><i>ƒ</i><span><b>${esc(fn.name)}()</b>
        <small>${esc(fn.file)} · L${fn.line}</small></span>${icon("right")}</button>`)}</section>`;
  }
  function* search(q){
    const term=q.replace(/\(\)$/,"");
    const others=[];
    for(const [id,s] of symbols){
      if(s.kind!=="function")continue;
      const name=s.name.toLowerCase(),exact=name===term||id.toLowerCase()===term;
      if(!exact&&!name.includes(term)&&!s.record.purpose?.toLowerCase().includes(term))continue;
      const row=()=>`<button class="linkrow function-hit" data-impact="${esc(id)}"><i>ƒ</i>
        <span><b>${esc(s.name)}()</b><small>${esc(s.file)} · L${s.line}</small></span>${icon("right")}</button>`;
      if(exact)yield row;else others.push(row);
    }
    yield* others;
  }
  return {symbols,handlers,trace,detail,list,search,changePage};
}
