// Private desktop bridge. No HTTP service or shell evaluation.
const onWindows=typeof windowsPipe==='function'
const pipe=onWindows?windowsPipe():window.webkit.messageHandlers.workbench
const terminalName=onWindows?'PowerShell 命令':'终端命令'
let profile,localRecords=[],lastStamp='',pending=false,writing=null,autosave,paused=false,ticking=false,loading=true
const originals=new Map()
const uid=()=>crypto.randomUUID().replaceAll('-','')
async function native(op,args={}){
 const res=await pipe.postMessage(JSON.parse(JSON.stringify({op,args:{...args,...(profile?{account:profile.account}:{})}})))
 if(res.error)throw Error(res.error)
 return res.value
}
function macExport(text){return pipe.postMessage({op:'export',text})}
function warning(err){
 const msg=err.message||String(err)
 const target=$('#nativeMessage')
 if(panel.open&&target)target.textContent=msg
 else notify(msg)
}
function attempt(fn){return (...args)=>Promise.resolve().then(()=>fn(...args)).catch(warning)}
function fingerprint(p){return JSON.stringify([p.title,p.ids,p.text,p.seed,p.board])}
function unpack(data,first){
 localRecords=data.catalog
 const updated=new Map(localRecords.map(r=>[r.id,r.touched]))
 // The editor binds its inputs to the current object. Keep that object alive
 // when the database refreshes without changing the draft revision.
 const previous=new Map(state.projects.filter(p=>p.uid).map(p=>[p.uid,p]))
 const drafts=data.projects.map(p=>{
   const old=previous.get(p.uid)
   const item=old?.rev===p.rev?old:p
   item.updated=updated.get(p.uid)
   return item
 })
 const current=first?data.ui.active:active()?.uid
 if(first){
   Object.assign(state,data.ui)
   calm=data.ui.calm??calm
   document.body.classList.toggle('calm',calm)
   state.trips.forEach(attachTrip)
 }
 const empty=state.projects.filter(p=>!p.rev&&!p.title&&!p.text&&!p.ids.length&&!p.board?.some(b=>b.text||b.sources.length))
 state.projects=drafts.length?[...drafts,...(first?[]:empty)]:empty.length?empty:[project()]
 state.current=Math.max(0,state.projects.findIndex(p=>p.uid===current))
 originals.clear()
 for(const p of state.projects)if(p.uid)originals.set(p.uid,fingerprint(p))
}
function pendingProject(p){
 if(!p.rev&&!p.title&&!p.text&&!p.ids.length&&!p.board?.some(b=>b.text||b.queries.length||b.sources.length))return false
 return !p.uid||originals.get(p.uid)!==fingerprint(p)
}
function persist(){
 if(loading)return
 pending=true
 clearTimeout(autosave)
 autosave=setTimeout(macFlush,430)
}
async function macFlush(){
 clearTimeout(autosave)
 if(writing&&!(await writing))return false
 if(!pending)return true
 if(paused)return false
 pending=false
 const changes=state.projects.filter(pendingProject).map(p=>{
   if(!p.uid){p.uid=uid();p.rev=0}
   sheet(p)
   const seeds=p.ids.flatMap(i=>material[i]?.evidence.map(e=>({url:e.s.url,platform:e.s.platform,title:caption(e.s),postedAt:e.c?.postedAt||e.s.postedAt,text:e.raw}))||[])
   return {p,sig:fingerprint(p),content:JSON.parse(JSON.stringify({...p,seeds}))}
 })
 const {projects,current,...prefs}=state
 const ui={...prefs,active:active()?.uid||'',calm}
 writing=(async()=>{
   try{
     const versions=await native('save',{projects:changes.map(x=>x.content),ui})
     for(const {p,sig} of changes){
       p.rev=versions[p.uid];p.updated=new Date().toISOString();originals.set(p.uid,sig)
     }
     if($('#status'))$('#status').textContent=pending?'保存中…':'已保存到本机'
     if($('#docID'))$('#docID').textContent=docName(active())
     return true
   }catch(e){
     pending=true;paused=true
     if($('#status'))$('#status').textContent='尚未保存'
     showConflict(e);return false
   }finally{writing=null}
 })()
 const ok=await writing
 return ok&&(pending?macFlush():true)
}
function showConflict(e){
 panelHtml('未能保存',`<p>${safe(e.message)}</p><div class="group">${control('retrySave','重试','solid')}${control('saveCopy','另存副本','light')}</div><textarea id="fallback" readonly>${safe([active().title,boardExport(active()),active().text].join('\n'))}</textarea>`)
}
function setProfile(info){
 profile=info
}
async function macBoot(){
 try{
   const data=await native('boot')
   setProfile(data.profile);unpack(data,true)
   loading=false;stack();booted=true
   if(data.open)await openLocal(data.open)
   if(!data.open&&!profile.enabled&&(!state.setupSeen||profile.needsKeys))await settings(false,!state.setupSeen)
   setInterval(macTick,2600)
   window.addEventListener('focus',macTick)
 }catch(e){main.innerHTML='<section class="empty"><p>'+safe(e.message)+'</p>'+control('reload','重新载入','solid')+'</section>'}
}
let refreshing=false
async function refreshBoards(){
 if(!await macFlush())return false
 const data=await native('snapshot')
 if(pending||writing)return false
 unpack(data,false)
 return true
}
async function macTick(){
 if(loading||ticking||refreshing||pending||writing||panel.open||paused||document.activeElement?.matches('input,textarea,select'))return
 ticking=true
 try{
  const d=await native('tick')
  if(d.switched){if(!pending&&!writing)location.reload();return}
  if(d.mode!==profile.mode||d.source!==profile.source||d.enabled!==profile.enabled){
    setProfile(await native('profile'))
    render(false)
  }
  if(d.open){await openLocal(d.open);return}
  if(d.stamp!==lastStamp){
    lastStamp=d.stamp
    const before=active(),order=state.projects.map(p=>p.uid).join()
    if(await refreshBoards()){
      if(page==='desk'&&(active()!==before||state.projects.map(p=>p.uid).join()!==order))desk()
      if(page==='saved')collection()
    }
  }
 }catch(e){warning(e)}
 finally{ticking=false}
}
async function requestBatch(body){
 const data=await native('collect',{body,archive:!$('#resultsDeep')})
 if(data.error)throw Error(data.error)
 return data
}
function docName(p){return p.uid?p.uid.slice(0,10)+' · v'+p.rev:'本机草稿'}
const useMonid=()=>Boolean(profile?.enabled)
function onlineButton(){
 return control(useMonid()?'online':'settings',symbol('search',15)+(useMonid()?' 搜新灵感':' 配置联网搜索'),'lib connect')
}
function macTools(p){
 return `<div class="macTools"><small id="docID">${docName(p)}</small>${p.uid?control('originals','查看依据','plain'):''}${control('agentBoard','交给 Agent 深入研究','plain')}${control(useMonid()?'aiBoard':'settings',useMonid()?(p.researched?'继续验证':'验证想法 '+symbol('spark',15)):'配置模型','light')}<span id="ideaSave">${ideaSaveButton(p)}</span></div>`
}
const oldNav=nav,oldDeep=actions.deep
nav=function(){
 oldNav()
 $('footer').innerHTML=control('catalog',symbol('layers',15)+' 本机档案','local')+control('about','样本说明','local')+control('settings',safe(profile?.account||'')+(useMonid()?' · 已配置':profile?.needsKeys?' · 待配置':' · 离线'),'local')
}
function macNew(){panel.close();page='desk';actions.create()}
function inputField(id,label,value='',type='text'){
 return `<label class="entry">${label}<input autocomplete="off" spellcheck="false" id="${id}" type="${type}" value="${safe(value)}"></label>`
}
function mountCards(t){
 t.rows.forEach(clean)
 t.ids=t.cards.map(card=>{
   const src=card.indices.map(i=>t.rows[i])
   const evidence=src.map(s=>{
     const voice=card.voices?.[s.key],comment=s.evidenceType==='comments'
     return {s,c:null,cn:shorten(voice||s.caption||caption(s),96),raw:s.caption||caption(s),
        label:(comment?'评论':'原文')+(voice?'意译':comment?'原文':'节选')}
   })
   const title=card.headline||shorten(card.text,48)
   const text=card.headline?card.text:card.text.length>48?card.text.slice(47):src.map(s=>platformName[s.platform]).join(' · ')+'   /   '+src.length+' 条依据'
   return material.push({agent:true,product:!!card.headline,area:card.area,support:card.support,live:!card.pitch,tag:card.scene||t.q,channels:uniq(src.map(s=>s.platform)),sources:src,
    title,text:shorten(text,90),idea:shorten(card.pitch||'这条原文反映了谁的困难？他们现在怎么解决？',62),refs:evidence,evidence,
    limit:card.limit||(card.headline?'产品假设尚待验证，请结合原文判断。':card.text),
    search:[card.scene||t.q,title,card.text,card.pitch,...src.map(s=>s.search)].join(' ')})-1
 })
}
function makeTrip(rec){
 const entries=Object.entries(rec.sources),order=entries.map(([k])=>k)
 const rows=entries.map(([k,e])=>({key:k,platform:e.platform,url:e.url,at:e.collected,postedAt:typeof e.published==='string'&&Number.isFinite(Date.parse(e.published))?e.published:null,
    title:e.title||'',caption:e.quote,evidenceType:e.evidence_type,total:e.evidence_type==='comments'?null:e.discussion??null,comments:[],selected:false,archived:true}))
 const raw=rec.data.cards?.length?rec.data.cards:entries.map(([id,e])=>({refs:[id],text:e.quote}))
 const cards=raw.map(c=>({...c,indices:c.refs.map(id=>order.indexOf(id)).filter(i=>i>=0)})).filter(c=>c.indices.length)
 if(!cards.length)throw Error('档案里还没有可打开的来源。')
 return {q:rec.title,rid:rec.id,raw:rec.data.raw_only,scoped:!!rec.data.discovery_topic,rows,cards,at:rec.data.created||rec.touched,errors:rec.data.coverage?.skipped||[]}
}
async function openLocal(id){
 if(!await refreshBoards())return
 const i=state.projects.findIndex(p=>p.uid===id)
 if(i>=0){panel.close();state.current=i;page='desk';persist();render();return}
 let t=state.trips.findIndex(x=>x.rid===id)
 if(t<0){
    const rec=await native('get',{id})
    if(rec.kind!=='signal')throw Error('此档案目前无法编辑。')
    const trip=makeTrip(rec)
    mountCards(trip);t=state.trips.push(trip)-1;persist()
 }else if(state.trips[t].raw===undefined){
    const rec=await native('get',{id})
    state.trips[t].raw=Boolean(rec.data.raw_only)
    persist()
 }
 actions.trip(t)
}
async function catalog(){
 if(!await refreshBoards())return
 panelHtml('本机档案',`<div class="row"><span class="hint">${safe(profile.account)} · ${localRecords.length} 份档案</span>${control('newMac','＋ 新草稿','light')}</div>
 <p id="nativeMessage"></p>${localRecords.map((r,i)=>control('localItem',safe(r.title)+'<small>'+(r.kind==='idea'?'四格':'灵感')+' · '+r.id.slice(0,10)+'</small>','trip',i)).join('')||'<p>从一张灵感卡开始，或让 Agent 创建草稿。</p>'}`)
}
function costHint(online=true){
 return '<p class="hint">'+(online?'使用 Monid 免费接口，并调用 ':'将相关原文发送给 ')+safe(profile.provider)+' / '+safe(profile.model)+'，模型可能计费。</p><p role="status" id="nativeMessage"></p>'
}
async function processing(op,args){
 if(refreshing||collecting)throw Error('已有任务在执行')
 if(!await macFlush())return
 refreshing=true
 const message=$('#nativeMessage')
 if(message)message.textContent='正在处理，结果会存到本机档案…'
 try{
   const r=await native(op,args)
   if(message?.isConnected&&panel.open)await openLocal(r.id)
   else notify('已保存到本机档案')
   if(r.data?.analysis_note)notify(r.data.analysis_note)
 }finally{refreshing=false}
}
Object.assign(actions,{
 catalog:attempt(catalog),
 reload(){location.reload()},
 retrySave:attempt(async()=>{paused=false;panel.close();await macFlush()}),
 saveCopy:attempt(async()=>{
   for(const p of state.projects.filter(pendingProject)){p.uid=uid();p.rev=0;p.title+=' · 副本'}
   paused=false;panel.close()
   if(await macFlush())await openLocal(active().uid)
 }),
 newMac:macNew,localItem:attempt(i=>openLocal(localRecords[i].id)),
 online:openDiscovery,
 originals:attempt(async()=>{
    if(!await macFlush())return
    const data=await native('get',{id:active().uid})
    panelHtml('草稿依据',Object.values(data.sources).map(e=>`<blockquote>${safe(e.quote)}<small>${safe(e.platform)}　${outlink(e)}</small></blockquote>`).join('')||'<p>还没有引用材料。</p>')
 }),
 deep(i){
   oldDeep(i)
   if(!useMonid()){
     $('#progress').insertAdjacentHTML('afterend',control('settings','配置联网验证','light'))
     return
   }
   $('#progress').insertAdjacentHTML('afterend','<section class="assist"><div class="group">'+control('localAI','AI 分析已有证据','light',i)+(useMonid()?control('followAI','AI 联网补查','solid',i):'')+'</div>'+costHint(false)+(useMonid()?'<small>联网补查还会使用 Monid 免费接口。</small>':'')+'</section>')
 },
 aiBoard:attempt(async()=>{
    if(!active().title?.trim()){ $('#title').focus(); throw Error('请先给想法起个名字') }
    if(active().researched){
      panelHtml('继续验证', '<p>这次想核实什么？</p>'+dimensions.map(([name],i)=>control('deep',name+symbol('right',15),'trip',i)).join(''))
      return
    }
    if(!await macFlush())return
    panelHtml('验证产品想法','<h2>'+safe(active().title)+'</h2><p>'+(useMonid()?'围绕这份草稿检索新资料':'只使用草稿已有的依据')+'，生成一版四格判断。旧版保存在本机档案中。</p>'+costHint(useMonid())+control('startAI','开始调研','solid'))
 }),
 analyzeTrip(){
   const t=state.trips[selectedTrip]
   if(!t?.rid||!t.raw||!useMonid())return
   panelHtml('用模型分析','<h2>'+safe(t.q)+'</h2>'+costHint(false)+control('confirmAnalysis','发送原文并分析','solid',selectedTrip))
 },
 confirmAnalysis:attempt(i=>startSearch({raw_id:state.trips[i].rid})),
 startAI:attempt(()=>processing('research',{id:active().uid,local:!useMonid()})),
 localAI:attempt(i=>follow(i,true)),followAI:attempt(i=>follow(i,false))
})
async function follow(i,local){
 const question=$('#collect input').value.trim()
 if(!question)throw Error('请输入要继续追查的问题。')
 if(!await macFlush())return
 if(!active().uid)throw Error('请先给想法起个名字。')
 await processing('deepen',{id:active().uid,section:sectionsByIndex[i],question,local})
}
const previousComment=commentButton
commentButton=(s,id)=>s.archived?'':previousComment(s,id)
