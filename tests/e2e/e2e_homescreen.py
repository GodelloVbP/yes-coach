"""Put on home screen: steps for the browser in use (Safari, another iPhone browser, Android, an app's own browser),
the ask on Train (phones only, once a day, Not now, No and don't ask again on the account), and the account
remembering an open from the home screen."""
from harness import *

UA = {
    'safari': 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1',
    'firefox': 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) FxiOS/132.0 Mobile/15E148 Safari/605.1.15',
    'chrome-ios': 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) CriOS/131.0.0.0 Mobile/15E148 Safari/604.1',
    'instagram': 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 Instagram 350.0.0.0 (iPhone15,2; iOS 18_0; en_US)',
    'android': 'Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36',
    'firefox-android': 'Mozilla/5.0 (Android 14; Mobile; rv:146.0) Gecko/146.0 Firefox/146.0',
    'samsung': 'Mozilla/5.0 (Linux; Android 14; SM-S921B) AppleWebKit/537.36 (KHTML, like Gecko) SamsungBrowser/25.0 Chrome/121.0.0.0 Mobile Safari/537.36',
    'android-wv': 'Mozilla/5.0 (Linux; Android 14; Pixel 8; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/126.0.0.0 Mobile Safari/537.36',
}
STANDALONE = """(() => { const mm = window.matchMedia.bind(window); window.matchMedia = (q) => /display-mode: *standalone/.test(q)
  ? { matches: true, media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {} } : mm(q); })();"""

def reopen(page):
    reload_home(page); page.click('#hm-train'); page.wait_for_selector('#today-card', state='visible', timeout=8000)

def seeded():
    be = Backend(); seed_root(be)
    seed_exercise(be, 'bench', 'Bench press'); seed_template(be, 'a', 'Upper A', [item('bench')])
    return be

with browse() as pw:
    # 1. the guide on Home, per browser
    def guide(kind, want, avoid=()):
        def s(page):
            page.wait_for_selector('#hm-install', state='visible', timeout=8000); page.click('#hm-install')
            page.wait_for_selector('#hm-install-panel:not([hidden])')
            t = page.text_content('#hm-install-panel')
            check('%s: the steps fit the browser' % kind, all(w in t for w in want) and not any(a in t for a in avoid), t)
            return t
        return s
    for kind, want, avoid in [
        ('safari', ['Tap the menu button next to the address, then Share.', 'Tap Show more, then Add to Home Screen.', 'Open as Web App'], ['Open in Safari']),
        ('firefox', ['Safari puts Yes Coach! on your home screen', 'Open in Safari', 'Copy link'], ['Tap Share']),
        ('chrome-ios', ['Open in Safari'], []),
        ('instagram', ['Open in Safari', 'Open in browser'], []),
        ('android', ['three dots', 'Install'], ['Safari', 'Add app to Home screen']),
        ('firefox-android', ['next to the address, then More', 'Tap Add app to Home screen.', 'Remove it from your home screen'], ['Chrome', 'Install app']),
        ('samsung', ['three lines', 'Add page to'], ['three dots']),
        ('android-wv', ['cannot put Yes Coach! on your home screen', 'Open this page in Chrome', 'Copy link'], ['Open in Safari']),
    ]:
        session_ok(pw, seeded(), guide(kind, want, avoid), kind, width=390, home=True, ua=UA[kind])

    def icons(page):
        page.wait_for_selector('#hm-install', state='visible', timeout=8000); page.click('#hm-install')
        check('Safari: each step has a drawing, the button to tap ringed', page.locator('#hm-install-panel li .iosm').count() == 3 and page.locator('#hm-install-panel .iosm-hit').count() == 5)
        check('the drawings are hidden from screen readers (the step text says it)', page.evaluate("[...document.querySelectorAll('#hm-install-panel .iosm')].every((m) => m.getAttribute('aria-hidden') === 'true')"))
        check('the drawings fit the phone', page.evaluate("[...document.querySelectorAll('#hm-install-panel .iosm')].every((m) => m.getBoundingClientRect().right <= innerWidth && m.scrollWidth <= m.clientWidth + 1)"))
        page.click('#hm-install')
    session_ok(pw, seeded(), icons, 'icons', width=390, home=True, ua=UA['safari'])

    def open_safari(page):
        page.wait_for_selector('#hm-install', state='visible', timeout=8000); page.click('#hm-install')
        href = page.get_attribute('#hm-install-panel a', 'href') or ''
        check('Open in Safari opens this page in Safari', href.startswith('x-safari-http://localhost'), href)
        page.click('#hm-install-panel button:has-text("Copy link")')
        check('Copy link copies the page and says where to paste it', until(lambda: 'Paste it in Safari' in page.inner_text('#toast')) and page.evaluate('navigator.clipboard.readText()').startswith('http'), page.inner_text('#toast'))
    session_ok(pw, seeded(), open_safari, 'open in safari', width=390, home=True, ua=UA['firefox'])

    # 2. the ask on Train
    be = seeded()
    def ask(page):
        page.wait_for_selector('#today-card', timeout=8000)
        check('a phone in the browser is asked on Train', until(lambda: page.is_visible('#hs-ask')))
        check('the ask says why, with the rest alert on iPhone', 'when rest is over' in page.inner_text('#hs-ask'), page.inner_text('#hs-ask'))
        check('it sits under the day: the picture of today is right against the bar', page.evaluate("(() => { const y = (q) => document.querySelector(q).getBoundingClientRect(); return y('#today-card').top === y('#appbar').bottom && y('#hs-ask').top > y('#today-card').bottom; })()"))
        page.click('#hs-ask-go')
        check('Put on home screen opens the steps in the ask', page.is_visible('#hs-ask-panel') and 'Add to Home Screen' in page.inner_text('#hs-ask-panel'))
        page.click('#hs-ask-later')
        check('Not now closes it', not page.is_visible('#hs-ask'))
        reopen(page); page.wait_for_timeout(400)
        check('asked once a day: not again today', not page.is_visible('#hs-ask'))
        page.evaluate("localStorage.setItem('yc-hs-ask', JSON.stringify('2000-01-01'))")
        reopen(page)
        check('the next day it asks again', until(lambda: page.is_visible('#hs-ask')))
        page.click('#hs-ask-never')
        check('No, and don\'t ask me again: saved on the account', until(lambda: root_data(be).get('install_ask') == 'never') and not page.is_visible('#hs-ask'), root_data(be).get('install_ask'))
        check('the toast offers Undo', until(lambda: page.is_visible('#toast-undo')))
        page.click('#toast-undo')
        check('Undo asks again', until(lambda: page.is_visible('#hs-ask') and not root_data(be).get('install_ask')))
        page.click('#hs-ask-never')
        until(lambda: root_data(be).get('install_ask') == 'never')
        page.evaluate("localStorage.setItem('yc-hs-ask', JSON.stringify('2000-01-01'))")
        reopen(page); page.wait_for_timeout(400)
        check('never asked again, also on a new day', not page.is_visible('#hs-ask'))
    session_ok(pw, be, ask, 'ask', width=390, ua=UA['safari'])

    def no_desktop(page):
        page.wait_for_selector('#today-card', timeout=8000); page.wait_for_timeout(400)
        check('a laptop is not asked', not page.is_visible('#hs-ask'))
    session_ok(pw, seeded(), no_desktop, 'desktop', width=1000)

    def no_workout(page):
        page.wait_for_selector('#hs-ask', state='visible', timeout=8000)
        start_any(page, 'Upper A'); page.wait_for_selector('#f-bench_1-load', state='visible')
        check('never in a workout', not page.is_visible('#hs-ask'))
    session_ok(pw, seeded(), no_workout, 'workout', width=390, ua=UA['android'])

    # 3. opened from the home screen: no ask, and the account remembers it for that kind of phone
    be = seeded()
    def home_app(page):
        page.add_init_script(STANDALONE)
        reopen(page)
        check('from the home screen: no ask', not page.is_visible('#hs-ask'))
        check('the account remembers the iPhone has it', until(lambda: (root_data(be).get('home_screen') or {}).get('ios') == TODAY), root_data(be).get('home_screen'))
    session_ok(pw, be, home_app, 'standalone', width=390, ua=UA['safari'])
    root_data(be)['home_screen'] = {'ios': TODAY}  # as the run above left it, also when another part of a split run did that one
    def later_in_safari(page):
        page.wait_for_selector('#today-card', timeout=8000); page.wait_for_timeout(400)
        check('then a link opened in Safari does not ask again', not page.is_visible('#hs-ask'))
    session_ok(pw, be, later_in_safari, 'later in safari', width=390, ua=UA['safari'])
    def android_still(page):
        check('an Android phone on the same account is still asked', until(lambda: page.is_visible('#hs-ask')))
        check('without the iPhone rest line', 'when rest is over' not in page.inner_text('#hs-ask'), page.inner_text('#hs-ask'))
    session_ok(pw, be, android_still, 'android', width=390, ua=UA['android'])
done()
