/* Four architectural levels share one set of reusable meshes. No network or model calls. */
function createModel(host, onPick, onLevel, onRoom, onBuilding) {
  const T = THREE, renderer = new T.WebGLRenderer({antialias:true, alpha:true});
  const scene = new T.Scene(), camera = new T.OrthographicCamera(-1,1,1,-1,.01,2000);
  const controls = new T.OrbitControls(camera, renderer.domElement);
  const cutter = new T.Raycaster(), probe = new T.Vector2(), v = new T.Vector3();
  const badges = document.getElementById("badges"), tip = document.getElementById("tip");

  let sceneRoot, pickBoxes, items, arrows, doors, placements, labelRows = [], bounds = 1;
  let autoFrame = true, ready = false, frame = null, pointerStart, draw;

  let city,buildings=[],signs=[],trip=null,zoomed=null;
  function focusProject(id){
    const b=city?.blocks.find(b=>b.id===id);
    if(!b)return;
    renderer.domElement.dataset.focus=id;zoomed=id;autoFrame=false;
    controls.target.set(b.x,b.y,b.z);
    camera.position.copy(controls.target).add(new T.Vector3(15,19,64));
    camera.zoom=Math.min(controls.maxZoom,(camera.right-camera.left)/(b.plan.w+10),
      (camera.top-camera.bottom)/(-2*b.plan.bottom+13));
    camera.updateProjectionMatrix();controls.update();schedule();
  }
  function runTrain(now){
    const {paths,train,start}=trip;
    const t=Math.max(0,now-start)/2300;
    const i=Math.min(paths.length-1,Math.floor(t)),u=Math.min(1,t-i);
    train.position.copy(paths[i].getPointAt(u));
    train.quaternion.setFromUnitVectors(new T.Vector3(1,0,0),paths[i].getTangentAt(u));
    if(t<paths.length)schedule();
    else {trip=null;renderer.domElement.dataset.train="false"}
  }
  host.append(renderer.domElement);
  renderer.setPixelRatio(Math.min(2,Math.max(devicePixelRatio||1,1.5)));
  const sun = new T.DirectionalLight(0xfff9ef,2.32);
  sun.position.set(-5,14,8);
  const fill = new T.DirectionalLight(0xddeaff,.82);
  fill.position.set(-6,4,-2);
  scene.add(new T.HemisphereLight(0xf1f7ff,0xc6d5e6,1.52),sun,fill);
  controls.minZoom = .18;
  controls.maxZoom = 15;
  const unitY = new T.Vector3(0,1,0);
  function paint(now){
    frame = null;
    if (!ready || !host.clientHeight) return;
    if(trip)runTrain(now);
    renderer.render(scene,camera);
    for(const {el,point} of signs){
      const pos=v.copy(point).project(camera);
      el.style.left=(1+pos.x)*host.clientWidth/2+"px";
      el.style.top=(1-pos.y)*host.clientHeight/2+"px";
      el.hidden=Math.abs(pos.x)>.96||Math.abs(pos.y)>.97;
    }
    const h=host.clientHeight;
    let prev=-100;
    for(const entry of labelRows){
      const y = Math.round((1-v.set(0,entry.y,0).project(camera).y)*h/2);
      const top = Math.max(prev+39,Math.min(h-30,Math.max(y,22)));
      entry.el.style.top = top+"px";
      entry.el.hidden = top > h-10;
      prev=top;
    }
  }
  function schedule(){if(frame===null)frame=requestAnimationFrame(paint)}
  controls.addEventListener("change",schedule);
  controls.addEventListener("start",()=>{autoFrame=false});
  function size(){
    const w=host.clientWidth,h=host.clientHeight;
    if(!w || !h || !draw)return;
    renderer.setSize(w,h,false);
    const unit = Math.max(draw.width/(w*(w>650?.84:.89)),draw.height/(h*.91))/2;
    camera.left=-unit*w; camera.right=unit*w;
    camera.top=unit*h; camera.bottom=-unit*h;
    camera.updateProjectionMatrix();
    schedule();
  }
  function reset(){
    renderer.domElement.dataset.focus="";zoomed=null;
    const shift = city?0:draw.inside?0:host.clientWidth>650? -draw.width*.053:-draw.width*.018;
    controls.target.set(shift,draw.inside?-.3:.38,0);
    if(city)camera.position.set(12,21,64);else camera.position.set(shift+(draw.inside?22:19),draw.inside?36:15,64);
    camera.zoom=1;
    camera.updateProjectionMatrix();
    controls.update(); autoFrame=true; size();
  }
  new ResizeObserver(size).observe(host);

  function hit(evt,boxesOnly=false) {
    const r=host.getBoundingClientRect();
    probe.set((evt.clientX-r.left)/r.width*2-1,1-(evt.clientY-r.top)/r.height*2);
    cutter.setFromCamera(probe,camera);
    const found=cutter.intersectObjects(boxesOnly?pickBoxes:[...pickBoxes,...arrows,...doors],false)[0];
    if(!found)return boxesOnly?null:cutter.intersectObjects(buildings,false)[0]?.object.userData;
    return found.object.isInstancedMesh?found.object.userData.items[found.instanceId]:found.object.userData;
  }
  host.addEventListener("pointerdown",e=>{pointerStart=[e.clientX,e.clientY];tip.hidden=true});
  host.addEventListener("pointerup",e=>{
    if(!ready || e.button!==0 || !pointerStart || Math.hypot(e.clientX-pointerStart[0],e.clientY-pointerStart[1])>5)return;
    const item=hit(e);
    if(item?.building)onBuilding(item.building);
    else if(item?.room)onRoom(item.index,item.room);
    else onPick(item?.id || null,item?.edge);
    pointerStart=null;
  });
  host.addEventListener("dblclick",e=>{
    if(!ready||!city)return;
    hit(e);
    focusProject(cutter.intersectObjects(buildings,false)[0]?.object.userData.building);
  });
  host.addEventListener("pointermove", e=>{
    if(e.buttons || !ready || e.pointerType!=="mouse")return;
    const item=hit(e);
    host.style.cursor=item?"pointer":"grab";
    tip.hidden=!item;
    if(item){
      tip.textContent=item.label;
      const rect=host.parentElement.getBoundingClientRect();
      tip.style.left=Math.max(4, Math.min(e.clientX-rect.left+14,rect.width-tip.offsetWidth-6))+"px";
      tip.style.top=Math.min(e.clientY-rect.top+18,rect.height-tip.offsetHeight-4)+"px";
    }
  });
  host.addEventListener("pointerleave",()=>{tip.hidden=true});
  const materials = {
    solid:new T.MeshStandardMaterial({roughness:.63,metalness:.08}),
    pipe:new T.MeshStandardMaterial({roughness:.44,metalness:.32}),
    light:new T.MeshBasicMaterial(),
    ghost:new T.MeshStandardMaterial({transparent:true,opacity:.15,depthWrite:false,roughness:.7,metalness:.02})
  };
  const shape = {
    slab:new T.BoxGeometry(1,1,1),
    leaf:new T.RoundedBoxGeometry(1,1,1,2,.495),
    cushion:new T.RoundedBoxGeometry(1,1,1,1,.138),
    column:new T.CylinderGeometry(1,1,1,26),
    bar:new T.CylinderGeometry(1,1,1,10),
    case:new T.RoundedBoxGeometry(3.04,1.52,1.46,2,.115),
    panel:new T.PlaneGeometry(2.91,1.4),
    pad:new T.PlaneGeometry(1,1)
  };
  const casing = new T.Object3D();
  function instance(parent,type,material,rows){
    if(!rows.length)return;
    const mesh = new T.InstancedMesh(shape[type],materials[material],rows.length);
    rows.forEach(([x,y,z,sx,sy,sz,color,q],i)=>{
      casing.position.set(x,y,z);
      casing.scale.set(sx,sy,sz);
      if(q)casing.quaternion.copy(q);else casing.quaternion.identity();
      casing.updateMatrix();
      mesh.setMatrixAt(i,casing.matrix);
      mesh.setColorAt(i,new T.Color(color));
    });
    parent.add(mesh);
    return mesh;
  }
  function softShade(){
    const c=document.createElement("canvas");
    c.width=c.height=128;
    const pen=c.getContext("2d");
    const gradient=pen.createRadialGradient(64,64,3,64,64,64);
    gradient.addColorStop(0,"#122d5188");gradient.addColorStop(.66,"#37558133");gradient.addColorStop(1,"#45658c00");
    pen.fillStyle=gradient;pen.fillRect(0,0,128,128);
    return new T.MeshBasicMaterial({map:new T.CanvasTexture(c),transparent:true,depthWrite:false});
  }
  const ao=softShade();
  function shade(x,y,z,w,d) {
    const mesh=new T.Mesh(shape.pad,ao);
    mesh.rotation.x=-Math.PI/2;
    mesh.scale.set(w,d,1);mesh.position.set(x,y,z);
    sceneRoot.add(mesh);
  }
  function face(n,chosen,color,conflict,ghost) {
    const c=document.createElement("canvas");
    c.width=384;c.height=184;
    const pen=c.getContext("2d");
    function panel(x,y,w,h,r,col){
      pen.fillStyle=col;pen.beginPath();pen.roundRect(x,y,w,h,r);pen.fill();
    }
    panel(0,0,384,184,12,color);
    panel(0,2,384,24,5,"#ffffff42");
    panel(0,23,384,5,1,"#0c245960");
    panel(15,28,354,145,9,"#001b4621");
    for(const x of [9,352]){
      panel(x,0,22,184,4,"#0a244736");
      panel(x+4,12,14,33,3,"#f0f6ffb0");
      panel(x+4,149,14,21,3,"#f0f6ff66");
    }
    panel(28,39,328,99,9,chosen?"#ffffff":"#f9fcff");
    pen.textAlign="center";pen.textBaseline="middle";
    pen.fillStyle="#122b48";
    pen.font="bold 63px Arial, sans-serif";
    let label=n.name;
    if(n.api){
      const path=n.api.path.replace(/<[^>]+>|\{[^}]+\}/g,":id");
      label=n.api.method+" "+(path.length>16?"/…/"+path.split("/").pop():path);
    }
    pen.fillText(label.length>20?label.slice(0,18)+"…":label,192,90,314);
    const pin=n.declarations.find(d=>d.version);
    const detail=n.count?"ROOM":classTag(n)||({api:"API",table:"SQL",handle:n.handle?.mode==="window"?"HWND":"EXPORT",flow:"FLOW"})[n.kind] || pin?.version || n.declarations[0]?.spec || (n.kind==="local"?"LOCAL":n.kind==="stdlib"?"PYTHON":"PACKAGE");
    pen.font="bold 27px monospace";pen.fillStyle="white";pen.fillText(detail,192,155,228);
    if(n.declaredOnly){
      pen.strokeStyle="white";pen.lineWidth=6;pen.setLineDash([10,10]);
      pen.strokeRect(4,4,376,172);
    }
    if(conflict){
      panel(330,0,54,52,10,"#df2035");
      pen.fillStyle="white";pen.font="bold 45px Arial";pen.fillText("!",357,28);
    }
    const texture=new T.CanvasTexture(c);
    texture.colorSpace=T.SRGBColorSpace;texture.anisotropy=4;
    return new T.MeshBasicMaterial({map:texture,transparent:!!ghost,depthWrite:!ghost,opacity:ghost?.21:1});
  }
  function dispose(){
    if(!sceneRoot)return;
    const keep = new Set([...Object.values(materials),...Object.values(shape),ao]);
    sceneRoot.traverse(m=>{
      if(m.isInstancedMesh)m.dispose();
      if(m.geometry && !keep.has(m.geometry)){m.geometry.dispose();keep.add(m.geometry)}
      if(m.material && !keep.has(m.material)){m.material.map?.dispose();m.material.dispose();keep.add(m.material)}
    });
    scene.remove(sceneRoot);
  }
  function update(data,visible,selected,levels,separated,colors,fit=false,connect=false,inside=null,projectEdges=null,activeProject=null,play=false) {
    signs=[];buildings=[];trip=null;
    dispose();tip.hidden=true;
    sceneRoot=new T.Group();scene.add(sceneRoot);
    items=[];arrows=[];doors=[];pickBoxes=[];placements=new Map();labelRows=[];
    const stations=new Map([...badges.children].map(el=>[el.dataset.building,el]));
    for(const el of [...badges.children])if(!el.dataset.building)el.remove();
    const plates=[],pipes=[],glow=[];
    const sets=new Map();
    function register(n,kind,position,center,s,ghost){
      const item={id:n.id,center,index:n.layers[0],s,label:n.name+" · "+n.room+(n.kind==="local"?" · "+(n.localId||n.id).slice(6):"")+(n.classes?" · "+n.classes.length+" 个类":"")};
      if(n.count)Object.assign(item,{room:n.room,label:"进入 "+n.room+" · "+n.name});
      items.push(item);
      placements.set(n.id,[item]);
      const key=kind+":"+!!ghost;
      if(!sets.has(key))sets.set(key,{kind,ghost,rows:[],lookup:[]});
      const set=sets.get(key);set.lookup.push(item);set.rows.push(position);
    }
    const focused=selected&&visible.some(n=>n.id===selected);
    const adjacent=new Set(data.edges.filter(e=>e.source===selected||e.target===selected).flatMap(e=>[e.source,e.target]));
    const danger=new Set(data.edges.filter(e=>e.state==="conflict").flatMap(e=>[e.source,e.target]));
    const plan=floorPlan(data.projects&&!inside?[]:visible,levels,danger,separated);
    const {w,height,gap,floors}=plan;
    const d=inside?10.5:plan.d;
    const room=inside&&floors.find(f=>f.index===inside.index)?.rooms.find(r=>r.name===inside.name);
    city=data.projects&&!room?cityLayout(data.projects,visible,danger,separated):null;
    if(room){
      const width=[21.7,15.4,15.9,room.nodes.length>18?18.7:13.6][inside.index];
      draw={width:width*.95+d*.33+1,height:6.8+d*.49+width*.154+1,inside:true};
      buildInterior({room:{...room,x:0,w:width,index:inside.index},d,sceneRoot,instance,shade,
        register,selected,colors,danger,adjacent,connect,glow});
    }else{
      draw={width:w*.947+d*.36+3.2,height:(gap*(floors.length-1)+height)*.97+d*.24+w*.078+4.5};
      if(city)draw=city;
      else for(const {index,y} of floors){
        const el=document.createElement("button");
        el.className="floor"+(levels.size===1?" active":"");
        el.title="单独查看 / 恢复全部楼层";
        const num=document.createElement("b"),label=document.createElement("span");
        num.textContent="L"+(4-index);label.textContent=data.layers[index];
        el.append(num,label);el.onclick=()=>onLevel(index);
        labelRows.push({el,y:y+height*.46});badges.append(el);
      }
      function place(n,index,x,base,z,s){
        const yy=base+.78*s;
        const color=colors[n.kind],chosen=n.id===selected, ghost=focused&&!chosen;
        const center=new T.Vector3(x,yy,z+.74*s);
        register(n,"case",[x,yy,z,s,s,s,color],center,s,ghost);
        if(!ghost){
          if(visible.length<250)shade(x+.19*s,base+.021,z+.02*s,5.3*s,2.65*s);
          for(const sign of [-1,1]){
            plates.push([x+sign*1.05*s,yy+.76*s,z,.14*s,.09*s,1.44*s,new T.Color(color).multiplyScalar(.78)]);
            plates.push([x+sign*1.49*s,yy+.48*s,z,.08*s,.09*s,1.36*s,new T.Color(color).multiplyScalar(.58)]);
          }
          plates.push([x,yy+.764*s,z,.82*s,.04*s,.23*s,new T.Color(color).multiplyScalar(.44)]);
        }
        if(chosen){
          glow.push([x,base+.02,z,3.17*s,.1*s,1.69*s,0x244dd2]);
          for(const sign of [-1,1])glow.push([x+sign*1.546*s,yy,z,.055*s,1.67*s,1.55*s,0x1e55dd]);
          glow.push([x,yy+.853*s,z,3.14*s,.05*s,1.51*s,0x3575f2]);
        }
        if(ghost && connect && adjacent.has(n.id)){
          glow.push([x,base+.08,z+.76*s,2.72*s,.056*s,.07*s,0x658be9]);
        }
        const pane=new T.Mesh(shape.panel,face(n,chosen,color,danger.has(n.id),ghost));
        pane.position.copy(center);pane.scale.set(s,s,1);sceneRoot.add(pane);
      }
      if(!city)buildHouse(plan,sceneRoot,plates,pipes,glow,shade,place,doors);
      else for(const b of city.blocks){
        const {x,y,z}=b,local=new T.Group(),walls=[],metal=[],lights=[];
        local.position.set(x,y,z);sceneRoot.add(local);
        buildHouse(b.plan,local,walls,metal,lights,(i,j,k,w,d)=>shade(x+i,y+j,z+k,w,d),
          (n,index,i,j,k,s)=>place(n,index,x+i,y+j,z+k,s),doors);
        instance(local,"slab","solid",walls);instance(local,"bar","pipe",metal);instance(local,"slab","light",lights);
        const active=activeProject===b.id;
        buildings.push(cityTerrace(b,city.ground,sceneRoot,plates,pipes,glow,shade,active));
        const el=stations.get(b.id)||document.createElement("button");
        stations.delete(b.id);
        el.className="station";el.textContent=b.name;el.dataset.building=b.id;
        el.title="单击查看关联 · 双击聚焦 "+b.name;
        el.setAttribute("aria-pressed",String(active));
        el.onclick=()=>onBuilding(b.id);
        el.ondblclick=()=>focusProject(b.id);
        if(!el.isConnected)badges.append(el);
        signs.push({el,point:new T.Vector3(x,y-b.plan.bottom+3,z)});
      }
      instance(sceneRoot,"slab","solid",plates);
      instance(sceneRoot,"bar","pipe",pipes);
    }
    for(const el of stations.values())el.remove();
    instance(sceneRoot,"slab","light",glow);
    for(const {kind,ghost,rows,lookup} of sets.values()){
      const mesh=instance(sceneRoot,kind,ghost?"ghost":"solid",rows);
      mesh.userData.items=lookup;
      pickBoxes.push(mesh);
    }
    renderer.domElement.dataset.ghosts=focused?items.length-1:0;
    renderer.domElement.dataset.rooms=room?1:doors.length;
    const related=new Set(), byKey=new Map(data.nodes.map(n=>[n.id,n]));
    const links=projectEdges||data.edges.filter(e=>connect && selected && (e.source===selected || e.target===selected))
      .sort((a,b)=>Number(b.state==="conflict")-Number(a.state==="conflict"));
    const {paths,count}=city?cityRoutes(city,links,byKey,sceneRoot,arrows,instance):{paths:[],count:0};
    let localArrows=0;
    for(const e of links){
      const src=placements.get(e.source),dst=placements.get(e.target);
      if(!src || !dst || e.source===e.target)continue;
      const a=src.find(p=>p.index===e.layer)||src[0],b=dst.find(p=>p.index===a.index)||dst[0];
      const key=e.source+"|"+e.target+"|"+a.index;
      if(related.has(key))continue;
      related.add(key);
      const bad=e.state==="conflict",dashed=e.kind==="dependency";
      if(city&&byKey.get(e.source).projectId!==byKey.get(e.target).projectId)continue;
      localArrows++;
      const color=bad?0xe43239:e.kind==="transfer"?0x049876:dashed?0x3771d1:0x1753c8;
      const start=a.center.clone(),end=b.center.clone();
      start.y+=.6*a.s;end.y+=.6*b.s;
      const u=start.clone().lerp(end,.32),v=end.clone().lerp(start,.32);
      const lift=Math.min(gap*.41,.38+start.distanceTo(end)*.112);
      u.y+=lift;v.y+=lift;
      if(!room)u.z=v.z=city?Math.max(start.z,end.z)+2:d/2+1.2;
      const path=new T.CatmullRomCurve3([start,u,v,end]);
      const line=new T.Line(new T.BufferGeometry().setFromPoints(path.getPoints(44)),
        new T.LineDashedMaterial({color,depthTest:false,transparent:true,opacity:bad?1:.85,
                                  dashSize:dashed?.27:100,gapSize:dashed?.15:0}));
      line.renderOrder=5;line.computeLineDistances();
      sceneRoot.add(line);
      const id=!selected||e.source===selected?e.target:e.source;
      const info={id,edge:e,label:byKey.get(e.source).name+" → "+byKey.get(e.target).name+(bad?" · 版本冲突":"")};
      const tipSize=city?.57:bad?.22:.18;
      const head=new T.Mesh(new T.ConeGeometry(tipSize,tipSize*2.25,10),new T.MeshBasicMaterial({color,transparent:true,depthTest:false}));
      head.position.copy(path.getPointAt(city?.85:.95));head.quaternion.setFromUnitVectors(unitY,path.getTangentAt(city?.85:.95));
      head.renderOrder=7;head.userData=info;sceneRoot.add(head);arrows.push(head);
      if(!dashed||bad){
        const tube=new T.Mesh(new T.TubeGeometry(path,30,city?.13:bad?.078:.043,6,false),new T.MeshBasicMaterial({color,transparent:true,depthTest:false}));
        tube.renderOrder=6;tube.userData=info;sceneRoot.add(tube);arrows.push(tube);
      }
    }
    if(play&&paths.length&&!matchMedia("(prefers-reduced-motion: reduce)").matches)
      trip={paths,train:cityTrain(sceneRoot,instance),start:performance.now()};
    Object.assign(renderer.domElement.dataset,{buildings:buildings.length,rails:count,localArrows,train:!!trip});
    renderer.domElement.dataset.boxes=items.length;
    renderer.domElement.dataset.edges=related.size;
    renderer.domElement.dataset.selected=selected||"";
    ready=pickBoxes.length>0;
    if(!ready)renderer.clear();
    if(fit || !bounds || autoFrame)reset();else size();
    if(zoomed&&city)focusProject(zoomed);
    sceneRoot.updateMatrixWorld(true);
    bounds=w;schedule();
  }
  function nodeAt(evt){
    const box=ready&&hit(evt,true);
    return box&&!box.room?box.id:null;
  }
  return {update,reset,nodeAt,focused:()=>zoomed,resize:size,zoom(f){autoFrame=false;camera.zoom=Math.max(.18,Math.min(15,camera.zoom*f));camera.updateProjectionMatrix();schedule()}};
}
