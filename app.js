const el = id => document.getElementById(id)
let data, frozen, last
function button(title, path) {
  const b = document.createElement('button')
  b.textContent = title
  b.onclick = async () => {
    b.disabled = true
    try {
      const r = await fetch('/' + path, {method:'POST',headers:{'X-Demo':'1'}})
      if (!r.ok) alert('Action unavailable. Refresh the current state.')
      await refresh()
    } finally { b.disabled = false }
  }
  el('actions').append(b)
}
function draw() {
  const {hosts, demo, events} = frozen || data
  const scrub = el('replay')
  scrub.max = events.length
  if (!frozen) scrub.value = events.length
  const rows = events.slice(events.length - Number(scrub.value))
  el('status').textContent = frozen ? 'Replay · slide right for live' : 'Live'
  el('mode').textContent = demo ? '●  Simulation' : '●  SSH · observation only'
  el('intro').textContent = demo ? 'Scan three simulated hosts. Review the checkout failure, then approve or deny a recovery.' :
    'Latest observations from MCP calls. Run investigate to refresh a host.'
  el('fleet').replaceChildren()
  for (const host of Object.keys(hosts)) {
    const value = key => rows.find(e => e.host === host && e.task === key)?.result || '—'
    const state = value('service')
    const card = document.createElement('article')
    card.style.setProperty('--tone', state === 'active' ? '#62e5cb' : state === '—' ? '#91adce' : '#ffac73')
    card.innerHTML = '<b></b><strong></strong><div class="rack"><div class="tower"><i></i><i></i><i></i></div></div><footer></footer>'
    card.querySelector('strong').textContent = host
    card.querySelector('b').textContent = state
    for (const [key,label] of [['disk','Root disk'],['load','1m load'],['containers','Containers']]) {
      const metric = document.createElement('div')
      metric.innerHTML = '<small>'+label+'</small>'
      metric.append(value(key))
      card.querySelector('footer').append(metric)
    }
    el('fleet').append(card)
  }
  el('actions').replaceChildren()
  if (demo && !frozen) {
    button('Scan fleet','scan')
    const pending = rows.find(e => e.task==='requested' && e.host==='checkout' &&
      Date.now()/1000-e.at<300 && !rows.some(r=>r.ticket===e.ticket && ['approved','denied'].includes(r.task)))
    if (pending) {
      el('actions').append('Restart checkout · shop.service?')
      button('Approve','approve/'+pending.ticket)
      button('Deny','deny/'+pending.ticket)
    } else if (rows.find(e=>e.host==='checkout' && e.task==='service')?.result==='failed') {
      button('Request checkout restart','request')
    }
  }
  el('events').replaceChildren()
  for (const e of rows) {
    const li = document.createElement('li')
    for (const v of [new Date(e.at*1000).toLocaleTimeString(),e.host,e.task,e.result+(e.ticket?' · '+e.ticket:'')]) {
      const cell = document.createElement('span')
      cell.textContent = v
      li.append(cell)
    }
    el('events').append(li)
  }
}
el('replay').oninput = e => {
  frozen = e.target.value===e.target.max ? null : frozen || data
  draw()
}
async function refresh() {
  try {
    data = await (await fetch('/state')).json()
    const key = data.events[0]?.id + ':' + Math.floor(Date.now()/5000)
    if (!frozen && key!==last) { draw(); last=key }
  } catch { el('mode').textContent = 'Disconnected'; last=null }
}
refresh()
setInterval(refresh,1500)
