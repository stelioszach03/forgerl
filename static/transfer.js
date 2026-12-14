/* Fixed, local evidence. Source and examples are always rendered as inert text. */
(() => {
  "use strict";
  const $=id=>document.getElementById(id);
  if(!$("transfer")) return;
  const sizes=["1.5B","7B","14B"];
  const make=(tag,value,cls)=>{
    const node=document.createElement(tag);
    if(value!==undefined)node.textContent=value;
    if(cls)node.className=cls;
    return node;
  };
  const taskName=id=>id.replace(/^quix-/,'').split('-').map(w=>w.charAt(0).toUpperCase()+w.slice(1)).join(' ');
  const isOk=row=>row.status==='ok';
  const fmt=n=>n.toLocaleString("en-US");
  let data,group="primary",model="14B",method="retry",pick,matching=[];
  const block=()=>data[group];
  const stage=()=>group==="external"?"review":method;
  const active=()=>block().models[model];
  const all=id=>[...$(id).querySelectorAll('input')];
  const pass=pair=>stage()==='retry' && pair.first.public===2 ? pair.first : pair.review;
  const status=pair=>isOk(pair.first)?(isOk(pass(pair))?'stable':'loss'):(isOk(pass(pair))?'gain':'failed');
  const keep=pair=>stage()==='retry'&&pair.first.public===2;
  function resetCopy(){
    $("fresh-link").hidden=true;
    $("fresh-link").replaceChildren();
  }
  function caseURL(){
    const url=new URL("./",window.location.href);
    url.searchParams.set('cohort',group);
    url.searchParams.set('model',model);
    url.searchParams.set('strategy',stage());
    if(pick)url.searchParams.set('repair',pick.id);
    url.hash="transfer-case";
    return url;
  }
  function replaceDeepLink(){
    if(location.hash==="#transfer-case" && pick)history.replaceState({},'',caseURL());
  }
  function viewBars(){
    const folder=block();
    const graph=$("model-bars");
    if(!graph.children.length) {
      for(const key of sizes){
        const btn=make('button');btn.type='button';
        btn.append(make('span',key),make('span',undefined,'bar-stack'));
        btn.addEventListener("click",()=>{
          model=key;
          $("case-kind").value="all";
          render(false);
        });
        graph.append(btn);
      }
    }
    sizes.forEach((key,index)=>{
      const row=folder.models[key], btn=graph.children[index];
      btn.setAttribute('aria-pressed',String(model===key));
      btn.setAttribute("aria-description",key+" model, "+row.first.solved+" solved initially and "+row[stage()].solved+" with "+(stage()==='retry'?'conditional retries':'review')+" out of "+row.first.total);
      const stack=btn.lastElementChild;
      for(const [i,r] of [row.first,row[stage()]].entries()){
        if(!stack.children[i]){
          const bar=make('span',undefined,'bar-measure'), track=make('i');
          track.append(make('span'));
          bar.append(track,make('span'));stack.append(bar);
        }
        const bar=stack.children[i];
        bar.firstChild.firstChild.style.width=(100*r.solved/r.total)+'%';
        bar.lastChild.textContent=r.solved+'/'+r.total;
      }
    });
    const a=active(), b=a[stage()];
    $("after-label").textContent=stage()==="retry"?"With retries":"After review";
    const delta=b.solved-a.first.solved;
    const text=delta===0?'No net change':(delta>0?'+':'−')+Math.abs(delta)+(Math.abs(delta)===1?' task solved':' tasks solved');
    const msg=make("strong",text,delta<0?'loss':'');
    const extra=b.calls-a.first.calls;
    const note=stage()==='retry'?
      'Only answers that failed a public check were replaced.':
      'Every revision counts, even if the first answer passed.';
    $("effect-copy").replaceChildren(
      msg,make("p",model+" solved "+b.solved+" of "+b.total+" tasks with "+extra+" extra calls. "+note),
      make("p",fmt(b.calls)+" model calls · "+fmt(b.output_tokens)+" generated tokens"+(group==='external'?' · Public diagnostic':' · Eight task families'),"footnote")
    );
  }
  // Line-level LCS only marks lines outside the common sequence.
  function lineChanges(a,b) {
    const rows=a.length, cols=b.length;
    const m=Array.from({length:rows+1},()=>new Uint16Array(cols+1));
    for(let i=rows-1;i>=0;i--)for(let j=cols-1;j>=0;j--)m[i][j]=a[i]===b[j]?1+m[i+1][j+1]:Math.max(m[i][j+1],m[i+1][j]);
    const same=[new Set(),new Set()];
    for(let i=0,j=0;i<rows&&j<cols;){
      if(a[i]===b[j]){same[0].add(i++);same[1].add(j++);}
      else if(m[i+1][j]>=m[i][j+1])i++;else j++;
    }
    return same;
  }
  const code=(source,label)=>{
    const pre=make("pre",source);
    pre.setAttribute("aria-label",label);
    pre.tabIndex=0;
    return pre;
  };
  function showTask(){
    resetCopy();
    const select=$("case-task"),none=!matching.length;
    for(const el of [select,$("share-fresh")])el.disabled=none;
    for(const id of ['next-fresh','previous-fresh'])$(id).disabled=matching.length<=1;
    $("case-body").hidden=none;
    if(none){
      $("case-message").textContent="No task matches this filter for "+model+". Choose another result or model.";
      return;
    }
    select.value=pick.id;
    const pair=pick.runs[model];
    const words={stable:"Both attempts solved the task.",gain:"Review fixed the first answer.",loss:"Review broke a working answer.",failed:"Neither attempt solved the task."};
    const prefix=keep(pair)?"First answer kept. Review was recorded separately.":words[status(pair)];
    $("case-message").textContent=prefix;
    if(pick.id==="raster-collapse" && model==="14B")$("case-message").textContent+=" The revision removes cells whose readings sum to zero.";
    $("case-description").textContent=pick.prompt;
    const codes=[pair.first.source,pair.review.source].map(s=>s.trimEnd().split("\n"));
    const same=lineChanges(...codes);
    $("answers").replaceChildren(...[pair.first,pair.review].map((r,i)=>{
      const title=i?(keep(pair)?"Unused revision":"Revised answer"):"First answer";
      const pane=make("section",undefined,"answer-pane");
      const header=make("div",undefined,"answer-header");
      const reason=({ok:"Solved",wrong:"Failed",rejected:"Rejected",limit:"Limit reached"})[r.status];
      header.append(make("h3",title),make("span",reason,isOk(r)?"passed":"missed"));
      const pre=code("",title+" in service.py");
      const lines=codes[i];
      pre.append(...lines.map((s,k)=>make('span',s||' ',same[i].has(k)?'':'changed')));
      const facts=r.status==='rejected'?'Rejected before execution':"Public "+r.public+"/2 · Hidden "+r.hidden+"/6";
      pane.append(header,make("p",facts+" · "+r.tokens+" tokens","test-facts"),pre);
      return pane;
    }));
    $("input-artifact").replaceChildren(
      make("p","The models saw both files and two public input and output examples."),
      make("h3","service.py"),code(pick.files["service.py"],"Original service"),
      make("h3","helpers.py"),code(pick.files["helpers.py"],"Read-only helper"),
      make("h3","Public examples"),code(JSON.stringify(pick.visible,null,2),"Public checks"));
    $("held-artifact").replaceChildren(
      make("p","These six examples and the reference solution were excluded from both prompts."),
      make("h3","Hidden examples"),code(JSON.stringify(pick.hidden,null,2),"Hidden checks"),
      make("h3","Reference solution"),code(pick.reference,"Reference implementation"));
    replaceDeepLink();
  }
  function filter(preserve){
    const kind=$("case-kind").value;
    const available=new Set(block().tasks.map(t=>status(t.runs[model])));
    for(const opt of $("case-kind").options)opt.disabled=opt.value!=="all"&&!available.has(opt.value);
    if(!available.has(kind)&&kind!=="all"){
      $("case-kind").value="all";
      return filter(preserve);
    }
    matching=block().tasks.filter(t=>{
      const pair=t.runs[model];
      if(kind==='all')return true;

      return status(pair)===kind;
    });
    $("case-task").replaceChildren(...matching.map(t=>new Option(taskName(t.id),t.id)));
    if(!matching.length)$("case-task").add(new Option("No matches",""));
    pick=(preserve && matching.find(t=>t.id===pick?.id))||
      matching.find(t=>status(t.runs[model])==='gain')||matching.find(t=>status(t.runs[model])==='loss')||
      matching.find(t=>status(t.runs[model])==='failed'&&t.runs[model].first.source!==t.runs[model].review.source)||matching[0];
    showTask();
  }
  function simulate(){
    const keepPass=$("rule-keep").checked,sendFail=$("rule-send").checked;
    const buttons=$("rule-links");
    buttons.replaceChildren();
    let solved=0, calls=0, tokens=0;
    for(const t of data.primary.tasks){
      const first=t.runs["1.5B"].first;
      const target=first.public===2 && keepPass ? "keep" :
        first.public<2 && sendFail && t.action==="keep" ? "direct_14B" : t.action;
      const chosen=({keep:first,review:t.runs["1.5B"].review,direct_7B:t.runs["7B"].first,direct_14B:t.runs["14B"].first})[target];
      calls+=target==="keep"?1:2;
      tokens+=first.tokens+(target==="keep"?0:chosen.tokens);
      solved+=Number(isOk(chosen));
      if(target!==t.action){
        const caption=({keep:"Keep 1.5B",direct_14B:"Request 14B"})[target];
        const button=make("button",taskName(t.id)+" · "+caption+" · "+(isOk(chosen)?"Solved":"Failed")+" ↑","jump-link");
        button.type="button";
        button.onclick=()=>{
          model=target==="direct_14B"?"14B":"1.5B";
          pick=t;
          method="review";
          $("case-kind").value="all";
          render(true);
          history.pushState({},"",caseURL());
          jump();
        };
        buttons.append(button);
      }
    }
    $("rule-outcome").textContent=solved+" of 24 solved · "+calls+" calls · "+fmt(tokens)+" generated tokens";
  }
  function routing(){
    const x=data.primary, holder=$("router-summary");
    const table=make("table"),header=table.createTHead().insertRow();
    for(const title of ["Policy","Solved","Calls","Output tokens"]){
      const th=make("th",title);th.scope="col";header.append(th);
    }
    const tbody=table.createTBody();
    for(const [label,score] of [["1.5B only",x.models["1.5B"].first],["14B only",x.models["14B"].first],["14B with retry",x.models["14B"].retry],["Escalate after failure",x.escalation],["Learned selector",x.controller]]){
      const row=tbody.insertRow(),name=make("th",label);name.scope="row";
      row.append(name,make("td",score.solved+"/"+score.total),make("td",score.calls),make("td",fmt(score.output_tokens)));
    }
    holder.replaceChildren(table,make("p","The learned selector solved "+x.controller.solved+" of 24 tasks on held-out families. Fixed escalation to 14B solved "+x.escalation.solved+". This sample shows no advantage over fixed escalation.","footnote"));
  }
  function render(preserve){
    $("strategy").value=stage();
    $("strategy").disabled=group==='external';
    $("case-model").value=model;
    $("routing").hidden=group!=="primary";
    all("cohort").forEach(el=>el.checked=el.value===group);
    viewBars();filter(preserve);
  }
  function jump(){
    $("transfer-case").scrollIntoView({block:"start",behavior:"instant"});
    $("case-heading").focus({preventScroll:true});
  }
  function restore(){
    if(!data)return;
    const q=new URLSearchParams(location.search);
    group=q.get("cohort")==="external"?"external":"primary";
    model=sizes.includes(q.get("model"))?q.get("model"):"14B";
    method=q.get("strategy")==='review'?'review':'retry';
    $("case-kind").value="all";
    pick=block().tasks.find(t=>t.id===q.get('repair'));
    render(Boolean(pick));
    if(location.hash==='#transfer-case')jump();
  }
  function events(){
    $("case-model").replaceChildren(...sizes.map(key=>new Option(key,key)));
    $("case-model").onchange=e=>{model=e.target.value;render(true);};
    $("cohort").onchange=e=>{group=e.target.value;$("case-kind").value="all";render(false);};
    $("strategy").onchange=e=>{method=e.target.value;$("case-kind").value='all';render(false);};
    $("case-kind").onchange=()=>filter(false);
    $("case-task").onchange=e=>{pick=matching.find(t=>t.id===e.target.value);showTask()};
    for (const [id,inc] of [["previous-fresh",-1],["next-fresh",1]])$(id).onclick=()=>{
      pick=matching[(matching.indexOf(pick)+inc+matching.length)%matching.length];
      showTask();
    };
    $("inspect-outcome").onclick=()=>{
      $("case-kind").value="all";filter(false);history.pushState({},"",caseURL());jump();
    };
    $("share-fresh").onclick=async()=>{
      const address=caseURL().href;
      const box=$('fresh-link');
      box.hidden=false;
      try{await navigator.clipboard.writeText(address);box.textContent="Link copied.";}
      catch{
        const field=make('input');field.readOnly=true;field.value=address;field.setAttribute('aria-label','Copy the recording link');
        box.replaceChildren(field);field.focus();field.select();
      }
    };
    window.addEventListener('popstate',()=>{if(location.hash==='#transfer-case')restore()});
  }
  function validate(source) {
    if(source?.schema!==1)throw Error("Unsupported study");
    for(const [key,n] of [['primary',24],['external',8]]){
      const part=source[key];
      if(!part || part.tasks?.length!==n||new Set(part.tasks.map(t=>t.id)).size!==n)throw Error('Incomplete cohort');
      for(const size of sizes){
        for(const phase of ['first','review',...(key==='primary'?['retry']:[])]){
          const summary=part.models[size][phase];
          const records=part.tasks.map(t=>{
            const pair=t.runs[size];
            for(const r of [pair.first,pair.review]){
              if(typeof r.source!=='string'||r.source.length>24000||r.source.split('\n').length>500||
                  ![0,1,2].includes(r.public)||!Number.isInteger(r.hidden)||r.hidden<0||r.hidden>6||
                  !['ok','wrong','rejected','limit'].includes(r.status)||isOk(r)!==(r.public===2&&r.hidden===6))throw Error('Invalid trial');
            }
            return phase==="retry"?(pair.first.public===2?pair.first:pair.review):pair[phase];
          });
          if(summary.total!==n||summary.solved!==records.filter(isOk).length)throw Error("Study mismatch");
        }
      }
    }
    return source;
  }
  async function load(){
    $("retry-transfer").hidden=true;
    $("transfer-loading").textContent="Loading recorded repairs…";
    const control=new AbortController(), timer=setTimeout(()=>control.abort(),12000);
    try{
      const r=await fetch("transfer.json?v=1",{signal:control.signal});
      if(!r.ok)throw Error();
      data=validate(await r.json());
      events();routing();
      $("rule-keep").onchange=simulate;
      $("rule-send").onchange=simulate;
      simulate();
      $("transfer-body").hidden=false;
      $("transfer-loading").hidden=true;
      restore();
    }catch{
      $("transfer-loading").hidden=false;
      $("transfer-loading").textContent="The study data could not load. The pilot runs and source links are still available.";
      $("retry-transfer").hidden=false;
      $("transfer-body").hidden=true;
    }finally{clearTimeout(timer)}
  }
  $("retry-transfer").onclick=load;
  load();
})();
