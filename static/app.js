import {shell,home,setup,audience,bindWorkspace} from './workspace.js'
import {live,report,context,interview,bindResults} from './results.js'

const paths={
 home:'M3 10l9-7 9 7v11h-6v-7H9v7H3Z',flask:'M9 3h6m-5 0v7l-6 9q-1 2 2 2h12q3 0 2-2l-6-9V3M8 14h8',
 brain:'M12 6a3 3 0 0 0-6 0q-5 2-2 7-3 6 3 6 4 5 5-1V6a3 3 0 0 1 6 0q5 2 2 7 3 6-3 6-4 5-5-1M4 13q5 0 4 3m12-3q-5 0-4 3M6 6l2 2m10-2-2 2',
 'arrow-right':'M4 12h16m-7-7 7 7-7 7','arrow-left':'M20 12H4m7-7-7 7 7 7',plus:'M12 4v16M4 12h16',
 'chevron-right':'m9 6 6 6-6 6','chevron-down':'m6 9 6 6 6-6',search:'M18 10A7.5 7.5 0 1 1 3 10a7.5 7.5 0 1 1 15 0m-2 6 5 5',
 users:'M15 21v-2q0-4-4-4H6q-4 0-4 4v2M12 7a3.5 3.5 0 1 1-7 0 3.5 3.5 0 1 1 7 0M16 4q6 3 0 7m1 4q5 0 5 6',
 clock:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 6v6l4 2',check:'m4 12 5 5 11-11',x:'m6 6 12 12M6 18 18 6',
 play:'m6 4 14 8-14 8Z',pause:'M8 4v16m8-16v16',send:'M3 4l18 8-18 8 3-8Zm3 8h15',
 edit:'m4 16 13-13 4 4-13 13-5 1Zm10-10 4 4',trash:'M3 6h18M9 6V3h6v3m-10 0 2 15h10l2-15m-9 4v7m4-7v7',
 download:'M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5',activity:'M2 12h5l3-9 4 18 3-9h5',
 sparkles:'m10 4 2.2 6.8L19 13l-6.8 2.2L10 22l-2.2-6.8L1 13l6.8-2.2ZM19 2v6m-3-3h6',menu:'M3 6h18M3 12h18M3 18h18',
 file:'M5 2h9l5 5v15H5ZM14 2v6h5M8 12h8m-8 4h6',chart:'M4 3v17h17M9 16v-4m5 4V5m5 11V9',
 eye:'M2 12Q12-3 22 12 12 27 2 12Zm13 0a3 3 0 1 1-6 0 3 3 0 1 1 6 0','arrow-up':'M12 20V4m-7 7 7-7 7 7','arrow-down':'M12 4v16m-7-7 7 7 7-7',
 settings:'M3 7h5m4 0h9M3 17h9m4 0h5M8 4h4v6H8Zm4 10h4v6h-4Z',refresh:'M21 4v6h-6M3 20v-6h6m12-4A9 9 0 0 0 4 8m-1 6a9 9 0 0 0 17 2',
 message:'M3 4h18v13H9l-6 4Z',alert:'M12 3 2 21h20ZM12 9v5m0 3v.1',filter:'M3 4h18l-7 9v6l-4 2v-8Z',
 copy:'M8 8h13v13H8ZM4 16H3V3h13v1',globe:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M3 12h18M12 3q-9 9 0 18 9-9 0-18',
 link:'m8 9 5-5a5 5 0 0 1 7 7l-3 3M7 10l-3 3a5 5 0 0 0 7 7l5-5m-8 1 8-8',
 more:'M5 12h.5m6.5 0h.5m6.5 0h.5',info:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 11v6m0-10v.1',
 'check-circle':'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M8 12l3 3 5-6',
 calendar:'M3 5h18v16H3ZM3 10h18M8 3v4m8-4v4',bot:'M3 7h18v13H3ZM12 3v4m-4 5v2m8-2v2M3 13H1m20 0h2',
 mic:'M9 6a3 3 0 0 1 6 0v6a3 3 0 0 1-6 0ZM5 12a7 7 0 0 0 14 0m-7 7v3',star:'m12 2 3 7 7 1-5 5 1 7-6-4-6 4 1-7-5-5 7-1Z',
 wand:'m4 20 13-13-3-3L1 17Zm5-11 3 3M20 2v5m-2-3h4m-3 10v5m-2-3h4',target:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0m-5 0a4 4 0 1 1-8 0 4 4 0 1 1 8 0',
 layers:'m2 7 10-5 10 5-10 5ZM2 12l10 5 10-5M2 17l10 5 10-5',book:'M2 5q5-3 10 0 5-3 10 0v15q-5-3-10 0-5-3-10 0Zm10 0v15',
 briefcase:'M3 7h18v13H3ZM9 7V3h6v4M3 13h18','external-link':'M14 3h7v7m0-7L10 14m0-10H4v16h16v-6',
 'map-pin':'M12 22S4 14 4 10a8 8 0 1 1 16 0c0 4-8 12-8 12Zm3-12a3 3 0 1 1-6 0 3 3 0 1 1 6 0'
}
const esc=x=>String(x??'').replace(/[&<>"']/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]))
const icon=(name,n=18)=>`<svg width="${Number(n)}" height="${Number(n)}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[name]||paths.info}"/></svg>`
const app=document.querySelector('#app'),dlg=document.querySelector('dialog'),msg=document.querySelector('#notice')
let timer,pending=0,latest=0,refreshing=false
function toast(text){
  clearTimeout(timer);msg.textContent=text;timer=setTimeout(()=>msg.textContent='',4600)
}
function close(){dlg.close();document.querySelector('#modal-content').replaceChildren()}
function modal(html){
  document.querySelector('#modal-content').innerHTML=html
  if(!dlg.open)dlg.showModal()
  dlg.scrollTop=0
}
document.querySelector('#dismiss').onclick=close
dlg.addEventListener('click',ev=>{if(ev.target===dlg) {
 const b=dlg.getBoundingClientRect();if(ev.clientX<b.left||ev.clientX>b.right||ev.clientY<b.top||ev.clientY>b.bottom)close()
}})
const F=window.F={esc,icon,toast,close,modal,render,act,page:'home',id:'',mode:'live',state:null,
  go:hash=>{location.hash=hash.replace(/^#/,'')}}
async function act(action,id='',payload={}){
  pending++;latest++
  try {
    const response=await fetch('/api/action',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...payload,action,id})})
    const result=await response.json()
    if(!response.ok)throw Error(result.error||'Could not save')
    if(!F.state||result.state.revision>=F.state.revision) F.state=result.state
    if(action==='launch')F.mode=payload.mode==='live'?'live':'sim'
    return result
  }catch(e){toast(e.message);throw e}finally{pending--}
}
function render(){
  if(!F.state)return
  const {page,id,state}=F
  const s=state.studies.find(row=>row.id===id)
  const standalone=['interview','preview'].includes(page)
  let content
  if(page==='home'||page==='experiments')content=home(state)
  else if(page==='context')content=context(state)
  else if(!s)content='<a href="#home">Experiment missing · Return home</a>'
  else if(standalone)content=interview(s)
  else if(page==='setup')content=setup(s)
  else if(page==='audience')content=audience(s)
  else if(page==='live')content=live(s)
  else if(page==='report')content=report(s)
  else content=home(state)
  document.title=(s?.title||'Research workspace')+' · Fieldwork'
  app.innerHTML=standalone?content:shell(state,content)
  F.beforeRoute=null
  bindWorkspace(state,s)
  bindResults(state,s)
}
let lastHash=''
async function route(){
  const hash=location.hash
  if(F.beforeRoute){
    try {if(await F.beforeRoute()===false){history.replaceState(null,'',lastHash||'#home');return}}
    catch(e){history.replaceState(null,'',lastHash||'#home');toast(e.message);return}
  }
  close()
  let [page,id,lane]=hash.slice(1).split('/')
  const study=F.state?.studies.find(s=>s.id===id)
  if(['brief','drafting'].includes(study?.phase)&&!['setup','home','experiments','context'].includes(page)){
    page='setup';history.replaceState(null,'','#setup/'+id)
  }
  if(id!==F.id&&study) F.mode=study.mode==='live'?'live':'sim'
  if(study?.mode==='both' && ['live','sim'].includes(lane))F.mode=lane
  if(study?.mode==='both' && ['live','report'].includes(page) && !lane)history.replaceState(null,'',hash+'/'+F.mode)
  F.page=page||'home';F.id=id||'';lastHash=location.hash
  render();window.scrollTo(0,0)
}
window.addEventListener('hashchange',route)
function editing(){
  return pending||dlg.open||document.querySelector('[data-results-busy]')||F.beforeRoute?.dirty?.()||
    document.activeElement?.matches('input,textarea,select,[contenteditable]')||document.getElementById('coram-comments-host')
}
async function refresh(){
  if(refreshing||editing())return
  if(F.state && !['home','experiments','live','report','setup','audience'].includes(F.page))return
  refreshing=true
  const version=latest
  try{
    const res=await fetch('/api/state')
    const state=await res.json()
    if(!res.ok)throw Error('Workspace unavailable')
    if(version!==latest||editing()) return
    if(!F.state){F.state=state;await route();return}
    if(state.revision===F.state.revision&&state.crust===F.state.crust)return
    const current=F.state.studies.find(s=>s.id===F.id)
    const next=state.studies.find(s=>s.id===F.id)
    const redraw=!F.id||current?.updated!==next?.updated||state.crust!==F.state.crust
    F.state=state
    if(redraw)render()
  }catch(e){console.error(e);toast('Could not refresh · '+e.message)}
  finally{refreshing=false}
}
const review=document.querySelector('#pc-toggle')
if(location.hostname==='127.0.0.1'&&location.search.includes('review=1')){
  review.hidden=false
  review.onclick=()=>{const script=document.createElement('script');script.src='/review.js';script.onload=()=>review.hidden=true;document.body.appendChild(script)}
  document.addEventListener('page-comments:closed',()=>review.hidden=false)
}
refresh()
setInterval(refresh,1600)
