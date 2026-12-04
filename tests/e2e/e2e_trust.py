"""End-to-end check of pending writes and the account: unsent sets belong to the account that made them, a signed-out warning, sign-in that
hangs or fails, Delete account, and a big account (1,500 documents) that loads completely."""
import json
from playwright.sync_api import sync_playwright
from harness import *
from harness import EXTERNAL

TODAY = __import__('datetime').date.today().isoformat()
STUB = "window.turnstile = { render(box, o) { window.__o = o; setTimeout(() => o.callback('T'), 20); return 1; }, reset() { setTimeout(() => window.__o.callback('T'), 20); } };"
TOKEN = 'sb-qazvzhhoalkyyasakphs-auth-token'
HDR = {'access-control-allow-origin': '*', 'access-control-allow-headers': '*', 'access-control-allow-methods': '*', 'content-type': 'application/json'}

class Fake(Backend):
    """Switches for what goes wrong: no signal for writes, a token the server rejects, a sign-in that hangs or fails."""
    down = False
    expired = False
    hang = False
    login = None  # None: sign in works; else (status, body)
    deleted = 0
    def handle(self, route):
        path = route.request.url.split('?')[0]; m = route.request.method
        if m == 'OPTIONS': return Backend.handle(self, route)
        write = path.endswith('/rest/v1/rpc/yc_update') or (path.endswith('/rest/v1/docs') and m in ('POST', 'PATCH'))
        if self.down and write:
            self.requests.append((m, path.replace(SUPA, ''), '', json.loads(route.request.post_data or 'null'), 'blocked', self.uid(route.request)))  # the attempt counts, even without signal
            return route.abort('internetdisconnected')
        if self.expired and path.startswith(SUPA + '/rest/v1/'):
            return route.fulfill(status=401, headers=HDR, body=json.dumps({'code': 'PGRST301', 'message': 'JWT expired'}))
        if path.endswith('/auth/v1/token'):
            if 'refresh_token' in route.request.url: return route.fulfill(status=400, headers=HDR, body=json.dumps({'code': 400, 'error_code': 'refresh_token_not_found', 'msg': 'Invalid Refresh Token: Refresh Token Not Found'}))
            if self.hang: return  # never answers
            if self.login: return route.fulfill(status=self.login[0], headers=HDR, body=json.dumps(self.login[1]))
            self.expired = False
            return route.fulfill(status=200, headers=HDR, body=json.dumps(session_of(ALICE)))
        if path.endswith('/auth/v1/logout'): self.requests.append(('POST', '/auth/v1/logout', '', None)); return route.fulfill(status=204, headers=HDR)
        if path.endswith('/rest/v1/rpc/delete_me'): self.deleted += 1; return route.fulfill(status=200, headers=HDR, body='null')
        return Backend.handle(self, route)

def session_of(uid):
    return {'access_token': jwt(uid), 'token_type': 'bearer', 'expires_in': 3600, 'expires_at': 4102444800, 'refresh_token': 'r',
            'user': {'id': uid, 'email': EMAILS[uid], 'aud': 'authenticated', 'role': 'authenticated'}}

def seed(be, sets=3, filler=0):
    be.docs.append({'path': 'yc', 'data': {'app': 'yes-coach', 'schema': 1, 'intro_seen': True}})
    for i in range(filler): be.docs.append({'path': 'yc/aaa/x%04d' % i, 'data': {'n': i}})  # sorts before the real documents
    be.docs.append({'path': 'yc/exercises/bench', 'data': {'name': 'Bench press', 'group': 'Chest', 'category': 'strength', 'unit': 'kg', 'better': 'higher'}})
    be.docs.append({'path': 'yc/templates/push', 'data': {'name': 'Push day', 'order': 1, 'kind': 'Push', 'focus': 'Chest', 'items': [
        {'ex': 'bench', 'order': 1, 'sets': sets, 'reps': '8', 'target': '', 'target_at': TODAY, 'rest_s': 90, 'note': None}]}})

def stored(be, key):
    d = next((d for d in be.docs if d['path'] == 'yc/sessions/' + TODAY), None)
    return ((d['data'] if d else {}).get('sets') or {}).get(key) or {}

def start_day(page):
    page.wait_for_selector('#btn-start, #btn-continue, #f-bench_1-load', timeout=10000)  # an open workout of this phone opens again by itself
    if not page.is_visible('#f-bench_1-load'): page.click('#btn-start, #btn-continue')
    page.wait_for_selector('#f-bench_1-load', state='visible')

def tick(page, key='bench_1'):
    page.fill('#f-%s-load' % key, '60'); page.fill('#f-%s-reps' % key, '8')
    page.locator('.set:has(#f-%s-load) .set-tick' % key).click()

def no_prompt(page):
    """The app asks before a page with unsent sets is left; a test that reloads on purpose says yes to it."""
    page._impl_obj.remove_all_listeners('dialog')
    page.on('dialog', lambda d: d.accept())

def swap_to(page, uid):
    """Another account signs in on this phone (uid None: nobody is signed in) and the page loads again."""
    no_prompt(page)
    # the harness puts its own token back on every load; this script runs after it and wins
    if not getattr(page.context, '_yc_swap', False):
        page.context.add_init_script("{ const v = localStorage.getItem('yc-test-token'); if (v !== null) { if (v) localStorage.setItem(%s, v); else localStorage.removeItem(%s); } }" % (json.dumps(TOKEN), json.dumps(TOKEN)))
        page.context._yc_swap = True
    page.evaluate("(v) => { localStorage.setItem('yc-test-token', v); if (v) localStorage.setItem(%s, v); else localStorage.removeItem(%s); }" % (json.dumps(TOKEN), json.dumps(TOKEN)), json.dumps(session_of(uid)) if uid else '')
    page.reload()
    if uid:
        page.wait_for_selector('#hm-train', state='visible', timeout=10000)
        page.click('#hm-train')

def queue(page):
    return page.evaluate("JSON.parse(localStorage.getItem('yc-queue') || 'null')")

def drafts(page):
    return page.evaluate("JSON.parse(localStorage.getItem('yc-drafts') || 'null')")

def sets_in_requests(be, key, since=0, blocked=True):
    return [r for r in be.requests[since:] if (blocked or len(r) < 5) and r[0] in ('POST', 'PATCH') and key in json.dumps(r[3] or '') and ('/rest/v1/docs' in r[1] or 'yc_update' in r[1])]

def to_settings(page):
    if page.is_visible('#sb-back'): page.click('#sb-back')  # the workout stays open behind
    page.click('#tab-settings'); page.wait_for_selector('#acct', state='visible')
    if page.get_attribute('#acct .set-tog', 'aria-expanded') == 'false': page.click('#acct .set-tog')  # the section is folded

server = serve()
try:
    with sync_playwright() as pw:
        # ---- 1. unsent sets and drafts belong to the account that made them (the leak: another account got them)
        be = Fake(); seed(be)
        def s1(page):
            start_day(page)
            be.down = True
            tick(page, 'bench_1')
            page.fill('#f-bench_2-load', '47.5')  # a typed value, not ticked: a draft
            page.wait_for_timeout(1200)
            q = queue(page); dr = drafts(page)
            check('the unsent set is kept under its account', bool(q) and q.get('v') == 2 and list(q['by'].keys()) == [ALICE], q)
            check('the draft is kept under its account', bool(dr) and dr.get('v') == 2 and ALICE in dr['by'], dr)
            n0 = len(be.requests)
            swap_to(page, OWNER)  # another account signs in on this phone
            page.wait_for_selector('#btn-start, #btn-continue, #f-bench_1-load', timeout=10000)  # a workout left open on this phone opens again
            page.wait_for_timeout(3500)
            check('the other account\'s day does not get the first one\'s set', not stored(be, 'bench_1') and not [r for r in sets_in_requests(be, 'bench_1', n0) if r[-1] == OWNER], stored(be, 'bench_1'))
            q = queue(page)
            check('the first account\'s unsent set is still on the phone, untouched', bool(q) and ALICE in q['by'] and OWNER not in q['by'] and 'bench_1' in json.dumps(q['by'][ALICE]), q)
            check('the first account\'s draft is still on the phone', ALICE in (drafts(page) or {}).get('by', {}), drafts(page))
            start_day(page)
            check('the other account sees no draft of the first', page.input_value('#f-bench_2-load') != '47.5', page.input_value('#f-bench_2-load'))
            be.down = False
            swap_to(page, ALICE)  # the first account signs in again: its set goes out
            check('the first account\'s set is sent when it signs in again', until(lambda: stored(be, 'bench_1').get('done') is True and stored(be, 'bench_1').get('load') == 60, 15), stored(be, 'bench_1'))
        errs = session(pw, be, ALICE, s1)
        check('no page errors (account switch)', not errs, errs)

        # ---- 2. Sign out warns while sets are unsent, and says nothing when all is saved
        be = Fake(); seed(be)
        def s2(page):
            start_day(page)
            to_settings(page)
            page.click('#acct-out')
            check('Sign out with nothing unsent signs out at once', until(lambda: any(r[1] == '/auth/v1/logout' for r in be.requests)))
        errs = session(pw, be, ALICE, s2)
        check('no page errors (sign out)', not errs, errs)
        be = Fake(); seed(be)
        def s2b(page):
            start_day(page)
            be.down = True
            tick(page)
            page.wait_for_timeout(1000)
            to_settings(page)
            page.click('#acct-out')
            page.wait_for_selector('#acct-ask .confirm-keep', state='visible')
            txt = page.inner_text('#acct-ask')
            check('the warning says how many sets and that they stay on the phone', '1 set is not saved yet' in txt and 'stays on this phone' in txt, txt)
            check('still signed in while the question is open', bool(page.evaluate("localStorage.getItem(%s)" % json.dumps(TOKEN))))
            page.click('#acct-ask .confirm-keep')
            check('Stay signed in closes the question', not page.inner_text('#acct-ask').strip())
            page.click('#acct-out'); no_prompt(page)
            page.click('#acct-out-yes')
            check('Sign out anyway signs out', until(lambda: any(r[1] == '/auth/v1/logout' for r in be.requests)))
            page.wait_for_timeout(1500); page.wait_for_load_state()
            check('and the unsent set stays on the phone', 'bench_1' in json.dumps(queue(page) or {}), queue(page))
        errs = session(pw, be, ALICE, s2b)
        check('no page errors (sign out warning)', not errs, errs)

        # ---- 3. the token is rejected: the sets wait, the person is told, signs in again, the set is sent once
        be = Fake(); seed(be)
        def s3(page):
            start_day(page)
            be.expired = True
            tick(page)
            check('a signed out bar with the number of sets and a Sign in button', until(lambda: 'You were signed out. Sign in to save 1 set' in page.inner_text('#savebar') and page.inner_text('#save-retry') == 'Sign in'), page.inner_text('#savebar'))
            check('nothing reached the server', not stored(be, 'bench_1'))
            page.evaluate(STUB)
            page.click('#save-retry')
            check('Sign in opens the form', page.is_visible('#au-form'))
            check('the unsent set is still queued', 'bench_1' in json.dumps(queue(page) or {}), queue(page))
            page.fill('#au-email', EMAILS[ALICE]); page.fill('#au-pass', 'correct horse battery')
            n0 = len(be.requests)
            page.click('#au-go')
            check('the set is saved after signing in again', until(lambda: stored(be, 'bench_1').get('done') is True, 15), stored(be, 'bench_1'))
            page.wait_for_timeout(2500)
            check('and it was sent exactly once', len(sets_in_requests(be, 'bench_1', n0)) == 1, len(sets_in_requests(be, 'bench_1', n0)))
            check('the bar and the form are gone', not page.is_visible('#au-form') and not page.is_visible('#savebar'))
            check('the queue is empty', not queue(page), queue(page))
        errs = session(pw, be, ALICE, s3)
        check('no page errors (signed out)', not errs, errs)

        # ---- 4. sign-in problems: a request that hangs, a wrong password, an unknown server error
        be = Fake(); seed(be)
        def s4(page):
            page.context.add_init_script(STUB + ' window.YC_AUTH_TIMEOUT = 1500;')
            swap_to(page, None)
            page.wait_for_selector('#hm-login', state='visible'); page.click('#hm-login')
            page.fill('#au-email', EMAILS[ALICE]); page.fill('#au-pass', 'whatever123')
            be.hang = True
            page.click('#au-go')
            check('a hanging request ends with a message and a usable button', until(lambda: 'Taking long' in page.inner_text('#au-msg') and not page.is_disabled('#au-go'), 6), page.inner_text('#au-msg'))
            be.hang = False
            be.login = (400, {'code': 400, 'error_code': 'invalid_credentials', 'msg': 'Invalid login credentials'})
            page.click('#au-go')
            check('a wrong password says so', until(lambda: 'Email or password is wrong' in page.inner_text('#au-msg')), page.inner_text('#au-msg'))
            check('and Forgot password? sits next to the message', page.is_visible('#au-msg #au-msg-forgot'))
            page.click('#au-msg-forgot')
            check('it opens the reset form', page.inner_text('#au-h').lower() == 'reset your password', page.inner_text('#au-h'))
            page.click('#au-alt')
            page.fill('#au-email', EMAILS[ALICE]); page.fill('#au-pass', 'whatever123')
            be.login = (500, {'msg': 'boom'})
            page.click('#au-go')
            check('an unknown server error is a plain sentence', until(lambda: 'That did not work' in page.inner_text('#au-msg')) and 'boom' not in page.inner_text('#au-msg'), page.inner_text('#au-msg'))
        errs = session(pw, be, ALICE, s4)
        check('no page errors (sign-in problems)', not errs, errs)

        # ---- 5. Delete account: a real confirm, a short lock against a double-tap
        be = Fake(); seed(be)
        def s5(page):
            start_day(page)
            to_settings(page)
            page.dblclick('#acct-del')
            page.wait_for_selector('#acct-del-yes', state='attached')
            check('the confirm names a link to Full backup', page.is_visible('#acct-backup'))
            check('Delete everything is locked at first', page.is_disabled('#acct-del-yes'))
            page.evaluate("document.querySelector('#acct-del-yes').click()")
            page.wait_for_timeout(500)
            check('a double-tap does not delete', be.deleted == 0, be.deleted)
            page.click('#acct-backup')
            check('the link goes to Full backup', page.evaluate("document.activeElement.id") == 'ex-json')
            page.click('#acct-ask .confirm-keep')
            check('Keep my account closes it', not page.inner_text('#acct-ask').strip() and be.deleted == 0)
            page.click('#acct-del')
            page.wait_for_timeout(2300)
            check('after the lock it is ready', not page.is_disabled('#acct-del-yes'))
            no_prompt(page)
            page.click('#acct-del-yes')
            check('and then it deletes', until(lambda: be.deleted == 1), be.deleted)
        errs = session(pw, be, ALICE, s5)
        check('no page errors (delete)', not errs, errs)

        # ---- 6. an account of 1,500 documents loads completely (the fake pages like Supabase, so it ends)
        be = Fake(); seed(be, filler=1500)
        def s6(page):
            start_day(page)  # the training day sorts after the first 1,000 documents: it only shows when the second page came
            check('the day from the last page is there', page.is_visible('#f-bench_1-load'))
            gets = [r for r in be.requests if r[0] == 'GET' and r[1] == '/rest/v1/docs' and 'offset' in r[2]]
            check('the documents came in pages', any('offset=1000' in r[2] for r in gets), [r[2] for r in gets][:4])
        errs = session(pw, be, ALICE, s6)
        check('no page errors (big account)', not errs, errs)

        check('no outside requests', not EXTERNAL, EXTERNAL)
finally:
    server.terminate()
done()
