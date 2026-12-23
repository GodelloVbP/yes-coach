"""Opening the confirmation / reset link from the email: the person is signed in at once (no second sign-in), the tokens leave the
address bar, a used or expired link says so on the sign-in screen, and the reset link still opens "Choose a new password"."""
from harness import *

TOK = '#access_token=%s&expires_in=3600&refresh_token=rr&token_type=bearer&type=%s'
CLEAN = "!/access_token|refresh_token|[?&#]code=|error_description/.test(location.href)"

with browse() as pw:
    # 1 the confirmation link (fragment): signed in, address bar clean, in the app
    def confirm(pg, log):
        wait_js(pg, 'document.body.classList.contains("signed-out") === false')
        check('confirmation link: the sign-in form is not showing', pg.is_hidden('#au-email'))
        check('confirmation link: a session is stored', pg.evaluate("Object.keys(localStorage).some(k => /^sb-.+-auth-token$/.test(k))"))
        wait_js(pg, CLEAN)
        check('confirmation link: tokens are gone from the address bar: ' + pg.url, pg.evaluate(CLEAN))
        wait_js(pg, "!document.querySelector('#v-train').hidden")
        check('confirmation link: in the app, not on the signed-out Home', pg.is_hidden('#hm-login') and pg.is_visible('#v-train'))
        pg.reload(); pg.wait_for_selector('#v-train', state='visible'); pg.wait_for_timeout(300)
        check('confirmation link: a reload stays signed in', pg.is_hidden('#hm-login') and pg.is_hidden('#au-email'))
    visitor(pw, confirm, 'confirmation link', at=TOK % (jwt(ALICE), 'signup'))

    # 2 the same link opened again or expired: a clear message with Send the email again
    for desc in ('Email+link+is+invalid+or+has+expired', 'Token+has+expired+or+is+invalid'):
        def expired(pg, log):
            wait_js(pg, "document.querySelector('#au-msg') && document.querySelector('#au-msg').textContent.includes('link')")
            check('expired link: the sign-in screen is open, not Home', pg.is_visible('#au-email') and pg.is_hidden('#hm-login'))
            check('expired link: clear message: ' + pg.inner_text('#au-msg'), 'no longer works' in pg.inner_text('#au-msg') and pg.evaluate("document.querySelector('#au-msg').classList.contains('bad')"))
            check('expired link: Send the email again is offered', pg.is_visible('#au-resend'))
            check('expired link: the error is gone from the address bar: ' + pg.url, pg.evaluate(CLEAN))
            pg.click('#au-resend'); pg.wait_for_timeout(300)
            check('expired link: resend without an address asks for it', 'Enter your email' in pg.inner_text('#au-msg') and not [a for a in log['auth'] if a[0].endswith('/resend')])
            pg.fill('#au-email', 'a@b.nl'); pg.click('#au-resend'); wait_js(pg, "document.querySelector('#au-msg').textContent.includes('Sent again')")
            check('expired link: resend reaches Supabase', [a for a in log['auth'] if a[0].endswith('/resend')])
            check('expired link: confirmation names the address', 'a@b.nl' in pg.inner_text('#au-msg'))
        visitor(pw, expired, 'expired link: ' + desc, at='#error=access_denied&error_code=otp_expired&error_description=' + desc)

    # 3 the password-reset link: Choose a new password, then in
    def reset(pg, log):
        wait_js(pg, "document.querySelector('#au-h') && document.querySelector('#au-h').textContent.includes('new password')")
        check('reset link: asks for a new password', pg.is_visible('#au-pass') and pg.is_hidden('#au-email'))
        check('reset link: tokens are gone from the address bar: ' + pg.url, pg.evaluate(CLEAN))
        pg.wait_for_timeout(1000); check('reset link: the form stays up until the password is saved (the app does not start behind it)', pg.is_visible('#au-pass') and pg.evaluate('document.body.classList.contains("signed-out")'))
        pg.fill('#au-pass', 'brandnewpass1'); pg.click('#au-go')
        wait_js(pg, 'document.body.classList.contains("signed-out") === false')
        check('reset link: the new password is saved', any(a[0].endswith('/user') for a in log['auth']))
    visitor(pw, reset, 'reset link', at=TOK % (jwt(ALICE), 'recovery'))
done()
