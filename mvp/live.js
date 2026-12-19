// The same file works offline. Only the local server provides a session token.
let sessionToken=window.webkit?.messageHandlers?.workbench||$('meta[name=session]')?.content
let onlineButton=()=>sessionToken?control('online',symbol('search',15)+' 联网搜灵感','lib connect'):''
let collecting=false
const shorten=(text,n)=>Array.from(text||'').length>n?Array.from(text).slice(0,n-1).join('')+'…':text
const ageDays=s=>s.postedAt?(Date.parse(s.at)-Date.parse(s.postedAt))/86400000:null
const inMonth=s=>ageDays(s)!==null&&ageDays(s)>=0&&ageDays(s)<=30
function bestFirst(a,b){
 const fresh=s=>inMonth(s)?2:s.postedAt?0:1
 return fresh(b)-fresh(a)||(b.total??-1)-(a.total??-1)||(b.views??-1)-(a.views??-1)
}
async function requestBatch(body){
 const response=await fetch('/collect',{method:'POST',headers:{'Content-Type':'application/json','X-Session-Token':sessionToken},body:JSON.stringify(body)})
 const data=await response.json()
 if(!response.ok||data.error)throw Error(data.error||'请求未完成')
 return data
}
function addExcerpt(s,c){
 const p=active(),quote=c?'“'+c.text+'”\n':''
 const body=[quote+platformName[s.platform]+' · '+caption(s),s.url].join('\n')
 if(!p.text.includes(body))p.text+=(p.text?'\n\n':'')+body
 persist();actions.desk();$('#note').focus();$('#note').scrollTop=$('#note').scrollHeight
}
// Keep numeric ids stable across restores, including existing saved sample cards.
function allSources(){
 const rows=new Map(dataset.map(s=>[s.url,s]))
 for(const t of state.trips)for(const s of t.rows)if(!rows.get(s.url)?.selected||s.selected)rows.set(s.url,s)
 return [...rows.values()]
}
function ideaFor(s,q){
 const title=caption(s),subject='「'+shorten(q,16)+'」'
 if(/how to|tutorial|guide|攻略|教程|怎么做/i.test(title))return '把'+subject+'的教程倒过来拍。先放最容易失败的一步，再揭晓成品。'
 if(/vs\.?\s|versus|compare|对比|比较|差别/i.test(title))return '隐去名字，先让大家凭细节盲选，再揭晓各自的代价。'
 if(/why |\?|？|求助|anyone/i.test(title))return '把这句提问交给新手和老手各答一次，把分歧最大的地方拍成上下集。'
 if(/list|top \d|best |推荐|清单|favorite/i.test(title))return '从这份清单里只留一个选择，找三个人讲讲他们舍不得删掉哪一个。'
 if(/fail|mistake|regret|problem|翻车|后悔|踩坑/i.test(title))return '从最后悔的一刻倒带，做一个能在关键时刻重新选择的互动故事。'
 if(/photo|camera|拍摄|摄影/i.test(title))return '沿着同一条街，用两种完全不同的视角拍一次，让观众猜它们在哪里交汇。'
 return [
   '把'+subject+'做成一段第一人称日记，只写镜头结束后的十分钟。',
   '把'+subject+'改成一个小游戏。玩家只能改变一条规则，会先改什么？',
   '围绕'+subject+'，把最好看的成品和最狼狈的幕后剪成同一条短片。',
   '用三张图讲'+subject+'，分别画下第一次、最熟练和决定放弃的那天。'
 ][[...title].reduce((v,c)=>v+c.codePointAt(0),0)%4]
}
function liveQuotes(s){
 const quotes=s.readable.slice().sort((a,b)=>(b.likes??-1)-(a.likes??-1)).slice(0,3)
 return [...quotes.map(c=>({s,c,cn:shorten(c.text,100),label:'评论原文',raw:c.text})),
    {s,c:null,cn:shorten(s.caption||caption(s),90),label:'原文节选',raw:caption(s)}]
}
function attachTrip(t){
 if(t.cards&&typeof mountCards==='function')return mountCards(t)
 t.ids=t.rows.map(s=>{
   clean(s)
   const title=caption(s).replace(/\s+/g,' ').trim()
   const text=s.caption&&s.caption!==title?s.caption.trim():[value(s.views,'播放'),votes(s,s.likes),value(s.total,'条评论')].filter(Boolean).join(' · ')
   const evidence=liveQuotes(s)
   return material.push({
     live:true,tag:t.q,title:shorten(title,66),text:shorten(text||'来自 '+platformName[s.platform]+' 的公开'+code(s),98),
     idea:ideaFor(s,t.q),limit:'这张线索卡来自一条公开'+code(s)+'，创作提示由本地规则生成。',sources:[s],channels:[s.platform],
     evidence,refs:evidence,search:t.q+' '+s.search
   })-1
 })
}
state.trips.forEach(attachTrip)
function searchBox(q,scope){
 return `<form class="lookup" id="collect"><input type="search" required placeholder="输入话题或关键词" aria-label="关键词" maxlength="100" value="${safe(q)}">${scope?'<button type="submit" value="local">本地搜</button>':''}${sessionToken?'<button type="submit" value="net">'+(scope?'联网搜':'搜新灵感 ↗')+'</button>':''}</form>
 <div class="hint">${sessionToken?'三平台 · 每次联网搜索最多 3 次免费调用':'可搜本机素材'}</div>
 <p role="status" id="progress"></p>`
}
function bindLookup(context){
 const form=$('#collect'),progress=$('#progress')
 form.onsubmit=async event=>{
   event.preventDefault()
   const q=form.querySelector('input').value.trim()
   if(!q)return
   const online=sessionToken&&(!context||event.submitter?.value==='net')
   if(collecting){progress.textContent='正在检索，请稍等';return}
   if(!online){
     const rows=allSources().filter(s=>match(s.search,q)).sort(bestFirst)
     showResults(context,q,rows,[]);return
   }
   collecting=true;progress.textContent='正在搜索 TikTok、YouTube 和 Reddit…'
   const view=()=>panel.open&&$('#collect')===form
   try{
    const {groups,rid}=await requestBatch({q})
    const errors=groups.filter(g=>g.error).map(g=>platformName[g.platform]+' · '+g.error)
    const rows=groups.flatMap(g=>g.items).filter(x=>x.title||x.caption).map(s=>({...s,comments:[],selected:false})).sort(bestFirst)
    if(!view()){
      if(rows.length){
        rows.forEach(clean)
        if(context)cacheResults(context,q,rows,errors)
        else{const trip={q,at:new Date().toISOString(),rows,errors,...(rid?{rid}:{})};attachTrip(trip);state.trips.push(trip);persist()}
      }
      notify(rows.length?(context?'已保留在原调研格':'已加入搜索记录'):'没有新素材');return
    }
    if(context){rows.forEach(clean);showResults(context,q,rows,errors);return}
    if(!rows.length){progress.textContent=errors.join(' / ')||'没有搜到素材，换个关键词试试。';return}
    const trip={q,at:new Date().toISOString(),rows,errors,...(rid?{rid}:{})}
    attachTrip(trip);state.trips.push(trip);persist()
    actions.trip(state.trips.length-1)
    if(errors.length)notify(errors.join(' / '))
   }catch(e){if(view())progress.textContent='未完成 · '+e.message}
   finally{collecting=false}
 }
}
function online(){
 if(!sessionToken)return
 const q=$('#q')?.value.trim()||state.trips[selectedTrip]?.q||''
 panelHtml('联网搜灵感',searchBox(q,false)+(state.trips.length?historyList():''))
 bindLookup(null);$('#collect input').select()
}
function historyList(){
 return '<h3>最近搜索</h3>'+state.trips.map((t,i)=>control('trip',safe(t.q)+'<small>'+shortDate(t.at)+' · '+t.ids.length+' 张'+(t.errors.length?' · 部分平台未返回':'')+'</small>','trip',i)).reverse().join('')
}
function commentButton(s,id){
 return !sessionToken||s.selected||s.total===0||!s.key||index.has(s.key)?'':control('loadComments','取评论 · 1 次免费','light',id)
}
let quoteSources=[]
function quoteIndex(s,c){
 let i=quoteSources.indexOf(s)
 if(i<0)i=quoteSources.push(s)-1
 return i*100+s.readable.indexOf(c)
}
Object.assign(actions,{
 online,history(){panelHtml('搜索记录',historyList())},
 trip(i){panel.close();channel='';selectedTrip=i;stack()},
 async loadComments(id){
   const live=id>=0,s=live?material[id].sources[0]:research.rows[-id-1]
   if(collecting||s.selected)return
   const el=$('[data-act="loadComments"][data-id="'+id+'"]')
   collecting=true;el.textContent='正在取评论…'
   try{
     const data=await requestBatch({platform:s.platform,key:s.key,url:s.url})
     s.comments=data.comments;s.selected=true;clean(s);persist()
     const row=material.find(a=>a.live&&a.sources[0]===s)
     if(row){
        row.search=row.tag+' '+s.search
        row.refs=row.evidence=liveQuotes(s)
        if(page==='discover'&&material[cards[pos]]===row){
           side=0;$('.companion').innerHTML=companion()+$('.pass').outerHTML
        }
     }
     if(el.isConnected&&panel.open){
       if(live)detail(id)
       else refreshRow(-id-1)
     }
   }catch(e){el.textContent=e.message+' · 重试'}
   finally{collecting=false}
 },
 quote(i){
   const s=quoteSources[Math.floor(i/100)],c=s.readable[i%100]
   if($('#resultsDeep'))pinEvidence(s,c)
   else addExcerpt(s,c)
 }
})
