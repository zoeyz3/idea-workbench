import {main,sheet,pop,api,el,btn,input,select,row,actions,dialog,ask,msg,cite,excerpt,link,stamp,platform,download} from "./common.js";

const S={tab:"radar",library:[],status:{keys:{},sections:{}},hot:null,prev:null,search:null,active:null,v:0,section:null,pool:null,expanded:"",filter:"",working:false};
const record=id=>api("records/"+encodeURIComponent(id));
const change=p=>api("workspace",p);
const version=()=>S.active?.record.data.versions[S.v-1];
const live=()=>S.v===S.active?.record.data.versions.length;
const currentDeck=()=>S.search || S.hot;
const cyclicTopics=["manual workaround spreadsheet","looking for an alternative to expensive software","how do you handle customer requests","manually tracking orders"];
let rotation=Number(sessionStorage.hotRotation || 0);
const labels={radar:"找灵感",board:"磨想法",pool:"灵感池"};
async function library(){S.library=await api("library")}
function navigate(t){S.tab=t;pop.hidePopover();render()}
function render(){
  const nav=document.querySelector("nav");nav.replaceChildren(...Object.entries(labels).map(([k,label])=>btn(label+(k==="pool"?" ("+S.library.filter(x=>x.saved).length+")":""),()=>navigate(k),S.tab===k?"active":"")));
  if(S.tab==="radar")radar();else if(S.tab==="board")board();else pool()
}
async function work(label,fn){if(S.working){msg("当前任务进行中");return}S.working=true;msg(label,true);try{await fn();msg("")}finally{S.working=false}}
function useDraft(b){S.active=b;S.v=b.record.data.versions.length;S.section=null;sessionStorage.activeDraft=b.record.id;navigate("board")}
async function apply(p){const b=await change({id:S.active.record.id,v:S.v,...p});S.active=b;S.v=b.record.data.versions.length;await library();render()}
async function create(title,source,index){
  await work("建立草稿…",async()=>{
    const b=await change({op:"new",title,source,index});await library();useDraft(b);
    if(S.status.keys.monid && S.status.keys.model){msg("收集首轮证据…",true);await apply({op:"initial"})}
  })
}
function deck(b,query=""){const d=b.record.data;const cards=d.cards?.length?d.cards:(d.evidence||[]).map(id=>({text:"",pitch:"",refs:[id]}));return {b,query,cards,i:0}}
async function loadDeck(query="",lens="all"){
  await work("检索中…",async()=>{
    const topic=query || cyclicTopics[rotation%cyclicTopics.length];
    const b=await api("radar",{topic,lens});
    if(query)S.search=deck(b,query);
    else{S.prev=S.hot;S.hot=deck(b);S.search=null;sessionStorage.hotBatch=b.record.id;sessionStorage.hotRotation=++rotation}
    render()
  })
}
function flip(i){const d=currentDeck();if(d){d.i=Math.min(d.cards.length-1,Math.max(0,i));render()}}
function goCard(){const d=currentDeck(), c=d?.cards[d.i];if(c&&!d.example)return create(c.pitch || c.text || d.b.record.title,d.b.record.id,d.i)}
async function showExample(){const x=await api("example");const b={record:{title:"退换货",data:{...x.signal,queries:[]}},evidence:x.evidence};S.search={...deck(b,"示例"),example:true};render()}
function radar(){
  const d=currentDeck(), c=d?.cards[d.i], map=d?.b.evidence||{}, e=map[c?.refs[0]];
  const q=input("搜索话题","text",S.search?.example?"":S.search?.query||"");
  const lens=select([["all","综合"],["complaints","差评"],["workaround","手动流程"],["bounty","求推荐"]],S.lens||"all");
  lens.onchange=()=>S.lens=lens.value;
  const search=btn("搜索",()=>q.value.trim()&&loadDeck(q.value.trim(),lens.value));q.onkeydown=ev=>{if(ev.key==="Enter"&&!ev.isComposing)search.click()};
  const filters=actions(btn("热门",()=>{S.search=null;render()},"plain"),q,lens,search);
  if(S.search)filters.append(btn((S.search.example?"示例":"搜索："+S.search.query)+" ×",()=>{S.search=null;render()},"chip"));
  const pager=actions(...(d?.cards||[]).map((_,i)=>btn(String(i+1),()=>flip(i),"decknum "+(i===d.i?"active":""))));
  if(S.prev)pager.append(btn("撤回",()=>{S.hot=S.prev;S.prev=null;S.search=null;sessionStorage.hotBatch=S.hot.b.record.id;render()}));
  pager.append(btn("换一批",()=>loadDeck()));
  main.replaceChildren(row(filters,pager));
  if(!c){main.append(el("div","empty more",el("p","",S.status.keys.monid?"暂无信号":"尚未配置 Monid"),btn("看示例",showExample,"plain")));return}
  const hero=el("article","hero",row(el("small","",platform(e)+" · "+(e?.context||"")+" "+stamp(e)),link(e)),
    el("blockquote","",e?.quote||"暂无摘录",...c.refs.map(id=>cite(id,map))),
    el("div","pods",...[[c.text,"痛点"],[c.pitch,"构想"]].filter(([v])=>v).map(([v,l])=>el("div","pod",el("b","",l),el("p","",v)))),
    row(el("small","",(d.b.record.data.queries||[]).join(" · ")),d.example?el("small","","历史示例"):actions(btn("收入灵感池",()=>saveDialog(d.b,d.i)),btn("去磨想法",goCard,"primary"))));
  hero.draggable=!d.example;hero.ondragstart=ev=>ev.dataTransfer.setData("text/plain","idea:"+d.b.record.id+":"+d.i);
  const drop=btn("拖入磨想法",goCard,"drop");drop.disabled=!!d.example;drop.ondragover=ev=>{ev.preventDefault();drop.classList.add("over")};drop.ondragleave=()=>drop.classList.remove("over");drop.ondrop=ev=>{ev.preventDefault();drop.classList.remove("over");if(ev.dataTransfer.getData("text/plain")==="idea:"+d.b.record.id+":"+d.i)goCard().catch(e=>msg(e.message))};
  const prev=btn("‹",()=>flip(d.i-1),"arrow","上一张 ←"),next=btn("›",()=>flip(d.i+1),"arrow","下一张 →");prev.disabled=!d.i;next.disabled=d.i>=d.cards.length-1;
  main.append(el("div","stage",prev,hero,drop,next))
}

function findings(rows,map,section,editable){
  const group=el("div");
  for(const [i,f] of (rows||[]).entries()){
    const text=el("span",editable?"editable":"",f.text);
    if(editable){text.title="修改结论";text.tabIndex=0;const edit=()=>ask("修改结论","结论",f.text,val=>apply({op:"edit",section,index:i,text:val}));text.onclick=e=>{e.stopPropagation();edit()};text.onkeydown=e=>{if(e.key==="Enter")edit()}}
    group.append(el("div","finding",text,...(f.refs||[]).map(id=>cite(id,map)),el("small","support",[f.edited?"手动修订":"",f.support?.label].filter(Boolean).join(" · ")),
      f.falsify?el("p","small","证伪条件 · "+f.falsify):null,f.next_step?el("p","small","验证 · "+f.next_step):null,
      editable?btn("删除",()=>apply({op:"remove",section,index:i}),"plain del"):null))
  }return group
}
function grid(v,map,editing=false){
  const g=el("div","grid");for(const [k,rows] of Object.entries(v.sections)){
    const label=(v.labels||S.status.sections)[k]||k;
    const focus=()=>{S.section=k;render()};
    const box=el("article","box "+(editing&&S.section===k?"focus":""),row(el("h3","",label),editing?btn(S.section===k?"深挖中":"深挖 →",focus,"plain small"):null),
      rows.length?findings(rows,map,k,editing):el("p","muted",k==="counter"?"当前样本暂未见反例":"暂无结论"));
    if(editing)box.onclick=focus;g.append(box)
  }return g
}
function board(){
  const drafts=S.library.filter(x=>!x.saved&&x.kind==="idea");
  const tabs=el("div","tabs",...drafts.map(d=>el("div","tabpair "+(d.id===S.active?.record.id?"active":""),btn(d.title,async()=>useDraft(await record(d.id))),btn("×",async()=>{await change({op:"close",id:d.id});await library();if(S.active?.record.id===d.id){S.active=null;const next=S.library.find(x=>!x.saved&&x.kind==="idea");if(next)useDraft(await record(next.id))}render()},"plain","关闭草稿"))),btn("+ 新想法",()=>ask("新想法","输入想法","",v=>create(v))));
  main.replaceChildren(tabs);if(!S.active){main.append(el("div","empty","暂无草稿"));return}
  const b=S.active, v=version(),title=input("想法名称","text",b.record.title);title.className="title";title.readOnly=!live();title.onchange=()=>apply({op:"rename",title:title.value}).catch(e=>msg(e.message));
  const versions=select(b.record.data.versions.map(x=>[String(x.v),"v"+x.v]),String(v.v));versions.onchange=()=>{S.v=Number(versions.value);S.section=null;render()};
  main.append(row(actions(title,versions),btn("收入灵感池",()=>saveDialog(b),"primary")));
  const left=el("div","board",grid(v,b.evidence,live()));
  if(live()){
    left.append(btn("+ 新增卡片",()=>ask("新增卡片","维度名称","",val=>apply({op:"dimension",title:val})),"more"));
    if(!Object.values(v.sections).some(a=>a.length)&&!S.working)left.append(btn("首轮收集",()=>work("收集首轮证据…",()=>apply({op:"initial"})),"plain"))
  }
  const cols=el("div","workspace",left);if(S.section&&live())cols.append(drawer(v,b,S.section));main.append(cols)
}
function drawer(v,b,k){
  const label=(v.labels||S.status.sections)[k]||k, rows=v.sections[k]||[];
  const refs=[...new Set([...(v.cardEvidence?.[k]||[]),...rows.flatMap(r=>r.refs||[])])];
  const leads=v.cardLeads?.[k] || (v.leads||[]).filter(l=>l.refs?.some(id=>refs.includes(id))).slice(0,3);
  const question=input("追查问题"), submit=q=>work("定向补查中…",()=>apply({op:"collect",section:k,question:q}));
  const go=btn("补查",()=>question.value.trim()&&submit(question.value.trim()),"primary");
  question.onkeydown=e=>{if(e.key==="Enter"&&!e.isComposing)go.click()};
  const official=btn("补录官网",()=>{
    const url=input("https://"),quote=el("textarea");quote.placeholder="原文摘录";
    dialog("补录官方资料",url,quote,btn("保存",async()=>{await apply({op:"official",section:k,official:{url:url.value,quote:quote.value}});sheet.close()},"primary"))
  },"plain");
  return el("aside","drawer",row(el("h3","",label),btn("×",()=>{S.section=null;render()},"plain")),
    el("div","leads",...leads.map(l=>btn(l.text,()=>submit(l.text)))),
    question,actions(go,btn("重算",()=>work("分析已有证据…",()=>apply({op:"reanalyze",section:k,question:question.value||label}))),official),
    el("div","sourceList",el("b","small","关联证据 ("+refs.length+")"),...refs.filter(id=>b.evidence[id]).map(id=>excerpt(b.evidence[id]))))
}

async function saveDialog(b,index=0){
  const idea=b.record.kind==="idea",card=idea?null:(deck(b).cards[index]);
  const origin=idea?(b.record.data.origin||b.record.id):"signal:"+card.refs[0];
  const dup=S.library.filter(r=>r.saved&&r.kind===b.record.kind&&r.origin===origin);
  const title=input("主题名称","text",idea?b.record.title:card.pitch||card.text||b.record.title),note=input("一句话备注");
  const targets=select(dup.map(r=>[r.id,r.title]),dup[0]?.id);
  const save=async target=>{await change({op:"archive",id:b.record.id,index,v:idea?S.v:undefined,title:title.value,note:note.value,target});await library();sheet.close();render();msg("已收入灵感池")};
  dialog("确认收藏",el("label","","主题名称",title),el("label","","备注（选填）",note),...(dup.length?[targets,actions(btn("另存为新",()=>save()),btn("更新原条目",()=>save(targets.value),"primary"))]:[btn("确认收藏",()=>save(),"primary")]))
}
function markdown(b){
  const r=b.record,d=r.data, lines=["# "+r.title,d.note||""];
  for(const [k,rows] of Object.entries(d.versions?.at(-1)?.sections||{})){
    lines.push("## "+(d.versions.at(-1).labels?.[k]||S.status.sections[k]||k));
    for(const f of rows)lines.push("- "+f.text+" "+(f.refs||[]).map(i=>"["+i+"]").join(" "));}
  for(const c of d.cards||[])lines.push(c.text,c.pitch);
  if(d.text)lines.push(d.text);
  for(const [id,e] of Object.entries(b.evidence))lines.push("["+id+"] "+platform(e)+" "+stamp(e),"> "+e.quote,e.url);
  return lines.join("\n\n")
}
function pool(){
  const query=input("搜索收藏","search",S.filter);query.oninput=()=>{S.filter=query.value;list()};
  const importer=input("导入","file");importer.accept=".json";importer.hidden=true;importer.onchange=async()=>{try{const data=JSON.parse(await importer.files[0].text());const res=Array.isArray(data)?await api("legacy",{entries:data}):await api("restore",{bundle:data});await library();render();msg("导入 "+res.imported+" 条")}catch(e){msg(e.message)}};
  const listBox=el("div","more");main.replaceChildren(row(query,actions(btn("导入",()=>importer.click()),btn("导出 JSON",async()=>download("灵感工作台备份.json",await api("backup"))),btn("全部收起",()=>{S.expanded="";render()}))),importer,listBox);
  function list(){
    const items=S.library.filter(r=>r.saved&&(r.title+" "+r.note).toLowerCase().includes(S.filter.toLowerCase())).sort((a,b)=>Number(b.pinned)-Number(a.pinned));
    listBox.replaceChildren();if(!items.length){listBox.append(el("div","empty",S.filter?"无匹配条目":"暂无收藏"));return}
    for(const r of items){
      const open=r.id===S.expanded&&S.pool?.record.id===r.id;
      const toggle=async()=>{if(open)S.expanded="";else{S.pool=await record(r.id);S.expanded=r.id}render()};
      const resume=async()=>{const draft=await change({op:"resume",id:r.id});await library();useDraft(draft)};
      const box=el("div","archive "+(open?"open":""),row(actions(btn(r.pinned?"已置顶":"置顶",async()=>{await change({op:"pin",id:r.id});await library();render()},"plain small"),
        btn((open?"▾ ":"▸ ")+(r.kind==="idea"?"方案 · ":r.kind==="signal"?"单卡 · ":"历史 · ")+r.title,toggle,"plain")),
        actions(el("small","",r.cards+" 张卡 · "+r.links+" 条链接"),r.kind!=="legacy"?btn("继续磨",resume):null,btn("删除",async()=>{if(!confirm("删除这份收藏？"))return;await api("records/"+r.id,undefined,"DELETE");await library();S.expanded="";render()},"plain"))));
      if(open){const b=S.pool,d=b.record.data;const details=el("div","details",el("p","muted",r.note));if(d.versions?.length)details.append(grid(d.versions.at(-1),b.evidence));
        for(const c of d.cards||[])details.append(el("p","",c.text," ",c.pitch||"",...(c.refs||[]).map(i=>cite(i,b.evidence))));
        if(d.text)details.append(el("pre","excerpt",d.text));
        const src=el("details","sources",el("summary","","原始链接 ("+r.links+")"),...Object.values(b.evidence).map(excerpt));details.append(src,btn("复制全文",()=>navigator.clipboard.writeText(markdown(b))));box.append(details)}
      listBox.append(box)
    }
  }list()
}
async function settings(){
  const m=await api("model-settings"),mon=input("Monid API Key","password"),modelKey=input("模型 API Key","password");
  const base=select([["https://api.deepseek.com/v1","DeepSeek · api.deepseek.com/v1"],["https://api.openai.com/v1","OpenAI · api.openai.com/v1"],["https://openrouter.ai/api/v1","OpenRouter · openrouter.ai/api/v1"]],m.base),name=input("模型名","text",m.name);
  mon.placeholder=S.status.keys.monid?"已保存 · 输入以替换":"Monid API Key";modelKey.placeholder=S.status.keys.model?"已保存 · 输入以替换":"模型 API Key";
  base.onchange=()=>name.value=({"https://api.deepseek.com/v1":"deepseek-chat","https://api.openai.com/v1":"gpt-4o-mini","https://openrouter.ai/api/v1":"openai/gpt-4o-mini"})[base.value];
  const result=el("p","muted");
  async function save(){await api("configure",{base:base.value,model:name.value,monidKey:mon.value,modelKey:modelKey.value});mon.value="";modelKey.value="";S.status=await api("status")}
  dialog("接口设置",el("label","","Monid",mon),el("label","","模型接口",base),modelKey,name,result,actions(btn("测试连接",async()=>{await save();result.textContent="检测中…";result.textContent=(await api("connectivity",{})).message}),btn("保存",async()=>{await save();sheet.close();render();msg("已保存")},"primary")));
  sheet.onclose=()=>{sheet.replaceChildren();sheet.onclose=null}
}
document.querySelector("#settings").onclick=()=>settings().catch(e=>msg(e.message));
document.addEventListener("keydown",e=>{if(sheet.open||S.tab!=="radar"||e.target.closest("input,textarea,select"))return;const d=currentDeck();if(d&&["ArrowLeft","ArrowRight"].includes(e.key)){e.preventDefault();flip(d.i+(e.key==="ArrowLeft"?-1:1))}});
async function boot(){
  S.status=await api("status");await library();const draft=S.library.find(x=>!x.saved&&x.id===sessionStorage.activeDraft)||S.library.find(x=>!x.saved&&x.kind==="idea");
  if(draft){S.active=await record(draft.id);S.v=S.active.record.data.versions.length}
  if(sessionStorage.hotBatch){try{S.hot=deck(await record(sessionStorage.hotBatch))}catch{sessionStorage.removeItem("hotBatch")}}
  render();if(!S.hot&&S.status.keys.monid)await loadDeck()
}
boot().catch(e=>{render();msg(e.message)});

