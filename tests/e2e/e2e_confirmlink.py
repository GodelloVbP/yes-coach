"""Opening the confirmation / reset link from the email: the person is signed in at once (no second sign-in), the tokens leave the
address bar, a used or expired link says so on the sign-in screen, and the reset link still opens "Choose a new password"."""
import json, threading, http.server, functools, sys, base64, os
from playwright.sync_api import sync_playwright
ROOT = str(__import__('pathlib').Path(__file__).resolve().parents[2])
PORT = int(os.environ.get('YC_PORT', '8777'))
H = functools.partial(http.server.SimpleHTTPRequestHandler, directory=ROOT); H.log_message = lambda *a, **k: None
srv = http.server.ThreadingHTTPServer(('127.0.0.1', PORT), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = 'http://127.0.0.1:%d/' % PORT
SB = 'https://qazvzhhoalkyyasakphs.supabase.co'
n = 0
def ok(c, m):
    global n; n += 1
    if not c: print('FAIL', m); sys.exit(1)
b64 = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b'=').decode()
JWT = b64({'alg': 'HS256', 'typ': 'JWT'}) + '.' + b64({'sub': 'u1', 'exp': 4102444800, 'aud': 'authenticated', 'role': 'authenticated', 'email': 'a@b.nl'}) + '.sig'
USER = {'id': 'u1', 'aud': 'authenticated', 'email': 'a@b.nl', 'app_metadata': {}, 'user_metadata': {}, 'created_at': '2026-01-01T00:00:00Z'}
STUB = "window.turnstile = { render(b, o) { setTimeout(() => o.callback('TOKEN'), 30); return 7; }, reset() {} };"
HD = {'access-control-allow-origin': '*', 'access-control-allow-headers': '*', 'access-control-allow-methods': '*'}
def until(pg, expr, timeout=8000):
    for _ in range(timeout // 100):
        if pg.evaluate(expr): return
        pg.wait_for_timeout(100)
    raise AssertionError('timeout: ' + expr)
def make(pw):
    br = pw.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--no-sandbox'])
    ctx = br.new_context(viewport={'width': 390, 'height': 800})  # CSP stays on
    ctx.add_init_script("if (!sessionStorage.getItem('li')) { localStorage.setItem('yc-lang','en'); sessionStorage.setItem('li','1'); }")
    ctx.add_init_script("try { if (localStorage.getItem('yc-menu') === null) localStorage.setItem('yc-menu', '\"%s\"'); } catch (e) {}" % ('old' if os.environ.get('YC_MENU') == 'old' else 'new'))  # as in harness.menus()
    log = {'auth': [], 'other': [], 'errors': []}
    def supa(route):
        r = route.request; u = r.url.replace(SB, '')
        j = lambda o, c=200: route.fulfill(status=c, content_type='application/json', body=json.dumps(o), headers=HD)
        if r.method == 'OPTIONS': return route.fulfill(status=204, headers=HD)
        if u.startswith('/auth/v1/'):
            log['auth'].append(u.split('?')[0])
            if '/token' in u: return j({'access_token': JWT, 'token_type': 'bearer', 'expires_in': 3600, 'refresh_token': 'r', 'user': USER})
            if '/user' in u: return j(USER)
            return j({})
        if u.startswith('/rest/v1/rpc/user_count'): return j(7)
        return j([])
    ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith('http://127.0.0.1') else (log['other'].append(r.request.url), r.abort()))
    ctx.route(SB + '/**', supa)
    ctx.route('https://challenges.cloudflare.com/**', lambda r: r.fulfill(status=200, content_type='application/javascript', body=STUB))
    pg = ctx.new_page()
    pg.on('pageerror', lambda e: log['errors'].append(str(e)))
    pg.on('console', lambda m: log['errors'].append('CSP: ' + m.text) if 'Content Security Policy' in m.text else None)
    return br, pg, log
TOK = 'access_token=%s&expires_in=3600&refresh_token=rr&token_type=bearer&type=%s'
CLEAN = "!/access_token|refresh_token|[?&#]code=|error_description/.test(location.href)"

with sync_playwright() as pw:
    # 1 the confirmation link (fragment): signed in, address bar clean, in the app
    br, pg, log = make(pw); pg.goto(BASE + '#' + TOK % (JWT, 'signup'))
    until(pg, 'document.body.classList.contains("signed-out") === false')
    ok(pg.is_hidden('#au-email'), 'confirmation link: the sign-in form is not showing')
    ok(pg.evaluate("Object.keys(localStorage).some(k => /^sb-.+-auth-token$/.test(k))"), 'confirmation link: a session is stored')
    until(pg, CLEAN)
    ok(pg.evaluate(CLEAN), 'confirmation link: tokens are gone from the address bar: ' + pg.url)
    until(pg, "!document.querySelector('#v-train').hidden")
    ok(pg.is_hidden('#hm-login') and pg.is_visible('#v-train'), 'confirmation link: in the app, not on the signed-out Home')
    ok(not log['errors'], 'confirmation link: no errors: %s' % log['errors'])
    ok(not log['other'], 'confirmation link: nothing left the site: %s' % log['other'])
    pg.reload(); pg.wait_for_timeout(800)
    ok(pg.is_hidden('#hm-login') and pg.is_hidden('#au-email'), 'confirmation link: a reload stays signed in')
    br.close()
    # 2 the same link opened again or expired: a clear message with Send the email again
    for desc in ('Email+link+is+invalid+or+has+expired', 'Token+has+expired+or+is+invalid'):
        br, pg, log = make(pw); pg.goto(BASE + '#error=access_denied&error_code=otp_expired&error_description=' + desc)
        until(pg, "document.querySelector('#au-msg') && document.querySelector('#au-msg').textContent.includes('link')")
        ok(pg.is_visible('#au-email') and pg.is_hidden('#hm-login'), 'expired link: the sign-in screen is open, not Home')
        ok('no longer works' in pg.inner_text('#au-msg') and pg.evaluate("document.querySelector('#au-msg').classList.contains('bad')"), 'expired link: clear message: ' + pg.inner_text('#au-msg'))
        ok(pg.is_visible('#au-resend'), 'expired link: Send the email again is offered')
        ok(pg.evaluate(CLEAN), 'expired link: the error is gone from the address bar: ' + pg.url)
        pg.click('#au-resend'); pg.wait_for_timeout(300)
        ok('Enter your email' in pg.inner_text('#au-msg') and not [a for a in log['auth'] if a.endswith('/resend')], 'expired link: resend without an address asks for it')
        pg.fill('#au-email', 'a@b.nl'); pg.click('#au-resend'); until(pg, "document.querySelector('#au-msg').textContent.includes('Sent again')")
        ok([a for a in log['auth'] if a.endswith('/resend')], 'expired link: resend reaches Supabase')
        ok('a@b.nl' in pg.inner_text('#au-msg'), 'expired link: confirmation names the address')
        ok(not log['errors'], 'expired link: no errors: %s' % log['errors'])
        br.close()
    # 3 the password-reset link: Choose a new password, then in
    br, pg, log = make(pw); pg.goto(BASE + '#' + TOK % (JWT, 'recovery'))
    until(pg, "document.querySelector('#au-h') && document.querySelector('#au-h').textContent.includes('new password')")
    ok(pg.is_visible('#au-pass') and pg.is_hidden('#au-email'), 'reset link: asks for a new password')
    ok(pg.evaluate(CLEAN), 'reset link: tokens are gone from the address bar: ' + pg.url)
    pg.wait_for_timeout(1000); ok(pg.is_visible('#au-pass') and pg.evaluate('document.body.classList.contains("signed-out")'), 'reset link: the form stays up until the password is saved (the app does not start behind it)')
    pg.fill('#au-pass', 'brandnewpass1'); pg.click('#au-go')
    until(pg, 'document.body.classList.contains("signed-out") === false')
    ok(any(a.endswith('/user') for a in log['auth']), 'reset link: the new password is saved')
    ok(not log['errors'], 'reset link: no errors: %s' % log['errors'])
    br.close()
print(n, 'confirm-link checks passed'); srv.shutdown()
