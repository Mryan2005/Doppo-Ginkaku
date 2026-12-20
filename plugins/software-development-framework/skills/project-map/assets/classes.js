/* Classes belong to their package, so switching classes never changes graph identity. */
function classTag(n){
  return n.classes?.length?(n.classes.length===1?"1 CLASS":n.classes.length+" CLASSES"):"";
}

function createClassView(esc,icon){
  function members(c,title,items,method,focus){
    const entries=items.map(item=>{
      let kind={instance:"实例",class:"类",static:"静态",property:item.setterLine?"读写":"只读"}[item.kind];
      if(method&&item.isAsync)kind+=" · 异步";
      const rest=method?item.signature.slice(item.name.length):item.type?": "+item.type:"";
      const site=esc(c.file+":"+item.line);
      return `<button class="class-member ${item.name===focus?"matched":""}" data-jump-site="${site}" title="定位 ${site}">
        <span>${kind}</span><code><strong>${esc(item.name)}</strong>${esc(rest)}</code><small>L${item.line}</small>
      </button>`;
    }).join("");
    return `<details class="class-members ${method?"methods":"attributes"}" open>
      <summary>${title} <b>${items.length}</b></summary>
      ${entries||`<small class="no-members">本类未声明${title}</small>`}
    </details>`;
  }

  function render(classes,focus){
    const c=classes.find(c=>c.id===focus.classId)||classes[0];
    const options=classes.length>1?classes.map(item=>{
      const repeated=classes.some(other=>other!==item&&other.name===item.name);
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
        ${members(c,"属性",c.attributes,false,focus.member)}
        ${members(c,"方法",c.methods,true,focus.member)}
      </section>`;
  }

  function search(nodes,q){
    if(!q)return "";
    const term=q.replace(/\(\)$/,"");
    const matches=[];
    for(const n of nodes){
      for(const c of n.classes||[]){
        const hit=c.name.toLowerCase().includes(term);
        const member=hit?null:[...c.attributes,...c.methods].find(m=>(c.name+"."+m.name).toLowerCase().includes(term));
        if(!hit&&!member)continue;
        const label=c.name+(member?"."+member.name+(member.signature?"()":""):"");
        const site=c.file+":"+(member?.line||c.line);
        matches.push(`<button class="linkrow class-hit" data-pick="${esc(n.id)}" data-class-id="${esc(c.id)}" data-member="${esc(member?.name)}">
          <span class="class-mark">C</span><span><b>${esc(label)}</b><small>${esc(site)}</small></span>${icon("right")}</button>`);
      }
    }
    return matches.join("");
  }
  return {render,search};
}
