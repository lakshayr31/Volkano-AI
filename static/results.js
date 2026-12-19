// Results are always scoped to a single experiment and a single evidence source.
const e = value => window.F.esc(String(value ?? ''))
const icon = (name, size = 16) => window.F.icon(name,size)
const button = (label,doWhat,style='',value='') =>
  `<button type="button" class="btn ${style}" data-r="${doWhat}" data-value="${e(value)}">${label}</button>`
const link = (label, href, style='') => `<a class="btn ${style}" href="#${e(href)}">${label}</a>`
const badge = (label,tone='') => `<span class="badge rw-badge ${tone}">${e(label)}</span>`
const empty = title => `<div class="rw-empty">${icon('layers',23)} ${e(title)}</div>`
const source = () => window.F.mode === 'live' ? 'live' : 'sim'
const available = (items,mode=source()) => (items || []).filter(p => p.mode===mode)
const time = t => t ? new Date(t*1000).toLocaleTimeString('en-IN',{hour:'2-digit',minute:'2-digit',timeZone:'Asia/Kolkata'}) : ''
const pct = (n,t) => t ? Math.min(100, Math.max(0,n/t*100)) : 0
const progress = (n,total) => `<div class="progress rw-progress"><i style="width:${pct(n,total)}%"></i></div>`
const interviewCount = n => n+' interview'+(n===1?'':'s')
const sourceLabel = mode => mode === 'sim' ? 'Simulation' : 'Volunteer'
const sourceRoute = (s,mode) => s.status==='draft'?'setup/'+s.id:'report/'+s.id+'/'+mode
const statusText = {review:'Review voice',invited:'Invited',no_reply:'No reply',screened_out:'Ineligible',active:'In progress',rejected:'Rejected',usable:'Usable',withdrawn:'Withdrawn'}
const view = new Map()
const preview = new Map()
const studyUI = s => {
  const key = s.id+':'+source()
  if (!view.has(key)) view.set(key,{filter:'all',tab:'claims',limit:7})
  return view.get(key)
}
function lanes(s) {
  if(s.mode!=='both') return badge(sourceLabel(source()),source()==='sim'?'rw-gold':'rw-teal')
  return `<div class="rw-toggle">${['sim','live'].map(m=>button(sourceLabel(m),'lane',source()===m?'on':'',m)).join('')}</div>`
}
function adaptiveTag(m) {
  if(!m?.adaptive)return ''
  return `<div class="rw-adaptive">${icon('sparkles',14)} Dynamic follow-up${m.engine?' · '+e(m.engine):''}</div>`
}
function whyProbe(m) {
  return m?.adaptive&&m.reason?`<small class="rw-reason"><b>Why this question</b> ${e(m.reason)}</small>`:''
}
function transcript(p,short=false) {
  const turns = short ? p.transcript.slice(-2) : p.transcript
  return turns.map(t=>`<div class="rw-turn ${t.role==='user'?'answered':''}">${adaptiveTag(t)||`<span>${t.role==='user'?'Respondent':'Interviewer'}</span>`}${e(t.text)}${whyProbe(t)}</div>`).join('')
}
function participant(s,pid) {
  const p=available(s.sessions).find(x=>x.id===pid)
  if(!p) return empty('No source interview')
  const fields=Object.entries(p.fields||{})
  return `<div class="rw-details"><div class="eyebrow">${sourceLabel(p.mode)} · ${e(p.id)}</div><h2>${e(p.name||'Volunteer')}</h2>
    <div class="rw-h">${badge(statusText[p.status])} ${e([p.cohort,p.city].filter(Boolean).join(' · '))}</div>
    ${p.reason?`<p class="rw-why">${e(p.reason)}</p>`:''}
    <h3>Recorded answers</h3><dl class="rw-fields">${fields.map(([k,v])=>`<dt>${e(k.replaceAll('_',' '))}</dt><dd>${e(v ?? 'Unknown')}</dd>`).join('')||'<dt>None yet</dt>'}</dl>
    <h3>Interview transcript</h3>${transcript(p)||empty('No responses')}
    ${p.status==='review' ? `<h3>Check consent, cohort and required answers</h3>
      <ul>${s.questions.filter(q=>q.kind==='required').map(q=>`<li>${e(q.text)}</li>`).join('')}</ul>
      <p>Include only consenting participants who completed the guide. Check for repeat participants across channels.</p>
      <div class="rw-h">${button('Confirm and include','voice-accept','primary',p.id)}${button('Exclude','voice-exclude','',p.id)}</div>`:''}</div>`
}
function personRow(p) {
  return button(`<span class="rw-avatar">${e((p.name||'V').split(' ').slice(0,2).map(n=>n[0]).join(''))}</span>
    <span class="rw-person"><strong>${e(p.name||'Volunteer')}</strong><small>${e([p.city,p.cohort].filter(Boolean).join(' · ')||p.id)}</small></span>
    ${badge(statusText[p.status],{usable:'rw-teal',active:'rw-blue',rejected:'rw-gold'}[p.status])}${icon('chevron-right',14)}`,'person','rw-personrow',p.id)
}
const verdicts=[['support','Support'],['against','Against'],['mixed','Mixed'],['inconclusive','Inconclusive']]
// Older saved studies use numeric counts with separate source-ID lists.
const voteIds=(h,key)=>Array.isArray(h[key])?h[key]:h[key+'Ids']||[]
const voteCount=(h,key)=>Number.isInteger(h[key])?h[key]:voteIds(h,key).length
function sourceList(s,ids,title,vote) {
  const set=new Set(ids)
  const rows=available(s.sessions).filter(p=>set.has(p.id)&&(!vote||p.status==='usable'))
  const grouped=vote&&rows.length ? verdicts.map(([key,label])=>{
    const group=rows.filter(p=>voteIds(vote,key).includes(p.id))
    return group.length?`<h3>${label} · ${group.length}</h3>${group.map(p=>{
      const quote=vote.quotes?.[p.id]
      return `<div class="rw-citation">${personRow(p)}${quote?`<blockquote>“${e(quote)}”</blockquote>`:''}</div>`
    }).join('')}`:''
  }).join('') : ''
  window.F.modal(`<div class="rw-details"><span class="eyebrow">${sourceLabel(source())} · ${interviewCount(rows.length)}</span><h2>${e(title)}</h2>${grouped||rows.map(personRow).join('')||empty('No matching interviews')}</div>`)
}
function funnel(m) {
  return `<div class="rw-funnel">${[['invited','Invited'],['replied','Replied'],['qualified','Qualified'],['completed','Completed'],['rejected','Rejected'],['usable','Usable']].map(([key,label])=>button(`<span>${label}</span><b>${e(m[key])}</b>`,'metric','rw-number '+key,key)).join('')}</div>`
}
function coverage(s,m) {
  const groups=m.coverage || []
  return `<div class="panel rw-coverage">
    <div class="rw-h"><h3>Sample coverage</h3><span class="muted">${m.active} active</span>
    <span class="rw-fill"></span>${icon('clock')} <span class="muted">ETA</span> <strong>${e(m.eta||'Estimating')}</strong></div>
    <div class="rw-cohorts">${groups.map(c=>`<div><div class="rw-h"><span>${e(c.name)}</span><b>${c.usable}${c.target?'/'+c.target:' usable'}</b></div>${c.target?progress(c.usable,c.target):''}</div>`).join('') || progress(m.usable,s.target)}</div>
    ${funnel(m)}</div>`
}
function participants(s) {
  const ui=studyUI(s), sessions=available(s.sessions)
  const current=sessions.find(p=>p.status==='active')
  const facts=Object.entries(current?.fields||{}).filter(([key])=>!/^Q\d+$/.test(key)).slice(0,3)
  const tags=facts.map(([key,value])=>badge(key.replaceAll('_',' ')+' · '+String(value).slice(0,42),'rw-teal')).join('')
  const list=sessions.filter(p=>ui.filter==='all'||ui.filter===p.status).reverse().sort((a,b)=>Number(b.status==='active')-Number(a.status==='active'))
  return `<div class="panel rw-column">
    <div class="rw-h"><h2>Interviews</h2><span class="rw-fill"></span>
    <select class="rw-filter" aria-label="Filter interviews">${Object.entries({all:'All statuses',...statusText}).map(([v,label])=>`<option value="${v}" ${ui.filter===v?'selected':''}>${label}</option>`).join('')}</select></div>
    ${current&&ui.filter==='all'?`<div class="rw-inprogress"><div class="rw-h"><span class="rw-dot"></span><strong>${e(current.name)}</strong><span class="rw-fill"></span>${button('Open transcript','person','small',current.id)}</div>${transcript(current,true)}${tags?`<div class="rw-h">${tags}</div>`:''}</div>`:''}
    ${list.slice(0,ui.limit).map(personRow).join('') || empty('No interviews')}
    ${list.length>ui.limit ? button('Load more','more','small') : ''}
    </div>`
}
const sampleLimit = () => source()==='sim'
  ? 'These interviews are fictional, so statistical significance would say nothing about real customers.'
  : 'Volunteers chose to participate. We report counts without testing statistical significance for the wider population.'
function analysisStatus(m) {
  const a=m.analysis
  if(!a)return '<small class="muted">Local phrase matching</small>'
  const running=a.status==='running'
  const missing=a.missing||0
  const label={running:'In progress',unavailable:'Unavailable',ready:'Ready',partial:'Partially analysed',idle:missing?'Pending':'Awaiting responses'}[a.status]||'Pending'
  const action=missing&&!running?button(icon('sparkles',14)+' Analyse hypotheses','analyse','small primary rw-screen'):''
  return `<div class="rw-analysis" role="status">
    <div class="rw-h">${running?'<span class="rw-dot"></span>':''}${badge(label,a.status==='unavailable'?'rw-gold':'rw-teal')}
    <span class="rw-fill"></span>${action}</div>
    ${missing?`<strong>${interviewCount(missing)} left to analyse</strong>`:''}
    ${a.message?`<small>${e(a.message)}</small>`:''}
    ${source()==='live'&&action?'<small class="rw-screen">Codex sends answer excerpts to OpenAI for analysis.</small>':''}
    </div>`
}
function claims(m,showLimit=false) {
  const rows=m.hypotheses || []
  if (!rows.length) return empty('No hypotheses')
  return `${analysisStatus(m)}<div class="rw-claims">${rows.map((h,i)=>{
    const legacy=!Array.isArray(h.support)
    const coded=h.coded??h.ids?.length??verdicts.reduce((n,[key])=>n+voteCount(h,key),0)
    const text=coded?`${coded} / ${h.total??m.usable} ${legacy?'matched':'analysed'}`:'Not yet analysed'
    const counts=verdicts.filter(([key])=>!legacy||key!=='inconclusive').map(([key,label])=>{
      const count=voteCount(h,key)
      const display=`<span>${label}</span><strong>${count}</strong>`
      return count&&voteIds(h,key).length?button(display,'claim','rw-claim '+key,i+':'+key):`<div class="rw-claim">${display}</div>`
    }).join('')
    return `<article class="rw-hyp"><h4>${e(h.name)}</h4>
      <div class="rw-h muted"><span>${text}</span>${h.pending?`<span>· ${h.pending} pending</span>`:''}</div>
      ${coded?`<div class="rw-counts">${counts}</div>`:''}</article>`
  }).join('')}</div>
    <div class="rw-h">${badge('Descriptive only')}<span class="muted">${source()==='sim'?'Fictional interviews':'Volunteer interviews'}</span></div>${showLimit?'<small class="muted">'+sampleLimit()+'</small>':''}`
}
// Preserve the expanded comparison when live polling redraws the review.
const openComparisons = new Set()
function nextCohort(d) {
  if(!d.proposal||source()!==d.mode)return ''
  const live=d.mode==='live', connected=live&&window.F.state?.crust
  const id=JSON.stringify([contextId,d.mode,d.pid,d.theme])
  const queries=d.proposal.queries.map((q,index)=>`<section class="rw-query">
    <strong>${e(q.title)}</strong><p class="rw-query-text">${e(q.query)}</p>
    <p class="muted">${e(q.rationale)}</p>
    <div class="rw-h rw-screen">${button(icon('copy',14)+' Copy query','copy-query','small',q.query)}
     ${connected?button(icon('search',14)+' Find one profile','review-search','small',JSON.stringify([d.pid,d.theme,index])):''}</div>
    </section>`).join('')
  return `<details class="rw-cohort" data-comparison="${e(id)}" ${openComparisons.has(id)?'open':''}>
    <summary>Next cohort ${live?'':badge('Rehearsal only','rw-gold')}</summary>
    <div class="rw-screener"><b>Suggested screening question</b><p>${e(d.proposal.screen)}</p></div>
    ${queries}
    ${live?`<div class="rw-h rw-screen">${connected?'':'<button type="button" data-w="connect" class="btn small">Connect Crustdata</button>'}
      ${link('View audience '+icon('arrow-right',14),'audience/'+contextId,'small')}</div>`:''}
  </details>`
}

function reviewSearch(s,value) {
  const f=window.F
  if(source()!=='live'||!f.state.crust)return
  const [pid,theme,option]=JSON.parse(value)
  const decision=available(s.decisions,'live').find(d=>d.pid===pid&&d.theme===theme)
  const query=decision?.proposal?.queries[option]?.query
  if(!query)return
  f.modal(`<div class="rw-details">
    <h2>Search for one profile?</h2>
    <p class="rw-why">${e(query)}</p>
    <p>This search sends the professional criteria above to Crustdata and may use credits. It adds any new match to your audience for screening. No invitation is sent.</p>
    <div class="rw-h"><button type="button" class="btn" id="rw-cancel">Cancel</button>
      <button type="button" class="btn primary" id="rw-confirm">Search Crustdata</button></div>
    <p role="alert" id="rw-search-error"></p>
  </div>`)
  const confirm=document.querySelector('#rw-confirm'), cancel=document.querySelector('#rw-cancel')
  const error=document.querySelector('#rw-search-error')
  cancel.onclick=f.close
  confirm.onclick=()=>safeDo(confirm,async()=>{
    if(source()!=='live'||f.id!==s.id)return
    error.textContent=''
    cancel.disabled=true
    try {
      const {result}=await f.act('discover',s.id,{strategy:'batch',decision:pid,option,query,limit:1})
      if(!confirm.isConnected||!confirm.closest('dialog[open]'))return
      const heading=result.added?'One profile added':result.count?'Already in your audience':'No match found'
      f.modal(`<div class="rw-details"><h2>${heading}</h2>
        <p>${result.count?'Check eligibility with the suggested screening question.':'Try the other comparison or review your audience criteria.'}</p>
        ${link('View audience '+icon('arrow-right'),'audience/'+s.id,'primary')}</div>`)
    } catch(err) {
      error.textContent=err.message
      cancel.disabled=false
    }
  })
}
function decision(s,d) {
  return `<article class="rw-decision">
   <div class="rw-h"><span class="eyebrow">${icon('sparkles')} Director review</span><span class="rw-fill"></span><small>${time(d.time)} IST</small></div>
   <h3>${e(d.title)}</h3>
   ${d.quote?`<blockquote>“${e(d.quote)}”</blockquote>`:''}
   <p>${e(d.reason)}</p>
   ${d.before||d.after?`<div class="rw-diff"><div><small>Before</small>${e(d.before)}</div>${icon('arrow-right')}<div><small>Next</small>${e(d.after)}</div></div>`:''}
   ${d.probe?`<p><b>New probe</b> &nbsp;${e(d.probe)}</p>`:''}
   ${d.pid?`<div class="rw-h"><span>Source interview</span>${sourceButton(s,d.pid)}</div>`:''}
   ${nextCohort(d)}
   </article>`
}
function sourceButton(s,id) {
  const p=available(s.sessions).find(row=>row.id===id&&row.status==='usable')
  if(!p)return ''
  const name=p.name||sourceLabel(source())+' interview'
  return button(icon('link',13)+' '+e(name),'person','small',p.id)
}
function references(s,text='',ids=[]) {
  const refs=available(s.sessions).filter(p=>p.status==='usable' && (text.includes(p.id)||ids.includes(p.id)))
  return refs.length?`<div class="rw-h rw-refs">${refs.map(p=>sourceButton(s,p.id)).join('')}</div>`:''
}
// Older responses end in a list of raw interview IDs. Link those to the
// corresponding lane's transcripts and remove identifiers from the prose.
function withoutIds(s,text) {
  let clean=String(text||'')
  for(const p of s.sessions)if(p.id)clean=clean.replaceAll(p.id,'')
  return clean.replace(/\b(?:sim-[a-z0-9]+-\d+|v-[a-f0-9]{8})\b/gi,'')
    .replace(/\(\s*[,·\s]*\)|\[\s*[,·\s]*\]/g,'')
    .replace(/(?:sources?|evidence|interview ids?)\s*:\s*[,·\s]*$/i,'')
    .replace(/[,·\s]+$/,'').replace(/^\s*·\s*/,'').replace(/ +· +/g,' ').trim()
}
function legacyDirector(text) {
  const findings=[],gaps=[],next=[]
  let group=findings
  const lines=text.replace(/\*\*/g,'').replace(/\s+(?=Ask\s*:)/gi,'\n').split(/\n+|(?<=[.!?])\s+(?=[A-Z])/)
  for(let line of lines) {
    line=line.trim().replace(/^(?:[-*•]|\d+\.)\s*/,'')
    const heading=line.match(/^(ask|next steps?|follow-up|gaps?|missing evidence|what[’']s missing|findings?|what we heard)\s*:\s*/i)
    if(heading) {
      group=/ask|next|follow-up/i.test(heading[1])?next:/gap|missing/i.test(heading[1])?gaps:findings
      line=line.slice(heading[0].length)
    }
    if(!line)continue
    const missing=/\b(?:missing|insufficient|no evidence|not enough|unclear|lack of|unknown|unanswered|cannot tell|cannot establish)\b/i.test(line)
    if(!heading&&missing)gaps.push(line)
    else group.push(line)
  }
  return {findings,gaps,next:next.join(' ')}
}
function directorSections(s,item) {
  const sections=item.sections||legacyDirector(withoutIds(s,item.text))
  const list=(heading,items)=>{
    const rows=(items||[]).map(v=>withoutIds(s,v)).filter(Boolean)
    return rows.length?`<section><h4>${heading}</h4><ul>${rows.map(v=>`<li>${e(v)}</li>`).join('')}</ul></section>`:''
  }
  const findings=sections.findings||[]
  const gaps=sections.gaps||[]
  const next=withoutIds(s,sections.next)
  const citations=references(s,[item.text,...findings,...gaps,sections.next].join(' '),sections.ids)
  return `<div class="rw-advice">
    ${list('What we heard',findings)}
    ${list('What’s missing',gaps)}
    ${next?`<section class="rw-why"><h4>Next step</h4><p>${e(next)}</p></section>`:''}
    ${citations?`<section><h4>Source interviews</h4>${citations}</section>`:''}
    ${!findings.length&&!gaps.length&&!next?'<p>Collect usable answers to review this study.</p>':''}
    </div>`
}
function findings(s,m) {
  const ds=available(s.decisions).reverse(), feed=available(s.feed).reverse(), ui=studyUI(s)
  const list=feed.map(item=>`<div class="rw-entry"><strong>${e(item.title)}</strong><small>${time(item.time)} IST</small>${item.sections||/director review/i.test(item.title)?directorSections(s,item):`<p>${e(withoutIds(s,item.text))}</p>${references(s,item.text)}`}</div>`).join('')
  return `<div class="panel rw-column"><div class="rw-h"><h2>Evidence</h2><span class="rw-fill"></span>${button(icon('brain')+' Ask director','director','small')}</div>
    <div class="rw-tabs">${[['claims','Hypotheses'],['feed','Research feed'],['changes','Reviews · '+ds.length]].map(([t,label])=>button(label,'tab',t===ui.tab?'on':'',t)).join('')}</div>
    ${ui.tab==='claims'?claims(m,true)+(ds.length?decision(s,ds.find(d=>d.theme)||ds[0]):empty('Review pending')):ui.tab==='changes'?ds.map(d=>decision(s,d)).join('')||empty('Review pending'):list||empty('No updates')}
    </div>`
}
function telegramLink(contact) {
  const handle=String(contact?.username||'').replace(/^@/,'')
  if(!/^[a-z0-9_]{1,32}$/i.test(handle))return ''
  return `<a class="btn small" href="https://t.me/${handle}" target="_blank" rel="noopener noreferrer">Chat with @${e(handle)} ${icon('external-link',13)}</a>`
}
function telegram(s) {
  const members=(s.contacts||[]).filter(c=>telegramLink(c))
  const bot=/^https:\/\/t\.me\/[a-z0-9_]+\?start=[a-z0-9_-]+$/i.test(s.telegramUrl)&&s.stats.live.usable<s.target?`<div class="rw-why"><h3>Interview bot</h3>
    <p>The bot collects volunteer responses in Telegram.</p>
    <a class="btn small" target="_blank" rel="noopener noreferrer" href="${e(s.telegramUrl)}">Open Telegram interview ${icon('external-link',14)}</a></div>`:''
  window.F.modal(`<div class="rw-details"><h2>Telegram</h2>${bot}
    <h3>Manual chats</h3>
    <p class="muted">Open a saved contact to chat yourself. Messages stay in Telegram. Enter consented answers using Add volunteer.</p>
    ${members.map(c=>`<div class="rw-h"><strong>${e(c.name||c.username)}</strong><span class="rw-fill"></span>${telegramLink(c)}</div>`).join('')}
    ${link('Manage Telegram contacts in Audience '+icon('arrow-right'),'audience/'+s.id,'small')}</div>`)
}
function volunteerActions(s) {
  const remaining=s.stats.live.usable<s.target
  const paused=s.status==='paused'
  const resume=available(s.sessions,'live').some(p=>p.status==='active'&&p.id===window.sessionStorage?.getItem(sessionKey(s)))
  let label=resume?'Continue interview':'Add volunteer'
  if(paused)label='Resume to add volunteers'
  const note=s.mode==='sim'?'Volunteer answers will be kept separate from the simulation.':
    remaining?'Use this device for a consented interview.':'Volunteer target reached.'
  return `<div class="rw-h rw-volunteers">
    <div><strong>Volunteer interviews</strong><p>${note}</p></div><span class="rw-fill"></span>
    ${button(icon('send',15)+' Telegram','telegram','small')}
    ${remaining?button(icon(paused?'play':resume?'arrow-right':'plus',16)+' '+label,paused?'resume':'volunteer','primary'):''}
    </div>`
}
function channels(s) {
  if(!s.voiceGroups || source()!=='live') return ''
  const open=s.status==='running' && s.stats.live.usable<s.target
  const review=s.sessions.filter(p=>p.status==='review')
  return `<section class="panel rw-stack">
    <div class="rw-h"><h2>Interviews by cohort</h2><span class="rw-fill"></span>
    <small class="muted">${e(window.F.state.voiceStatus)}</small>${open&&window.F.state.voiceStatus?button('Sync voice','sync-voice','small'):''}</div>
    ${open?`<div class="rw-h">${button('Email voice link','voice-email','primary')}
      <a class="btn" target="_blank" rel="noreferrer" href="${e(window.F.state.hostedVoiceUrl)}">Open Maya ↗</a>
      <small class="muted">Hosted by ElevenLabs · Uses Maya’s published script · No automatic import</small></div>`:''}
    ${review.length ? `<div><strong>Voice interviews awaiting review</strong>${review.map(personRow).join('')}</div>`:''}
    ${s.voiceGroups.map(g=>`<div class="rw-entry">
      <div class="rw-h"><strong>${e(g.code===s.id?'Unassigned volunteers':g.name)}</strong>
      <span class="muted">${g.count} usable · ${g.telegram} Telegram · ${g.voice} voice</span>
      <span class="rw-fill"></span>${open?`
      <a class="btn small primary" href="/static/voice.html#${e(g.code)}" target="_blank" rel="noopener">Start voice ↗</a>
      ${button('Copy cohort link','voice-copy','small',g.code)}
      ${s.telegramUrl?button('Copy Telegram link','telegram-copy','small',g.code):''}`:''}</div>
      ${g.count?`<p>${e(g.insight)}</p>`:''}</div>`).join('')}
    ${open?'<small class="muted">Cohort links include the guide, cohort description and research themes. Email voice link shares only Maya’s public URL.</small>':''}
  </section>`
}
export function live(s) {
  contextId=s.id
  if(s.status==='draft') return `<section class="panel rw-empty">${icon('users',32)}<h2>Review your audience</h2>${link('Find respondents','audience/'+s.id,'primary')}</section>`
  const m=s.stats[source()]
  return `<div class="rw-stack">
    <div class="rw-h">${lanes(s)}<span class="rw-fill"></span>
     ${s.status==='running'?button(icon('pause')+' Pause','pause','small'):s.status==='paused'?button(icon('play')+' Resume','resume','small'):''}
     ${s.status==='running'&&source()==='sim'&&m.usable<s.target ?button('Finish batch '+icon('arrow-right'),'advance','small'):''}
     ${link(icon('eye')+' Preview','preview/'+s.id,'small')}
     ${link('View report '+icon('arrow-right'),'report/'+s.id,'primary')}</div>
    ${volunteerActions(s)}
    ${coverage(s,m)}
    ${channels(s)}
    <div class="rw-columns">${participants(s)}${findings(s,m)}</div></div>`
}

function distribution(s,key,name) {
  const counts=new Map()
  const rows=available(s.sessions).filter(p=>p.status==='usable')
  for(const p of rows) {
    const v=p[key]||'Unknown'
    counts.set(v,1+(counts.get(v)||0))
  }
  return `<div class="rw-dist"><h3>${e(name)}</h3>${[...counts.entries()].sort((a,b)=>b[1]-a[1]).map(([label,n])=>`<div><div class="rw-h">${e(label)}<span class="rw-fill"></span><b>${n}</b></div>${progress(n,rows.length)}</div>`).join('') || '—'}</div>`
}
function reportChat(s) {
  const useCodex=source()==='sim'&&window.F.state?.codex
  const labels={ready:'Codex CLI',local:'Local rules'}
  return `<section class="panel rw-ask rw-column rw-story" id="rw-ask"><div class="eyebrow">04 · Follow-up</div><h2>Ask your research</h2>
    <div class="rw-chatlog">${available(s.qa).map(t=>`<div class="rw-turn ${t.role==='user'?'answered':''}"><span>${t.role==='user'?'You':e(labels[t.engine]||'Local evidence')}</span>${e(t.role==='assistant'?withoutIds(s,t.text):t.text)}${t.role==='assistant'?references(s,t.text):''}</div>`).join('')}</div>
    <form data-rform="ask" class="rw-stack rw-screen"><input class="input" name="text" placeholder="What differed between cities?" aria-label="Research question" required maxlength="1000">
    <div class="rw-h"><select name="engine" aria-label="Analysis engine" class="rw-select"><option value="ask">Local evidence</option><option value="assist" ${useCodex?'selected':''}>Codex CLI</option></select><span class="rw-fill"></span><button class="btn primary">Ask ${icon('send')}</button></div></form></section>`
}
export function report(s) {
  contextId=s.id
  const mode=source(),m=s.stats[mode],r=s.reports[mode]
  const ds=available(s.decisions).reverse()
  const asked=available(s.sessions).filter(p=>p.started)
  const duration=asked.length?Math.max(...asked.map(p=>p.ended||p.started))-Math.min(...asked.map(p=>p.started)):0
  const durationLabel=duration>=60?Math.ceil(duration/60)+' min':Math.round(duration)+' s'
  return `<div class="rw-stack rw-report">
    <div class="rw-h rw-screen">${lanes(s)}<span class="rw-fill"></span>
      ${link('View interviews','live/'+s.id,'small')}${button(icon('download')+' Print / PDF','print','small')}
      ${button(icon('plus')+' Follow-up study','followup','primary')}</div>
    <div class="rw-h rw-jumps rw-screen">${[['evidence','Evidence'],['sample','Sample & limits'],['changes','Changes'],['ask','Ask']].map(([k,title])=>button(title,'jump','small',k)).join('')}</div>
    <article class="panel rw-answer">
      <div class="rw-h"><span class="eyebrow">${sourceLabel(mode)} report</span>${badge(m.usable<s.target?'Interim':'Target met')}${badge('Descriptive only')}</div>
      <small class="rw-limit">${mode==='sim'&&s.scenarios?.length?'The simulation rotates '+s.scenarios.length+' fictional scripts. Repeated answers cannot establish statistical significance.':sampleLimit()}</small>
      <h2>${e(s.objective||s.prompt)}</h2>
      <p>${e(m.usable?r.answer:'No usable interviews yet.')}</p>
      <div class="rw-h"><strong>${m.usable} / ${s.target} usable</strong> · ${m.invited} invited · ${m.rejected} rejected ${m.invited?'· '+Math.round(100*m.replied/m.invited)+'% replied':''} ${m.completed?'· '+Math.round(100*m.rejected/m.completed)+'% rejected':''} ${asked.length?'· '+durationLabel+' elapsed':''}</div>
    </article>

    <section class="panel rw-column rw-story" id="rw-evidence">
      <div class="eyebrow">01 · Evidence</div>
      <h2>Key findings</h2>
      ${(m.usable?r.findings:[]).map(f=>`<article class="rw-finding"><h3>${e(f.title)}</h3><p>${e(f.text)}</p>${f.quote?`<blockquote>“${e(f.quote)}”</blockquote>`:''}${f.pid?sourceButton(s,f.pid):''}</article>`).join('')||empty('Awaiting evidence')}
      <h2>Hypotheses</h2>${claims(m)}
    </section>
    <section class="panel rw-column rw-story" id="rw-sample">
      <div class="eyebrow">02 · Sample</div>
      <h2>Participant mix</h2>
      <div class="rw-distgrid">${distribution(s,'city','Geography')}${distribution(s,'income','Annual income')}</div>
      <h2>Behavioural groups</h2>${(m.usable?r.personas:[]).map((p,i)=>`<div class="rw-finding"><h3>${e(p.name)}</h3><p>${e(p.text)}</p>${button(interviewCount(p.ids.length)+' '+icon('arrow-right'),'persona','small',i)}</div>`).join('')||empty('Awaiting evidence')}
      <div class="rw-why"><h3>Study limits</h3><ul>${r.limitations.map(l=>`<li>${e(l)}</li>`).join('')}</ul></div>
    </section>
    <section class="panel rw-column rw-story" id="rw-changes">
      <div class="eyebrow">03 · Fieldwork</div>
      <h2>What changed during research</h2>
      ${ds.map(d=>decision(s,d)).join('')||'<p class="muted">The first batch review will appear here.</p>'}
    </section>
    ${reportChat(s)}
  </div>`
}

// Derive context from source records so a draft never inherits other studies’ counts.
let contextId=''
const terms=s=>new Set((s.prompt+' '+s.title).toLowerCase().match(/[a-z]{4,}/g)?.filter(v=>!['what','when','which','where','customers','their','that','about','with','does','have','they','from','understand'].includes(v))||[])
function capabilities(state,s,mode) {
  const m=s.stats[mode],r=s.reports[mode],keys=terms(s)
  const others=state.studies.filter(t=>t.id!==s.id)
  const match=others.filter(t=>t.mode==='both'||t.mode===mode).map(t=>({t,score:[...terms(t)].filter(word=>keys.has(word)).length})).sort((a,b)=>b.score-a.score).find(k=>k.score)
  const other=match?.t, earlier=other?.reports[mode]?.findings[0]
  const conflict=m.hypotheses.find(h=>voteCount(h,'support')&&voteCount(h,'against'))
  const seen=new Set(others.flatMap(t=>t.profiles.map(p=>p.id)).filter(Boolean))
  const repeated=s.profiles.filter(p=>p.id&&seen.has(p.id)).length
  const gaps=mode==='sim'?m.coverage.filter(c=>c.target>c.usable).length:Number(m.usable<s.target)
  const underfilled=Object.entries(s.geo).filter(([city,pct])=>available(s.sessions,mode).filter(p=>p.status==='usable'&&p.city===city).length < Math.floor(pct*s.target/100)).map(([city])=>city)
  const biased=s.questions.find(q=>/don't you|don’t you|wouldn't you|shouldn't|surely|do you agree|obviously/i.test(q.text))
  const history=available(s.decisions,mode).reverse()
  const latest=history.find(d=>d.theme)||history[0], probe=latest?.probe||s.questions.find(q=>q.kind==='conditional')?.text
  const rows=available(s.sessions,mode).filter(p=>p.status==='usable')
  const unknown=rows.filter(p=>!p.income||/unknown|undisclosed/i.test(p.income)).length
  return [
   ['book','Brand memory',state.context||'Add category, product and audience details for the next study.',button('Edit context','brand','small')],
   ['link','Related research',other?(earlier?.title?earlier.title+' · '+earlier.text:other.title):'No shared topic in this source yet.',other?button('Use related study','related','small',other.id):link('Browse studies','experiments','small'),other],
   ['target','Reuse a hypothesis',s.hypotheses[0]||'Add a hypothesis in Design.',s.hypotheses.length?button('Create linked draft','carry','small','hypothesis'):link('Open design','setup/'+s.id,'small')],
   ['filter','Contradictory answers',conflict?`${conflict.name} · ${voteCount(conflict,'support')} for, ${voteCount(conflict,'against')} against`:'No two-sided evidence yet.',conflict?button('Compare responses','claim','small',m.hypotheses.indexOf(conflict)):link(s.status==='draft'?'Review brief':'Review report',sourceRoute(s,mode),'small')],
   ['users','Profile overlap',s.profiles.length?`${repeated} of ${s.profiles.length} profile IDs also appear in other studies.`:'No professional profiles selected.',link('Inspect audience','audience/'+s.id,'small')],
   ['chart','Coverage gaps',`${gaps} group${gaps===1?'':'s'} below target. Income missing for ${unknown} of ${interviewCount(rows.length)}. ${underfilled.length?'Below target · '+underfilled.join(', '):''}`,link('Review quotas','audience/'+s.id,'small')],
   ['message','Question bias',biased?.text||'Review wording before respondents see the guide.',link('Review questions','setup/'+s.id,'small')],
   ['wand','Adaptive probes',probe||'Try an unexpected answer and inspect the next question.',link('Try the form','preview/'+s.id,'small')],
   ['brain','Research director',latest?.reason||'Review starts after a group completes.',latest?.pid?button('See source','person','small',latest.pid):link('View research','live/'+s.id,'small')],
   ['sparkles','Next experiment',r.findings[0]?r.findings[0].title+' · '+r.findings[0].text:'Start a new study from this research question.',button('Draft follow-up','followup','small')]
  ]
}
export function context(state) {
  const s=state.studies.find(x=>x.id===contextId)||state.studies[0]
  if(!contextId&&s?.mode==='both') window.F.mode='sim'
  if(s)contextId=s.id
  const mode=s?.mode==='both'?source():s?.mode
  return `<div class="rw-stack rw-context">
    <div class="rw-h"><h1>Context &amp; AI</h1><span class="rw-fill"></span>${button(icon('edit')+' Edit brand context','brand')}</div>
    <section class="panel rw-brand"><div class="eyebrow">Shared across experiments</div><h2>${e(state.brand)}</h2><p>${e(state.context||'Add the brand and its customers to give new studies a starting point.')}</p></section>
    ${s?`<div class="rw-h"><label for="rw-source">Source study</label>
     <select class="rw-select" id="rw-source">${state.studies.map(t=>`<option value="${e(t.id)}" ${t===s?'selected':''}>${e(t.title)}</option>`).join('')}</select>
     ${s.mode==='both'?lanes(s):badge(sourceLabel(mode))}</div>
    <div class="rw-cards">${capabilities(state,s,mode).map(([ic,title,text,action,anchor],i)=>`<article class="panel">
      <div class="rw-h">${icon(ic,19)}<span class="eyebrow">${String(i+1).padStart(2,'0')}</span></div>
      <h3>${e(title)}</h3><p>${e(text)}</p>
      <div class="rw-source">${i===0?e(state.brand):link(icon('link',12)+' '+e((anchor||s).title),sourceRoute(anchor||s,mode),'rw-source-link')}</div><div>${action||''}</div>
    </article>`).join('')}</div>`:`<div>${link('Start research','home','primary')}</div>`}
   </div>`
}

function previewTurn(s,p,text) {
  p.transcript.push({role:'user',text})
  const probe=/pantry|office|workplace|employer/i.test(text)?'What happened the last time it wasn’t available at work?':
    /expensive|price|costly|too much/i.test(text)?'What did you compare the price with, and what did you actually choose?':
    /taste|flavour|sweet|bitter/i.test(text)?'What did you do with the rest of it?':
    /blinkit|zepto/i.test(text)?'Which other options did you look at before ordering?':''
  if(text!=='[Skipped]'&&probe&&!p.usedProbe&&!p.transcript.some(q=>q.text===probe)) {
    p.usedProbe=true
    const reason=probe.includes('work?')?'You mentioned workplace access. This checks what happens when it changes.':
      probe.includes('price')?'You mentioned price. This checks the alternatives you considered.':
      probe.includes('rest')?'You described the taste. This checks whether you finished the product.':
      'You mentioned a delivery app. This checks what else you considered.'
    p.transcript.push({role:'assistant',text:probe,adaptive:true,engine:'Local',reason})
    p.canSkip=true
    return
  }
  p.index++
  p.usedProbe=false
  while(p.index<s.questions.length) {
    const q=s.questions[p.index]
    const terms=String(q.when||'').toLowerCase().split(/[,|]/).map(word=>word.trim()).filter(Boolean)
    const answers=p.transcript.filter(t=>t.role==='user').map(t=>t.text).join(' ').toLowerCase()
    if(q.kind!=='conditional'||!terms.length||terms.some(word=>answers.includes(word))) {
      p.transcript.push({role:'assistant',text:q.text})
      p.canSkip=q.kind!=='required'
      return
    }
    p.index++
  }
  p.status='finished'
}
const sessionKey=s=>'fieldwork-volunteer-'+s.id
const modePreview=()=>window.F.page==='preview'
const respondent=s=>modePreview()?preview.get(s.id):available(s.sessions,'live').find(p=>p.id===sessionStorage.getItem(sessionKey(s)))
function volunteerDetails(s) {
  const options=[
    ['city','City',Object.keys(s.geo||{})],
    ['income','Annual income',Object.keys(s.income||{})],
    ['age','Age range',Object.keys(s.age||{})],
    ['cohort','Which group fits you?',s.cohorts.map(c=>c.name)]
  ]
  return `<details class="rw-demographics"><summary>About you · optional</summary>
   <div class="rw-distgrid">${options.map(([key,label,items])=>`<label>${label}
      <select class="rw-select" name="${key}"><option value="">Choose…</option>
       ${items.map(v=>`<option value="${e(v)}">${e(v)}</option>`).join('')}
       <option value="">Prefer not to answer</option></select>
    </label>`).join('')}</div></details>`
}
function consentForm(s) {
  const linked=new Set(available(s.sessions,'live').filter(p=>['active','usable'].includes(p.status)).map(p=>p.contactId))
  const contacts=(s.contacts||[]).filter(c=>!linked.has(c.id))
  const saved=contacts.length?`<label class="rw-label">Saved Telegram contact · optional
    <select class="input" name="contactId"><option value="">No linked contact</option>
      ${contacts.map(c=>`<option value="${e(c.id)}">${e([c.name,c.username?'@'+c.username.replace(/^@/,''):'',c.cohort].filter(Boolean).join(' · '))}</option>`).join('')}
    </select></label><div data-contact-chat></div>`:''
  return `<form class="panel rw-stack rw-consent" data-rform="consent">
    <h2>Before you begin</h2>
    <p>Taking part is optional. We save your answers locally and may quote them in this study’s report. You can stop at any time. Stopping excludes your answers from findings but keeps earlier replies on this device.</p>
    <p>If the researcher uses Codex for analysis, answer excerpts may go to OpenAI. Keep names, contact details and sensitive information out of your answers.</p>
    <label class="rw-label">Name or nickname · optional
      <input name="name" class="input" autocomplete="off" maxlength="70" placeholder="Leave blank to use a volunteer number">
    </label>${saved}
    ${volunteerDetails(s)}
    <label class="rw-consent-ai"><input type="checkbox" name="adaptive">
      <span><strong>Allow Codex to ask follow-up questions</strong>
      <small>Optional. Answer excerpts go to OpenAI without your contact record to tailor the next question. Leave this off for local follow-ups only.</small></span>
    </label>
    <button class="btn primary">I agree · Start interview ${icon('arrow-right')}</button>
  </form>`
}
function questionCard(p,demo) {
  const latest=p.transcript.at(-1)
  const history=p.transcript.slice(0,-1)
  const reply=history.at(-1)
  return `<form class="panel rw-stack rw-question" data-rform="reply">
      <div class="rw-h">${adaptiveTag(latest)||`<span class="eyebrow">${p.probing?'Follow-up':'Question '+(p.index+1)}</span>`}
       <span class="rw-fill"></span>${badge(p.canSkip?'Optional':'Required')}</div>
      ${latest.adaptive&&reply?.role==='user'?`<p class="rw-last">Your last answer · ${e(reply.text)}</p>`:''}
      <label for="rw-response">${e(latest.text)}</label>${whyProbe(latest)}
      <textarea rows="3" aria-label="Your answer" id="rw-response" name="text" class="input" placeholder="Your answer…" maxlength="1800" required></textarea>
      <div class="rw-thinking" role="status" hidden><span class="rw-dot"></span> Reviewing your answer and preparing the next question…</div>
      <div class="rw-h">${demo?button('Restart','start','small'):button('Stop','stop','small')}
       <span class="rw-fill"></span>${p.canSkip?button('Skip','skip','small'):''}
       <button class="btn primary">Send answer ${icon('arrow-right')}</button></div>
    </form>
    ${history.length?`<details class="panel rw-history"><summary>Previous answers</summary><div class="rw-chatlog">${transcript({transcript:history})}</div></details>`:''}`
}
export function interview(s) {
  const demo=modePreview()
  if(demo&&preview.get(s.id)?.version!==JSON.stringify(s.questions))preview.delete(s.id)
  const p=respondent(s)
  const leave=link(icon('arrow-left')+' '+(demo?'Back to study':'Return'),(demo&&s.status==='draft'?'setup/':'live/')+s.id,'small')
  const active=p?.status==='active'
  const total=s.questions.length
  const position=active?Math.min((p.index||0)+1,total):0
  const heading=`<section class="panel rw-intro">
    <div class="rw-h">${badge(demo?'Preview · unsaved':'Volunteer interview',demo?'rw-gold':'rw-teal')}<span class="rw-fill"></span>${demo?leave:''}</div>
    <h1>${e(s.title)}</h1>
    ${active?`<div class="rw-meter">${progress(position,total)}<small>Question ${position} of ${total}</small></div>`:
      !p?`<p class="muted">Up to ${total} guide question${total===1?'':'s'}, plus possible follow-ups</p>`:''}
    </section>`
  let body=''
  if(!demo&&(s.mode==='sim'||s.status!=='running')&&(!p||active)) {
    body=`<section class="panel rw-stack"><p>Interview unavailable. Please check with the researcher.</p>${leave}</section>`
  } else if(!p) {
    body=demo?`<section class="panel rw-stack"><p>Try the guide and its follow-ups. Your answers stay in this preview.</p>${button('Try the first question '+icon('arrow-right'),'start','primary')}</section>`:
     consentForm(s)+leave
  } else if(!active) {
    const another=!demo&&s.status==='running'&&s.stats.live.usable<s.target
    body=`<section class="panel rw-stack"><h2>${demo?'Preview complete':p.status==='withdrawn'?'Interview stopped':'Thanks for your time'}</h2>
       ${demo?button('Restart preview','start','primary'):button('Finish','finish','primary')}
       ${another?button(icon('plus')+' Add another volunteer','another',''):''}</section>`
  } else {
    body=questionCard(p,demo)
  }
  return `<main class="rw-interview rw-stack">${heading}${body}</main>`
}

function linkedStudy(s,type,relatedTo=null) {
  const mode=source(), f=s.reports[mode].findings[0], d=available(s.decisions).reverse().find(d=>d.probe)
  const ref=type==='hypothesis'?s.hypotheses[0]:d?.probe||(f?.title?`Investigate ${f.title.toLowerCase()} for ${s.title}`:s.prompt)
  const hint=type==='hypothesis'?'Test this hypothesis with new participants':relatedTo?'Compare across studies':'Follow-up question'
  const line=type==='hypothesis'?ref:d?.quote||f?.quote||s.prompt
  const draft=relatedTo?`For "${relatedTo.title}", explore whether ${f?.title||s.hypotheses[0]||s.topic} from "${s.title}" also applies. ${ref}`:
    type==='hypothesis'?'Test whether '+ref:ref
  window.F.modal(`<form class="rw-stack" data-rform="draft">
    <input type="hidden" name="source" value="${e(s.id)}">
    <div class="eyebrow">New study · ${sourceLabel(mode)} source</div><h2>${hint}</h2>
    <div class="rw-why"><strong>${e(s.title)}</strong><p>${e(line)}</p></div>
    <label>Research question<textarea rows="4" name="prompt" class="input" maxlength="1600" required>${e(draft)}</textarea></label>
    <p class="muted">This draft links to the original study. Respondents and counts stay separate.</p>
    <button class="btn primary">Create linked draft ${icon('arrow-right')}</button></form>`)
}
async function click(target,s,state) {
  const f=window.F,{r:key,value:v}=target.dataset
  if(key==='brand') {
    f.modal(`<form data-rform="brand" class="rw-stack"><h2>Brand context</h2>
      <label>Brand name<input class="input" name="brand" required maxlength="90" value="${e(state.brand)}"></label>
      <label>Products, audience and background<textarea class="input" maxlength="2500" name="context" rows="6">${e(state.context)}</textarea></label>
      <button class="btn primary">Save brand context</button></form>`)
    return
  }
  if(!s)return
  const ui=studyUI(s)
  if(key==='lane') {
    f.mode=v
    if(['report','live'].includes(f.page))history.replaceState(null,'','#'+f.page+'/'+s.id+'/'+v)
  }
  if(key==='tab') ui.tab=v
  if(key==='more')ui.limit+=10
  if(key==='jump')return document.getElementById('rw-'+v)?.scrollIntoView({block:'start'})
  if(key==='print')return window.print()
  if(key==='telegram')return telegram(s)
  if(key==='volunteer') {
    if(s.mode==='sim')await f.act('enable_live',s.id)
    if(f.id!==s.id||f.page!=='live')return
    const prior=respondent(s)
    if(prior?.status!=='active')sessionStorage.removeItem(sessionKey(s))
    f.mode='live'
    return f.go('interview/'+s.id)
  }
  if(key==='another') {
    sessionStorage.removeItem(sessionKey(s))
    window.scrollTo(0,0)
  }
  if(key==='copy-query') {
    try {
      await navigator.clipboard.writeText(v)
      f.toast('Query copied')
    } catch {
      const text=target.closest('.rw-query').querySelector('.rw-query-text')
      window.getSelection()?.selectAllChildren(text)
      f.toast('Query selected. Use your device’s copy command.')
    }
    return
  }
  if(key==='review-search')return reviewSearch(s,v)
  if(key==='voice-email'){
    const body = 'Hi,\n\nWould you like to try a short voice interview with Maya, our AI interviewer?\n\n'+state.hostedVoiceUrl+
      '\n\nOpen the link in your browser, start the interview and allow microphone access. You can answer aloud. Participation is optional. ElevenLabs may retain audio and transcripts. Please avoid personal details and end the call whenever you like.\n\nThank you,\nVolkano-AI'
    f.modal(`<div class="rw-stack"><h2>Email a voice interview</h2>
      <p>Review the invitation in Gmail before sending. The public link uses Maya’s current script and does not identify the participant or study.</p>
      ${s.profiles.length && state.crust?`<select id="voice-profile" class="input" aria-label="Crustdata profile"><option value="">Choose a profile</option>
        ${s.profiles.map(p=>`<option value="${e(p.id)}">${e(p.name)} · ${e(p.company)}</option>`).join('')}</select>
        ${button('Look up business email · uses Crustdata credits','voice-lookup')}`:''}
      <label>Recipient<input class="input" type="email" id="voice-recipient" required placeholder="name@example.com"></label>
      <p id="voice-contact-status" role="status"></p>
      <a class="btn primary" id="voice-compose" target="_blank" rel="noreferrer">Open Gmail draft ↗</a></div>`)
    const input=document.getElementById('voice-recipient')
    const compose=document.getElementById('voice-compose')
    const refresh=()=>{
      const params=new URLSearchParams({view:'cm',fs:'1',to:input.value,su:'A short voice interview with Maya',body})
      if(input.validity.valid)compose.href='https://mail.google.com/mail/?'+params
      else compose.removeAttribute('href')
    }
    input.oninput=refresh
    compose.onclick=()=>input.reportValidity()
    const profile=document.getElementById('voice-profile')
    if(profile)profile.onchange=()=>{input.value='';refresh()}
    input.focus()
    return
  }
  if(key==='voice-lookup'){
    const profile=document.getElementById('voice-profile'),pid=profile.value
    if(!pid)return f.toast('Select one profile first.')
    const {result}=await f.act('voiceContact',s.id,{pid,confirmed:true})
    if(!profile.isConnected||profile.value!==pid)return
    const input=document.getElementById('voice-recipient')
    input.value=result.emails[0]||''
    input.oninput()
    document.getElementById('voice-contact-status').textContent=input.value?'Verify the address before sending.':'No deliverable email found. Enter a verified address.'
    return
  }
  if(key==='voice-copy'||key==='telegram-copy'){
    const group=s.voiceGroups.find(g=>g.code===v)
    const url=key==='voice-copy'?group.url:'https://t.me/volcanointerviewbot?start='+v
    try {await navigator.clipboard.writeText(url); f.toast('Interview link copied')}
    catch {f.modal(`<h2>Copy interview link</h2><textarea readonly rows="6" style="width:100%">${e(url)}</textarea>`)}
    return
  }
  if(key==='sync-voice'){
    const {result}=await f.act('syncVoice',s.id)
    f.render();f.toast(result.message);return
  }
  if(key==='voice-accept'||key==='voice-exclude'){
    await f.act('reviewVoice',s.id,{pid:v,accept:key==='voice-accept'})
    f.close();f.render();return
  }
  if(key==='person')return f.modal(participant(s,v))
  if(key==='metric')return sourceList(s,s.stats[source()].metricIds[v],v[0].toUpperCase()+v.slice(1))
  if(key==='analyse') {
    await f.act('analyse',s.id,{mode:source()})
    if(f.id===s.id)f.render()
    return
  }
  if(key==='claim') {
    const [index,group]=v.split(':')
    const h=s.stats[source()].hypotheses[Number(index)]
    const ids=group?voteIds(h,group):verdicts.flatMap(([k])=>voteIds(h,k))
    return sourceList(s,ids,h.name,h)
  }
  if(key==='persona') {
    const item=s.reports[source()].personas[Number(v)]
    return sourceList(s,item.ids,item.name)
  }
  if(key==='director') {
    const result=await f.act('assist',s.id,{task:'director',mode:source(),text:'Challenge the leading explanation. Identify a missing comparison and propose a neutral follow-up.'})
    if(f.page!=='live'||f.id!==s.id)return
    f.render()
    return f.modal(`<div class="rw-details"><div class="eyebrow">${e(result.result.engine)}</div><h2>Director review</h2>${directorSections(s,result.result)}</div>`)
  }
  if(key==='related')return linkedStudy(state.studies.find(t=>t.id===v),'related',s)
  if(key==='followup'||key==='carry')return linkedStudy(s,v)
  if(['pause','resume','advance'].includes(key)) await f.act(key,s.id)
  if(key==='start') {
    if(modePreview()) {
      if(!s.questions.length)return f.toast('Add a question first')
      const index=s.questions.findIndex(q=>q.kind!=='conditional')
      const q=s.questions[index]
      preview.set(s.id,{version:JSON.stringify(s.questions),status:'active',transcript:[{role:'assistant',text:q.text}],index,canSkip:q.kind!=='required'})
    }
  }
  if(key==='finish') {
    sessionStorage.removeItem(sessionKey(s))
    f.mode='live'
    return f.go('live/'+s.id)
  }
  if(key==='stop')await f.act('stop',s.id,{pid:respondent(s).id})
  if(key==='skip') {
    if(modePreview())previewTurn(s,respondent(s),'[Skipped]')
    else await f.act('reply',s.id,{pid:respondent(s).id,text:'',skip:true})
  }
  f.render()
}
async function submit(form,s) {
  const f=window.F,kind=form.dataset.rform,payload=Object.fromEntries(new FormData(form))
  for (const key of ['text','prompt','brand']) if(key in payload&&!payload[key].trim())return f.toast('Enter a response first')
  if(kind==='brand') {
    await f.act('context','',payload)
    f.close()
  } else if(kind==='draft') {
    const next=await f.act('followup',payload.source,{prompt:payload.prompt,source:payload.source,mode:source(),staged:true})
    f.close()
    return f.go('setup/'+next.id)
  } else if(kind==='consent') {
    const {name='',contactId='',adaptive,...demographics}=payload
    const response=await f.act('begin',s.id,{mode:'live',name:name.trim(),contactId,adaptive:adaptive==='on',demographics})
    sessionStorage.setItem(sessionKey(s),response.result.pid)
    window.scrollTo(0,0)
  } else if(kind==='reply') {
    const p=respondent(s)
    if(modePreview())previewTurn(s,p,payload.text.trim())
    else await f.act('reply',s.id,{pid:p.id,text:payload.text})
    window.scrollTo(0,0)
  } else if(kind==='ask') {
    const answer=await f.act(payload.engine,s.id,{text:payload.text,mode:source(),task:'report'})
    if(answer.result?.engine)f.toast(answer.result.engine)
  }
  f.render()
}
async function safeDo(el,fn) {
  if(document.querySelector('[data-results-busy]'))return
  const label=el.innerHTML
  const thinking=el.dataset.r==='stop'?null:el.form?.querySelector('.rw-thinking')
  if(thinking) {
    thinking.hidden=false
    el.form.elements.text.readOnly=true
  }
  el.dataset.resultsBusy='yes'
  el.disabled=true
  try {
    const codex=el.form?.elements.engine?.value==='assist'||(el.dataset.r==='director'&&window.F.state?.codex)
    el.textContent=thinking?'Thinking…':codex?'Asking Codex…':'Working…'
    await fn()
  } catch(error) {
    console.warn('Research action failed',error.message)
  } finally {
    if(el.isConnected) {
      if(thinking) {
        thinking.hidden=true
        el.form.elements.text.readOnly=false
      }
      el.innerHTML=label
      el.disabled=false
      delete el.dataset.resultsBusy
    }
  }
}
let handlers
export function bindResults(state,s) {
  const f=window.F
  handlers?.abort()
  if(!['live','report','interview','preview','context'].includes(f.page))return
  handlers=new AbortController()
  const signal=handlers.signal
  if(f.page==='context') {
    s=state.studies.find(x=>x.id===contextId)||state.studies[0]
    if(s&&s.mode!=='both') f.mode=s.mode
    document.querySelector('#rw-source')?.addEventListener('change',ev=>{
      contextId=ev.target.value
      f.render()
    },{signal})
  }
  document.querySelector('select[name="contactId"]')?.addEventListener('change',ev=>{
    const contact=s.contacts.find(c=>c.id===ev.target.value)
    const name=ev.target.form.elements.name
    name.disabled=!!contact
    name.placeholder=contact?contact.name:'Leave blank to use a volunteer number'
    name.closest('label').hidden=!!contact
    document.querySelector('[data-contact-chat]').innerHTML=telegramLink(contact)
  },{signal})
  if(f.page==='report') {
    let closed=[]
    window.addEventListener('beforeprint',()=>{
      closed=Array.from(document.querySelectorAll('.rw-report details:not([open])'))
      closed.forEach(el=>el.open=true)
    },{signal})
    window.addEventListener('afterprint',()=>closed.forEach(el=>el.open=false),{signal})
  }
  document.querySelectorAll('[data-comparison]').forEach(el=>{
    el.addEventListener('toggle',()=>{
      if(el.open)openComparisons.add(el.dataset.comparison)
      else openComparisons.delete(el.dataset.comparison)
    },{signal})
  })
  document.querySelector('.rw-filter')?.addEventListener('change',ev=>{
    studyUI(s).filter=ev.target.value
    studyUI(s).limit=7
    f.render()
  },{signal})
  document.addEventListener('click',ev=>{
    const target=ev.target.closest('[data-r]')
    if(target)safeDo(target,()=>click(target,s,state))
  },{signal})
  document.addEventListener('submit',ev=>{
    const form=ev.target.closest('[data-rform]')
    if(!form)return
    ev.preventDefault()
    safeDo(form.querySelector('button:not([type="button"])'),()=>submit(form,s))
  },{signal})
  document.querySelectorAll('.rw-chatlog').forEach(log=>{log.scrollTop=log.scrollHeight})
}
