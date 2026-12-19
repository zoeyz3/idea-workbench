const dimensions=[
 ['真实痛感与现行做法','谁在什么情境下遇到了麻烦？他们现在怎么做？',['struggle','workaround']],
 ['现有方案与竞品','他们已经在用什么？哪里好用，哪里不够？',['alternatives','review']],
 ['冷水与反面声音','哪些人有相反的感受？什么时候不成立？',['disappointed','not worth it']],
 ['切入假设','如果只能试一个最小的想法，你会怎么验证？',['experiment','prototype']]
]
// The sample prompts are editorial questions, not additional findings.
const starters=[
 ['switch charms','配件指南、置顶评论和单独开箱，哪一种更容易找到购买信息？','问链接的人会真的购买吗？也许他们只是随口夸一句。'],
 ['cozy gameplay sleep','助眠实况、白噪音和睡前播客，各自吸引什么人？','有人只想放松。对白和剧情会不会反倒让人清醒？'],
 ['pocket camera','用手机随拍、带卡片机、轮流拍，哪种更不打扰聚会？','换一台设备就能让人放下拍好照片的压力吗？'],
 ['The Long Dark cozy','篝火、风雪声和生存机制，哪种元素也出现在别的游戏里？','同一讨论里有人觉得某些片段很吓人。可以查一查是哪几段。'],
 ['digicam photos','旧手机、滤镜和卡片机拍出的质感有什么区别？','有人建议直接用手机。换设备真的有必要吗？'],
 ['Tiny Bookshop','书店模拟游戏、荐书账号和线下读书会分别满足了什么？','喜欢给客人挑书的人，也愿意在虚拟书店重复这件事吗？'],
 ['holiday replay games','节日活动、旧存档和固定重玩，哪一种让人年年回来？','也有人一年到头都玩治愈游戏，季节未必是原因。'],
 ['memory stick 64MB','限制拍摄张数的相机应用，和真正的旧相机有何区别？','当年令人烦恼的慢和模糊，真的值得重新体验吗？'],
 ['cozy games screen time','应用限时和睡前慢游戏，哪一种更容易坚持？','从刷手机换成玩游戏，屏幕使用时间会变短吗？']
]
const research={project:null,idx:0,rows:[],q:''}
function sheet(p){
 if(!p.board){
   const id=p.seed??p.ids[0],a=material[id],sample=starters[id]
   const notes=a?[a.live?'':a.text,sample?.[1]||'',sample?.[2]||'',a.idea]:[]
   p.board=dimensions.map((_,i)=>({text:notes[i]||'',sources:[],queries:[]}))
 }
 return p.board
}
function boardView(p){
 const seed=p.seed??p.ids[0]
 return `${typeof macTools==='function'?macTools(p):''}<div class="board">${sheet(p).map((b,i)=>`
  <article class="cell" data-cell="${i}">
    <div class="row"><h3><em>0${i+1}</em>${dimensions[i][0]}</h3>${control('deep','深挖 '+symbol('arrow',15),'plain',i)}</div>
    <textarea aria-label="${dimensions[i][0]}" placeholder="${dimensions[i][1]}">${safe(b.text)}</textarea>
    <div class="row base">${i===0&&seed!=null?control('detail','原始灵感 ↗','plain',seed):'<span>'+['观察','待比较','待核实','待验证'][i]+'</span>'}
    ${control('deep',b.sources.length+' 条摘录','plain',i)}</div>
    ${b.sources.length?control('deep',safe(shorten(b.sources[0].text,62)),'snippet',i):''}
  </article>`).join('')}</div>`
}
function bindBoard(p){
 document.querySelectorAll('.cell').forEach((el,i)=>{
   el.onclick=e=>{if(!e.target.closest('textarea,button'))actions.deep(i)}
   el.querySelector('textarea').oninput=e=>{
     sheet(p)[i].text=e.target.value;persist()
     $('#status').textContent=durable?'已保存到本机':'仅当前页面可用'
   }
 })
}
function boardExport(p){
 return sheet(p).map((b,i)=>[dimensions[i][0],b.text,...b.sources.map(s=>s.text+'\n'+s.url)].join('\n')).join('\n\n')
}
function pins(){
 const saved=sheet(research.project)[research.idx].sources
 return saved.length?'<h3>本格摘录 · '+saved.length+'</h3>'+saved.map((r,i)=>`<blockquote>${safe(r.text)}<small>${platformName[r.platform]} · ${stampText(r.postedAt)}　${outlink(r)}</small>${control('unpin','移出本格','plain',i)}</blockquote>`).join(''):''
}
function updatePins(){
 persist();desk()
 $('.cell[data-cell="'+research.idx+'"]').classList.add('focus')
 $('#pins').innerHTML=pins()
}
function pinEvidence(s,c){
 const b=sheet(research.project)[research.idx]
 const text=c?c.text:caption(s)
 const feedback=$('#pinStatus')
 if(b.sources.some(r=>r.url===s.url&&r.text===text)){feedback.textContent='已在本格';return}
 b.sources.unshift({url:s.url,text,platform:s.platform,postedAt:(c||s).postedAt,q:research.q})
 updatePins()
 feedback.textContent='已收入本格 · '+b.sources.length+' 条摘录'
}
function oneResult(s,i){
 return `<details class="rawitem" data-result="${i}"><summary>${logo(s.platform,16)} ${safe(shorten(caption(s),110))}<small>${number(s.total,'评论')} · ${stampText(s.postedAt)}</small></summary>
 <div class="group">${control('pin','收进本格','solid',i)}${commentButton(s,-i-1)}</div>${sourceView(s,[],true,true)}</details>`
}
function refreshRow(i){
 const item=$('[data-result="'+i+'"]')
 item.outerHTML=oneResult(research.rows[i],i)
 $('[data-result="'+i+'"]').open=true
}
const lastResults=new WeakMap()
function cacheResults(context,q,rows,errors){
 lastResults.set(sheet(context.project)[context.idx],{q,rows,errors})
 const b=sheet(context.project)[context.idx]
 b.queries=uniq([q,...b.queries]).slice(0,8);persist()
}
function showResults(context,q,rows,errors){
 research.rows=rows;research.q=q
 cacheResults(context,q,rows,errors)
 $('#progress').textContent='「'+q+'」 · '+rows.length+' 条素材 '+errors.join(' / ')
 $('#resultsDeep').innerHTML=rows.map(oneResult).join('')||'<p>没有匹配的素材，可以缩短关键词再查。</p>'
}
function deep(i){
 const p=active(),seed=p.seed??p.ids[0],a=material[seed],b=sheet(p)[i]
 const base=(starters[seed]?.[0]||a?.tag||p.title||'').trim()
 const leads=base?dimensions[i][2].map(word=>shorten(base+' '+word,100)):[]
 const terms=uniq([...b.queries,...leads,base].filter(Boolean))
 Object.assign(research,{project:p,idx:i,rows:[],q:''})
 $('.cell[data-cell="'+i+'"]').classList.add('focus')
 panelHtml(dimensions[i][0],`<div class="caution">${safe(shorten(b.text||dimensions[i][1],150))}</div>
 <div class="leads">${terms.map((t,n)=>control('lead',safe(t),'light',n)).join('')}</div>
 ${searchBox(b.queries[0]||leads[0]||'',true)}
 <div id="pinStatus" role="status"></div><div id="resultsDeep"></div><div id="pins">${pins()}</div>`)
 research.terms=terms
 const context={project:p,idx:i}
 bindLookup(context)
 const last=lastResults.get(b)
 if(last)showResults(context,last.q,last.rows,last.errors)
 else if(a){
   research.rows=a.sources
   $('#resultsDeep').innerHTML='<h3>原始灵感 · '+a.sources.length+' 条来源</h3>'+a.sources.map(oneResult).join('')
 }
 panel.addEventListener('close',()=>$('.cell.focus')?.classList.remove('focus'),{once:true})
}
Object.assign(actions,{
 deep,
 lead(i){$('#collect input').value=research.terms[i];$('#collect input').focus()},
 pin(i){pinEvidence(research.rows[i])},
 unpin(i){sheet(research.project)[research.idx].sources.splice(i,1);updatePins();$('#pinStatus').textContent='已移出本格'}
})
