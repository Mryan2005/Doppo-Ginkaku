/* Reading order is editorial. Only real project evidence creates link geometry. */
function createReadingView(esc,icon,tones){
  // Hash links work when the exported HTML is opened directly from disk.
  const href=i=>i?"#quick-start/"+(i+1):"#quick-start";
  function question(hash,guide){
    const match=/^#quick-start(?:\/(\d+))?$/.exec(hash);
    if(!match)return null;
    const i=Number(match[1])-1;
    return guide?.paths[i]?i:0;
  }
  function card(path,i,active){
    return `<a class="read-card" href="${href(i)}" ${i===active?'aria-current="page"':""}>
      <i>${String(i+1).padStart(2,"0")}</i><span><b>${esc(path.question)}</b>
      <small title="从「${esc(path.stops[0].title)}」开始">${path.stops.length} 个阅读点 · ${esc(path.stops[0].title)}</small></span>${icon("right")}</a>`;
  }
  function layers(data){
    const counts=data.layers.map(()=>0);
    for(const n of data.nodes)counts[n.layers[0]]++;
    const labels=["接口","业务流程","数据表","包"];
    const icons=["interface","flow","table","cube"];
    const colors=[tones.api,tones.flow,tones.table,tones.framework];
    return `<div class="quick-floors">${counts.map((count,i)=>`<div style="--tone:${colors[i]}">
      <span>${icon(icons[i])}${labels[i]}</span><b>${count}</b></div>`).join("")}</div>`;
  }
  function page(data,byId,i){
    const guide=data.guide;
    const summary=guide?.summary||"当前快照没有与源码匹配的阅读路线。可以先查看已识别的项目入口和数据。";
    const content=guide?`<div class="quick-columns">
      <section class="questions" aria-label="从问题读代码">
        <h2 class="row">${icon("book")}从问题读代码</h2>
        ${guide.paths.map((path,j)=>card(path,j,i)).join("")}
      </section>
      ${route(guide.paths[i],byId)}
    </div>`:preview(data);
    return `<div class="quick-inner">
      <div class="read-intro"><div><h1>快速了解</h1><p>${esc(summary)}</p></div>${layers(data)}</div>
      ${content}</div>`;
  }
  function preview(data){
    const groups=data.layers.map((name,i)=>{
      const nodes=data.nodes.filter(n=>n.layers[0]===i);
      if(!nodes.length)return "";
      return `<section><h2>${esc(name)} · ${nodes.length}</h2>${nodes.slice(0,6).map(n=>
        `<button data-pick="${esc(n.id)}"><span>${esc(n.name)}</span>${icon("right")}</button>`).join("")}</section>`;
    });
    return `<div class="quick-preview">${groups.join("")||"<p>未识别到可展示的架构对象。</p>"}</div>`;
  }

  function open(path,byId,index){
    const ids=new Set(),files=new Set();
    for(const s of path.stops){
      ids.add(s.id);
      const n=byId.get(s.id);
      if(s.file)files.add(s.file);
      if(n.kind==="flow"){
        const sites=s.step?[n.evidence[s.step-1]]:n.evidence;
        for(const site of sites)for(const key of site.links)ids.add(key);
      }
    }
    for(const n of byId.values())if(n.files?.some(f=>files.has(f)))ids.add(n.id);
    return {path,ids,index};
  }

  function route(path,byId){
    const stops=path.stops.map((s,i)=>{
      const name=s.step?s.title+" · "+byId.get(s.id).evidence[s.step-1].title:s.title;
      const site=s.file&&s.line?s.file.split("/").pop()+":"+s.line:"";
      return `<li><button data-stop="${i}"><i>${i+1}</i><span>
        <b>${esc(name)}</b><span>${esc(s.why)}</span>
        </span></button>
        ${site?`<button class="stop-site" data-stop-site="${i}" title="定位代码 · ${esc(s.file)}:${s.line}">${icon("file")}${esc(site)}</button>`:""}</li>`;
    });
    return `<article class="quick-route">
      <div class="row route-heading"><h2>${esc(path.question)}</h2>
        <button class="primary" data-start-read>${icon("cube")}在地图中查看</button></div>
      <p class="read-answer">${esc(path.answer)}</p>
      <h3>建议阅读顺序</h3>
      <ol class="read-stops">${stops.join("")}</ol></article>`;
  }

  function nav({path,index},stop){
    const n=path.stops.length;
    return `<div class="read-nav row"><a data-read-home href="${href(index)}">${icon("book")} 阅读路线</a><span class="grow"></span>
      ${stop!=null?`<button data-stop="${stop-1}" ${stop===0?"disabled":""}>${icon("left")}上一处</button>
      ${stop+1} / ${n}<button data-stop="${stop+1}" ${stop===n-1?"disabled":""}>下一处${icon("right")}</button>`:
      `<button data-home>项目全貌</button>`}</div>`;
  }
  return {question,href,page,open,nav};
}

/* A dense map first presents room totals. Open a room to page through its real objects.
   Neither these groups nor the pages are added to the project graph. */
function mapSlice(visible,inside,spatial,selected,links,page){
  const dense=visible.length>96;
  let rows=visible,size=96,label="",mode="items",anchor=selected;
  if(inside){
    rows=visible.filter(n=>n.layers[0]===inside.index&&n.room===inside.name);
    size=dense?24:96;
  }else if(spatial&&dense&&selected){
    const {used,deps}=links.get(selected);
    const ids=new Set([...used.map(e=>e.source),...deps.map(e=>e.target)]);
    rows=visible.filter(n=>n.id!==selected&&ids.has(n.id));
    const remote=new Set([...used,...deps].filter(e=>e.crossProject).flatMap(e=>[e.source,e.target]));
    if(remote.size)rows.sort((a,b)=>Number(remote.has(b.id))-Number(remote.has(a.id)));
    size=20;label="直接关联";mode="neighbors";anchor=null;
  }else if(spatial&&dense){
    const groups=new Map();
    for(const n of visible){
      const key=n.layers[0]+":"+n.room;
      if(!groups.has(key))groups.set(key,{id:"room:"+key,room:n.room,projectId:n.projectId,projectName:n.projectName,roomName:n.roomName,kind:n.kind,layers:n.layers,declarations:[],count:0,examples:[]});
      const room=groups.get(key);
      room.count++;
      if(room.examples.length<8&&!room.examples.some(item=>item.name===n.name))room.examples.push(n);
    }
    rows=Array.from(groups.values());
    for(const group of rows)group.name=group.count+" 个对象";
    size=16;label="房间";mode="rooms";
  }
  if(anchor)page=Math.floor(Math.max(0,rows.findIndex(n=>n.id===anchor))/size);
  const total=rows.length,pages=Math.max(1,Math.ceil(total/size));
  page=Math.max(0,Math.min(pages-1,page));
  const items=rows.slice(page*size,(page+1)*size);
  if(mode==="neighbors")items.unshift(visible.find(n=>n.id===selected));
  return {items,page,pages,total,mode,label};
}

function pageControls(icon,page,pages,action){
  if(pages<2)return "";
  return `<button data-${action}="${page-1}" aria-label="上一页" ${page===0?"disabled":""}>${icon("left")}</button>
      <span>${page+1} / ${pages}</span>
      <button data-${action}="${page+1}" aria-label="下一页" ${page===pages-1?"disabled":""}>${icon("right")}</button>`;
}
