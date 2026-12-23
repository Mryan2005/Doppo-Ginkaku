// Embedded raster images and text-only notification examples. Never insert project markup or execute app code.
function createAndroidPreview(){
  const choices=new Map();
  let language="";
  const states=new Map();
  function inboxPreview(host,inbox,locale,state){
    const labels=inbox.locales[locale];
    const rows=state==="empty"?[]:labels.rows;
    const unread=row=>state==="mixed"&&row.unread;
    const add=(parent,tag,text="")=>{
      const el=document.createElement(tag);
      el.textContent=text;parent.append(el);return el;
    };
    host.replaceChildren();
    host.style.setProperty("--accent",inbox.accent||"#1767c4");
    const bar=add(host,"div");
    add(bar,"span",rows.length?labels.count.replace("{count}",rows.filter(unread).length):labels.empty);
    if(rows.length&&labels.clear)add(bar,"strong",labels.clear);
    for(const row of rows){
      const item=add(host,"article");
      if(inbox.icon){
        const icon=add(item,"img");icon.alt="";icon.src=inbox.icon;
      }
      const copy=add(item,"div");
      add(copy,"b",row.title);add(copy,"span",row.body);
      if(unread(row))add(item,"i","●").setAttribute("aria-label",labels.unreadLabel||labels.count.replace("{count}","1"));
    }
  }
  function bind(panel,n,android){
    const slot=panel.querySelector(".android-preview");
    if(!slot)return;
    const ids=android.maps[n.id];
    if(!ids){
      slot.querySelector("p").textContent=android.missing[n.id];
      return;
    }
    const content=slot.querySelector(".android-content");
    const [layouts,locales,state]=content.querySelectorAll("select");
    const photo=content.querySelector("img"),note=content.querySelector("small");
    const phone=content.querySelector(".android-inbox");
    const button=slot.querySelector("button");
    for(const id of ids)layouts.add(new Option(android.screens[id].title,id));
    layouts.value=ids.includes(choices.get(n.id))?choices.get(n.id):ids[0];
    layouts.disabled=ids.length===1;
    function show(){
      const screen=android.screens[layouts.value];
      choices.set(n.id,layouts.value);
      const inbox=screen.inbox,variants=inbox?inbox.locales:screen.images;
      photo.hidden=!!inbox;
      phone.hidden=state.hidden=!inbox;
      locales.replaceChildren(...Object.keys(variants).map(key=>new Option(key,key)));
      if(Object.hasOwn(variants,language))locales.value=language;
      locales.disabled=locales.length===1;
      if(inbox){
        state.value=states.get(layouts.value)||"mixed";
        inboxPreview(phone,inbox,locales.value,state.value);
      }else{
        phone.replaceChildren();
        photo.alt=screen.title+" · "+locales.value;
        photo.src=screen.images[locales.value];
      }
      photo.parentElement.scrollTop=0;
      const fallback=language&&language!==locales.value?" · 无 "+language+" 预览，显示 "+locales.value:"";
      const source=inbox?[screen.source,inbox.itemSource,inbox.bindingSource,"静态模拟 · 示例消息"].join(" · "):screen.source;
      note.textContent=source+" · "+screen.note+fallback;
    }
    state.onchange=()=>{states.set(layouts.value,state.value);show()};
    layouts.onchange=show;
    locales.onchange=()=>{language=locales.value;show()};
    show();
    button.hidden=content.hidden=false;
    button.onclick=()=>{
      const dialog=document.createElement("dialog"),close=document.createElement("button");
      dialog.className="android-zoom";
      dialog.setAttribute("aria-label","界面预览");
      close.textContent="关闭预览";
      close.onclick=()=>dialog.close();
      dialog.append(close,content);
      document.body.append(dialog);
      dialog.onclose=()=>{slot.append(content);dialog.remove();button.focus()};
      dialog.showModal();
    };
  }
  function markup(n,android){
    if(!android||n.layers[0]!==0)return "";
    return `<section class="block android-preview" aria-label="界面预览">
      <h2 class="row">界面预览<span class="grow"></span><button hidden>放大</button></h2>
      <p></p><div class="android-content" hidden>
        <div class="row"><select aria-label="预览布局"></select><select aria-label="预览语言"></select></div>
        <select aria-label="通知状态" hidden><option value="mixed">有未读</option><option value="read">全部已读</option><option value="empty">空列表</option></select>
        <div class="android-frame"><img alt=""><div class="android-inbox" hidden></div></div><small></small>
      </div></section>`;
  }
  return {markup,bind};
}
