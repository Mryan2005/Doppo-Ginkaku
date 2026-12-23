(() => {
"use strict";
const $=id=>document.getElementById(id);
const initial=JSON.parse($("projectData").textContent);
const original="<!DOCTYPE html>\n"+document.documentElement.outerHTML;
let data=initial.data, connected=false, selected=null, view="overview", tab="used", separated=false;
let projection=document.documentElement.dataset.mapView;
let inside=null,trail=null,slice,ordered;
let quickIndex=null,mapDirty=true;
let projects,activeProject=null,journey=null;
let levels=new Set([0,1,2,3]), kinds=new Set(Object.keys(data.kinds)), back=[], byId, links, conflicts, model;
const tones={source:"#307d96",api:"#2467d9",handle:"#6194bd",flow:"#eb9541",table:"#1aab91",framework:"#7257c8",library:"#6397b8",local:"#4973a7",stdlib:"#94a6be",unknown:"#9677c5"};
const paths={
  book:"M12 6C8 3 5 3 2 4v15c4-1 7-1 10 1 3-2 6-2 10-1V4c-3-1-6-1-10 2Zm0 0v14",
  interface:"M9 7l-5 5 5 5M15 7l5 5-5 5M14 3l-4 18",
  send:"m21 3-7 18-4-7-7-4 18-7ZM10 14 21 3",
  restore:"M4 9h5V4M20 9h-5V4M4 15h5v5m11-5h-5v5",
  format:"M5 4h14M9 9h10M9 14h8M5 19h14M3 9l2.5 2.5L3 14",
  trash:"M4 6h16m-11 0V3h6v3M6 6l1 15h10l1-15m-8 4v7m4-7v7",
  flow:"M8 2h8v5H8z M2 17h8v5H2z M14 17h8v5h-8z M12 7v5M6 17v-5h12v5",
  transfer:"M3 7h17l-4-4m5 14H4l4 4",
  plan:"M3 3h18v18H3z M3 11h8V3 M15 11h6 M11 15v6",
  database:"M3 6c0-5 18-5 18 0S3 11 3 6Zm0 0v12c0 5 18 5 18 0V6M3 12c0 5 18 5 18 0",
  cube:"M12 2 22 7v10l-10 5L2 17V7Z M2 7l10 5 10-5M12 12v10M7 4.5l10 5",
  table:"M3 4h18v16H3z M3 9h18M3 14h18M10 9v11",
  search:"M20.5 20.5 16 16 M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0",
  layers:"M12 2 1.5 8 12 14 22.5 8Z M2 13l10 5 10-5 M2 17l10 5 10-5",
  zoom:"M5 12h14M12 5v14",minus:"M5 12h14",
  reset:"M3 11a9 9 0 1 1 2 7 M3 4v7h6",expand:"M3 9V3h6 M15 3h6v6 M21 15v6h-6M9 21H3v-6",
  filter:"M3 7h5m4 0h9M3 17h9m4 0h5M12 7a2 2 0 1 0-4 0 2 2 0 0 0 4 0M16 17a2 2 0 1 0-4 0 2 2 0 0 0 4 0",
  warning:"M10.4 4.5Q12 2 13.6 4.5L22 19q.6 2-1.6 2H3.6Q1.4 21 2 19Z M12 9v5m0 3v.1",
  info:"M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M12 11v6m0-10v.2",
  export:"M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5",
  ai:"M10 4q0 8 8 8-8 0-8 9 0-9-8-9 8 0 8-8Z M19 2v6m-3-3h6",
  right:"m9 5 7 7-7 7",left:"m15 5-7 7 7 7",
  close:"m6 6 12 12M18 6 6 18",check:"m4 12 5 5L20 6",arrow:"M4 12h16m-6-6 6 6-6 6",
  file:"M6 2h8l5 5v15H5V2h1 M14 2v6h5 M9 12h6 M9 16h4",
  external:"M14 3h7v7 M21 3 10 14 M10 5H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-5",
  copy:"M8 8h13v13H8z M16 5V3H3v13h2",
  pin:"M12 22s8-8.5 8-13a8 8 0 0 0-16 0c0 4.5 8 13 8 13ZM15 9a3 3 0 1 1-6 0 3 3 0 1 1 6 0"
};
const icon=k=>`<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"><path d="${paths[k]}"/></svg>`;
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[c]);
const dot=k=>`<span class="dot" style="--tone:${tones[k]}"></span>`;
const at=e=>esc(e.file)+(e.line?":"+e.line:"");
const inspector=createInspector(esc,at,icon);
const locations=createLocations(esc,icon);
const classView=createClassView(esc,icon);
const flowView=createFlowView(esc,icon);
const reading=createReadingView(esc,icon,tones);
const android=initial.data.android?createAndroidPreview():null;
const searchPanel=createProjectSearch(esc,icon,summary,!!android);
function pickObject(id,edge){
  if(!edge?.crossProject&&edge?.kind!=="transfer")return select(id,edge,true);
  if(document.body.classList.contains("wide"))wide();
  const panel=$("details");
  panel.querySelector(".rail-info")?.remove();
  panel.insertAdjacentHTML("afterbegin",`<section class="project-groups rail-info"><h2>线路依据</h2>
    ${(edge.services||[edge]).map(serviceInfo).join("")}</section>`);
  panel.parentElement.scrollTop=0;
}
function serviceInfo(edge){
  const a=byId.get(edge.source),b=byId.get(edge.target);
  const api=a.api||b.api;
  const objects=new Set((data.transfers||[]).filter(t=>t.source===a.id&&t.target===b.id).map(t=>t.objectId));
  const types=(data.transferObjects||[]).filter(o=>objects.has(o.id)).map(o=>o.name);
  return `${projects.route(edge,a.projectId)}
    ${api?"<p>"+esc(api.method+" "+api.path)+(api.handler?" · "+esc(api.handler):"")+"</p>":""}
    ${types.length?"<p>传输对象 · "+esc(types.join("、"))+"</p>":""}
    <button data-rail-source="${esc(a.id)}" data-site="${esc(edge.file+":"+edge.line)}">查看相关代码 →</button>`;
}
function building(id){
  if(!projects?.has(id))return;
  activeProject=id;
  inside=slice=trail=selected=journey=null;connected=false;view="overview";back=[];classFocus={};
  levels=new Set([0,1,2,3]);kinds=new Set(Object.keys(data.kinds));
  render(true);
}
const plan=createPlan($("plan"),esc,icon,tones,pickObject);
const transfers=createTransfers({
  canPlay:()=>projects&&projection==="3d",
  play(edges,name){
    levels=new Set([0,1,2,3]);kinds=new Set(Object.keys(data.kinds));
    inside=slice=trail=activeProject=selected=null;view="overview";connected=false;back=[];
    journey={edges,name};render(true);
  },
  esc,icon,tones,closePop,boxAt:e=>model?.nodeAt(e),
  locationsFor:n=>locations.collect(n,links.get(n.id),byId),
  locate(id,site){
    inspector.close();
    select(id);
    if(site)jumpSite(site.file+(site.line?":"+site.line:""));
  }
});
let classFocus={},memberTargets,impactView;
const uniq=arr=>[...new Set(arr)];
const pkgs=()=>ordered;
function tool(id,ico,label,action,only=false){
  const b=$(id);b.innerHTML=icon(ico)+(only?"":`<span>${label}</span>`);
  b.onclick=action;b.title=label;b.setAttribute("aria-label",label);
}
function availableKinds(){
  const used=new Set(data.nodes.map(n=>n.kind));
  return Object.keys(data.kinds).filter(k=>used.has(k));
}
function index(){
  closePop();trail=journey=null;slice=null;back=[];
  const order=new Map(data.projects?.map((p,i)=>[p.id,i]));
  ordered=data.nodes.slice().sort((a,b)=>a.projectId===b.projectId?a.name.localeCompare(b.name):order.get(a.projectId)-order.get(b.projectId));
  byId=new Map(data.nodes.map(n=>[n.id,n]));
  projects=createProjectView(data,byId,esc,icon);
  if(!projects?.has(activeProject))activeProject=null;
  transfers.index(data,byId);
  impactView=createImpactView(byId,esc,icon);
  if(classFocus.symbolId&&!impactView.symbols.has(classFocus.symbolId))classFocus={};
  memberTargets=new Map();
  for(const n of data.nodes)for(const c of n.classes||[]){
    for(const m of [...c.attributes,...c.methods])memberTargets.set(m.id,{
      key:n.id,classId:c.id,memberId:m.id,label:c.name+"."+m.name+(m.signature?"()":"")
    });
  }
  links=new Map(data.nodes.map(n=>[n.id,{used:[],deps:[]}]));
  conflicts=data.edges.filter(e=>e.state==="conflict");
  for(const edge of data.edges){
    links.get(edge.source).deps.push(edge);links.get(edge.target).used.push(edge);
  }
  if(selected&&!byId.has(selected)){selected=null;connected=false;view="overview"}
  searchPanel.index(data,ordered,links);
  mapDirty=true;
  $("project").textContent=data.project;
  const language=data.nativeFiles?(data.files?"Python + C/C++":"C/C++"):"Python";
  $("language").textContent=android?"Android":data.languages?.join(" · ")||language;
  if(projects){
    $("language").textContent=data.projects.length+" 个项目";
    $("stats").innerHTML=`<span><b>${data.nodes.length}</b> 个对象</span><span><b>${data.edges.length}</b> 条关系</span><span><b>${projects.count}</b> 条跨项目关联</span>`;
  }
  else if(android||data.languages?.length)$("stats").innerHTML=`<span><b>${data.files+(data.nativeFiles||0)}</b> 个文件</span><span><b>${data.nodes.length}</b> 个对象</span><span><b>${data.edges.length}</b> 处关联</span>`;
  else $("stats").innerHTML=`<span><b>${data.files+(data.nativeFiles||0)}</b> ${data.nativeFiles?"源文件":"Python 文件"}</span><span><b>${data.nodes.filter(n=>n.layers[0]===3).length}</b> 个包</span><span><b>${data.edges.length}</b> 条关系</span>`;
  tool("issues","warning",conflicts.length+" 处冲突",()=>showPage("issues"));
  $("issues").hidden=conflicts.length===0;
  tool("diagnostics","info",data.warnings.length+" 条提示",()=>showPage("warnings"));
  $("diagnostics").hidden=data.warnings.length===0;
  $("legend").innerHTML=availableKinds()
    .map(k=>`<button data-kind="${k}">${dot(k)}${data.kinds[k]}</button>`).join("");
}
function matches(n){
  return kinds.has(n.kind)&&n.layers.some(l=>levels.has(l))&&(!trail||trail.ids.has(n.id));
}
function summary(n){
  if(n.api)return n.api.handler?n.api.handler+"()":"路由注册";
  if(n.ddl)return n.ddlType;
  if(n.kind==="flow")return n.room+" · "+n.evidence.length+" 个步骤";
  if(n.handle)return n.handle.mode==="window"?"HWND · "+n.handle.handler+"()":n.handle.type+" · 导出函数";
  if(android&&n.summary)return n.summary;
  const entries=n.declarations;
  const versions=uniq(entries.map(d=>d.spec).filter(Boolean));
  if(versions.length)return versions.join(" · ");
  if(n.kind==="local")return (n.localId||n.id).slice(6)+(n.classes?" · "+n.classes.length+" 个类":"");
  if(n.kind==="stdlib")return "Python 标准库";
  if(n.declaredOnly)return "只在依赖清单中发现";
  if(links.get(n.id).used.some(e=>e.kind==="import"))return entries.length?"项目声明":"未找到直接声明";
  return "间接依赖 · 版本未确定";
}
function row(n,note,red=false){
  if(n.projectName)note=n.projectName+" · "+note;
  return `<button class="linkrow ${red?"red":""}" data-pick="${esc(n.id)}">${dot(n.kind)}<span><b>${esc(n.name)}</b><small>${esc(note)}</small></span>${icon("right")}</button>`;
}
function conflictCard(e,open){
  const a=byId.get(e.source),b=byId.get(e.target);
  return `<button class="alert" data-${open?"edge":"pick"}="${open?conflicts.indexOf(e):esc(a.id)}"><strong>${icon("warning")} 版本冲突 · ${esc(b.name)}</strong>${esc(a.name)} ${esc(e.version)} 要求 ${esc(b.name)} ${esc(e.spec)}，清单指定 ${esc(e.actual)}。<div class="meta">${at(e)} · ${open?"核对依据":"定位依赖"}</div></button>`;
}
function evidence(e){
  const a=byId.get(e.source),b=byId.get(e.target);
  const versions=a.declarations.filter(d=>d.version===e.version&&d.file===e.file);
  return `<div class="block"><h2>${esc(a.name)} → ${esc(b.name)}</h2><p>${esc(a.name)} ${esc(e.version)} 需要 ${esc(b.name)} ${esc(e.spec)}，当前作用域指定了 ${esc(e.actual)}。</p>
    ${versions.map(d=>`<div class="lineitem">${esc(a.name+" "+d.spec)}<small>${at(d)}</small></div>`).join("")}
    <div class="lineitem">${esc(b.name+" == "+e.actual)}<small>${at(e)}</small></div>
    <p>${e.origin==="PyPI"?`<a target="_blank" rel="noreferrer" href="https://pypi.org/pypi/${encodeURIComponent(a.name)}/${encodeURIComponent(e.version)}/json">核对 PyPI 版本元数据 ↗</a>`:"来自项目本地依赖元数据"}</p>
    ${row(a,"查看依赖方")}${row(b,"查看受影响的包")}</div>`;
}
function tabs(n,page=0,position){
  const link=links.get(n.id);
  const sources=uniq([...link.used,...link.deps].filter(e=>e.kind==="import").map(at));
  const evidence=n.evidence||[],files=n.files||[];
  const symbol=impactView.symbols.get(classFocus.symbolId);
  const code=locations.collect(n,link,byId,symbol,transfers.sites(n.id));
  const sections=symbol?[["code","相关代码",code.count]]:[["used","被引用",uniq(link.used.map(e=>e.source)).length],
    ["deps","依赖",uniq(link.deps.map(e=>e.target)).length],["refs","依据",sources.length+n.declarations.length+files.length+evidence.length],
    ["code","相关代码",code.count]];
  if(!sections.some(s=>s[0]===tab))tab=code.count?"code":"refs";
  const head=`<div class="tabs">${sections.map(([k,t,len])=>`<button data-tab="${k}" aria-pressed="${k===tab}" class="${k===tab?"active":""}">${t} <b>${len}</b></button>`).join("")}</div>`;
  const size=96;
  const controls=total=>total>size?`<div class="row page-nav">${pageControls(icon,page,Math.ceil(total/size),"ref-page")}</div>`:"";
  if(tab==="code"){
    const section=locations.page(code,page,size,position);
    page=section.index;
    return head+controls(code.count)+locations.render(section,data.sourceBase);
  }
  if(tab==="refs"){
    const lines=n.declarations.map(d=>()=>`<div class="lineitem">${esc(d.name+" "+d.spec)} <small>${{installed:"环境记录",locked:"锁文件",declared:"清单声明"}[d.kind]||esc(d.kind)}${d.public?" · PyPI":""} ${esc(d.marker)}</small><div class="path">${at(d)}</div></div>`)
      .concat(evidence.map(e=>()=>`<div class="lineitem">${esc(e.role)}<small>${at(e)}</small></div>`))
      .concat(files.map(f=>()=>`<div class="lineitem path">${esc(f)}</div>`))
      .concat(sources.map(s=>()=>`<div class="lineitem path">${s}</div>`));
    const items=lines.slice(page*size,(page+1)*size).map(build=>build());
    return head+controls(lines.length)+(items.join("")||"<p>没有本地声明或导入位置，依赖来源见被引用列表。</p>");
  }
  const refs=new Map();
  for(const e of link[tab]){
    const k=tab==="used"?e.source:e.target;
    if(!refs.has(k))refs.set(k,[]);
    refs.get(k).push(e);
  }
  const items=Array.from(refs).slice(page*size,(page+1)*size).map(([id,edges])=>{
    const text=uniq(edges.map(e=>e.kind!=="dependency"?
      (e.label?e.label+" · ":"")+e.file+":"+e.line:"包依赖 "+(e.version||"")+" → "+(e.spec||"未限定版本")+(e.marker?" · 条件 "+e.marker:"")+" · "+(e.origin==="PyPI"?"PyPI":e.file)));
    return row(byId.get(id),text.slice(0,2).join(" / ")+(text.length>2?" 等 "+text.length+" 处":""),edges.some(e=>e.state));
  });
  return head+controls(refs.size)+(items.join("")||`<p>${tab==="used"?"没有找到静态引用。":"没有可核对的下游依赖记录。"}</p>`);
}
function detail(n){
  if(classFocus.symbolId)return impactView.detail(classFocus.symbolId)+`<div id="refs">${tabs(n)}</div>`;
  const link=links.get(n.id),imports=link.used.filter(e=>e.kind==="import");
  const importCount=uniq(imports.map(e=>e.file)).length;
  const what=n.ai?.what||n.summary||(android?"请查看相关代码与依据。":"")||({local:"本项目定义的 Python 模块或包。",stdlib:"随 Python 提供的标准库模块。",unknown:"该导入名可能对应多个发行包。"}[n.kind]||"未提供该包的公开简介。");
  const role=n.ai?.role||(n.declaredOnly?"只发现依赖清单记录，未确认具体使用位置。":importCount?
    `${importCount} 个项目文件导入了它。可从「相关代码」核对具体用途。`:link.used.length?"由其他包声明为依赖，未发现项目直接导入。":"请查看下方静态分析依据。");
  const alert=conflicts.filter(e=>e.source===n.id||e.target===n.id).map(e=>conflictCard(e,true)).join("");
  const classFile=android&&n.files?.length?n.files[0].split("/").pop():(n.localId||n.id).slice(6);
  const intro=n.ai||n.layers[0]===3?`<div class="block"><h2 class="row ai">${icon(n.ai?"ai":"info")}${android?"用途说明":n.ai?(n.classes?"包的用途":"AI 解释"):"包说明"}</h2>
    <p>${esc(what)}</p><h3>在本项目中</h3><p>${esc(role)}</p></div>`:"";
  const process=n.kind==="flow"?'<div class="block" id="flow-slot"></div>':"";
  return `<div class="titleline"><div class="bigicon" style="--tone:${tones[n.kind]}">${icon(n.ddl?"table":n.kind==="flow"?"flow":"cube")}</div>
    <div style="min-width:0"><h1>${esc(n.name)}</h1><div class="meta">${data.kinds[n.kind]} · ${esc(n.ddl?n.room:n.classes?classFile:summary(n))}</div></div></div>
    <div class="tags">${n.layers.map(l=>`<button class="tag" data-layer="${l}">L${4-l}　${data.layers[l]}</button>`).join("")}${projection!=="table"&&!inside?`<button class="meta visit" title="进入房间" data-visit="${n.layers[0]}" data-name="${esc(n.room)}">${esc(n.room)}</button>`:`<span class="meta">${esc(n.room)}</span>`}</div>
    ${projects?.detail(n,link)||""}
    ${android?.markup(n,data.android)||""}
    ${n.ddl?inspector.ddl(n):""}${n.api?inspector.apiInfo(n,data.nodes,impactView.handlers.get(n.id)):""}${n.handle?inspector.handleInfo(n):""}
    ${n.classes?`<section id="class-view" class="block">${classView.render(n.classes,classFocus)}</section>`:""}
    ${impactView.list(n)}${intro}${process}${alert}
    ${!connected&&projection!=="table"?'<p class="meta">点击地图中高亮的对象即可显示连线。</p>':""}
    <div id="refs">${tabs(n)}</div>`;
}
function inRoom(n){
  return n.layers[0]===inside.index&&n.room===inside.name;
}
function enterRoom(index,name){
  activeProject=null;
  slice=null;
  inside={index,name};
  if(!selected||!inRoom(byId.get(selected))){selected=null;connected=false}
  view=selected?"package":"overview";back=[];
  closePop();render(true);
}
function leaveRoom(all=false){
  slice=null;
  inside=null;
  if(all){levels=new Set([0,1,2,3]);kinds=new Set(Object.keys(data.kinds))}
  render(true);
}
function overview(){
  if(inside){
    const objects=slice.items;
    return `<div class="meta">L${4-inside.index}　${data.layers[inside.index]}</div>
      <h1 class="overview-title">${esc(inside.name)}</h1>
      <p class="guide">点击房间里的对象查看详情。返回整栋楼可以查看跨房间连线。</p>
      <div class="block"><h2>房间内的对象　<small>${slice.total}</small></h2>
      ${objects.map(n=>row(n,summary(n))).join("")}</div>`;
  }
  const all=pkgs(),packages=all.filter(n=>n.layers[0]===3);
  const explained=packages.filter(n=>n.ai).length;
  const coverage=android?`${Object.keys(data.android.maps).length} / ${all.filter(n=>n.layers[0]===0).length} 个界面对象有预览`:`${explained} / ${packages.length} 个包有 AI 解释`;
  const groups=data.layers.map((name,i)=>({i,name,items:all.filter(n=>n.layers[0]===i)}));
  const bars=groups.map(({i,name,items})=>`<button class="level-row" data-layer="${i}"><span>L${4-i}　${name}</span>
    <span class="track"><b style="width:${100*items.length/Math.max(1,all.length)}%;background:${tones[["api","flow","table","framework"][i]]}"></b></span>
    <strong>${items.length}</strong></button>`).join("");
  const index=groups.filter(g=>levels.has(g.i)).map(({i,name,items})=>{
    const visible=slice.items.filter(n=>n.layers[0]===i);
    if(slice.mode==="rooms"){
      if(!visible.length)return "";
      return `<div class="block"><h2>${name}</h2>${visible.map(n=>`<button class="linkrow" data-visit="${i}" data-name="${esc(n.room)}">
        ${dot(n.kind)}<span>${esc(n.room)}</span><small>${n.count} 个对象</small>${icon("right")}</button>`).join("")}</div>`;
    }
    const rooms=uniq(visible.map(n=>n.room)).sort();
    return `<div class="block"><h2 class="row">${icon(i===2?"table":"cube")}${name} <small>${visible.length}</small></h2>
      ${!items.length&&i===1?"<p>待 AI 根据源码提炼业务流程。</p>":""}
      ${rooms.map(room=>`<h3>${projection!=="table"?`<button class="visit" data-visit="${i}" data-name="${esc(room)}">${esc(room)} ${icon("right")}</button>`:esc(room)}</h3>${visible.filter(n=>n.room===room).map(n=>row(n,summary(n))).join("")}`).join("")}</div>`;
  }).join("");
  if(projects){
    if(journey)return `<h1 class="overview-title">${esc(journey.name)}</h1><p class="guide">数据传输 · 静态演示</p>
      <section class="project-groups">${journey.edges.map(e=>projects.route(e,byId.get(e.source).projectId)).join("")}
      <button data-home>返回全景</button></section>`;
    const intro=projection==="3d"?"楼间走地铁，楼内看箭头。单击楼名查看线路，双击聚焦。点击轨道查看依据，Esc 恢复全景。":activeProject?"点击任一对象查看它的直接关联。点击空白处或按 Esc 返回全图。":"点击项目查看跨项目箭头，点击对象只显示它的直接关联。";
    const header=`<h1 class="overview-title">项目概览</h1><p class="guide">${intro}</p>${projects.overview(activeProject,slice)}`;
    if(activeProject&&!slice.projectEdges.length)return header+"<p>未发现可核实的跨项目关联。</p>"+index;
    if(activeProject&&projection==="3d")return header+`<div class="rail-key">${["API","数据传输","业务调用","包依赖","冲突"].map((label,i)=>`<span style="--color:#${railColor({kind:["http","transfer","flow","import",""][i],state:i===4?"conflict":""}).toString(16).padStart(6,"0")}">${label}</span>`).join("")}</div>`;
    if(activeProject)return header;
    return header+index;
  }
  return `<h1 class="overview-title">项目概览</h1>
    <p class="guide">${slice.mode==="rooms"?"当前按房间汇总。点击房间名称进入房间，搜索可直接定位全项目中的对象。":projection==="2d"?"点击房间标题进入房间，点击对象查看详情。<b>箭头</b>指向它所依赖的对象。":projection==="3d"?"点击门牌进入房间，点击箱子查看详情与<b>依赖连线</b>。":"点击名称查看详情，下方可筛选楼层。"}</p>
    <div class="overview-box"><h2 class="row">${icon("layers")} 楼层分布 <span class="grow"></span><small>${all.length} 个对象</small></h2>
    ${bars}<small>${coverage}</small></div>
    ${conflicts.length?conflictCard(conflicts[0],false):""}${index}`;
}
function inspect(keepScroll=false){
  const panel=$("details"),aside=panel.parentElement;
  const apiActions=byId.get(selected)?.api&&!classFocus.symbolId;
  const heading=`<div class="headline row"><button data-back title="返回">${icon("left")} 返回</button><span class="grow"></span>
    ${selected&&view==="package"&&!apiActions?transferButton(icon):""}
    <button data-home title="关闭详情">${icon("close")}</button></div>`;
  let html="";
  if(view==="overview")html=overview();
  else if(view==="issues")html="<h1>依赖冲突</h1>"+conflicts.map(e=>evidence(e)).join("");
  else if(view==="warnings")html="<h1>分析提示</h1><p>仅展示可静态核对的关系，以下内容需要另行确认。</p>"+data.warnings.map(w=>`<div class="lineitem">${esc(w.message)}<small>${at(w)}</small></div>`).join("");
  else if(view.startsWith("edge:"))html=conflicts[Number(view.slice(5))]?evidence(conflicts[Number(view.slice(5))]):"当前冲突已消失。";
  else html=detail(byId.get(selected));
  const context=trail&&view==="package"?reading.nav(trail,classFocus.stop):"";
  panel.innerHTML=(view==="overview"?"":heading)+context+html;
  const anchor=panel.querySelector(".overview-title,.headline [data-home]");
  anchor.insertAdjacentHTML("beforebegin",`<button id="close-sidebar" aria-controls="sidebar" aria-expanded="true"
    aria-label="收起侧栏" title="收起侧栏">收起 ${icon("right")}</button>`);
  $("close-sidebar").onclick=wide;
  memberCaption();
  android?.bind(panel,byId.get(selected),data.android);
  inspector.bind(panel,byId.get(selected));
  flowView.bind(panel,byId.get(selected),byId);
  if(!keepScroll)aside.scrollTop=0;
}
function closePop(){$("filter-pop").hidden=true;searchPanel.close()}
function unselect(){
  const wasReading=!!trail||!!activeProject||!!journey||!!model?.focused();
  journey=null;
  activeProject=null;
  if(wasReading)trail=slice=null;
  closePop();connected=false;selected=null;view="overview";back=[];render(wasReading);
}
function startReading(index,stop,source){
  activeProject=null;
  trail=reading.open(data.guide.paths[index],byId,index);
  levels=new Set([0,1,2,3]);kinds=new Set(Object.keys(data.kinds));
  inside=slice=selected=null;back=[];
  readStop(stop,source);
}
function jumpSite(position,section){
  tab=section||"code";
  const refs=$("refs");
  refs.innerHTML=tabs(byId.get(selected),0,position);
  const site=position&&Array.from(refs.querySelectorAll("[data-copy-site]")).find(s=>s.dataset.copySite===position);
  if(site){
    site.closest(".code-site").classList.add("matched");
    site.focus({preventScroll:true});
    site.scrollIntoView({block:"center"});
  }else{
    refs.querySelector(".active").focus({preventScroll:true});
    if(tab==="code")refs.scrollIntoView({block:"start",inline:"nearest"});
  }
}
function readStop(index,source=false){
  const stop=trail.path.stops[index];
  if(!stop)return;
  if(stop.step)flowView.focus(byId.get(stop.id),stop.step);
  select(stop.id,null,false,{classId:stop.classId,memberId:stop.memberId,symbolId:stop.functionId,stop:index});
  if(source||stop.kind==="function"&&!stop.functionId)jumpSite(stop.file+":"+stop.line);
}
function openSymbol(id,position){
  const symbol=impactView.symbols.get(id);
  if(!symbol)return;
  if(classFocus.symbolId!==id||selected!==symbol.owner.id)select(symbol.owner.id,null,false,{symbolId:id});
  if(position)jumpSite(position);
}
function select(key,e,fromBox=false,focus={}){
  if(!key)return unselect();
  if(document.body.classList.contains("wide"))wide();
  if(!byId.has(key))return;
  const cross=projects&&fromBox&&[...links.get(key).used,...links.get(key).deps].some(edge=>edge.crossProject);
  if(cross){
    trail=null;
    levels=new Set([0,1,2,3]);kinds=new Set(Object.keys(data.kinds));
  }
  activeProject=null;
  const switching=focus.symbolId!==classFocus.symbolId;
  const firstStop=!!trail&&!selected&&focus.stop!=null;
  if(!firstStop&&(selected!==key||switching||(focus.memberId&&focus.memberId!==classFocus.memberId)||focus.stop!=null))
    back.push([selected,view,tab,inside,classFocus,trail]);
  if(trail&&(!trail.ids.has(key)||focus.symbolId&&focus.stop==null))trail=null;
  if(selected!==key)slice=null;
  classFocus=focus;
  const exit=inside&&(cross||focus.symbolId||!inRoom(byId.get(key)));
  if(exit)inside=null;
  connected=fromBox;selected=key;view=e?.state==="conflict"?"edge:"+conflicts.indexOf(e):"package";
  const link=links.get(key);
  tab=link.used.length?"used":link.deps.length?"deps":null;
  if(!matches(byId.get(key))){levels=new Set([0,1,2,3]);kinds.add(byId.get(key).kind)}
  closePop();searchPanel.reset();render(!!exit||switching||firstStop);
  if(innerWidth<=760&&!document.body.classList.contains("wide"))$("details").scrollIntoView({block:"start"});
  if(focus.memberId)revealMember();
}
function showPage(name){
  if(document.body.classList.contains("wide"))wide();
  back.push([selected,view,tab,inside,classFocus,trail]);view=name;
  inspect();
  if(innerWidth<=760)$("details").scrollIntoView();
}
function showLevels(i,solo=true){
  activeProject=null;
  inside=slice=trail=null;back=[];
  if(i===-1 || (solo&&levels.size===1&&levels.has(i)))levels=new Set([0,1,2,3]);
  else if(solo)levels=new Set([i]);
  else if(levels.has(i))levels.delete(i);else levels.add(i);
  if(selected&&!matches(byId.get(selected))){selected=null;view="overview";back=[]}
  render(true);
}
function drawTable(visible){
  $("list").innerHTML=`<table><thead><tr><th>名称</th>${projects?"<th>项目</th>":""}<th>类型</th><th>楼层</th><th>说明 / 来源</th></tr></thead><tbody>${visible.map(n=>`<tr class="${selected===n.id?"selected":""}"><td><button data-pick="${esc(n.id)}">${dot(n.kind)}${esc(n.name)}</button></td>${projects?`<td>${esc(n.projectName)}</td>`:""}<td>${data.kinds[n.kind]}</td><td>${n.layers.map(i=>"L"+(4-i)).join(" · ")}</td><td class="path">${esc(summary(n))}</td></tr>`).join("")}</tbody></table>`;
}
function chooseView(mode){
  if(projection===mode)return;
  closePop();
  projection=mode;
  render(true);
}
function render(fit=false){
  transfers.dismiss();
  // A flat map or direct reading link never needs to initialize WebGL.
  if(projection==="3d"&&!model){
    try{model=createModel($("viewport"),pickObject,showLevels,enterRoom,building)}
    catch(error){
      projection=$("plan").hidden?"table":"2d";
      $("threeD").disabled=true;
      $("threeD").title="WebGL 不可用，可使用 2D 平面或依赖表";
      $("threeD").querySelector("span").textContent="3D 不可用";
    }
  }
  const spatial=projection!=="table",flat=projection==="2d";
  const focus=!trail&&selected&&classFocus.symbolId&&view==="package"?impactView.trace(classFocus.symbolId):null;
  const visible=pkgs().filter(n=>matches(n)&&(!focus||focus.ids.has(n.id)));
  if(inside&&(!spatial||!visible.some(inRoom)||(selected&&!inRoom(byId.get(selected))))){inside=null;fit=true}
  $("room-tools").hidden=!inside;
  $("room-title").textContent=inside?"L"+(4-inside.index)+" · "+inside.name:"";
  $("tip").hidden=true;
  $("explode").hidden=!!inside||flat;
  $("plan-fit").hidden=!flat;
  $("stage").classList.toggle("flat",!spatial);
  $("stage").classList.toggle("plan-mode",flat);
  for(const [id,mode] of [["threeD","3d"],["twoD","2d"],["table","table"]]){
    $(id).classList.toggle("active",projection===mode);
    $(id).setAttribute("aria-pressed",String(projection===mode));
  }
  $("plan").hidden=!flat;
  $("list").hidden=spatial;
  document.querySelector(".gesture").textContent=flat?"拖动平移 · 右键查看数据传输":"右键拖动平移 · 右键查看数据传输";
  $("empty").hidden=!!visible.length;
  $("empty").textContent=data.nodes.length?"没有符合筛选条件的对象":"未识别到可展示的架构对象";
  document.querySelectorAll("#legend button").forEach(b=>b.classList.toggle("off",!kinds.has(b.dataset.kind)));
  $("filters").classList.toggle("active",levels.size!==4||kinds.size!==Object.keys(data.kinds).length);
  const previousPage=slice?.page||0;
  slice=activeProject?projects.slice(activeProject,previousPage):mapSlice(visible,inside,spatial,selected,links,previousPage);
  if(projection!=="3d"||selected||inside||trail||activeProject||view!=="overview"||levels.size!==4||kinds.size!==Object.keys(data.kinds).length)journey=null;
  if(journey){
    const ids=new Set(journey.edges.flatMap(e=>[e.source,e.target]));
    const items=visible.filter(n=>ids.has(n.id));
    if(items.length===ids.size)slice={items,page:0,pages:1,total:items.length,projectEdges:journey.edges};
    else journey=null;
  }
  if(activeProject&&!slice.total){
    const own=visible.filter(n=>n.projectId===activeProject);
    slice={...mapSlice(own,null,spatial,null,links,previousPage),projectEdges:[]};
  }
  const pager=$("map-page");
  pager.hidden=!slice.label&&slice.pages===1;
  pager.innerHTML=`<span>${slice.label||"对象"} ${slice.total}</span>${pageControls(icon,slice.page,slice.pages,"map-page")}`;
  if(flat){
    plan.update(data,slice,selected,connected,inside,links,fit);
  }else if(spatial){
    const subset=focus||trail||activeProject||slice.mode==="neighbors";
    const floors=subset&&slice.items.length?new Set(slice.items.map(n=>n.layers[0])):levels;
    const keepCity=projects&&!inside&&visible.length<=96;
    model.update(data,keepCity?visible:slice.items,selected,floors,separated,tones,fit,connected,inside,slice.projectEdges,activeProject,!!journey);
  }else drawTable(slice.items);
  inspect();
}
function wide(event){
  const folded=document.body.classList.toggle("wide");
  $("open-sidebar").hidden=!folded;
  $("expand").setAttribute("aria-expanded",String(!folded));
  if(event&&event.currentTarget!==$("expand")){
    $(folded?"open-sidebar":"close-sidebar").focus({preventScroll:true});
  }
  model?.resize();
}
function filterPop(){
  const check=(active)=>active?icon("check"):"";
  searchPanel.close();
  $("filter-pop").innerHTML=`<button data-layer="-1">全部楼层<span class="grow"></span>${check(levels.size===4)}</button>`+
    data.layers.map((l,i)=>`<button data-multi="${i}">${l}<span class="grow"></span>${check(levels.has(i))}</button>`).join("")+
    '<div class="block" style="padding:0"></div>'+
    availableKinds().map(k=>`<button data-kind="${k}">${dot(k)}${data.kinds[k]}<span class="grow"></span>${check(kinds.has(k))}</button>`).join("");
  $("filter-pop").hidden=false;
}
function memberCaption(){
  const panel=$("details"),caption=panel.querySelector(".headline .grow");
  if(caption)caption.textContent=panel.querySelector(".member-info")?memberTargets.get(classFocus.memberId).label:"";
}
function revealMember(){
  const row=$("details").querySelector(".class-member.matched")?.parentElement;
  if(!row)return;
  const height=Math.min(innerHeight,$("details").parentElement.clientHeight);
  row.scrollIntoView({block:row.offsetHeight>height-64?"start":"nearest"});
}
function toggleMember(button){
  const {classId,inspectMember}=button.dataset,section=$("class-view");
  const closed=Array.from(section.querySelectorAll("details"),el=>!el.open);
  classFocus={...classFocus,classId,memberId:classFocus.memberId===inspectMember?null:inspectMember};
  section.innerHTML=classView.render(byId.get(selected).classes,classFocus);
  memberCaption();
  section.querySelectorAll("details").forEach((el,i)=>el.open=!closed[i]);
  const active=Array.from(section.querySelectorAll(".class-member")).find(el=>el.dataset.inspectMember===inspectMember);
  active.focus({preventScroll:true});
  if(classFocus.memberId)revealMember();
  else active.scrollIntoView({block:"nearest"});
}
function switchClass(classId){
  classFocus={classId,stop:classFocus.stop};
  $("class-view").innerHTML=classView.render(byId.get(selected).classes,classFocus);
  memberCaption();
  $("choose-class").focus({preventScroll:true});
}
$("details").addEventListener("change",evt=>{
  if(evt.target.id==="choose-class")switchClass(evt.target.value);
});
document.addEventListener("click",evt=>{
  const b=evt.target.closest("button");
  if(!evt.target.closest("#filter-pop,#filters,.search-wrap"))closePop();
  if(!b)return;
  const d=b.dataset;
  if("railSource" in d){select(d.railSource);jumpSite(d.site);return}
  if("project" in d&&projects?.has(d.project)){
    if(activeProject===d.project)unselect();else building(d.project);
    return;
  }
  if("mapPick" in d){pickObject(d.mapPick);return}
  if("transfers" in d){transfers.open(selected);return}
  if("read" in d){location.hash=reading.href(Number(d.read));return}
  if("startRead" in d||"stop" in d||"stopSite" in d){
    const stop=Number(d.stop??d.stopSite??0);
    if(quickIndex==null)readStop(stop);
    else{
      const index=quickIndex;
      openMap();
      startReading(index,stop,"stopSite" in d);
    }
    return;
  }
  if("refPage" in d){
    const refs=$("refs");
    refs.innerHTML=tabs(byId.get(selected),Number(d.refPage));
    refs.scrollIntoView({block:"start"});
  }
  if("mapPage" in d){
    if(slice.mode!=="neighbors"){selected=null;view="overview";connected=false;back=[]}
    slice.page=Number(d.mapPage);render(true);
    $("list").scrollTop=0;
  }
  if("impact" in d)openSymbol(d.impact);
  if("impactSite" in d)openSymbol(d.impactSite,d.position);
  if("impactPage" in d)impactView.changePage(b);
  if("visit" in d)enterRoom(Number(d.visit),d.name);
  if("pick" in d){
    if(quickIndex!=null)openMap();
    if(d.flowStep)flowView.focus(byId.get(d.pick),Number(d.flowStep));
    select(d.pick,null,false,{classId:d.classId,memberId:d.memberId});
    if(d.showSource)jumpSite(d.showSource);
  }
  if("layer" in d){closePop();showLevels(Number(d.layer))}
  if("multi" in d){showLevels(Number(d.multi),false);filterPop()}
  if("kind" in d){
    activeProject=null;
    slice=trail=null;back=[];
    if(kinds.has(d.kind))kinds.delete(d.kind);else kinds.add(d.kind);
    if(selected&&!matches(byId.get(selected)))unselect();else render();
    if(b.closest("#filter-pop"))filterPop();
  }
  if("baseId" in d)switchClass(d.baseId);
  if("inspectMember" in d)toggleMember(b);
  if("usePage" in d)classView.changeUsagePage(b,byId.get(selected).classes,classFocus);
  if("caller" in d){
    const target=memberTargets.get(d.caller);
    if(target)select(target.key,null,false,target);
  }
  if("copySite" in d)locations.copy(b);
  if("tab" in d||"jumpSite" in d)jumpSite(d.jumpSite,d.tab);
  if("edge" in d)showPage("edge:"+d.edge);
  if("home" in d)unselect();
  if("back" in d){
    const old=back.pop();
    if(!old&&trail)location.hash=reading.href(trail.index);
    else if(!old || (old[0]&&!byId.has(old[0])))unselect();
    else{
      [selected,view,tab,inside,classFocus,trail]=old;
      const stop=trail?.path.stops[classFocus.stop];
      if(stop?.step&&stop.id===selected)flowView.focus(byId.get(selected),stop.step);
      connected=false;render(true);revealMember();
    }
  }
});
document.addEventListener("keydown",evt=>{
  if(document.querySelector("dialog[open]")||evt.isComposing||evt.defaultPrevented)return;
  if(evt.key==="Escape"&&quickIndex!=null){openMap();return}
  if(evt.key==="Escape"){if(searchPanel.dismiss())return;if(inside&&!selected&&view==="overview")leaveRoom();else unselect()}
  if(!evt.target.matches("input,textarea,select,[contenteditable]")&&
    (evt.key==="/"||(evt.metaKey||evt.ctrlKey)&&evt.key.toLowerCase()==="k")){
    evt.preventDefault();
    if(quickIndex!=null)openMap();
    searchPanel.focus();
  }
});
document.querySelectorAll("[data-icon]").forEach(el=>el.innerHTML=icon(el.dataset.icon));
tool("leave-room","left","返回整栋楼",()=>leaveRoom(true));
tool("filters","filter","筛选",()=>{if($("filter-pop").hidden)filterPop();else closePop()});
tool("table","table","依赖表",()=>chooseView("table"));
tool("twoD","plan","2D 平面",()=>chooseView("2d"));
tool("threeD","cube","3D 模型",()=>chooseView("3d"));
tool("expand","expand","收起或展开详情面板",wide,true);
$("expand").setAttribute("aria-controls","sidebar");
$("expand").setAttribute("aria-expanded","true");
tool("open-sidebar","left","展开侧栏",wide);
tool("explode","layers","分离楼层",()=>{separated=!separated;$("explode").classList.toggle("active",separated);render(true)});
tool("plus","zoom","放大",()=>(projection==="2d"?plan:model).zoom(1.24),true);
tool("minus","minus","缩小",()=>(projection==="2d"?plan:model).zoom(.8),true);
tool("reset","reset","恢复全景",()=>{
  levels=new Set([0,1,2,3]);kinds=new Set(Object.keys(data.kinds));separated=false;inside=slice=trail=activeProject=null;
  $("explode").classList.remove("active");unselect();
  if(projection==="2d")plan.fit();else model?.reset();
},true);
tool("export","export","导出网页",()=>{
  const a=document.createElement("a");a.download="project-map.html";
  const first=projection==="table"?document.documentElement.dataset.mapView:projection;
  const page=original.replace(/data-map-view="[23]d"/,`data-map-view="${first}"`);
  a.href=initial.live?"export/"+first:URL.createObjectURL(new Blob([page],{type:"text/html"}));
  a.click();if(!initial.live)setTimeout(()=>URL.revokeObjectURL(a.href),5000);
});
function status(alive){
  $("mode").textContent=initial.live?(alive?"实时更新":"连接中断"):"离线快照";
  $("mode").classList.toggle("live",initial.live&&alive);
}
// Keep the map mounted while reading. Only a jump to a stop changes its selection.
function openMap(){
  location.hash="map";
  syncPage();
}
function syncPage(){
  const map=$("map-view"),quick=$("quick-view");
  const wasReading=quickIndex!=null;
  quickIndex=reading.question(location.hash,data.guide);
  const readingPage=quickIndex!=null;
  if(readingPage){flowView.collapse();transfers.close();inspector.close()}
  map.hidden=$("quick-link").hidden=$("map-alerts").hidden=readingPage;
  quick.hidden=$("map-link").hidden=!readingPage;
  document.title=data.project+(readingPage?" · 快速了解":" · 项目架构");
  if(readingPage){
    closePop();$("tip").hidden=true;
    $("quick-link").href=reading.href(quickIndex);
    quick.innerHTML=reading.page(data,byId,quickIndex);
    quick.scrollTop=0;
    const active=quick.querySelector('[aria-current="page"]');
    (wasReading&&active?active:quick).focus({preventScroll:true});
    active?.scrollIntoView({block:"nearest"});
    return;
  }
  if(wasReading){
    quick.replaceChildren();
    $("quick-link").focus({preventScroll:true});
  }
  const target=android&&/^#L([1-4])(?:\/(.+))?$/.exec(location.hash);
  if(target){
    const layer=4-Number(target[1]);
    let key;
    try{key=decodeURIComponent(target[2]||"")}catch{key=""}
    const node=byId.get(key);
    levels=new Set(!target[2]||node?.layers[0]===layer?[layer]:[0,1,2,3]);
    kinds=new Set(Object.keys(data.kinds));
    inside=slice=trail=null;
    mapDirty=false;
    unselect();
    if(node?.layers[0]===layer)select(key);
    return;
  }
  if(!mapDirty)return;
  render(true);mapDirty=false;
}
window.addEventListener("hashchange",syncPage);
status(true);index();syncPage();
if(initial.live){
  let etag="";
  const poll=async()=>{
    try{
      const result=await fetch("graph",{headers:etag?{"If-None-Match":etag}:{}});
      if(result.status!==304){
        if(!result.ok)throw Error();
        data=await result.json();etag=result.headers.get("etag");index();syncPage();
      }
      status(true);
    }catch{status(false)}
    setTimeout(poll,1800);
  };
  poll();
}
})();
