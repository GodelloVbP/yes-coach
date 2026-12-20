"""Writes to one document that overlap: the answer to an older write, or a resync read before a write landed, does not undo a later write on screen.
(Start training once came back to the setup for a moment, because an older answer without intro_seen replaced the root just before the wizard closed.)"""
from harness import *

class Held:
    """A request to the fake backend whose answer waits. landed=True: the backend takes the write now and only the answer is late;
    landed=False: the write itself reaches the backend only on release."""
    def __init__(self, be, route, landed):
        self.be, self.route, self.kw = be, route, None
        self.request = route.request
        if landed: be.handle(self)
    def fulfill(self, **kw): self.kw = kw
    def release(self):
        if self.kw is None: self.be.handle(self.route)
        else: self.route.fulfill(**self.kw)

HOLD = {}     # probe key -> landed; a yc_update that writes that key is held
HELD = {}     # probe key -> Held

def hold_route(be):
    def on(route):
        body = json.loads(route.request.post_data or '{}')
        key = next((k for k in (body.get('p_patch') or {}) if k in HOLD), None)
        if key is None: return be.handle(route)
        HELD[key] = Held(be, route, HOLD.pop(key))
    return on

WATCH = """(uid) => window.claude.use('db').then((db) => {
  window.__r = db.doc('data/users/' + uid + '/yc');
  window.__snaps = [];
  window.__r.onSnapshot((s) => window.__snaps.push(s.data() || {}));
})"""
def since_mark(page, key):
    """Whether every snapshot after the mark shows key."""
    return page.evaluate("(k) => window.__snaps.slice(window.__mark).every((d) => d[k] === 1)", key)
def last(page): return page.evaluate("window.__snaps[window.__snaps.length - 1]")
def resolved(page, name): return page.evaluate("(n) => window[n + '_ok'] === true", name)
SEND = "([n, k]) => { window[n] = window.__r.update({ [k]: 1 }).then(() => { window[n + '_ok'] = true; }); }"

with browse() as pw:
    be = Backend()
    seed_root(be)
    def run(page):
        page.route(SUPA + '/rest/v1/rpc/yc_update', hold_route(be))
        settled(page)
        page.evaluate(WATCH, ALICE)
        until(lambda: page.evaluate('window.__snaps.length') > 0)

        # the older write is answered last
        HOLD['probe_a'] = True
        page.evaluate(SEND, ['__pa', 'probe_a'])
        until(lambda: 'probe_a' in HELD)
        page.evaluate("window.__mark = window.__snaps.length")
        page.evaluate(SEND, ['__pb', 'probe_b'])
        until(lambda: resolved(page, '__pb'))
        HELD.pop('probe_a').release()
        until(lambda: resolved(page, '__pa')); page.wait_for_timeout(300)
        check('a late answer to an older write keeps the later write on screen', since_mark(page, 'probe_b'), page.evaluate('window.__snaps.slice(window.__mark)'))
        check('both writes shown in the end', last(page).get('probe_a') == 1 and last(page).get('probe_b') == 1, last(page))

        # the newer write is still on its way when the older one is answered
        HOLD['probe_d'] = True
        page.evaluate("window.__mark = window.__snaps.length")
        page.evaluate("(s) => { (" + SEND + ")(['__pc', 'probe_c']); (" + SEND + ")(['__pd', 'probe_d']); }")
        until(lambda: resolved(page, '__pc') and 'probe_d' in HELD); page.wait_for_timeout(300)
        check('the answer to an older write does not hide a write still on its way', since_mark(page, 'probe_d'), page.evaluate('window.__snaps.slice(window.__mark)'))
        HELD.pop('probe_d').release()
        until(lambda: resolved(page, '__pd')); page.wait_for_timeout(300)
        check('the newer answer is taken', last(page).get('probe_c') == 1 and last(page).get('probe_d') == 1, last(page))

        # a resync reads the rows before a write has reached the server
        HOLD['probe_e'] = False
        page.evaluate("window.__mark = window.__snaps.length")
        page.evaluate(SEND, ['__pe', 'probe_e'])
        until(lambda: 'probe_e' in HELD)
        n = len(be.requests)
        page.evaluate("window.dispatchEvent(new Event('online'))")  # web.js resyncs on this
        until(lambda: any(m == 'GET' and p == '/rest/v1/docs' for m, p, q, b in be.requests[n:])); page.wait_for_timeout(300)
        check('a resync keeps a write that is still on its way', since_mark(page, 'probe_e'), page.evaluate('window.__snaps.slice(window.__mark)'))
        HELD.pop('probe_e').release()
        until(lambda: resolved(page, '__pe'))
        check('the write reaches the server', root_data(be).get('probe_e') == 1, root_data(be))
    session_ok(pw, be, run, width=390)
    no_outside_requests()

done()
