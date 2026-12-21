/* Flat architecture map. Layout uses real buttons, with a single SVG for the selected edges. */
function createPlan(host,esc,icon,tones,onPick){
  const world=host.querySelector("#plan-world"),fitButton=document.getElementById("plan-fit");
  let scale=1,x=0,y=0,auto=true,drag=null,previousLayout="";
  const clamp=(v,lo,hi)=>Math.max(lo,Math.min(hi,v));
  function paint(){
    // Keep part of the plan within reach when dragging beyond its edges.
    const w=world.offsetWidth*scale,h=world.offsetHeight*scale;
    x=clamp(x,Math.min(64,w/2)-w,host.clientWidth-Math.min(64,w/2));
    y=clamp(y,Math.min(48,h/2)-h,host.clientHeight-Math.min(48,h/2));
    world.style.transform=`translate(${x}px,${y}px) scale(${scale})`;
    fitButton.textContent=Math.round(scale*100)+"%";
  }
  function fit(){
    if(!host.clientWidth||!world.offsetHeight)return;
    auto=true;
    scale=Math.min(1.22,(host.clientWidth-24)/world.offsetWidth,(host.clientHeight-16)/world.offsetHeight);
    x=(host.clientWidth-world.offsetWidth*scale)/2;
    y=(host.clientHeight-world.offsetHeight*scale)/2;
    paint();
  }
  function zoom(factor,cx=host.clientWidth/2,cy=host.clientHeight/2){
    if(!host.clientWidth)return;
    auto=false;
    const next=clamp(scale*factor,.12,5);
    x=cx+(x-cx)*next/scale;
    y=cy+(y-cy)*next/scale;
    scale=next;paint();
  }
  function reveal(button){
    const frame=host.getBoundingClientRect(),r=button.getBoundingClientRect();
    if(r.left<frame.left||r.right>frame.right||r.top<frame.top||r.bottom>frame.bottom){
      x+=frame.left+frame.width/2-r.left-r.width/2;
      y+=frame.top+frame.height/2-r.top-r.height/2;
      paint();
    }
  }
  fitButton.onclick=fit;
  new ResizeObserver(()=>{
    if(!host.clientWidth)return;
    if(auto)fit();else paint();
  }).observe(host);
  host.addEventListener("wheel",e=>{
    e.preventDefault();
    const r=host.getBoundingClientRect();
    zoom(Math.exp(-clamp(e.deltaY*(e.deltaMode?16:1),-160,160)*.0016),e.clientX-r.left,e.clientY-r.top);
  },{passive:false});
  host.addEventListener("pointerdown",e=>{
    if(e.button===0)drag={id:e.pointerId,cx:e.clientX,cy:e.clientY,x,y};
  });
  host.addEventListener("pointermove",e=>{
    if(!drag||drag.id!==e.pointerId||!(e.buttons&1))return;
    const dx=e.clientX-drag.cx,dy=e.clientY-drag.cy;
    if(!drag.moved&&Math.hypot(dx,dy)<5)return;
    if(!drag.moved){host.setPointerCapture(e.pointerId);host.classList.add("panning")}
    drag.moved=true;auto=false;x=drag.x+dx;y=drag.y+dy;paint();
  });
  host.addEventListener("pointercancel",()=>{drag=null;host.classList.remove("panning")});
  host.addEventListener("pointerup",()=>host.classList.remove("panning"));
  host.addEventListener("click",e=>{
    if(e.detail&&drag?.moved){e.stopPropagation();drag=null;return}
    const line=e.target.closest(".plan-link");
    if(line){
      const key=world.querySelector(".chosen")?.dataset.node||line.dataset.from;
      onPick(line.dataset.from===key?line.dataset.to:line.dataset.from);
      return;
    }
    const button=e.target.closest("button");
    if(!button||button.hasAttribute("data-node")){
      const byKey=!e.detail;
      onPick(button?.dataset.node);
      if(byKey)world.querySelector('[aria-pressed="true"][data-node]')?.focus({preventScroll:true});
    }
  });
  host.addEventListener("focusin",e=>{if(e.target.matches("button:focus-visible"))reveal(e.target)});

  // Distribute whole columns to keep related objects together without interleaving rooms.
  function arrange(rooms,capacity){
    const cols=rooms.map(()=>1);
    for(let spare=capacity-rooms.length;spare>0;spare--){
      const demand=rooms.map((r,i)=>r.nodes.length/cols[i]);
      const peak=Math.max(...demand);
      if(peak<=1)break;
      cols[demand.indexOf(peak)]++;
    }
    // Balance the last row. Ten tables fit better in two rows of five than eight plus two.
    return cols.map((count,i)=>{
      const n=rooms[i].nodes.length;
      return Math.ceil(n/Math.ceil(n/count));
    });
  }
  function nodeLabel(n){
    if(n.api){
      const split=n.name.indexOf(" "),path=n.name.slice(split+1),last=path.lastIndexOf("/");
      const cut=last>0?last:path.length;
      return `<b class="plan-method">${esc(n.name.slice(0,split))}</b><span>${esc(path.slice(0,cut))}</span>${cut<path.length?`<em>${esc(path.slice(cut))}</em>`:""}`;
    }
    const symbol={table:"database",flow:"flow",handle:"interface",framework:"cube"}[n.kind];
    return (symbol?icon(symbol):'<i></i>')+`<span>${esc(n.name)}</span>`;
  }
  function update(data,slice,selected,connect,inside,links,fitNow){
    const items=slice.items,grouped=slice.mode==="rooms";
    const floors=groupFloors(items,new Set(items.map(n=>n.layers[0])),new Set());
    const visible=new Set(items.map(n=>n.id));
    const active=visible.has(selected),edges=new Map(),neighbors=new Set();
    if((active&&connect)||slice.projectEdges){
      const link=links.get(selected);
      for(const e of slice.projectEdges||[...link.deps,...link.used]){
        if(!visible.has(e.source)||!visible.has(e.target)||e.source===e.target)continue;
        const key=JSON.stringify([e.source,e.target]);
        if(!edges.has(key)||e.state==="conflict")edges.set(key,e);
        neighbors.add(e.source===selected?e.target:e.source);
      }
    }
    const width=items.length>72?1310:items.length>24?1130:grouped||items.length>8?1000:880;
    world.style.width=width+"px";
    const cell=n=>{
      const state=!active?"":n.id===selected?"chosen":neighbors.has(n.id)?"related":"dimmed";
      const title=(n.projectName?n.room+" · ":"")+(n.kind==="local"?(n.localId||n.id).slice(6):n.name)+" · "+data.kinds[n.kind];
      return `<button class="plan-cell ${state}" data-node="${esc(n.id)}" title="${esc(title)}"
        aria-pressed="${selected===n.id}" style="--tone:${tones[n.kind]}">${nodeLabel(n)}</button>`;
    };
    const room=(r,i,columns,blockSize)=>{
      const visit=`data-visit="${i}" data-name="${esc(r.name)}" title="进入房间 · ${esc(r.name)}"`;
      if(grouped){
        const group=r.nodes[0],cols=blockSize===1?4:blockSize===2?2:1;
        const preview=group.examples.slice(0,cols===4?8:4);
        const more=group.count-preview.length;
        return `<div class="plan-room plan-cluster">
          <button class="plan-door" ${visit}>${icon("plan")}<strong>${esc(r.name)}</strong><small>${group.count}</small>${icon("right")}</button>
          <div class="plan-cells" style="--cols:${cols}">${preview.map(cell).join("")}</div>
          <button class="plan-more" ${visit}>${more?`另有 ${more} 个对象`:"进入房间"}${icon("right")}</button></div>`;
      }
      const node=r.nodes[0];
      const heading=node.projectName?`<span>${esc(node.projectName)}</span>${esc(node.roomName)}`:esc(r.name);
      const label=`<strong>${heading}</strong><small>${r.nodes.length}</small>`;
      return `<div class="plan-room${node.projectName?" plan-project":""}">
        ${inside?`<div class="plan-door">${label}</div>`:`<button class="plan-door" ${visit}>${label}${icon("right")}</button>`}
        <div class="plan-cells" style="--cols:${columns}">${r.nodes.map(cell).join("")}</div></div>`;
    };
    world.innerHTML=floors.map(({index:i,rooms})=>{
      const capacity=grouped?4:i===0?Math.max(2,Math.floor((width-120)/245)):Math.floor((width-120)/(i===3?144:133));
      const blocks=[];
      for(let start=0;start<rooms.length;start+=capacity){
        const current=rooms.slice(start,start+capacity),cols=arrange(current,capacity);
        const template=cols.map(c=>`minmax(0,${c}fr)`).join(" ");
        blocks.push(`<div class="plan-block" style="grid-template-columns:${template}">${current.map((r,j)=>room(r,i,cols[j],current.length)).join("")}</div>`);
      }
      const count=rooms.reduce((a,r)=>a+(grouped?r.nodes[0].count:r.nodes.length),0);
      return `<div class="plan-floor" data-floor="${i}">
        <button class="plan-label" data-layer="${i}" title="单独显示或恢复楼层"><b>L${4-i}</b>
          <strong>${esc(data.layers[i])}</strong><small>${count} 个对象</small></button>
        <div class="plan-rooms">${blocks.join("")}</div></div>`;
    }).join("");
    const layout=JSON.stringify(items.map(n=>n.id));
    if(auto||fitNow||layout!==previousLayout)fit();
    previousLayout=layout;
    document.getElementById("plan-key").hidden=!edges.size;
    if(edges.size)drawLinks([...edges.values()],selected);
    if(!auto&&active)reveal(world.querySelector(".chosen"));
  }

  function drawLinks(edges,selected){
    const origin=world.getBoundingClientRect(),boxes=new Map();
    for(const b of world.querySelectorAll("[data-node]")){
      const r=b.getBoundingClientRect(),left=(r.left-origin.left)/scale,top=(r.top-origin.top)/scale;
      const w=r.width/scale,h=r.height/scale;
      boxes.set(b.dataset.node,{left,top,right:left+w,bottom:top+h,x:left+w/2,y:top+h/2,name:b.textContent});
    }
    // Choose a free vertical gutter near the endpoints. Include labels to avoid crossing text.
    const obstacles=[...boxes.values()];
    for(const el of world.querySelectorAll(".plan-door strong,.plan-door small,.plan-door svg")){
      const r=el.getBoundingClientRect();
      obstacles.push({left:(r.left-origin.left)/scale,right:(r.right-origin.left)/scale,
        top:(r.top-origin.top)/scale,bottom:(r.bottom-origin.top)/scale});
    }
    function gutter(a,b,from,to){
      const blocked=obstacles.filter(r=>r.top<Math.max(from,to)&&r.bottom>Math.min(from,to))
        .sort((u,v)=>u.left-v.left);
      const mid=(a.x+b.x)/2;
      let left=109,best=109;
      // Merge projected obstacles while considering each remaining opening once.
      for(const r of [...blocked,{left:world.offsetWidth,right:world.offsetWidth}]){
        if(left<=r.left-4){
          const candidate=clamp(mid,left,r.left-4);
          if(Math.abs(candidate-mid)<Math.abs(best-mid))best=candidate;
        }
        left=Math.max(left,r.right+4);
      }
      return best;
    }
    const route=(a,b,outgoing)=>{
      const level=Math.abs(a.y-b.y)<1,down=a.y<b.y,right=a.x<b.x;
      const start=level?a.top:down?a.bottom:a.top,end=level?b.top:down?b.top:b.bottom;
      const offset=outgoing?1.5:-1.5;
      const ay=start+(level||!down?-7:7)+offset,by=end+(level||down?-7:7)+offset;
      if(level&&Math.abs((right?a.right:a.left)-(right?b.left:b.right))<38)
        return `M${right?a.right:a.left} ${a.y+offset}H${right?b.left:b.right}`;
      const mid=Math.abs(ay-by)<1?"":`H${gutter(a,b,ay,by)}V${by}`;
      return `M${a.x+offset*3} ${start}V${ay}${mid}H${b.x+offset*3}V${end}`;
    };
    const colors={out:"#2159dc",in:"#087f85",bad:"#ce3137"};
    const markers=Object.entries(colors).map(([k,color])=>`<marker id="plan-${k}" viewBox="0 0 7 8" refX="7" refY="4" markerWidth="7" markerHeight="8" orient="auto" markerUnits="userSpaceOnUse"><path d="M0 0L7 4 0 8Z" fill="${color}"/></marker>
      <marker id="dot-${k}" viewBox="0 0 6 6" refX="3" refY="3" markerWidth="6" markerHeight="6" markerUnits="userSpaceOnUse"><circle cx="3" cy="3" r="2.6" fill="${color}"/></marker>`);
    const lines=edges.map(e=>{
      const a=boxes.get(e.source),b=boxes.get(e.target);
      const outgoing=selected?e.source===selected:!e.incoming;
      const key=e.state==="conflict"?"bad":outgoing?"out":"in";
      return `<path class="plan-link" data-from="${esc(e.source)}" data-to="${esc(e.target)}"
        d="${route(a,b,outgoing)}" marker-start="url(#dot-${key})" fill="none" stroke="${colors[key]}" stroke-width="2" stroke-linejoin="round" marker-end="url(#plan-${key})">
        <title>${esc(a.name)} → ${esc(b.name)}</title></path>`;
    });
    world.insertAdjacentHTML("beforeend",`<svg class="plan-wires" aria-hidden="true"><defs>${markers.join("")}</defs>${lines.join("")}</svg>`);
  }
  return {update,zoom,fit};
}
