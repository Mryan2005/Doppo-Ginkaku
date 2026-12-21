/* Group nodes into rooms. Each room has stepped rows so rear labels remain visible. */
function groupFloors(visible,levels,priority){
  const order=["API","接口句柄","应用框架","项目模块","标准库","扩展依赖"];
  function roomsOn(i){
    const groups=new Map();
    for(const n of visible.filter(n=>n.layers[0]===i)){
      if(!groups.has(n.room))groups.set(n.room,[]);
      groups.get(n.room).push(n);
    }
    if(!groups.size)groups.set(i===1?"待 AI 提炼":"暂无数据",[]);
    return [...groups].sort(([a],[b])=>order.indexOf(a)-order.indexOf(b)).map(([name,nodes],position)=>{
      nodes.sort((a,b)=>Number(priority.has(b.id))-Number(priority.has(a.id)));
      return {name,nodes,position};
    });
  }
  return [0,1,2,3].filter(i=>levels.has(i)).map(index=>({index,rooms:roomsOn(index)}));
}

function floorPlan(visible,levels,priority,separated){
  const floors=groupFloors(visible,levels,priority);
  const total=Math.max(1,...floors.map(f=>f.rooms.reduce((sum,r)=>sum+r.nodes.length,0)));
  const w=Math.max(39,Math.sqrt(total)*3.9,Math.max(1,...floors.map(f=>f.rooms.length))*6.4);
  const d=Math.max(9.6,w*.24),height=Math.max(6.4,d*.65),gap=height*(separated?1.55:1);
  const count=Math.max(1,floors.length),bottom=-((count-1)*gap+height)/2;
  floors.forEach((f,i)=>{
    f.y=bottom+(count-i-1)*gap;
    let width=0;
    for(const r of f.rooms){
      r.weight=Math.max(2.7,Math.pow(r.nodes.length,.76));
      width+=r.weight;
    }
    let left=-w/2+.48;
    for(const r of f.rooms){
      r.w=(w-.96)*r.weight/width;
      r.x=left+r.w/2;
      left+=r.w;
      // Fit the most legible grid into the available width, headroom and depth.
      r.scale=0;
      for(let rows=1;rows<=Math.max(1,r.nodes.length);rows++){
        const cols=Math.max(1,Math.ceil(r.nodes.length/rows));
        const scale=Math.min((r.w-.74)/(3.26*cols+.29*(rows-1)),(height-1.14)/(1.55*rows+.08),(d-1.3)/(2.05*rows),1.74);
        if(scale>r.scale)Object.assign(r,{scale,rows,cols});
      }
    }
  });
  return {w,d,height,gap,bottom,floors};
}

function buildHouse(plan,scene,plates,metal,glow,shade,place,doors){
  const T=THREE,{w,d,height:h,bottom,floors}=plan;
  const front=d/2,side=w/2;
  const ivory=0xf2f6fc,steel=0x587691,trim=0x274460;
  const accents=[0x2573d8,0xe99738,0x159889,0x6451b6];
  const wall=(...row)=>plates.push(row);
  const strip=(...row)=>glow.push(row);
  function sign(name,x,y,z,width,tone,index,occupied){
    const c=document.createElement("canvas");
    c.width=640;c.height=110;
    const ctx=c.getContext("2d");
    ctx.fillStyle="#f8fbff";ctx.fillRect(0,0,c.width,c.height);
    ctx.fillStyle="#"+tone.toString(16).padStart(6,"0");ctx.fillRect(0,0,18,110);
    ctx.font="bold 80px Arial,sans-serif";ctx.fillStyle="#1d3654";
    ctx.textAlign="center";ctx.textBaseline="middle";ctx.fillText(name,325,59,586);
    const texture=new T.CanvasTexture(c);texture.colorSpace=T.SRGBColorSpace;texture.anisotropy=4;
    const plane=new T.Mesh(new T.PlaneGeometry(width,.92),new T.MeshBasicMaterial({map:texture}));
    plane.position.set(x,y,z);scene.add(plane);
    if(occupied){
      plane.userData={room:name,index,label:"进入房间 · "+name};
      doors.push(plane);
    }
  }
  function planter(x,y,z){
    wall(x,y+.34,z,1.62,.68,.95,ivory);
    wall(x,y+.68,z,1.67,.08,.98,steel);
    for(let k=0;k<5;k++){
      const size=k%2?.69:.52;
      metal.push([x+(k-2)*.29,y+.72+size*.44,z+Math.sin(k*2)*.18,.27,size,.27,
        [0x319178,0x59ad7f,0x3d9981][k%3]]);
    }
  }
  function roof(y){
    wall(0,y,0,w+.65,.27,d+.48,ivory);
    wall(0,y+.19,0,w-.18,.12,d-.3,0xa9c0d0);
    for(const s of [-1,1]){
      wall(s*side,y+.41,0,.24,.63,d+.15,ivory);
      wall(0,y+.36,s*front,w,.5,.19,ivory);
      wall(s*side,y+.73,0,.29,.055,d+.2,steel);
      wall(0,y+.62,s*front,w+.22,.065,.23,steel);
    }
    // A clerestory, paired rooftop vents and a small planted terrace.
    const x=-w*.25;
    wall(x,y+1.09,-.55,w*.32,1.88,d*.49,ivory);
    wall(x,y+1.18,d*.245-.5,w*.30,1.19,.12,trim);
    for(let i=-3;i<=3;i++)wall(x+i*w*.042,y+1.23,d*.245-.4,w*.039,.99,.1,0x6b9db9);
    wall(x,y+2.06,-.55,w*.33,.14,d*.52,steel);
    wall(x,y+2.19,-.55,w*.334,.16,d*.53,ivory);
    for(const xx of [w*.09,w*.21]){
      wall(xx,y+.38,-.8,4,.3,3.6,steel);
      wall(xx,y+.95,-.8,3.78,1.12,3.45,ivory);
      metal.push([xx,y+1.56,-.8,1.18,.17,1.18,steel],[xx,y+1.67,-.8,.9,.09,.9,trim]);
      for(let j=-3;j<=3;j++)wall(xx+j*.44,y+.99,.955,.22,.71,.09,steel);
      for(let j=-2;j<=2;j++)wall(xx+j*.34,y+1.73,-.8,.06,.055,1.76-Math.abs(j)*.21,0xb0c4d7);
    }
    for(let k=0;k<3;k++)planter(side-2.35,y+.24,k*2-2);
  }
  shade(1,bottom-1.1,-.6,w*1.61,d*2.8);
  shade(.5,bottom-1.08,0,w*1.42,d*1.86);
  wall(0,bottom-.71,0,w+1.7,.56,d+1.76,0xadbdcf);
  wall(0,bottom-.42,0,w+1.84,.2,d+1.9,ivory);
  for(let i=0;i<3;i++)wall(0,bottom-.43-i*.17,front+1+i*.39,8.8+i*.41,.21,.49,ivory);
  floors.forEach(({index,y,rooms},i)=>{
    const tone=accents[index];
    wall(0,y-.19,0,w+.52,.38,d+.34,0xb8cbd9);
    wall(0,y-.044,0,w+.54,.09,d+.34,ivory);
    wall(0,y-.28,front+.19,w+.57,.12,.12,trim);
    wall(0,y+h-.21,0,w+.52,.36,d+.38,ivory);
    wall(0,y+h-.56,front,w+.56,.83,.42,0xe5ecf6);
    wall(0,y+h-1,front,w+.56,.11,.47,steel);
    strip(0,y+h-.92,front+.25,w+.53,.065,.035,tone);
    // Continuous side walls with recessed glass and structural mullions.
    for(const s of [-1,1]){
      const x=side*s;
      wall(x,y+.53,0,.5,1.06,d,ivory);
      wall(x,y+h-.72,0,.5,1.43,d,ivory);
      wall(x,y+h*.46,0,.16,h-2.1,d-.23,0x527a98);
      wall(x+s*.1,y+h*.5,0,.05,h*.36,d-.4,0x94c3dc);
      for(const z of [-front,front]){
        wall(x,y+h*.5,z,.65,h,.61,ivory);
        wall(x-s*.16,y+h*.49,z+.325,.16,h-.58,.06,steel);
      }
      for(let j=0;j<=4;j++){
        const z=d*(j/4-.5);
        wall(x+s*.12,y+h*.47,z,.32,h-.84,.16,steel);
        if(j%2===0)wall(x+s*.23,y+h*.49,z,.23,h-.58,.33,ivory);
      }
      for(const yy of [1.04,h*.59,h-1.29])wall(x+s*.15,y+yy,0,.23,.13,d,steel);
      wall(x,y+.89,0,.79,.14,d,ivory);
      wall(x,y+h*.5,front-.46,.64,h,.57,ivory);
      wall(x,y+h*.47,front+.38,.31,h-.94,.11,0x8099b1);
      strip(x,y+h-1.5,front+.45,.28,.56,.05,tone);
    }
    rooms.forEach(({x,w:width,nodes,name,cols,rows,scale:s},ri)=>{
      const divider=x-width/2;
      if(ri>0){
        wall(divider,y+h/2,0,.22,h,d-.3,0xd6e1ea);
        wall(divider,y+h/2,front,.36,h,.38,ivory);
        wall(divider,y+h*.43,front+.2,.105,h-.89,.08,steel);
      }
      wall(x,y+h/2,-front,width,h,.2,[0xbad3eb,0xe0cebb,0xaed4d2,0xc2cadc][index]);
      wall(x,y+h-.99,-front+.12,width,.34,.24,steel);
      wall(x,y+1.01,-front+.23,width-.34,1.92,.36,0x91aabe);
      for(let j=1;j<width/1.24;j++)wall(divider+j*1.24,y+h*.45,-front+.23,.055,h-.68,.09,0x9dabbc);
      wall(x,y+h-1.41,-front+.3,width*.61,.3,.42,steel);
      strip(x,y+h-1.44,-front+.54,width*.59,.21,.06,0xfff9d8);
      const signWidth=Math.min(width-.45,Math.max(2.4,Math.min(6.3,name.length*.94+1.23)));
      wall(x,y+h-.54,front+.27,signWidth+.14,1.03,.24,trim);
      sign(name,x,y+h-.54,front+.406,signWidth,tone,index,nodes.length);
      if(!nodes.length)return;
      const offset=rows===1?.5:.03;
      const pitch=Math.min((d-1.12)/rows,Math.max(2.02*s,1.6));
      // Each tier has a solid plinth, a metal lip and a narrow front reveal.
      for(let row=0;row<rows;row++){
        const z=front-.44-(row+.5)*pitch;
        const rise=offset+1.04*row*s;
        wall(x,y+rise/2+.03,z,width-.46,rise+.06,pitch-.04,0xb2c6d5);
        wall(x,y+rise+.08,z,width-.46,.11,pitch,ivory);
        wall(x,y+rise+.012,z+pitch/2,width-.45,.09,.07,steel);
        if(row===0&&offset>.2)wall(x,y+.26,z+pitch/2,width-.61,.16,.045,0x8197aa);
      }
      nodes.forEach((n,k)=>{
        const row=Math.floor(k/cols);
        const used=Math.min(cols,nodes.length-row*cols);
        const cx=x+(k%cols-(used-1)/2)*Math.min((width-.62-.29*(rows-1)*s)/cols,3.61*s)-row*.16*s;
        const z=front-.69-row*pitch-.8*s;
        const base=y+offset+.14+1.04*row*s;
        place(n,index,cx,base,z,s);
      });
    });
    if(i===0)roof(y+h);
  });
}
