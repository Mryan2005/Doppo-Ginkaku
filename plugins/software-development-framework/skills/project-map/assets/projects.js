/* Project selection shows only verified boundary edges. Node selection keeps the normal map. */
function createProjectView(data,nodes,esc,icon){
  if(!data.projects)return null;
  const groups=new Map(data.projects.map(p=>[p.id,{...p,count:0,edges:[]}]));
  const pairs=new Map();
  for(const n of nodes.values())groups.get(n.projectId).count++;
  for(const e of data.edges){
    if(!e.crossProject)continue;
    const key=JSON.stringify([e.source,e.target]);
    if(pairs.has(key))continue;
    pairs.set(key,e);
    for(const id of [e.source,e.target])groups.get(nodes.get(id).projectId).edges.push(e);
  }
  function slice(id,page){
    const group=groups.get(id),total=group.edges.length,size=12;
    const pages=Math.max(1,Math.ceil(total/size));
    page=Math.min(pages-1,page);
    const edges=group.edges.slice(page*size,(page+1)*size).map(e=>({...e,incoming:nodes.get(e.target).projectId===id}));
    const ids=new Set(edges.flatMap(e=>[e.source,e.target]));
    const items=Array.from(ids,key=>nodes.get(key));
    return {items,page,pages,total,mode:"projects",label:"跨项目关联",projectId:id,projectEdges:edges};
  }
  function route(edge,id){
    const a=nodes.get(edge.source),b=nodes.get(edge.target);
    const point=n=>`<button data-map-pick="${esc(n.id)}"><small>${esc(n.projectName)}</small><b>${esc(n.name)}</b></button>`;
    return `<div class="project-route ${a.projectId===id?"out":"in"}">
      <div>${point(a)}${icon("arrow")}${point(b)}</div>
      <small>${esc(edge.label)} · ${esc(edge.file)}:${edge.line}</small></div>`;
  }
  function overview(active,current){
    const rows=Array.from(groups.values(),g=>
      `<button data-project="${g.id}" ${g.count?"":"disabled"} aria-pressed="${g.id===active}">
        ${icon("cube")}<b>${esc(g.name)}</b><small title="${esc(g.languages?.join(" / "))}">${esc(g.languages?.join(" / "))}</small><small>${g.count} 个对象</small><span>${g.edges.length} 条</span></button>`);
    return `<section class="project-groups">
      <h2 class="row">跨项目关联<span class="grow"></span>${active?'<button data-home>查看全部</button>':`<small>${pairs.size} 条</small>`}</h2>
      ${rows.join("")}
      ${active?current.projectEdges.map(e=>route(e,active)).join(""):""}
      </section>`;
  }
  function detail(n,link){
    const edges=[...link.used,...link.deps].filter(e=>e.crossProject);
    if(!edges.length)return "";
    return `<section class="project-groups"><h2>跨项目关联 <small>${edges.length}</small></h2>
        ${edges.slice(0,4).map(e=>route(e,n.projectId)).join("")}
        ${edges.length>4?"<small>全部位置见下方「相关代码」</small>":""}</section>`;
  }
  return {count:pairs.size,route,overview,detail,slice,has:id=>groups.has(id)};
}
