
Object.assign(actions,{
 library(){library()},allSources(){library('','')},
 pass(id){
  if(state.skip.includes(id)){state.skip=state.skip.filter(i=>i!==id);notify('已恢复推荐顺序')}
  else if(state.saved.includes(id)){notify('已收藏，先移出卡册再标记');return}
  else {state.skip.push(id);notify('已标记，下次排到最后')}
  persist();if(cards.length>1)actions.draw();else discover()
 },
 export(){
  const contents=JSON.stringify({logs,findings:findings.map((f,i)=>({...f,id:i,sources:material[i].sources.map(s=>({key:s.key,url:s.url}))})),feedback:{seen:state.views,opened:state.read,saved:state.saved,skipped:state.skip},sourceCount:dataset.length,rawCount},null,2)
  if(typeof macExport==='function')return macExport(contents)
  const url=URL.createObjectURL(new Blob([contents],{type:'application/json'}))
  const a=document.createElement('a');a.href=url;a.download='idea-lab-'+shortDate(batchTime)+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),3000)
 }
})
