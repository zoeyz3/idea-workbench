// Opening settings never reads credentials. Only the save action can enable paid processing.
async function settings(create=false,welcome=false){
 if(!await macFlush())return
 const info=await native('profile')
 setProfile(info)
 const options=info.accounts.map(n=>`<option ${n===info.account?'selected':''}>${safe(n)}</option>`).join('')
 const providers={deepseek:'DeepSeek',openai:'OpenAI',openrouter:'OpenRouter'}
 const field=(id,label)=>`<label class="entry">${label}<input type="password" id="${id}" autocomplete="new-password" spellcheck="false" placeholder="${create||info.localKeys?.[id.slice(0,-3)]===false?'请填写，仅保存在本机':'已保存可留空，输入新密钥可替换'}"></label>`
 const providerList=Object.keys(providers).map(k=>`<option value="${k}" ${k===info.provider?'selected':''}>${providers[k]}</option>`).join('')
 panelHtml(create?'新建本机账号':welcome?'欢迎使用灵感工作台':'设置',`<section id="accountPane">
 <div class="serviceHero"><span>${star('stamp')} ${create?'独立的本机资料库':safe(info.account)+' · '+(info.enabled?'已启用':'尚未启用')}</span>
 <h2>${info.enabled&&!create?'搜索与提炼':'连接两个服务，开始找灵感'}</h2>
 <p>${!create&&info.needsKeys?'密钥存储方式已更新。请补填下方缺少的密钥，原有档案和模型设置已保留。':'模型先筛选 Monid 找到的原帖，再结合评论整理成中文产品卡。'}</p>
 <p>${onWindows?'密钥保存在 Windows 凭据管理器。':'密钥以明文保存在本机，仅限当前系统用户读写。同一用户下的其他程序也可能读取。'}</p></div>
 ${create?inputField('newName','账号名 · 小写字母、数字、下划线或连字符'):''}
 <div class="servicePart"><strong><i>01</i> 采集原文</strong>${field('monidKey','Monid API Key')}</div>
 <div class="servicePart"><strong><i>02</i> 提炼产品机会</strong>
 <div class="modelGrid"><label class="entry">模型供应商<select id="providerName">${providerList}</select></label>
 ${inputField('modelName','模型 ID',info.model)}</div>
 ${field('modelKey','模型 API Key')}</div>
 <label class="refillSetting"><input type="checkbox" id="autoRefill" ${create||(info.auto&&(info.enabled||state.autoRefill!==false))?'checked':''}>剩余 5 张或更少时，自动准备下一批</label>
 <p class="hint">联网搜索及自动准备会把检索词发给 Monid，把话题和相关公开原文发给模型。普通搜索和自动准备只用 Monid 零报价接口，会消耗额度。平台热门需逐次确认付费。<b>每批最多调用两次模型，按供应商规则计费。</b></p>
 <div id="nativeMessage" role="status"></div>
 <div class="group">${control('configure',create?'创建并启用':info.enabled?'保存设置':'保存并启用','solid')}
 ${create?control('settings','返回','plain'):info.enabled?control('pauseServices','暂停联网','plain'):control('close','先离线看看','plain')}</div>
 </section>
 ${create?'':`<details id="advanced"><summary>高级设置</summary>
 <div class="row accountBar"><select id="profile" aria-label="切换账号">${options}</select>${control('addAccount','＋ 新账号','plain')}</div>
 ${info.enabled||info.needsKeys?'<div id="serviceKeys" class="group">'+control('keyStatus','检查已存密钥','plain')+'</div>':''}
 <div class="row preference"><span>减少动效</span><button role="switch" aria-checked="${calm}" aria-label="减少动效" data-act="motion"><i></i></button></div>
 <div class="row preference">${control('agentGuide','Agent 与 CLI 接入文档 '+symbol('right',15),'plain')}</div>
 </details>`}`)
 const pane=$('#accountPane')
 $('#providerName').onchange=()=>{
   $('#modelName').value=$('#providerName').value===info.provider?info.model:''
   $('#modelKey').value=''
 }
 if(!create)$('#profile').onchange=attempt(async()=>{await native('switch',{name:$('#profile').value});location.reload()})
 if(welcome){
   state.setupSeen=true
   persist()
 }
}
async function configure(){
 const pane=$('#accountPane'),button=pane.querySelector('[data-act=configure]')
 if(button.disabled)return
 const create=!!$('#newName')
 const args={create,name:$('#newName')?.value.trim()??profile.account,monidKey:$('#monidKey').value,
   modelKey:$('#modelKey').value,provider:$('#providerName').value,model:$('#modelName').value.trim(),auto:$('#autoRefill').checked}
 if(!args.model)throw Error('请输入供应商提供的模型 ID。')
 button.disabled=true
 try{
   if(!await macFlush()||!pane.isConnected)return
   const info=await native('setup_services',args)
   $('#monidKey').value=''
   $('#modelKey').value=''
   if(create){location.reload();return}
   const enabledBefore=useMonid()
   setProfile(info)
   state.autoRefill=info.auto
   persist()
   if(pane.isConnected)panel.close()
   if(!enabledBefore&&page==='discover'&&!query&&selectedTrip<0)stack('',topic)
   else render(false)
   notify('配置已保存 · 联网搜索时验证服务')
 }finally{button.disabled=false}
}
Object.assign(actions,{
 settings:attempt(()=>settings()),addAccount:attempt(()=>settings(true)),configure:attempt(configure),
 pauseServices:attempt(async()=>{
   setProfile(await native('pause_services'))
   panel.close();render(false);notify('已暂停联网，密钥和档案仍保留在本机')
 }),
 keyStatus:attempt(async()=>{
   const target=$('#serviceKeys'),info=await native('settings')
   if(info.keyError)throw Error(info.keyError)
   target.innerHTML=['monid','model'].map((key,i)=>info.keys[key]?control('removeSecret','移除 '+(i?'模型':'Monid')+' 密钥','plain',i):'<small>'+(i?'模型':'Monid')+' 未配置</small>').join('')
 }),
 removeSecret:attempt(async i=>{
   const b=$('[data-act=removeSecret][data-id="'+i+'"]')
   if(!b.dataset.again){b.dataset.again='1';b.textContent='确认移除并暂停服务？';return}
   await native('forget',{kind:i?'model':'monid'})
   await settings();render(false)
 })
})
