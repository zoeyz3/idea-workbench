// Keep the original numeric card bookmarks. Idea bookmarks point at editable
// drafts by uid, so a later edit never creates a second copy in the pool.
let poolFilter=0
const inPool=p=>Boolean(p.uid&&state.savedIdeas[p.uid])
const poolCount=()=>state.saved.length+state.projects.filter(inPool).length
function ideaSaveButton(p){
 const saved=inPool(p)
 return control('saveIdea',symbol(saved?'tick':'bookmark',16)+(saved?'已收入灵感池':'收入灵感池'),saved?'light marked':'solid','',saved?'移出灵感池，保留草稿':'收入灵感池')
}
function ideaControl(action,p,body,style){
 return `<button data-act="${action}" data-uid="${safe(p.uid)}" class="${style}">${body}</button>`
}
function relatedIdeas(id){
 const linked=state.projects.filter(p=>p.uid&&p.ids.includes(id))
 const p=active()
 const add=!p.ids.includes(id)&&(p.title.trim()||p.ids.length||p.text.trim()||p.board?.some(b=>b.text.trim()))
 if(!linked.length&&!add)return ''
 return `<section class="relatedIdeas">
   ${linked.length?'<h3>关联想法</h3>'+linked.map(item=>ideaControl('openIdea',item,safe(item.title||'未命名想法')+symbol('arrow',15),'trip')).join(''):''}
   <div class="group">${linked.length?control('branchIdea',symbol('add',14)+'从这条灵感新建想法','plain',id):''}
   ${add?control('clip','加入「'+safe(shorten(p.title||'当前想法',14))+'」','plain',id):''}</div>
 </section>`
}
function ideaTile(p){
 const preview=p.text.trim()||p.board[3].text.trim()||p.board.find(b=>b.text.trim())?.text||''
 const stamp=p.updated||state.savedIdeas[p.uid]
 const date=new Date(stamp).toLocaleDateString('zh-CN',{year:'numeric',month:'2-digit',day:'2-digit'})
 const body=`<span class="ideaTop">${symbol('spark',17)} 想法</span>
  <strong>${safe(p.title.trim()||'未命名想法')}</strong>
  <span class="ideaPreview">${safe(shorten(preview,120))}</span>
  <span class="ideaMeta">${p.ids.length?'关联 '+p.ids.length+' 条灵感 · ':''}${date} 更新</span>`
 return `<div class="ideaTile">${ideaControl('openIdea',p,body,'ideaCover')}
   <div class="row">${ideaControl('removeIdea',p,'移出灵感池','plain')}${ideaControl('openIdea',p,'继续磨想法 '+symbol('arrow',14),'plain')}</div></div>`
}
function batchBookmark(entry){
 const i=typeof entry?.rid==='string'?state.trips.findIndex(t=>t.rid===entry.rid):-1
 const trip=state.trips[i]
 const title=trip?.q||'旧收藏'
 const action=trip?'data-act="trip" data-id="'+i+'"':'data-act="catalog"'
 return `<div class="ideaTile"><button class="ideaCover batchBookmark" ${action}>
   <span class="ideaTop">${symbol('layers',17)} 旧收藏</span>
   <strong>${safe(shorten(title,45))}</strong>
   <span class="ideaPreview">这条收藏缺少单张卡片的编号。${trip?'可从原批次找回并重新收藏。':'可在本机档案中查找。'}</span>
   <span class="ideaMeta">${trip?'查看原批次 · '+trip.ids.length+' 张':'打开本机档案'} ↗</span>
 </button></div>`
}
function inspirationTile(id){
 if(!isCardId(id))return batchBookmark(id)
 return `<div><button class="pocket" data-act="detail" data-id="${id}" aria-label="查看灵感依据">${face(id,true)}</button>
 <div class="row">${control('save','移出灵感池','plain',id)}${control('one','去磨想法 '+symbol('arrow',14),'plain',id)}</div></div>`
}
function collection(){
 const ideas=state.projects.filter(inPool)
 const counts=[state.saved.length+ideas.length,state.saved.length,ideas.length]
 const tabs=['全部','灵感','想法'].map((label,i)=>
   `<button data-act="filterPool" data-id="${i}" aria-pressed="${poolFilter===i}">${label}<small>${counts[i]}</small></button>`).join('')
 const entries=[]
 if(poolFilter!==2)for(const id of state.saved)entries.push({id,at:isCardId(id)?state.cardSavedAt[id]||0:0})
 if(poolFilter!==1)for(const p of ideas)entries.push({p,at:state.savedIdeas[p.uid]})
 entries.sort((a,b)=>b.at-a.at)
 const empty=['遇到值得留下的灵感或想法，点「收入灵感池」。','在「找灵感」里，把喜欢的卡片收入灵感池。','在「磨想法」里点「收入灵感池」，把值得继续研究的想法留在这里。']
 main.innerHTML=`<section class="album"><div class="row poolHead"><h2>灵感池</h2><div class="poolFilters" role="group" aria-label="按类型筛选">${tabs}</div></div>
 ${entries.length?'<section class="albumgrid">'+entries.map(e=>e.p?ideaTile(e.p):inspirationTile(e.id)).join('')+'</section>':
   '<div class="empty">'+star('emblem')+'<p>'+empty[poolFilter]+'</p>'+(poolFilter===2?control('desk','去磨想法','primary'):control('discover','去找灵感','primary'))+'</div>'}</section>`
}
async function bookmarkIdea(p){
 if(!p)return
 const remove=inPool(p)
 if(remove)delete state.savedIdeas[p.uid]
 else{
   if(!p.title.trim()&&!p.ids.length&&!p.text.trim()&&!p.board.some(b=>b.text.trim()||b.sources.length)){
     $('#title').focus()
     notify('先写下一个想法，再收入灵感池')
     return
   }
   if(!p.uid){p.uid=uid();p.rev=0}
   state.savedIdeas[p.uid]=Date.now()
   if(poolFilter===1)poolFilter=0
 }
 persist()
 nav()
 if(page==='saved')collection()
 if(page==='desk')$('#ideaSave').innerHTML=ideaSaveButton(active())
 if(await macFlush())notify(remove?'已移出灵感池，草稿仍保留':'想法已收入灵感池')
}
Object.assign(actions,{
 filterPool(i){poolFilter=i;collection()},
 saveIdea:attempt(()=>bookmarkIdea(active())),
 removeIdea:attempt(id=>bookmarkIdea(state.projects.find(p=>p.uid===id))),
 openIdea(id){
   const i=state.projects.findIndex(p=>p.uid===id)
   if(i<0){notify('找不到这份想法，请重新打开灵感池');return}
   state.current=i
   persist()
   actions.desk()
 },
 branchIdea(id){clip([id],true,true)}
})
