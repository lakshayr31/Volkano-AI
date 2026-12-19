// Workspace views keep filters local. Persist study edits through the shared CSV server.
import {bindDesign} from './design.js'
export {setup} from './design.js'

const esc = value => window.F.esc(String(value ?? ''))
const icon = (name, size=17) => window.F.icon(name,size)
const byId = id => document.getElementById(id)
const all = (selector, node=document) => [...node.querySelectorAll(selector)]
const ui = {prompt:'', status:'all', search:'', running:false, tab:'', group:'', filter:''}
const searchDrafts=new Map()
const statuses = {draft:'Draft',running:'Running',paused:'Paused',complete:'Complete'}
const stages = {setup:'Design',audience:'Audience',live:'Live',report:'Report'}
const targets = {geo:'Geography',income:'Annual income',age:'Age group'}
const starters = [
  ['refresh','Repeat purchases','Why do customers who try our skincare brand once rarely buy a second product?'],
  ['target','Price sensitivity','How does price affect protein bar purchases among working professionals in Bengaluru?'],
  ['users','Customer habits','What do people in Bengaluru and Pune drink on their commute, and why?'],
  ['sparkles','Product testing','What would make first-time buyers of our new coffee blend choose it over their usual coffee?']
]
const tag = (text,tone='') => `<span class="badge ${tone}">${esc(text)}</span>`
const badge = status => `<span class="badge w-${esc(status)}"><span class="w-dot"></span>${esc(statuses[status])}</span>`
const sorted = state => [...state.studies].sort((a,b)=>b.updated-a.updated)
const route = s => (s.status==='draft'?'setup':s.status==='complete'?'report':'live')+'/'+encodeURIComponent(s.id)
const percent = (value,total) => Math.max(0,Math.min(100,total?100*value/total:0))
const progress = (value,total) => `<div class="progress"><i style="width:${percent(value,total)}%"></i></div>`
const shortTime = t => new Date(t*1000).toLocaleString('en-IN',{day:'numeric',month:'short',hour:'2-digit',minute:'2-digit',timeZone:'Asia/Kolkata'})
const actionButton = (name,label,style='') => `<button type="button" data-w="${name}" class="btn ${style}">${label}</button>`
const tool = (name,label,svg,disabled=false) => `<button type="button" class="w-icon" data-w="${name}" title="${label}" aria-label="${label}" ${disabled?'disabled':''}>${icon(svg,15)}</button>`
const planning = s => ['brief','drafting'].includes(s.phase)
const studyTitle = s => {
  if(!planning(s))return s.title
  const text=s.prompt?.trim()||'New research brief'
  return text.length<=76?text:text.slice(0,76).replace(/\s+\S*$/,'')+'…'
}
const logo = '<svg width="30" height="30" viewBox="0 0 32 32" fill="none" aria-hidden="true"><rect width="32" height="32" rx="9" fill="#086759"/><path d="M7 9h18M7 14h13m-13 5h8m-8 5h3" stroke="#e8fff4" stroke-width="2.7" stroke-linecap="round"/><path d="M17 24l8-8" stroke="#a7e6bc" stroke-width="2.7" stroke-linecap="round"/></svg>'

function studyHeader(s,page){
  const showMetrics = s.status!=='draft'
  const source = s.mode==='live'?'Volunteer':s.mode==='both'?'Simulation + volunteer':'Simulation'
  return `<header class="w-study">
    <div class="row w-between">
      <h1>${esc(studyTitle(s))}</h1>
      <div class="row w-tight w-wrap">${s.demo?tag('Demo study','w-amber'):''}${badge(s.status)}
      ${showMetrics?tag(source):''}</div>
    </div>
    <nav class="w-stepnav" aria-label="Study">
      ${Object.entries(stages).map(([key,label])=>{
        const caption = icon({setup:'file',audience:'users',live:'activity',report:'chart'}[key],16)+label
        if(key==='audience'&&planning(s))return `<span aria-disabled="true" title="Finish the research design first">${caption}</span>`
        return !showMetrics && ['live','report'].includes(key)?`<span title="Launch research first">${caption}</span>`:
          `<a href="#${key}/${encodeURIComponent(s.id)}" ${key===page?'aria-current="page"':''}>${caption}</a>`
      }).join('')}
    </nav>
  </header>`
}

export function shell(state,content){
  const {page,id}=window.F
  const s=stages[page]?state.studies.find(x=>x.id===id):null
  const active=s?'experiments':page
  const brand=state.brand||'Research workspace'
  const nav=[['home','home','Home'],['experiments','flask','Experiments'],['context','brain','Context & AI']]
  const recent=sorted(state).slice(0,5)
  return `<button class="w-backdrop" type="button" data-w="menu" aria-label="Close navigation"></button>
    <aside class="w-rail" id="w-nav">
      <a class="row w-mark" href="#home">${logo}Fieldwork</a>
      <a class="w-brand row" href="#context" title="Edit brand context"><b class="w-avatar">${esc(brand.slice(0,1).toUpperCase())}</b><span class="w-grow">${esc(brand)}<small>Brand workspace</small></span>${icon('chevron-right',15)}</a>
      <nav aria-label="Main">${nav.map(([key,svg,label])=>`<a href="#${key}" ${active===key?'aria-current="page"':''}>${icon(svg,18)}${label}${key==='experiments'?`<span class="w-count">${state.studies.length}</span>`:''}</a>`).join('')}</nav>
      ${recent.length?`<div class="w-recent"><h4 class="eyebrow">Recent studies</h4>
        ${recent.map(item=>`<a href="#${route(item)}" class="row" ${item.id===id?'aria-current="page"':''} title="${esc(studyTitle(item))}"><i class="w-dot ${esc(item.status)}"></i><span class="w-truncate">${esc(studyTitle(item))}</span></a>`).join('')}</div>`:''}
      <div class="w-services">
        <button type="button" class="w-provider" data-w="codex">${icon('bot')} Codex CLI <small class="${state.codex?'on':''}">${state.codex?'Available':'Local rules'}</small></button>
        <button type="button" class="w-provider" data-w="connect">${icon('globe')} Crustdata <small class="${state.crust?'on':''}">${state.crust?'Configured':'Connect'}</small></button>
      </div>
    </aside>
    <div class="w-viewport">
      <div class="row w-top">
        <button class="w-mobile w-icon" type="button" data-w="menu" aria-controls="w-nav" aria-expanded="false" aria-label="Open navigation">${icon('menu',21)}</button>
        <a class="w-crumb-extra" href="#home">Workspace</a><span class="w-crumb-extra">${icon('chevron-right',14)}</span>
        ${s?`<a href="#experiments">Experiments</a>${icon('chevron-right',14)}<b class="w-truncate">${esc(studyTitle(s))}</b>`:`<b>${nav.find(([key])=>key===active)?.[2]||'Home'}</b>`}
        <div class="row w-top-actions">
          <span class="w-clock row w-small">${icon('calendar',15)}${new Date().toLocaleDateString('en-IN',{weekday:'short',day:'numeric',month:'short',timeZone:'Asia/Kolkata'})}</span>
          ${page!=='home'?actionButton('new',icon('plus',15)+' New study','small'):''}
        </div>
      </div>
      <main class="w-main">${s?studyHeader(s,page):''}${content}</main>
    </div>`
}

// Contour lines are decorative, with no connection to study metrics.
function contours(){
  const paths = Array.from({length:21},(_,i)=>`<path d="M -60 ${60+i*12} C 50 ${55+i*14} 50 ${230+i*6} 140 ${235+i*6} S 315 ${197+i*8} 370 ${350+i*8}"/>`).join('')
  return `<svg class="w-landscape" aria-hidden="true" preserveAspectRatio="none" viewBox="0 0 1100 325" fill="none" stroke="#6eaf93" stroke-width="1" opacity=".27">${paths}<g transform="translate(1100 348) scale(-1 -1)">${paths}</g></svg>`
}
function composer(){
  return `<div class="w-hero">
    ${contours()}
    <div class="row eyebrow">${icon('sparkles',15)} New research</div>
    <h1>What do you want to understand?</h1>
    <form class="w-composer" id="w-create">
      <textarea required rows="2" maxlength="2000" name="prompt" aria-label="Research question" placeholder="Why do first-time customers choose us, and what keeps them from returning?">${esc(ui.prompt)}</textarea>
      <div class="row w-between"><a href="#context" class="row w-tight muted">${icon('book',15)} Brand context</a>
      <button class="btn primary" type="submit">Design study ${icon('arrow-right',16)}</button></div>
    </form>
    <div class="row w-starters">${starters.map(([svg,name],i)=>`<button type="button" data-starter="${i}">${icon(svg,15)} ${name}</button>`).join('')}</div>
  </div>`
}
function statsLine(s,mode){
  const m=s.stats[mode]
  return `<div class="stack w-tight">
  <div class="row w-between w-small"><span>${mode==='sim'?'Simulation':'Volunteer'} · Usable</span><b>${m.usable} / ${s.target}</b></div>
  ${progress(m.usable,s.target)}
  <div class="row w-between muted w-small"><span>${m.rejected} rejected</span><span>${icon('clock',13)} ${s.status==='running'?'ETA ':''}${esc(m.eta||'Estimating')}</span></div></div>`
}
function card(s){
  const draft=s.status==='draft'
  const [tone,svg]={draft:['lilac','file'],running:['','activity'],paused:['amber','pause'],complete:['blue','chart']}[s.status]
  return `<a class="panel w-card" href="#${route(s)}">
    <div class="w-card-title"><span class="w-card-art ${tone}">${icon(svg,19)}</span>
      <div class="row w-tight">${s.demo?tag('Demo','w-amber'):''}${badge(s.status)}</div>
    </div>
    <div class="w-card-core"><h3>${esc(studyTitle(s))}</h3>
      ${planning(s)?`<span class="row muted w-small">${icon('message',14)} ${s.phase==='brief'?'Clarifying the research question':'Preparing the study design'}</span>`:
      `<span class="row muted w-small">${icon('layers',14)} ${s.cohorts.length} cohorts · ${s.batch} per batch</span>`}
    </div>
    ${planning(s)?'':draft?`<div class="row w-between w-small muted"><span>${s.questions.length} questions</span><span>Target · ${s.target} interviews</span></div>`:
      (s.mode==='both'?['sim','live']:[s.mode]).map(m=>statsLine(s,m)).join('')}
    <div class="row w-between w-card-foot"><span>${shortTime(s.updated)} IST</span>
      <span class="w-link">${({draft:'Review brief',complete:'See report',running:'View live',paused:'Review pause'})[s.status]}${icon('arrow-right',15)}</span></div>
  </a>`
}
function cards(state){
  const filter=window.F.page==='experiments'?ui.search.trim().toLowerCase():''
  const items=sorted(state).filter(s=>(ui.status==='all'||s.status===ui.status) && [studyTitle(s),s.prompt].join(' ').toLowerCase().includes(filter))
  if(!items.length) return `<div class="panel w-empty">${state.studies.length?'No matching experiments':'No experiments yet'}</div>`
  return items.map(card).join('')
}
export function home(state){
  const full=window.F.page==='experiments'
  return `${full?'':composer()}
  <div class="row w-between w-list-head" ${full?'style="margin-top:0"':''}>
    <div class="row"><h2>${full?'All experiments':'Your experiments'}</h2>${tag(state.studies.length)}
      ${state.studies.some(s=>s.status==='running')?tag(state.studies.filter(s=>s.status==='running').length+' running','w-running'):''}</div>
    <div class="row w-wrap">
      ${full?'<input class="input" type="search" id="w-filter" placeholder="Search experiments" aria-label="Search experiments" value="'+esc(ui.search)+'">':''}
      <select class="input" id="w-status" aria-label="Filter experiments">${Object.entries({all:'All statuses',...statuses}).map(([v,text])=>`<option value="${v}" ${v===ui.status?'selected':''}>${text}</option>`).join('')}</select>
      ${full?'':'<a href="#experiments" class="w-link">View all '+icon('arrow-right',15)+'</a>'}
    </div>
  </div>
  <div id="w-cards" class="w-study-grid">${cards(state)}</div>`
}

const palette=['#157464','#83be9e','#7b8abc','#edb670','#b8a1cf','#65a7b4']
function quota(s,key){
  const values=Object.entries(s[key])
  return `<div class="w-quota">
    <div class="row w-between"><strong>${targets[key]}</strong>${s.status==='draft'?tool(key,'Edit '+targets[key],'edit'):''}</div>
    <div class="progress">${values.map(([,value],i)=>`<i style="width:${percent(value,100)}%;background:${palette[i%palette.length]}"></i>`).join('')}</div>
    ${values.map(([label,value],i)=>`<div class="w-quota-item"><i class="w-dot" style="background:${palette[i%palette.length]}"></i><span>${esc(label)}</span><b>${esc(value)}%</b></div>`).join('')}
    </div>`
}
function poolTabs(s){
  return `<div class="w-pool">${[['profiles','Crustdata profiles'],['people','Simulated panel · Fictional']].map(([key,name])=>
    `<button type="button" data-pool="${key}" aria-pressed="${ui.tab===key}">${name} · ${s[key].length}</button>`).join('')}</div>`
}

function proposedGroup(s,p){
  return s.cohorts.some(c=>c.name===p.proposedCohort)?p.proposedCohort:null
}
const known=value=>typeof value==='string'&&value.trim()&&!/^(unknown|unavailable|unverified|n\/a|not available)$/i.test(value.trim())
const enriched=p=>p.enrichment?.status==='matched'
const nonempty=item=>Object.values(item).some(known)
function rosterSummary(s){
  if(!s.profiles.length||ui.tab!=='profiles')return ''
  // One current industry per prospect. Multiple job records must not inflate coverage.
  const rows=s.profiles.map(p=>{
    const data=enriched(p)?p.enrichment:{}
    const jobs=(data.jobs||[]).filter(nonempty)
    const job=jobs.find(j=>j.current&&known(j.industry))
    return {group:proposedGroup(s,p),matched:enriched(p),checked:!!p.enrichment,employer:p.company,title:p.role,city:p.city,
      industry:job?.industry,headline:data.headline,summary:data.summary,jobs:jobs.length,
      schools:(data.schools||[]).filter(nonempty).length,skills:(data.skills||[]).filter(known).length}
  })
  const groups=[...s.cohorts.map(c=>c.name),null]
  const fields={employer:'Employer',title:'Title',city:'City',industry:'Current industry',headline:'Headline',summary:'Summary',jobs:'Work history',schools:'Education',skills:'Skills'}
  const coverage=groups.map((name,i)=>{
    const group=rows.filter(p=>p.group===name)
    const n=group.length
    const top=['employer','title','industry'].map(key=>{
      const values=group.map(p=>p[key]).filter(known)
      const freq=new Map()
      for(const value of values){
        const id=value.trim().toLowerCase()
        const count=freq.get(id)?.count||0
        freq.set(id,{value,count:count+1})
      }
      const first=[...freq.values()].sort((a,b)=>b.count-a.count)[0]
      return {key,...first,total:values.length,flag:values.length>=3&&first.count/values.length>=.6}
    })
    const flag=top.find(t=>t.flag)
    const recommendation=!n?
      (name?'Find new prospects or assess unassigned profiles.':'No unassigned prospects.') :
      flag?`Next round · Seek a wider mix beyond ${flag.value} (${fields[flag.key].toLowerCase()}).`:
      name===null?'Review fit and propose a cohort before screening.':
      group.some(r=>!r.matched)?'Check missing professional details, then screen for eligibility.':
      'Verify eligibility and behaviour before interviewing.'
    return `<article class="w-gap">
      <button type="button" data-gap="${i}" aria-pressed="${ui.group===name}" class="row w-between">
        <strong>${esc(name??'Unassigned')}</strong>${tag(n+' prospect'+(n===1?'':'s'))}
      </button>
      <div class="w-small muted">${group.filter(r=>r.matched).length} enriched · ${group.filter(r=>!r.checked).length} unchecked · ${group.filter(r=>r.checked&&!r.matched).length} no match${name!==null?' · '+esc(s.cohorts[i].target)+' interview target':''}</div>
      ${top.filter(t=>t.total).map(t=>`<div class="row w-between w-small"><span>${fields[t.key]} · ${esc(t.value)}</span>${tag(t.count+'/'+t.total+(t.flag?' concentrated':''),t.flag?'w-amber':'')}</div>`).join('')}
      <div class="w-small w-next">${esc(recommendation)}</div>
      <details><summary>Known and missing fields</summary>${Object.entries(fields).map(([key,label])=>{
        const count=group.filter(r=>typeof r[key]==='number'?r[key]>0:known(r[key])).length
        return `<div class="row w-between"><span>${label}</span><span>${count} known · ${n-count} missing</span></div>`
      }).join('')}</details>
    </article>`
  }).join('')
  return `<div class="stack w-tight"><div class="row w-between"><h3>Proposed cohorts</h3><small class="muted">Full roster · Concentration ≥60% of at least 3 known values</small></div>
    <div class="w-gap-grid">${coverage}</div></div>`
}

// Keep each unsent search in this tab. A prospective search never patches the study design.
function discoveryDraft(s){
  const paths=s.strategies||[]
  const signature=JSON.stringify([s.target,paths.map(p=>[p.id,p.query])])
  if(searchDrafts.get(s.id)?.signature!==signature){
    searchDrafts.set(s.id,{
      signature,queries:new Map(),selected:new Set(paths.map(p=>p.id)),
      limit:String(Math.min(100,Math.max(paths.length,s.target))),errors:[]
    })
  }
  return searchDrafts.get(s.id)
}
// Mirrors discover_many: allocate the total once, in card order.
function splitSearch(s,draft){
  const total=Number(draft.limit)
  const selected=s.strategies.filter(path=>draft.selected.has(path.id))
  const n=selected.length
  const error=!n?'Select at least one strategy.':
    !Number.isInteger(total)||total<n||total>100?('Choose a total of '+n+' to 100 profiles.'):''
  const counts=new Map(selected.map((path,i)=>[path.id, error?0:Math.floor(total/n)+(i<total%n?1:0)]))
  return {error,counts,selected,total}
}
const profileCount=n=>n+' profile'+(n===1?'':'s')
function searchTitle(match){
  const title=match.title||'Custom search'
  return match.strategy==='batch'?'Next batch · '+title:title
}
function searchHistory(runs,profile=false){
  if(!runs?.length)return ''
  const rows=[...runs].sort((a,b)=>b.time-a.time)
  const latest=rows[0]
  return `<details class="w-runs w-small"><summary>${profile?'Matched searches':'Search history'} · ${rows.length}${profile?'':`<span class="muted">Latest · ${esc(searchTitle(latest))} · ${esc(latest.count)} returned · ${esc(latest.added)} new</span>`}</summary>
    ${rows.map(run=>`<div class="w-profile-item">
      <div class="row w-between"><strong>${esc(searchTitle(run))}</strong><span class="muted">${run.time?esc(shortTime(run.time))+' IST':''}</span></div>
      ${profile?'':`<div>${esc(run.count)} returned · ${esc(run.added)} new</div>`}
      <div class="muted">${esc(run.query)}</div>
      ${run.screen?`<div>Screen for eligibility · ${esc(run.screen)}</div>`:''}
    </div>`).join('')}</details>`
}
function discoveryForm(s){
  const draft=discoveryDraft(s)
  const {counts}=splitSearch(s,draft)
  return `<form class="stack" id="w-discover">
    <div class="w-paths" role="group" aria-label="Search strategies">
      ${s.strategies.map((path,i)=>{
        const checked=draft.selected.has(path.id)
        const query=draft.queries.get(path.id)??path.query
        return `<article class="w-path stack">
          <label class="w-pick"><input type="checkbox" data-path="${esc(path.id)}" ${checked?'checked':''}>
            <strong>${esc(path.title)}</strong><span class="badge w-ready" data-share>${profileCount(counts.get(path.id)||0)}</span>
          </label>
          <div class="w-small">${esc(path.rationale)}</div>
          <div class="w-small muted">${esc(path.signal)}${path.id==='interest'?' · No social posts':''}</div>
          <div class="stack w-tight w-query">
            <div class="row w-between w-small"><label for="w-query-${i}">Profile query</label>
              <button type="button" class="w-link" data-restore ${query===path.query?'hidden':''}>Restore suggestion</button></div>
            <textarea id="w-query-${i}" class="input" name="query" aria-label="${esc(path.title)} profile query" rows="3" required minlength="2" maxlength="600" ${checked?'':'disabled'}>${esc(query)}</textarea>
            <details class="w-small"><summary>Ask during screening</summary>${esc(path.screen)}</details>
          </div>
        </article>`
      }).join('')}
    </div>
    <div class="row w-between">
      <div class="stack w-tight"><strong id="w-split" aria-live="polite"></strong>
        <span class="muted w-small">Uses Crustdata credits · No outreach · Overlapping profiles count once in the roster.</span>
      </div>
      <div class="row w-wrap"><label class="row w-small">Total profiles <input aria-label="Total profiles" class="input" style="width:80px" type="number" min="1" max="100" name="limit" value="${esc(draft.limit)}" required></label>
        <button type="submit" class="btn primary" ${window.F.state.crust?'':'disabled'}>${icon('search',15)} Search Crustdata</button></div>
    </div>
    ${draft.errors.length?`<div class="w-note warn" role="alert">${draft.errors.map(esc).join('<br>')}</div>`:''}
  </form>${searchHistory(s.discoveryRuns)}`
}
const matchTitles=p=>[...new Set((p.matches||[]).map(searchTitle))]
function matchFilter(s){
  if(ui.tab!=='profiles')return ''
  const titles=[...new Set(s.profiles.flatMap(matchTitles))]
  if(!titles.length)return ''
  return `<select class="input" id="w-match-filter" aria-label="Filter by search strategy"><option value="">All strategies</option>
    ${titles.map(t=>`<option value="${esc(t)}" ${ui.match===t?'selected':''}>${esc(t)}</option>`).join('')}</select>`
}
function drawPool(s){
  const sim=ui.tab==='people'
  const records=s[ui.tab]
  const rows=records.filter(p=>{
    if(!sim&&ui.match&&!matchTitles(p).includes(ui.match))return false
    const group=sim?p.cohort:proposedGroup(s,p)
    const fields=[p.id,p.name,p.role,p.city,p.company,group??'Unassigned',p.enrichment?.headline,...(p.enrichment?.skills||[])]
    return (ui.group===''||group===ui.group) && fields.join(' ').toLowerCase().includes(ui.filter.trim().toLowerCase())
  })
  if (!rows.length) return `<div class="w-empty">${records.length?'No matching profiles':sim?'No simulated participants':'No profiles yet · Run a Crustdata search'}</div>`
  const pick=!sim&&window.F.state.enrichment
  return `<table><thead><tr>${pick?'<th class="w-check"><input type="checkbox" aria-label="Select all visible profiles" id="w-all-profiles"></th>':''}<th>Person</th><th>Role &amp; company</th><th>City</th><th>${sim?'Income':'Proposed cohort'}</th><th>${sim?'Cohort':'Profile detail'}</th><th></th></tr></thead>
  <tbody>${rows.map(p=>`<tr>${pick?`<td class="w-check"><input type="checkbox" data-pick="${esc(p.id)}" aria-label="Select ${esc(p.name||'profile')}"></td>`:''}<td><button type="button" data-person="${esc(p.id)}" class="w-link">${esc(p.name||'View profile')}</button>
    ${!sim&&p.matches?.length?`<div class="w-matches">${matchTitles(p).map(t=>tag(t)).join('')}</div>`:''}</td>
  <td>${esc(p.role||'Unknown')}<br><small class="muted">${esc(p.company)}</small></td>
  <td>${esc(p.city||'Unknown')}</td><td>${esc(sim?p.income||'Unknown':proposedGroup(s,p)??'Unassigned')}</td>
  <td>${sim?esc(p.cohort):enriched(p)?tag('Enriched','w-ready'):tag(p.enrichment?'No match':'Basic')}</td>
  <td><button type="button" data-person="${esc(p.id)}" class="w-icon" aria-label="Review profile">${icon('chevron-right')}</button></td></tr>`).join('')}</tbody></table>`
}
function cohortOptions(s){
  return `<option value="">Unassigned</option>${s.cohorts.map(c=>`<option value="${esc(c.name)}">${esc(c.name)}</option>`).join('')}`
}
function bulkAssignment(s){
  return `<form class="row w-between" id="w-bulk" hidden>
    <strong aria-live="polite" id="w-selected"></strong>
    <div class="row w-wrap">
      <select class="input w-grow" name="cohort" aria-label="Proposed cohort for selected profiles" required>
        <option disabled selected>Choose proposed cohort</option>${cohortOptions(s)}
      </select>
      <button class="btn small primary" type="submit" disabled>Apply to selected</button>
    </div>
  </form>`
}
function telegramPeople(s){
  const contacts=s.contacts||[]
  const bot=/^https:\/\/t\.me\/[a-z0-9_]+\?start=[a-z0-9_-]+$/i.test(s.telegramUrl)?s.telegramUrl:''
  return `<section class="panel stack" id="w-telegram">
    <div class="row w-between">
      <div class="row w-wrap"><h3>${icon('send')} Telegram contacts</h3>${tag(contacts.length)}</div>
      <div class="row w-wrap">${bot?`<a class="w-link" href="${esc(bot)}" target="_blank" rel="noopener noreferrer">Interview bot ${icon('external-link',14)}</a>`:''}
        ${actionButton('contact',icon('plus',14)+' Add contact','small')}</div>
    </div>
    <p class="muted w-small">Add people you know. Opening a chat sends nothing. Only completed, accepted interviews count towards the target.</p>
    ${contacts.length?`<div class="w-contact-list">${contacts.map(person=>{
      const username=String(person.username||'').replace(/^@/,'')
      const group=s.cohorts.some(c=>c.name===person.cohort)?person.cohort:''
      return `<div class="row w-between">
        <div class="row w-wrap"><strong>${esc(person.name)}</strong><span class="muted">@${esc(username)}</span>${tag(group?'Proposed · '+group:'Unassigned')}</div>
        ${/^[a-z0-9_]+$/i.test(username)?`<a class="w-link" href="https://t.me/${encodeURIComponent(username)}" target="_blank" rel="noopener noreferrer">Open chat ${icon('external-link',14)}</a>`:''}
      </div>`
    }).join('')}</div>`:''}
  </section>`
}
function addContact(s){
  const F=window.F
  ask('Add Telegram contact',`
    <label class="w-field">Name<input class="input" name="name" maxlength="100" required></label>
    <label class="w-field">Telegram username<input class="input" name="username" placeholder="@username" autocomplete="off" autocapitalize="none" maxlength="33" pattern="@?[A-Za-z][A-Za-z0-9_]{3,31}" title="Use 4–32 letters, numbers or underscores, starting with a letter." required></label>
    <label class="w-field">Proposed cohort (optional)<select class="input" name="cohort">${cohortOptions(s)}</select></label>
    <p class="w-small muted">Stored locally in this study. No message will be sent.</p>`,
    'Add contact',async data=>{
      await F.act('add_contact',s.id,{name:data.get('name').trim(),username:data.get('username').trim(),cohort:data.get('cohort')})
      if(F.page!=='audience'||F.id!==s.id)return
      F.close();F.render()
      byId('w-telegram').scrollIntoView({block:'nearest'})
      F.toast('Telegram contact saved')
    })
}
export function audience(s){
  if(planning(s))return '<p class="w-note">Finish your research design to choose an audience.</p>'
  if(ui.audience!==s.id) Object.assign(ui,{audience:s.id,tab:s.profiles.length||!s.demo?'profiles':'people',group:'',filter:'',match:''})
  const locked=s.status!=='draft'
  return `<div class="stack w-audience">
    <div class="row w-between">
      <div class="row w-wrap"><h2>Audience strategy</h2>${tag(s.target+' interviews')}${tag(s.cohorts.length+' cohorts')}</div>
      <div class="row w-wrap">${actionButton('contacts',icon('send',15)+' Telegram · '+(s.contacts?.length||0),'small')}${locked?`<a class="btn primary" href="#live/${encodeURIComponent(s.id)}">View research ${icon('arrow-right')}</a>`:
        actionButton('refine',icon('sparkles',15)+' Refine audience')+actionButton('launch','Launch research '+icon('arrow-right'),'primary')}</div>
    </div>
    <section class="panel stack">
      <div class="w-quotas">${Object.keys(targets).map(key=>quota(s,key)).join('')}</div>
      <div class="muted w-small">${icon('info',14)} Recruitment targets only. Ask participants to self-report income, age and behaviour during screening.</div>
      <div class="row w-between"><h3>Comparison groups</h3>
       ${!locked?actionButton('cohorts',icon('edit',14)+' Edit cohorts','small'):''}</div>
      <div class="w-cohorts">${s.cohorts.map((c,i)=>`<button type="button" data-group="${i}" aria-pressed="${ui.group===c.name}" title="Filter current roster">
        <div class="row w-between" style="width:100%"><strong>${esc(c.name)}</strong>${tag(c.target+' target','w-ready')}</div>
        <span class="muted w-small">${esc(c.reason)}</span></button>`).join('')}</div>
    </section>
    <section class="panel stack">
      <div class="row w-between"><h3>${icon('globe')} Crustdata search</h3>
      ${window.F.state.crust?tag('Configured','w-ready'):actionButton('connect',icon('link',14)+' Connect Crustdata','small')}</div>
      ${discoveryForm(s)}
    </section>
    <section class="panel stack" id="w-roster">
      <div class="row w-between"><div id="w-tabs">${poolTabs(s)}</div>
      <div class="row w-wrap"><div id="w-match">${matchFilter(s)}</div>
      <input type="search" id="w-person-search" class="input" style="max-width:220px" value="${esc(ui.filter)}" placeholder="Search people or companies" aria-label="Search people"></div></div>
      <div id="w-pool-hint"></div>
      ${bulkAssignment(s)}
      <div id="w-people" class="w-people">${drawPool(s)}</div>
      <div id="w-coverage">${rosterSummary(s)}</div>
    </section>
    ${telegramPeople(s)}
  </div>`
}

async function during(button,task,label='Saving…') {
  if(ui.running) return
  ui.running=true
  const old=button?.innerHTML
  if(button){button.disabled=true;button.textContent=label}
  try { await task() }
  catch(error){ if(error instanceof TypeError) console.error(error) }
  finally {
    if(button){button.innerHTML=old;button.disabled=false}
    ui.running=false
  }
}
function ask(title,fields,button,run){
  window.F.modal(`<form id="w-ask" class="stack w-modal"><h2>${esc(title)}</h2>${fields}<div id="w-message" role="alert" hidden class="w-note warn"></div>
    <div class="row w-between">${actionButton('cancel','Cancel')}<button type="submit" class="btn primary">${esc(button)}</button></div></form>`)
  const form=byId('w-ask')
  form.querySelector('[data-w=cancel]').onclick=()=>window.F.close()
  form.onsubmit=ev=>{
    ev.preventDefault()
    const message=byId('w-message')
    message.hidden=true
    during(ev.submitter, async()=>{
      try{await run(new FormData(form))}
      catch(error){ message.textContent=error.message; message.hidden=false; throw error }
    },'Please wait…')
  }
  return form
}
function editTargets(s,key){
  const groups=key==='cohorts'
  const expected=groups?s.target:100
  const unit=groups?' interviews':'%'
  const max=groups?Math.min(20,s.target):30
  const row=(label='',value=groups?1:0,reason='')=>`<fieldset class="w-allocation stack w-tight">
    <legend>${groups?'Cohort':'Segment'}</legend>
    <div class="w-quota-row">
      <label class="w-field">${groups?'Cohort name':'Segment name'}<input class="input" name="label" value="${esc(label)}" maxlength="${groups?120:70}" required></label>
      <label class="w-field">${groups?'Target':'Share (%)'}<input class="input" name="value" type="number" value="${esc(value)}" min="${groups?1:0}" max="${expected}" required></label>
      ${tool('remove',groups?'Remove cohort':'Remove segment','trash')}
    </div>${groups?`<label class="w-field">Screening criterion<textarea class="input" rows="2" name="reason" maxlength="500" placeholder="Who qualifies for this cohort?" required>${esc(reason)}</textarea></label>`:''}
    </fieldset>`
  const rows=groups?s.cohorts.map(c=>row(c.name,c.target,c.reason)):Object.entries(s[key]).map(([label,value])=>row(label,value))
  const form=ask(groups?'Edit cohorts':'Adjust '+targets[key].toLowerCase(),
    `<div class="row w-between w-totals"><strong id="w-total" aria-live="polite"></strong>
      ${actionButton('split','Split evenly','small')}</div>
     <div class="stack" id="w-allocations">${rows.join('')}</div>
     <div>${actionButton('append',icon('plus',14)+(groups?' Add cohort':' Add segment'),'small')}</div>`,
    groups?'Save cohorts':'Save targets',async data=>{
      const labels=data.getAll('label').map(t=>t.trim())
      const values=data.getAll('value').map(Number)
      const reasons=data.getAll('reason').map(t=>t.trim())
      if(!labels.length||labels.some(t=>!t)||new Set(labels.map(t=>t.toLowerCase())).size!==labels.length) throw new Error('Give each '+(groups?'cohort':'segment')+' a unique name.')
      if(groups&&reasons.some(t=>!t))throw new Error('Add a screening criterion for each cohort.')
      if(values.reduce((n,x)=>n+x,0)!==expected) throw new Error('Total must equal '+expected+unit+'.')
      const next=groups?labels.map((name,i)=>({name,reason:reasons[i],target:values[i]})):Object.fromEntries(labels.map((name,i)=>[name,values[i]]))
      await window.F.act('save',s.id,{patch:{[key]:next}})
      ui.group=''
      window.F.close();window.F.render()
    })
  const total=()=>{
    const cards=all('.w-allocation',form)
    cards.forEach((card,i)=>{
      card.querySelector('legend').textContent=(groups?'Cohort ':'Segment ')+(i+1)
      card.querySelector('[data-w=remove]').disabled=cards.length===1
    })
    form.querySelector('[data-w=append]').disabled=cards.length>=max
    const n=all('[name=value]',form).reduce((value,n)=>value+Number(n.value),0)
    byId('w-total').textContent=n+' / '+expected+unit+(n===expected?' allocated':n<expected?' · '+(expected-n)+' left':' · '+(n-expected)+' over')
    byId('w-total').style.color=n===expected?'var(--accent)':'var(--amber)'
  }
  total()
  form.oninput=total
  form.onclick=event=>{
    const b=event.target.closest('button')
    if(b?.dataset.w==='append'){
      byId('w-allocations').insertAdjacentHTML('beforeend',row())
      byId('w-allocations').lastElementChild.querySelector('input').focus()
    }else if(b?.dataset.w==='remove')b.closest('.w-allocation').remove()
    else if(b?.dataset.w==='split'){
      const inputs=all('[name=value]',form)
      inputs.forEach((input,i)=>{input.value=Math.floor(expected/inputs.length)+(i<expected%inputs.length?1:0)})
    }else return
    byId('w-message').hidden=true
    total()
  }
}
function launchDialog(s){
  const modes=[['live','Volunteer interview','Invite a consenting participant to use this device.'],
    ['sim','Simulation','Run the study using only fictional participants.'],
    ['both','Simulation + volunteer','Run fictional interviews alongside a separate volunteer interview. Results stay separate.']]
  const choice=s.demo?'both':'live'
  const form=ask('Launch research',`<p class="muted">Choose how to collect answers. No messages will be sent.</p>
    ${modes.map(([value,title,text])=>`<label class="w-choice"><input type="radio" name="mode" value="${value}" ${choice===value?'checked':''}>
    <span><b>${title}</b><small>${text}</small></span></label>`).join('')}`,'Start research',async data=>{
      const mode=data.get('mode')
      await window.F.act('launch',s.id,{mode})
      window.F.mode=mode==='live'?'live':'sim'
      window.F.close();window.F.go('live/'+s.id)
    })
  const relabel=()=>form.querySelector('[type=submit]').textContent=form.elements.mode.value==='live'?'Start volunteer study':'Start simulation'
  form.onchange=relabel
  relabel()
}
function updatePool(s){
  if(ui.group&&!s.cohorts.some(c=>ui.group===c.name))ui.group=''
  byId('w-tabs').innerHTML=poolTabs(s)
  byId('w-match').innerHTML=matchFilter(s)
  const source=ui.tab==='people'?tag('Fictional profiles only','w-amber'):
    `<span class="muted w-small">${window.F.state.enrichment?'Cumulative roster · Deduplicated by ID':'Crustdata profiles'} · Unscreened · Age, income and behaviour unverified</span>`
  byId('w-pool-hint').innerHTML=`<div class="row w-between">${source}${ui.group!==''?actionButton('clearGroup',esc(ui.group??'Unassigned')+' '+icon('x',12),'small'):''}</div>`
  all('[data-group]').forEach(b=>b.setAttribute('aria-pressed',s.cohorts[b.dataset.group].name===ui.group))
  drawRoster(s)
  byId('w-coverage').innerHTML=rosterSummary(s)
}
function drawRoster(s){
  // Replace the selection with each filtered roster. Hidden people must never be assigned.
  byId('w-people').innerHTML=drawPool(s)
  const form=byId('w-bulk')
  form.hidden=true
  const toggle=byId('w-all-profiles')
  if(!toggle)return
  const boxes=all('#w-people [data-pick]')
  const chosen=()=>boxes.filter(box=>box.checked)
  const select=form.elements.cohort
  select.selectedIndex=0
  const submit=form.querySelector('[type=submit]')
  submit.disabled=true
  select.onchange=()=>{submit.disabled=select.selectedIndex===0}
  const refresh=()=>{
    const n=chosen().length
    toggle.checked=n===boxes.length
    toggle.indeterminate=n>0&&!toggle.checked
    form.hidden=!n
    byId('w-selected').textContent=n+' of '+boxes.length+' visible selected'
  }
  toggle.onchange=()=>{boxes.forEach(box=>{box.checked=toggle.checked});refresh()}
  boxes.forEach(box=>{box.onchange=refresh})
  form.onsubmit=ev=>{
    ev.preventDefault()
    const F=window.F
    const pids=chosen().map(box=>box.dataset.pick)
    if(!pids.length||select.selectedIndex<1)return
    const cohort=select.value
    during(ev.submitter,async()=>{
      const roster=byId('w-roster')
      roster.inert=true
      try{
        await F.act('assign_many',s.id,{pids,cohort})
        if(F.id!==s.id||F.page!=='audience')return
        F.render()
        F.toast(`${profileCount(pids.length)} · ${cohort?'Proposed for '+cohort:'Cohort cleared'}`)
      }finally{roster.inert=false}
    })
  }
}
function profileDetail(p){
  const data=p.enrichment
  if(!data)return ''
  const fetched=data.fetchedAt?esc(shortTime(data.fetchedAt))+' IST':'Stored result'
  if(!enriched(p))return `<div class="w-note warn">No matching profile · ${fetched}</div>`
  const missing='<span class="muted">Unavailable</span>'
  const items=(values,format)=>(values||[]).filter(nonempty).map(item=>`<div class="w-profile-item">${format(item)}</div>`).join('')||missing
  return `<section class="stack w-details">
    <div class="row w-between">${tag('Enriched','w-ready')}<small class="muted">${fetched}</small></div>
    <div><h4>Headline</h4>${esc(data.headline)||missing}</div>
    <div><h4>Summary</h4>${esc(data.summary)||missing}</div>
    <div><h4>Work history</h4>${items(data.jobs,j=>{
      const dates=[j.start,j.current?'Present':j.end].filter(Boolean).join(' – ')
      return `<strong>${esc(j.title||'Title unavailable')}</strong> · ${esc(j.company||'Employer unavailable')}<br>
        <small class="muted">${esc(j.industry||'Industry unavailable')} · ${esc(dates||'Dates unavailable')}</small>`
    })}</div>
    <div><h4>Education</h4>${items(data.schools,x=>`<strong>${esc(x.school||'School unavailable')}</strong> · ${esc([x.degree,x.field].filter(Boolean).join(', ')||'Course unavailable')}`)}</div>
    <div><h4>Skills</h4><div class="row w-wrap w-tight">${(data.skills||[]).filter(known).map(t=>tag(t)).join('')||missing}</div></div>
  </section>`
}
function showPerson(s,p,sim){
  const F=window.F
  const info=sim?[[p.age,'Age'],[p.income,'Annual income'],[p.cohort,'Cohort']]:[['Unverified','Age & income'],['Unknown','Product use'],['Pending','Consent']]
  const group=proposedGroup(s,p)
  const lookup=!p.profileUrl
  const assign=`<form class="row w-assignment" id="w-assign">
    <label class="w-field w-grow">Proposed cohort<select class="input" name="cohort"><option value="">Unassigned</option>
      ${s.cohorts.map(c=>`<option value="${esc(c.name)}" ${c.name===group?'selected':''}>${esc(c.name)}</option>`).join('')}
    </select></label><button class="btn" type="submit" disabled>Save cohort</button></form>`
  const confirmation=`<div id="w-enrich">
    <button class="btn primary" type="button" data-start ${F.state.crust?'':'disabled'}>${icon('briefcase',15)} Enrich profile</button>
    ${!F.state.crust?'<div class="muted w-small">Connect Crustdata to enrich this profile.</div>':''}
    <div class="w-note warn stack" data-confirm hidden>
      <strong>Use Crustdata credits for ${esc(p.name||'this profile')}?</strong>
      <p>${lookup?'This older record needs an extra search by ID to find the profile URL before enrichment. Both requests may consume credits.':'One profile enrichment request may consume credits.'} No outreach will be sent.</p>
      <div class="row w-wrap"><button type="button" class="btn primary" data-confirm-enrich>Confirm enrichment</button>
      <button type="button" class="btn" data-cancel>Cancel</button></div>
    </div>
  </div>`
  F.modal(`<div class="stack w-modal w-overflow" id="w-person"><h2>${esc(p.name||'Profile')}</h2><div>${tag(sim?'Simulation':'Crustdata · Unscreened',sim?'w-amber':'w-ready')}</div>
    <p>${esc([p.role,p.company,p.city].filter(Boolean).join(' · '))}</p>
    <div class="row w-wrap">${info.map(([v,k])=>`<div class="w-stat"><small>${k}</small><b>${esc(v||'Unknown')}</b></div>`).join('')}</div>
    <p class="w-note">${esc(p.reason||'Screen for eligibility before recruitment.')}</p>
    ${sim?'':searchHistory(p.matches,true)+(F.state.enrichment?assign:'')+profileDetail(p)}
    ${!sim&&F.state.enrichment&&!p.enrichment?confirmation:''}
    <div class="w-note warn" role="alert" id="w-person-error" hidden></div></div>`)
  if(sim||!F.state.enrichment)return
  const form=byId('w-assign'),enrich=byId('w-enrich')
  const message=byId('w-person-error')
  const select=form.elements.cohort
  const saveButton=form.querySelector('button')
  select.onchange=()=>{
    saveButton.disabled=select.value===(group||'')
    if(enrich)enrich.hidden=!saveButton.disabled
  }
  const submit=(btn,action,args)=>during(btn,async()=>{
    message.hidden=true
    const panel=byId('w-person')
    panel.inert=true
    try{
      await F.act(action,s.id,{pid:p.id,...args})
      if(F.id!==s.id||F.page!=='audience')return
      const next=F.state.studies.find(study=>study.id===s.id)
      const updated=next?.profiles.find(person=>person.id===p.id)
      if(!updated)throw Error('Profile missing. Reopen the audience.')
      const current=panel===byId('w-person')
      // Refresh the roster without discarding an unsent search query.
      s.profiles=next.profiles
      if(action==='assign'&&ui.group!=='')ui.group=proposedGroup(s,updated)
      updatePool(s)
      if(current)showPerson(s,updated,false)
      F.toast(action==='assign'?'Proposed cohort saved':enriched(updated)?'Profile enriched':'No matching profile')
    }catch(error){
      message.textContent=error.message;message.hidden=false
    }finally{panel.inert=false}
  },action==='assign'?'Saving…':'Enriching…')
  form.onsubmit=ev=>{ev.preventDefault();submit(saveButton,'assign',{cohort:select.value})}
  if(enrich){
    const prompt=enrich.querySelector('[data-confirm]'),start=enrich.querySelector('[data-start]')
    start.onclick=()=>{prompt.hidden=false;start.hidden=true;prompt.scrollIntoView({block:'nearest'})}
    enrich.querySelector('[data-cancel]').onclick=()=>{prompt.hidden=true;start.hidden=false;start.focus()}
    enrich.querySelector('[data-confirm-enrich]').onclick=ev=>submit(ev.currentTarget,'enrich',{confirmed:true,lookup})
  }
}

function bindDiscovery(s,form){
  const F=window.F
  const draft=discoveryDraft(s)
  const limit=form.elements.limit
  const boxes=all('[data-path]',form)
  const submit=form.querySelector('[type=submit]')
  const sync=()=>{
    const {counts,error,total,selected}=splitSearch(s,draft)
    const summary=byId('w-split')
    summary.textContent=error||`Up to ${profileCount(total)} across ${selected.length} ${selected.length===1?'strategy':'strategies'}`
    summary.style.color=error?'var(--amber)':'var(--deep)'
    limit.min=String(Math.max(1,selected.length))
    submit.disabled=!!error||!F.state.crust
    boxes.forEach(input=>{
      const card=input.closest('article')
      card.querySelector('[data-share]').textContent=input.checked?profileCount(counts.get(input.dataset.path)||0):'Off'
      card.querySelector('textarea').disabled=!input.checked
    })
  }
  limit.oninput=()=>{draft.limit=limit.value;sync()}
  boxes.forEach((box,i)=>{
    const path=s.strategies[i]
    const card=box.closest('article')
    const query=card.querySelector('textarea')
    const reset=card.querySelector('[data-restore]')
    box.onchange=()=>{
      if(box.checked)draft.selected.add(path.id)
      else draft.selected.delete(path.id)
      sync()
    }
    query.oninput=()=>{
      reset.hidden=query.value===path.query
      if(reset.hidden)draft.queries.delete(path.id)
      else draft.queries.set(path.id,query.value)
    }
    reset.onclick=()=>{query.value=path.query;query.oninput();query.focus()}
  })
  sync()
  form.onsubmit=ev=>{
    ev.preventDefault()
    const {selected,total,error}=splitSearch(s,draft)
    if(error||!F.state.crust)return
    const searches=selected.map(p=>({strategy:p.id,query:(draft.queries.get(p.id)??p.query).trim()}))
    if(searches.some(p=>p.query.length<2)){F.toast('Each query needs at least two characters.');return}
    during(submit,async()=>{
      form.inert=true
      try{
        const {result}=await F.act('discover_many',s.id,{searches,limit:total})
        draft.errors=result.errors||[]
        F.toast(`${profileCount(result.count)} returned · ${result.added} new${draft.errors.length?' · Some searches failed':''}`)
        if(F.page!=='audience'||F.id!==s.id)return
        Object.assign(ui,{tab:'profiles',filter:'',group:'',match:''})
        F.render()
        if(!draft.errors.length)byId('w-roster')?.scrollIntoView({block:'start'})
      }finally{form.inert=false}
    },'Searching…')
  }
}

export function bindWorkspace(state,s){
  const F=window.F
  const root=byId('w-nav')?.parentElement
  F.beforeRoute=null
  if(!root) return
  const discovery=byId('w-discover')
  const save=async()=>!F.beforeRoute||await F.beforeRoute()!==false
  const create=async prompt=>{
    const data=await F.act('create','',{prompt:prompt.trim(),staged:true})
    ui.prompt='';ui.search='';ui.status='all'
    F.close();F.go('setup/'+data.id)
  }
  if(byId('w-create')){
    const form=byId('w-create')
    form.elements.prompt.oninput=ev=>{ui.prompt=ev.target.value}
    form.elements.prompt.onkeydown=ev=>{
      if(ev.key==='Enter'&&!ev.shiftKey&&!ev.isComposing){ev.preventDefault();form.requestSubmit(form.querySelector('button'))}
    }
    form.onsubmit=ev=>{ev.preventDefault();during(ev.submitter,()=>create(form.elements.prompt.value),'Designing…')}
  }
  if(byId('w-status')) byId('w-status').onchange=event=>{ui.status=event.target.value;byId('w-cards').innerHTML=cards(state)}
  if(byId('w-filter')) byId('w-filter').oninput=event=>{ui.search=event.target.value;byId('w-cards').innerHTML=cards(state)}
  if(discovery){
    bindDiscovery(s,discovery)
    updatePool(s)
    // Background polling must not discard a selection during a running study.
    F.beforeRoute=()=>true
    F.beforeRoute.dirty=()=>!byId('w-bulk')?.hidden
    byId('w-person-search').oninput=ev=>{ui.filter=ev.target.value;drawRoster(s)}
    byId('w-match').onchange=ev=>{ui.match=ev.target.value;drawRoster(s)}
  }
  root.onclick=ev=>{
    const b=ev.target.closest('button')
    if(!b||!root.contains(b))return
    const {w,starter,group,person,pool,gap}=b.dataset
    if(w==='menu'){
      const open=byId('w-nav').classList.toggle('open')
      root.querySelector('.w-backdrop').classList.toggle('open',open)
      root.querySelector('.w-mobile').setAttribute('aria-expanded',open)
    }
    if(starter!==undefined){
      const el=byId('w-create').elements.prompt
      el.value=ui.prompt=starters[starter][2]
      el.focus()
    }
    if(w==='new') ask('New experiment','<textarea class="input" rows="4" name="prompt" required minlength="3" maxlength="2000" aria-label="Research question" placeholder="What do you want to understand?"></textarea>','Design study',async data=>{
      if(await save()) await create(data.get('prompt'))
    })
    if(w==='codex') F.modal(`<div class="stack w-modal"><h2>Codex CLI</h2><div>${tag(state.codex?'Available':'Local rules')}</div><p>Drafts use Codex when available. Local rules keep the study editable if the CLI is offline. Use non-sensitive information only.</p></div>`)
    if(w==='connect') ask('Connect Crustdata',`<p class="muted">Each search is requested separately.</p>
      <label class="w-field">API key<input class="input" type="password" required name="key" autocomplete="off"></label>
      ${state.canSaveKey?`<label class="row"><input type="checkbox" name="remember"> Save on this Mac</label>
      <small class="muted">Saves the key as plain text in this project's Git-ignored .env file for the main app and tutorial. Leave unchecked to use this key for this session only.</small>`:'<small class="muted">This key lasts for this session only.</small>'}`,'Connect',async data=>{
        if(!await save())return
        const response=await F.act('connect','',{key:data.get('key').trim(),remember:data.has('remember')})
        F.close();F.render()
        F.toast(response.result.saved?'Crustdata key saved on this Mac':'Crustdata configured for this session')
      })
    if(!discovery) return
    if(w==='contact')addContact(s)
    if(w==='contacts')byId('w-telegram').scrollIntoView({block:'start'})
    if(person!==undefined){
      const match=s[ui.tab].find(p=>String(p.id)===person)
      if(match) showPerson(s,match,ui.tab==='people')
      else F.toast('Profile unavailable')
    }
    if(pool||group!==undefined||gap!==undefined||w==='clearGroup'){
      if(pool){ui.tab=pool;ui.match=''}
      const index=group??gap
      const candidate=index!==undefined?s.cohorts[index]?.name??null:''
      ui.group=candidate===ui.group?'':candidate
      ui.filter='';byId('w-person-search').value=''
      updatePool(s)
      if(index!==undefined) byId('w-roster').scrollIntoView({block:'start'})
    }
    if(['geo','income','age','cohorts','refine','launch'].includes(w))during(null,async()=>{
      if(!await save()) return
      if(w==='launch') launchDialog(s)
      else if(w==='refine') ask('Refine audience','<textarea class="input" rows="3" required name="text" aria-label="Audience changes" placeholder="Include Hyderabad and compare with Bengaluru…"></textarea><small class="muted">Codex may update the draft, guide and allocations. If unavailable, local rules handle city and target changes.</small>','Update audience',async data=>{
        await F.act('assist',s.id,{task:'audience',text:data.get('text')})
        ui.group='';F.close();F.render()
      })
      else editTargets(s,w)
    })
  }
  if(F.page==='setup'&&s)bindDesign(state,s)
}
