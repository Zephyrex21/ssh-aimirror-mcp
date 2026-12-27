const el = id => document.getElementById(id)
let data, frozen, last, selected, previous
let alertsOn = false
el('layout').onclick = () => {
  const on = el('fleet').classList.toggle('spatial')
  el('layout').setAttribute('aria-pressed', String(on))
  el('rotate').hidden = !on
}
el('angle').oninput = e => el('fleet').style.setProperty('--angle', e.target.value+'deg')
el('alerts').onclick = async () => {
  if (!alertsOn && (!('Notification' in window) || await Notification.requestPermission() !== 'granted')) {
    el('message').textContent = 'Notifications unavailable. Check browser permissions.'
    return
  }
  alertsOn = !alertsOn
  previous = null
  el('alerts').textContent = alertsOn ? 'Disable alerts' : 'Enable alerts'
  el('alerts').setAttribute('aria-pressed', String(alertsOn))
  el('message').textContent = alertsOn ? 'New incident changes only · keep this tab open' : 'Alerts off'
  if (alertsOn && data) notifyChanges(data)
}
function notifyChanges(snapshot) {
  if (!alertsOn) return
  const next = new Map(snapshot.incidents.map(item=>[item.id, Boolean(item.closed)]))
  if (previous) {
    for (const item of snapshot.incidents) {
      if (previous.get(item.id) === Boolean(item.closed)) continue
      if (item.closed && !previous.has(item.id)) continue
      try {
        new Notification((snapshot.demo ? 'Demo · ' : '') + (item.closed ? 'Incident resolved' : 'Incident opened'),
          {body: item.host+' · '+item.metric+' · '+item.latest, tag:'mirror-'+item.id})
      } catch {
        el('message').textContent = 'This browser cannot display notifications'
      }
    }
  }
  previous = next
}
el('close').onclick = () => { selected = null; draw() }
function details(host, spec, observation) {
  el('alias').textContent = host
  el('unit').textContent = spec.service + (spec.container ? ' · Docker / '+spec.container : '') +
    (spec.kubernetes ? ' · '+Object.values(spec.kubernetes).join(' / ') : '')
  el('metrics').replaceChildren()
  for (const key of ['service','disk','load','containers','deployment','rollout']) {
    const row = observation(key)
    if (!row) continue
    const tile = document.createElement('div')
    const title = document.createElement('small')
    title.textContent = key
    const stamp = document.createElement('small')
    stamp.textContent = new Date(row.at*1000).toLocaleString()
    tile.append(title,row.result,stamp)
    el('metrics').append(tile)
  }
  el('note').textContent = frozen ? 'Replay · recent events only' : 'Latest observations · check each timestamp before acting'
}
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
  const focusHost = document.activeElement?.dataset?.host
  el('detail').hidden = !selected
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
    card.tabIndex = 0
    card.dataset.host = host
    card.setAttribute('role','button')
    card.setAttribute('aria-label','Inspect '+host)
    card.setAttribute('aria-pressed',String(selected===host))
    if (selected===host) {
      card.classList.add('selected')
      details(host, hosts[host], observation)
    }
    card.onclick = () => { selected = host; draw() }
    card.onkeydown = e => {
      if (e.key==='Enter' || e.key===' ') { e.preventDefault(); card.click() }
    }
    el('fleet').append(card)
    if (focusHost === host) card.focus({preventScroll:true})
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
    notifyChanges(data)
    const key = data.events[0]?.id + ':' + Math.floor(Date.now()/5000)
    if (!frozen && key!==last) { draw(); last=key }
  } catch { el('mode').textContent = 'Disconnected'; last=null }
}
refresh()
setInterval(refresh,1500)
