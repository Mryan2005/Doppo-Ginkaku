/* Keep one draft in the open document, outside the graph and the export snapshot. */
function createApiRequest(esc,icon){
  const dialog=document.getElementById("api-dialog");
  const field=selector=>dialog.querySelector(selector);
  let node,view,active;

  function invalid(message,input,tab){
    if(tab)view.tab(tab);
    input?.focus();
    throw Error(message);
  }
  function pairs(kind,strict){
    const result=[];
    for(const row of dialog.querySelectorAll(`.api-pair[data-kind="${kind}"]`)){
      if(!row.querySelector("[data-enabled]").checked)continue;
      const key=row.querySelector("[data-key]"),value=row.querySelector("[data-value]");
      const name=key.value.trim(),filled=value.value.trim();
      if(!name&&!filled)continue;
      if(!name||!filled){
        if(strict){
          const query=kind==="query";
          invalid("请补全"+(query?"查询参数":"请求头")+"的名称和值，或取消勾选该行。",name?value:key,query?"params":"headers");
        }
        continue;
      }
      result.push([name,value.value]);
    }
    return result;
  }
  function target(strict){
    const args=new Map([...dialog.querySelectorAll("[data-arg]")].map(e=>[e.dataset.arg,e]));
    const path=node.api.path.replace(/<(?:[\p{L}\p{N}_]+:)?([\p{L}\p{N}_]+)>|\{([\p{L}\p{N}_]+)\}/gu,(slot,k,j)=>{
      const input=args.get(k||j),value=input?.value.trim();
      if(!value||value==="."||value===".."){
        if(strict)invalid("请填写有效路径参数 "+(k||j),input,"params");
        return slot;
      }
      return encodeURIComponent(value);
    });
    const query=new URLSearchParams(pairs("query",strict)).toString();
    return {path,query};
  }
  function request(){
    const address=field("#baseUrl"),value=address.value.trim(),method=node.api.method;
    let url;
    try{url=new URL(value)}catch{}
    if(!url||!["http:","https:"].includes(url.protocol)||url.username||url.password||/[?#]/.test(value))
      invalid("请检查地址，填写不含账号、查询参数和片段的 HTTP(S) 服务地址。",address);
    const {path,query}=target(true);
    url.pathname=url.pathname.replace(/\/$/,"")+path;
    url.search=query;
    const entries=pairs("header",true);
    let headers;
    try{headers=new Headers(entries)}
    catch{invalid("请检查请求头的名称和值是否符合 HTTP 格式。",null,"headers")}
    const body=["GET","HEAD"].includes(method)?undefined:field("#body")?.value.trim()||undefined;
    if(body){
      try{JSON.parse(body)}catch{invalid("请求体的 JSON 格式有误。",field("#body"),"body")}
      if(!headers.has("Content-Type"))headers.set("Content-Type","application/json");
    }
    return [url,{method,headers,body,credentials:"omit",cache:"no-store",redirect:"error",referrerPolicy:"no-referrer"}];
  }
  async function readResponse(response){
    if(!response.body)return "";
    const reader=response.body.getReader(),decoder=new TextDecoder();
    let text="";
    while(true){
      const {done,value}=await reader.read();
      if(done)return text+decoder.decode();
      text+=decoder.decode(value,{stream:true});
      if(text.length>200000){await reader.cancel();return text.slice(0,200000)+"\n… 已截断"}
    }
  }
  function busy(pending){
    const focused=document.activeElement;
    view.busy(pending);
    if(focused.disabled||focused.hidden||!dialog.contains(focused))
      field(pending?"#cancel":"#send").focus({preventScroll:true});
  }
  function failed(message){
    const caution=["GET","HEAD","OPTIONS"].includes(node.api.method)?"":"写请求可能已送达，请先核对服务状态。";
    view.state("error",message+caution);
  }
  function cancel(message="已取消等待响应。"){
    if(!active)return;
    active.abort();
    active=null;
    busy(false);
    failed(message);
  }
  async function send(){
    if(!dialog.open||active)return;
    let url,options;
    try{[url,options]=request()}
    catch(e){view.state("error",e.message);return}
    const ctrl=active=new AbortController(),start=performance.now();
    const timer=setTimeout(()=>{if(active===ctrl)cancel("请求超时。")},15000);
    busy(true);
    view.state("loading","正在请求 "+url.origin+" …");
    try{
      const response=await fetch(url,{...options,signal:ctrl.signal});
      const text=await readResponse(response);
      // A cancelled request may finish after a retry or after changing the selected node.
      if(active!==ctrl)return;
      const {status,statusText,headers}=response,ms=Math.round(performance.now()-start);
      view.state("success",`HTTP ${status} ${statusText} · ${ms} ms`,{status,statusText,ms,headers:[...headers],text});
    }catch{
      if(active===ctrl)failed("浏览器无法读取响应。请检查服务地址、CORS、重定向和网络。");
    }finally{
      clearTimeout(timer);
      if(active===ctrl){active=null;busy(false)}
    }
  }
  function close(){
    cancel();
    if(dialog.open)dialog.close();
  }
  dialog.oncancel=()=>cancel();
  dialog.onclose=()=>{if(!dialog.open)cancel()};
  dialog.onkeydown=e=>{
    if(e.key==="Enter"&&(e.ctrlKey||e.metaKey)&&!e.isComposing){
      e.preventDefault();
      if(!e.repeat)send();
    }
  };
  dialog.oninput=e=>{
    if(!view||e.target.matches("#body,#baseUrl"))return;
    const {path,query}=target(false);
    view.preview(path+(query?"?"+query:""));
  };
  function bind(button,n){
    if(node&&node!==n&&(node.id!==n?.id||JSON.stringify(node.api)!==JSON.stringify(n.api))){
      close();
      dialog.replaceChildren();
      node=view=null;
    }
    if(!button||n.api.method==="ANY")return;
    button.onclick=()=>{
      if(!view){
        node=n;
        view=createApiView(dialog,n.api,esc,icon);
        field("[data-api-close]").onclick=close;
        field("#send").onclick=send;
        field("#cancel").onclick=()=>cancel();
      }
      dialog.showModal();
    };
  }
  return {bind,close};
}
