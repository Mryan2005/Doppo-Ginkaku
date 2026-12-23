/* Structured details stay separate from the graph. The request editor lives in the DOM only. */
function createInspector(esc, at, icon) {
  const request=createApiRequest(esc,icon);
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
    const methods=nodes.filter(m=>m.projectId===n.projectId&&m.api?.path===a.path).map(m=>
      `<button class="tag ${m.id===n.id?"active":""}" data-pick="${esc(m.id)}">${esc(m.api.method)}</button>`);
    const fields=a.fields.map(f=>f+(a.required.includes(f)?" *":"")+(a.types?.[f]?" ("+a.types[f]+")":""));
    const rows=[["路径参数",a.routeArgs],["查询参数",a.query],["请求头",a.headers],["JSON 字段",fields],
      ["返回状态",a.statuses]];
    return `<section class="block">
      <h2>${esc(a.path)}</h2><div class="tags">${methods.join("")}</div>
      <div class="method">${esc(a.method)}</div> <code>${a.handler?esc(a.handler)+"()":"路由注册"}</code>
      ${handlerId?`<button class="trace-open" data-impact="${esc(handlerId)}">查看函数调用</button>`:""}
      ${apiLauncher(a,icon)}
      <small class="source">${at(n.evidence[0])} · 注册于第 ${a.registered} 行</small>
      ${rows.filter(([,values])=>values.length).map(([title,values])=>`<div class="field"><b>${title}</b><span>${values.map(esc).join(title==="返回状态"?"、":"<br>")}</span></div>`).join("")}
      <small>静态提取，可能有遗漏。${a.required.length?"* 表示代码中检查了必填项。":""}${Object.keys(a.types||{}).length?"类型按注解或默认值推测。":""}</small>
      ${a.output.length?`<details class="outputs"><summary>可见响应字段（${a.output.length}）</summary><div class="path">${a.output.map(esc).join("<br>")}</div></details>`:""}
      </section>`;
  }
  function bind(panel,n){
    request.bind(panel.querySelector("#debug"),n);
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
  }
  return {ddl,apiInfo,handleInfo,bind,close:request.close};
}
