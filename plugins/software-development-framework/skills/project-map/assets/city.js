/* World-space layout. Keep project and room IDs intact for picking and drill-down. */
function cityLayout(projects,nodes,priority,separated){
  const blocks=[];
  for(const p of projects){
    const rows=nodes.filter(n=>n.projectId===p.id);
    if(!rows.length)continue;
    const plan=floorPlan(rows,new Set(rows.map(n=>n.layers[0])),priority,separated);
    // Narrow towers for sparse projects. Recompute bay positions without shrinking the boxes.
    const width=Math.max(18,...plan.floors.map(f=>f.rooms.reduce((sum,r)=>sum+Math.max(7,r.cols*3.26*r.scale+1+(r.rows-1)*.29*r.scale),1)));
    if(width<plan.w){
      for(const floor of plan.floors){
        const ratio=(width-.96)/(plan.w-.96);
        if(floor.rooms.some(r=>r.w*ratio<r.cols*3.26*r.scale+.74+(r.rows-1)*.29*r.scale))continue;
        for(const r of floor.rooms){r.x*=ratio;r.w*=ratio}
      }
      plan.w=Math.max(width,...plan.floors.map(f=>f.rooms.reduce((w,r)=>w+r.w,.96)));
    }
    blocks.push({...p,plan});
  }
  if(!blocks.length)return null;
  const columns=Math.min(blocks.length,Math.max(3,Math.ceil(Math.sqrt(blocks.length))));
  const depth=Math.max(...blocks.map(b=>b.plan.d));
  const rise=Math.max(...blocks.map(b=>-2*b.plan.bottom));
  let width=0;
  for(let i=0;i<blocks.length;i+=columns){
    const row=blocks.slice(i,i+columns),line=i/columns;
    const span=row.reduce((w,b)=>w+b.plan.w+12,-12);
    width=Math.max(width,span);
    let x=-span/2;
    row.forEach((b,j)=>{
      const {w,bottom}=b.plan;
      b.x=x+w/2;x+=w+12;
      b.z=(line-(Math.ceil(blocks.length/columns)-1)/2)*(depth+15)+[3,-5,5][j%3];
      b.base=[.5,.16,.32][j%3]*rise+2-line*(rise*1.55+6);
      b.y=b.base-bottom;
    });
  }
  const low=Math.min(...blocks.map(b=>b.base-6)),high=Math.max(...blocks.map(b=>b.y-b.plan.bottom+6));
  const mid=(low+high)/2;
  for(const b of blocks){b.y-=mid;b.base-=mid}
  const extent=Math.max(...blocks.map(b=>Math.abs(b.z)+depth/2));
  return {blocks,depth,ground:low-mid,width:width+extent*.6+5,height:high-low+extent*.65+width*.05+3};
}

function cityTerrace(b,ground,scene,plates,metal,light,shade,active){
  const {x,z,base,plan:{w,d}}=b;
  const tone=active?0x2254d6:0x274963;
  const foot=Math.max(ground,base-18);
  shade(x,foot-.1,z,w*1.7,d*2.7);
  const h=base-foot-1;
  plates.push([x,foot+h/2,z,w+2,h,d+2,0x8da4b8],
    [x,base-1.28,z,w+4,.62,d+4,0xe7eff4],
    [x,base-1.73,z,w+3.8,.3,d+3.8,tone],
    [x,foot,z,w+4,.44,d+4,0xb4c6d4]);
  // A dedicated station deck in the podium, independent of the rooms and boxes.
  const level=base-3.85,front=z+d/2+1;
  plates.push([x,level+.62,front,w+2,2.72,.4,0x1e3f55],
    [x,level+2.08,front+.69,w+3,.29,2.14,0xe7f1fa],
    [x,level-.53,front+.67,w+3,.42,2.2,0x48657d]);
  light.push([x,level+1.8,front+1.39,w+2,.12,.18,0xffdc8a]);
  for(let i=-w/2+.7;i<w/2;i+=1.75)
    plates.push([x+i,level+.73,front+.23,1.59,1.68,.12,0x6090ac]);
  const basement=level-foot-.72;
  if(basement>0){
    for(let i=-w/2;i<=w/2;i+=3.4)
      plates.push([x+i,foot+basement/2,front+.24,.35,basement,.55,0xe6eef2]);
    for(let y=foot+1;y<level-1;y+=2.65)
      plates.push([x,y,front+.1,w+2,.21,.44,0xbacddb]);
  }
  for(const sign of [-1,1]){
    const door=x+sign*(w/2-1.35);
    plates.push([door,level+.61,front+.31,3.32,2.23,.25,0x132c42]);
    light.push([door,level+1.61,front+.46,2.98,.12,.14,active?0x51e4ff:0xffdb80]);
  }
  for(const side of [-1,1]){
    for(let k=0;k<4;k++){
      const tx=x+side*(w/2+1.3),tz=z+3-k*2.35;
      metal.push([tx,base,tz,.13,2,.13,0x826b56]);
      plates.push([tx,base+.96,tz,1.2,1.9+k%2*.55,1.2,k%2?0x409881:0x56b59b]);
    }
  }
  const facade=new THREE.Mesh(new THREE.BoxGeometry(w+2,-2*b.plan.bottom+h+1,d+2),
    new THREE.MeshBasicMaterial({visible:false}));
  facade.position.set(x,(foot+b.y-b.plan.bottom)/2,z);
  facade.userData={building:b.id,label:b.name+" · 单击查看关联，双击聚焦"};
  scene.add(facade);
  return facade;
}

function railColor(edge){
  if(edge.state==="conflict")return 0xd53d50;
  if(edge.kind==="transfer")return 0x049876;
  if(edge.kind==="http")return 0x2163ed;
  if(["package-link","dependency","import"].includes(edge.kind))return 0x8655cc;
  return 0xe78226;
}

// Bundle by directed project pair. Object IDs are evidence only, never track coordinates.
function cityRoutes(city,links,byKey,scene,arrows,instance){
  const buildings=new Map(city.blocks.map(b=>[b.id,b]));
  const routes=new Map(),itinerary=[];
  for(const e of links){
    const a=buildings.get(byKey.get(e.source)?.projectId),b=buildings.get(byKey.get(e.target)?.projectId);
    if(!a||!b||a===b)continue;
    const key=a.id+">"+b.id;
    if(!routes.has(key))routes.set(key,{a,b,edges:[]});
    const route=routes.get(key);
    route.edges.push(e);
    itinerary.push(route);
  }
  for(const route of routes.values()){
    const {a,b,edges}=route;
    const label=a.name+" → "+b.name+" · "+edges.length+" 条关联";
    const info={edge:{...edges[0],services:edges},label,id:edges[0].target};
    route.path=cityRail(scene,arrows,a,b,city,info,instance);
  }
  return {paths:itinerary.map(r=>r.path),count:routes.size};
}

function cityRail(scene,arrows,a,b,city,info,instance){
  const T=THREE,ground=city.ground;
  const color=railColor(info.edge.services.find(e=>e.state==="conflict")||info.edge);
  const direction=a.x===b.x?Math.sign(a.z-b.z):Math.sign(b.x-a.x);
  const station=(p,side)=>new T.Vector3(p.x+side*(p.plan.w/2-1.35),p.base-3.85,p.z+p.plan.d/2+1.5);
  const start=station(a,direction),end=station(b,-direction);
  const front=Math.max(start.z,end.z)+3+(direction>0?0:3);
  const u=start.clone(),v=end.clone();
  u.z+=2.3;v.z+=2.3;
  const mid=start.clone().lerp(end,.5);
  mid.z=Math.max(front,...city.blocks.filter(c=>c.x>Math.min(a.x,b.x)&&c.x<Math.max(a.x,b.x)).map(c=>c.z+c.plan.d/2+9));
  const path=new T.CatmullRomCurve3([start,u,mid,v,end]);
  function tube(radius,tone,y){
    const mesh=new T.Mesh(new T.TubeGeometry(path,56,radius,8,false),new T.MeshBasicMaterial({color:tone}));
    mesh.position.y=y;mesh.userData=info;scene.add(mesh);arrows.push(mesh);
  }
  tube(.49,0x465a75,-.31);
  tube(.37,color,.01);
  const piers=[],beams=[];
  for(const t of [.32,.68]){
    const p=path.getPointAt(t);
    const height=p.y-ground;
    if(height<=1)continue;
    piers.push([p.x,ground+height/2,p.z,.34,height,.34,0xafc1cf],
      [p.x,ground,p.z,.85,.43,.85,0x637b8e]);
    beams.push([p.x,p.y-.68,p.z,1.32,.46,1.32,0x7a92a5]);
  }
  instance(scene,"column","solid",piers);instance(scene,"slab","solid",beams);
  const head=new T.Mesh(new T.ConeGeometry(.76,1.85,12),new T.MeshBasicMaterial({color}));
  head.position.copy(path.getPointAt(.6));
  head.quaternion.setFromUnitVectors(new T.Vector3(0,1,0),path.getTangentAt(.6));
  head.userData=info;scene.add(head);arrows.push(head);
  return path;
}

function cityTrain(scene,instance){
  const train=new THREE.Group(),body=[],windows=[];
  for(const x of [-1.17,1.17]){
    body.push([x,.86,0,2.22,1.08,1.1,0xffffff],[x,.46,0,2.23,.23,1.13,0x009679]);
    for(const s of [-1,1]){
      windows.push([x+s*1.1,1,0,.06,.5,.89,0x143750]);
      for(const dx of [-.65,0,.65])windows.push([x+dx,1,s*.55,.54,.5,.05,0x143750]);
    }
  }
  instance(train,"cushion","solid",body);instance(train,"slab","light",windows);
  scene.add(train);
  return train;
}
