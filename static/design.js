// Study design has two distinct stages. No guide fields are sent during the brief.
const esc=value=>window.F.esc(value??'')
const icon=(name,size=16)=>window.F.icon(name,size)
const all=(root,selector)=>[...root.querySelectorAll(selector)]
const replies=new Map()
let activeBrief
const maxQuestions=25
const maxHypotheses=15

function transcript(s){
  const turns=s.chat?.length?s.chat:[{role:'user',text:s.prompt}]
  return turns.map(turn=>turn.role==='user'
    ?`<div class="d-user">${esc(turn.text)}</div>`
    :`<div class="d-assistant"><span>${icon('sparkles',17)}</span><div>${esc(turn.text)}</div></div>`
  ).join('')
}

function brief(s){
  const pending=s.ai==='pending'
  const drafting=s.phase==='drafting'
  const failed=s.briefError&&!pending
  const status=drafting?'Creating methodology':pending?'Reading your brief':failed?'Needs attention':'Open for input'
  const waiting=drafting?'Preparing your hypotheses and interview questions…':'Identifying what else would help shape the study…'
  return `<section class="d-brief">
    <div class="row w-between"><h2>Research brief</h2>
      <span class="badge ${failed?'w-amber':''}">${status}</span></div>
    <div class="d-thread" role="log" aria-label="Research conversation">
      ${transcript(s)}
      ${pending?`<div class="d-wait" role="status">${waiting}</div>`:''}
      ${failed?`<div class="row w-between w-note warn" role="alert">
        <span>${esc(s.note||'Could not complete this step.')}</span>
        <button type="button" class="btn small" id="d-retry">${icon('refresh',14)} Retry</button></div>`:''}
    </div>
    <form id="d-compose" class="stack">
      <div class="d-composer">
        <textarea rows="2" maxlength="1500" name="text" aria-label="Reply to the research brief" placeholder="Reply or add more context…" ${pending?'disabled':''}>${esc(replies.get(s.id))}</textarea>
        <button type="submit" class="btn primary" aria-label="Send reply" title="Send reply" disabled>${icon('arrow-up',19)}</button>
      </div>
      <div class="row w-between">
        <span class="muted w-small">${drafting?'Your plan will open automatically.':'Continue with the details you’ve shared at any time.'}</span>
        <button type="button" id="d-create" class="btn" ${drafting&&pending?'disabled':''}>Create methodology ${icon('arrow-right')}</button>
      </div>
    </form>
  </section>`
}

function bindBrief(s,form){
  const F=window.F
  const thread=document.querySelector('.d-thread')
  const input=form.elements.text
  const send=form.querySelector('[type=submit]')
  const update=()=>{
    send.disabled=input.disabled||!input.value.trim()
    input.style.height='auto'
    input.style.height=Math.min(input.scrollHeight,150)+'px'
  }
  input.oninput=()=>{replies.set(s.id,input.value);update()}
  update()
  thread.scrollTop=thread.scrollHeight
  input.onkeydown=ev=>{
    if(ev.key==='Enter'&&!ev.shiftKey&&!ev.isComposing){
      ev.preventDefault()
      if(!send.disabled)form.requestSubmit()
    }
  }
  const perform=async(action,text)=>{
    const panel=form.closest('.d-brief')
    if(panel.inert)return
    panel.inert=true
    try{
      await F.act(action,s.id,{text})
      if(text)replies.delete(s.id)
      if(panel.isConnected)F.render()
    }catch{panel.inert=false}
  }
  form.onsubmit=ev=>{
    ev.preventDefault()
    if(!send.disabled)perform('brief',input.value.trim())
  }
  form.querySelector('#d-create').onclick=()=>perform('methodology',input.value.trim())
  const retry=thread.querySelector('#d-retry')
  if(retry)retry.onclick=()=>perform(s.briefErrorStage==='methodology'?'methodology':'brief','')
}

function suggestion(text){
  if(/would you (buy|purchase|recommend)/i.test(text))
    return 'What did you choose the last time you had that need, and why?'
  if(/don['’]?t you|wouldn['’]?t|isn['’]?t|surely|obviously|too expensive|why do you (love|hate)|how much do you love|do you agree/i.test(text))
    return /price|cost|expensive|afford/i.test(text)
      ?'How did the price compare with the alternatives you considered?'
      :'How would you describe your experience the last time you used this product?'
  return ''
}
function hint(text){
  const replacement=suggestion(text)
  return replacement?`<div class="w-note stack w-tight">
    <strong>Try asking about a specific experience</strong>${esc(replacement)}
    <div class="row"><button type="button" class="btn small" data-edit="replace">Use suggestion</button>
    <button type="button" class="w-link" data-edit="dismiss">Keep original</button></div></div>`:''
}

function tool(action,title,name,disabled=false){
  return `<button type="button" class="w-icon" data-edit="${action}" title="${title}" aria-label="${title}" ${disabled?'disabled':''}>${icon(name)}</button>`
}
function hypotheses(items,locked){
  return items.map((text,i)=>`<div class="d-hypothesis">
    <span class="d-num">${i+1}</span>
    <textarea class="input" name="hypothesis" rows="1" maxlength="500" aria-label="Hypothesis ${i+1}" placeholder="What do you expect to find?" required>${esc(text)}</textarea>
    ${locked?'':tool('remove-h','Remove hypothesis '+(i+1),'x',items.length===1)}
  </div>`).join('')
}
function questions(items,locked){
  return items.map((q,i)=>`<article class="panel stack d-question">
    <div class="row w-between">
      <div class="row"><strong>Question ${i+1}</strong><span class="muted w-small">Text answer</span></div>
      ${locked?'':`<div class="row w-tight">
        ${tool('up','Move up','arrow-up',!i)}${tool('down','Move down','arrow-down',i===items.length-1)}
        ${tool('insert','Add question below','plus',items.length>=maxQuestions)}${tool('remove','Remove question','trash',items.length===1)}
      </div>`}
    </div>
    <textarea class="input d-prompt" rows="1" required maxlength="700" name="question" aria-label="Question ${i+1}" placeholder="Ask about a recent experience…">${esc(q.text)}</textarea>
    <div class="d-rule">
      <select class="input" name="kind" aria-label="Question ${i+1} rule">
        ${Object.entries({required:'Required',optional:'Optional',conditional:'Branch by keyword'}).map(([v,label])=>
          `<option value="${v}" ${v===q.kind?'selected':''}>${label}</option>`).join('')}
      </select>
      <label class="w-field" ${q.kind==='conditional'?'':'hidden'}>Ask if any earlier answer contains one of these keywords
        <input type="text" class="input" name="when" maxlength="200" placeholder="Separate keywords with commas" value="${esc(q.when)}" ${q.kind==='conditional'?'required':'disabled'}>
      </label>
    </div>
    <div class="d-hint">${locked?'':hint(q.text)}</div>
  </article>`).join('')
}
function editor(s){
  const locked=s.status!=='draft'
  const id=encodeURIComponent(s.id)
  return `<form class="stack d-editor" id="d-editor">
    <div class="row w-between">
      <div class="row"><h2>Methodology</h2>${locked?'<span class="badge">Read only</span>':''}</div>
      <button type="button" class="w-link" id="d-history">${icon('message')} View brief</button>
    </div>
    ${s.source?`<div class="w-note">${icon('link')} ${esc(s.source)}</div>`:''}
    ${s.note&&s.ai==='error'?`<div class="w-note warn">${esc(s.note)}</div>`:''}
    <fieldset class="stack" ${locked?'disabled':''}>
      <section class="panel stack d-overview">
        <label class="w-field">Research objective<textarea class="input" rows="1" name="objective" maxlength="2000" required>${esc(s.objective)}</textarea></label>
        <label class="w-field">Research approach<textarea class="input" rows="2" name="methodology" maxlength="2000" placeholder="How will you test the hypotheses?" ${s.methodology?'required':''}>${esc(s.methodology)}</textarea></label>
        <div class="d-settings">
          <label class="w-field">Interview target<input class="input" type="number" name="target" required min="2" max="100" value="${esc(s.target)}"></label>
          <label class="w-field">Batch size<input class="input" type="number" name="batch" required min="1" max="${esc(s.target)}" value="${esc(s.batch)}"></label>
          <label class="w-field">Language<input class="input" name="language" maxlength="600" list="d-languages" required value="${esc(s.language)}"></label>
          <datalist id="d-languages"><option>English</option><option>Hindi</option><option>Hinglish</option></datalist>
        </div>
      </section>
      <section class="panel stack">
        <div class="row w-between"><h3>Hypotheses</h3>
          ${locked?'':`<button class="w-link" type="button" data-edit="add-h">${icon('plus')} Add hypothesis</button>`}
        </div>
        <div id="d-hypotheses" class="stack w-tight">${hypotheses(s.hypotheses,locked)}</div>
      </section>
      <div class="row w-between d-guide">
        <h2>Interview questions</h2><span class="muted" id="d-count">${s.questions.length} of ${maxQuestions}</span>
      </div>
      <div class="stack" id="d-questions">${questions(s.questions,locked)}</div>
      ${locked?'':`<button class="btn d-add" type="button" data-edit="add">${icon('plus')} Add question</button>`}
    </fieldset>
    <div id="d-review" ${locked||!s.planReview?'hidden':''}>${locked?'':reviewPanel(s)}</div>
    <footer class="row w-between d-actions">
      <div class="d-working" hidden role="status"></div>
      <a class="btn small" href="#preview/${id}">${icon('eye')} Preview interview</a>
      <div class="row w-tight w-wrap">
        ${locked?'':`<button type="submit" class="btn small">Save draft</button>
        <button type="button" class="btn small" id="d-check">${icon('sparkles')} Review questions</button>`}
        <a class="btn primary" href="#audience/${id}">Audience ${icon('arrow-right')}</a>
      </div>
    </footer>
  </form>`
}

export function setup(s){
  const conversing=s.status==='draft'&&['brief','drafting'].includes(s.phase)
  return conversing?brief(s):editor(s)
}

function reviewPanel(s){
  const review=s.planReview
  if(!review)return ''
  const labels={objective:'Objective',methodology:'Approach',hypothesis:'Hypothesis',question:'Question'}
  return `<section class="panel stack d-changes">
    <div class="row w-between"><h3>Suggested changes</h3><span class="badge">${esc(review.engine)} review</span></div>
    <p>${esc(review.summary)}</p>
    ${review.items.map(({kind,index,text,reason},i)=>{
      const current=kind==='question'?s.questions[index]?.text:kind==='hypothesis'?s.hypotheses[index]:s[kind]
      const label=['objective','methodology'].includes(kind)?labels[kind]:index<0?'New '+kind:labels[kind]+' '+(index+1)
      return `<label class="d-change">
        <input type="checkbox" name="change" value="${i}">
        <span class="stack w-tight"><strong>${esc(label)}</strong>
          ${current?`<span class="muted">${esc(current)}</span>`:''}
          <span class="d-proposed">${esc(text)}</span>
          <small class="muted">${esc(reason)}</small>
        </span>
      </label>`
    }).join('')}
    ${review.items.length?`<div class="row w-between">
      <span class="muted w-small">Choose the edits you want to keep.</span>
      <button class="btn primary" type="button" id="d-apply" disabled>Apply selected</button></div>`:''}
  </section>`
}

function readPlan(form){
  const {objective,methodology,target,batch,language}=form.elements
  const values={objective:objective.value,methodology:methodology.value,target:Number(target.value),batch:Number(batch.value),language:language.value}
  values.hypotheses=all(form,'[name=hypothesis]').map(el=>el.value)
  values.questions=all(form,'.d-question').map(card=>({
    text:card.querySelector('[name=question]').value,
    kind:card.querySelector('[name=kind]').value,
    when:card.querySelector('[name=when]').value
  }))
  return values
}

function changes(base,plan){
  return Object.fromEntries(Object.entries(plan).filter(([key,value])=>JSON.stringify(value)!==JSON.stringify(base[key])))
}

// Work on a fresh snapshot so a failed save cannot mutate the displayed plan.
function acceptChanges(plan,edits){
  for(const {kind,index,text} of edits){
    if(kind==='question'){
      if(index===-1)plan.questions.push({text,kind:'optional',when:''})
      else plan.questions[index].text=text
    }else if(kind==='hypothesis'){
      if(index===-1)plan.hypotheses.push(text)
      else plan.hypotheses[index]=text
    }else if(kind==='objective'||kind==='methodology')plan[kind]=text
  }
  return plan
}

function resize(el){
  el.style.height='auto'
  el.style.height=el.scrollHeight+2+'px'
}
function branchValidity(form){
  const first=form.querySelector('[name=kind]')
  if(first)first.setCustomValidity(first.value==='conditional'?'Start with a required or optional question.':'')
  for(const el of all(form,'[name=when]')){
    el.setCustomValidity(!el.disabled&&!el.value.split(/[,|]/).some(t=>t.trim())?'Add at least one keyword.':'')
  }
}

function editList(form,button){
  const action=button.dataset.edit
  const plan=readPlan(form)
  const isHypothesis=action.endsWith('-h')
  const box=isHypothesis?'.d-hypothesis':'.d-question'
  const list=form.querySelector(isHypothesis?'#d-hypotheses':'#d-questions')
  const index=all(list,box).indexOf(button.closest(box))
  const items=isHypothesis?plan.hypotheses:plan.questions
  const max=isHypothesis?maxHypotheses:maxQuestions
  let focus=index
  if(action==='dismiss'){
    button.closest('.d-hint').replaceChildren()
    return
  }
  if(['add','add-h','insert'].includes(action)){
    if(items.length>=max)return window.F.toast(`Limit reached · ${max} ${isHypothesis?'hypotheses':'questions'}`)
    focus=action==='insert'?index+1:items.length
    items.splice(focus,0,isHypothesis?'':{text:'',kind:'optional',when:''})
  }else if(action==='remove'||action==='remove-h'){
    items.splice(index,1)
  }else if(action==='up'||action==='down'){
    focus=index+(action==='up'?-1:1)
    items.splice(focus,0,...items.splice(index,1))
  }else if(action==='replace'){
    items[index].text=suggestion(items[index].text)||items[index].text
  }
  list.innerHTML=isHypothesis?hypotheses(items,false):questions(items,false)
  if(!isHypothesis)form.querySelector('#d-count').textContent=items.length+' of '+maxQuestions
  all(list,'textarea').forEach(resize)
  list.children[Math.min(items.length-1,focus)]?.querySelector('textarea').focus()
}

function inputChanged(form,el){
  if(el.tagName==='TEXTAREA')resize(el)
  if(el.name==='target'){
    const batch=form.elements.batch
    batch.max=el.value||100
    if(+el.value>=2&&+batch.value>+el.value)batch.value=el.value
  }
  if(el.name==='kind'){
    const input=el.closest('.d-rule').querySelector('[name=when]')
    input.disabled=input.closest('label').hidden=el.value!=='conditional'
    input.required=!input.disabled
  }
  if(el.name==='question')el.closest('.d-question').querySelector('.d-hint').innerHTML=hint(el.value)
}

function bindEditor(form,s){
  const F=window.F
  all(form,'textarea').forEach(resize)
  form.querySelector('#d-history').onclick=()=>F.modal(`<div class="stack w-modal">
    <h2>Research brief</h2><div class="d-thread">${transcript(s)}</div></div>`)
  if(s.status!=='draft')return
  const base=readPlan(form)
  const review=form.querySelector('#d-review')
  const apply=form.querySelector('#d-apply')
  const working=form.querySelector('.d-working')
  const edited=()=>Object.keys(changes(base,readPlan(form))).length>0
  const sync=()=>{
    branchValidity(form)
    review.hidden=!s.planReview||edited()
  }
  sync()
  function pending(label){
    form.inert=!!label
    working.hidden=!label
    working.textContent=label
  }
  async function save(){
    if(form.inert)return false
    if(!edited())return true
    if(!form.reportValidity())return false
    const patch=changes(base,readPlan(form))
    pending('Saving draft…')
    try{
      await F.act('save',s.id,{patch})
      Object.assign(base,patch)
      return true
    }catch{return false}
    finally{pending('')}
  }
  F.beforeRoute=save
  save.dirty=()=>form.inert||edited()
  form.onsubmit=async ev=>{
    ev.preventDefault()
    if(await save()){F.toast('Draft saved');F.render()}
  }
  form.oninput=ev=>{
    if(ev.target.name==='change'){
      const n=all(review,'input:checked').length
      apply.disabled=!n
      apply.textContent=n?`Apply selected (${n})`:'Apply selected'
      return
    }
    inputChanged(form,ev.target)
    sync()
  }
  form.onclick=ev=>{
    const button=ev.target.closest('[data-edit]')
    if(!button)return
    editList(form,button)
    sync()
  }
  form.querySelector('#d-check').onclick=async()=>{
    if(!await save())return
    pending('Reviewing the hypotheses and interview questions…')
    try{
      await F.act('review_plan',s.id,{})
      F.render()
      document.getElementById('d-review')?.scrollIntoView({block:'start'})
    }catch{pending('');F.render()}
  }
  if(apply)apply.onclick=async()=>{
    if(edited()){sync();return}
    const edits=all(review,'input:checked').map(el=>s.planReview.items[Number(el.value)])
    if(!edits.length)return
    const patch=changes(base,acceptChanges(readPlan(form),edits))
    pending('Applying selected changes…')
    try{
      await F.act('save',s.id,{patch})
      F.render()
      F.toast('Selected changes saved')
    }catch{pending('')}
  }
}

export function bindDesign(state,s){
  const compose=document.getElementById('d-compose')
  const editor=document.getElementById('d-editor')
  if(compose){
    activeBrief=s.id
    bindBrief(s,compose)
  }
  if(editor){
    bindEditor(editor,s)
    if(activeBrief===s.id)window.scrollTo(0,0)
    activeBrief=null
  }
}
