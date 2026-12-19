const el = id => document.getElementById(id)
const statusLine = text => { el('status').textContent = text }
const invite = location.hash.slice(1)
const turns = []
let config, session, cid, finished = false

async function post(path, payload) {
  const res = await fetch('/api/voice' + path, {
    method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)
  })
  const data = await res.json()
  if (!res.ok) throw Error(data.error || 'Cannot reach the research server.')
  return data
}

function loadSDK() {
  if (window.ElevenLabsClient) return Promise.resolve()
  return new Promise((resolve,reject)=>{
    const script = document.createElement('script')
    script.src = 'https://cdn.jsdelivr.net/npm/@elevenlabs/client@1.44.0/dist/lib.iife.js'
    script.integrity = 'sha384-1G8+7HS0PsD+8AUXineV7cwYhO1DetRfX5qYpakhodjTviDXBTeePs99hp42k3Mf'
    script.crossOrigin = 'anonymous'
    script.onload = resolve
    script.onerror = () => reject(Error('Could not load the voice client. Check the connection.'))
    document.head.append(script)
  })
}

function onMessage({role, message}) {
  if (finished || !message?.trim() || !['user','agent'].includes(role)) return
  turns.push({role,message})
  const row = document.createElement('p')
  row.className = role
  row.textContent = (role==='user'?'You · ':'Interviewer · ') + message
  el('log').append(row)
  el('log').scrollTop = el('log').scrollHeight
  if (role==='user') el('save').disabled = false
}

post('/config',{invite}).then(data=>{
  config = data
  el('title').textContent = data.variables.study_title
  statusLine('Allow microphone access when prompted.')
  el('start').disabled = false
}).catch(err=>statusLine(err.message))

el('start').onclick = async ()=>{
  el('start').disabled = true
  statusLine('Connecting to the interviewer…')
  try {
    await loadSDK()
    session = await window.ElevenLabsClient.Conversation.startSession({
      agentId:config.agent, connectionType:'websocket',
      dynamicVariables:{...config.variables,volkano_invite:'local_'+invite,volkano_local:'yes'},
      onMessage,
      onDisconnect:()=>{if(!finished) statusLine('Call ended. Submit your transcript or withdraw.')},
      onError:()=>statusLine('Voice connection interrupted. Check your microphone and network.')
    })
    cid = session.getId()
    el('intro').hidden = el('start').hidden = true
    el('save').hidden = el('discard').hidden = false
    el('save').disabled = !turns.some(t=>t.role==='user')
    statusLine('Connected · Reply aloud. Submit when the conversation ends.')
  } catch(err) {
    statusLine('Unable to connect. Check your microphone, internet, agent permissions and voice credits.')
    el('start').disabled = false
  }
}

async function end(submit) {
  el('save').disabled = el('discard').disabled = true
  try {
    if (session) await session.endSession()
    session = null
    if (submit) {
      await post('',{id:invite.split('_')[0],invite,cid,turns,consent:true})
      statusLine('Thank you. Your transcript was saved for research review.')
    } else statusLine('You withdrew. No transcript was submitted to Volkano-AI.')
    finished = true
    el('log').replaceChildren()
    turns.length = 0
    el('save').hidden = el('discard').hidden = true
  } catch(err) {
    statusLine('Not confirmed. Keep this page open and retry. ' + err.message)
    el('save').disabled = el('discard').disabled = false
  }
}
el('save').onclick = ()=>end(true)
el('discard').onclick = ()=>end(false)
window.addEventListener('beforeunload',event=>{
  if(!finished && turns.length){event.preventDefault(); event.returnValue = true}
})
