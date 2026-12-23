"""Rest alerts: the setting, the device, and the hand-over to the server when the app goes to the background during a rest."""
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

def with_key(key=KEY, mock=True, perm=None, more=''):
    """What session() needs for a device that can show rest alerts: the key in config.js, and the browser's side of it (MOCK)."""
    return {'config': {'vapidPublicKey': key}, 'init': ("window.__perm = '%s';\n" % perm if perm else '') + (MOCK if mock else '') + more}

with browse() as pw:
    # ---- 1. without the key (not set up) nothing shows
    be = Backend(); seed(be)
    def s1(page):
        on_train(page)
        open_more(page); page.wait_for_timeout(300)
        check('not set up: no rest alert setting, no hint', page.locator('#push-row').is_hidden() and page.locator('#push-note').is_hidden())
    session_ok(pw, be, s1, 'not set up', width=390, **with_key(key='', mock=False))

    # ---- 2. set up: switch it on and off
    be = Backend(); seed(be)
    def s2(page):
        on_train(page)
        open_more(page)
        open_fold(page, '#push-row')
        check('the setting is there and off', until(lambda: page.is_visible('#set-push')) and not page.is_checked('#set-push'))
        page.check('#set-push')
        check('switching it on saves this device', until(lambda: len(be.push_subs) == 1 and be.push_subs[0]['endpoint'] == 'https://push.example/device-1' and be.push_subs[0]['p256dh'] == 'PK'), be.push_subs)
        check('it stays on', page.is_checked('#set-push'))
        check('the public key was handed to the browser as 65 bytes', page.evaluate('window.__sw.keyLen') == 65)
        check('the words for the notification went to the service worker', until(lambda: page.evaluate('window.__sw.texts[0]') == {'type': 'text', 'title': 'Rest is over', 'body': 'Time for the next set.'}), page.evaluate('window.__sw.texts'))
        page.uncheck('#set-push')
        check('switching it off forgets the device', until(lambda: not be.push_subs), be.push_subs)
    session_ok(pw, be, s2, 'on and off', width=390, **with_key())

    # ---- 3. a rest while the app goes away
    be = Backend(); seed(be)
    def s3(page):
        on_train(page)
        open_more(page)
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
    session_ok(pw, be, s3, 'rest', width=390, **with_key())

    # ---- 3b. the server waits with the person's sign-in: one that ends during the rest is renewed first. And an alert is not lost when the phone closes the app.
    be = Backend(); seed(be); be.renewed = 0
    def s3b(page):
        def token(route):
            be.renewed += 1
            route.fulfill(status=200, headers={'access-control-allow-origin': '*', 'access-control-allow-headers': '*', 'content-type': 'application/json'}, body=json.dumps({'access_token': jwt(ALICE), 'token_type': 'bearer', 'expires_in': 3600, 'expires_at': 4102444800, 'refresh_token': 'r2', 'user': auth_user(ALICE)}))
        page.context.route(SUPA + '/auth/v1/token*', token)
        open_more(page); open_fold(page, '#push-row'); page.wait_for_selector('#set-push', state='visible'); page.check('#set-push'); until(lambda: page.evaluate('window.YC_PUSH.on()'))
        page.click('#tab-train'); page.click('#btn-start'); page.wait_for_selector('#f-bench_1-load', state='visible')
        page.evaluate("() => { const k = 'sb-qazvzhhoalkyyasakphs-auth-token'; const s = JSON.parse(localStorage.getItem(k)); s.expires_at = Math.floor(Date.now() / 1000) + 130; localStorage.setItem(k, JSON.stringify(s)); }")
        log_set(page, 'bench_1', 60, 8)
        check('a sign-in that ends during the rest is renewed when the rest starts', until(lambda: be.renewed == 1), be.renewed)
        log_set(page, 'bench_2', 60, 8); page.wait_for_timeout(400)
        check('and one that lasts long enough is left alone', be.renewed == 1, be.renewed)
        page.evaluate(HIDE); until(lambda: any(c.get('action') == 'schedule' for c in be.rest_calls)); page.wait_for_timeout(200)
        page._impl_obj.remove_all_listeners('dialog'); page.on('dialog', lambda d: d.accept())
        page.goto(BASE)
        check('opened again after the phone closed the app: the alert is taken back', until(lambda: any(c.get('action') == 'cancel' and c.get('id') == 'alert-1' for c in be.rest_calls), 6), be.rest_calls)
    session_ok(pw, be, s3b, 'sign-in and rest', width=390, **with_key())

    # ---- 3c. signing out: this phone gets no more alerts of this account, and the next person who signs in here does not get them switched on
    be = Backend(); seed(be)
    def s3c(page):
        open_more(page); open_fold(page, '#push-row'); page.wait_for_selector('#set-push', state='visible'); page.check('#set-push')
        check('the switch is kept for this account', until(lambda: page.evaluate("localStorage.getItem('yc-push')") == ALICE), page.evaluate("localStorage.getItem('yc-push')"))
        page.evaluate("window.YC_PUSH.forget()")
        check('signing out takes this phone off the list', until(lambda: not be.push_subs), be.push_subs)
        check('and leaves the switch on for the next time', page.evaluate('window.YC_PUSH.on()'))
        page.evaluate("window.YC_API.uid = () => 'someone-else'; window.YC_PUSH.sync()"); page.wait_for_timeout(300)
        check('somebody else has it off, and their account does not get this phone', not page.evaluate('window.YC_PUSH.on()') and not be.push_subs, be.push_subs)
    session_ok(pw, be, s3c, 'signing out', width=390, **with_key())

    # ---- 4. switched off: going away asks nothing
    be = Backend(); seed(be)
    def s4(page):
        start_workout(page, settle=0)
        log_set(page, 'bench_1', 60, 8); until(lambda: page.is_visible('#restbar'))
        page.evaluate(HIDE); page.wait_for_timeout(400)
        check('without the setting nothing is sent', not be.rest_calls, be.rest_calls)
    session_ok(pw, be, s4, 'off', width=390, **with_key())

    # ---- 5. notifications blocked in the phone
    be = Backend(); seed(be)
    def s5(page):
        on_train(page)
        open_more(page)
        open_fold(page, '#push-row')
        check('blocked: it says where to allow them', until(lambda: 'blocked' in page.text_content('#push-note')), page.text_content('#push-note'))
    session_ok(pw, be, s5, 'blocked', width=390, **with_key(perm='denied'))

    # ---- 6. an iPhone browser tab can not receive pushes: the hint says what to do
    be = Backend(); seed(be)
    IOS = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_7 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1'
    def s6(page):
        on_train(page)
        open_more(page)
        open_fold(page, '#push-note')
        check('iPhone browser: the hint says to add it to the home screen', until(lambda: 'home screen' in page.text_content('#push-note')) and page.locator('#push-row').is_hidden(), page.text_content('#push-note'))
    session_ok(pw, be, s6, 'iPhone', width=390, ua=IOS, **with_key(mock=False, more='delete window.PushManager; delete window.Notification;'))

    # ---- 7. in German the notification words are German
    be = Backend(); seed(be)
    def s7(page):
        on_train(page)
        open_more(page)
        open_fold(page, '#push-row')
        page.wait_for_selector('#set-push', state='visible'); page.check('#set-push')
        check('German: the words are sent in German', until(lambda: page.evaluate('window.__sw.texts[0]') == {'type': 'text', 'title': 'Die Pause ist vorbei', 'body': 'Zeit f\u00fcr den n\u00e4chsten Satz.'}), page.evaluate('window.__sw.texts'))
        check('German: the setting reads German', 'Pause' in page.text_content('#push-row'), page.text_content('#push-row'))
    session_ok(pw, be, s7, 'German', width=390, lang='de', **with_key())

    # ---- 8. the real service worker registers under the strict content policy
    be = Backend(); seed(be)
    def s8(page):
        res = page.evaluate("""async () => { const r = await navigator.serviceWorker.register('sw.js'); const reg = await navigator.serviceWorker.ready; return { scope: r.scope.endsWith('/'), active: !!reg.active }; }""")
        check('sw.js registers and activates', res == {'scope': True, 'active': True}, res)
    errs = session(pw, be, ALICE, s8, width=390, csp=True, sw=True); check('no policy violations or page errors (service worker)', not errs, errs)
done()
