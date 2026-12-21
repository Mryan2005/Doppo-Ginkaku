/* Presentation for the selected data contract and its source-backed result. */
function createTransferDetails(esc,icon){
  const labels={path:"路径参数",query:"查询参数",parameter:"参数",return:"返回值",view:"视图名"};
  const kind=obj=>labels[obj.valueKind]||"对象";
  function fields(list){
    return `<div class="tx-fields">${list.map(f=>`<div><code>${esc(f.name)}</code><code>${esc(f.type)}</code></div>`).join("")}</div>`;
  }
  function columns(n){
    if(!n.columns?.length)return "";
    const rows=n.columns.map(c=>typeof c==="string"?c:[c.name,c.type].filter(Boolean).join(" "));
    return `<b>表字段与约束</b><div class="tx-columns">${rows.map(s=>`<code>${esc(s)}</code>`).join("")}</div>`;
  }
  function contract(obj){
    const declaration=`<small>${esc(obj.file)}:${esc(obj.line)}</small>`;
    if(obj.valueKind){
      return `<div class="row"><b>${kind(obj)}</b></div>
        <div class="tx-value"><code>${esc(obj.name)}</code><code>${esc(obj.valueType)}</code></div>
        <div class="tx-declared">声明位置</div>${declaration}`;
    }
    return `<div class="row"><b>${esc(obj.name)}</b><small>${obj.fields.length} 个字段</small>
      ${obj.table?`<span title="映射表">${icon("database")}${esc(obj.table)}</span>`:""}</div>
      ${fields(obj.fields)}${declaration}`;
  }
  function source(id,site,compact=false){
    const position=site.file+(site.line?":"+site.line:"");
    const label=compact?position.split("/").pop():position;
    return `<button class="tx-source" data-locate="${esc(id)}" data-file="${esc(site.file)}"
      data-line="${esc(site.line||0)}" title="${esc(position)}">${icon("file")}<span>${esc(label)}</span>${icon("right")}</button>`;
  }
  // HTTP outcomes are reported separately from data moving along the path.
  function result(api,flow,reply){
    if(!api)return "";
    const statuses=api.statuses||[],output=api.output||[];
    const successes=flow?.evidence?.filter(step=>step.outcome==="success")||[];
    const end=successes.length===1?successes[0]:null;
    const noBody=statuses.length===1&&[204,205,304].includes(Number(statuses[0]));
    const detail=noBody?"无响应体":end?.role||(output.length?"响应字段 "+output.join("、"):reply?.name||"");
    if(!statuses.length&&!detail)return "";
    const link=end?.file?source(flow.id,end,true):reply?.site?source(reply.site.source,reply.site,true):"";
    return `<div class="tx-result"><b>返回结果</b>${statuses.map(s=>`<code>HTTP ${esc(s)}</code>`).join("")}
      <span>${esc(detail)}</span>${link}</div>`;
  }
  function definition(n){
    if(n.columns?.length)return columns(n);
    if(n.ddl)return `<b>建表语句</b><code class="tx-signature">${esc(n.ddl)}</code>`;
    if(n.api){
      const a=n.api;
      const items=[["路径参数",a.routeArgs],["查询参数",a.query],["请求字段",a.fields]]
        .flatMap(([type,names])=>(names||[]).map(name=>({name,type})));
      return `<b>接口定义</b><code class="tx-signature">${esc(a.handler)}()</code>${fields(items)}`;
    }
    const members=[...(n.classes||[]),...(n.functions||[])];
    if(members.length)return `<b>类与函数</b>${fields(members.map(m=>({name:m.name,type:m.signature?"函数":"类"})))}`;
    return `<b>节点信息</b><p>${esc(n.ai?.role||n.room||n.name)}</p>`;
  }
  function sources(n,locations){
    const list=[];
    for(const [file,lines] of locations.files){
      for(const [line,roles] of lines){
        list.push(`<small>${esc([...roles][0])}</small>${source(n.id,{file,line})}`);
        if(list.length===6)break;
      }
      if(list.length===6)break;
    }
    if(!list.length){
      for(const d of (n.declarations||[]).slice(0,6)){
        if(d.file)list.push(`<code>${esc(d.file)}${d.line?":"+esc(d.line):""}</code>`);
      }
    }
    return list.length?`<b>源码位置</b>${list.join("")}`:"";
  }
  return {kind,contract,result,definition,sources,columns};
}
