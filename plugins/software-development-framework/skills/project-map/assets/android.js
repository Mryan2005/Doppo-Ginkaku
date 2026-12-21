// Only static, embedded raster images. Never insert project markup or execute app code.
function createAndroidPreview(){
  const choices=new Map();
  let language="";
  function bind(panel,n,android){
    const slot=panel.querySelector(".android-preview");
    if(!slot)return;
    const ids=android.maps[n.id];
    if(!ids){
      slot.querySelector("p").textContent=android.missing[n.id];
      return;
    }
    const content=slot.querySelector(".android-content");
    const [layouts,locales]=content.querySelectorAll("select");
    const photo=content.querySelector("img"),note=content.querySelector("small");
    const button=slot.querySelector("button");
    for(const id of ids)layouts.add(new Option(android.screens[id].title,id));
    layouts.value=ids.includes(choices.get(n.id))?choices.get(n.id):ids[0];
    layouts.disabled=ids.length===1;
    function show(){
      const screen=android.screens[layouts.value];
      choices.set(n.id,layouts.value);
      locales.replaceChildren(...Object.keys(screen.images).map(key=>new Option(key,key)));
      if(Object.hasOwn(screen.images,language))locales.value=language;
      locales.disabled=locales.length===1;
      photo.alt=screen.title+" · "+locales.value;
      photo.src=screen.images[locales.value];
      photo.parentElement.scrollTop=0;
      const fallback=language&&language!==locales.value?" · 无 "+language+" 预览，显示 "+locales.value:"";
      note.textContent=screen.source+" · "+screen.note+fallback;
    }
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
        <div class="android-frame"><img alt=""></div><small></small>
      </div></section>`;
  }
  return {markup,bind};
}
