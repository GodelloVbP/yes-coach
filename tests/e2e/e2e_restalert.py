"""Rest alerts: the setting, the device, and the hand-over to the server when the app goes to the background during a rest."""
import re
from harness import *

KEY = 'BPvENfCtRnTXuxtA2fpYyWDexuyvvsQQy6HdjU6EM5rWA1DokN5Jyv_3TXdKmYhI_jaAG1fg60Zcbl__K-3yJ7U'

MOCK = """(() => {
  window.__sw = { texts: [], keyLen: 0 };
  window.Notification = { permission: window.__perm || 'default', requestPermission: async function () { window.Notification.permission = 'granted'; return 'granted'; } };
  let sub = null;
  const reg = { pushManager: {
    getSubscription: async () => sub,
    subscribe: async (o) => { window.__sw.keyLen = o.applicationServerKey.length; sub = { endpoint: 'https://push.example/device-1', toJSON: () => ({ endpoint: 'https://push.example/device-1', keys: { p256dh: 'PK', auth: 'AK' } }), unsubscribe: async () => { sub = null; return true; } }; return sub; } },
    active: { postMessage: (m) => window.__sw.texts.push(m) } };
  Object.defineProperty(navigator, 'serviceWorker', { value: { register: async () => reg, ready: Promise.resolve(reg), getRegistration: async () => reg }, configurable: true });
})();"""
HIDE = "Object.defineProperty(document, 'visibilityState', { get: () => 'hidden', configurable: true }); document.dispatchEvent(new Event('visibilitychange'));"
SHOW = "Object.defineProperty(document, 'visibilityState', { get: () => 'visible', configurable: true }); document.dispatchEvent(new Event('visibilitychange'));"

def seed(be):
    seed_root(be, settings={})
    seed_exercise(be, 'bench', 'Bench press')
    seed_template(be, 'push', 'Push day', [item('bench')], weekday=WEEKDAY)

def open_fold(page, sel):
    """Open the Settings section that holds sel, if it is closed."""
    if page.locator(sel).is_hidden(): page.locator('#v-settings section.fold').filter(has=page.locator(sel)).locator('.set-tog').click()

def with_key(page, key=KEY, mock=True, perm=None):
    page.route('**/config.js*', lambda r: r.fulfill(status=200, content_type='application/javascript', body=re.sub(r"vapidPublicKey: '[^']*'", "vapidPublicKey: '%s'" % key, r.fetch().text())))
    if perm: page.add_init_script("window.__perm = '%s';" % perm)
    if mock: page.add_init_script(MOCK)

with browse() as pw:
    # ---- 1. without the key (not set up) nothing shows
    be = Backend(); seed(be)
    def s1(page):
        with_key(page, key='', mock=False); page.goto(BASE); page.wait_for_selector('#btn-start', timeout=8000)
        page.click('#tab-settings'); page.wait_for_selector('#v-settings .set-tog', state='visible'); page.wait_for_timeout(300)
        check('not set up: no rest alert setting, no hint', page.locator('#push-row').is_hidden() and page.locator('#push-note').is_hidden())
    session_ok(pw, be, s1, 'not set up', width=390)

    # ---- 2. set up: switch it on and off
    be = Backend(); seed(be)
    def s2(page):
        with_key(page); page.goto(BASE); page.wait_for_selector('#btn-start', timeout=8000)
        page.click('#tab-settings'); page.wait_for_selector('#v-settings .set-tog', state='visible')
        open_fold(page, '#push-row')
        check('the setting is there and off', until(lambda: page.is_visible('#set-push')) and not page.is_checked('#set-push'))
        page.check('#set-push')
        check('switching it on saves this device', until(lambda: len(be.push_subs) == 1 and be.push_subs[0]['endpoint'] == 'https://push.example/device-1' and be.push_subs[0]['p256dh'] == 'PK'), be.push_subs)
        check('it stays on', page.is_checked('#set-push'))
        check('the public key was handed to the browser as 65 bytes', page.evaluate('window.__sw.keyLen') == 65)
        check('the words for the notification went to the service worker', until(lambda: page.evaluate('window.__sw.texts[0]') == {'type': 'text', 'title': 'Rest is over', 'body': 'Time for the next set.'}), page.evaluate('window.__sw.texts'))
        page.uncheck('#set-push')
        check('switching it off forgets the device', until(lambda: not be.push_subs), be.push_subs)
    session_ok(pw, be, s2, 'on and off', width=390)

    # ---- 3. a rest while the app goes away
    be = Backend(); seed(be)
    def s3(page):
        with_key(page); page.goto(BASE); page.wait_for_selector('#btn-start', timeout=8000)
        page.click('#tab-settings'); page.wait_for_selector('#v-settings .set-tog', state='visible')
        open_fold(page, '#push-row')
        page.wait_for_selector('#set-push', state='visible'); page.check('#set-push'); until(lambda: len(be.push_subs) == 1)
        page.click('#tab-train'); page.click('#btn-start'); page.wait_for_selector('#f-bench_1-load', state='visible')
        page.evaluate(HIDE); page.wait_for_timeout(300)
        check('no rest running: going away asks the server for nothing', not be.rest_calls, be.rest_calls)
        page.evaluate(SHOW)
        log_set(page, 'bench_1', 60, 8)
        check('the rest bar is running', until(lambda: page.is_visible('#restbar')))
        page.evaluate(HIDE)
        check('going away during a rest asks the server for an alert', until(lambda: any(c.get('action') == 'schedule' for c in be.rest_calls)), be.rest_calls)
        sched = [c for c in be.rest_calls if c.get('action') == 'schedule'][0]
        check('for the time that is left (about 90 s)', 80 <= sched['seconds'] <= 90, sched)
        page.evaluate(HIDE); page.wait_for_timeout(300)
        check('going away twice does not ask twice', len([c for c in be.rest_calls if c.get('action') == 'schedule']) == 1, be.rest_calls)
        page.evaluate(SHOW)
        check('coming back cancels it, by its id', until(lambda: any(c.get('action') == 'cancel' and c.get('id') == 'alert-1' for c in be.rest_calls)), be.rest_calls)
    session_ok(pw, be, s3, 'rest', width=390)

    # ---- 4. switched off: going away asks nothing
    be = Backend(); seed(be)
    def s4(page):
        with_key(page); start_workout(page, settle=0)
        log_set(page, 'bench_1', 60, 8); until(lambda: page.is_visible('#restbar'))
        page.evaluate(HIDE); page.wait_for_timeout(400)
        check('without the setting nothing is sent', not be.rest_calls, be.rest_calls)
    session_ok(pw, be, s4, 'off', width=390)

    # ---- 5. notifications blocked in the phone
    be = Backend(); seed(be)
    def s5(page):
        with_key(page, perm='denied'); page.goto(BASE); page.wait_for_selector('#btn-start', timeout=8000)
        page.click('#tab-settings'); page.wait_for_selector('#v-settings .set-tog', state='visible')
        open_fold(page, '#push-row')
        check('blocked: it says where to allow them', until(lambda: 'blocked' in page.text_content('#push-note')), page.text_content('#push-note'))
    session_ok(pw, be, s5, 'blocked', width=390)

    # ---- 6. an iPhone browser tab can not receive pushes: the hint says what to do
    be = Backend(); seed(be)
    IOS = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_7 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1'
    def s6(page):
        with_key(page, mock=False); page.add_init_script("delete window.PushManager; delete window.Notification;"); page.goto(BASE); page.wait_for_selector('#btn-start', timeout=8000)
        page.click('#tab-settings'); page.wait_for_selector('#v-settings .set-tog', state='visible')
        open_fold(page, '#push-note')
        check('iPhone browser: the hint says to add it to the home screen', until(lambda: 'home screen' in page.text_content('#push-note')) and page.locator('#push-row').is_hidden(), page.text_content('#push-note'))
    session_ok(pw, be, s6, 'iPhone', width=390, ua=IOS)

    # ---- 7. in German the notification words are German
    be = Backend(); seed(be)
    def s7(page):
        with_key(page); page.goto(BASE); page.wait_for_selector('#btn-start', timeout=8000)
        page.click('#tab-settings'); page.wait_for_selector('#v-settings .set-tog', state='visible')
        open_fold(page, '#push-row')
        page.wait_for_selector('#set-push', state='visible'); page.check('#set-push')
        check('German: the words are sent in German', until(lambda: page.evaluate('window.__sw.texts[0]') == {'type': 'text', 'title': 'Die Pause ist vorbei', 'body': 'Zeit f\u00fcr den n\u00e4chsten Satz.'}), page.evaluate('window.__sw.texts'))
        check('German: the setting reads German', 'Pause' in page.text_content('#push-row'), page.text_content('#push-row'))
    session_ok(pw, be, s7, 'German', width=390, lang='de')

    # ---- 8. the real service worker registers under the strict content policy
    be = Backend(); seed(be)
    def s8(page):
        res = page.evaluate("""async () => { const r = await navigator.serviceWorker.register('sw.js'); const reg = await navigator.serviceWorker.ready; return { scope: r.scope.endsWith('/'), active: !!reg.active }; }""")
        check('sw.js registers and activates', res == {'scope': True, 'active': True}, res)
    errs = session(pw, be, ALICE, s8, width=390, csp=True, sw=True); check('no policy violations or page errors (service worker)', not errs, errs)
done()
