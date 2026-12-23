/* Step numbers are one-based and local to a flow. No package edges enter this layout. */
function layoutFlow(steps){
  const nodes=steps.map((s,i)=>({step:s,id:i+1,rank:0,split:s.next.length>1}));
  // Ignore loop returns for ranking. Iterative DFS also handles a long linear trace.
  const stack=[{n:nodes[0],index:0}],order=[],edges=[];
  nodes[0].active=true;
  while(stack.length){
    const frame=stack.at(-1),a=frame.n,path=a.step.next[frame.index++];
    if(!path){
      a.active=false;a.done=true;order.push(a);stack.pop();continue;
    }
    const b=nodes[path.to-1];
    edges.push({a,b,label:path.label,loop:!!b.active});
    if(!b.active)b.incoming=(b.incoming||0)+1;
    if(!b.active&&!b.done){b.active=true;stack.push({n:b,index:0})}
  }
  const rows=[];
  for(const a of order.reverse()){
    a.done=false;
    (rows[a.rank]??=[]).push(a);
    for(const path of a.step.next){
      const b=nodes[path.to-1];
      if(b.done)b.rank=Math.max(b.rank,a.rank+1);
    }
  }
  const columns=rows.reduce((n,row)=>Math.max(n,row.length),1);
  const pitch=178,base=pitch*columns+20;
  let top=20,width=base,offset=0;
  for(const row of rows){
    row.sort((a,b)=>a.id-b.id);
    const height=row.some(n=>n.split)?82:46;
    for(const [i,n] of row.entries()){
      n.x=base/2+pitch*(i-(row.length-1)/2);n.y=top+height/2;
      n.w=n.split?168:154;n.h=n.split?82:46;
      n.top=n.y-n.h/2;n.bottom=n.y+n.h/2;
      n.first=i===0;n.last=i===row.length-1;
      n.rail=top+height+16;
    }
    top+=height+(row.some(n=>n.step.next.some(p=>p.label))?54:32);
  }
  const height=rows.at(-1).reduce((bottom,n)=>Math.max(bottom,n.bottom),0)+22;
  for(const edge of edges){
    const {a,b,loop}=edge;
    if(!loop&&b.rank===a.rank+1)continue;
    edge.left=b.first&&!b.last;
    if(edge.left)offset+=64;
    width+=64;
  }
  for(const node of nodes)node.x+=offset;
  let left=offset,right=offset+base;
  for(const edge of edges){
    const {a,b,loop}=edge;
    const x=a.x,y=a.bottom,t=b.x,z=b.top;
    if(!loop&&b.rank===a.rank+1){
      const mid=a.rail;
      edge.path=`M${x} ${y} V${mid} H${t} V${z-2}`;
      const shared=b.incoming>1&&x!==t;
      edge.lx=shared?(x+t)/2:t;edge.ly=shared?mid:z-19;
    }else{
      // Longer links travel in an outside lane so they never cross intervening nodes.
      const lane=edge.left?(left-=64)+32:(right+=64)-32;
      const sign=edge.left?-1:1,side=edge.left?"first":"last";
      const start=a[side]?`M${x+sign*a.w/2} ${a.y}`:`M${x} ${y} V${a.rail}`;
      const end=b[side]&&a!==b?`V${b.y} H${t+sign*(b.w/2+2)}`:`V${z-15} H${t} V${z-2}`;
      edge.path=`${start} H${lane} ${end}`;
      edge.lx=lane;edge.ly=a===b?a.y-14:(a.y+b.y)/2;
    }
  }
  return {nodes,edges,width,height};
}

function flowOverview(steps,groups){
  const owner=[];
  groups.forEach((group,i)=>group.forEach(id=>owner[id]=i+1));
  const stages=groups.map(members=>{
    const first=steps[members[0]-1],last=steps[members.at(-1)-1];
    const title=members.length>1&&!last.next.length?first.title+" · "+last.title:first.title;
    return {...last,title,members,role:members.map(id=>steps[id-1].title).join(" → "),
      next:last.next.map(edge=>({...edge,to:owner[edge.to]}))};
  });
  return {stages,owner};
}

function createFlowView(esc,icon){
  const dialog=document.getElementById("flow-dialog"),positions=new WeakMap();
  let slot,chart,viewport,board,graph,selected,scale,flow,objects,overview,steps;
  const shorten=(s,limit)=>Array.from(s).length>limit?Array.from(s).slice(0,limit-1).join("")+"…":s;
  const observer=new ResizeObserver(()=>fit());

  function draw(){
    const lines=graph.edges.map(({a,b,path,loop,label,lx,ly})=>{
      const tag=label?`<g transform="translate(${lx},${ly})"><rect x="-27" y="-10" width="54" height="20" rx="6"/>
        <text y="4" text-anchor="middle">${esc(shorten(label,4))}</text><title>${esc(label)}</title></g>`:"";
      return `<g class="flow-edge${loop?" loop":""}" data-from="${a.id}" data-to="${b.id}"><path d="${path}"/>${tag}</g>`;
    }).join("");
    const buttons=graph.nodes.map(n=>{
      const {step:s,id}=n;
      const kind=n.split?"decision":!s.next.length?s.outcome||"end":id===1?"begin":"action";
      const mark={begin:"arrow",success:"check",failure:"close",end:"minus"}[kind];
      const style=`left:${n.x-n.w/2}px;top:${n.top}px;width:${n.w}px;height:${n.h}px`;
      return `<button data-step="${id}" class="flow-node ${kind}" style="${style}" aria-label="步骤 ${id}　${esc(s.title)}" title="${esc(s.role)}">
        ${n.split?"":`<i>${mark?icon(mark):String(id).padStart(2,"0")}</i>`}
        <span>${esc(shorten(s.title,n.split?8:16))}</span></button>`;
    });
    return `<div class="flow-space"><div class="flow-board" style="width:${graph.width}px;height:${graph.height}px">
      <svg aria-hidden="true" width="${graph.width}" height="${graph.height}">
        <defs><marker id="flow-tip" markerWidth="7" markerHeight="7" refX="6" refY="3.5" orient="auto" markerUnits="userSpaceOnUse">
          <path d="M0 0 7 3.5 0 7Z" fill="#6581a7"/></marker></defs>${lines}
      </svg>${buttons.join("")}</div></div>`;
  }

  function fit(){
    if(!chart||!viewport.clientWidth)return;
    const max=(viewport.clientWidth-4)/graph.width;
    const ratio=scale??(dialog.open?Math.max(.72,Math.min(1.65,max,(viewport.clientHeight-4)/graph.height)):Math.max(.82,Math.min(1.06,max)));
    board.style.transform=`scale(${ratio})`;
    board.parentElement.style.width=Math.ceil(graph.width*ratio)+"px";
    board.parentElement.style.height=Math.ceil(graph.height*ratio)+"px";
    chart.querySelector("[data-zoom=fit]").textContent=Math.round(ratio*100)+"%";
    return ratio;
  }

  function choose(id,scroll=false){
    selected=id;
    const step=steps[id-1],members=step.members;
    const previous=positions.get(flow);
    const original=members?(members.includes(previous?.original)?previous.original:members[0]):id;
    positions.set(flow,{original,general:!!members});
    for(const b of board.querySelectorAll("[data-step]"))b.setAttribute("aria-pressed",Number(b.dataset.step)===id);
    for(const edge of board.querySelectorAll(".flow-edge")){
      edge.classList.toggle("current",Number(edge.dataset.from)===id);
    }
    const choices=step.next.map(({to,label})=>`<button data-go-step="${to}">${label?`<b>${esc(label)}</b>`:""}${icon("arrow")}${esc(steps[to-1].title)}</button>`);
    const details=members?stageInfo(step,id):stepInfo(step,id);
    chart.querySelector(".flow-info").innerHTML=details+
      (choices.length?`<div class="flow-options">${choices.join("")}</div>`:"");
    if(scroll){
      const current=board.querySelector('[aria-pressed="true"]');
      current.focus({preventScroll:true});current.scrollIntoView({block:"nearest",inline:"nearest"});
    }
  }

  function stageInfo(step,id){
    const list=step.members.map(n=>`<button data-detail-step="${n}"><b>${n}</b>${esc(flow.evidence[n-1].title)}${icon("right")}</button>`);
    return `<div class="row"><b>阶段 ${id} / ${steps.length} · ${list.length} 个步骤</b></div>
      <strong>${esc(step.title)}</strong><div class="flow-members">${list.join("")}</div>`;
  }

  function stepInfo(step,id){
    const links=step.links.map(key=>`<button data-pick="${esc(key)}">${esc(objects.get(key).name)}${icon("right")}</button>`);
    const site=esc(step.file+":"+step.line);
    return `<div class="row"><b>步骤 ${id} / ${steps.length}</b>
      <span class="grow"></span><button class="flow-site" title="定位 ${site}" data-jump-site="${site}">${icon("file")}${esc(step.file.split("/").pop())} · L${step.line}</button></div>
      <strong>${esc(step.title)}</strong>${step.title!==step.role?`<p>${esc(step.role)}</p>`:""}
      ${links.length?`<div class="flow-targets">${links.join("")}</div>`:""}`;
  }

  function display(general,original){
    steps=general?overview.stages:flow.evidence;
    graph=layoutFlow(steps);scale=null;
    for(const button of chart.querySelectorAll("[data-flow-mode]")){
      const active=(button.dataset.flowMode==="general")===general;
      button.setAttribute("aria-pressed",active);
    }
    chart.querySelector("[data-mermaid]").textContent="复制 Mermaid";
    chart.querySelector(".flow-source").hidden=true;
    viewport.innerHTML=draw();
    board=viewport.querySelector(".flow-board");
    choose(general?overview.owner[original]:original);
    const ratio=fit(),current=graph.nodes[selected-1];
    if(ratio){
      viewport.scrollTop=current.y*ratio-viewport.clientHeight/2;
      viewport.scrollLeft=current.x*ratio-viewport.clientWidth/2;
    }
  }

  function resize(open){
    scale=null;
    if(open){
      dialog.append(chart);dialog.showModal();chart.querySelector("[data-close-flow]").focus();
    }else{
      dialog.close();slot.append(chart);chart.querySelector("[data-expand-flow]").focus({preventScroll:true});
    }
    fit();
    choose(selected,true);
  }
  dialog.oncancel=event=>{event.preventDefault();resize(false)};

  function bind(panel,node,byId){
    observer.disconnect();
    if(dialog.open)dialog.close();
    dialog.replaceChildren();
    slot=panel.querySelector("#flow-slot");chart=null;
    if(!slot){flow=graph=board=viewport=objects=steps=overview=null;return}
    flow=node;objects=byId;overview=flowOverview(node.evidence,node.diagrams?.groups??node.evidence.map((_,i)=>[i+1]));
    chart=document.createElement("section");
    chart.className="flow-chart";
    chart.innerHTML=`<div class="row flow-head"><h2 class="row">${icon("flow")}<span>业务流程图</span><strong>${esc(node.name)}</strong></h2>
      <span class="grow"></span><button data-expand-flow>${icon("expand")}放大查看</button>
      <div class="row flow-tools"><button data-zoom="out" aria-label="缩小流程图">${icon("minus")}</button>
        <button data-zoom="fit" title="适应窗口" aria-label="适应窗口"></button><button data-zoom="in" aria-label="放大流程图">${icon("zoom")}</button>
        <button data-close-flow aria-label="关闭流程图">${icon("close")}</button></div></div>
      <div class="flow-modes" role="group" aria-label="流程层级">
        <button data-flow-mode="general">泛流程图 · ${overview.stages.length} 阶段</button>
        <button data-flow-mode="detail">细节流程图 · ${flow.evidence.length} 步</button>
        <button data-mermaid ${node.diagrams?"":"hidden disabled"}>复制 Mermaid</button>
      </div>
      <textarea class="flow-source" hidden readonly aria-label="Mermaid Markdown"></textarea>
      <div class="flow-body"><p class="flow-summary">${esc(node.summary)}</p>
        <div class="flow-viewport" role="group" aria-label="${esc(node.name)}流程图"></div>
        <div class="flow-info" aria-live="polite"></div></div>`;
    slot.append(chart);
    viewport=chart.querySelector(".flow-viewport");
    const saved=positions.get(flow);
    display(saved?.general??(flow.evidence.length>8&&overview.stages.length<flow.evidence.length),saved?.original||1);
    observer.observe(viewport);
    chart.onclick=async event=>{
      const b=event.target.closest("button");
      if(!b)return;
      const d=b.dataset;
      if("mermaid" in d){
        const activeSteps=steps,source=flow.diagrams[steps===flow.evidence?"detail":"general"];
        const field=chart.querySelector(".flow-source");
        try{
          await navigator.clipboard.writeText(source);
          if(field.isConnected&&steps===activeSteps)b.textContent="已复制";
        }catch{
          if(!field.isConnected||steps!==activeSteps)return;
          field.value=source;field.hidden=false;field.select();
        }
        return;
      }
      if(d.flowMode)display(d.flowMode==="general",positions.get(flow).original);
      if(d.detailStep){display(false,Number(d.detailStep));board.querySelector('[aria-pressed="true"]').focus({preventScroll:true})}
      if(d.step)choose(Number(d.step));
      if(d.goStep)choose(Number(d.goStep),true);
      if("expandFlow" in d)resize(true);
      if("closeFlow" in d||dialog.open&&(d.jumpSite||d.pick))resize(false);
      if(d.zoom){
        scale=d.zoom==="fit"?null:Math.max(.5,Math.min(2.5,fit()*(d.zoom==="in"?1.2:1/1.2)));
        fit();choose(selected,true);
      }
    };
  }
  return {bind,focus:(node,step)=>positions.set(node,{original:step,general:false}),collapse:()=>{if(dialog.open)resize(false)}};
}
