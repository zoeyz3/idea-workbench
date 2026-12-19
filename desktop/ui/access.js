// Preview a method without accessing credentials. Only the primary action commits it.
async function settings(create=false){
 if(!await macFlush())return
 oldSettings()
 $('.panel .head').insertAdjacentHTML('afterend','<div id="accountPane"><p id="nativeMessage">正在读取本机配置…</p></div>')
 const pane=$('#accountPane')
 const info=await native('profile')
 if(!pane.isConnected||!panel.open)return
 if(info.mode!==profile.mode){setProfile(info);render(false)}
 const options=info.accounts.map(n=>`<option ${n===info.account?'selected':''}>${safe(n)}</option>`).join('')
 pane.innerHTML=`<div class="row accountBar">${create?'<strong>新建本机账号</strong>':'<select id="profile" aria-label="切换账号">'+options+'</select>'}${control(create?'settings':'addAccount',create?'返回账号':'＋ 新账号','light')}</div>
 ${create?inputField('newName','账号名 · 小写字母、数字、下划线或连字符'):''}
 <div class="row methodTitle"><strong>接入方式</strong><small>${create?'':info.mode==='agent'?'当前使用 Agent':'当前使用 API'}</small></div>
 <div class="methods" role="group" aria-label="接入方式">
 <button type="button" data-mode="agent"><strong>接入自己的 Agent</strong><span>用本机 Agent 搜索和整理</span></button>
 <button type="button" data-mode="api"><strong>自己配置 API</strong><span>由工作台调用数据和模型</span></button>
 </div>
 <div id="methodBody"></div><p id="nativeMessage" role="status"></p>`
 if(!create)$('#profile').onchange=attempt(async()=>{await native('switch',{name:$('#profile').value});location.reload()})
 const methods=pane.querySelectorAll('[data-mode]')
 function preview(mode){
   if(pane.dataset.mode===mode)return
   pane.dataset.mode=mode
   for(const b of methods)b.setAttribute('aria-pressed',String(b.dataset.mode===mode))
   $('#nativeMessage').textContent=''
   const submit=label=>control('configure',create?'创建并切换':label,'solid')
   if(mode==='agent'){
     const current=!create&&info.mode==='agent'
     $('#methodBody').innerHTML=`<p class="hint">无需填写 API。把任务复制给能在本机运行命令的 Agent，结果会写回工作台。</p>
       ${current?control('agentGuide','查看接入指引 '+symbol('arrow',15),'solid'):submit('使用自己的 Agent')}`
     return
   }
   const configured=!create&&info.mode==='api'
   const row=(k,label)=>inputField(k+'Key',label+' · '+(create?'选填':'留空保留原密钥'),'','password')
   $('#methodBody').innerHTML=`
    <label class="entry">模型供应商<select id="providerName" ${create?'':'disabled'}>${['deepseek','openai','openrouter'].map(k=>`<option value="${k}" ${k===info.provider?'selected':''}>${{deepseek:'DeepSeek',openai:'OpenAI',openrouter:'OpenRouter'}[k]}</option>`).join('')}</select></label>
    ${inputField('modelName','模型 ID',info.model)}${row('monid','Monid API Key')}${row('model','模型 API Key')}
    <p class="hint">Monid 用于找素材，模型用于分析。密钥保存在 ${vaultName}。更换供应商请新建账号。</p>
    <div class="row">${submit(configured?'保存设置':'保存并使用 API')}${configured?control('keyStatus','检查密钥状态','plain'):''}</div>`
   $('#providerName').onchange=()=>{$('#modelName').value=''}
 }
 for(const b of methods)b.onclick=()=>preview(b.dataset.mode)
 preview(info.mode)
}
async function configure(){
 const pane=$('#accountPane'),mode=pane.dataset.mode
 const data={mode,create:!!$('#newName'),name:$('#newName')?.value.trim()??profile.account}
 if(mode==='api')Object.assign(data,{model:$('#modelName').value.trim(),provider:$('#providerName').value,
    monidKey:$('#monidKey').value,modelKey:$('#modelKey').value})
 const submit=pane.querySelector('[data-act=configure]')
 if(submit.disabled)return
 submit.disabled=true
 try{
   await native('configure',data)
   if(data.create){location.reload();return}
   setProfile(await native('profile'))
   if(pane.isConnected)panel.close()
   render(false)
   notify(mode==='agent'?'已切换到自己的 Agent':'已保存 API 设置')
 }finally{submit.disabled=false}
}
Object.assign(actions,{
 settings:attempt(()=>settings(false)),addAccount:attempt(()=>settings(true)),configure:attempt(configure)
})
