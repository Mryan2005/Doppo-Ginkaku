/* Keep transfers separate from dependencies. A method may handle the same type in multiple flows. */
function transferIndex(data,nodes){
  const adjacency=new Map(),entries=new Map(),objects=new Map();
  const owners=new Map(),tables=new Map(),flows=new Map(),byApi=new Map(),byLine=new Map();
  const position=s=>JSON.stringify([s.file,s.line]);
  function add(map,key,value){
    if(!map.has(key))map.set(key,[]);
    map.get(key).push(value);
  }
  // Register direct endpoints first. Related boxes can expose existing paths, never add edges.
  function register(id,stream,reason="",edge){
    if(!entries.has(id))entries.set(id,new Map());
    const options=entries.get(id);
    if(!options.has(stream))options.set(stream,{stream,reason,matches:new Set()});
    const choice=options.get(stream);
    if(edge&&(!reason||choice.reason))choice.matches.add(edge);
  }
  for(const n of nodes.values()){
    if(n.kind==="local")for(const file of n.files||[])owners.set(file,n.id);
    if(n.kind==="table")tables.set(JSON.stringify([n.projectId,n.name.toLowerCase()]),n.id);
  }
  for(const obj of data.transferObjects||[])objects.set(obj.id,{...obj,streams:new Map()});
  for(const site of data.transfers||[]){
    const obj=objects.get(site.objectId),flow=nodes.get(site.flowId);
    if(!obj||!nodes.has(site.source)||!nodes.has(site.target))continue;
    if(site.flowId!==undefined&&flow?.kind!=="flow")continue;
    if(!obj.streams.has(site.flowId)){
      const stream={obj,flow,points:new Map()};
      obj.streams.set(site.flowId,stream);
      if(flow)add(flows,flow.id,stream);
    }
    const stream=obj.streams.get(site.flowId);
    function point(id,fn){
      const key=JSON.stringify([id,fn||""]);
      if(!stream.points.has(key))stream.points.set(key,{node:nodes.get(id),fn,links:[new Map(),new Map()]});
      return stream.points.get(key);
    }
    const from=point(site.source,site.fromFunction),to=point(site.target,site.toFunction);
    if(!from.links[1].has(to)){
      const edge={from,to,items:[]};
      from.links[1].set(to,edge);to.links[0].set(from,edge);
    }
    const edge=from.links[1].get(to);
    edge.items.push(site);
    for(const id of new Set([site.source,site.target])){
      add(adjacency,id,site);
      register(id,stream,"",edge);
      if(!flow&&nodes.get(id).kind==="api")add(byApi,id,{stream,edge});
    }
    if(!flow)add(byLine,position(site),{stream,edge});
  }
  for(const n of nodes.values()){
    if(n.kind!=="flow")continue;
    const apis=new Set();
    for(const step of n.evidence||[]){
      for(const id of step.links||[])if(nodes.get(id)?.kind==="api")apis.add(id);
      for(const {stream,edge} of byLine.get(position(step))||[])register(n.id,stream,"步骤源码位置",edge);
    }
    for(const id of apis){
      for(const {stream,edge} of byApi.get(id)||[])register(n.id,stream,"步骤中的 API",edge);
    }
    for(const stream of flows.get(n.id)||[]){
      register(n.id,stream,"业务标注");
      for(const id of apis)register(id,stream,"业务流程");
    }
  }
  for(const obj of objects.values()){
    if(obj.valueKind)continue; // Declaring a parameter does not associate every method in its file.
    const owner=owners.get(obj.file),table=tables.get(JSON.stringify([obj.projectId,obj.table?.toLowerCase()]));
    for(const stream of obj.streams.values()){
      if(owner)register(owner,stream,"对象定义");
      if(table)register(table,stream,"映射表");
    }
  }
  function choices(id){
    const groups=new Map();
    const options=[...(entries.get(id)?.values()||[])];
    options.sort((a,b)=>Number(!!a.reason)-Number(!!b.reason));
    for(const choice of options)add(groups,choice.stream.obj,choice);
    return [...groups].map(([obj,choices])=>({obj,choices}));
  }
  return {choices,sites:id=>adjacency.get(id)||[]};
}

function createTransfers({canPlay,play,esc,icon,tones,boxAt,closePop,locate,locationsFor}){
  const details=createTransferDetails(esc,icon);
  const menu=document.getElementById("node-menu"),dialog=document.getElementById("transfer-dialog");
  const stage=document.getElementById("stage"),tip=document.getElementById("tip");
  const pageSize=3;
  let nodes,kinds,lookup,origin,anchor,gesture,lanes,page,active,siteIndex,schema,graph,group,choice;
  const title=p=>p.fn?p.fn+"()":p.node.name;
  const floor=n=>"L"+(4-n.layers[0]);
  const isApi=n=>n.kind==="api"&&n.layers[0]===0;
  const isClient=n=>(n.roomName||n.room)==="前端调用";

  function index(data,byId){
    close();
    nodes=byId;kinds=data.kinds;
    lookup=transferIndex(data,nodes);
  }
  const sites=id=>lookup.sites(id);
  function dismiss(restore=false){
    if(menu.hidden)return;
    menu.hidden=true;
    if(restore)anchor?.focus({preventScroll:true});
  }
  function close(){
    dismiss();
    gesture=null;
    if(dialog.open)dialog.close();
  }
  function popup(id,x,y,target){
    if(!nodes.has(id))return;
    closePop();tip.hidden=true;
    origin=id;anchor=target;
    menu.innerHTML=`<strong>${floor(nodes.get(id))} · ${esc(nodes.get(id).name)}</strong>
      <button role="menuitem" data-action="transfer">${icon("transfer")}数据传输</button>
      <button role="menuitem" data-action="detail">${icon("info")}查看详情</button>`;
    menu.hidden=false;
    menu.style.left=Math.max(6,Math.min(x,innerWidth-menu.offsetWidth-6))+"px";
    menu.style.top=Math.max(6,Math.min(y,innerHeight-menu.offsetHeight-6))+"px";
    menu.querySelector("button").focus({preventScroll:true});
  }

  // OrbitControls uses the right button for panning. Some browsers send contextmenu
  // before pointerup, so defer the canvas menu until a stationary release.
  document.addEventListener("pointerdown",e=>{
    if(!menu.contains(e.target))dismiss();
    gesture=null;
    if(e.button===2&&e.target.matches("#viewport canvas")){
      const id=boxAt(e);
      if(id)gesture={id,x:e.clientX,y:e.clientY,pointer:e.pointerId};
    }
  },true);
  const moved=e=>Math.hypot(e.clientX-gesture.x,e.clientY-gesture.y)>5;
  document.addEventListener("pointermove",e=>{
    if(gesture&&e.pointerId===gesture.pointer&&moved(e))gesture=null;
  },true);
  document.addEventListener("pointercancel",()=>{gesture=null});
  document.addEventListener("pointerup",e=>{
    if(!gesture||e.pointerId!==gesture.pointer)return;
    if(e.button===2&&!moved(e))popup(gesture.id,e.clientX,e.clientY,e.target);
    gesture=null;
  },true);
  stage.addEventListener("contextmenu",e=>{
    if(e.target.matches("#viewport canvas")){e.preventDefault();return}
    const b=e.target.closest("#plan [data-node],#list [data-pick]");
    if(!b)return;
    e.preventDefault();
    const r=b.getBoundingClientRect();
    popup(b.dataset.node||b.dataset.pick,e.clientX||r.left,e.clientY||r.bottom,b);
  });
  window.addEventListener("resize",()=>dismiss());
  window.addEventListener("blur",()=>{gesture=null;dismiss()});
  document.addEventListener("wheel",()=>dismiss(),{passive:true});
  menu.addEventListener("click",e=>{
    const button=e.target.closest("button");
    if(!button)return;
    dismiss(true);
    if(button.dataset.action==="transfer")open(origin);
    else locate(origin);
  });
  menu.addEventListener("keydown",e=>{
    if(e.key==="Escape"){e.preventDefault();dismiss(true)}
    if(e.key==="Tab")dismiss();
    if(["ArrowDown","ArrowUp"].includes(e.key)){
      e.preventDefault();
      [...menu.querySelectorAll("button")].find(b=>b!==document.activeElement)?.focus();
    }
  });

  // Start with the selected box or exact evidence. Do not pull in disconnected uses of the type.
  function paths({stream,matches}){
    if(!matches.size)return routes([...stream.points.values()]);
    const connected=new Set();
    for(const edge of matches)connected.add(edge.from);
    for(const p of connected){
      for(const links of p.links)for(const peer of links.keys())connected.add(peer);
    }
    return routes([...connected]);
  }
  // Split at forks and joins. Keep a same-type round trip as separate forward and return paths.
  function routes(points){
    const continuation=(p,other,side)=>{
      // A write and a separate read of the same table do not establish an execution order.
      if(p.node.kind==="table")return null;
      const links=p.links[side];
      if(links.size-Number(links.has(other))!==1)return null;
      for(const [peer,edge] of links)if(peer!==other)return edge;
    };
    const next=edge=>{
      const out=continuation(edge.to,edge.from,1);
      return out&&continuation(out.from,out.to,0)===edge?out:null;
    };
    const seen=new Set(),rows=[];
    function trace(edge){
      const row=[];
      while(edge&&!seen.has(edge)){
        seen.add(edge);row.push(edge);
        edge=next(edge);
      }
      if(row.length)rows.push(row);
    }
    for(const p of points)for(const edge of p.links[1].values()){
      const before=continuation(p,edge.to,0);
      if(!before||next(before)!==edge)trace(edge);
    }
    for(const p of points)for(const edge of p.links[1].values())trace(edge);
    return rows;
  }
  // Show an unambiguous API return chain in call order. Keep the original edges for evidence.
  function requestOrder(row){
    const last=row[row.length-1];
    const api=isClient(last.to.node)?last.from:last.to;
    if(!isApi(api.node))return row;
    const points=[row[0].from,...row.map(edge=>edge.to)];
    if(new Set(points).size!==points.length)return row;
    // routes() already splits joins. A shared handler may still return to a single API.
    if(points.some(p=>p!==api&&isApi(p.node)))return row;
    for(const {from,to,items} of row){
      const kinds=from===api?["response"]:to===api?["response","view","return"]:["read","return"];
      if(!items.every(site=>kinds.includes(site.kind)))return row;
    }
    return row.slice().reverse().map(edge=>({
      from:edge.to,to:edge.from,items:edge.items,returned:edge,
      label:edge.from===api?"前端请求":edge.to===api?"请求":edge.items[0].kind==="read"?"读取":"调用"
    }));
  }
  function choose(selected,index=0){
    group=selected;choice=group.choices[index];schema=group.obj;
    lanes=paths(choice).map(requestOrder);page=0;
    // Keep the caller's own view intact. For backend paths start at the API,
    // even when several client sites reach the same handler.
    if(!isClient(nodes.get(origin))){
      const entries=new Set(lanes.flat().filter(e=>isApi(e.from.node)&&!isClient(e.to.node))
        .map(e=>e.from));
      lanes=lanes.map(row=>isClient(row[0].from.node)&&entries.has(row[0].to)
        ?row.slice(1):row).filter(row=>row.length);
    }
    const atOrigin=edge=>choice.matches.has(edge.returned||edge);
    const first=lanes.findIndex(row=>row.some(atOrigin));
    if(first>0)lanes.unshift(...lanes.splice(first,1));
    draw();
  }
  function open(id){
    if(!nodes.has(id))return;
    origin=id;graph=lookup.choices(id);
    const n=nodes.get(id);
    if(graph.length)choose(graph[0]);
    else showDefinition(n);
    dialog.showModal();
    dialog.scrollTop=0;
    revealSelection();
  }
  function showDefinition(n){
    active=schema=choice=null;
    const sources=details.sources(n,locationsFor(n));
    dialog.innerHTML=header()+`<div class="tx-single">
      <div class="tx-board">
        <div class="tx-label row"><b>节点定义</b><span class="grow"></span>
          <button class="tx-locate">${icon("pin")}在地图中定位</button></div>
        <div class="tx-single-card">${card({node:n})}<div class="tx-intro"></div></div>
      </div>${details.result(n.api)}
      <div class="tx-bottom"><div class="tx-schema">${details.definition(n)}</div>
        ${sources?`<div class="tx-evidence tx-sources">${sources}</div>`:""}</div></div>`;
    const selected=dialog.querySelector(".tx-point");
    markPoint(selected);
    dialog.querySelector(".tx-intro").innerHTML=nodeDetails(selected)+
      (n.transferHint?`<small>${esc(n.transferHint)}</small>`:"");
  }
  function header(){
    return `<div class="tx-header row">
      ${icon("transfer")}<h2>数据传输</h2><span>静态分析</span><span class="grow"></span>
      <button data-close aria-label="关闭数据传输" autofocus>${icon("close")}</button></div>`;
  }
  function chooser(){
    const names=new Set(),duplicates=new Set();
    for(const {obj:o} of graph){if(names.has(o.name))duplicates.add(o.name);names.add(o.name)}
    const opts=graph.map(({obj:o},i)=>`<button data-object="${i}" aria-pressed="${o===schema}" title="${esc(o.file)}:${o.line}">
      ${o.valueKind?details.kind(o)+" · ":""}${esc(o.name)}${duplicates.has(o.name)?` · ${esc(o.file)}:${o.line}`:""}</button>`);
    const showFlows=group.choices.some(c=>c.stream.flow);
    const flows=showFlows?group.choices.map((c,i)=>`<button data-flow="${i}" aria-pressed="${c===choice}">
      ${c.stream.flow?esc(c.stream.flow.name):"未标注业务"}</button>`):[];
    const source=nodes.get(origin);
    return `<div class="tx-picker row"><b>${graph.some(g=>g.obj.valueKind)?"传输数据":"传输对象"} · ${graph.length}</b><div class="tx-choices row">${opts.join("")}</div></div>
      ${showFlows?`<div class="tx-picker row"><b>业务流程 · ${flows.length}</b><div class="tx-choices row">${flows.join("")}</div></div>`:""}
      ${choice.reason?`<div class="tx-related">${floor(source)} · ${esc(source.name)} 通过${choice.reason}关联，箭头仅表示已核实的传递。</div>`:""}`;
  }
  function owner(p){
    const n=p.node;
    // In a flow the controller and service may use the exact same method name.
    if(n.kind==="flow"&&p.fn){
      const handlers=new Set((n.evidence||[]).flatMap(step=>step.links||[])
        .map(id=>nodes.get(id)?.api?.handler).filter(h=>h?.endsWith("."+p.fn)));
      if(handlers.size===1)return [...handlers][0].slice(0,-p.fn.length-1);
    }
    return n.name;
  }
  function card(p){
    const n=p.node,client=isClient(n);
    const role=client?"前端":p.fn?"处理函数":kinds[n.kind];
    const glyph=client?"interface":({table:"database",api:"interface",flow:"flow"})[n.kind]||"cube";
    const name=esc(title(p)).replaceAll("/","<wbr>/").replaceAll(".",".<wbr>")
      .replace(/([a-z0-9])([A-Z])/g,"$1<wbr>$2");
    return `<button class="tx-point" data-locate="${esc(n.id)}" aria-pressed="false"
      aria-label="${floor(n)} ${esc(role)} · ${esc(title(p))} · 查看节点详情"
      title="${esc(title(p))} · 在下方查看详情" style="--tone:${tones[n.kind]}">
      <span><b class="tx-floor">${floor(n)}</b>${icon(glyph)}${esc(role)}</span><strong>${name}</strong>
      <small>${esc(p.fn?[n.projectName,owner(p)].filter(Boolean).join(" · "):n.room)}</small></button>`;
  }
  function lane(edges,i){
    const ride=canPlay()&&edges.some(e=>e.from.node.projectId!==e.to.node.projectId);
    return `<div class="tx-path row">${ride?'<button class="tx-ride" data-ride="'+i+'">▶ 轨道演示</button>':""}${card(edges[0].from)}${edges.map((edge,j)=>{
      const label=edge.label||edge.items[0].label;
      return `<button class="tx-arrow" data-row="${i}" data-edge="${j}" aria-pressed="${active===edge}"
        aria-label="${esc(title(edge.from))} → ${esc(title(edge.to))} · ${esc(label)}">
        <span>${esc(label)}</span><svg viewBox="0 0 46 16" aria-hidden="true">
          <path d="M2 8H43m-7-6 7 6-7 6"/></svg></button>${card(edge.to)}`;
    }).join("")}</div>`;
  }
  function pager(key,index,total){
    if(total<=1)return "";
    const what=key==="sites"?"条依据":"页";
    return `<div class="tx-pager">
      <button data-turn="${key}" data-by="-1" aria-label="上一${what}" ${index?"":"disabled"}>${icon("left")}</button>
      ${index+1} / ${total}
      <button data-turn="${key}" data-by="1" aria-label="下一${what}" ${index+1<total?"":"disabled"}>${icon("right")}</button>
    </div>`;
  }
  function panel(){
    return `<div class="tx-bottom">
      <div class="tx-schema">${details.contract(schema)}${schema.valueKind?'<div class="tx-target"></div>':""}</div>
      <div class="tx-evidence" aria-live="polite"></div></div>`;
  }
  function pathTitle(visible){
    const entry=visible[0][0].from.node;
    return isApi(entry)||isClient(entry)?"<b>请求路径</b>":"<b>传输路径</b>";
  }
  function result(visible){
    const apis=new Set();
    for(const path of visible)for(const edge of path){
      for(const p of [edge.from,edge.to])if(p.node.api)apis.add(p.node);
    }
    if(apis.size!==1)return "";
    const [entry]=apis;
    const replies=visible.flatMap(row=>row.flatMap(edge=>edge.items))
      .filter(s=>s.target===entry.id&&["response","view","return"].includes(s.kind));
    const reply=replies.length?{name:schema.name,site:replies.length===1?replies[0]:null}:null;
    return details.result(entry.api,choice.stream.flow,reply);
  }
  function transferSymbol(point){
    const {node,fn}=point;
    if(!fn)return;
    const matches=(node.functions||[]).filter(f=>f.name===fn);
    for(const cls of node.classes||[]){
      for(const method of cls.methods||[])if(cls.name+"."+method.name===fn)matches.push(method);
    }
    if(matches.length===1)return matches[0];
  }
  function nodeDetails(card){
    if(!card)return "";
    const before=card.previousElementSibling?.matches(".tx-arrow")&&card.previousElementSibling;
    const after=card.nextElementSibling?.matches(".tx-arrow")&&card.nextElementSibling;
    const left=before&&edgeAt(before),right=after&&edgeAt(after);
    const [incoming,outgoing]=left?.returned||right?.returned?[right?.returned,left?.returned]:[left,right];
    const point=incoming?.to||outgoing?.from||{node:nodes.get(origin)},n=point.node;
    const context=[point.fn&&owner(point),n.room,n.api?.handler&&"处理函数 "+n.api.handler+"()",
      n.kind==="table"&&n.columns?.length&&n.columns.length+" 列"].filter(Boolean).join(" · ");
    const symbol=transferSymbol(point),signature=symbol?.signature;
    const purpose=symbol?.purpose||n.ai?.what||n.summary;
    const moduleNote=point.fn&&n.kind==="local"&&!symbol?.purpose;
    function port(edge,direction,peer){
      if(!edge)return "";
      const site=edge.items[edge===(active.returned||active)?siteIndex:0];
      return `<div><b>${direction}</b><span>${esc(title(peer))}</span><small>${esc(site.label)}</small></div>`;
    }
    return `<section class="tx-node">
      <div class="tx-node-title"><span class="tx-node-floor">${floor(n)}</span>
        <strong>${esc(title(point))}</strong><small>${esc(context)}</small></div>
      ${signature&&signature!==symbol.name+"()"&&signature!==title(point)?`<code class="tx-signature">${esc(signature)}</code>`:""}
      ${purpose&&purpose!==n.name&&purpose!==title(point)?`<p>${moduleNote?"所属模块 · ":""}${esc(purpose)}</p>`:""}
      ${incoming||outgoing?`<div class="tx-ports">${port(incoming,"传入",incoming?.from)}${port(outgoing,"传出",outgoing?.to)}</div>`:""}
    </section>`;
  }
  function evidence(){
    const site=active.items[siteIndex];
    const {from,to}=active.returned||active;
    const selected=dialog.querySelector(".tx-origin");
    if(schema.valueKind){
      const table=nodes.get(selected?.dataset.locate);
      dialog.querySelector(".tx-target").innerHTML=table?.kind==="table"?details.columns(table):"";
    }
    const endpoint=p=>p.fn&&title(from)===title(to)?owner(p)+"."+title(p):title(p);
    dialog.querySelector(".tx-evidence").innerHTML=nodeDetails(selected)+
      `<div class="row"><b>${active.returned?"返回依据 · 数据方向":"传输依据"}</b>${pager("sites",siteIndex,active.items.length)}</div>
        <div class="tx-direction"><span>${esc(endpoint(from))}</span>${icon("arrow")}
          <span>${esc(endpoint(to))}</span><b>${esc(site.label)}</b></div>
        <div class="tx-detail">${esc(site.detail)}</div>
        <button class="tx-site" data-site>${icon("file")}<span>${esc(site.file)}:${site.line}</span>${icon("right")}</button>`;
  }
  function draw(){
    const visible=lanes.slice(page*pageSize,(page+1)*pageSize);
    active=visible.flat().find(edge=>choice.matches.has(edge.returned||edge))||visible[0][0];siteIndex=0;
    dialog.innerHTML=header()+chooser()+`<div class="tx-board">
      <div class="tx-label row">${pathTitle(visible)}<span>点击节点查看详情，点击箭头查看依据</span><span class="grow"></span>
        <button class="tx-locate" hidden>${icon("pin")}在地图中定位</button>
        ${pager("paths",page,Math.ceil(lanes.length/pageSize))}</div>
      <div class="tx-lanes">${visible.map(lane).join("")}</div>
      </div>${result(visible)}<div class="tx-panel">${panel()}</div>`;
    const arrow=dialog.querySelector('.tx-arrow[aria-pressed="true"]');
    if(active.from.node.id===origin)markPoint(arrow.previousElementSibling);
    else if(active.to.node.id===origin)markPoint(arrow.nextElementSibling);
    evidence();
    if(dialog.open)revealSelection();
  }
  // Hidden dialogs have zero layout widths. Wait for showModal before scrolling long paths.
  function revealSelection(){
    const edge=dialog.querySelector('.tx-arrow[aria-pressed="true"]');
    const target=edge?.parentElement.querySelector('.tx-point[aria-pressed="true"]')||edge;
    for(const el of [...dialog.querySelectorAll('.tx-choices [aria-pressed="true"]'),target]){
      if(el)el.parentElement.scrollLeft=el.offsetLeft-el.parentElement.clientWidth/2+el.offsetWidth/2;
    }
  }
  const edgeAt=arrow=>lanes[page*pageSize+Number(arrow.dataset.row)][arrow.dataset.edge];
  function selectEdge(arrow,index=0){
    if(!arrow.classList.contains("tx-adjacent"))markPoint(null);
    dialog.querySelector('.tx-arrow[aria-pressed="true"]').setAttribute("aria-pressed","false");
    arrow.setAttribute("aria-pressed","true");
    active=edgeAt(arrow);siteIndex=index;
    evidence();
  }
  // A repeated endpoint can belong to several paths. Only use arrows next to this occurrence.
  function markPoint(card){
    const pin=dialog.querySelector(".tx-locate"),previous=dialog.querySelector(".tx-origin");
    if(previous){
      previous.classList.remove("tx-origin");
      previous.setAttribute("aria-pressed","false");
      for(const arrow of dialog.querySelectorAll(".tx-adjacent"))arrow.classList.remove("tx-adjacent");
    }
    if(!card){
      pin.hidden=true;delete pin.dataset.locate;
      pin.removeAttribute("title");pin.removeAttribute("aria-label");
      return;
    }
    const id=card.dataset.locate;
    pin.dataset.locate=id;pin.hidden=false;
    pin.title="在地图中定位 "+nodes.get(id).name;
    pin.setAttribute("aria-label",pin.title);
    card.classList.add("tx-origin");
    card.setAttribute("aria-pressed","true");
    const arrows=[card.previousElementSibling,card.nextElementSibling].filter(el=>el?.matches(".tx-arrow"));
    for(const arrow of arrows)arrow.classList.add("tx-adjacent");
    return arrows;
  }
  function selectPoint(card){
    const id=card.dataset.locate,arrows=markPoint(card);
    if(!isApi(nodes.get(id)))return selectEdge(arrows[0]);
    // Prefer the handler's request or response, then the client site, then any verified neighbor.
    for(const match of [
      s=>s.kind==="request"&&s.source===id||["response","view","return"].includes(s.kind)&&s.target===id,
      s=>s.kind==="request"||s.kind==="response"
    ]){
      for(const arrow of arrows){
        const index=edgeAt(arrow).items.findIndex(match);
        if(index>=0)return selectEdge(arrow,index);
      }
    }
    selectEdge(arrows[0]);
  }
  // Only scroll the dialog when the details would otherwise be below the fold.
  function revealDetails(){
    const node=dialog.querySelector(".tx-node").getBoundingClientRect();
    const box=dialog.getBoundingClientRect(),top=box.top+dialog.querySelector(".tx-header").offsetHeight;
    if(node.bottom>box.bottom)dialog.scrollTop+=Math.min(node.bottom-box.bottom,node.top-top);
  }
  dialog.addEventListener("click",e=>{
    // The map also uses data-edge for dependency conflicts.
    e.stopPropagation();
    const button=e.target.closest("button");
    if(!button){
      const r=dialog.getBoundingClientRect();
      if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)close();
      return;
    }
    const d=button.dataset;
    if("ride" in d){
      const row=lanes[page*pageSize+Number(d.ride)];
      const steps=row.map(e=>e.returned||e);
      if(row[0].returned)steps.reverse();
      const edges=steps.filter(e=>e.from.node.id!==e.to.node.id).map(({items:[site]})=>({...site,kind:"transfer"}));
      close();play(edges,schema.name);return;
    }
    if("close" in d){close();return}
    if(button.matches(".tx-point")){
      if(!graph.length)dialog.querySelector(".tx-bottom").scrollIntoView({block:"nearest"});
      else{selectPoint(button);revealDetails()}
      return;
    }
    if("file" in d){
      close();locate(d.locate,{file:d.file,line:Number(d.line)});return;
    }
    if("locate" in d){close();locate(d.locate);return}
    if("site" in d){
      const site=active.items[siteIndex];
      const owner=[site.source,site.target].find(id=>nodes.get(id).files?.includes(site.file));
      close();locate(owner||site.source,site);return;
    }
    if("edge" in d){selectEdge(button);return}
    if("object" in d)choose(graph[d.object]);
    if("flow" in d)choose(group,d.flow);
    if(d.turn==="paths"){
      page+=Number(d.by);draw();
    }
    if(d.turn==="sites"){
      siteIndex+=Number(d.by);evidence();
    }
    const next="turn" in d?dialog.querySelector(`[data-turn="${d.turn}"][data-by="${d.by}"]:enabled`):
      dialog.querySelector(`[data-${"flow" in d?"flow":"object"}][aria-pressed="true"]`);
    (next||dialog.querySelector('.tx-arrow[aria-pressed="true"]')).focus({preventScroll:true});
  });
  return {index,sites,open,dismiss,close};
}
