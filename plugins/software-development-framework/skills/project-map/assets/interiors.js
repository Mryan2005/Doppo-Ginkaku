/* Furnished close-up for a single functional room. Reuse the overview node IDs. */
function furnishings(batch,shade){
  const T=THREE,up=new T.Vector3(0,1,0),east=new T.Vector3(1,0,0),axis=new T.Vector3(0,0,1);
  const spin=(a,v=axis)=>new T.Quaternion().setFromAxisAngle(v,a);
  const box=(...args)=>batch.slab.push(args);
  const soft=(...args)=>batch.cushion.push(args);
  const post=(...args)=>batch.bar.push(args);
  const leaf=(...args)=>batch.leaf.push(args);
  const disc=(x,y,z,r,h,c,q)=>post(x,y,z,r,h,r,c,q);
  const accent=(...args)=>batch.light.push(args);
  const wood=0xcc8950,white=0xfff9eb,steel=0x34475a;
  function rod(x,y,z,u,v,w,r,c){
    const dir=new T.Vector3(u-x,v-y,w-z),length=dir.length();
    post((x+u)/2,(y+v)/2,(z+w)/2,r,length,r,c,new T.Quaternion().setFromUnitVectors(up,dir.normalize()));
  }
  function plant(x,y,z,k=1){
    shade(x+.14*k,y+.023,z,k*2.6,k*1.92);
    disc(x,y+.51*k,z,.6*k,.97*k,white);
    disc(x,y+.94*k,z,.64*k,.16*k,0xe3bc8d);
    disc(x,y+1.03*k,z,.55*k,.06*k,0x604e45);
    for(let i=0;i<8;i++){
      const a=i*2.4,r=i%3===0?.25:.51;
      const dx=Math.cos(a)*r,dz=Math.sin(a)*r;
      const normal=new T.Vector3(dx*1.75,.85,dz*1.75).normalize();
      leaf(x+dx*k,y+(1.59+(i%3)*.25)*k,z+dz*k,k*.55,k*1.75,k*.6,
        [0x318974,0x58a161,0x819d45,0x257758][i%4],new T.Quaternion().setFromUnitVectors(up,normal));
    }
  }
  function seat(x,y,z,k,c){
    shade(x,y+.022,z,k*3.21,k*2.86);
    disc(x,y+.27*k,z,.67*k,.13*k,steel);
    post(x,y+.7*k,z,.14*k,.81*k,.14*k,steel);
    soft(x,y+1.09*k,z,1.87*k,.39*k,1.65*k,c);
    soft(x,y+1.8*k,z-.71*k,1.91*k,1.76*k,.43*k,c,spin(-.12,east));
    for(const s of [-1,1])soft(x+s*.91*k,y+1.42*k,z-.08*k,.19*k,.39*k,1.32*k,c);
  }
  function sofa(x,y,z,w,c){
    shade(x+.28,y+.03,z+.21,w*1.44,4.94);
    soft(x,y+.59,z,w,.83,2.63,c);
    soft(x,y+1.61,z-1.1,w,2.28,.64,c,spin(-.09,east));
    for(const s of [-1,1]){
      soft(x+s*(w/2-.26),y+1.15,z,.58,1.43,2.69,c);
      soft(x+s*(w-.99)/4,y+1.06,z+.19,(w-1.13)/2,.5,2.14,c);
      soft(x+s*(w-2.3)/2,y+1.76,z-.36,1.11,1.1,.48,s<0?0xfff2cd:0xf2a367,spin(s*.21));
    }
  }
  function windowPane(x,y,z,w,h){
    box(x,y,z,w,h,.14,0x4b7083);
    box(x,y,z+.095,w-.21,h-.21,.07,0xa4d1de);
    accent(x,y+.175*h,z+.145,w-.27,h*.52,.025,0xd3eff7);
    const cols=Math.max(2,Math.round(w/1.77));
    for(let i=1;i<cols;i++)box(x+w*(i/cols-.5),y,z+.16,.105,h,.095,white);
    box(x,y+h*.17,z+.16,w,.099,.095,white);
    box(x,y-h/2,z+.2,w+.31,.16,.63,wood);
    box(x,y+h/2,z+.25,w+.32,.21,.64,white);
  }
  function door(x,y,z,tint){
    box(x,y+2.42,z,2.64,4.85,.24,white);
    box(x,y+2.34,z+.115,2.35,4.68,.15,0x83583f);
    box(x,y+2.3,z+.213,2.21,4.59,.1,tint);
    box(x,y+3.27,z+.277,1.46,1.73,.06,0x43596a);
    box(x,y+3.27,z+.31,1.31,1.59,.04,0xaad5db);
    box(x+.81,y+2.13,z+.33,.15,.46,.14,steel);
    box(x+.67,y+2.18,z+.44,.43,.077,.11,0xfef8e9);
  }
  function timepiece(x,y,z){
    const turn=spin(Math.PI/2,east);
    disc(x,y,z,.71,.12,steel,turn);
    disc(x,y,z+.07,.62,.065,white,turn);
    rod(x,y,z+.12,x-.26,y+.23,z+.12,.047,steel);
    rod(x,y,z+.12,x+.15,y+.43,z+.12,.032,steel);
    disc(x,y,z+.16,.074,.05,0xe57954,turn);
  }
  function noticeboard(x,y,z,w,type){
    const dark=type===0;
    box(x,y,z,w,2.54,.14,wood);
    box(x,y,z+.09,w-.22,2.34,.09,dark?0x26435d:0xfefaf1);
    const palette=dark?[0x89ceff,0x5ee7b8,0xffcd75]:[0xfca451,0x61b7a6,0x779ddb];
    if(type===2){
      for(let j=-3;j<=3;j++){
        const height=[.52,.95,1.61,.87,1.31,1.66,1.94][j+3];
        box(x+j*w*.113,y-.98+height*.5,z+.161,w*.079,height,.06,palette[(j+3)%3]);
      }
    }else if(dark){
      for(let j=0;j<6;j++){
        const left=x-w*.39+(j%3)*.24;
        accent(left+w*.07,y+.82-j*.31,z+.16,.14*w,.12,.06,palette[j%3]);
        accent(left+w*.17+w*(.095+.04*(j%3)),y+.82-j*.31,z+.16,w*(.19+.08*(j%3)),.1,.06,0xe6f5ff);
      }
    }else{
      for(let j=-1;j<=1;j++){
        box(x+j*w*.275,y+.83,z+.16,w*.21,.14,.06,steel);
        for(let k=0;k<(j===0?1:2);k++)box(x+j*w*.275,y+.29-k*.75,z+.16,w*.172,.49,.09,palette[j+1],spin(.067*j));
      }
    }
  }
  function hanging(x,y,z,k){
    box(x,y-.11*k,(z-5)/2,.087,.11,5+z,steel);
    post(x,y-.61*k,z,.039,1.04*k,.039,steel);
    leaf(x,y-1.22*k,z,1.2*k,.69*k,1.2*k,0xe89e51);
    disc(x,y-1.36*k,z,.59*k,.17*k,0xffda81);
    accent(x,y-1.46*k,z,.64*k,.07*k,.64*k,0xfffbe8);
  }
  function desk(x,y,z,width,depth,top,hue=0xdeb07c){
    shade(x+.31,y+.021,z+.14,width*1.39,depth*1.61);
    for(const s of [-1,1])for(const t of [-1,1]){
      box(x+s*(width*.5-.3),y+top/2,z+t*(depth*.5-.25),.15,top,.15,steel);
    }
    box(x,y+top-.29,z-depth*.36,width-.54,.34,.12,steel);
    soft(x,y+top-.116,z,width,.23,depth,hue);
  }
  function cabinet(x,y,z,w,c){
    shade(x,y+.02,z,w*1.5,2.58);
    box(x,y+.86,z,w,1.65,1.43,c);
    box(x,y+1.75,z,w+.12,.18,1.55,0xeabc86);
    for(const s of [-1,1]){
      box(x+s*w*.238,y+.91,z+.742,w*.456,1.35,.091,white);
      box(x+s*.21,y+1.12,z+.83,.08,.34,.12,steel);
    }
  }
  return {box,soft,post,leaf,disc,rod,plant,seat,sofa,windowPane,door,timepiece,noticeboard,
          hanging,desk,cabinet,shade,accent};
}

function furnishRoom(kit,r,y,plan,place){
  const {box,soft,post,disc,plant,seat,sofa,windowPane,door,timepiece,noticeboard,hanging,desk,cabinet,shade}=kit;
  const {x,index:i,position:j,nodes}=r,{d,height:h}=plan;
  const w=r.w-.46,f=d/2,l=x-w/2,right=x+w/2,back=-f+.24;
  shade(0,y-.72,0,w*1.67,d*1.8);
  shade(0,y-.71,0,w*1.33,d*1.43);
  box(x,y-.36,0,r.w+.5,.57,d+.38,0xa0b3c2);
  box(x,y-.09,0,r.w+.62,.28,d+.5,0xf7f5ec);
  for(const side of [-1,1]){
    const wallX=x+side*(r.w/2-.06),wallH=side===1?.88:h-.37;
    box(wallX,y+wallH/2,0,.4,wallH,d+.28,0xede8db);
    box(wallX,y+wallH,0,.47,.1,d+.37,0xfffcf2);
    box(wallX,y+.25,0,.47,.32,d+.35,0xd2a46d);
    box(wallX,y+wallH/2,f+.17,.46,wallH,.14,0xfffcf2);
  }
  box(x,y+h-.37,-f,r.w,.13,.54,0xfffcf2);
  const count=nodes.length;
  const accent=[0x3884b7,0xe08b4f,0x349984,0x7c82bb][i];
  const plaster=[[0xbddeea,0xc2e6df],[0xffdfb9,0xffedcb,0xf7d2b7],
    [0xbee5d5,0xd2e6d4,0xc7e0ea],[0xc6dbed,0xdfe1ed,0xbad8e3,0xd7dbec]][i];
  const wall=plaster[j%plaster.length],floor=[0xe2c29e,0xe6b988,0xd9c5ac,0xced9dc][i];
  const white=0xfffcf2,steel=0x36495e;
  const isOffice=i===0,isLounge=i===1,isStudy=i===2;
  box(x,y+(h-.4)/2,-f,w+.22,h-.4,.33,wall);
  box(x,y+.34,back,w,.32,.11,white);
  box(x,y+.036,0,w,.11,d-.06,floor);
  for(let k=1;k<12;k++)box(x,y+.099,-f+d*k/12,w,.014,.028,i===3?0xaabec9:0xc9a783);
  if(i===3)for(let k=1;k<w/1.81;k++)box(l+k*1.81,y+.107,0,.026,.016,d,0xb4c5cd);
  const ground=y+.115;
  // A glazed door, daylight and wall fittings distinguish real work and living spaces.
  const mirror=j%2?1:-1;
  const doorX=x+mirror*(w/2-1.87);
  door(doorX,ground,back,0xd69e67);
  const windowWidth=Math.min(6.72,(w-3.98)*.55);
  const windowX=x-mirror*(w*.5-.7-windowWidth*.5);
  windowPane(windowX,ground+3.24,back,windowWidth,3.66);
  const boardW=Math.min(6.2,w-4.87-windowWidth);
  const boardX=doorX-mirror*(1.87+boardW/2);
  if(boardW>=2.5)noticeboard(boardX,ground+3.49,back,boardW,i===3?0:i);
  if(w>17.2)timepiece(x,ground+5.81,back+.18);
  if(w>12.45)hanging(x-w*.36,y+h-.45,-2.65,1.2);
  const matW=w*(isLounge?.78:.69);
  soft(x,ground+.031,.89,matW,.061,6.09,isLounge?(j===1?0x85b1b6:0xdb9059):i===3?0x7b9dae:0x81babe);
  soft(x,ground+.072,.89,matW-.27,.037,5.78,isLounge?(j===1?0xb4d7d1:0xf7d6a3):i===3?0x94b4c0:0xb0d9d1);
  if(w>11.35){
    const shelfX=windowX;
    cabinet(shelfX,ground,-f+1.19,Math.min(4.4,windowWidth-.25),0xb07f58);
    plant(shelfX-.7,ground+1.85,-f+1.17,.48);
    for(let k=0;k<3;k++)box(shelfX+.46+k*.29,ground+2.22,-f+1.03,.24,.76+.11*k,.51,[0xcd7651,0xf1c568,accent][k]);
  }
  plant(l+1.19,ground,2.94,.99);
  if(w>12.45)plant(right-1.26,ground,mirror===1?.24:-1.84,1);
  if(!count)return;
  // Nodes belong to furniture in the room, never to stepped display levels.
  function onTable(group,tx,tz,width,depth,base,kind,maxSize){
    const rows=Math.max(1,Math.round(Math.sqrt(group.length*depth/width*1.21)));
    const cols=Math.ceil(group.length/rows);
    const widthPer=(width-.32)/cols,depthPer=(depth-.23)/rows;
    const size=Math.min(maxSize,widthPer*.90,depthPer*(kind==="screen"?1.62:1.27));
    group.forEach((node,k)=>{
      const row=Math.floor(k/cols);
      const used=Math.min(cols,group.length-row*cols);
      const cx=tx+(k%cols-(used-1)*.5)*Math.min(widthPer,size*1.18);
      const cz=tz+((rows-1)/2-row)*depthPer;
      place(node,i,cx,base,cz,size,kind);
    });
  }
  const level=ground+.098;
  if(isLounge){
    const sofaColor=[0x388c91,0xe79746,0x628dbe][j%3];
    sofa(x,level,-.95,Math.min(7.38,w*.52),sofaColor);
    const tx=x-.45,tw=Math.min(w*.61,Math.max(5.04,count*2.58));
    desk(tx,level,2.48,tw,2.19,1.13,0xf6d3a3);
    if(w>11.8){
      const px=right-1.94;
      shade(px,level+.02,2.23,3.42,2.94);
      disc(px,level+.66,2.23,1.07,1.26,sofaColor);
      disc(px,level+1.36,2.23,1.12,.2,0xffd681);
      post(l+1.52,level+1.85,-1.08,.061,3.76,.061,steel);
      disc(l+1.52,level+.09,-1.08,.7,.16,steel);
      disc(l+1.52,level+3.77,-1.08,.81,1.1,0xffdf95);
    }
    onTable(nodes,tx,2.46,tw,1.95,level+1.13,"folio",2.58);
    return;
  }
  if(isStudy){
    const tw=Math.min(w-3.66,Math.max(5.83,count*2.32)),tx=x+.18;
    const chairs=Math.min(3,Math.ceil(count/2));
    for(let k=0;k<chairs;k++)seat(tx+(k-(chairs-1)/2)*3.16,level,-.62,1.15,0x278c7c);
    desk(tx,level,1.78,tw,2.97,1.79,0xf1c48d);
    onTable(nodes,tx,1.95,tw,2.39,level+1.79,"database",1.93);
    return;
  }
  const stations=w>16.6&&count>=4?2:1;
  const pitch=(w-2.42)/stations;
  const per=Math.ceil(count/stations);
  for(let j=0;j<stations;j++){
    const group=nodes.slice(per*j,per*(j+1));
    const tx=x+.72+(j-(stations-1)/2)*pitch;
    const tz=1.63+(stations>1?(j===1?-.81:.34):0);
    const width=Math.min(pitch-.89,Math.max(4.42,group.length*2.31));
    const depth=isOffice?2.42:Math.min(5.04,2.4+group.length*.19);
    const deskY=isOffice?1.77:1.56;
    for(const dx of width>6.4?[-.24,.24]:[0])seat(tx+dx*width,level,tz-depth/2-.76,1.12,isOffice?0x3a607c:0x60729c);
    desk(tx,level,tz,width,depth,deskY,isOffice?0xebbc87:0xf6f4e4);
    onTable(group,tx,tz+.12,width,depth-.15,level+deskY,isOffice?"screen":"case",isOffice?2.07:2.17);
  }
}

function buildInterior({room,d,sceneRoot,instance,shade,register,selected,colors,danger,adjacent,connect,glow}){
  const T=THREE,batch={slab:[],bar:[],leaf:[],cushion:[],light:glow};
  const faded={slab:[],bar:[]};
  const label=new T.PlaneGeometry(1,1);
  function face(n,chosen,color,conflict,ghost,kind) {
    const c=document.createElement("canvas");
    c.width=384;c.height=184;
    const pen=c.getContext("2d");
    const dark=kind==="screen";
    pen.fillStyle=dark?"#203c57":"#fffcf4";
    pen.fillRect(0,0,384,184);
    pen.fillStyle=conflict?"#dc3442":color;
    pen.fillRect(0,0,384,46);
    pen.fillStyle="#ffffff";pen.textAlign="center";pen.textBaseline="middle";
    const pin=n.declarations.find(d=>d.version);
    const tag=classTag(n)||n.api?.method||({table:"SQL",handle:n.handle?.mode==="window"?"HWND":"EXPORT",flow:"FLOW"})[n.kind]||pin?.version||n.declarations[0]?.spec||"PKG";
    pen.font="bold 36px monospace";pen.fillText(conflict?"!  "+tag:tag,192,25,310);
    const label=n.api?n.api.path.replace(/<[^>]+>|\{[^}]+\}/g,":id"):n.name;
    pen.font="bold 72px Arial, sans-serif";pen.fillStyle=dark?"#ffffff":"#253f56";
    pen.fillText(label.length>21?"…"+label.slice(-19):label,192,111,357);
    if(n.declaredOnly){
      pen.strokeStyle=color;pen.lineWidth=9;pen.setLineDash([13,11]);pen.strokeRect(5,5,374,174);
    }
    if(chosen){pen.strokeStyle="#4072ff";pen.lineWidth=11;pen.strokeRect(4,4,376,176)}
    const texture=new T.CanvasTexture(c);
    texture.colorSpace=T.SRGBColorSpace;texture.anisotropy=4;
    return new T.MeshBasicMaterial({map:texture,transparent:!!ghost,depthWrite:!ghost,opacity:ghost?.21:1});
  }
  furnishRoom(furnishings(batch,shade),room,-3.8,{d,height:7.6},(n,index,x,base,z,width,kind)=>{
    const chosen=n.id===selected,ghost=!!selected&&!chosen;
    const color=chosen?"#3861eb":colors[n.kind];
    const screen=kind==="screen",db=kind==="database",book=kind==="folio";
    const h=width*(screen?.63:db?.86:book?.57:.69);
    const depth=width*(screen?.105:db?1:book?.34:.70);
    const yy=base+h/2+(screen?width*.19:0);
    const center=new T.Vector3(x,yy,z+depth/2+.018);
    const {slab,bar}=ghost?faded:batch;
    if(!ghost&&room.nodes.length<250)shade(x+.09,base+.023,z,width*1.74,width*1.1);
    if(screen){
      slab.push([x,base+width*.025,z,width*.54,width*.05,width*.38,0x455663],
        [x,base+width*.12,z,width*.121,width*.24,width*.12,0x455663],
        [x,base+width*.02,z+width*.33,width*.66,width*.04,width*.18,0x455663]);
    }
    if(db){
      register(n,"column",[x,yy,z,width*.48,h*.97,width*.48,color],center,width*.47,ghost);
      for(const dy of [-.46,.46])bar.push([x,yy+dy*h,z,width*.50,h*.12,width*.50,dy>0?0x9de0bb:0x14655c]);
      bar.push([x,yy+.23*h,z,width*.486,h*.039,width*.486,0xdcf3e6]);
    }else{
      register(n,"case",[x,yy,z,width/3.04,h/1.52,depth/1.46,screen&&!chosen?0x192f47:color],center,width*.47,ghost);
      if(!screen){
        slab.push([x,yy+h*.41,z,width*1.02,h*.12,depth*1.03,book?0xffc983:color]);
        if(!book)slab.push([x,yy+h*.508,z,width*.21,h*.015,depth*.93,0xffe3ae]);
      }
    }
    if(chosen||(connect&&adjacent.has(n.id))){
      glow.push([x,base+.043,z,width*1.09,.074,Math.max(depth*1.23,width*.51),chosen?0x244dd2:0x5785dc]);
    }
    const pane=new T.Mesh(label,face(n,chosen,color,danger.has(n.id),ghost,kind));
    pane.position.copy(center);pane.scale.set(width*(db?.96:screen?.925:.91),h*(db?.55:screen?.865:.77),1);
    sceneRoot.add(pane);
    if(kind==="case"&&room.nodes.length>5){
      const lid=new T.Mesh(label,pane.material);
      lid.rotation.x=-Math.PI/2;lid.scale.set(width*.92,depth*.81,1);
      lid.position.set(x,yy+h*.52,z);sceneRoot.add(lid);
    }
  });
  for(const type of ["slab","bar","cushion","leaf"]){
    const shape=type==="bar"?"column":type;
    instance(sceneRoot,shape,"solid",batch[type]);
    if(faded[type])instance(sceneRoot,shape,"ghost",faded[type]);
  }
}
