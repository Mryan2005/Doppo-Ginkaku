function transferButton(icon){
  return `<button data-transfers aria-haspopup="dialog" aria-controls="transfer-dialog">${icon("transfer")}数据传输</button>`;
}

/* The inspector owns the request lifetime. A view only knows the current endpoint's DOM. */
function apiLauncher(a,icon){
  const debug=a.method==="ANY"?"":
    `<button id="debug" aria-haspopup="dialog" aria-controls="api-dialog">${icon("send")}API 调试</button>`;
  return `<div class="api-actions">${debug}${transferButton(icon)}</div>`+
    (debug?"":'<p class="meta">此映射没有限制 HTTP 方法。</p>');
}

// Change whitespace only. Parsing and re-serializing would round large identifiers and lose duplicate keys.
function formatApiJson(text){
  JSON.parse(text);
  const tokens=text.match(/"(?:\\.|[^"\\])*"|[{}[\],:]|[^\s{}[\],:"]+/g);
  let depth=0,spacing=0;
  function line(){
    spacing+=1+depth*2;
    if(spacing>1000000)throw Error("格式化结果过大");
    return "\n"+"  ".repeat(depth);
  }
  return tokens.map((token,i)=>{
    if(token==="{"||token==="["){
      if(["}","]"].includes(tokens[i+1]))return token;
      if(++depth>96)throw Error("嵌套层数过多");
      return token+line();
    }
    if(token==="}"||token==="]"){
      if(["{","["].includes(tokens[i-1]))return token;
      depth--;return line()+token;
    }
    return token===","?","+line():token===":"?": ":token;
  }).join("");
}

function apiJsonColors(text,esc){
  // Skip expensive markup for large responses and long pasted inputs.
  if(text.length>64000)return esc(text);
  const tokens=/"(?:\\.|[^"\\])*"|true|false|null|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?/g;
  let html="",offset=0;
  for(const m of text.matchAll(tokens)){
    html+=esc(text.slice(offset,m.index));
    offset=m.index+m[0].length;
    const type=m[0][0]!=='"'?"literal":/^\s*:/.test(text.slice(offset,offset+60))?"key":"string";
    html+=`<span class="api-${type}">${esc(m[0])}</span>`;
  }
  return html+esc(text.slice(offset));
}

function apiCodeEditor(root,a,esc){
  const body=root.querySelector("#body");
  const code=root.querySelector(".api-highlight"),nums=root.querySelector(".api-numbers");
  const feedback=root.querySelector(".api-valid");
  const template=Object.fromEntries(a.fields.map(k=>[k,a.types?.[k]==="bool"?false:""]));
  if(a.fields.length)body.value=JSON.stringify(template,null,2);
  function sync(){
    code.style.transform=`translate(${-body.scrollLeft}px,${-body.scrollTop}px)`;
    nums.style.transform=`translateY(${-body.scrollTop}px)`;
  }
  function paint(){
    const t=body.value,lines=t.split("\n").length;
    nums.textContent=lines>5000?"":Array.from({length:lines},(_,i)=>i+1).join("\n");
    code.innerHTML=apiJsonColors(t,esc)+"\n";
    let error="";
    if(t.trim())try{JSON.parse(t)}catch{error="JSON 格式有误"}
    feedback.classList.toggle("invalid",!!error);
    feedback.textContent=error||(t.trim()?"JSON 有效":"无请求体");
    body.setAttribute("aria-invalid",String(!!error));
    sync();
  }
  body.addEventListener("input",paint);
  body.addEventListener("scroll",sync);
  root.querySelector("[data-format]").onclick=()=>{
    if(body.value.trim()){
      try{body.value=formatApiJson(body.value);paint()}
      catch(e){feedback.textContent=e instanceof SyntaxError?"JSON 格式有误，请检查引号和括号。":e.message;feedback.classList.add("invalid")}
    }
    body.focus();
  };
  paint();
}

function apiResponseView(root,esc,icon){
  const el=selector=>root.querySelector(selector);
  const output=el("#response"),result=el("#result"),blank=el(".api-blank");
  const raw=el("[data-raw]"),copy=el("[data-copy-response]"),tools=el(".api-output-tools");
  const tabs=[...root.querySelectorAll("[data-api-response]")];
  let payload,pretty,page,plain,timer;
  function display(){
    const headers=page==="headers";
    for(const btn of tabs)btn.setAttribute("aria-pressed",String(btn.dataset.apiResponse===page));
    const content=headers?payload.headers.map(([k,v])=>k+": "+v).join("\n"):payload.text;
    raw.hidden=headers||!pretty;
    raw.textContent=plain?"格式化":"原文";
    copy.disabled=!content;
    copy.innerHTML=icon("copy")+"复制";
    if(!headers&&pretty&&!plain)output.innerHTML=apiJsonColors(pretty,esc);
    else output.textContent=content||(headers?"没有可读取的响应头":"（空响应）");
    output.scrollTop=output.scrollLeft=0;
  }
  tabs.forEach(b=>b.onclick=()=>{page=b.dataset.apiResponse;display()});
  raw.onclick=()=>{plain=!plain;display()};
  copy.onclick=async()=>{
    const text=output.textContent;
    try{await navigator.clipboard.writeText(text);copy.textContent="已复制"}
    catch{
      const r=document.createRange();r.selectNodeContents(output);
      const selection=getSelection();selection.removeAllRanges();selection.addRange(r);
      copy.textContent="已选中，请手动复制";
    }
    clearTimeout(timer);
    timer=setTimeout(()=>{copy.innerHTML=icon("copy")+"复制"},1800);
  };
  return function state(kind,message="",response){
    const done=kind==="success";
    root.dataset.state=kind;
    output.hidden=tools.hidden=!done;blank.hidden=done;
    for(const btn of tabs)btn.disabled=!done;
    result.textContent="";output.textContent="";
    payload=response;pretty=null;plain=false;page="body";
    tabs.forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.apiResponse==="body")));
    if(!done){
      blank.querySelector("strong").textContent={empty:"等待发送请求",loading:"正在请求",error:"请求未完成"}[kind];
      blank.querySelector("p").textContent=kind==="empty"?"填写服务地址并发送，在这里查看响应。":"";
      blank.querySelector(".api-flight").toggleAttribute("hidden",kind!=="empty");
      blank.querySelector(".api-indicator").innerHTML=kind==="error"?icon("warning"):kind==="loading"?'<i></i>':"";
      blank.append(result);result.textContent=message;
      return;
    }
    const {text,status,statusText,ms}=payload;
    const bytes=new TextEncoder().encode(text).length;
    const size=bytes<1024?bytes+" B":(bytes/1024).toFixed(1)+" KB";
    const trunc=text.endsWith("\n… 已截断");
    el(".api-response-summary").append(result);
    result.innerHTML=`<b class="${status>=400?"invalid":"ok"}">HTTP ${esc(status)} ${esc(statusText)}</b>
      <span>${Math.round(ms)} ms</span><span>${trunc?"已截断":size}</span>`;
    try{pretty=formatApiJson(text)}catch{/* Raw text is shown verbatim. */}
    display();
  };
}

function createApiView(dialog,a,esc,icon){
  const body=!["GET","HEAD"].includes(a.method);
  const requestTab=(id,label)=>`<button data-api-tab="${id}" aria-pressed="false">${label}<span></span></button>`;
  const pairs=(kind,title)=>`<div class="api-section-title"><b>${title}</b>
    <button data-add="${kind}">${icon("zoom")}添加</button></div>
    <div class="api-grid" data-pairs="${kind}">
      <div class="api-pair-label"><span></span><span>名称</span><span>值</span></div>
    </div>`;
  const args=a.routeArgs.map(k=>`<label class="api-arg"><code>${esc(k)} <b>*</b></code>
    <input data-arg="${esc(k)}" placeholder="输入路径参数" autocomplete="off" spellcheck="false"></label>`).join("");
  dialog.classList.remove("api-max");
  dialog.innerHTML=`<div class="api-shell">
    <div class="api-heading row">
      <span class="api-symbol">${icon("interface")}</span><h2>API 调试</h2>
      ${a.handler?`<code title="${esc(a.handler)}()">${esc(a.handler)}()</code>`:""}<span class="grow"></span>
      ${transferButton(icon)}
      <button data-api-expand aria-label="最大化" title="最大化">${icon("expand")}</button>
      <button data-api-close aria-label="关闭 API 调试" title="关闭 (Esc)">${icon("close")}</button>
    </div>
    <div class="api-bar">
      <div class="api-address">
        <b data-verb="${esc(a.method)}">${esc(a.method)}</b>
        <input id="baseUrl" aria-label="服务地址" title="服务地址，可包含路径前缀" placeholder="http://127.0.0.1:5000" autocomplete="off" spellcheck="false" autofocus>
        <code class="api-preview" tabindex="0" aria-label="请求路径"></code>
      </div>
      <button class="primary" id="send" title="发送请求 (Ctrl / ⌘ + Enter)">${icon("send")}发送</button>
      <button id="cancel" hidden>取消请求</button>
    </div>
    <div class="api-workspace">
      <section class="api-request" aria-label="请求">
        <div class="api-pane-title"><h3>请求</h3></div>
        <div class="api-tabs">${requestTab("params","参数")}${requestTab("headers","请求头")}${body?requestTab("body","请求体"):""}</div>
        <div class="api-content" data-api-panel="params">
          ${args?`<div class="api-section-title"><b>路径参数</b></div><div class="api-grid">${args}</div>`:""}
          ${pairs("query","查询参数")}
        </div>
        <div class="api-content" data-api-panel="headers" hidden>${pairs("header","请求头")}
          ${body?'<p class="api-note">提交 JSON 时自动补充 Content-Type，手动填写的值优先。</p>':""}
        </div>
        ${body?`<div class="api-json" data-api-panel="body" hidden>
          <div class="api-tool-row"><b>JSON</b><span class="grow"></span><button data-format>${icon("format")}格式化</button></div>
          <div class="api-editor"><div class="api-gutter" aria-hidden="true"><pre class="api-numbers"></pre></div>
            <div class="api-code"><pre class="api-highlight" aria-hidden="true"></pre>
              <textarea id="body" aria-label="JSON 请求体" wrap="off" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false"></textarea>
            </div></div><div class="api-valid" role="status"></div></div>`:""}
      </section>
      <section class="api-reply" aria-label="响应">
        <div class="api-pane-title"><h3>响应</h3><div class="api-response-summary"><div id="result" role="status"></div></div></div>
        <div class="api-tabs"><button data-api-response="body">响应体</button><button data-api-response="headers">响应头</button>
          <div class="api-output-tools" hidden><button data-raw></button><button data-copy-response></button></div></div>
        <div class="api-blank">
          <svg class="api-flight" aria-hidden="true" viewBox="0 0 180 106" fill="none">
            <circle cx="92" cy="52" r="50" fill="#eff5ff"/><circle cx="92" cy="52" r="41" fill="#e4eeff"/>
            <path d="M8 80c23 10 50-9 33-17-15-7-5 36 43-2" stroke="#739ef4" stroke-width="1.6" stroke-dasharray="4 4"/>
            <path d="m65 42 65-20-25 62-13-23-8 13V53Z" fill="white"/>
            <path d="m130 22-46 31 1 21 10-15Z" fill="#93b6ff"/>
            <path d="m130 22-36 36 11 26Z" fill="#c0d6ff"/>
            <path d="m65 42 65-20-25 62-11-26-9 16-1-21Zm19 11 46-31-36 36" stroke="#3267d6" stroke-width="2.2" stroke-linejoin="round"/>
            <path d="M45 19v10m-5-5h10m94 43v10m-5-5h10" stroke="#9dbbfa" stroke-width="2" stroke-linecap="round"/>
            <circle cx="159" cy="42" r="3" fill="#c1d6ff"/></svg>
          <div class="api-indicator"></div><strong></strong><p></p>
        </div>
        <pre id="response" tabindex="0" hidden></pre>
      </section>
    </div>
    <div class="api-footer row">${icon(body?"warning":"info")}<span>${body?"写请求可能修改服务数据，请核对地址和内容。":"仅向填写的服务地址发送请求。"}浏览器跨域限制仍然适用。</span>
      <span class="grow"></span><span class="api-shortcut"><kbd>${navigator.platform?.includes("Mac")?"⌘":"Ctrl"}</kbd> + <kbd>Enter</kbd> 发送</span>
    </div></div>`;

  const root=dialog.firstElementChild,el=s=>root.querySelector(s);
  const state=apiResponseView(root,esc,icon);
  if(body)apiCodeEditor(root,a,esc);
  const expand=el("[data-api-expand]");
  expand.onclick=()=>{
    const full=dialog.classList.toggle("api-max");
    expand.innerHTML=icon(full?"restore":"expand");
    expand.title=full?"还原窗口":"最大化";
    expand.setAttribute("aria-label",expand.title);
  };
  function tab(name){
    for(const b of root.querySelectorAll("[data-api-tab]"))b.setAttribute("aria-pressed",String(b.dataset.apiTab===name));
    for(const panel of root.querySelectorAll("[data-api-panel]"))panel.hidden=panel.dataset.apiPanel!==name;
  }
  for(const b of root.querySelectorAll("[data-api-tab]"))b.onclick=()=>tab(b.dataset.apiTab);
  function row(kind,key="",value=""){
    const line=document.createElement("div"),label=kind==="query"?"查询参数":"请求头";
    line.className="api-pair";line.dataset.kind=kind;
    line.innerHTML=`<input type="checkbox" data-enabled aria-label="启用${label}">
      <input data-key aria-label="${label}名称" autocomplete="off" spellcheck="false" placeholder="${kind==="query"?"参数名":"请求头名称"}">
      <input data-value aria-label="${label}值" autocomplete="off" spellcheck="false" placeholder="输入值">
      <button data-remove title="删除此行" aria-label="删除${label}">${icon("trash")}</button>`;
    const enabled=line.querySelector("[data-enabled]"),val=line.querySelector("[data-value]");
    enabled.checked=!key||!!value;
    line.querySelector("[data-key]").value=key;val.value=value;
    if(!enabled.checked)val.addEventListener("input",()=>{enabled.checked=true},{once:true});
    line.querySelector("[data-remove]").onclick=()=>{line.remove();root.dispatchEvent(new Event("input",{bubbles:true}))};
    el(`[data-pairs="${kind}"]`).append(line);
    return line;
  }
  function counts(){
    for(const id of ["params","headers"]){
      const count=[...el(`[data-api-panel="${id}"]`).querySelectorAll("[data-key],[data-arg]")].filter(e=>e.dataset.arg||e.value.trim()).length;
      el(`[data-api-tab="${id}"] span`).textContent=count||"";
    }
  }
  for(const [kind,names] of [["query",a.query],["header",a.headers]]){
    for(const k of names.length?names:[""])row(kind,k);
    el(`[data-add="${kind}"]`).onclick=()=>{
      row(kind).querySelector("[data-key]").focus();root.dispatchEvent(new Event("input",{bubbles:true}));
    };
  }
  root.addEventListener("input",e=>{if(e.target===root||e.target.hasAttribute("data-key"))counts()});counts();
  function preview(pathAndSearch){
    const path=el(".api-preview");
    path.textContent=path.title=pathAndSearch;
  }
  function busy(pending){
    el("#send").hidden=pending;el("#cancel").hidden=!pending;
    for(const field of root.querySelectorAll("input,textarea,[data-format],[data-remove],[data-add]"))field.disabled=pending;
  }
  tab(args||a.query.length?"params":body?"body":a.headers.length?"headers":"params");
  preview(a.path);state("empty");
  return {tab,row,preview,state,busy};
}
