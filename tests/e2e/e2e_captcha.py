"""Signing in on the web: the human check (Cloudflare Turnstile) is loaded only when a form opens, its token goes to Supabase, a refused or blocked check says so,
and the start page someone without an account sees, with its language picker and counter."""
import re
from harness import *

KEY = '0x4AAAAAAF0wHRoRqdBkO_As'

def signin(pg, mode='in', em='a@b.nl', pw='longenough1'):
    pg.wait_for_selector('#hm-login', state='visible')
    pg.click('#hm-signup' if mode == 'up' else '#hm-login')
    pg.wait_for_selector('#au-email', state='visible')
    pg.fill('#au-email', em); pg.fill('#au-pass', pw)
    if mode == 'up': pg.fill('#au-pass2', pw)
    pg.click('#au-go')

def token_of(log, path): return [x for x in log['auth'] if x[0] == '/auth/v1/' + path]

with browse() as pw:
    # 1 sign in: widget drawn with the site key, token goes to Supabase
    crowd = Backend(); crowd.users = 7
    def sign_in(pg, log):
        check('signed out: Home with a sign-in button, no train/ticket/Claude buttons', pg.is_visible('#hm-login') and pg.is_hidden('#hm-train') and pg.is_hidden('#hm-ticket') and pg.is_hidden('#hm-claude'))
        check('signed out: opens on the landing page with no navigation bar', pg.is_visible('#v-home') and pg.is_hidden('#tabs-nav') and pg.is_hidden('#appbar'))
        check('signed out: sign-in form and tab bar are not showing', pg.is_hidden('#au-email') and pg.is_hidden('#stick'))
        until(lambda: any('user_count' in x[1] for x in log['supa'])); pg.wait_for_timeout(300)
        check('signed out: 7 users is below the threshold, so no counter is shown', pg.is_hidden('#hm-users'))
        check('Cloudflare not contacted until the form opens', len(log['cf']) == 0)
        check('a language button with flag and name', pg.is_visible('#hm-chip') and 'English' in pg.inner_text('#hm-chip') and pg.locator('#hm-chip svg.flag').count() == 1)
        check('languages: the picker is closed', pg.is_hidden('#hm-lang-wrap') and pg.get_attribute('#hm-chip', 'aria-expanded') == 'false')
        pg.click('#hm-chip')
        check('languages: the chip opens the picker', pg.is_visible('#hm-lang') and pg.get_attribute('#hm-chip', 'aria-expanded') == 'true')
        pg.keyboard.press('Escape')
        check('languages: Escape closes the picker', pg.is_hidden('#hm-lang-wrap'))
        names = pg.eval_on_selector_all('#hm-lang button', 'els => els.map(e => e.textContent.trim())')
        check('Home language picker: native names in order: %s' % names, names == ['Nederlands', 'English', 'Español', 'Deutsch', 'Français', 'Italiano'])
        check('Home language picker: a flag on every button', pg.locator('#hm-lang button svg.flag').count() == 6)
        check('Home language picker: current language marked', pg.eval_on_selector_all('#hm-lang [aria-checked=true]', 'els => els.map(e => e.textContent.trim())') == ['English'])
        pg.evaluate('scrollTo(0, 0)')  # in the new look the languages are at the bottom of the page and Sign in is at the top
        pg.click('#hm-login'); pg.wait_for_selector('#au-email', state='visible'); wait_js(pg, 'window.__ts && window.__ts.length')
        check('form open: Home is hidden', pg.is_hidden('#hm-login'))
        pg.click('#au-back'); pg.wait_for_selector('#hm-login', state='visible')
        check('back returns to Home', pg.is_hidden('#au-email'))
        check('widget drawn into #au-cap with the site key', pg.evaluate('window.__ts[0].key') == KEY and pg.evaluate('window.__ts[0].box') == 'au-cap')
        check('widget only shows when a challenge is needed', pg.evaluate('window.__ts[0].appearance') == 'interaction-only')
        check('script loaded once from Cloudflare', len([u for u in log['cf'] if 'turnstile/v0/api.js' in u]) == 1)
        signin(pg); wait_js(pg, 'document.body.classList.contains("signed-out") === false')
        t = [x for x in log['auth'] if x[0] == '/auth/v1/token']
        check('sign-in sends the token: %s' % t, t and t[0][1] == 'TOKEN-1')
    visitor(pw, sign_in, 'sign-in', be=crowd)

    # the show-password toggle does not carry over to the next form; the counter shows from the threshold up
    many = Backend(); many.users = 150
    def toggle(pg, log):
        check('signed out: the counter shows from the threshold up', until(lambda: pg.is_visible('#hm-users')) and '150' in pg.inner_text('#hm-users'), pg.inner_text('#hm-users'))
        pg.click('#hm-login'); pg.wait_for_selector('#au-show', state='visible'); pg.click('#au-show')
        check('Show password shows it', pg.get_attribute('#au-pass', 'type') == 'text' and pg.get_attribute('#au-show', 'aria-pressed') == 'true' and 'Hide' in pg.inner_text('#au-show'))
        pg.click('#au-alt')
        check('switching to the other form hides the password again and resets the button', pg.get_attribute('#au-pass', 'type') == 'password' and pg.get_attribute('#au-show', 'aria-pressed') == 'false' and 'Show' in pg.inner_text('#au-show'))
    visitor(pw, toggle, 'show password', be=many)

    def german(pg, log):
        pg.click('#hm-chip'); pg.click('#hm-lang button[lang=de]'); pg.wait_for_load_state('load'); pg.wait_for_selector('#hm-login', state='visible')
        check('Home picker switches the language', pg.evaluate("localStorage.getItem('yc-lang')") == 'de' and pg.evaluate('document.documentElement.lang') == 'de')
        check('Home is in German after the switch: ' + pg.inner_text('#hm-login'), 'ANMELDEN' in pg.inner_text('#hm-login').upper())
        check('the chip shows the new language', 'Deutsch' in pg.inner_text('#hm-chip'))
    visitor(pw, german, 'language')

    # 2 sign up and reset send tokens, and a spent token is replaced
    def sign_up(pg, log):
        signin(pg, 'up'); pg.wait_for_selector('#au-sent', state='visible')
        check('sign-up: Send the email again is offered', pg.is_visible('#au-resend'))
        s = [x for x in log['auth'] if x[0] == '/auth/v1/signup']
        check('sign-up sends the token: %s' % s, s and s[0][1] == 'TOKEN-1')
        pg.click('#au-alt'); pg.click('#au-alt'); pg.click('#au-forgot'); wait_js(pg, 'window.__n >= 2')
        pg.fill('#au-email', 'a@b.nl'); pg.click('#au-go'); wait_js(pg, "document.querySelector('#au-sent-t').textContent.includes('new password')")
        r = [x for x in log['auth'] if x[0] == '/auth/v1/recover']
        check('reset sends a fresh token, the first was spent: %s' % r, r and r[0][1] == 'TOKEN-2')
    visitor(pw, sign_up, 'sign-up and reset')

    # 3 Supabase refuses the token
    def refused(pg, log):
        signin(pg); wait_js(pg, "document.querySelector('#au-msg').textContent.includes('human check failed')")
        check('button usable again after a refused token', not pg.is_disabled('#au-go'))
    visitor(pw, refused, 'refused', captcha='refused')

    # 4 Cloudflare blocked (content blocker)
    def blocked(pg, log):
        signin(pg); wait_js(pg, "document.querySelector('#au-msg').textContent.includes('could not run')")
        check('no request to Supabase without a token', not token_of(log, 'token'))
    visitor(pw, blocked, 'blocked', captcha='blocked')

    # 5 signed in: Cloudflare is never contacted
    def signed_in(page):
        page.wait_for_timeout(600)
        check('signed in: no contact with Cloudflare', not EXTERNAL, EXTERNAL)
    session_ok(pw, Backend(), signed_in, 'signed in', width=390, home=True, csp=True)

    # 6 no site key: no widget, no Cloudflare, sign-in still works
    def no_key(pg, log):
        signin(pg); wait_js(pg, 'document.body.classList.contains("signed-out") === false')
        check('no key: Cloudflare not contacted', not log['cf'], log['cf'])
        check('no key: no token sent', token_of(log, 'token')[0][1] is None, log['auth'])
    visitor(pw, no_key, 'no key', config={'turnstileKey': ''})

    # 7 consent page
    def consent(pg, log):
        pg.wait_for_selector('#login:not([hidden])'); wait_js(pg, 'window.__ts && window.__ts.length')
        check('consent: widget drawn', pg.evaluate('window.__ts[0].box') == 'cap')
        pg.fill('#em', 'a@b.nl'); pg.fill('#pw', 'longenough1'); pg.click('#login-go')
        check('consent: sign-in sends the token', until(lambda: token_of(log, 'token')) and token_of(log, 'token')[0][1] == 'TOKEN-1', log['auth'])
    visitor(pw, consent, 'consent', at='/consent.html?authorization_id=AID')

    # 8 the other pages never allow Cloudflare
    for name in ('connect.html', 'privacy.html'):
        csp = re.search(r'Content-Security-Policy" content="([^"]+)"', (pathlib.Path(REPO) / name).read_text()).group(1)
        check(name + ' policy has no Cloudflare', 'cloudflare' not in csp)
done()
