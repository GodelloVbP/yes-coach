"""Making an account: the password is typed twice, after that a page of its own says to look in the email, and one button goes on from there. The same page
follows Forgot password. The logo is the way back to the home page, and the drawings (doodles.png) are only fetched when the form is opened."""
from harness import *

GOOD, OTHER = 'longenough1', 'longenough2'
TITLE = lambda pg: pg.inner_text('#au-h').lower()

class Accounts:
    """The auth server: an address is known or new, and confirmed or not."""
    def __init__(self, known=False, confirmed=False): self.known, self.confirmed = known, confirmed
    def __call__(self, path, body):
        if path == '/auth/v1/signup': return 200, dict(auth_user(ALICE), email=body['email'], identities=[] if self.known else [{'id': 'x'}])
        if path == '/auth/v1/token' and not self.confirmed: return 400, {'code': 400, 'error_code': 'email_not_confirmed', 'msg': 'Email not confirmed'}
        if path == '/auth/v1/resend': return 200, {}

def fill_up(pg, email='sanne@example.com', again=GOOD):
    pg.click('#hm-signup'); pg.wait_for_selector('#au-pass2', state='visible')
    pg.fill('#au-email', email); pg.fill('#au-pass', GOOD); pg.fill('#au-pass2', again); pg.click('#au-go')

calls = lambda log, path: [x for x in log['supa'] if x[1] == path]
STANDALONE = "Object.defineProperty(navigator, 'standalone', { value: true });"

with browse() as pw:
    server = Accounts()
    def signup(pg, log):
        asked = []; pg.on('request', lambda r: asked.append(r.url) if 'doodles.png' in r.url else None)
        pg.wait_for_selector('#hm-signup', state='visible'); pg.wait_for_timeout(300)
        check('the drawings are not fetched on the home page', not asked, asked)
        pg.click('#hm-login'); pg.wait_for_selector('#au-email', state='visible')
        check('they are when the form opens' if LOOK2 else 'the look from before has none', until(lambda: bool(asked)) if LOOK2 else not asked, asked)
        check('signing in asks for the password once', pg.is_hidden('#au-pass2'))
        check('the logo is the way home, and there is no separate link for it', pg.locator('#auth').get_by_text('home page', exact=False).count() == 0 and pg.get_attribute('#au-back', 'aria-label') == 'Yes Coach! home' and pg.locator('#au-back svg').count() == 1)
        pg.click('#au-back'); check('a tap on it goes home', until(lambda: pg.is_visible('#hm-signup')) and pg.is_hidden('#auth'))
        # twice the same
        fill_up(pg, again=OTHER)
        check('two different passwords: it says so, on the second field, and nothing is sent', 'not the same' in pg.inner_text('#au-msg') and pg.evaluate('document.activeElement.id') == 'au-pass2' and not calls(log, '/auth/v1/signup'), pg.inner_text('#au-msg'))
        pg.click('#au-show'); check('Show password shows both', [pg.get_attribute(s, 'type') for s in ('#au-pass', '#au-pass2')] == ['text', 'text'])
        pg.click('#au-show'); check('and hides both', [pg.get_attribute(s, 'type') for s in ('#au-pass', '#au-pass2')] == ['password', 'password'])
        pg.fill('#au-pass2', GOOD); pg.click('#au-go')
        # a page of its own
        check('after registering the page changes: Check your email', until(lambda: TITLE(pg) == 'check your email'), TITLE(pg))
        check('with the address on it', pg.inner_text('#au-sent-m') == 'sanne@example.com' and 'Open the link in that email and you are in.' in pg.inner_text('#au-sent'), pg.inner_text('#au-sent'))
        check('and no form any more', all(pg.is_hidden(s) for s in ('#au-email', '#au-pass', '#au-pass2', '#au-show', '#au-forgot')))
        check('a screen reader starts at the title, and the page is at the top', pg.evaluate('document.activeElement.id') == 'au-h' and pg.evaluate('scrollY') == 0)
        # the button, before and after the link is opened
        pg.click('#au-go'); check('the button before the link is opened: not confirmed yet', until(lambda: 'Not confirmed yet' in pg.inner_text('#au-msg')) and TITLE(pg) == 'check your email', pg.inner_text('#au-msg'))
        pg.click('#au-resend'); check('the email can be sent again', until(lambda: 'Sent again to sanne@example.com' in pg.inner_text('#au-msg')) and len(calls(log, '/auth/v1/resend')) == 1, pg.inner_text('#au-msg'))
        pg.click('#au-alt'); check('another address: the form is back, still filled in, only the second password is asked again', TITLE(pg) in ('make an account', 'create your account') and pg.input_value('#au-email') == 'sanne@example.com' and pg.input_value('#au-pass') == GOOD and pg.input_value('#au-pass2') == '')
        pg.fill('#au-email', 'sanne@example.org'); pg.fill('#au-pass2', GOOD); pg.click('#au-go')
        check('and the page has the new address', until(lambda: pg.is_visible('#au-sent') and pg.inner_text('#au-sent-m') == 'sanne@example.org'))
        server.confirmed = True
        pg.click('#au-go'); wait_js(pg, 'document.body.classList.contains("signed-out") === false')
        check('the link was opened: the button signs in with what was filled in', json.loads(calls(log, '/auth/v1/token')[-1][2])['email'] == 'sanne@example.org' and pg.is_hidden('#auth'))
    visitor(pw, signup, 'sign up', auth=server)

    # the link opened in the same browser: the page that was waiting goes on by itself
    def tab(pg, log):
        fill_up(pg); check('waiting for the link', until(lambda: pg.is_visible('#au-sent')))
        two = pg.context.new_page(); two.goto(BASE + '#access_token=%s&expires_in=3600&refresh_token=rr&token_type=bearer&type=signup' % jwt(ALICE))
        wait_js(two, 'document.body.classList.contains("signed-out") === false')
        check('the link opened in another tab: this one goes on by itself', until(lambda: pg.is_hidden('#auth') and not pg.evaluate('document.body.classList.contains("signed-out")')))
        two.close()
    visitor(pw, tab, 'the link in another tab', auth=Accounts())

    # an address that has an account already: nothing is mailed, so it does not say to wait for an email
    def known(pg, log):
        fill_up(pg)
        check('an address with an account: go and sign in', until(lambda: 'already has an account' in pg.inner_text('#au-msg')) and pg.is_hidden('#au-sent') and pg.is_hidden('#au-pass2') and pg.input_value('#au-email') == 'sanne@example.com', pg.inner_text('#au-msg'))
    visitor(pw, known, 'an address that is known', auth=Accounts(known=True))

    # someone who comes back later and signs in without having opened the link
    def later(pg, log):
        pg.click('#hm-login'); pg.fill('#au-email', 'sanne@example.com'); pg.fill('#au-pass', GOOD); pg.click('#au-go')
        check('signing in without having confirmed: the same page, and it says why', until(lambda: TITLE(pg) == 'check your email') and 'Not confirmed yet' in pg.inner_text('#au-msg') and pg.is_visible('#au-resend'), pg.inner_text('#auth'))
        pg.go_back(); check('Back goes home', OLD_MENUS or until(lambda: pg.is_visible('#hm-signup')))
    visitor(pw, later, 'signing in before confirming', auth=Accounts())

    # from the home screen of a phone the link opens in the browser, which does not share its sign-in: come back and tap
    def home_screen(pg, log):
        fill_up(pg)
        check('on the home screen it says to come back', until(lambda: 'then come back here' in pg.inner_text('#au-sent')), pg.inner_text('#au-sent'))
    visitor(pw, home_screen, 'home screen', auth=Accounts(), init=STANDALONE)

    # Forgot password
    def forgot(pg, log):
        pg.click('#hm-login'); pg.click('#au-forgot'); pg.fill('#au-email', 'sanne@example.com'); pg.click('#au-go')
        check('Forgot password: the same page, without saying whether the address is known', until(lambda: TITLE(pg) == 'check your email') and 'If this address has an account' in pg.inner_text('#au-sent') and pg.is_hidden('#au-resend') and pg.is_hidden('#au-alt'), pg.inner_text('#auth'))
        pg.click('#au-go'); check('Back to sign in, with the address filled in', pg.is_visible('#au-pass') and pg.input_value('#au-email') == 'sanne@example.com')
    visitor(pw, forgot, 'forgot password', auth=Accounts())
    def fresh(pg, log):
        wait_js(pg, "document.querySelector('#au-h').textContent.includes('new password')")
        check('a new password is typed twice too, and the logo does not lead away from it', pg.is_visible('#au-pass2') and pg.is_disabled('#au-back'))
    visitor(pw, fresh, 'new password', at='#access_token=%s&expires_in=3600&refresh_token=rr&token_type=bearer&type=recovery' % jwt(ALICE))

    # every language on a small phone: nothing sticks out, and the whole sign-up fits in words of that language
    for lang in ('nl', 'es', 'de', 'fr', 'it'):
        def small(pg, log, lang=lang):
            fits = lambda: pg.evaluate("document.documentElement.scrollWidth <= innerWidth && [...document.querySelectorAll('#auth h2, #auth button, #auth .lab')].filter(e => e.offsetParent).every(e => e.scrollWidth <= e.clientWidth + 1 || getComputedStyle(e).display === 'inline')")
            pg.click('#hm-login'); pg.wait_for_selector('#au-email', state='visible'); a = fits(); pg.click('#au-back')
            fill_up(pg, 'een.heel.lang.adres.met.punten@een-lang-domein.example.com'); until(lambda: pg.is_visible('#au-sent'))
            check('%s, 320 wide: sign in and Check your email fit' % lang, a and fits(), (a, pg.inner_text('#auth')))
            left = [x for x in ('Check your email', 'Link sent to', 'Open the link', 'I opened the link', 'Use another address', 'Send the email again') if x.lower() in pg.inner_text('#auth').lower()]
            check('%s: no English left' % lang, not left, left)
        visitor(pw, small, lang, lang=lang, width=320, height=568, auth=Accounts())
done()
