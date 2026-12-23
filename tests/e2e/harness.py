"""Shared pieces of the end-to-end tests: the real built app in headless Chrome with Supabase faked in memory."""
import json, base64, subprocess, time, uuid, datetime, urllib.parse, sys, contextlib, pathlib, os, re
from playwright.sync_api import sync_playwright
import cover

REPO = str(pathlib.Path(__file__).resolve().parents[2])
PORT = int(os.environ.get('YC_PORT', '8765'))  # the runner gives every parallel test file a port of its own
BASE = 'http://localhost:%d/index.html' % PORT
SUPA = 'https://qazvzhhoalkyyasakphs.supabase.co'
ALICE, OWNER = '11111111-1111-1111-1111-111111111111', '44444444-4444-4444-4444-444444444444'
EMAILS = {ALICE: 'alice@example.com', OWNER: 'owner@example.com'}

OLD_MENUS = os.environ.get('YC_MENU') == 'old'  # YC_MENU=old runs the tests on the menus from before 22 December 2026 (what newMenu: false gives everyone, and 'try' everyone who did not turn the new ones on)
DEFAULT_MENUS = False  # a test sets this to see what config.js gives a device that chose nothing
MOTION = False  # animations are off (the browser asks for less motion): they cost a fifth of a run and make tests wait. A file about motion sets
# harness.MOTION = True, one session passes motion=True, and YC_MOTION=full turns them on for everything.
OLD_LOOK = os.environ.get('YC_LOOK') == 'old'  # YC_LOOK=old: the new menus with the look from before (what newLook: false gives everyone)

def jwt(uid):
    b = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b'=').decode()
    return b({'alg': 'HS256'}) + '.' + b({'sub': uid, 'exp': 4102444800, 'role': 'authenticated'}) + '.sig'
def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat()

def settled(page, secs=10):
    """True once the app has nothing left to save. The app asks before a page is left while sets or notes are unsent (a beforeunload prompt),
    and these tests dismiss every dialog, which cancels the reload and leaves it waiting. Wait for the same condition the browser uses."""
    end = time.time() + secs
    while time.time() < end:
        if not page.evaluate("() => { const e = new Event('beforeunload', { cancelable: true }); window.dispatchEvent(e); return e.defaultPrevented; }"): return True
        page.wait_for_timeout(100)
    return False

class Backend:
    def __init__(self, admins=()):
        self.tickets, self.messages, self.calls, self.requests = [], [], [], []
        self.admins = set(admins)
        self.docs = []
        self.users = 1  # how many people the start page's counter says there are
        self.grants = None  # None: the OAuth server is off (404)
        self.push_subs = []  # rest alerts: devices that allowed them
        self.rest_calls = []  # and what the app asked the rest-push function
        self.feeds = []  # calendar link: one row per person, {token, ics, prefs}
        self.strava_connected, self.strava_post, self.strava_calls, self.strava_posts = False, 'ok', [], []  # the Strava function
    def ticket(self, user, **kw):
        t = dict(id=str(uuid.uuid4()), user_id=user, first_name='Alice', user_email=EMAILS.get(user, 'u@example.com'), type='feature', title='Dark mode', body='please add dark mode', status='open', outcome=None,
                 resolution_note=None, duplicate_of=None, app_version='t', context={}, created_at=now(), updated_at=now(), resolved_at=None, user_seen_at=None)
        t.update(kw); self.tickets.append(t); return t
    def message(self, tid, author, body):
        self.messages.append(dict(id=str(uuid.uuid4()), ticket_id=tid, author=author, body=body, created_at=now()))
    def uid(self, req):
        tok = req.headers.get('authorization', '').split(' ')[-1]
        try: return json.loads(base64.urlsafe_b64decode(tok.split('.')[1] + '=='))['sub']
        except Exception: return None
    def match(self, rows, q):
        for k, v in q.items():
            if k in ('select', 'order', 'limit', 'offset', 'columns'): continue
            v = v[0]
            if v.startswith('eq.'): rows = [r for r in rows if str(r.get(k)) == v[3:]]
            elif v.startswith('in.('): ids = v[4:-1].split(','); rows = [r for r in rows if str(r.get(k)) in ids]
        return rows
    def handle(self, route):
        req = route.request
        cors = {'access-control-allow-origin': '*', 'access-control-allow-headers': '*', 'access-control-allow-methods': '*'}
        if req.method == 'OPTIONS': return route.fulfill(status=204, headers=cors)
        u = urllib.parse.urlparse(req.url); q = urllib.parse.parse_qs(u.query); path = u.path
        me = self.uid(req); body = json.loads(req.post_data) if req.post_data else None
        self.requests.append((req.method, path, u.query, body))
        def ok(data, status=200): route.fulfill(status=status, headers={**cors, 'content-type': 'application/json'}, body=json.dumps(data))
        def empty(status=204): route.fulfill(status=status, headers=cors)
        def cols(rows):
            sel = q.get('select', ['*'])[0]
            return rows if sel == '*' else [{c: r[c] for c in sel.split(',')} for r in rows]
        def visible(rows): return rows if me in self.admins else [r for r in rows if r.get('user_id', me) == me]
        if path == '/rest/v1/push_subs':  # devices that allowed rest alerts
            if req.method == 'GET': return ok(list(self.push_subs))
            if req.method == 'DELETE':
                gone = (q.get('endpoint', [''])[0] or '').replace('eq.', '', 1)
                self.push_subs = [x for x in self.push_subs if x['endpoint'] != gone]; return empty()
            rows = body or []
            for r in (rows if isinstance(rows, list) else [rows]):
                self.push_subs = [x for x in self.push_subs if x['endpoint'] != r['endpoint']] + [dict(r, user_id=me)]
            return empty(201)
        if path == '/rest/v1/calendar_feeds':  # the calendar link: the person's own row
            if req.method == 'GET': return ok([dict(x) for x in self.feeds if x.get('user_id') == me])
            if req.method == 'DELETE':
                tok = (q.get('token', [''])[0] or '').replace('eq.', '', 1)
                self.feeds = [x for x in self.feeds if x['token'] != tok]; return empty()
            rows = body or []
            for r in (rows if isinstance(rows, list) else [rows]):
                self.feeds = [x for x in self.feeds if x.get('user_id') != me] + [dict(r, user_id=me)]
            return empty(201)
        if path == '/functions/v1/strava':  # the Strava function: it answers from what the test sets up
            call = body or {}
            self.strava_calls.append(call)
            act = call.get('action')
            if act == 'status': return ok({'connected': self.strava_connected})
            if act == 'start': return ok({'url': 'https://www.strava.com/oauth/authorize?client_id=4242&scope=activity%3Awrite'})
            if act == 'disconnect': self.strava_connected = False; return ok({'connected': False})
            if act == 'finish':  # the last step of connecting: only for the person who started it
                if call.get('state') != 'mine': return ok({'error': 'finish', 'why': 'started by another account'}, 403)
                self.strava_connected = True; return ok({'connected': True})
            if act == 'post':
                if self.strava_post == 'reconnect': return ok({'error': 'reconnect'}, 409)
                if self.strava_post == 'busy': return ok({'error': 'busy'}, 429)
                self.strava_posts.append(call)
                return ok({'posted': True, 'id': 5000 + len(self.strava_posts), 'url': 'https://www.strava.com/activities/%d' % (5000 + len(self.strava_posts))})
            return ok({'error': 'Unknown action.'}, 400)
        if path == '/functions/v1/rest-push':  # the rest alert function: it only records what was asked
            call = body or {}
            self.rest_calls.append(call)
            return ok({'scheduled': True, 'id': 'alert-%d' % len(self.rest_calls)} if call.get('action') == 'schedule' else {'cancelled': True})
        if path == '/auth/v1/user/oauth/grants':
            if self.grants is None: return ok({'msg': 'oauth server disabled'}, 404)
            if req.method == 'GET': return ok(self.grants)
            if req.method == 'DELETE':
                self.calls.append(('revoke', q.get('client_id', [None])[0])); self.grants = [g for g in self.grants if g['client']['id'] != q.get('client_id', [None])[0]]; return empty()
        if path == '/rest/v1/docs' and req.method == 'GET':
            want = q.get('path', [''])[0]
            rows = [d for d in self.docs if d['path'] == want[3:]] if want.startswith('eq.') else list(self.docs)  # a lookup of one path finds that path only
            if q.get('order', [''])[0].startswith('path'): rows.sort(key=lambda d: d['path'], reverse=q['order'][0].endswith('.desc'))
            lo = int(q.get('offset', ['0'])[0]); hi = lo + int(q['limit'][0]) if 'limit' in q else None  # paged like PostgREST, so a big account ends
            rows = rows[lo:hi]
            sel = q.get('select', ['*'])[0]
            return ok(rows if sel == '*' else [{c: r[c] for c in sel.split(',') if c in r} for r in rows])
        if path == '/rest/v1/rpc/yc_update':
            def dm(a, b):
                a = dict(a) if isinstance(a, dict) else {}
                for k, v in b.items(): a[k] = dm(a.get(k), v) if isinstance(v, dict) and isinstance(a.get(k), dict) else v
                return a
            cur = next((d for d in self.docs if d['path'] == body['p_path']), None)
            if cur is None: cur = {'path': body['p_path'], 'data': {}}; self.docs.append(cur)
            cur['data'] = dm(cur['data'], body['p_patch']); return ok(cur['data'])
        if path == '/rest/v1/docs' and req.method == 'DELETE':
            gone = q.get('path', [''])[0][3:]; self.docs = [d for d in self.docs if d['path'] != gone]; return empty()
        if path == '/rest/v1/docs' and req.method in ('POST', 'PATCH') and body is not None:
            for row in (body if isinstance(body, list) else [body]):
                if 'path' not in row: continue
                cur = next((d for d in self.docs if d['path'] == row['path']), None)
                if cur: cur.update({k: v for k, v in row.items() if k in ('data', 'path')})
                else: self.docs.append({k: v for k, v in row.items() if k in ('data', 'path')})
            return ok([], 201)
        if path == '/rest/v1/docs': return ok([], 201)
        if path == '/rest/v1/rpc/user_count': return ok(self.users)
        if path == '/rest/v1/rpc/is_admin': return ok(me in self.admins)
        if path == '/rest/v1/rpc/admin_reply':
            self.calls.append(('admin_reply', body)); self.message(body['p_ticket'], 'admin', body['p_body'])
            if body.get('p_ask'): [t.update(status='needs_info') for t in self.tickets if t['id'] == body['p_ticket']]
            return ok(None)
        if path == '/rest/v1/rpc/admin_set_ticket':
            self.calls.append(('admin_set_ticket', body))
            t = next(t for t in self.tickets if t['id'] == body['p_id'])
            t.update(status=body['p_status'], outcome=body['p_outcome'], resolution_note=body['p_note'] or None, duplicate_of=body['p_duplicate_of'])
            if t['status'] in ('resolved', 'declined'): t.update(user_seen_at=None, resolved_at=now())
            return ok(t)
        if path == '/rest/v1/rpc/admin_delete_ticket':
            self.calls.append(('admin_delete_ticket', body)); self.tickets = [t for t in self.tickets if t['id'] != body['p_id']]; return ok(None)
        if path == '/rest/v1/tickets':
            if req.method == 'GET':
                rows = self.match(visible(list(self.tickets)), q)
                rows.sort(key=lambda r: r['created_at'], reverse='desc' in q.get('order', ['created_at.desc'])[0]); return ok(cols(rows))
            if req.method == 'POST':
                if getattr(self, 'fail_insert', None): return ok({'message': self.fail_insert, 'code': 'P0001'}, 400)
                t = self.ticket(me, **{k: body[k] for k in ('type', 'title', 'body', 'first_name', 'app_version', 'context')}); return ok(cols([t]), 201)
            if req.method == 'PATCH':
                for t in self.match(visible(self.tickets), q): t.update(body)
                return empty()
        if path == '/rest/v1/ticket_messages':
            if req.method == 'GET':
                rows = [m for m in self.match(list(self.messages), q) if any(t['id'] == m['ticket_id'] and (me in self.admins or t['user_id'] == me) for t in self.tickets)]
                return ok(cols(sorted(rows, key=lambda r: r['created_at'])))
            if req.method == 'POST':
                self.message(body['ticket_id'], body['author'], body['body'])
                if body['author'] == 'user': [t.update(status='open') for t in self.tickets if t['id'] == body['ticket_id'] and t['status'] == 'needs_info']
                return empty(201)
        return ok({'message': 'unhandled ' + path}, 404)

PAGE = {}  # the page being driven: waiting must go through Playwright, or its route handlers (the fake server) never run
_tally = {'passed': 0, 'failed': 0}
# YC_NAMES=<folder>: write the name of every check there, one file per test, to see that a rewrite lost none
NAMES = open(os.path.join(os.environ['YC_NAMES'], os.path.basename(sys.argv[0])[:-3] + '.txt'), 'a', buffering=1) if os.environ.get('YC_NAMES') else None
def check(name, cond, extra=''):
    cover.snap(1.0)
    _tally['passed' if cond else 'failed'] += 1
    if NAMES: NAMES.write(name.replace('\n', ' ') + '\n')
    if not cond: print('FAIL', name, extra)
_prof = {'launch': 0.0, 'sleep': 0.0, 'sessions': 0, 'start': time.time()}
def done():
    """Print the result and exit non-zero when a check failed. The last line of every suite."""
    print('passed', _tally['passed'], 'failed', _tally['failed'])
    if os.environ.get('YC_PROFILE'): print('PROFILE renderer: ' + ', '.join('%s %.1fs' % (k[2:].replace('Duration', ''), v) for k, v in _prof.items() if k.startswith('m_')), file=sys.stderr)
    if os.environ.get('YC_PROFILE'): print('PROFILE wall %.1fs, %d sessions, browser start-up %.1fs, app boot per session %.1fs in total, fixed sleeps %.1fs' % (time.time() - _prof['start'], _prof['sessions'], _prof['launch'], _prof.get('boot', 0.0), _prof['sleep']), file=sys.stderr)
    raise SystemExit(1 if _tally['failed'] else 0)
def until(fn, secs=8):
    """Poll fn every 100 ms (through Playwright, so the fake server keeps answering) until it is truthy; False after secs."""
    end = time.time() + secs
    while time.time() < end:
        try:
            if fn(): return True
        except Exception: pass
        PAGE['p'].wait_for_timeout(100)
    return False
def vis(page, sel):
    """Whether the element is visible now."""
    return page.is_visible(sel)

EXTERNAL = []  # every request that tried to leave localhost and the Supabase stand-in

def _shell():
    """The light headless browser that Playwright ships, when it is installed; the tests need no more than a page, and it uses about half the CPU of full Chrome."""
    import glob
    root = os.environ.get('PLAYWRIGHT_BROWSERS_PATH') or os.path.expanduser('~/.cache/ms-playwright')
    hits = sorted(glob.glob(os.path.join(root, 'chromium_headless_shell-*', '*', 'chrome-headless-shell')))
    return hits[-1] if hits else None

_BROWSERS = {}
def _browser(pw):
    """One browser per test file; every session gets its own context, which is as clean as a new browser. YC_BROWSER=chrome runs full Chrome."""
    if id(pw) not in _BROWSERS:
        args = ['--no-sandbox'] + [x for x in os.environ.get('YC_FLAGS', '').split() if x]
        want = os.environ.get('YC_BROWSER', '')
        exe = '/usr/bin/google-chrome' if want == 'chrome' else want or _shell() or '/usr/bin/google-chrome'
        _BROWSERS[id(pw)] = pw.chromium.launch(executable_path=exe, args=args)
    return _BROWSERS[id(pw)]

# YC_SHARD=i/n: this process runs only every n-th scenario of the file (counting session() calls), so a long file can be spread over several
# workers. The scenarios of a file must not depend on each other: each one builds its own Backend and browser context.
_SHARD = tuple(int(x) for x in os.environ['YC_SHARD'].split('/')) if os.environ.get('YC_SHARD') else None
_calls = [0]
def skip():
    """Count one scenario; True when another part of a split file runs it. session() and visitor() ask this; a file that opens its own browser context
    has to ask it too, or every part runs all of it."""
    k = _calls[0]; _calls[0] += 1
    return bool(_SHARD) and k % _SHARD[1] != _SHARD[0]

def serve():
    """The static server for the app on PORT, ready as soon as it answers."""
    import socket
    p = subprocess.Popen([sys.executable, '-m', 'http.server', str(PORT), '--directory', REPO], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    end = time.time() + 8
    while time.time() < end:
        try:
            socket.create_connection(('127.0.0.1', PORT), 0.2).close(); break
        except OSError: time.sleep(0.03)
    return p

def with_config(ctx, change):
    """Serve config.js changed for this context: a dict of settings ({'strava': True, 'effortOnly': ['alice@example.com']})."""
    text = (pathlib.Path(REPO) / 'config.js').read_text()
    for k, v in change.items():
        text, n = re.subn(r"(?m)^(\s*%s: )(?:\[[^\]]*\]|'[^']*'|[^,\s]+)" % re.escape(k), lambda m: m.group(1) + json.dumps(v), text, count=1)
        if not n: raise KeyError('config.js has no setting ' + k)
    ctx.route('**/config.js*', lambda r: r.fulfill(status=200, content_type='application/javascript', body=text))

LOCAL = re.compile(r'^(?!(http://localhost[:/]|data:|blob:))')  # everything that is not the test's own server

def session(pw, be, uid, scenario, width=1000, csp=False, home=False, ua=None, lang='en', clock=None, sw=False, config=None, motion=None, height=900, init=None, at=None, tour=False):
    """Open the app signed in as uid, on Train (home=True: on Home), and run scenario(page). Returns the errors of the page.
    config: settings of config.js to change (see with_config); init: a script to run before the app's own; at: what follows the address ('?strava=ok#settings',
    and then the scenario waits for the page itself). All three save a second load.
    tour=True: the test works the tutorial of a new account itself; otherwise it is skipped as soon as it is in the way."""
    if skip(): return []
    _t = time.time()
    br = _browser(pw)
    still = not (MOTION if motion is None else motion) and os.environ.get('YC_MOTION') != 'full'
    ctx = br.new_context(**({'reduced_motion': 'reduce'} if still else {}), device_scale_factor=float(os.environ.get('DSF', '1')), viewport={'width': width, 'height': height}, permissions=['clipboard-read', 'clipboard-write'], bypass_csp=not csp, **({'user_agent': ua} if ua else {}))
    sess = {'access_token': jwt(uid), 'token_type': 'bearer', 'expires_in': 3600, 'expires_at': 4102444800, 'refresh_token': 'r',
            'user': {'id': uid, 'email': EMAILS[uid], 'aud': 'authenticated', 'role': 'authenticated'}}
    ctx.add_init_script("localStorage.setItem('sb-qazvzhhoalkyyasakphs-auth-token', %s)" % json.dumps(json.dumps(sess)))
    if not sw: ctx.add_init_script("try { ServiceWorkerContainer.prototype.register = () => Promise.reject(new Error('no service worker in this test')); } catch (e) {}")  # the app registers sw.js on every load; only tests about it want the real one
    menus(ctx)
    if lang: ctx.add_init_script("if (!sessionStorage.getItem('lang-init')) { localStorage.setItem('yc-lang', %s); sessionStorage.setItem('lang-init', '1'); }" % json.dumps(lang))
    ctx.route(LOCAL, lambda r: (EXTERNAL.append(r.request.url), r.abort()))  # nothing leaves the machine; the app's own files do not pass through Python
    ctx.route(SUPA + '/**', be.handle)
    if config: with_config(ctx, config)
    if init: ctx.add_init_script(init)
    if clock: ctx.clock.install(time=clock)  # a fixed start time that then runs on, for tests about today
    page = ctx.new_page(); errors = []
    if not tour: skip_tour(page)
    _prof['launch'] += time.time() - _t; _prof['sessions'] += 1
    if os.environ.get('YC_PROFILE'):
        _w = page.wait_for_timeout
        def _sleep(ms, _w=_w):
            _prof['sleep'] += ms / 1000.0
            return _w(ms)
        page.wait_for_timeout = _sleep
    cover.attach(ctx, page)
    if os.environ.get('YC_PROFILE'): _prof['cdp'] = ctx.new_cdp_session(page); _prof['cdp'].send('Performance.enable')
    page.on('pageerror', lambda e: errors.append(str(e) + ' @ ' + str(getattr(e, 'stack', ''))[:600]))
    page.on('console', lambda m: errors.append('CSP: ' + m.text) if 'Content Security Policy' in m.text else None)
    page.on('dialog', lambda d: d.dismiss())
    page.goto(BASE + (at or ('#home' if home else '')))  # signed-in users open on Train
    if not at: page.wait_for_selector('#v-home' if home else '#v-train', state='visible')
    PAGE.update(p=page, fresh=not home and not at)
    for name in ('goto', 'reload', 'route', 'add_init_script', 'evaluate', 'click', 'fill'):  # after any of these the page is no longer as it was opened (see on_train)
        def wrapped(*a, _o=getattr(page, name), **k):
            PAGE['fresh'] = False
            return _o(*a, **k)
        setattr(page, name, wrapped)
    _prof['boot'] = _prof.get('boot', 0.0) + time.time() - _t
    try: scenario(page)
    except Exception:
        print('PAGE ERRORS:', errors[:5])
        raise
    finally:
        cover.finish()
        if os.environ.get('YC_PROFILE'):
            try:
                mt = {x['name']: x['value'] for x in _prof['cdp'].send('Performance.getMetrics')['metrics']}
                for k in ('TaskDuration', 'ScriptDuration', 'LayoutDuration', 'RecalcStyleDuration', 'V8CompileDuration'):
                    _prof['m_' + k] = _prof.get('m_' + k, 0.0) + mt.get(k, 0.0)
            except Exception: pass
        ctx.close()
    return errors

def auth_user(uid):
    return {'id': uid, 'aud': 'authenticated', 'role': 'authenticated', 'email': EMAILS[uid], 'app_metadata': {}, 'user_metadata': {}, 'created_at': '2026-01-01T00:00:00Z'}

# the human check (Cloudflare Turnstile): hands out TOKEN-1, TOKEN-2, ... and remembers in window.__ts how it was drawn
TURNSTILE = """window.__n = 0; window.__ts = [];
window.turnstile = { render(box, o) { window.__ts.push({ box: box.id, key: o.sitekey, appearance: o.appearance }); window.__o = o; setTimeout(() => o.callback('TOKEN-' + (++window.__n)), 30); return 7; },
  reset() { setTimeout(() => window.__o.callback('TOKEN-' + (++window.__n)), 30); } };"""

def skip_tour(page):
    """The tutorial opens by itself on the first Train of a new account. A test that is about something else presses Skip as soon as it is in the way."""
    page.add_locator_handler(page.locator('.tour'), lambda: page.click('#tour-skip'))

def visitor(pw, scenario, label='', be=None, uid=ALICE, lang='en', width=390, height=844, at='', captcha='ok', auth=None, config=None, init=None, motion=None, mobile=False, tour=False):
    """A browser nobody is signed in to, on the start page (at: another address), with the app's own security policy on; runs scenario(page, log) and
    checks that the page raised no errors, broke no policy and asked nothing of other sites. The auth server lets uid in.
    captcha: 'ok', 'refused' (Supabase says no to the token) or 'blocked' (Cloudflare cannot be reached). auth(path, body): an answer of the test's own,
    (status, data), or None. log: auth [(path, token)], supa [(method, path, body)], cf and other [address], errors."""
    if skip(): return
    _t = time.time(); be = be or Backend()
    still = not (MOTION if motion is None else motion) and os.environ.get('YC_MOTION') != 'full'
    ctx = _browser(pw).new_context(viewport={'width': width, 'height': height}, is_mobile=mobile, has_touch=mobile, **({'reduced_motion': 'reduce'} if still else {}))
    menus(ctx)
    if lang: ctx.add_init_script("if (!sessionStorage.getItem('li')) { localStorage.setItem('yc-lang', %s); sessionStorage.setItem('li', '1'); }" % json.dumps(lang))
    ctx.add_init_script("try { ServiceWorkerContainer.prototype.register = () => Promise.reject(new Error('no service worker in this test')); } catch (e) {}")
    log = {'auth': [], 'supa': [], 'cf': [], 'other': [], 'errors': []}
    needs_token = not (config and config.get('turnstileKey') == '')
    def supa(route):
        r = route.request; hd = {'access-control-allow-origin': '*', 'access-control-allow-headers': '*', 'access-control-allow-methods': '*'}
        if r.method == 'OPTIONS': return route.fulfill(status=204, headers=hd)
        path = r.url.replace(SUPA, '').split('?')[0]
        log['supa'].append((r.method, path, r.post_data or ''))
        if not path.startswith('/auth/v1/'): return be.handle(route)
        body = json.loads(r.post_data) if r.post_data else {}
        token = (body.get('gotrue_meta_security') or {}).get('captcha_token')
        log['auth'].append((path, token))
        j = lambda o, c=200: route.fulfill(status=c, content_type='application/json', body=json.dumps(o), headers=hd)
        own = auth(path, body) if auth else None
        if own: return j(own[1], own[0])
        if path.startswith(('/auth/v1/token', '/auth/v1/signup', '/auth/v1/recover')) and (captcha == 'refused' or needs_token and not str(token).startswith('TOKEN')):
            return j({'code': 400, 'error_code': 'captcha_failed', 'msg': 'captcha verification process failed'}, 400)
        if path == '/auth/v1/token': return j({'access_token': jwt(uid), 'token_type': 'bearer', 'expires_in': 3600, 'refresh_token': 'r', 'user': auth_user(uid)})
        if path == '/auth/v1/signup': return j(dict(auth_user(uid), email=body.get('email')))  # no session: the confirmation email is on its way
        if path == '/auth/v1/user': return j(auth_user(uid))
        return j({})
    ctx.route(LOCAL, lambda r: (log['other'].append(r.request.url), r.abort()))
    ctx.route(SUPA + '/**', supa)
    ctx.route('https://challenges.cloudflare.com/**', lambda r: (log['cf'].append(r.request.url), r.abort() if captcha == 'blocked' else r.fulfill(status=200, content_type='application/javascript', body=TURNSTILE)))
    if config: with_config(ctx, config)
    if init: ctx.add_init_script(init)
    def watch(page):  # also a tab the scenario opens itself
        if not tour: skip_tour(page)
        page.on('pageerror', lambda e: log['errors'].append(str(e)) if 'Access is denied for this document' not in str(e) else None)  # the scripts above, running in about:blank
        page.on('console', lambda m: log['errors'].append('CSP: ' + m.text) if 'Content Security Policy' in m.text else None)
    ctx.on('page', watch)
    page = ctx.new_page(); PAGE.update(p=page, fresh=False); _prof['sessions'] += 1
    cover.attach(ctx, page)
    try:
        page.goto(BASE + at if not at.startswith('/') else BASE.replace('/index.html', at))
        if not at: page.wait_for_selector('#hm-login', state='visible')
        _prof['boot'] = _prof.get('boot', 0.0) + time.time() - _t
        scenario(page, log)
    except Exception:
        print('PAGE ERRORS:', log['errors'][:5])
        raise
    finally:
        cover.finish(); ctx.close()
    check('no page errors, nothing asked of other sites' + (' (%s)' % label if label else ''), not log['errors'] and not log['other'], (log['errors'][:3], log['other'][:3]))

def wait_js(page, expr, secs=8):
    """Wait until this expression is true in the page; an error after secs."""
    if not until(lambda: page.evaluate(expr), secs): raise AssertionError('timeout: ' + expr)


# ---- helpers shared by the test files: dates, seeding the fake backend, reading what it stored, driving the page

TODAY = datetime.date.today().isoformat()
WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
WEEKDAY = WEEKDAYS[datetime.date.today().weekday()]

def days_ago(n):
    """The date n days before today as 'YYYY-MM-DD' (a negative n is in the future)."""
    return (datetime.date.today() - datetime.timedelta(days=n)).isoformat()

def weekday_in(n=0):
    """The weekday abbreviation ('Mon'...) n days from today."""
    return WEEKDAYS[(datetime.date.today().weekday() + n) % 7]

def seed_doc(be, path, data):
    """Add one document to the fake backend and return its data."""
    be.docs.append({'path': path, 'data': data})
    return data

def seed_root(be, **more):
    """The account's root doc 'yc', past the intro; keyword arguments are more top-level fields (settings=..., schedule=...)."""
    return seed_doc(be, 'yc', dict({'app': 'yes-coach', 'schema': 1, 'intro_seen': True}, **more))

def seed_exercise(be, id, name, group='Chest', unit='kg', **more):
    """A strength exercise doc 'yc/exercises/<id>'; keyword arguments add or override fields (category='cardio', plates=True)."""
    return seed_doc(be, 'yc/exercises/' + id, dict({'name': name, 'group': group, 'category': 'strength', 'unit': unit, 'better': 'higher'}, **more))

def item(ex, order=1, sets=3, reps='8', target_at=TODAY, rest_s=90, **more):
    """One exercise line of a template (training day)."""
    return dict({'ex': ex, 'order': order, 'sets': sets, 'reps': reps, 'target': '', 'target_at': target_at, 'rest_s': rest_s, 'note': None}, **more)

def seed_template(be, id, name, items, order=1, kind='Push', focus='Chest', weekday=None, **more):
    """A training day doc 'yc/templates/<id>'; the weekday field is left out unless given."""
    data = {'name': name, 'order': order, 'kind': kind, 'focus': focus}
    if weekday is not None: data['weekday'] = weekday
    return seed_doc(be, 'yc/templates/' + id, dict(data, items=list(items), **more))

def seed_push_day(be, sets=(3, 2, 2)):
    """Bench press, Row and Curl, and a 'Push day' (id 'push') with them, planned for today's weekday."""
    for ex, nm, g in (('bench', 'Bench press', 'Chest'), ('row', 'Row', 'Back'), ('curl', 'Curl', 'Arms')):
        seed_exercise(be, ex, nm, g)
    seed_template(be, 'push', 'Push day', [item(ex, i + 1, n) for i, (ex, n) in enumerate(zip(('bench', 'row', 'curl'), sets))], weekday=WEEKDAY)

def work_set(ex, n, reps=8, load=60, **more):
    """One finished work set as a session stores it (the caller keys it 'bench_1')."""
    return dict({'ex': ex, 'n': n, 'kind': 'work', 'reps': reps, 'load': load, 'done': True, 'at': n}, **more)

def seed_session(be, date, sets, template='push', **more):
    """A session doc 'yc/sessions/<date>'; sets maps keys like 'bench_1' to work_set() dicts."""
    return seed_doc(be, 'yc/sessions/' + date, dict({'date': date, 'template': template, 'sets': sets}, **more))

def seed_food(be, date, entries):
    """A food day doc 'yc/food/<date>'; entries maps an id to the entry dict."""
    return seed_doc(be, 'yc/food/' + date, {'date': date, 'entries': entries})

def doc(be, path):
    """The data of the stored doc at path, or None."""
    return next((d['data'] for d in be.docs if d['path'] == path), None)

def root_data(be):
    """The data of the root doc 'yc' as the app stored it."""
    return doc(be, 'yc') or {}

def docs_under(be, prefix):
    """Every stored doc whose path starts with prefix ('yc/templates/')."""
    return [d for d in be.docs if d['path'].startswith(prefix)]

def stored_set(be, key, date=TODAY):
    """The stored set with this key ('bench_1') in the session of that date, or {}."""
    return ((doc(be, 'yc/sessions/' + date) or {}).get('sets') or {}).get(key) or {}

def food_entries(be, date=TODAY):
    """The food entries stored for that date, without the deleted (None) ones."""
    return [e for e in ((doc(be, 'yc/food/' + date) or {}).get('entries') or {}).values() if e]

# ---- the week and the plan, in both looks. In the new look the week is on Plan and every part of Plan has a page of its own; in the old look the week is on Train.
LOOK2 = not (DEFAULT_MENUS or OLD_MENUS or OLD_LOOK)
# the way back into the workout that is open: the bar at the top, or in the new look the poster on Train
RESUME, FINISH = ('#resume-btn:visible, #btn-continue:visible, #btn-start:visible', '#resume-fin:visible, #btn-finish:visible') if LOOK2 else ('#resume-btn', '#resume-fin')

def on_week(page):
    """Go to the page with the week (Plan in the new look, Train in the old one) and wait for its days."""
    if LOOK2:
        if not page.locator('#week').is_visible():
            page.click('#tab-plan')
            if not page.locator('#week').is_visible(): page.click('#tab-plan')  # a page of Plan was open
    elif not page.locator('#week').is_visible(): page.click('#tab-train')
    page.wait_for_selector('#wk-rows .wk-blk', timeout=8000)

def on_month(page):
    """From the week (on_week) to the month: the other half of the switch in the new look, under the week in the old one."""
    if LOOK2: page.locator('#plan-view [role=radio]').nth(1).click()
    page.wait_for_selector('#mo-grid .mo-blk', timeout=5000)

def day_bar(page, date):
    """The bar of a date in the week."""
    return page.locator('#wk-rows .wk-day > .wk-blk[data-date="%s"]' % date).first  # not the picture of the day before a change, which slides off it

def day_open(page, date):
    """Open a day of the week that has a workout (nothing happens when it is open), and give back what is in it."""
    b = day_bar(page, date)
    if not page.locator('#wk-sheet').is_visible() or (b.get_attribute('aria-expanded') == 'false' if LOOK2 else b.get_attribute('aria-pressed') != 'true'): b.click()
    page.wait_for_selector('#wk-sheet', state='visible', timeout=5000)
    return page.locator('#wk-sheet')

def pick_slab(page, name):
    """Choose a workout by name in the sheet that is open."""
    page.locator('.sheet .slab', has=page.get_by_text(name, exact=True)).first.click()

def day_replace(page, date, name):
    """Give a planned day another workout."""
    sheet = day_open(page, date)
    if LOOK2: sheet.locator('.wk-replace').click(); pick_slab(page, name)
    else: sheet.locator('.wk-replace select').first.select_option(label=name)
    page.wait_for_timeout(200)

def end_workout(page):
    """Finish the open workout from another page: straight from the bar, or in the new look (where the bar only leads back) in the workout."""
    if LOOK2: page.click(RESUME); page.wait_for_selector('#session', state='visible'); page.click('#sb-more'); page.click('#m-finish')
    else: page.click(FINISH)

def day_add(page, date, name):
    """Put a workout on a rest day."""
    if LOOK2: day_bar(page, date).click(); pick_slab(page, name)
    else: day_bar(page, date).click(); page.locator('#wk-sheet .wk-add select, #wk-sheet select').first.select_option(label=name)
    page.wait_for_timeout(200)

def day_move(page, date, to):
    """Move a planned workout to another date, with the menu (not by dragging)."""
    sheet = day_open(page, date)
    if LOOK2: 
        sheet.locator('.wk-move').click(); page.wait_for_selector('.sheet.move')
        for _ in range(3):
            if page.locator('.sheet [data-date="%s"]' % to).count(): break
            page.click('.sheet .mv-next')
        page.click('.sheet [data-date="%s"]' % to)
    else: sheet.locator('.wk-mv select').first.select_option(to)
    page.wait_for_timeout(200)

def day_remove(page, date):
    """Take a planned workout off its day (the old look asks first; the new one does it at once and offers Undo)."""
    day_open(page, date).locator('.wk-remove').click()
    if not LOOK2: page.click('#wk-sheet .confirm button.danger')

def week_names(page):
    """{date: the names planned on it} of the week on screen ('' on a rest day)."""
    return page.evaluate("Object.fromEntries([...document.querySelectorAll('#wk-rows .wk-day > .wk-blk')].map((b) => [b.dataset.date, (b.getAttribute('aria-label') || '').split('Planned: ')[1] || '']))")

def swap_today(page, name):
    """On Train: choose another workout for today."""
    page.click('#btn-swap')
    if LOOK2: pick_slab(page, name)
    else: page.click('.swaprow[aria-label^="Train %s"]' % name)

def plan_page(page, which=None):
    """Go to Plan, or to one of its pages in the new look: 'days', 'workouts' or 'check'. In the old look all of it is on Plan."""
    page.click('#tab-plan')
    if not LOOK2: page.wait_for_selector('#editor', state='visible', timeout=8000); return
    if not page.locator('#pl-days').is_visible(): page.click('#tab-plan')
    if which: page.click('#pl-' + which); page.wait_for_function("document.querySelector('#nav-back') && !document.querySelector('#nav-back').hidden")

def per_week(page, n):
    """On Plan: pick n workouts a week."""
    plan_page(page, 'days')
    chips = page.locator('.pw-days[aria-label="Workouts a week"] .pk-chip')
    chips.nth(n - 1).click()

def plan_workout(page, name):
    """Open a workout to change its exercises."""
    plan_page(page, 'workouts')
    if LOOK2: page.locator('#editor .slab', has=page.get_by_text(name, exact=True)).first.click()
    else: page.locator('#editor button[aria-label="Edit day, %s"], #editor button[aria-label="Edit, %s"]' % (name, name)).first.click()
    page.wait_for_selector('#ed-name', timeout=5000)

def on_train(page, sel='#btn-start'):
    """The app just opened, on Train, with sel on screen. session() has only just opened it there, so the first call in a scenario does not
    load it again; when the scenario did anything before (a click, a route, another load), this is a new load."""
    if not PAGE.get('fresh'): page.goto(BASE)
    PAGE['fresh'] = False
    page.wait_for_selector(sel, timeout=8000)

def start_workout(page, ex='bench', button='#btn-start', settle=300, ready=None):
    """Tap the start button (a selector) on Train and wait for the first load field of ex (or for the selector ready) to be there."""
    on_train(page, button); page.click(button)
    if ready: page.wait_for_selector(ready, state='attached')
    else: page.wait_for_selector('#f-%s_1-load' % ex, state='visible')
    if settle: page.wait_for_timeout(settle)

def start_any(page, name):
    """Start a workout today, also when the week has none today (which weekday the tests run on decides that): Train anyway, and choose it."""
    if LOOK2:
        page.wait_for_selector('#btn-start:visible, #btn-anyway:visible')
        if page.is_visible('#btn-anyway'): page.click('#btn-anyway'); pick_slab(page, name)
    page.click('#btn-start')

def tick(page, key):
    """Tap the tick of the set with this key ('bench_1')."""
    page.locator('.set:has(#f-%s-load) .set-tick' % key).click()

def log_set(page, key, load, reps):
    """Fill load and reps of a set and tick it."""
    page.fill('#f-%s-load' % key, str(load)); page.fill('#f-%s-reps' % key, str(reps)); tick(page, key)

def next_exercise(page):
    """While logging: go to the next exercise with the bar at the bottom (the rest bar has its own way on)."""
    page.locator('#rest-next:visible, #focus-next:visible').first.click()

def show_all(page, on=True):
    """While logging: every exercise on one page, or one at a time again."""
    if page.locator('#session').evaluate("(n) => n.classList.contains('focus')") != on: return
    if LOOK2 and on and page.locator('#rest-skip').is_visible(): page.click('#rest-skip')  # the rest bar covers the bar with the list
    if LOOK2 and on and page.locator('#focus-list').is_visible(): page.click('#focus-list'); page.locator('.sheet .acts button').last.click(); page.wait_for_selector('.sheet', state='detached')
    else: page.click('#focus-toggle')

def last_of(page, key):
    """What the row of this set says about last time, as text; '' when it says nothing."""
    b = page.locator('.set:has(#f-%s-load) .set-last' % key)
    return (b.text_content() or '').strip() if b.count() else ''

def prog_tab(page, name):
    """On Progress: the part to look at, 'lifts', 'body' or 'days' (the old look has everything on one page)."""
    if LOOK2: page.locator('#p-tabs .seg-b').nth(('lifts', 'body', 'days').index(name)).click(); page.wait_for_timeout(100)

LIFT = '#p-lift' if LOOK2 else '#plist .p-detail'  # where a lift's details are once it is tapped

def food_page(page, which='day'):
    """Food, or one of its pages in the new look: 'add', 'mine' (your foods and meals), 'targets' or 'trend'. In the old look all of it is on Food; a folded part is opened."""
    if not page.locator('#v-food').is_visible(): page.click('#tab-food')
    page.wait_for_selector('#fd-body', state='visible', timeout=8000)
    if not LOOK2:
        fold = {'mine': '#fd-ownfoods', 'targets': '#fd-targets'}.get(which)
        if fold and page.get_attribute(fold, 'open') is None: page.click(fold + ' > summary')
        return
    if not page.locator('#fd-go').is_visible(): page.click('#tab-food')  # a page of Food was open
    if which != 'day': page.click('#fd-go-' + which)

def find_food(page, q):
    """Type in the search box of Food (on the page Add food in the new look)."""
    if LOOK2 and not page.locator('#fd-name').is_visible():
        if page.locator('#fd-meal-add').is_visible(): page.click('#fd-meal-add')
        else: food_page(page, 'add')
    page.fill('#fd-name', q)

def day_ate(page, what='Protein'):
    """How much 'Protein' or 'Calories' the day on Food says you ate, as text."""
    if not LOOK2: return page.locator('#fd-meter .fd-mrow:has-text("%s") b' % what).first.inner_text()
    r = page.locator('#fd-meter .fd-left.' + ('p' if what == 'Protein' else 'k'))
    small = r.locator('small')
    return small.inner_text().split(' of ')[0] if small.count() and ' of ' in small.inner_text() else r.locator('b').inner_text()

def menus(ctx):
    """Give a browser context the menus and the look this run is about (YC_MENU, YC_LOOK). session() does it; a test that makes its own context calls it."""
    if DEFAULT_MENUS: return ctx
    for key, old in (('yc-menu', OLD_MENUS), ('yc-look', OLD_LOOK)):  # only when nothing is chosen yet, so a choice made in the test stays
        ctx.add_init_script("try { if (localStorage.getItem('%s') === null) localStorage.setItem('%s', '\"%s\"'); } catch (e) {}" % (key, key, 'old' if old else 'new'))
    return ctx

XL = '#xl-one' if LOOK2 else '#xl-list'  # where an exercise from the list opens: a page of its own in the new look
XL_DETAIL = '#xl-one' if LOOK2 else '.xl-detail'

def wz_next(page, suggested=(1, 0, 1)):
    """The setup question on screen, answered with what the app suggests: its Next button in the old look; in the new look, which has none, a tap on
    the answer that is marked already, or else on the suggested one (3 days, gym, about a year)."""
    page.wait_for_selector('#wiz .wz-opt', state='visible')
    if not LOOK2: return page.click('#wz-go')
    mark = page.locator('#wiz .wz-opt[aria-checked=true]')
    (mark if mark.count() else page.locator('#wiz .wz-opt').nth(suggested[page.locator('#wiz .wz-dots span.on').count() - 1])).click()

def came_from(page, name):
    """The import step of the setup: say which app the history comes from."""
    page.locator('#wiz').get_by_role('button' if LOOK2 else 'radio', name=name, exact=True).click()

# init=LATE: what the app writes is answered window.__late milliseconds later (0 until a test sets it), for a tap that comes before the answer
LATE = """(() => { const f = window.fetch; window.fetch = async (...a) => { const r = await f(...a);
  const m = String((a[1] || {}).method || (a[0] || {}).method || 'GET'); if (m !== 'GET' && window.__late) await new Promise((ok) => setTimeout(ok, window.__late)); return r; }; })();"""

def close_exercise(page, name):
    """In the list of exercises: close the one that is open."""
    if LOOK2: page.click('#nav-back'); page.wait_for_selector('#xl-list', state='visible')
    else: page.locator('#xl-list .xl-row:visible').filter(has=page.locator('.xl-name:text-is("%s")' % name)).click()

def bar_weight(page, to=None):
    """Settings, Logging: the weight of the bar that is chosen, or choose another."""
    if to and LOOK2: page.locator('#set-plates .set-bar [role=radio]', has_text=re.compile('^%s ' % to)).click()
    elif to: page.select_option('#set-bar', to)
    return page.locator('#set-plates .set-bar [aria-checked=true]').inner_text().split()[0] if LOOK2 else page.locator('#set-bar').input_value()

def open_tab(page, tab):
    """Go to a tab; feedback and exercises sit behind Settings."""
    if tab in ('feedback', 'exercises'):
        page.click('#tab-settings'); page.click('#more-' + tab)
    else: page.click('#tab-' + tab)

def session_ok(pw, be, scenario, label='', uid=ALICE, **kw):
    """Run a scenario in a session and check that the page raised no errors, named 'no page errors (label)'."""
    errs = session(pw, be, uid, scenario, **kw)
    check('no page errors' + (' (%s)' % label if label else ''), not errs, errs)

def open_fold(page, sel):
    """Open the Settings section that holds sel, if it is not on screen: its fold in the old menus, its page under More in the new ones."""
    if page.locator(sel).is_visible(): return
    if OLD_MENUS: page.locator('#v-settings section.fold').filter(has=page.locator(sel)).locator('.set-tog').click(); return
    open_more(page)
    page.click('#more-' + SETTING_PAGE[page.evaluate("(s) => document.querySelector(s).closest('section').getAttribute('aria-labelledby')", sel)])

# the page under More that holds each Settings section
SETTING_PAGE = {'h-acct': 'account', 'h-pref': 'logging', 'h-me': 'me', 'h-lang': 'lang', 'h-look': 'look', 'h-conn': 'apps', 'h-strava': 'apps', 'h-imp': 'import', 'h-ex': 'backup', 'h-bk': 'backup'}

def step_text(v):
    """How the exercise menu names the weight step."""
    return ('Step ' if OLD_MENUS else 'Weight step ') + v

def reload_home(page):
    """Reload and start on Home, as session() does. A plain reload stays on the page you were on."""
    page.goto(BASE + '#home'); page.reload(); page.wait_for_selector('#v-home', state='visible', timeout=8000)

def open_more(page):
    """More, with its list of rows on screen."""
    page.click('#tab-settings'); page.wait_for_selector('#v-settings .set-tog' if OLD_MENUS else '#more-list', state='visible')

def no_outside_requests():
    """Check that nothing tried to leave localhost and the Supabase stand-in."""
    check('no outside requests', not EXTERNAL, EXTERNAL)

@contextlib.contextmanager
def browse():
    """The static server and Playwright of a test file: `with browse() as pw:` replaces serve(), try/finally and sync_playwright()."""
    server = serve()
    try:
        with sync_playwright() as pw: yield pw
    finally: server.terminate()


