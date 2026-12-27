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
  const recent = rows.find(e=>['service','disk','load','containers','deployment'].includes(e.task))
  el('route').textContent = recent ? recent.host+' / '+recent.task+' · '+recent.result : 'Waiting for a scan'
  el('incidentPanel').hidden = !!frozen
  const issues = el('issues')
  issues.replaceChildren()
  if (!frozen) {
    if (!data.incidents.length) issues.textContent = 'No recorded incidents'
    for (const item of data.incidents) {
      const box = document.createElement('div')
      box.className = 'issue' + (item.closed ? ' resolved' : '')
      box.textContent = (item.closed ? 'Resolved' : 'Open')+' · '+item.host+' / '+item.metric+' · '+item.initial+' → '+item.latest
      const details = document.createElement('small')
      details.textContent = 'Opened '+new Date(item.opened*1000).toLocaleString()+' · '+item.samples+' observations · '+(item.closed ? 'Closed ' : 'Updated ')+new Date(item.updated*1000).toLocaleString()
      box.append(details)
      issues.append(box)
    }
  }
  el('fleet').replaceChildren()
  for (const host of Object.keys(hosts)) {
    const observation = key => frozen ? rows.find(e=>e.host===host && e.task===key) : data.latest[host][key]
    const value = key => observation(key)?.result || '—'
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
    if (recent?.host===host) card.className = 'focus'
    const stamp = document.createElement('time')
    const at = observation('service')?.at
    stamp.textContent = at ? 'Service · '+new Date(at*1000).toLocaleString() : 'Service not checked'
    card.append(stamp)
    if (observation('deployment')) {
      const badge = document.createElement('time')
      badge.textContent = 'Docker image · '+value('deployment')
      badge.style.color = value('deployment')==='match' ? '#62e5cb' : '#ffac73'
      card.append(badge)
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
    } else if (data.latest.checkout.service?.result==='failed') {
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
