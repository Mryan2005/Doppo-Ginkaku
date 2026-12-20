/* Reading order is editorial. Only real project evidence creates link geometry. */
function createReadingView(esc,icon){
  function card(path,index){
    return `<button class="read-card" data-read="${index}">
      <i>${String(index+1).padStart(2,"0")}</i><span><b>${esc(path.question)}</b>
      <small>${path.stops.length} 个阅读点 · 从「${esc(path.stops[0].title)}」开始</small></span>${icon("right")}</button>`;
  }

  function intro(guide){
    if(!guide)return "";
    const paths=guide.paths;
    return `<section class="read-intro"><p>${esc(guide.summary)}</p>
      <h2 class="row">${icon("book")} 从问题读代码</h2>
      ${paths.slice(0,4).map(card).join("")}
      ${paths.length>4?`<details><summary>更多问题 · ${paths.length-4}</summary>${paths.slice(4).map((p,i)=>card(p,i+4)).join("")}</details>`:""}</section>`;
  }

  function open(path,byId){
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
    return {path,ids};
  }

  function route({path,ids},byId){
    const stops=path.stops.map((s,i)=>{
      const name=s.step?s.title+" · "+byId.get(s.id).evidence[s.step-1].title:s.title;
      const site=s.file&&s.line?s.file.split("/").pop()+(s.line?" · L"+s.line:""):"";
      return `<li><button data-stop="${i}"><i>${i+1}</i><span>
        <b>${esc(name)}</b><span>${esc(s.why)}</span>
        </span>${icon("right")}</button>
        ${site?`<button class="stop-site" data-stop-site="${i}" title="定位代码 · ${esc(s.file)}">${icon("file")}${esc(site)}</button>`:""}</li>`;
    });
    return `<div class="row read-nav"><button data-end-read>${icon("left")} 项目全貌</button>
      <span class="grow"></span>聚焦 ${ids.size} 个对象</div>
      <h1 class="overview-title">${esc(path.question)}</h1>
      <p class="read-answer">${esc(path.answer)}</p>
      <h2 class="row">${icon("book")} 建议阅读顺序</h2>
      <ol class="read-stops">${stops.join("")}</ol>`;
  }

  function nav({path},index){
    const n=path.stops.length;
    return `<div class="read-nav row"><button data-read-home>${icon("book")} 阅读路线</button><span class="grow"></span>
      ${index!=null?`<button data-stop="${index-1}" ${index===0?"disabled":""}>${icon("left")}上一处</button>
      ${index+1} / ${n}<button data-stop="${index+1}" ${index===n-1?"disabled":""}>下一处${icon("right")}</button>`:
      `<button data-end-read>项目全貌</button>`}</div>`;
  }
  return {intro,open,route,nav,card};
}

/* A dense map first presents room totals. Open a room to page through its real objects.
   Neither these groups nor the pages are added to the project graph. */
function mapSlice(visible,inside,is3d,selected,links,page){
  const dense=visible.length>96;
  let rows=visible,size=96,label="",mode="items",anchor=selected;
  if(inside){
    rows=visible.filter(n=>n.layers[0]===inside.index&&n.room===inside.name);
    size=dense?24:96;
  }else if(is3d&&dense&&selected){
    const {used,deps}=links.get(selected);
    const ids=new Set([...used.map(e=>e.source),...deps.map(e=>e.target)]);
    rows=visible.filter(n=>n.id!==selected&&ids.has(n.id));
    size=20;label="直接关联";mode="neighbors";anchor=null;
  }else if(is3d&&dense){
    const groups=new Map();
    for(const n of visible){
      const key=n.layers[0]+":"+n.room;
      if(!groups.has(key))groups.set(key,{id:"room:"+key,room:n.room,kind:n.kind,layers:n.layers,declarations:[],count:0});
      groups.get(key).count++;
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
