// Private desktop bridge. No HTTP service or shell evaluation.
const onWindows=typeof windowsPipe==='function'
const pipe=onWindows?windowsPipe():window.webkit.messageHandlers.workbench
const vaultName=onWindows?'Windows 凭据管理器':'macOS 钥匙串'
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
 const current=first?data.ui.active:active()?.uid
 if(first){
   Object.assign(state,data.ui)
   calm=data.ui.calm??calm
   document.body.classList.toggle('calm',calm)
   state.trips.forEach(attachTrip)
 }
 const empty=state.projects.filter(p=>!p.rev&&!p.title&&!p.text&&!p.ids.length&&!p.board?.some(b=>b.text||b.sources.length))
 state.projects=data.projects.length?[...data.projects,...(first?[]:empty)]:empty.length?empty:[project()]
 state.current=Math.max(0,state.projects.findIndex(p=>p.uid===current))
 originals.clear()
 for(const p of state.projects)if(p.uid)originals.set(p.uid,fingerprint(p))
}
function pendingProject(p){
 if(!p.rev&&!p.title&&!p.text&&!p.ids.length&&!p.board?.some(b=>b.text||b.queries.length||b.sources.length))return false
 return !p.uid||originals.get(p.uid)!==fingerprint(p)
}
persist=function(){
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
       p.rev=versions[p.uid];originals.set(p.uid,sig)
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
 sessionToken=profile.mode==='api'?pipe:null
}
async function macBoot(){
 try{
   const data=await native('boot')
   setProfile(data.profile);unpack(data,true)
   durable=true;loading=false;stack();booted=true
   if(data.open)await openLocal(data.open)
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
  if(d.mode!==profile.mode){
    setProfile(await native('profile'))
    render(false)
  }
  if(d.open){await openLocal(d.open);return}
  if(d.stamp!==lastStamp){
    lastStamp=d.stamp
    const before=active()?.uid,rev=active()?.rev
    if(await refreshBoards()&&page==='desk'&&(active()?.uid!==before||active()?.rev!==rev))desk()
  }
 }catch(e){warning(e)}
 finally{ticking=false}
}
requestBatch=async body=>{
 const data=await native('collect',{body,archive:!$('#resultsDeep')})
 if(data.error)throw Error(data.error)
 return data
}
function docName(p){return p.uid?p.uid.slice(0,10)+' · v'+p.rev:'本机草稿'}
const useAgent=()=>profile?.mode==='agent'
const originalOnlineButton=onlineButton
onlineButton=()=>useAgent()?control('agentSearch',symbol('spark',15)+' 让 Agent 搜','lib connect'):originalOnlineButton()
function macTools(p){
 return `<div class="macTools"><small id="docID">${docName(p)}</small>${p.uid?control('originals','查看依据','plain'):''}${useAgent()?control('agentBoard','让 Agent 调研','light'):control('aiBoard',p.researched?'继续调研':'AI 四格调研 '+symbol('spark',15),'light')}</div>`
}
const oldNav=nav,oldSettings=actions.settings,oldDeep=actions.deep,oldOnline=actions.online
nav=function(){
 oldNav()
 $('footer').innerHTML=control('catalog',symbol('layers',15)+' 本机档案','local')+control('settings',symbol('spark',14)+' 接入方式 · '+(useAgent()?'Agent':'API'),'local agentEntry')+control('about',summary(),'local')+control('settings',safe(profile?.account||''),'local')
}
function macNew(){panel.close();page='desk';actions.create()}
function inputField(id,label,value='',type='text'){
 return `<label class="entry">${label}<input autocomplete="off" spellcheck="false" id="${id}" type="${type}" value="${safe(value)}"></label>`
}
function mountCards(t){
 t.rows.forEach(clean)
 t.ids=t.cards.map(card=>{
   const src=card.indices.map(i=>t.rows[i])
   const evidence=src.map(s=>({s,c:null,cn:shorten(s.caption||caption(s),96),raw:s.caption||caption(s),label:'原文节选'}))
   const title=shorten(card.text,48)
   return material.push({agent:true,live:!card.pitch,tag:t.q,channels:uniq(src.map(s=>s.platform)),sources:src,
    title,text:shorten(card.text.length>48?card.text.slice(47):src.map(s=>platformName[s.platform]).join(' · ')+'   /   '+src.length+' 条依据',90),
    idea:shorten(card.pitch||ideaFor(src[0],t.q),62),refs:evidence,evidence,limit:card.limit||card.text,
    search:[t.q,card.text,card.pitch,...src.map(s=>s.search)].join(' ')})-1
 })
}
function makeTrip(rec){
 const entries=Object.entries(rec.sources),order=entries.map(([k])=>k)
 const rows=entries.map(([k,e])=>({key:k,platform:e.platform,url:e.url,at:e.collected,postedAt:typeof e.published==='string'&&Number.isFinite(Date.parse(e.published))?e.published:null,
    title:e.title||'',caption:e.quote,total:e.discussion??null,comments:[],selected:false,archived:true}))
 const raw=rec.data.cards?.length?rec.data.cards:entries.map(([id,e])=>({refs:[id],text:e.quote}))
 const cards=raw.map(c=>({...c,indices:c.refs.map(id=>order.indexOf(id)).filter(i=>i>=0)})).filter(c=>c.indices.length)
 if(!cards.length)throw Error('档案里还没有可打开的来源。')
 return {q:rec.title,rid:rec.id,rows,cards,at:rec.data.created||rec.touched,errors:[]}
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
 forgetKey:attempt(async i=>{
    const b=$('[data-act=forgetKey][data-id="'+i+'"]')
    if(!b.dataset.again){b.dataset.again='1';b.textContent='确认移除这把本机密钥？';return}
    await native('forget',{kind:i?'model':'monid'});await settings()
 }),
 reload(){location.reload()},
 retrySave:attempt(async()=>{paused=false;panel.close();await macFlush()}),
 saveCopy:attempt(async()=>{
   for(const p of state.projects.filter(pendingProject)){p.uid=uid();p.rev=0;p.title+=' · 副本'}
   paused=false;panel.close()
   if(await macFlush())await openLocal(active().uid)
 }),
 newMac:macNew,localItem:attempt(i=>openLocal(localRecords[i].id)),
 online(){
    oldOnline()
    $('#progress').insertAdjacentHTML('afterend','<section class="assist">'+control('signalAI',symbol('spark',14)+' 联网搜并用 AI 提炼','light')+costHint()+'</section>')
 },
 signalAI:attempt(async()=>{
    const input=$('#collect input'),q=input.value.trim()
    if(!q){input.focus();throw Error('先输入一个话题')}
    await processing('search',{q})
 }),
 originals:attempt(async()=>{
    if(!await macFlush())return
    const data=await native('get',{id:active().uid})
    panelHtml('草稿依据',Object.values(data.sources).map(e=>`<blockquote>${safe(e.quote)}<small>${safe(e.platform)}　${outlink(e)}</small></blockquote>`).join('')||'<p>还没有引用材料。</p>')
 }),
 deep(i){
   oldDeep(i)
   if(useAgent()){
     $('#progress').insertAdjacentHTML('afterend','<div class="group">'+control('agentDeep','让 Agent 追查这一格','light',i)+'</div>')
     return
   }
   $('#progress').insertAdjacentHTML('afterend','<section class="assist"><div class="group">'+control('localAI','AI 分析已有证据','light',i)+control('followAI','AI 联网补查','solid',i)+'</div>'+costHint(false)+'<small>联网补查还会使用 Monid 免费接口。</small></section>')
 },
 aiBoard:attempt(async()=>{
    if(!active().title?.trim()){ $('#title').focus(); throw Error('请先给想法起个名字') }
    if(active().researched){actions.deep(0);return}
    if(!await macFlush())return
    panelHtml('AI 四格调研','<h2>'+safe(active().title)+'</h2><p>围绕这份草稿检索新资料，生成一版四格判断。旧版保存在本机档案中。</p>'+costHint()+control('startAI','开始调研','solid'))
 }),
 startAI:attempt(()=>processing('research',{id:active().uid})),
 localAI:attempt(i=>follow(i,true)),followAI:attempt(i=>follow(i,false))
})
async function follow(i,local){
 const question=$('#collect input').value.trim()
 if(!question)throw Error('请输入要继续追查的问题。')
 if(!await macFlush())return
 if(!active().uid)throw Error('请先给想法起个名字。')
 await processing('deepen',{id:active().uid,section:sectionsByIndex[i],question,local})
}
const previousMotion=actions.motion
actions.motion=()=>{previousMotion();persist()}
const previousComment=commentButton
commentButton=(s,id)=>s.archived?'':previousComment(s,id)
