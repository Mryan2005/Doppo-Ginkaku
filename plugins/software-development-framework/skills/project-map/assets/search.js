/* A single project-wide index. It never reads the API request editor or executes a request. */
function createProjectSearch(esc,icon,summary,android=false){
  const $=id=>document.getElementById(id);
  const form=$("project-search"),input=$("query"),type=$("search-type"),clear=$("clear-search");
  const panel=$("pop"),facets=$("search-facets"),list=$("search-list"),pager=$("search-pages");
  const labels={all:"全部",interface:"接口",api:"API",handle:"句柄",function:"函数",class:"类",
    package:"包",method:"方法",attribute:"属性",flow:"流程",table:"数据表",guide:"导读"};
  if(android)Object.assign(labels,{source:"项目资源",package:"代码与依赖"});
  const types=Object.keys(labels),size=24;
  const normalize=value=>String(value).normalize("NFKC").toLowerCase().trim().replace(/\(\)$/,"");
  const aliases=new Map(types.flatMap(t=>[[t,t],[normalize(labels[t]),t]]));
  let groups,fields,rows,results=[],counts,page=0,cursor=-1,lastQuery=null;
  type.innerHTML=types.map(k=>`<option value="${k}">${k==="all"?"全部类型":labels[k]}</option>`).join("");

  function fieldValues(value,path,parts){
    if(Array.isArray(value))for(const item of value)fieldValues(item,path,parts);
    else if(value!=null&&path.length)fieldValues(value[path[0]],path.slice(1),parts);
    else if(typeof value==="string"||typeof value==="number")parts.push(value);
  }
  function index(data,nodes,links){
    groups=data.searchSpec.groups;fields=data.searchSpec.fields;
    rows=[];lastQuery=null;results=[];
    const location=s=>s?.file?s.file+(s.line?":"+s.line:""):"";
    function add(kind,record,title,subtitle,action,extra=[],names=[],steps=null){
      const key=normalize(record.id);
      const parts=[record.id,labels[kind],groups.interface.includes(kind)?"接口":"",record.purpose,record.summary,record.room,record.ai?.what,record.ai?.role,
        record.file,subtitle,...extra];
      for(const path of fields[kind]||[])fieldValues(record,path.split("."),parts);
      const primary=[title,...names].filter(Boolean).map(normalize);
      const text=normalize([...primary,...parts].filter(Boolean).join("\n"));
      rows.push({kind,key,primary,text,title,subtitle,action,steps});
    }
    for(const n of nodes){
      const kind=groups.package.includes(n.kind)?"package":n.kind;
      const source=location(n.evidence?.[0])||location(n.declarations[0])||n.files?.[0];
      const h=n.handle,a=n.api;
      const details=[...(n.files||[]),data.kinds[n.kind]];
      if(kind==="package")for(const e of links.get(n.id).used)if(e.file)details.push(e.file);
      const steps=[];
      for(const s of n.evidence||[]){
        const evidence=[location(s),s.title,s.role].filter(Boolean).join(" ");
        details.push(evidence);
        if(n.kind==="flow")steps.push({text:normalize(evidence),label:s.title+" · "+location(s)});
      }
      let note=summary(n);
      if(h)note=(h.mode==="window"?"窗口 · "+h.type+" · "+h.value:"库导出 · "+h.type)+" · "+h.handler+"()";
      if(kind==="package"&&n.kind!=="local")note=data.kinds[n.kind]+" · "+note;
      if(source&&n.kind!=="local")note+=" · "+source;
      if(n.projectName)note=n.projectName+" · "+note;
      add(kind,n,n.name,note,{pick:n.id},details,[a?.handler,a?.path,h?.handler,h?.message],steps);
      for(const fn of n.functions||[]){
        add("function",fn,fn.name+"()",location(fn),{impact:fn.id},[],[fn.name]);
      }
      for(const fn of n.innerFunctions||[]){
        add("function",fn,fn.name+"()","定位源码 · "+location(fn),{pick:n.id,showSource:location(fn)});
      }
      for(const c of n.classes||[]){
        const base=c.bases.length?"继承自 "+c.bases.join("、")+" · ":"";
        add("class",c,c.name,base+location(c),{pick:n.id,classId:c.id});
        for(const m of [...c.methods,...c.attributes]){
          const label=c.name+"."+m.name+(m.signature?"()":"");
          add(m.signature?"method":"attribute",m,label,c.file+":"+m.line,
            {pick:n.id,classId:c.id,memberId:m.id},[],[m.name]);
        }
      }
    }
    for(const [i,p] of (data.guide?.paths||[]).entries()){
      add("guide",{id:"guide:"+i},p.question,p.stops.length+" 个阅读点 · "+p.answer,{read:i});
    }
  }

  function rank(row,q,words){
    if(!q)return 3;
    if(row.key===q)return 0;
    if(labels[row.kind]===q||q==="接口"&&groups.interface.includes(row.kind))return 1;
    if(row.primary.includes(q))return 1;
    const name=row.action.memberId?row.primary[1]:row.primary[0];
    if(name.startsWith(q))return 2;
    if(name.includes(q))return 3;
    if(row.primary.some(s=>s.includes(q)))return 4;
    return words.every(word=>row.text.includes(word))?5:-1;
  }
  function match(q){
    if(lastQuery===q)return;
    lastQuery=q;
    counts=Object.fromEntries(types.map(k=>[k,0]));
    const words=q.split(/\s+/),buckets=Array.from({length:6},()=>[]);
    for(const row of rows){
      const score=rank(row,q,words);
      if(score<0)continue;
      counts.all++;counts[row.kind]++;
      if(groups.interface.includes(row.kind))counts.interface++;
      buckets[score].push({row,score});
    }
    results=buckets.flat();
  }
  function hit({row,score},q,i){
    const {kind,title,action,steps}=row;
    let note=row.subtitle;
    const attrs=[];
    for(const [key,value] of Object.entries(action)){
      const attr=key.replace(/[A-Z]/g,c=>"-"+c.toLowerCase());
      attrs.push(`data-${attr}="${esc(value)}"`);
    }
    if(q&&steps?.length&&score>3){
      const j=steps.findIndex(s=>s.text.includes(q));
      if(j!==-1){attrs.push(`data-flow-step="${j+1}"`);note=steps[j].label}
    }
    const css=kind==="function"?"function-hit":(kind==="class"||action.memberId)&&score<4?"class-hit":"";
    return `<button type="button" role="option" id="search-hit-${i}" aria-selected="false" data-result="${kind}"
        class="search-hit ${css}" ${attrs.join(" ")}>
        <span class="result-type">${labels[kind]}</span>
        <span class="result-text"><b>${esc(title)}</b><small title="${esc(note)}">${esc(note)}</small></span>
        ${icon("right")}</button>`;
  }
  function activate(i,scroll=false){
    if(list.children[cursor])list.children[cursor].setAttribute("aria-selected","false");
    const option=list.querySelectorAll("[data-result]")[i];
    cursor=option?i:-1;
    if(!option){input.removeAttribute("aria-activedescendant");return}
    option.setAttribute("aria-selected","true");
    input.setAttribute("aria-activedescendant",option.id);
    if(scroll)option.scrollIntoView({block:"nearest"});
  }
  function show(nextPage=0,last=false){
    $("filter-pop").hidden=true;
    const scope=type.value,q=normalize(input.value);
    match(q);
    const items=scope==="all"?results:results.filter(({row})=>row.kind===scope||groups[scope]?.includes(row.kind));
    const pages=Math.ceil(items.length/size);
    page=Math.max(0,Math.min(nextPage,pages-1));
    facets.innerHTML=types.filter(k=>k==="all"||k===scope||counts[k]>0).map(k=>
      `<button type="button" data-scope="${k}" aria-pressed="${k===scope}">${labels[k]} <small>${counts[k]}</small></button>`).join("");
    $("search-count").textContent=(scope==="interface"?"API 与外部句柄":scope==="all"?"全项目":labels[scope])+" · "+items.length+" 项";
    pager.innerHTML=pageControls(icon,page,pages,"search-page");
    list.innerHTML=items.slice(page*size,page*size+size).map((item,i)=>hit(item,q,i)).join("")||
      `<p>${q?"没有匹配的结果，试试其他名称或路径。":"当前项目没有识别到这类对象。"}</p>`;
    list.scrollTop=0;panel.hidden=false;
    input.setAttribute("aria-expanded","true");clear.hidden=!input.value;
    activate(last?list.children.length-1:0);
  }
  function close(){
    panel.hidden=true;input.setAttribute("aria-expanded","false");
    input.removeAttribute("aria-activedescendant");
  }
  function reset(){
    close();type.value="all";input.value="";clear.hidden=true;
    if(document.activeElement===input)input.blur();
  }
  function dismiss(){
    if(panel.hidden&&document.activeElement!==input)return false;
    reset();return true;
  }
  function focus(){
    input.focus({preventScroll:true});
    if(panel.hidden)show();
  }
  function update(){
    // A typed prefix uses the same visible selector. Full object IDs stay searchable.
    const prefix=input.value.match(/^([\w\u4e00-\u9fff]+)[:：]\s*/);
    const scope=prefix&&aliases.get(normalize(prefix[1]));
    if(scope){
      type.value=scope;
      const full=normalize(input.value);
      if(!rows.some(row=>row.key===full))input.value=input.value.slice(prefix[0].length);
    }
    show();
  }
  type.onchange=()=>{show();focus()};
  input.onfocus=input.onclick=()=>{if(panel.hidden)show()};
  input.oninput=evt=>{if(!evt.isComposing)update()};
  input.oncompositionend=update;
  clear.onclick=()=>{input.value="";show();focus()};
  form.onsubmit=evt=>{evt.preventDefault();show();focus()};
  panel.onclick=evt=>{
    const button=evt.target.closest("button");
    if(!button)return;
    const d=button.dataset;
    if("result" in d)reset();
    if("scope" in d){type.value=d.scope;show();focus()}
    if("searchPage" in d){show(Number(d.searchPage));focus()}
  };
  input.onkeydown=evt=>{
    if(evt.isComposing||evt.keyCode===229)return;
    if(!["ArrowDown","ArrowUp","Enter"].includes(evt.key))return;
    evt.preventDefault();
    if(panel.hidden){show();return}
    if(evt.key==="Enter"){list.querySelector('[aria-selected="true"]')?.click();return}
    const offset=evt.key==="ArrowDown"?1:-1,next=cursor+offset;
    if(next<0&&page>0)show(page-1,true);
    else if(next===list.children.length&&page+1<Math.ceil(counts[type.value]/size))show(page+1);
    else if(next>=0&&next<list.children.length)activate(next,true);
  };
  return {index,close,reset,dismiss,focus};
}
