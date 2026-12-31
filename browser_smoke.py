from playwright.sync_api import sync_playwright
import os, sys, socket, subprocess, tempfile, time
with tempfile.TemporaryDirectory() as d:
 p=subprocess.Popen([sys.executable,'mirror.py','dashboard'],env=dict(os.environ,MIRROR_HOME=d))
 try:
  # The dashboard needs a moment to start. Give up after 15 seconds, or when it has ended.
  deadline=time.monotonic()+15
  while True:
   try:
    socket.create_connection(('127.0.0.1',8787),1).close()
    break
   except OSError:
    if p.poll() is not None or time.monotonic()>deadline: raise
    time.sleep(.1)
  with sync_playwright() as w:
   b=w.chromium.launch()
   t=b.new_page()
   t.set_default_timeout(4000)
   t.on('pageerror',lambda e:print(e))
   t.add_init_script('''window.alertLog = []
   window.Notification = class {
     static async requestPermission() { return 'granted' }
     constructor(title) { window.alertLog.push(title) }
   }''')
   t.goto('http://127.0.0.1:8787')
   t.get_by_text('Scan fleet',exact=True).wait_for()
   t.locator('#alerts').click()
   t.locator('#layout').click()
   t.locator('#angle').press('ArrowRight')
   t.get_by_role('button',name='Inspect checkout').click()
   assert t.locator('#alias').inner_text() == 'checkout'
   t.get_by_text('Scan fleet',exact=True).click()
   t.get_by_text('Request checkout restart',exact=True).wait_for()
   t.locator('#graph [data-node=edge]').click()
   assert 'dependencies · checkout' in t.locator('#trace').inner_text(), t.locator('#trace').inner_text()
   t.locator('#graph [data-node=checkout]').click()
   assert 'fails · edge' in t.locator('#trace').inner_text()
   for label in ['Request checkout restart','Deny','Request checkout restart','Approve']:
    t.get_by_text(label,exact=True).click()
   t.get_by_text('verified',exact=True).first.wait_for()
   assert t.evaluate('window.alertLog') == ['Demo · Incident opened', 'Demo · Incident resolved']
   assert 'mismatch' in t.locator('#metrics').inner_text()
   t.locator('#layout').click()
   assert 'Resolved' in t.locator('#issues').inner_text()
   assert 'Docker image · mismatch' in t.locator('#fleet').inner_text()
   assert t.locator('article b').all_text_contents()==['active']*3
   t.locator('#replay').press('Home')
   assert t.locator('#incidentPanel').is_hidden()
   assert 'unobserved' in t.locator('#graph').inner_text()
   assert t.locator('li').count()==0
   t.locator('#replay').press('End')
   t.set_viewport_size({'width':360,'height':760})
   assert t.evaluate('document.body.scrollWidth<=innerWidth')
   t.route('**/state', lambda route: route.fulfill(status=403,body='Denied'))
   t.get_by_text('Session unavailable.',exact=False).wait_for(timeout=6500)
   assert t.locator('#fleet').count()==0
   print('UI passed')
 finally:
  p.terminate();p.wait()

from pathlib import Path
with sync_playwright() as w:
    browser = w.chromium.launch()
    page = browser.new_page(offline=True, viewport={"width": 360, "height": 760})
    page.set_default_timeout(4000)
    requests = []
    page.on("request", lambda request: requests.append(request.url))
    page.goto(Path("docs/index.html").resolve().as_uri())
    for action in ["Scan fleet", "Request checkout restart", "Deny",
                   "Request checkout restart", "Approve"]:
        page.get_by_text(action, exact=True).click()
    assert "Resolved" in page.locator("#issues").inner_text()
    assert page.locator("article b").all_text_contents() == ["active"] * 3
    assert all(url.startswith("file:") for url in requests)
    browser.close()
