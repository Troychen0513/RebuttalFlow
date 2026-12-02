const byId = id => document.getElementById(id);
const comments = [], ranges = [];
let selection, selectedRange, dirty = false;
typeset(document);
const mobile = document.createElement("button");
mobile.id="mobile-note"; mobile.textContent="Annotate selection"; mobile.hidden=true;
mobile.onclick=()=>{mobile.hidden=true;byId("note").focus()};
document.body.append(mobile);
document.addEventListener("selectionchange", () => {
  const s = getSelection(), area = s.anchorNode?.parentElement?.closest(".passage");
  if (!area || !area.contains(s.focusNode) || !s.toString().trim()) return;
  selection = {target:area.closest("section").dataset.target, selected_text:s.toString()};
  selectedRange = s.getRangeAt(0).cloneRange();
  mobile.hidden=false;
  byId("quote").textContent = selection.selected_text;
  byId("where").textContent = selection.target;
  enable();
});
function enable() { byId("add").disabled = !selection || !byId("note").value.trim(); }
byId("note").oninput = enable;
byId("add").onclick = () => {
  if (!selection || !byId("note").value.trim()) return;
  const comment = {...selection, comment_id:"C"+crypto.randomUUID(), author:byId("author").value.trim()||"Advisor",
    instruction:byId("note").value.trim(), status:"open", created_at:new Date().toISOString()};
  comments.push(comment); dirty=true; ranges.push(selectedRange);
  if (globalThis.Highlight && CSS.highlights) CSS.highlights.set("annotations",new Highlight(...ranges));
  const item = document.createElement("li"), q = document.createElement("blockquote"), p = document.createElement("p");
  item.textContent = comment.target+" · "+comment.author; q.textContent = comment.selected_text;
  p.textContent=comment.instruction; item.append(q,p); byId("list").append(item);
  byId("total").textContent=comments.length; byId("download").disabled=false;
  byId("note").value=""; enable();
};
byId("download").onclick = () => {
  const link=document.createElement("a");
  link.href=URL.createObjectURL(new Blob([JSON.stringify({workspace:document.body.dataset.workspace,comments},null,2)],{type:"application/json"}));
  link.download="advisor-comments.json";link.click();dirty=false;setTimeout(()=>URL.revokeObjectURL(link.href),1000);
};
window.addEventListener("beforeunload", e=>{if(dirty){e.preventDefault();e.returnValue="";}});
