/* Structured details stay separate from the graph. The request editor lives in the DOM only. */
function createInspector(esc, at) {
  let active;
  function cancel(){
    active?.abort();active=null;
  }
  function ddl(n){
    const sql=esc(n.ddl).replace(/\b(CREATE TABLE|IF NOT EXISTS|PRIMARY KEY|FOREIGN KEY|REFERENCES|ON DELETE|ON UPDATE|CASCADE|NOT NULL|UNIQUE|CONSTRAINT|DEFAULT|CHECK)\b/gi,"<b>$&</b>");
    return `<section class="block">
      <div class="row"><h2>建表语句</h2><span class="grow"></span><button id="copySql" class="tag">复制 SQL</button></div>
      <small>${esc(n.ddlType)}</small>
      <pre id="sql" tabindex="0">${sql}</pre></section>`;
  }
  function handleInfo(n){
    const h=n.handle,windowEntry=h.mode==="window";
    const related=sites=>sites.map(s=>esc(s.function)+"() · "+at(s)).join("<br>")||"未确认";
    const rows=windowEntry?
      [["窗口句柄","HWND"],["接收方式",esc(h.receiver)],["窗口消息",esc(h.message)],
       ["消息标识",esc(h.value)],["接收函数",esc(h.handler)+"()"]]:
      [["句柄类型",esc(h.type)],["句柄参数",esc(h.argument)],["返回类型",esc(h.result)],
       ["获取句柄",related(h.factories)],["释放句柄",related(h.releases)]];
    const signature=windowEntry?"":h.result+" "+h.handler+"(\n  "+h.parameters.join(",\n  ")+"\n)";
    return `<section class="block" id="handle-info">
      <h2>${windowEntry?"窗口消息接口":"库导出接口"}</h2>
      <small class="source">${at(n.evidence[0])}</small>
      ${signature?`<pre>${esc(signature)}</pre>`:""}
      ${rows.map(([key,value])=>`<div class="field"><b>${key}</b><span>${value}</span></div>`).join("")}
      <small>${windowEntry?"依据接收分支识别，未验证外部调用方或运行时可达性。":"依据源码导出声明识别。创建和释放关系按同类句柄匹配，未加载动态库。"}</small>
      </section>`;
  }
  function apiInfo(n,nodes,handlerId){
    const a=n.api;
    const methods=nodes.filter(m=>m.api?.path===a.path).map(m=>
      `<button class="tag ${m.id===n.id?"active":""}" data-pick="${esc(m.id)}">${esc(m.api.method)}</button>`);
    const fields=a.fields.map(f=>f+(a.required.includes(f)?" *":"")+(a.types?.[f]?" ("+a.types[f]+")":""));
    const rows=[["路径参数",a.routeArgs],["查询参数",a.query],["请求头",a.headers],["JSON 字段",fields],
      ["返回状态",a.statuses]];
    return `<section class="block">
      <h2>${esc(a.path)}</h2><div class="tags">${methods.join("")}</div>
      <div class="method">${esc(a.method)}</div> <code>${esc(a.handler)}()</code>
      ${handlerId?`<button class="trace-open" data-impact="${esc(handlerId)}">查看函数调用</button>`:""}
      <small class="source">${at(n.evidence[0])} · 注册于第 ${a.registered} 行</small>
      ${rows.filter(([,values])=>values.length).map(([title,values])=>`<div class="field"><b>${title}</b><span>${values.map(esc).join(title==="返回状态"?"、":"<br>")}</span></div>`).join("")}
      <small>静态提取，可能有遗漏。${a.required.length?"* 表示代码中检查了必填项。":""}${Object.keys(a.types||{}).length?"类型按注解或默认值推测。":""}</small>
      ${a.output.length?`<details class="outputs"><summary>可见响应字段（${a.output.length}）</summary><div class="path">${a.output.map(esc).join("<br>")}</div></details>`:""}
      </section>${debugEditor(a)}`;
  }
  function debugEditor(a){
    const body=!["GET","HEAD"].includes(a.method);
    const template=Object.fromEntries(a.fields.map(f=>[f,a.types?.[f]==="bool"?false:""]));
    return `<details id="debug"><summary>API 调试</summary>
      <small>仅向你指定的服务发送请求。写操作会更改服务数据。浏览器跨域限制仍然适用。</small>
      <label>服务地址<input id="baseUrl" placeholder="http://127.0.0.1:5000" autocomplete="off" spellcheck="false"></label>
      ${a.routeArgs.map(k=>`<label>路径参数　${esc(k)}<input data-arg="${esc(k)}" autocomplete="off"></label>`).join("")}
      <label>查询字符串<input id="qs" placeholder="key=value" value="${esc(a.query.map(k=>k+"=").join("&"))}" autocomplete="off"></label>
      <label>请求头 · JSON<textarea id="headers" rows="2" autocomplete="off" spellcheck="false">{}</textarea></label>
      ${body?`<label>请求体 · JSON<textarea id="body" rows="${Math.min(10,a.fields.length+3)}" autocomplete="off" spellcheck="false">${esc(a.fields.length?JSON.stringify(template,null,2):"")}</textarea></label>`:""}
      <div class="row"><button id="send" class="primary">发送 ${esc(a.method)} 请求</button><button id="cancel" hidden>取消</button></div>
      <div class="meta" role="status" id="result"></div><pre id="response" hidden tabindex="0"></pre>
      </details>`;
  }
  function request(panel,a){
    const input=selector=>panel.querySelector(selector)?.value.trim()||"";
    const base=new URL(input("#baseUrl"));
    if(!["http:","https:"].includes(base.protocol)||base.username||base.password||base.search||base.hash)
      throw Error("请填写不含账号、查询参数和片段的 HTTP(S) 服务地址。");
    const args=Object.fromEntries([...panel.querySelectorAll("[data-arg]")].map(e=>[e.dataset.arg,e.value.trim()]));
    const path=a.path.replace(/<(?:\w+:)?(\w+)>|\{(\w+)\}/g,(_,k,j)=>{
      const value=args[k||j];
      if(!value||value==="."||value==="..")throw Error("请填写有效路径参数 "+(k||j));
      return encodeURIComponent(value);
    });
    base.pathname=base.pathname.replace(/\/$/,"")+path;
    base.search=input("#qs");
    const entries=JSON.parse(input("#headers")||"{}");
    if(!entries||Array.isArray(entries)||typeof entries!=="object"||Object.values(entries).some(v=>typeof v!=="string"))
      throw Error("请求头应为 JSON 对象，每个值都是字符串。");
    const headers=new Headers(entries),body=input("#body")||undefined;
    if(body){
      JSON.parse(body);
      if(!headers.has("Content-Type"))headers.set("Content-Type","application/json");
    }
    return [base,{method:a.method,headers,body,credentials:"omit",cache:"no-store",redirect:"error",referrerPolicy:"no-referrer"}];
  }
  async function readResponse(response){
    if(!response.body)return "";
    const reader=response.body.getReader(), decoder=new TextDecoder();
    let content="";
    while(true){
      const {done,value}=await reader.read();
      if(done)break;
      content+=decoder.decode(value,{stream:true});
      if(content.length>200000){await reader.cancel();return content.slice(0,200000)+"\n… 已截断"}
    }
    content+=decoder.decode();
    try{return JSON.stringify(JSON.parse(content),null,2)}catch{return content}
  }
  function bind(panel,n){
    cancel();
    const copy=panel.querySelector("#copySql");
    if(copy)copy.onclick=async()=>{
      try{
        await navigator.clipboard.writeText(n.ddl);
        copy.textContent="已复制";
      }catch{
        const range=document.createRange();range.selectNodeContents(panel.querySelector("#sql"));
        const selection=getSelection();selection.removeAllRanges();selection.addRange(range);copy.textContent="已选中，请手动复制";
      }
    };
    const send=panel.querySelector("#send");
    if(!send)return;
    const stop=panel.querySelector("#cancel"),message=panel.querySelector("#result"),output=panel.querySelector("#response");
    stop.onclick=cancel;
    send.onclick=async()=>{
      let url,options;
      output.textContent="";output.hidden=true;
      try{[url,options]=request(panel,n.api)}
      catch(e){message.textContent="请检查地址、参数和 JSON 格式。"+e.message;return}
      send.disabled=true;stop.hidden=false;
      const ctrl=active=new AbortController(),start=performance.now();
      const timer=setTimeout(()=>ctrl.abort("timeout"),15000);
      message.textContent="正在请求 "+url.origin+" …";
      try{
        const response=await fetch(url,{...options,signal:ctrl.signal});
        const text=await readResponse(response);
        message.textContent=`HTTP ${response.status} ${response.statusText} · ${Math.round(performance.now()-start)} ms`;
        output.textContent=[...response.headers].map(([k,v])=>k+": "+v).join("\n")+"\n\n"+(text||"（空响应）");
        output.hidden=false;
      }catch{
        message.textContent=ctrl.signal.aborted?(ctrl.signal.reason==="timeout"?"请求超时":"已取消等待响应"):
          "浏览器无法读取响应。请检查服务地址、CORS、重定向和网络。写请求可能已送达，请先核对服务状态。";
      }finally{
        clearTimeout(timer);send.disabled=false;stop.hidden=true;
        if(active===ctrl)active=null;
      }
    };
  }
  return {ddl,apiInfo,handleInfo,bind};
}
