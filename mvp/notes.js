function clip(ids,open=false){
  if(open){
    const existing=state.projects.findIndex(p=>p.seed===ids[0]||(!p.seed&&p.seed!==0&&p.ids.includes(ids[0])))
    if(existing>=0)state.current=existing
    else{
      const p=active()
      if(p.ids.length||p.title||p.text||p.board) {state.projects.push(project());state.current=state.projects.length-1}
      active().title=material[ids[0]].title.replace('\n','')
    }
    active().seed=ids[0]
  }
  const current=active();
  current.ids=Array.from(new Set([...ids,...current.ids]));
  persist();if(panel.open)panel.close();
  const launch=open&&page==='discover'&&!calm?gather(ids):null; if(open){page='desk';showIdeas=false}
  const y=scrollY;render(open);if(launch)mergeFlight(launch);
  if(!open){scrollTo(0,y);notify('已加入草稿',true)}
}
function suggestions(){return active().ids.flatMap(id=>{
 const item=material[id];
 return [[item.title,item.idea,'灵感一闪'],['从另一面看','如果「'+item.title+'」也有例外，谁的经历最不一样？从一条反面的留言开始，写下这个人的一天。','换个角度']]
})}
function desk(){
  const current=active();
  const pile=current.ids.map(id=>`<article class="clipping"><div class="row">${origin(id)}${control('remove',symbol('close',16),'plain',id,'从草稿移除')}</div>${control('detail','“'+safe(material[id].title)+'”','clipquote',id)}<div class="row">${stats(id)}${control('insert','引用 '+symbol('add',14),'plain',id)}</div></article>`).join('');
  const options=state.projects.map((item,index)=>`<option value="${index}" ${state.current===index?'selected':''}>${safe(item.title||'未命名草稿 '+(index+1))}</option>`).join('');
  const ideas=showIdeas&&current.ids.length?suggestions().map(([title,text,label],index)=>`<article class="proposal"><small class="hint">${label} · 创作示例</small><h3>${safe(title)}</h3><p>${safe(text)}</p>${control('take','写进草稿 '+symbol('add',15),'plain',index)}</article>`).join(''):'';
  main.innerHTML=`<section class="lab"><div class="labTitle"><div class="row"><label class="project"><select aria-label="切换草稿">${options}</select>${symbol('down',15)}</label>${control('create',symbol('add',15)+'新草稿','plain')}</div>
    <input id="title" maxlength="100" aria-label="草稿标题" placeholder="起个名字…" value="${safe(current.title)}">
    </div>${boardView(current)}<section class="book"><aside class="rail"><div class="row"><h2>灵感摘录 · ${current.ids.length}</h2>${control('discover','再找几条 '+symbol('arrow',15),'plain')}</div>${pile||'<div class="empty"><p>还没有摘录</p>'+control('discover','去抽卡','solid')+'</div>'}</aside>
    <section class="desk"><h2>创作草稿</h2><textarea id="note" aria-label="创作草稿" placeholder="哪句话让你停了一下？">${safe(current.text)}</textarea>
    <div class="row"><small id="status" class="hint">${durable?'本机自动保存':'仅当前页面可用'}</small>${control('copy','复制草稿','plain')}</div>
    ${current.ids.length?control('ideas',symbol('spark',16)+(showIdeas?'收起联想':'展开创作提示')+symbol('down',16),'abi'):''}
    ${ideas?`<div class="proposals">${ideas}</div>`:''}</section></section></section>`;
  bindBoard(current);
  $('.project select').onchange=event=>{state.current=Number(event.target.value);persist();showIdeas=false;desk()};
  const update=()=>{
    current.title=$('#title').value;current.text=$('#note').value;persist();
    $('.project select').selectedOptions[0].textContent=current.title||'未命名草稿 '+(state.current+1);
    $('#status').textContent=durable?'已保存到本机':'仅当前页面可用';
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
    const saved=state.saved.includes(id);
    if(!saved){state.skip=state.skip.filter(i=>i!==id);if($('.pass'))$('.pass').textContent='没感觉，换一张'}
    state.saved=saved?state.saved.filter(value=>value!==id):[id,...state.saved];
    persist();
    if(page==='discover'){
      nav();const btn=$('.cardActions [data-act="save"]');
      if(btn&&Number(btn.dataset.id)===id){
       btn.innerHTML=symbol(saved?'bookmark':'tick',17)+(saved?'收入卡册':'已收藏');btn.classList.toggle('marked',!saved);
      }
    }else if(page==='saved'){nav();collection()}
    if(panel.open)detail(id);
    else if(page==='discover'&&!calm&&!saved&&durable){saveFlight();}
    else if(durable)notify(saved?'已移出卡册':'已存入卡册');
  },
  remove(id){if(active().seed===id)delete active().seed;active().ids=active().ids.filter(value=>value!==id);persist();showIdeas=false;render(false)},
  create(){state.projects.push(project());state.current=state.projects.length-1;persist();showIdeas=false;render();$('#title').focus()},
  insert(id){const item=material[id];addText(item.title+'\n'+item.idea+'\n'+item.sources.map(s=>s.url).join('\n'))},
  ideas(){showIdeas=!showIdeas;desk();if(showIdeas){if(!calm)stagger('.proposal',55);$('.proposals')?.scrollIntoView({behavior:calm?'instant':'smooth',block:'nearest'})}},
  take(index){const [title,text]=suggestions()[index];addText(title+'\n'+text)},
  async copy(){
    const item=active();
    const content=[item.title,boardExport(item),item.text,...new Set(item.ids.flatMap(id=>material[id].sources.map(s=>s.url)))].filter(Boolean).join('\n\n');
    try{await navigator.clipboard.writeText(content);notify('已复制草稿与来源')}catch{panelHtml('复制草稿','<textarea id="fallback">'+safe(content)+'</textarea>');$('#fallback').select()}
  }
};
Object.assign(actions,{
 home(){channel='';selectedTrip=-1;stack()},discover(){page='discover';render()},desk(){if(panel.open)panel.close();page='desk';render()},saved(){page='saved';render()},
 clear(){localSearch('')},select(id){stack(query,id)},next(){turn((pos+1)%cards.length)},prev(){if(!cards.length||(!historyStack.length&&!pos))return;flightMode='prev';pos=historyStack.pop()??Math.max(0,pos-1);side=0;anim=true;discover()},
 draw(){if(cards.length===1){actions.home();return}let options=cards.filter(id=>!seen.has(id));if(!options.length){seen.clear();options=cards.filter(id=>id!==cards[pos])}const preferred=options.filter(id=>!state.skip.includes(id));if(preferred.length)options=preferred;turn(cards.indexOf(options[Math.floor(Math.random()*options.length)]),'draw')},
 one(id){clip([id],true)},
 change(){side=(side+1)%material[cards[pos]].evidence.length;$('.companion').innerHTML=companion()+$('.pass').outerHTML;if(!calm)echoSwitch()},
 settings(){panelHtml('设置',`<div class="row preference"><span>减少动效</span><button role="switch" aria-checked="${calm}" aria-label="减少动效" data-act="motion"><i></i></button></div><div class="row preference">${control('about','采集记录与数据范围 '+symbol('right',15),'plain')}</div><h3>快捷键</h3><div class="row preference">切换卡片 <kbd>←　→</kbd></div><div class="row preference">搜索话题 <kbd>⌘ K</kbd></div>`)},
 motion(){calm=!calm;clearFlight();if(calm) document.getAnimations().filter(a=>a.id==='prism').forEach(a=>a.cancel());document.body.classList.toggle('calm',calm);try{localStorage.setItem('foil.motion',JSON.stringify(calm))}catch{}$('[role=switch]').setAttribute('aria-checked',calm);if(page==='discover')discover()}
});
