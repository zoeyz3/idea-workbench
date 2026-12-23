
const {logs,dataset}=batch
const shortDate=t=>t?new Date(t).toISOString().slice(0,10).replaceAll('-','.'):'未返回'
const batchTime=logs.map(l=>l.at).sort().at(-1)
const uniq=xs=>Array.from(new Set(xs))
const norm=x=>String(x??'').toLowerCase().replace(/\s/g,'')
const valid=c=>c.text?.trim()&&!/^\[(removed|deleted)\]$/i.test(c.text.trim())
const caption=s=>s.title||s.caption||'未提供标题'
const code=s=>s.platform==='reddit'?'帖子':'视频'
const value=(n,unit)=>Number.isFinite(n)?pretty(n)+' '+unit:''
const number=(n,unit)=>value(n,unit)||unit+'数未返回'
const votes=(s,n)=>value(n,s.platform==='reddit'?'分':'赞')
const stampText=t=>t?shortDate(t):'日期未返回'
const rawCount=dataset.reduce((n,s)=>n+s.comments.length,0)
dataset.forEach(clean)
function clean(item){
 const kept=new Set()
 item.readable=item.comments.filter(c=>{
   const k=norm(c.text)
   if(!valid(c)||kept.has(k))return false
   kept.add(k);return true
 })
 item.search=[item.title,item.caption,item.subreddit,platformName[item.platform],...item.readable.map(c=>c.text)].join(' ')
}
const index=new Map(dataset.map(r=>[r.key,r]))
function prepare(row){
 const sources=uniq(row.refs.map(r=>index.get(r[0])))
 const channels=uniq(sources.map(s=>s.platform))
 const evidence=row.refs.map(([key,n,cn,label])=>{
   const s=index.get(key),c=n===null?null:s.comments[n]
   return {s,c,cn,label,raw:c?c.text:caption(s)}
 })
 return {...row,product:true,sources,channels,evidence,search:[row.title,row.text,row.idea,row.tag,row.keys,...channels.map(c=>platformName[c]),...evidence.flatMap(e=>[caption(e.s),e.raw,e.cn])].join(' ')}
}
const material=findings.map(prepare)
const isCardId=id=>Number.isSafeInteger(id)&&id>=0&&id<material.length
const project=()=>({title:'',text:'',ids:[]})
const state={trips:[],saved:[],cardSavedAt:{},savedIdeas:{},projects:[project()],current:0,views:[],read:[],skip:[]}
const active=()=>state.projects[state.current]
let page='discover',topic=0,channel='',query='',toastTimer
const summary=()=>shortDate(batchTime)+' 采集 · 数据报告 ↗'
function origin(id){
 const a=material[id]
 return `<span class="origin">${a.channels.map(p=>logo(p,18)).join('')}<b>${safe(shorten(a.tag,10))}</b><i></i>${a.agent?(a.live?'原文':'灵感卡'):a.live?'联网线索':a.sources.length>1?(a.channels.length>1?'跨平台':'多条来源'):'单条讨论'}</span>`
}
function stats(id){
 const row=material[id],n=row.evidence.filter(e=>e.c).length
 if(row.agent&&!row.live)return '<span class="metrics">'+(row.support?.sources??uniq(row.sources.map(s=>s.url)).length)+' 个来源 · '+row.evidence.length+' 条摘录</span>'
 if(row.live){const s=row.sources[0];return '<span class="metrics">'+number(s.total,'评论')+' · '+stampText(s.postedAt)+'</span>'}
 return `<span class="metrics"><span>${symbol('layers',15)} ${row.sources.length} 条来源</span><span>${symbol('comment',14)} 引用 ${n} 条评论</span></span>`
}
const labels=['推荐','最新发布','评论最多']
let selectedTrip=-1
function filters(){
 const tabs=labels.map((name,i)=>control('select',name,topic===i?'on':'',i)).join('')
 const choices=Object.entries({'':'全部平台',...platformName}).map(([k,s])=>`<option value="${k}" ${channel===k?'selected':''}>${s}</option>`).join('')
 const history=state.trips.length?control('history',symbol('layers',15)+' 搜索记录','lib'):''
 const current=selectedTrip>=0?control('home',safe(shorten(state.trips[selectedTrip].q,18))+(state.trips[selectedTrip].scoped?' · 回到综合 ':' ')+symbol('close',13),'topicPill','','回到全部灵感'):''
 return `<section class="filters"><div class="chips">${tabs}</div><label class="select"><select aria-label="平台">${choices}</select>${symbol('down',15)}</label>${control('library',symbol('list',15)+' 素材库','lib')}${history}${onlineButton()}</section>${current?'<div class="tripLine">'+current+(state.trips[selectedTrip]?.raw&&state.trips[selectedTrip].rid?(useMonid()?control('analyzeTrip','提炼产品机会','light'):''):'')+'</div>':''}`
}
function match(text,term){return term.trim().toLowerCase().split(/\s+/).every(w=>norm(text).includes(w))}
function localSearch(q){selectedTrip=-1;stack(q,topic)}
// Old cards can have different task names for the same kind of seller.
function cardArea(id){
 const a=material[id]
 if(a.area)return a.area
 return merchantPattern.test([a.tag,a.title,a.text,a.idea,...(a.sources||[]).flatMap(s=>[s.title,s.caption,s.url])].join(' '))?'电商':a.tag
}
function mixTopics(ids){
 // Interleave cached batches without changing card IDs, bookmarks or each topic's recency.
 const groups=new Map()
 for(const id of ids){
   const tag=cardArea(id)
   if(!groups.has(tag))groups.set(tag,[])
   groups.get(tag).push(id)
 }
 const mixed=[]
 for(let i=0;groups.size;i++){
   for(const [tag,group] of groups){
     mixed.push(group[i])
     if(i+1===group.length)groups.delete(tag)
   }
 }
 return mixed
}
function stack(value='',idx=0,before=null){
 deck={before,forward:[]}
 if(booted)flightMode='draw'
 page='discover';query=value.trim();topic=idx;side=pos=0;seen=new Set();historyStack=[]
 const trip=state.trips[selectedTrip]
 const homeFeed=!trip&&!query&&idx===0
 const history=trip?[]:state.trips.slice().reverse().filter(t=>query||(!t.raw&&(!homeFeed||!t.scoped)))
 const pool=trip?trip.ids:[...history.flatMap(t=>t.ids),...findings.map((_,i)=>i)]
 const urls=new Set()
 cards=pool.filter(i=>{
  const a=material[i]
  if((channel&&!a.channels.includes(channel))||!match(a.search,query))return false
  if(a.live&&!a.agent){const u=a.sources[0].url;if(urls.has(u))return false;urls.add(u)}
  return true
 })
 const score=i=>Math.max(...material[i].sources.filter(s=>!channel||s.platform===channel).map(s=>idx===1?(Date.parse(s.postedAt)||0):(s.total??-1)))
 cards.sort((a,b)=>idx?score(b)-score(a):Number(state.skip.includes(a))-Number(state.skip.includes(b)))
 if(homeFeed){
   const skipped=new Set(state.skip)
   cards=[...mixTopics(cards.filter(id=>!skipped.has(id))),...mixTopics(cards.filter(id=>skipped.has(id)))]
   const stores=cards.filter(id=>cardArea(id)==='电商')
   const other=cards.filter(id=>cardArea(id)!=='电商')
   // Limit old recommendations too. Keep the original IDs in search, history and the pool.
   if(canRefill()){
     const previous=new Set(state.views)
     const fresh=other.filter(id=>!previous.has(id))
     cards=fresh.length?fresh:other.slice(0,6)
     const unseen=stores.find(id=>!previous.has(id))
     if(unseen!=null&&cards.length>=2)cards.push(unseen)
   }else cards=other.concat(stores.slice(0,1))
   if(!cards.length&&stores.length)cards=stores.slice(0,1)
 }
 anim=true;render()
}
function noMatch(){return `<section class="empty">${star('satellite')}<p>${query?'没有找到「'+safe(query)+'」':'这个平台没有匹配的卡片'}</p><div class="group">${onlineButton()}${control('library','搜原始素材','light')}${control('home','全部灵感','light')}</div></section>`}
function face(id,small=false){
 const a=material[id]
 return `<article class="foil ${a.live||a.agent?'signal':''} ${small?'small':''}" ${small?'':'id="card" draggable="true"'} data-ci="${id}">
 <div class="face"><div class="fhead">${origin(id)}<span class="serial">№ ${String(id+1).padStart(3,'0')}</span></div>
 <div class="fbody"><h2>${a.title.split('\n').map(line=>'<span>'+safe(line)+'</span>').join('')}</h2><p>${safe(a.text)}</p></div>
 <div class="tail">${wave}<div class="sparkbox"><strong>${star('stamp')} ${a.product?'产品假设':'灵感一闪'}</strong><div>${safe(a.idea)}</div></div></div>
 <div class="fbase">${stats(id)}${small?'':control('detail','看依据 '+symbol('link',14),'source',id)}</div></div></article>`
}
function companion(){
 const id=cards[pos],row=material[id],e=row.evidence[side],p=e.s.platform
 const x=e.c?[votes(e.s,e.c.likes),value(e.c.replies,'条回复')]:[value(e.s.total,'条评论'),value(e.s.views,'播放')]
 return `<div class="echoHead">${star('stamp')}<span>${safe(e.label||'原话意译')}</span><small>${side+1} / ${row.refs.length}</small>${row.refs.length>1?control('change',symbol('refresh',15),'swap','','下一条依据'):''}</div>
 <button class="answer" data-act="detail" data-id="${id}"><span>“${safe(e.cn)}”</span><span class="echoMeta">${logo(p,16)}${platformName[p]}<i></i>${e.c||e.s.evidenceType==='comments'?'评论':code(e.s)} ${symbol('link',13)}</span><span class="echoMeta figures">${x.filter(Boolean).join('　')}</span></button>
 ${control('detail','<span class="orbit" aria-hidden="true">'+star()+'</span><span class="core">'+symbol('layers',21)+'<b>查看依据</b></span>','fusion',id)}`
}
function outlink(s){
 return `<a href="${safe(s.url)}" target="_blank" rel="noreferrer noopener">打开原${s.platform==='reddit'?'帖':'视频'} ${symbol('link',14)}</a>`
}
function rawQuote(s,c,cn='',label='',researchMode=false){
 const line=[votes(s,c.likes),value(c.replies,'条回复'),stampText(c.postedAt)].filter(Boolean)
 return `<blockquote>${cn?`<strong>${safe(label||'评论意译')} · ${safe(cn)}</strong>`:''}${safe(c.text)}<small>${line.join('　')}</small>${control('quote',researchMode?'收下这条评论':'摘录这条评论','plain',quoteIndex(s,c))}</blockquote>`
}
function sourceView(s,ev=[],openAll=false,researchMode=false){
 if(s.archived){
   const label=s.evidenceType==='comments'?'评论原文':s.evidenceType==='transcript'?'字幕原文':'原文摘录'
   return `<section class="proof"><div class="row"><strong>${platformName[s.platform]} · ${label}</strong>${outlink(s)}</div>
     ${ev.find(e=>e.s===s&&e.label?.endsWith('意译'))?'<p>模型意译 · '+safe(ev.find(e=>e.s===s).cn)+'</p>':''}
     ${s.title&&s.title!==s.caption?'<h3>'+safe(s.title)+'</h3>':''}<blockquote>${safe(s.caption)}</blockquote>
     <div class="facts">${s.postedAt?'发布 '+stampText(s.postedAt)+'　':''}采集 ${shortDate(s.at)}　${value(s.total,'条评论')}</div></section>`
 }
 const chosen=ev.filter(e=>e.s===s),left=s.readable.filter(c=>!chosen.some(e=>e.c===c))
 const meta=[value(s.views,'播放'),votes(s,s.likes),number(s.total,'评论'),value(s.shares,'分享')].filter(Boolean)
 return `<section class="proof"><div class="row"><span class="origin">${logo(s.platform,18)}<b>${platformName[s.platform]}</b> · ${code(s)}</span>${outlink(s)}</div>
 <h3>${safe(caption(s))}</h3>${s.caption&&s.title&&s.caption!==s.title?`<details><summary>展开简介</summary><p>${safe(s.caption)}</p></details>`:''}
 <div class="facts">发布 ${stampText(s.postedAt)}　采集 ${shortDate(s.at)}</div>
 <div class="facts">${meta.join('　')}</div>
 <div class="count">${s.selected?'评论返回 '+s.comments.length+' 条 · 去重后可读 '+s.readable.length+' 条':'本轮未采集评论'}${chosen.length?' · 本卡引用 '+chosen.filter(e=>e.c).length+' 条评论':''}</div>
 ${chosen.map(e=>e.label==='原文节选'?'':e.c?rawQuote(s,e.c,e.label==='评论原文'?'':e.cn,e.label):`<p>标题或文案意译 · ${safe(e.cn)}</p>`).join('')}
 ${left.length?`<details ${openAll?'open':''}><summary>查看${chosen.length?'其余':''} ${left.length} 条评论</summary>${left.map(c=>rawQuote(s,c,'','',researchMode)).join('')}</details>`:''}</section>`
}
function detail(id){
 const a=material[id]
 state.read=uniq([...state.read,id]);persist()
 const selected=page==='discover'&&cards[pos]===id?a.evidence[side]:null
 const ev=selected?[selected,...a.evidence.filter(e=>e!==selected)]:a.evidence
 panelHtml(a.live?'原始依据':'产品机会与依据',`<h2>${safe(a.title.replace('\n',''))}</h2>${a.product?'<p>'+safe(a.text)+'</p><h3>产品假设</h3><p>'+safe(a.idea)+'</p>':''}<div class="caution">${safe(a.limit)}</div><div class="group">${control('save',state.saved.includes(id)?'移出灵感池':'收入灵感池','light',id)}${control('one','去磨想法 '+symbol('arrow',15),'solid',id)}</div>${relatedIdeas(id)}${uniq(ev.map(e=>e.s)).map(s=>sourceView(s,ev)+(a.live?commentButton(s,id):'')).join('')}<p class="hint">${a.agent?'请打开原链接核对摘录。':a.live?'原文按接口返回保留。':'中文为节选意译。'}点赞、回复等数字为采集时的记录。发布与采集日期按 UTC 显示。</p>`)
}
function about(){
 const original=material.slice(0,findings.length);const comments=dataset.reduce((n,r)=>n+r.readable.length,0),used=uniq(original.flatMap(a=>a.sources)),refs=uniq(original.flatMap(a=>a.evidence.map(e=>e.c).filter(Boolean)))
 const fee=logs.every(l=>l.usd===0)?'$0':'未确认'
 const stats=[['视频及帖子',dataset.length],['返回评论',rawCount],['可读评论',comments],['现象卡',original.length]]
 const per=Object.entries(platformName).map(([p,label])=>{
  const rows=dataset.filter(s=>s.platform===p)
  return `<tr><td>${label}</td><td>${rows.length}</td><td>${rows.reduce((n,r)=>n+r.comments.length,0)}</td><td>${rows.filter(r=>r.total==null).length}</td></tr>`
 }).join('')
 panelHtml('采集报告',`<div class="facts">MONID　 /　${shortDate(batchTime)}　 /　两组关键词</div><h2>${logs.length} 次调用，接口费用 ${fee}</h2>
 <div class="numbers">${stats.map(([label,n])=>`<span><b>${n}</b>${label}</span>`).join('')}</div>
 <p>每个话题在三个平台各搜一次，各选一条内容取评论。优先看有讨论的内容，也保留了两条较早的视频作对照。检索结果不代表平台热榜。</p>
 <table><thead><tr><th>平台</th><th>原帖 / 视频</th><th>评论返回</th><th>缺评论总数</th></tr></thead><tbody>${per}</tbody></table>
 <h3>有多少近期内容？</h3><p>截至采集时，近 30 天发布 ${dataset.filter(inMonth).length} 条，早于 30 天 ${dataset.filter(s=>ageDays(s)>30).length} 条，发布日期不明 ${dataset.filter(s=>!s.postedAt).length} 条。</p>
 <h3>哪些内容成了卡片？</h3><p>同一来源下去掉已删除、空白和相同文本后，保留 ${comments} 条评论。本轮从 ${used.length} 条来源引用 ${refs.length} 条不同评论，由助手逐条整理成 ${original.length} 张卡。多张卡可以来自同一条讨论。</p>
 <p>Reddit 搜索结果缺少发布日期和评论总数。无法确认的数字没有按零处理。跨平台只代表引用的来源范围。</p>
 <div class="group">${control('allSources','查看全部素材 '+symbol('arrow',15),'solid')}${control('export','导出记录','light')}</div>
 <h3>这次浏览</h3><p>本机累计翻过 ${state.views.length} 张，打开依据 ${state.read.length} 张，收藏 ${state.saved.length} 张，标记没感觉 ${state.skip.length} 张。收藏与草稿保存在本机账号中。</p>
 <details><summary>展开 ${logs.length} 条调用记录</summary>${logs.map(l=>`<div class="call"><b>${platformName[l.platform]} · ${l.action==='search'?'检索':'评论'}</b><small>${l.n} 条 · ${(l.ms/1000).toFixed(1)} 秒 · $${l.usd}</small><div>${safe(l.query)}</div></div>`).join('')}</details>
 <p class="hint">以上为本次 Monid 数据接口账单，不含其他服务。没有另行调用付费模型。本报告只统计这批本地快照。启用自动准备后，剩余 5 张或更少时会检索原文并调用模型，可能计费。新卡不计入以上统计。</p>`)
}
function library(term=query,platform=channel){
 panelHtml('原始素材',`<div class="lookup"><input id="find" type="search" placeholder="在标题、正文和评论中搜索" aria-label="筛选素材" value="${safe(term)}"><select id="scope" aria-label="按平台筛选"><option value="">全部平台</option>${Object.entries(platformName).map(([k,v])=>`<option value="${k}">${v}</option>`).join('')}</select></div><div class="row"><small id="found"></small>${control('about','采集报告 ↗','plain')}</div><div id="results"></div>`)
 $('#scope').value=platform
 function filter(){
  const q=$('#find').value,p=$('#scope').value
  const items=allSources().filter(s=>(!p||s.platform===p)&&match(s.search,q)).sort(bestFirst)
  $('#found').textContent=items.length+' 条视频或帖子'
  $('#results').innerHTML=items.map(s=>`<details class="rawitem"><summary>${logo(s.platform,16)} ${safe(caption(s))}<small>${number(s.total,'评论')} · ${stampText(s.postedAt)}</small></summary>${sourceView(s,[],!!q)}</details>`).join('')||'<p>本轮没有匹配结果，试试英文关键词或换个平台。</p>'
 }
 $('#find').oninput=filter;$('#scope').onchange=filter;filter()
}
