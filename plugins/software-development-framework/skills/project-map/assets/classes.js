/* Classes belong to their package, so switching classes never changes graph identity. */
function classTag(n){
  return n.classes?.length?(n.classes.length===1?"1 CLASS":n.classes.length+" CLASSES"):"";
}

function createClassView(esc,icon){
  const usageNames={call:"直接调用者",reference:"回调或函数引用",read:"读取",write:"写入",mutate:"修改内容"};
  function usageGroup(item,kind,page=0){
    const title=usageNames[kind];
    const groups=new Map(),files=new Map();
    for(const use of item.uses){
      if(use.kind!==kind)continue;
      const key=(use.callerId||use.file)+":"+use.who;
      if(!groups.has(key)){
        groups.set(key,[]);
        if(!files.has(use.who))files.set(use.who,new Set());
        files.get(use.who).add(use.file);
      }
      groups.get(key).push(use);
    }
    if(!groups.size)return "";
    const size=48;
    let offset=0;
    const subset=[];
    for(const sites of groups.values()){
      const start=page*size-offset;
      if(start<sites.length&&start+size>0)subset.push(sites.slice(Math.max(0,start),start+size));
      offset+=sites.length;
    }
    const controls=pageControls(icon,page,Math.ceil(offset/size),"use-page");
    const rows=subset.map(sites=>{
      const {who,file,callerId}=sites[0];
      const name=files.get(who).size>1?file:file.split("/").pop();
      const target=callerId?`data-caller="${esc(callerId)}"`:`data-jump-site="${esc(file+":"+sites[0].line)}"`;
      const lines=sites.map(s=>`<button data-jump-site="${esc(file+":"+s.line)}" title="定位 ${esc(file)}:${s.line}">L${s.line}</button>`).join("");
      return `<div class="member-use">
        <button class="caller-name" ${target} title="${esc(file)}">${esc(who)}${icon("right")}</button>
        <div class="use-sites"><small title="${esc(file)}">${esc(name)}</small>${lines}</div>
      </div>`;
    });
    return `<section data-use="${kind}"><h3>${title} <b>${groups.size}</b></h3>
      ${controls?`<div class="row page-nav">${offset} 处使用位置<span class="grow"></span>${controls}</div>`:""}${rows.join("")}</section>`;
  }

  function memberInfo(c,item){
    const method=!!item.signature;
    const groups=method?
      usageGroup(item,"call")+usageGroup(item,"reference"):
      usageGroup(item,"read")+usageGroup(item,"write")+usageGroup(item,"mutate");
    const missing=method&&!item.uses.some(s=>s.kind==="call")?"未发现可确认的直接调用。":
      !groups?"未发现可确认的读写位置。":"";
    const definition=(line,title)=>`<button data-jump-site="${esc(c.file+":"+line)}">${title} · L${line}</button>`;
    return `<div class="member-info">
      <div class="row"><b class="ai">${icon("ai")} 成员用途</b><span class="grow"></span>
        ${definition(item.line,"定义")}${item.setterLine?definition(item.setterLine,"写入器"):""}</div>
      ${item.purpose?`<p>${esc(item.purpose)}</p>`:"<small>这个成员的用途还未补充。</small>"}
      <button class="trace-open" data-impact="${esc(item.id)}">${icon("flow")}检查关联 API 和测试${icon("right")}</button>
      ${groups}
      <small>${missing}仅列出静态可定位的用法，动态调用可能遗漏。</small>
    </div>`;
  }

  function members(c,title,items,method,focus){
    const entries=items.map(item=>{
      let kind={instance:"实例",class:"类",static:"静态",property:item.setterLine?"读写":"只读"}[item.kind];
      if(method&&item.isAsync)kind+=" · 异步";
      const rest=method?item.signature.slice(item.name.length):item.type?": "+item.type:"";
      const open=item.id===focus.memberId;
      return `<div class="member-row"><button class="class-member ${open?"matched":""}" aria-expanded="${open}"
          data-inspect-member="${esc(item.id)}" data-class-id="${esc(c.id)}" title="查看用途和${method?"调用者":"读写位置"}">
        <span>${kind}</span><code><strong>${esc(item.name)}</strong>${esc(rest)}</code><small>L${item.line} ${icon("right")}</small>
      </button>${open?memberInfo(c,item):""}</div>`;
    }).join("");
    return `<details class="class-members ${method?"methods":"attributes"}" open>
      <summary>${title} <b>${items.length}</b></summary>
      ${entries||`<small class="no-members">本类未声明${title}</small>`}
    </details>`;
  }

  function render(classes,focus){
    const c=classes.find(c=>c.id===focus.classId)||classes[0];
    const names=new Map();
    for(const item of classes)names.set(item.name,(names.get(item.name)||0)+1);
    const options=classes.length>1?classes.map(item=>{
      const repeated=names.get(item.name)>1;
      const name=item.name+(repeated?" · "+item.id:"");
      return `<option value="${esc(item.id)}" ${item===c?"selected":""}>${esc(name)}</option>`;
    }).join(""):"";
    const file=esc(c.file.split("/").pop()+":"+c.line);
    const bases=c.bases.map(base=>{
      const id=c.baseIds?.[base];
      return typeof id==="string"?`<button class="base-link" data-base-id="${esc(id)}" title="查看父类 ${esc(base)}">${esc(base)} ${icon("right")}</button>`:`<code>${esc(base)}</code>`;
    });
    return `<div class="row class-heading"><h2>类结构</h2><span class="tag">${classes.length} 个类</span>
      <span class="grow"></span><button data-jump-site="${esc(c.id)}" title="定位 ${esc(c.id)}">${icon("file")}${file}</button></div>
      <section class="class-card">
        <div class="class-title row"><b aria-hidden="true">C</b>
          ${options?`<select id="choose-class" aria-label="切换类">${options}</select>`:`<strong>${esc(c.name)}</strong>`}
        </div>
        ${bases.length?`<div class="class-bases">继承 ${bases.join("、")}</div>`:""}
        ${c.purpose?`<p class="class-purpose">${esc(c.purpose)}</p>`:'<small class="class-purpose">尚未补充这个类的用途说明。</small>'}
        ${members(c,"属性",c.attributes,false,focus)}
        ${members(c,"方法",c.methods,true,focus)}
      </section>`;
  }

  function changeUsagePage(button,classes,focus){
    const c=classes.find(c=>c.id===focus.classId);
    const member=[...c.attributes,...c.methods].find(m=>m.id===focus.memberId);
    const section=button.closest("[data-use]"),kind=section.dataset.use;
    section.outerHTML=usageGroup(member,kind,Number(button.dataset.usePage));
    document.querySelector(`[data-use="${kind}"]`).scrollIntoView({block:"nearest"});
  }

  function* search(nodes,q,byPurpose=false){
    if(!q)return;
    const term=q.replace(/\(\)$/,"");
    for(const n of nodes){
      for(const c of n.classes||[]){
        const hit=(byPurpose?c.purpose:c.name)?.toLowerCase().includes(term);
        const member=hit?null:[...c.attributes,...c.methods].find(m=>
          (byPurpose?m.purpose:c.name+"."+m.name)?.toLowerCase().includes(term));
        if(!hit&&!member)continue;
        const label=c.name+(member?"."+member.name+(member.signature?"()":""):"");
        const site=c.file+":"+(member?.line||c.line);
        yield ()=>`<button class="linkrow class-hit" data-pick="${esc(n.id)}" data-class-id="${esc(c.id)}" data-member-id="${esc(member?.id)}">
          <span class="class-mark">C</span><span><b>${esc(label)}</b><small>${esc(site)}</small></span>${icon("right")}</button>`;
      }
    }
  }
  return {render,search,changeUsagePage};
}
