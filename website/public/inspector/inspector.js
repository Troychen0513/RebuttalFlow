const $=id=>document.getElementById(id);
const el=(tag,text,cls)=>{const e=document.createElement(tag);e.textContent=text??"";if(cls)e.className=cls;return e};
let model,target="",selected="",job=null,signature="";
function pdfLink(label,page=1){const a=el("a",label);a.href="/api/frozen-pdf#page="+page;a.onclick=e=>{if(e.metaKey||e.ctrlKey)return;e.preventDefault();$("pdf-pane").hidden=false;$("pdf-frame").src=a.href;$("pdf-pane").scrollIntoView({block:"nearest"})};return a}
$("close-pdf").onclick=()=>{$("pdf-pane").hidden=true;$("pdf-frame").removeAttribute("src")};
const notify=msg=>{$("notice").textContent=msg};
async function api(path,body){const r=await fetch(path,body===undefined?{}:{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});const data=await r.json();if(!r.ok)throw Error(data.error||"Request failed");return data}
function render(){
  const {state:s}=model,reviewers=s.review?.reviewers||[],targets=[...new Set([...reviewers.map(r=>r.reviewer_id),...Object.keys(s.drafts),"common"])];
  if(!targets.includes(target))target=targets[0];const d=s.drafts[target],r=reviewers.find(r=>r.reviewer_id===target);
  $("project").textContent=model.project_name;$("venue").textContent=model.venue.toUpperCase();
  $("tabs").replaceChildren(...targets.map(k=>{const b=el("button",k);b.setAttribute("aria-pressed",k===target);b.title=k;b.onclick=()=>{target=k;selected="";job=null;render()};return b}));
  $("issues").replaceChildren();if(r)$("issues").append(el("p",`Rating ${model.scores[r.reviewer_id][0]} · Confidence ${model.scores[r.reviewer_id][1]} · ${r.flip_leverage} leverage`));
  const groups=new Map();Object.values(s.issues).filter(i=>i.reviewer_id===target).forEach(i=>{const g=i.overlap_group||"Individual concerns";if(!groups.has(g))groups.set(g,[]);groups.get(g).push(i)});
  for(const [group,items] of groups){$("issues").append(el("h3",group));for(const i of items){const b=el("button",i.id+" · "+i.summary+"\n"+i.original_quote,"issue");b.onclick=()=>{const block=$("response");block.scrollIntoView({block:"nearest"});notify([i.id,i.stance_note,i.pdf_anchor].filter(Boolean).join(" · "))};$("issues").append(b);if(i.pdf_anchor&&model.has_pdf)$("issues").append(pdfLink(i.pdf_anchor,i.pdf_anchor.match(/p(?:age)?\.?\s*(\d+)/i)?.[1]||1))}}
  if(r&&!groups.size)$("issues").append(el("blockquote",r.raw_text));
  for(const f of Object.values(s.followups||{}).filter(f=>f.reviewer_id===target))$("issues").append(el("h3","Follow-up"),el("blockquote",f.raw_text));
  if(model.has_pdf)$("issues").append(el("p",""),pdfLink("Frozen submission PDF"));
  $("target").textContent=target==="common"?"Common response":"Response to "+target;
  const limit=target==="common"?model.limits.common:model.limits.review,n=d?.char_count||0;$("count").textContent=`${n.toLocaleString()} / ${limit.toLocaleString()} characters`;$("budget").max=limit;$("budget").value=n;$("budget").classList.toggle("over",n>limit);
  $("response").innerHTML=model.html[target]||"";if(!d)$("response").append(el("p","No saved response."));
  typeset($("response"));
  $("bindings").replaceChildren();for(const id of d?.bound_metric_ids||[]){const m=s.metrics[id];if(!m)continue;const b=el("span",id,"metric");b.tabIndex=0;b.title=[m.source_path,...Object.entries(m.scalars).filter(([k,v])=>m.previous_scalars[k]!==undefined&&m.previous_scalars[k]!==v).map(([k,v])=>k+": "+m.previous_scalars[k]+" → "+v),m.linked_issue_ids.join(", ")].filter(Boolean).join("\n");$("bindings").append(b)}
  const findings=model.preflight.findings,local=findings.filter(f=>f.target===target||f.target==="workspace");$("findings").replaceChildren(...local.map(f=>el("li",f.message,f.severity)));
  $("lights").replaceChildren(...Object.entries({Anonymity:["forbidden_term","email","local_path","repository","self_reference"],Syntax:["latex_macro","placeholder","math_delimiter","math_underscore","table","char_limit","locked_span"],Coverage:["uncovered","missing_draft"],Drift:["stale","inconsistent","unsynced_metric","binding_mismatch"]}).map(([name,codes])=>{const bad=findings.filter(f=>codes.includes(f.code));const b=el("span",name+(bad.length?" · "+bad.length:" ✓"),"signal"+(bad.some(f=>f.severity==="error")?" bad":bad.length?" warning":""));b.title=bad.map(f=>f.message).join("\n")||"Clear";return b}));
  $("copy").disabled=!d||local.some(f=>f.severity==="error");$("suggest").hidden=!model.bridge;$("proposal").replaceChildren();drawSelection();
  $("comments").replaceChildren(...Object.values(s.comments).filter(a=>a.target===target&&a.status==="open").map(a=>el("p",a.author+": "+a.instruction,"feedback-note")),...Object.values(s.redteam).filter(f=>!f.resolved&&f.target===target).map(f=>el("p",f.severity+": "+f.critique,"feedback-note")));
}
function drawSelection(){$("selection").textContent=selected||"No passage selected";$("queue").disabled=$("suggest").disabled=!selected||!$("instruction").value.trim()}
async function refresh(force=false){try{const next=await api("/api/workspace"),sig=JSON.stringify(next);if(force||sig!==signature){signature=sig;model=next;render()}return true}catch(e){notify(e.message);return false}}
$("reload").onclick=()=>refresh(true);$("preset").onchange=e=>{$("instruction").value=e.target.value;drawSelection()};$("instruction").oninput=drawSelection;
document.addEventListener("selectionchange",()=>{const s=getSelection();if(s?.toString().trim()&&$("response").contains(s.anchorNode)&&$("response").contains(s.focusNode)){selected=s.toString();drawSelection()}});
document.addEventListener("keydown",e=>{const s=getSelection();if((e.metaKey||e.ctrlKey)&&e.key.toLowerCase()==="l"&&s?.toString().trim()&&$("response").contains(s.anchorNode)&&$("response").contains(s.focusNode)){e.preventDefault();selected=s.toString();drawSelection();$("instruction").focus()}});
const payload=()=>({target,selected_text:selected,instruction:$("instruction").value});
$("queue").onclick=async()=>{try{await api("/api/queue",payload());selected="";$("instruction").value="";notify("Feedback queued.");await refresh(true)}catch(e){notify(e.message)}};
$("copy").onclick=async()=>{if(!await refresh()||$("copy").disabled)return;try{await navigator.clipboard.writeText(model.state.drafts[target].rendered_text);notify("Response copied.")}catch(e){notify(e.message)}};
$("suggest").onclick=async()=>{try{job=(await api("/api/suggest",payload())).job_id;const id=job;notify("Preparing suggestion…");while(job===id){const j=await api("/api/job/"+id);if(j.status==="ready"){const accept=el("button","Accept edit");accept.onclick=async()=>{try{await api("/api/accept",{job_id:id});job=null;selected="";await refresh(true);notify("Edit accepted.")}catch(e){notify(e.message)}};$("proposal").replaceChildren(el("blockquote",j.before,"removed"),el("blockquote",j.after,"added"),accept);notify("");break}await new Promise(r=>setTimeout(r,700))}}catch(e){notify(e.message)}};
await refresh(true);setInterval(()=>{if(!document.hidden&&!job&&!getSelection()?.toString())refresh()},5000);
