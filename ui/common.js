export const main=document.querySelector("#main"), sheet=document.querySelector("#sheet"), pop=document.querySelector("#popover");
const params=new URLSearchParams(location.hash.slice(1));
const token=params.get("token") || new URLSearchParams(location.search).get("token") || sessionStorage.getItem("workbench.session") || "";
if(token){sessionStorage.setItem("workbench.session",token);history.replaceState(null,"",location.pathname)}
export async function api(path,body,method){
  const res=await fetch("/api/"+path,{method:method || (body===undefined?"GET":"POST"),headers:{"X-Session-Token":token,"Content-Type":"application/json"},body:body===undefined?undefined:JSON.stringify(body)});
  if(!res.ok){const err=await res.json().catch(()=>({}));throw Error(err.error || "本机请求失败："+res.status)}
  return res.json()
}
export function el(tag,cls,...children){
  const n=document.createElement(tag);if(cls)n.className=cls;n.append(...children.filter(v=>v!==null&&v!==undefined));return n
}
let ticker;
export function msg(text,hold=false){const n=document.querySelector("#status");clearTimeout(ticker);n.className="statusShow";n.textContent=text;if(!hold)ticker=setTimeout(()=>n.textContent="",5500)}
export function btn(text,action,cls="",title=""){
  const b=el("button",cls,text);b.type="button";b.title=title;b.onclick=async e=>{e.stopPropagation();if(b.disabled)return;b.disabled=true;try{await action(e)}catch(err){msg(err.message)}finally{b.disabled=false}};return b
}
export function input(place,type="text",value=""){const n=el("input");n.type=type;n.placeholder=place;n.value=value;n.setAttribute("aria-label",place);return n}
export function select(options,value){const n=el("select");for(const [val,label] of options){const o=el("option","",label);o.value=val;n.append(o)}n.value=value;return n}
export const row=(...nodes)=>el("div","row",...nodes);
export const actions=(...nodes)=>el("div","actions",...nodes);
export function dialog(title,...nodes){sheet.replaceChildren(row(el("h2","",title),btn("×",()=>sheet.close(),"plain","关闭")),...nodes);if(!sheet.open)sheet.showModal()}
export function ask(title,place,value,submit){const field=input(place,"text",value);const submitBtn=btn("确认",async()=>{if(!field.value.trim())return;await submit(field.value.trim());sheet.close()},"primary");field.onkeydown=e=>{if(e.key==="Enter"&&!e.isComposing)submitBtn.click()};dialog(title,field,submitBtn);field.focus()}
export function link(e){if(!e?.url?.startsWith("https://"))return null;const a=el("a","original","原帖 ↗");a.href=e.url;a.target="_blank";a.rel="noopener noreferrer";return a}
export const platform=e=>({reddit:"Reddit",youtube:"YouTube",tiktok:"TikTok",official_manual:"官网"}[e?.platform] || "材料");
export function stamp(e){const val=e?.published || e?.collected;if(!val)return "";const d=new Date(typeof val==="number"&&val<1e12?val*1000:val);return (e?.published?"发布 ":"采集 ")+(isNaN(d)?String(val):d.toLocaleDateString())}
export function excerpt(e){return el("div","excerpt",el("small","",platform(e)+" · "+stamp(e)),el("p","",e.quote),actions(link(e),btn("复制",()=>navigator.clipboard.writeText(e.quote),"plain")))}
let closePop;
export function cite(id,map){const e=map[id];if(!e)return null;
 const show=()=>{clearTimeout(closePop);pop.replaceChildren(excerpt(e));pop.showPopover();const rect=b.getBoundingClientRect();pop.style.left=Math.max(8,Math.min(rect.left,innerWidth-345))+"px";pop.style.top=(rect.bottom+pop.offsetHeight<innerHeight?rect.bottom+4:Math.max(4,rect.top-pop.offsetHeight-4))+"px"};
 const b=btn("↗ "+platform(e)+" #"+(Object.keys(map).indexOf(id)+1),show,"ref");b.onmouseenter=show;b.onmouseleave=()=>closePop=setTimeout(()=>pop.hidePopover(),250);pop.onmouseenter=()=>clearTimeout(closePop);pop.onmouseleave=()=>pop.hidePopover();return b}
document.addEventListener("keydown",e=>{if(e.key==="Escape")pop.hidePopover()});
export function download(name,obj){const u=URL.createObjectURL(new Blob([JSON.stringify(obj,null,2)],{type:"application/json"}));const a=el("a");a.href=u;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(u),1000)}

