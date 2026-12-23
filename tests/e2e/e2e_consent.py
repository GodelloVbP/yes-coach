"""The page where someone allows an AI app to use their account (consent.html): sign in first, who asks and what it may do, allow and deny, an unknown destination
warns, and the page cannot be framed."""
from harness import *

AT = '/consent.html?authorization_id=AID'
OWN = 'https://claude.ai/api/mcp/auth_callback'

class Asks:
    """The authorization server: an app called <b>Claude</b> asks for access and wants to go back to dest."""
    back = None # an answer of the test's own to Allow
    def __init__(self, dest=OWN, bad=False, already=False, invalid=False):
        self.dest, self.bad, self.already, self.invalid = dest, bad, already, invalid
    def __call__(self, path, body):
        if path == '/auth/v1/token' and self.bad == 'unconfirmed': return 400, {'code': 400, 'error_code': 'email_not_confirmed', 'msg': 'Email not confirmed'}
        if path == '/auth/v1/token' and self.bad: return 400, {'error': 'invalid_grant', 'error_description': 'Invalid login credentials'}
        if path.endswith('/consent') and self.back: return 200, {'redirect_url': self.back}
        if path.endswith('/consent'): return 200, {'redirect_url': 'https://claude.ai/cb?' + ('code=1' if body['action'] == 'approve' else 'error=access_denied')}
        if '/oauth/authorizations/' in path:
            if self.invalid: return 404, {'msg': 'gone'}
            d = {'authorization_id': 'AID', 'redirect_uri': self.dest, 'client': {'id': 'c1', 'name': '<b>Claude</b>', 'uri': 'https://claude.ai'}, 'scope': 'openid'}
            return 200, dict(d, redirect_url='https://claude.ai/cb?code=prev') if self.already else d

def claude_site(pg): pg.route('https://claude.ai/**', lambda r: r.fulfill(status=200, body='back', content_type='text/plain'))

def sign_in(pg, pw='x'):
    pg.wait_for_selector('#login:not([hidden])'); pg.fill('#em', 'a@b.nl'); pg.fill('#pw', pw); pg.click('#login-go')

with browse() as pw:
    # 1 opened without a request
    def nothing(pg, log):
        pg.wait_for_selector('#msg:not(:empty)')
        check('no id msg', 'Nothing to connect' in pg.inner_text('#msg'), pg.inner_text('#msg'))
        check('no forms', pg.is_hidden('#login') and pg.is_hidden('#ask'))
    visitor(pw, nothing, 'no id', at='/consent.html')

    # 2 sign in, then allow; 3 back again with the session kept: deny
    def allow_deny(pg, log):
        claude_site(pg); pg.wait_for_selector('#login:not([hidden])')
        check('sign-in first', pg.is_hidden('#ask'))
        sign_in(pg); pg.wait_for_selector('#ask:not([hidden])')
        check('client name is text, not html', pg.inner_text('#client') == '<b>Claude</b>' and pg.locator('#client b').count() == 0)
        check('who', EMAILS[ALICE] in pg.inner_text('#me') and 'claude.ai' in pg.inner_text('#client-uri'), pg.inner_text('#me'))
        check('the title names the AI by where you go back to', pg.inner_text('#h').lower() == 'let claude into your log?', pg.inner_text('#h'))
        check('what it may do in three lines', [x[:4] for x in pg.locator('.may li').all_inner_texts()] == ['Read', 'Chan', 'Neve'], pg.locator('.may li').all_inner_texts())
        check('everything it may do and may not do is one tap away', pg.locator('#ask summary').count() == 2 and pg.locator('#ask details[open]').count() == 0)
        for i in range(2): pg.locator('#ask summary').nth(i).click()
        check('limits stated', 'can not' in pg.inner_text('#ask').lower() and 'edit a logged set' in pg.inner_text('#ask') and 'remove sets' in pg.inner_text('#ask'))
        check('known destination: claude.ai is shown without a warning', 'claude.ai' in pg.inner_text('#dest') and 'not Claude' not in pg.inner_text('#dest') and pg.inner_text('#ok').lower() == 'allow', pg.inner_text('#dest'))
        with pg.expect_navigation(url='https://claude.ai/cb?code=1'): pg.click('#ok')
        check('consent posted', any(m == 'POST' and p.endswith('/consent') for m, p, _ in log['supa']))
        pg.goto(BASE.replace('/index.html', AT)); pg.wait_for_selector('#ask:not([hidden])')
        check('session reused, no second sign-in', pg.is_hidden('#login'))
        with pg.expect_navigation(url='https://claude.ai/cb?error=access_denied'): pg.click('#no')
    visitor(pw, allow_deny, 'allow and deny', at=AT, auth=Asks())

    # 4 already allowed: straight back after signing in
    def already(pg, log):
        claude_site(pg); pg.wait_for_selector('#login:not([hidden])'); pg.fill('#em', 'a@b.nl'); pg.fill('#pw', 'x')
        with pg.expect_navigation(url='https://claude.ai/cb?code=prev'): pg.click('#login-go')
        check('already consented redirects', pg.url == 'https://claude.ai/cb?code=prev', pg.url)
    visitor(pw, already, 'already allowed', at=AT, auth=Asks(already=True))

    # 5 a wrong password, 6 a request that is no longer valid
    def bad(pg, log):
        sign_in(pg, 'bad'); pg.wait_for_selector('#login-err:not(:empty)')
        check('bad password', pg.is_hidden('#ask') and 'not right' in pg.inner_text('#login-err') and not pg.is_disabled('#login-go'), pg.inner_text('#login-err'))
        asks.bad = 'unconfirmed'; pg.click('#login-go')
        check('an address that is not confirmed yet', until(lambda: 'confirmation email' in pg.inner_text('#login-err')), pg.inner_text('#login-err'))
        asks.bad, asks.invalid = False, True
        sign_in(pg); pg.wait_for_selector('#msg:has-text("not valid")')
        check('invalid request', pg.is_hidden('#ask'))
    asks = Asks(bad=True); visitor(pw, bad, 'wrong password, invalid request', at=AT, auth=asks)

    # 7 where it goes back to: an unknown host warns and relabels the button. ChatGPT has two callback paths; any other path there, or a look-alike host, warns
    def destinations(pg, log):
        sign_in(pg); pg.wait_for_selector('#ask:not([hidden])')
        def seen(dest):
            where.dest = dest; pg.goto('about:blank'); pg.goto(BASE.replace('/index.html', AT)); pg.wait_for_selector('#ask:not([hidden])')
            return pg.inner_text('#dest'), pg.inner_text('#ok').lower(), pg.get_attribute('#dest', 'class') or ''
        text, button, cls = seen('https://evil.example/cb')
        check('unknown destination: the title does not repeat the name the app gives itself', pg.inner_text('#h').lower() == 'let this app into your log?', pg.inner_text('#h'))
        check('unknown destination warns', 'evil.example' in text and 'not Claude' in text and button == 'allow anyway' and 'warn' in cls, (text, button, cls))
        for dest, known in (('https://chatgpt.com/connector_platform_oauth_redirect', True), ('https://chatgpt.com/connector/oauth/abc_123-XY', True),
                            ('https://chatgpt.com/somewhere/else', False), ('https://chatgpt.com/connector/oauth/a/b', False), ('https://chatgpt.com.evil.example/connector/oauth/x', False)):
            text, button, _ = seen(dest)
            check('ChatGPT callback %s known=%s' % (dest, known), ('not Claude' in text and button == 'allow anyway') != known and ('chatgpt' in pg.inner_text('#h').lower()) == known, (text, button, pg.inner_text('#h')))
        # Claude is a web address: an app that opens on the device under claude.ai's name is not Claude, and neither is an address without the lock
        for dest, known, says in (('someapp://claude.ai/cb', False, 'another app on this device opens (someapp://claude.ai/cb)'), ('com.some.app:/cb', False, 'another app on this device opens'), ('http://claude.ai/cb', False, 'claude.ai'), ('ftp://chatgpt.com/connector/oauth/x', False, 'another app'),
                                  ('', False, 'does not say where'), ('http://localhost:33418/callback', True, 'localhost'), ('http://127.0.0.1:5000/cb', True, '127.0.0.1'), ('https://claude.com/api/mcp/auth_callback', True, 'claude.com')):
            text, button, _ = seen(dest)
            check('destination %r known=%s' % (dest, known), says in text and ('not Claude' in text and button == 'allow anyway') != known and (known or pg.inner_text('#h').lower() == 'let this app into your log?'), (text, button, pg.inner_text('#h')))
        # an address that is code is never followed
        where.dest, where.back = OWN, "javascript:document.title='ran'"
        pg.goto('about:blank'); pg.goto(BASE.replace('/index.html', AT)); pg.wait_for_selector('#ask:not([hidden])'); pg.click('#ok')
        check('an address that is code is refused, with a message', until(lambda: 'did not go through' in pg.inner_text('#ask-err')) and pg.title() != 'ran' and 'consent.html' in pg.url, pg.inner_text('#ask-err'))
    where = Asks(); visitor(pw, destinations, 'destinations', at=AT, auth=where)

    # 7b in the language of the app: no sentence is left in English on the page that asks for permission
    NL = json.loads((pathlib.Path(REPO) / 'i18n' / 'nl.json').read_text())
    def dutch(pg, log):
        sign_in(pg); pg.wait_for_selector('#ask:not([hidden])'); pg.wait_for_timeout(300)
        check('Dutch: the title', pg.inner_text('#h').lower() == 'claude toelaten tot je logboek?', pg.inner_text('#h'))
        for i in range(2): pg.locator('#ask summary').nth(i).click()
        texts = pg.evaluate("(() => { const o = [], w = document.createTreeWalker(document.querySelector('main'), NodeFilter.SHOW_TEXT); while (w.nextNode()) { const n = w.currentNode, t = n.nodeValue.trim().replace(/\\s+/g, ' '); if (t && !n.parentElement.closest('[translate=no], script, form, #client, #client-uri')) o.push(t); } return o; })()")
        words = {v for v in NL.values() if isinstance(v, str)}; left = [t for t in texts if t not in words and 'claude.ai' not in t]
        check('Dutch: every sentence is translated', len(texts) > 12 and not left, left)
        there.dest = 'https://evil.example/cb'; pg.goto('about:blank'); pg.goto(BASE.replace('/index.html', AT)); pg.wait_for_selector('#ask:not([hidden])'); pg.wait_for_timeout(300)
        check('Dutch: the warning too', 'Dat is niet Claude of ChatGPT.' in pg.inner_text('#dest') and 'Nadat je het toestaat' in pg.inner_text('#dest') and pg.inner_text('#ok').lower() == 'toch toestaan', (pg.inner_text('#dest'), pg.inner_text('#ok')))
    there = Asks(); visitor(pw, dutch, 'Dutch', at=AT, auth=there, lang='nl')

    # 8 the page can not be framed (click-jacking): inside a frame it stays hidden
    def framed(pg, log):
        site = BASE.replace('/index.html', '/attacker.html')
        pg.route(site, lambda r: r.fulfill(status=200, content_type='text/html', body='<iframe id=f sandbox="allow-scripts allow-same-origin" src="%s"></iframe>' % AT))
        pg.goto(site); pg.wait_for_timeout(1000)
        disp = [f for f in pg.frames if 'consent.html' in f.url][0].evaluate("getComputedStyle(document.documentElement).display")
        check('framed consent page stays hidden', disp == 'none', disp)
        check('the only error is the frame refusing its attempt to break out', all('does not have permission to navigate' in e for e in log['errors']), log['errors']); log['errors'].clear()
    visitor(pw, framed, 'framed', at=AT, auth=Asks())
done()
