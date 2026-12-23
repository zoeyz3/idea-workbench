function clip(ids,open=false,fresh=false){
  if(open){
    const primary=state.projects.findIndex(p=>p.seed===ids[0])
    const existing=fresh?-1:primary>=0?primary:state.projects.findIndex(p=>p.ids.includes(ids[0]))
    if(existing>=0)state.current=existing
    else{
      const p=active()
      if(p.ids.length||p.title||p.text||p.board) {state.projects.push(project());state.current=state.projects.length-1}
      active().title=material[ids[0]].title.replace('\n','')
    }
    active().seed??=ids[0]
  }
  const current=active();
  current.ids=Array.from(new Set([...ids,...current.ids]));
  persist();if(panel.open)panel.close();
  const launch=open&&page==='discover'&&!calm?gather(ids):null; if(open){page='desk'}
  const y=scrollY;render(open);if(launch)mergeFlight(launch);
  if(!open){scrollTo(0,y);notify('已加入当前想法',true)}
}
function desk(){
  const current=active();
  const pile=current.ids.map(id=>`<article class="clipping"><div class="row">${origin(id)}${control('remove',symbol('close',16),'plain',id,'从草稿移除')}</div>${control('detail','“'+safe(material[id].title)+'”','clipquote',id)}<div class="row">${stats(id)}${control('insert','引用 '+symbol('add',14),'plain',id)}</div></article>`).join('');
  const options=state.projects.map((item,index)=>`<option value="${index}" ${state.current===index?'selected':''}>${safe(item.title||'未命名草稿 '+(index+1))}</option>`).join('');
  main.innerHTML=`<section class="lab"><div class="labTitle"><div class="row"><label class="project"><select aria-label="切换草稿">${options}</select>${symbol('down',15)}</label>${control('create',symbol('add',15)+'新草稿','plain')}</div>
    <input id="title" maxlength="100" aria-label="草稿标题" placeholder="起个名字…" value="${safe(current.title)}">
    </div>${boardView(current)}<section class="book"><aside class="rail"><div class="row"><h2>灵感摘录 · ${current.ids.length}</h2>${control('discover','再找几条 '+symbol('arrow',15),'plain')}</div>${pile||'<div class="empty"><p>还没有摘录</p>'+control('discover','去抽卡','solid')+'</div>'}</aside>
    <section class="desk"><h2>想法笔记</h2><textarea id="note" aria-label="想法笔记" placeholder="你想先验证哪一点？">${safe(current.text)}</textarea>
    <div class="row"><small id="status" class="hint">本机自动保存</small>${control('copy','复制草稿','plain')}</div>
    </section></section></section>`;
  bindBoard(current);
  $('.project select').onchange=event=>{state.current=Number(event.target.value);persist();desk()};
  const update=()=>{
    current.title=$('#title').value;current.text=$('#note').value;persist();
    $('.project select').selectedOptions[0].textContent=current.title||'未命名草稿 '+(state.current+1);
    $('#status').textContent='保存中…';
  };
  $('#title').oninput=update;$('#note').oninput=update;
}
function addText(text){
  const field=$('#note');
  field.value+=(field.value?'\n\n':'')+text;
  field.oninput();field.focus();field.scrollTop=field.scrollHeight;
}
function render(top=true){
  clearFlight();
  nav();
  if(page==='discover')discover();else if(page==='saved')collection();else desk();
  if(top)window.scrollTo(0,0);
  if(!calm)entrance();
}
const actions={
  detail,about,close(){panel.close()},
  clip(id){clip([id])},

  save(id){
    if(!isCardId(id))return
    const saved=state.saved.includes(id);
    if(!saved){state.skip=state.skip.filter(i=>i!==id);if($('.pass'))$('.pass').textContent='没感觉，换一张'}
    if(saved)delete state.cardSavedAt[id]
    else{
      state.cardSavedAt[id]=Date.now()
      if(poolFilter===2)poolFilter=0
    }
    state.saved=saved?state.saved.filter(value=>value!==id):[id,...state.saved];
    persist();
    nav()
    if(page==='discover'){
      const btn=$('.cardActions [data-act="save"]');
      if(btn&&Number(btn.dataset.id)===id){
       btn.innerHTML=symbol(saved?'bookmark':'tick',17)+(saved?'收入灵感池':'已收藏');btn.classList.toggle('marked',!saved);
      }
    }else if(page==='saved')collection()
    if(panel.open)detail(id);
    else if(page==='discover'&&!calm&&!saved){saveFlight();}
    else notify(saved?'已移出灵感池':'已收入灵感池');
  },
  remove(id){if(active().seed===id)delete active().seed;active().ids=active().ids.filter(value=>value!==id);persist();render(false)},
  create(){state.projects.push(project());state.current=state.projects.length-1;persist();render();$('#title').focus()},
  insert(id){const item=material[id];addText(item.title+'\n'+item.idea+'\n'+item.sources.map(s=>s.url).join('\n'))},
  async copy(){
    const item=active();
    const content=[item.title,boardExport(item),item.text,...new Set(item.ids.flatMap(id=>material[id].sources.map(s=>s.url)))].filter(Boolean).join('\n\n');
    try{await navigator.clipboard.writeText(content);notify('已复制草稿与来源')}catch{panelHtml('复制草稿','<textarea id="fallback">'+safe(content)+'</textarea>');$('#fallback').select()}
  }
};
Object.assign(actions,{
 home(){channel='';selectedTrip=-1;stack()},discover(){page='discover';render()},desk(){if(panel.open)panel.close();page='desk';render()},saved(){page='saved';render()},
 clear(){localSearch('')},select(id){stack(query,id)},next(){forwardCard()},prev:previousCard,
 draw(){forwardCard(true)},
 one(id){clip([id],true)},
 change(){side=(side+1)%material[cards[pos]].evidence.length;$('.companion').innerHTML=companion()+$('.pass').outerHTML;if(!calm)echoSwitch()},
 motion(){calm=!calm;clearFlight();if(calm) document.getAnimations().filter(a=>a.id==='prism').forEach(a=>a.cancel());document.body.classList.toggle('calm',calm);persist();$('[role=switch]').setAttribute('aria-checked',calm);if(page==='discover')discover()}
});
