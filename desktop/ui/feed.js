// A deck owns one pending request. Rendering, opening a record, sorting and
// filtering never start a request. Only an actual forward gesture can do so.
let deck={forward:[]}
function finished(){return cards.length>0&&seen.size===cards.length}
function canRefill(){return useMonid()&&!query&&profile.auto&&!state.trips[selectedTrip]?.raw}
function deckLabel(){
 if(!finished())return ['再抽一张','<b>'+(cards.length-seen.size)+'</b><i>/</i>'+cards.length+(deck.loading?' · 准备下一批':deck.next!=null?' · 新卡已备好':' 张待抽')]
 const end='已翻完 '+cards.length+' 张'
 if(query)return ['回到综合',end]
 if(!useMonid())return ['配置联网搜索',end]
 if(!canRefill())return ['回到综合',end]
 if(deck.loading)return [deck.advance?'正在取卡…':'再抽一张',safe(deck.stage||'正在检索公开讨论')]
 if(deck.next!=null)return ['再抽一张','下一批 · '+state.trips[deck.next].ids.length+' 张新卡']
 if(deck.empty)return ['换一批','暂无新机会']
 if(deck.error)return ['重新加载','下一批加载失败']
 return ['再抽一张',end]
}
function updatePile(){
 if(page!=='discover'||!$('.pile'))return
 const [label,hint]=deckLabel()
 $('.remaining').innerHTML=hint
 $('.draw').innerHTML=symbol('shuffle',17)+label
 $('.stack').setAttribute('aria-label',label)
 $('.pile').setAttribute('aria-busy',String(!!deck.loading))
}
function restoreDeck(snapshot,mode){
 deck=snapshot.deck
 selectedTrip=snapshot.selectedTrip
 cards=snapshot.cards
 seen=snapshot.seen
 historyStack=snapshot.historyStack
 pos=snapshot.pos
 flightMode=mode;side=0;anim=true;discover()
}
function enterBatch(){
 if(deck.after){restoreDeck(deck.after,'next');return}
 const before={deck,selectedTrip,cards,seen,historyStack,pos}
 selectedTrip=deck.next
 stack('',topic,before)
 // A one-card deck has no second card on which to trigger prefetch.
 if(finished())requestBatchAfterDeck(false)
}
async function requestBatchAfterDeck(advance){
 if(!canRefill()||cards.length-seen.size>5)return
 const current=deck
 if(current.next!=null){if(advance)enterBatch();return}
 if(current.loading){current.advance||=advance;updatePile();return}
 if(!advance&&(current.empty||current.error))return
 if(collecting||refreshing){if(advance)notify('还有任务在执行，请稍后再抽');return}
 const batch=state.trips[selectedTrip]?.rid
 current.loading=true
 current.advance=advance
 collecting=true
 updatePile()
 try{
   if(!await macFlush()||deck!==current||!canRefill()||page!=='discover')return
   const result=await getProducts(current.retry?{raw_id:current.retry}:{batch,channel,auto:!advance,samples:dataset.map(s=>s.url)},stage=>{
     current.stage=stage
     if(deck===current)updatePile()
   })
   if(result.failed){
     current.retry=result.raw_id
     throw Error(result.failed)
   }
   current.retry=null
   if(result.empty){
     current.empty=true
     current.error=false
     return
   }
   current.next=storeProducts(result.record)
   if(current!==deck&&page==='discover'&&!panel.open)discover()
 }catch(err){
   current.error=true
   current.empty=false
   if(deck===current&&page==='discover')notify(err.message||'暂时无法获取新原文')
 }finally{
   current.loading=false
   collecting=false
   if(deck===current&&page==='discover'){
     updatePile()
     if(current.advance&&current.next!=null&&canRefill()&&!panel.open&&finished())enterBatch()
   }
 }
}
function drawAfterDeck(){
 if(query||useMonid()&&!canRefill()){actions.home();return}
 if(!useMonid()){actions.settings();return}
 requestBatchAfterDeck(true)
}
function forwardCard(random=false){
 if(!cards.length)return
 if(!random&&deck.forward.length){turn(deck.forward.pop(),'forward');return}
 if(finished()){drawAfterDeck();return}
 deck.forward=[]
 if(!random){
   let next=(pos+1)%cards.length
   while(seen.has(cards[next]))next=(next+1)%cards.length
   turn(next);return
 }
 let options=cards.filter(id=>!seen.has(id))
 const preferred=options.filter(id=>!state.skip.includes(id))
 if(preferred.length)options=preferred
 if(!query&&topic===0&&!state.trips[selectedTrip]?.scoped){
   const varied=options.filter(id=>cardArea(id)!=='电商')
   if(varied.length)options=varied
   const other=options.filter(id=>cardArea(id)!==cardArea(cards[pos]))
   if(other.length)options=other
 }
 turn(cards.indexOf(options[Math.floor(Math.random()*options.length)]),'draw')
}
function previousCard(){
 if(!cards.length)return
 deck.advance=false
 if(historyStack.length){
   deck.forward.push(pos)
   pos=historyStack.pop()
 }else if(deck.before){
   deck.before.deck.after={deck,selectedTrip,cards,seen,historyStack,pos}
   restoreDeck(deck.before,'prev');return
 }else return
 flightMode='prev';side=0;anim=true;discover()
}

// A short poll only reads local job state. It never resubmits a provider request.
async function getProducts(args,onStage){
 const {job}=await native('discovery_start',args)
 while(true){
   const result=await native('discovery_status',{job})
   if(!result.pending)return result
   onStage(result.stage)
   await new Promise(resolve=>setTimeout(resolve,650))
 }
}
function storeProducts(record){
 const known=state.trips.findIndex(t=>t.rid===record.id)
 if(known>=0)return known
 const trip=makeTrip(record)
 mountCards(trip)
 const i=state.trips.push(trip)-1
 persist()
 return i
}
function openDiscovery(){
 if(!useMonid()){actions.settings();return}
 const q=$('#q')?.value.trim()||''
 panelHtml('搜新灵感',`<section class="serviceHero">
 <span>${star('stamp')} ${channel?platformName[channel]:'Reddit · YouTube · TikTok'}</span>
 <h2>最近想了解什么问题？</h2>
 <form class="lookup" id="collect"><input type="search" aria-label="话题" placeholder="输入话题，留空探索不同领域" maxlength="100" value="${safe(q)}"><button type="submit">找灵感 ↗</button></form>
 <p class="hint">留空时从公开求助、吐槽里找新问题，也会顺着近期和收藏卡片中的公开词组继续搜。输入话题后只沿该方向找。普通搜索和续卡只用 Monid 零报价接口。每批先筛原帖，再结合评论提炼，最多调用两次模型，可能计费。</p>
 <details class="trending"><summary>直接看平台热门 · 单次付费</summary>
 <p>不使用上面的关键词。选一个平台查看费用，确认后才会请求。</p>
 <div>${Object.keys(platformName).filter(k=>!channel||k===channel).map(k=>'<button type="button" class="light" data-trend="'+k+'">'+platformName[k]+'</button>').join(' ')}</div>
 <div id="trendQuote"></div></details>
 <p id="nativeMessage" role="status"></p></section>${state.trips.length?historyList():''}`)
 const form=$('#collect')
 form.onsubmit=e=>{e.preventDefault();attempt(startSearch)({q:form.querySelector('input').value.trim(),channel,samples:dataset.map(s=>s.url)})}
 const quote=$('#trendQuote')
 for(const b of panel.querySelectorAll('[data-trend]'))b.onclick=attempt(async()=>{
   if(collecting||refreshing)return
   const platform=b.dataset.trend
   quote.replaceChildren()
   const offer=await native('trend_quote',{channel:platform})
   if(!quote.isConnected)return
   const p=document.createElement('p'),ok=document.createElement('button'),cancel=document.createElement('button')
   p.textContent=offer.label+' · '+offer.provider+' · 单次上限 US$'+offer.cap+'。'+(platform==='tiktok'?'推荐样本可能来自近三个月，不限地区。':'')+'可能没有合适的产品机会。筛选和提炼的模型费用另计，自动续卡只用 Monid 零报价接口。'
   ok.className='solid'
   ok.textContent='确认付费取一次'
   ok.onclick=attempt(async()=>{
     if(collecting||refreshing)return
     quote.replaceChildren()
     await startSearch({channel:platform,trend_ticket:offer.ticket,samples:dataset.map(s=>s.url)})
   })
   cancel.className='plain'
   cancel.textContent='取消'
   cancel.onclick=()=>quote.replaceChildren()
   quote.replaceChildren(p,ok,cancel)
 })
 $('.trending').ontoggle=e=>{if(!e.target.open)quote.replaceChildren()}
 form.querySelector('input').select()
}
async function startSearch(args){
 if(collecting||refreshing)throw Error('正在准备另一批资料，请稍后再试。')
 const msg=$('#nativeMessage'),submit=$('#collect button')||$('[data-act=confirmAnalysis]')
 const visible=()=>panel.open&&msg.isConnected
 collecting=true
 if(submit)submit.disabled=true
 msg.textContent='正在准备，可关闭窗口继续浏览…'
 try{
   if(!await macFlush()||!visible())return
   const result=await getProducts(args,stage=>{if(visible())msg.textContent=stage+'，可关闭窗口继续浏览…'})
   if(result.empty||result.failed){
     const detail=result.failed||result.reason
     if(visible()){
       msg.textContent=detail
       if(result.raw_id){
         const b=document.createElement('button')
         b.className='plain'
         b.textContent='查看本批原文'
         b.onclick=attempt(()=>openLocal(result.raw_id))
         msg.append(' ',b)
       }
     }else notify(detail)
     return
   }
   const i=storeProducts(result.record)
   if(visible()){
     actions.trip(i)
     if(result.cached)notify('原文相同，已复用此前的分析')
   }else{
     notify('已把新卡片放入搜索记录')
     if(page==='discover'&&!panel.open)discover()
   }
 }catch(e){
   if(visible())msg.textContent=e.message
   else notify(e.message)
 }finally{
   collecting=false
   if(submit)submit.disabled=false
 }
}
