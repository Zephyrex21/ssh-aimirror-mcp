// In-memory simulation. No credentials, storage or network access.
const offline = (() => {
  const hosts = {
    edge: {service:'edge.service', depends_on:['checkout']},
    checkout: {service:'shop.service', depends_on:['ledger']},
    ledger: {service:'ledger.service'}
  }
  const latest = {edge:{},checkout:{},ledger:{}}
  const events = [], incidents = []
  let serial = 0, pending, recovered = false
  const now = () => Math.floor(Date.now()/1000)
  function record(host,task,result,ticket=null) {
    const event = {id:++serial, at:now(), host,task,result,ticket}
    events.unshift(event)
    if (events.length>200) events.pop()
    if (!ticket) latest[host][task] = event
    return event
  }
  function scan() {
    for (const [host,disk] of Object.entries({edge:'34%',checkout:'72%',ledger:'49%'})) {
      record(host,'disk',disk)
      record(host,'load','0.42')
      record(host,'containers','3')
      record(host,'deployment',host==='checkout'?'mismatch':'match')
      record(host,'service',host==='checkout'&&!recovered?'failed':'active')
    }
    if (!recovered) {
      if (!incidents.length) incidents.push({id:1,host:'checkout',metric:'service',initial:'failed',
        latest:'failed',opened:now(),updated:now(),closed:null,samples:0})
      incidents[0].samples++
      incidents[0].updated=now()
    }
  }
  function act(path) {
    if (path==='scan') scan()
    else if (path==='request' && !recovered && incidents.length) {
      pending = record('checkout','requested','shop.service','demo-'+serial)
    } else if (pending && now()-pending.at<300 &&
      [ 'approve/'+pending.ticket,'deny/'+pending.ticket ].includes(path)) {
      recovered = path.startsWith('approve/')
      record('checkout',recovered?'approved':'denied','shop.service',pending.ticket)
      if (recovered) {
        record('checkout','verified','active',pending.ticket)
        record('checkout','service','active')
        const incident = incidents[0]
        incident.latest='active'
        incident.closed=incident.updated=now()
        incident.samples++
      }
      pending=null
    } else return {ok:false}
    return {ok:true}
  }
  return {act, read:()=>structuredClone({demo:true, hosts, latest, events, incidents})}
})()
