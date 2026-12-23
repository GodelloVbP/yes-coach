"""End-to-end check that nothing logged or changed gets lost on its way to the server: a slow first read, a server that is down for a moment, changes made
with no signal while another device or the connector changed the same thing, the app open twice, a workout deleted while a set is being sent, and a sign-in
that ended or was taken over by somebody else in the meantime."""
import json
from harness import *

HDR = {'access-control-allow-origin': '*', 'access-control-allow-headers': '*', 'access-control-allow-methods': '*', 'content-type': 'application/json'}
TOKEN = 'sb-qazvzhhoalkyyasakphs-auth-token'
STUB = "window.turnstile = { render(box, o) { window.__o = o; setTimeout(() => o.callback('T'), 20); return 1; }, reset() { setTimeout(() => window.__o.callback('T'), 20); } };"
# no signal for one page only: a context has one switch for all its pages
OFF = STUB + """Object.defineProperty(Navigator.prototype, 'onLine', { get: () => !window.__off });
(() => { const f = window.fetch; window.fetch = (...a) => (window.__off ? Promise.reject(new TypeError('Failed to fetch')) : f(...a)); })();"""

class Fake(Backend):
    """Switches for what goes wrong. fail: (status, code) for every write; hold: reads of all rows are answered with what was there when they were asked, but only
    when the test lets them go; cut: the line drops while something is sent, a delete does get through; ended: the sign-in was ended on another device; login: who signs in with the form."""
    fail, cut, hold, ended, login = None, False, None, False, ALICE
    def handle(self, route):
        r = route.request; path = r.url.split('?')[0].replace(SUPA, ''); m = r.method
        def out(status, body): route.fulfill(status=status, headers=HDR, body=json.dumps(body))
        if m == 'OPTIONS': return Backend.handle(self, route)
        write = path == '/rest/v1/rpc/yc_update' or (path == '/rest/v1/docs' and m in ('POST', 'PATCH', 'DELETE'))
        if self.cut and write and m != 'DELETE': self.requests.append((m, path, 'failed', None)); return route.abort('internetdisconnected')
        if self.fail and write:
            self.requests.append((m, path, 'failed', json.loads(r.post_data or 'null')))
            return out(self.fail[0], {'code': self.fail[1], 'message': 'not now', 'details': None, 'hint': None})
        if path.startswith('/rest/v1/docs') and 'select=path' in r.url and self.hold is not None:
            self.hold.append((route, json.dumps([{'path': d['path'], 'data': as_jsonb(d['data'])} for d in sorted(self.docs, key=lambda d: d['path'])]))); return
        if path == '/auth/v1/token':
            if 'refresh_token' in r.url and self.ended: return out(400, {'code': 400, 'error_code': 'refresh_token_not_found', 'msg': 'Invalid Refresh Token: Refresh Token Not Found'})
            self.ended = False
            return out(200, session_of(self.login))
        if path == '/auth/v1/logout': return route.fulfill(status=204, headers=HDR)
        if path.startswith('/rest/v1/') and write and not self.uid(r): self.requests.append((m, path, 'nobody', None)); return out(401, {'code': '42501', 'message': 'permission denied for table docs'})
        self.who = self.uid(r)
        if write: self.writers.append((self.who, json.loads(r.post_data or 'null')))
        return Backend.handle(self, route)
    def let_go(self):
        held, self.hold = self.hold, None
        for route, body in held: route.fulfill(status=200, headers=HDR, body=body)

def new(**root):
    be = Fake(); be.writers = []
    seed_root(be, **root); seed_exercise(be, 'bench', 'Bench press'); seed_exercise(be, 'row', 'Row', 'Back'); seed_template(be, 'push', 'Push day', [item('bench', 1, 3)], weekday=WEEKDAY)
    return be

def session_of(uid):
    return {'access_token': jwt(uid), 'token_type': 'bearer', 'expires_in': 3600, 'expires_at': 4102444800, 'refresh_token': 'r', 'user': {'id': uid, 'email': EMAILS[uid], 'aud': 'authenticated', 'role': 'authenticated'}}

def off(page, on=True): page.evaluate("(on) => { window.__off = on; window.dispatchEvent(new Event(on ? 'offline' : 'online')); }", on)
def waiting(page): return page.evaluate('window.YC_OUTBOX()')
def names(be): return sorted(e['name'] for e in food_entries(be))
def yesterday(be, name='Rice'): seed_food(be, days_ago(1), {'a': {'name': name, 'p': 7, 'c': 80, 'f': 1, 'kcal': 360, 'at': 2}})
def same_as_yesterday(page):
    page.click('#tab-food'); page.wait_for_selector('#fd-yday', state='visible'); page.click('#fd-yday'); page.wait_for_timeout(300)
def weigh(page, kg):
    page.click('#tab-progress'); prog_tab(page, 'body'); page.fill('#bw-kg', str(kg)); page.click('#bw-save'); page.wait_for_timeout(300)
def weight(be): return (doc(be, 'yc/body/' + TODAY) or {}).get('kg')
def rename(page, day, name):
    plan_workout(page, day); page.fill('#ed-name', name); page.keyboard.press('Tab'); page.wait_for_timeout(900)
def out_of_workout(page):
    """An open workout opens again by itself; the tabs are there after Back."""
    if until(lambda: page.is_visible('#sb-back'), 3): page.click('#sb-back')
def yes_to_leaving(page):
    page._impl_obj.remove_all_listeners('dialog'); page.asked = []
    page.on('dialog', lambda d: (page.asked.append(d.type), d.accept()))
def end_sign_in(page):
    """The token has run out and the server refuses a new one: the person signed out on another device."""
    page.evaluate("(k) => { const s = JSON.parse(localStorage.getItem(k)); s.expires_at = 1; localStorage.setItem(k, JSON.stringify(s)); }", TOKEN)

BOB = '22222222-2222-2222-2222-222222222222'
EMAILS[BOB] = 'bob@example.com'

with browse() as pw:
    # ---- a deletion on another device is not sent to this one: a window that stays open looks again when it is used
    be = new(); seed_session(be, days_ago(1), {'bench_1': work_set('bench', 1)}, label='Push day')
    def elsewhere(page):
        plan_page(page); block = '#wk-rows .wk-blk[data-date="%s"]' % days_ago(1)
        has = lambda: 'Done' in (page.get_attribute(block, 'aria-label') or '')
        if not page.locator(block).count(): page.click('#wk-prev')
        check('the workout of yesterday is in the week', until(has), page.get_attribute(block, 'aria-label'))
        be.docs = [d for d in be.docs if d['path'] != 'yc/sessions/' + days_ago(1)]
        page.evaluate("window.dispatchEvent(new Event('focus'))"); page.wait_for_timeout(500); check('read a moment ago: not again', has())
        page.evaluate("() => { const n = Date.now; Date.now = () => n() + 61000; window.dispatchEvent(new Event('focus')); }")
        check('used again a minute later: it is gone here too', until(lambda: not has()), page.get_attribute(block, 'aria-label'))
    session_ok(pw, be, elsewhere, 'deleted elsewhere', width=1000)

    # ---- 1. a known account signs in on a new phone and the first read takes longer than the app waits for it
    be = new(profile={'goal': 'muscle', 'weight_kg': 80}, settings={'weight_unit': 'lb'}, nutrition={'kcal': 2500, 'protein': 150}); be.hold = []
    def slow(page, log):
        page.click('#hm-login'); page.fill('#au-email', EMAILS[ALICE]); page.fill('#au-pass', 'password1'); page.click('#au-go')
        until(lambda: be.hold); page.wait_for_timeout(5600)
        check('slow first read: the app says it is loading, and asks no first questions', page.is_visible('#train-loading') and not page.is_visible('#intro'), page.inner_text('body')[:200])
        check('slow first read: nothing is written before it is answered', not be.writers, be.writers)
        be.let_go()
        check('slow first read: the plan is there once the answer comes', until(lambda: page.is_visible('#btn-start')))
        r = root_data(be)
        check('slow first read: profile, targets and settings are still on the server', r.get('profile', {}).get('weight_kg') == 80 and r.get('nutrition') and r['settings'].get('weight_unit') == 'lb', r)
    visitor(pw, slow, be=be)

    # ---- 2. the server cannot take a change for a moment (restart, time-out, full disk, too busy): it waits, and the bar says so
    be = new()
    def moment(page):
        for i, fail in enumerate([(503, 'PGRST002'), (500, '57014'), (500, '25006'), (429, 'over')]):
            be.fail = fail; weigh(page, 80 + i)
            check('%s %s: the change waits on the phone' % fail, until(lambda: waiting(page) >= 1) and weight(be) != 80 + i, waiting(page))
            page.evaluate('window.YC_FLUSH()')
            check('%s %s: the bar says it is not saved' % fail, until(lambda: page.is_visible('#savebar') and 'Changes not saved. Kept on this phone.' in page.inner_text('#savebar')), page.inner_text('#savebar'))
            be.fail = None; page.click('#save-retry')
            check('%s %s: Retry saves it and the bar goes' % fail, until(lambda: weight(be) == 80 + i and not waiting(page) and not page.is_visible('#savebar')), (weight(be), waiting(page)))
        # a real refusal does not hold up the rest, and is told
        off(page); weigh(page, 90); page.wait_for_timeout(300)
        be.fail = (500, '54000'); off(page, False)
        check('an account that is full: the change is dropped and the person is told', until(lambda: waiting(page) == 0 and 'could not be saved' in page.inner_text('#toast')), page.inner_text('#toast'))
        be.fail = None
    session_ok(pw, be, moment, 'server down for a moment', init=OFF)

    # ---- 3. the first food of the day, logged with no signal, while the connector logged breakfast
    be = new(); yesterday(be)
    def food(page):
        off(page); same_as_yesterday(page)
        check('food with no signal waits', waiting(page) == 1 and names(be) == [])
        seed_food(be, TODAY, {'c1': {'name': 'Oatmeal', 'at': 1, 'kcal': 300}})
        off(page, False)
        check('both are in the day afterwards', until(lambda: names(be) == ['Oatmeal', 'Rice']), names(be))
        check('and on screen', until(lambda: 'Oatmeal' in page.inner_text('#fd-list') and 'Rice' in page.inner_text('#fd-list')), page.inner_text('#fd-list'))
    session_ok(pw, be, food, 'first food', init=OFF)
    be = new(); yesterday(be)
    def food_new(page):
        same_as_yesterday(page)
        check('the first food of a day makes the day', until(lambda: names(be) == ['Rice']) and doc(be, 'yc/food/' + TODAY)['date'] == TODAY, doc(be, 'yc/food/' + TODAY))
    session_ok(pw, be, food_new, 'first food online')

    # ---- 4. every row is read again when the app comes to the front; that answer can be older than what was done meanwhile
    be = new(); yesterday(be)
    def older(page):
        start_workout(page, ready='#f-bench_1-load'); page.wait_for_timeout(600)
        be.hold = []; page.evaluate("document.dispatchEvent(new Event('visibilitychange'))"); until(lambda: be.hold)
        log_set(page, 'bench_1', 60, 8); until(lambda: stored_set(be, 'bench_1'))
        page.click('#sb-back'); same_as_yesterday(page); until(lambda: names(be) == ['Rice'])
        be.let_go(); page.wait_for_timeout(600)
        check('an older read does not take the food off the screen', 'Rice' in page.inner_text('#fd-list'), page.inner_text('#fd-list'))
        page.click('#tab-train'); page.click('#btn-continue'); page.wait_for_selector('#f-bench_2-load', state='visible')
        said = page.locator('.set:has(#f-bench_1-load) .set-tick').get_attribute('aria-label') or page.locator('.set:has(#f-bench_1-load) .set-tick').get_attribute('aria-pressed')
        check('nor the tick off the set', page.locator('.set:has(#f-bench_1-load) .set-tick').get_attribute('aria-pressed') == 'true', said)
    session_ok(pw, be, older, 'older read')

    # ---- 5. a training day changed with no signal, and on the laptop (or by Claude) too
    be = new()
    def late(page):
        off(page); rename(page, 'Push day', 'Chest day')
        check('the new name waits', waiting(page) >= 1)
        d = doc(be, 'yc/templates/push'); d['items'] = d['items'] + [item('row', 2, 4)]
        off(page, False)
        check('the name of the phone and the exercise of the laptop are both kept', until(lambda: doc(be, 'yc/templates/push')['name'] == 'Chest day' and [i['ex'] for i in doc(be, 'yc/templates/push')['items']] == ['bench', 'row']), doc(be, 'yc/templates/push'))
        check('and nothing is said about it', not page.is_visible('#toast') or 'another device' not in page.inner_text('#toast'))
        off(page); rename(page, 'Chest day', 'Bench day'); page.wait_for_timeout(200)
        doc(be, 'yc/templates/push')['name'] = 'Heavy day'
        off(page, False)
        check('the same thing changed on both: the one on the server stays', until(lambda: waiting(page) == 0) and doc(be, 'yc/templates/push')['name'] == 'Heavy day', doc(be, 'yc/templates/push')['name'])
        check('and the person is told', 'Heavy day was also changed on another device. That version is kept.' in page.inner_text('#toast'), page.inner_text('#toast'))
    session_ok(pw, be, late, 'late edit', init=OFF)

    # ---- 6. the app open twice on one device
    be = new()
    def twice(t1):
        ctx = t1.context
        def another():
            t = ctx.new_page(); skip_tour(t); t.goto(BASE); t.wait_for_selector('#v-train', state='visible'); t.wait_for_selector('#btn-start, #btn-continue, #f-bench_1-load', timeout=10000); return t
        t2 = another()
        start_workout(t1, ready='#f-bench_1-load'); off(t1); log_set(t1, 'bench_1', 60, 8); t1.wait_for_timeout(300)
        t2.click('#btn-start, #btn-continue'); t2.wait_for_selector('#f-bench_2-load', state='visible'); log_set(t2, 'bench_2', 60, 7)
        check('two tabs: the set of the tab with signal is saved', until(lambda: stored_set(be, 'bench_2')))
        t2.wait_for_timeout(300)
        kept = t2.evaluate("localStorage.getItem('yc-queue') || ''")
        check('two tabs: the set of the other one is still kept on the phone', 'bench_1' in kept and 'bench_2' not in kept, kept)
        t1.close(run_before_unload=False); t2.close(run_before_unload=False)
        t3 = another(); PAGE['p'] = t3
        check('two tabs: it is sent when the app opens again', until(lambda: stored_set(be, 'bench_1').get('reps') == 8), stored_set(be, 'bench_1'))
        check('and nothing is left behind', until(lambda: 'bench_1' not in t3.evaluate("localStorage.getItem('yc-queue') || ''")))
        # the older copy of a change in one tab does not come back over the correction made in the other
        out_of_workout(t3)
        off(t3); weigh(t3, 91.5); check('one tab waits with a weight', waiting(t3) >= 1)
        t4 = another(); PAGE['p'] = t4
        check('the other tab sends it', until(lambda: weight(be) == 91.5), weight(be))
        out_of_workout(t4); weigh(t4, 81.5); until(lambda: weight(be) == 81.5)
        off(t3, False); t3.evaluate("document.dispatchEvent(new Event('visibilitychange'))"); t4.wait_for_timeout(1200)
        check('the first tab does not send it again', weight(be) == 81.5 and waiting(t3) == 0, weight(be))
        PAGE['p'] = t1
    session_ok(pw, be, twice, 'open twice', init=OFF)

    # ---- 7. a workout deleted while a set of it is on its way
    be = new()
    def deleted(page):
        start_workout(page, ready='#f-bench_1-load'); log_set(page, 'bench_1', 60, 8); until(lambda: stored_set(be, 'bench_1')); page.wait_for_timeout(200)
        be.cut = True; log_set(page, 'bench_2', 60, 8)
        until(lambda: any(r[2] == 'failed' for r in be.requests), 3)  # it is tried once more about a second later, and the workout is deleted before that
        delete_workout(page)
        check('the workout is deleted', until(lambda: doc(be, 'yc/sessions/' + TODAY) is None), doc(be, 'yc/sessions/' + TODAY))
        page.wait_for_timeout(1500); be.cut = False
        page.evaluate("window.dispatchEvent(new Event('online'))"); page.wait_for_timeout(2500)
        check('and the set that was still on its way does not bring it back', doc(be, 'yc/sessions/' + TODAY) is None, doc(be, 'yc/sessions/' + TODAY))
    def delete_workout(page):
        page.click('#sb-more'); page.click('#m-delete'); page.wait_for_selector('#delete-day-go', state='visible'); page.click('#delete-day-go')
    session_ok(pw, be, deleted, 'deleted while sending')

    # ---- 8. signed out on another device while changes wait here
    be = new()
    def elsewhere(page):
        off(page); weigh(page, 77); n = waiting(page); check('a weight waits', n >= 1, n)
        be.ended = True; end_sign_in(page); off(page, False)
        check('signed out elsewhere: the bar says so', until(lambda: 'You were signed out. Sign in to save your changes' in page.inner_text('#savebar')), page.inner_text('#savebar'))
        weigh(page, 78); page.wait_for_timeout(600)
        check('changes made after that wait as well', waiting(page) > n and weight(be) is None, (waiting(page), weight(be)))
        check('and nothing is sent without a sign-in', not any(r[2] == 'nobody' for r in be.requests))
        page.click('#save-retry'); page.fill('#au-email', EMAILS[ALICE]); page.fill('#au-pass', 'password1'); page.click('#au-go')
        check('after signing in again they are saved', until(lambda: weight(be) == 78 and waiting(page) == 0), (weight(be), waiting(page)))
        check('and the bar is gone', until(lambda: not page.is_visible('#savebar')))
    session_ok(pw, be, elsewhere, 'signed out elsewhere', init=OFF)

    # ---- 9. somebody else signs in on the form that asks the first person to sign in again
    be = new(); be.login = BOB
    def other(page):
        yes_to_leaving(page)
        start_workout(page, ready='#f-bench_1-load'); page.wait_for_timeout(300)
        be.ended = True; end_sign_in(page); log_set(page, 'bench_1', 61, 11)
        check('the set waits and the bar asks to sign in', until(lambda: 'Sign in to save 1 set' in page.inner_text('#savebar')), page.inner_text('#savebar'))
        page.context.add_init_script("localStorage.setItem(%s, %s)" % (json.dumps(TOKEN), json.dumps(json.dumps(session_of(BOB)))))
        page.click('#save-retry'); page.fill('#au-email', EMAILS[BOB]); page.fill('#au-pass', 'password1')
        n = len(be.writers); page.click('#au-go'); page.wait_for_timeout(2500)
        check('nothing is asked, the page opens for the other person', not page.asked and page.evaluate("window.YC_API.uid()") == BOB, (page.asked, page.evaluate("window.YC_API.uid()")))
        check('the set is not written under their account', not any(w == BOB and 'bench_1' in json.dumps(b) for w, b in be.writers[n:]), be.writers[n:])
        kept = page.evaluate("localStorage.getItem('yc-queue') || ''")
        check('and waits for the first person', 'bench_1' in kept and ALICE in kept, kept)
        check('the open workout of the first person is not theirs', page.evaluate("localStorage.getItem('yc-active')") is None)
    session_ok(pw, be, other, 'somebody else signs in', init=STUB)

    # ---- 10. signing out with no signal, with a token that ran out
    be = new(settings={'weight_unit': 'lb'})
    def leave(page):
        yes_to_leaving(page)
        page.evaluate("localStorage.setItem('yc-active', JSON.stringify({ date: '%s', tpl: 'push' }))" % TODAY)
        page.context.add_init_script("if (sessionStorage.getItem('left')) localStorage.removeItem(%s);" % json.dumps(TOKEN))
        open_more(page); page.wait_for_selector('#acct-out', state='attached')
        off(page); end_sign_in(page); page.evaluate("sessionStorage.setItem('left', '1')")
        t0 = time.time(); page.evaluate("document.getElementById('acct-out').click()")
        check('no signal: signing out takes no half minute', until(lambda: page.evaluate("document.body.classList.contains('signed-out')") and page.evaluate("typeof window.YC_API.uid() !== 'string'"), 12) and time.time() - t0 < 10, time.time() - t0)
        check('the sign-in, the open workout and the copy of the data are gone from the phone', page.evaluate("(async () => !localStorage.getItem('yc-active') && !(await caches.has('yc-data')))()"))
    session_ok(pw, be, leave, 'sign out with no signal', init=OFF)

    # the same with the app open twice: the other tab does not stay open with everything in it
    be = new(); seed_session(be, days_ago(1), {'bench_1': work_set('bench', 1)}, label='Push day')
    def leave_twice(t1):
        t1.context.add_init_script("if (localStorage.getItem('left')) localStorage.removeItem('%s');" % TOKEN)  # the harness puts the sign-in back on every load
        t2 = t1.context.new_page(); skip_tour(t2); t2.goto(t1.url.split('#')[0]); t2.wait_for_selector('#v-train', state='visible'); t2.wait_for_timeout(800)
        open_more(t1); t1.wait_for_selector('#acct-out', state='attached'); off(t1); t1.evaluate("localStorage.setItem('left', '1')")
        t1.evaluate("document.getElementById('acct-out').click()")
        check('signed out in one tab with no signal: the other goes to the start page too', until(lambda: t2.evaluate("document.body.classList.contains('signed-out')")), t2.url)
        check('and has nothing of the log left', 'Bench press' not in t2.inner_text('body'), t2.inner_text('body')[:200])
    session_ok(pw, be, leave_twice, 'sign out with the app open twice', init=OFF)

    # ---- 11. a new workout never takes the id of a deleted one: the log would show the old workouts under the new name
    be = new(); seed_template(be, 'day-1', 'Leg day', [item('bench', 1, 3)], order=2); seed_session(be, days_ago(2), {'bench_1': work_set('bench', 1)}, template='day-1', label='Leg day')
    be.docs = [d for d in be.docs if d['path'] != 'yc/templates/day-1']
    def ids(page):
        plan_page(page, 'workouts')
        page.locator('button:visible', has_text='New workout').first.click(); page.wait_for_timeout(900)
        got = [d['path'].split('/')[-1] for d in docs_under(be, 'yc/templates/')]
        check('a new workout gets an id of its own', len(got) == 2 and 'day-1' not in got, got)
    session_ok(pw, be, ids, 'new workout')

    # ---- 12. two changes to one workout of the plan with no signal: both are there afterwards, and nobody says another device did it
    be = new(); seed_exercise(be, 'curl', 'Curl', 'Arms')
    def both(page):
        def add(name):
            if not page.is_visible('.pk-search:visible'): page.get_by_role('button', name='Add exercise').first.click(); page.wait_for_selector('.pk-search:visible')
            page.fill('.pk-search:visible', name); page.wait_for_timeout(300); page.locator('.pk-item:visible .pk-go').first.click(); page.wait_for_timeout(900)
        exs = lambda: [i['ex'] for i in doc(be, 'yc/templates/push')['items']]
        off(page); plan_workout(page, 'Push day'); add('Row'); add('Curl'); check('two changes wait', waiting(page) >= 2, waiting(page))
        off(page, False); check('both exercises are saved', until(lambda: waiting(page) == 0) and exs() == ['bench', 'row', 'curl'], exs())
        check('and no message about another device', 'another device' not in page.inner_text('#toast'), page.inner_text('#toast'))
    session_ok(pw, be, both, 'two changes with no signal', init=OFF)

    # ---- 13. a workout deleted with no signal, and Undo with no signal: the sets that still had to be sent are not lost
    be = new()
    def no_delete(page):
        keys = lambda: sorted(k for k, s in ((doc(be, 'yc/sessions/' + TODAY) or {}).get('sets') or {}).items() if s.get('done'))
        def away(): page.click('#sb-more'); page.click('#m-delete'); page.click('#delete-day-go')
        start_workout(page); log_set(page, 'bench_1', 60, 8); until(lambda: keys() == ['bench_1']); off(page); log_set(page, 'bench_2', 60, 7); page.wait_for_timeout(300)
        away(); check('no signal: it says the workout was not deleted', until(lambda: 'was not deleted' in page.inner_text('#toast')), page.inner_text('#toast'))
        off(page, False); check('and both sets are saved once there is signal', until(lambda: keys() == ['bench_1', 'bench_2'], 12), keys())
        page.click('#btn-continue') if page.is_visible('#btn-continue') else None; page.wait_for_selector('#session', state='visible')
        away(); until(lambda: doc(be, 'yc/sessions/' + TODAY) is None); off(page); page.click('#toast-undo'); page.wait_for_timeout(600)
        check('Undo with no signal: the workout is back on the phone', page.is_visible('#btn-continue') or page.is_visible('#session'), page.inner_text('main')[:200])
        off(page, False); check('and on the server once there is signal', until(lambda: keys() == ['bench_1', 'bench_2'], 12), keys())
    session_ok(pw, be, no_delete, 'delete with no signal', init=OFF)

    # ---- 14. a workout deleted, and another one the same day without a reload: it is saved under its own name
    be = new(); seed_exercise(be, 'squat', 'Squat', 'Legs'); seed_template(be, 'legs', 'Legs day', [item('squat', 1, 2)], order=2, kind='Legs', focus='')
    def after_delete(page):
        start_workout(page); log_set(page, 'bench_1', 60, 8); until(lambda: doc(be, 'yc/sessions/' + TODAY))
        page.click('#sb-more'); page.click('#m-delete'); page.click('#delete-day-go'); until(lambda: doc(be, 'yc/sessions/' + TODAY) is None)
        swap_today(page, 'Legs day'); until(lambda: 'LEGS DAY' in page.inner_text('#today-card').upper()); page.click('#btn-start'); page.wait_for_selector('#f-squat_1-load', state='visible'); log_set(page, 'squat_1', 100, 5)
        d = lambda: doc(be, 'yc/sessions/' + TODAY) or {}
        check('Legs day after a deleted Push day is Legs day in the log', until(lambda: 'squat_1' in (d().get('sets') or {})) and (d().get('template'), d().get('label')) == ('legs', 'Legs day'), (d().get('template'), d().get('label')))
    session_ok(pw, be, after_delete, 'another workout after a deleted one')

    # ---- 15. the storage of the phone is full: every waiting change is sent once, also the one that did not fit
    be = new()
    def full(page):
        settled(page); off(page); weigh(page, 80); check('a weight waits', waiting(page) > 0, waiting(page))
        page.evaluate("""() => { for (let n = 4000000; n >= 1; n = Math.floor(n / 2)) { try { localStorage.setItem('filler', (localStorage.getItem('filler') || '') + 'x'.repeat(n)); } catch (e) { /* full at this size */ } } }""")
        rename(page, 'Push day', 'Chest day'); was = len(be.writers); off(page, False)
        check('the name is saved too', until(lambda: doc(be, 'yc/templates/push')['name'] == 'Chest day'), doc(be, 'yc/templates/push')['name'])
        page.wait_for_timeout(1500); sent = [b for _, b in be.writers[was:] if 'body/' in json.dumps(b)]
        check('the weight went out once, and nothing waits any more', len(sent) == 1 and waiting(page) == 0 and weight(be) == 80, (len(sent), waiting(page), weight(be)))
    session_ok(pw, be, full, 'storage full', init=OFF)

    # ---- 16. a first read that takes long is not asked again while it is coming in
    be = new()
    def patient(page):
        be.hold = []; page.reload(); page.wait_for_timeout(26000)
        check('one read of all rows on its way after 26 seconds', len(be.hold) == 1, len(be.hold))
        be.let_go(); check('and its answer is used', until(lambda: page.is_visible('#btn-start') or page.is_visible('#today-card')))
    session_ok(pw, be, patient, 'slow first read')

    # ---- 17. a custom workout with nothing ticked, moved to yesterday with no signal: its old row goes later, and never takes in the workout done today
    def custom(page, name='Evening workout'):
        page.click('#btn-swap'); page.click('#swap-custom'); page.fill('#custom-name', name); page.click('#custom-go'); page.wait_for_selector('#note-general', state='attached'); add(page)
    def add(page, name='Bench press'):
        page.locator('#session button:visible', has_text='Add exercise').first.click(); page.fill('.pk-search:visible', name); page.wait_for_timeout(300); page.locator('.pk-item:visible .pk-go').first.click(); page.wait_for_selector('#f-bench_1-load', state='attached'); page.wait_for_timeout(300)
    def move(page, day): page.click('#sb-more'); page.click('#m-date'); page.fill('#sess-date', day); page.click('#sb-date-go'); page.wait_for_timeout(400)
    ses = lambda be: {d['path'].split('/')[-1]: d['data'] for d in docs_under(be, 'yc/sessions/')}
    done_sets = lambda d: {k: (s.get('load'), s.get('reps')) for k, s in (d.get('sets') or {}).items() if s.get('done')}
    for then in (False, True):
        be = new()
        def moved(page):
            custom(page); settled(page); off(page); move(page, days_ago(1)); page.wait_for_timeout(2000)
            if then: page.click('#sb-back'); page.click('#btn-start'); page.wait_for_selector('#f-bench_1-load', state='visible'); log_set(page, 'bench_1', 60, 8)
            off(page, False); label = lambda day: (ses(be).get(day) or {}).get('label')
            if then: check('moved with no signal, then the workout of today: that one is in the log under its own name', until(lambda: done_sets(ses(be).get(TODAY) or {}) == {'bench_1': (60, 8)}, 12) and label(TODAY) == 'Push day', ses(be))
            else: check('moved with no signal: once there is signal it is not on today any more', until(lambda: list(ses(be)) == [days_ago(1)], 12), list(ses(be)))
            check('and the custom workout is on yesterday', until(lambda: label(days_ago(1)) == 'Evening workout'), ses(be))
            check('nothing is left to clear up', until(lambda: page.evaluate("localStorage.getItem('yc-left')") is None, 25), page.evaluate("localStorage.getItem('yc-left')"))
        session_ok(pw, be, moved, 'moved with no signal' + (', then today' if then else ''), init=OFF)

    # ---- 18. Undo of a deleted custom workout on a line where nothing gets through, and then the app is closed
    be = new()
    def hang(page):
        custom(page); log_set(page, 'bench_1', 100, 5); log_set(page, 'bench_2', 100, 4); until(lambda: len(done_sets(ses(be).get(TODAY) or {})) == 2)
        page.click('#sb-more'); page.click('#m-delete'); page.click('#delete-day-go'); until(lambda: not ses(be)); page.wait_for_selector('#toast-undo', state='visible')
        page.evaluate("(() => { window.fetch = () => new Promise(() => {}); })()"); page.click('#toast-undo'); page.wait_for_timeout(500)
        again = page.context.new_page(); skip_tour(again); url = page.url.split('#')[0]; page.close(); PAGE['p'] = again; again.goto(url)
        check('it is all there after opening the app again', until(lambda: done_sets(ses(be).get(TODAY) or {}) == {'bench_1': (100, 5), 'bench_2': (100, 4)}, 12) and ses(be)[TODAY].get('label') == 'Evening workout', ses(be))
    session_ok(pw, be, hang, 'undo on a dead line')

    # ---- 19. a custom workout with ticked sets, put on yesterday by mistake and back: what was logged stays
    be = new()
    def there_and_back(page):
        custom(page); log_set(page, 'bench_1', 100, 5); log_set(page, 'bench_2', 100, 4); until(lambda: len(done_sets(ses(be).get(TODAY) or {})) == 2)
        move(page, days_ago(1)); add(page); log_set(page, 'bench_1', 60, 8); page.wait_for_timeout(300); page.locator('#s-bench_1 .set-tick, .set:has(#f-bench_1-load) .set-tick').first.click(); page.wait_for_timeout(900)
        check('nothing is ticked on yesterday', done_sets(ses(be).get(days_ago(1)) or {}) == {}, ses(be)); move(page, TODAY); settled(page)
        check('back on today: the logged sets are as they were', until(lambda: list(ses(be)) == [TODAY]) and done_sets(ses(be)[TODAY]) == {'bench_1': (100, 5), 'bench_2': (100, 4)}, ses(be))
    session_ok(pw, be, there_and_back, 'custom there and back')

    # ---- 20. the storage is full, the line comes back for one change and drops again, and the app is closed: what was stored is still sent later
    be = new(); seed_template(be, 'legs', 'Legs day', [item('row', 1, 2)], order=2, kind='Legs', focus='')
    def one_only(page):
        settled(page); off(page); weigh(page, 80); rename(page, 'Push day', 'Chest day')
        page.evaluate("""() => { for (let n = 4000000; n >= 1; n = Math.floor(n / 2)) { try { localStorage.setItem('filler', (localStorage.getItem('filler') || '') + 'x'.repeat(n)); } catch (e) { /* full at this size */ } } }""")
        rename(page, 'Legs day', 'Leg day at the other gym'); n = waiting(page)
        page.evaluate("(() => { const f = window.fetch; let n = 0; window.fetch = (u, o) => (!/get/i.test((o || {}).method || (u || {}).method || 'get') && n++ ? Promise.reject(new TypeError('Failed to fetch')) : f(u, o)); })()")
        off(page, False); check('some went out, not all', until(lambda: 0 < waiting(page) < n), (n, waiting(page)))
        page.evaluate("localStorage.removeItem('filler')"); yes_to_leaving(page); page.reload()
        check('the name that was stored on the phone is saved after opening the app again', until(lambda: doc(be, 'yc/templates/push')['name'] == 'Chest day', 12), doc(be, 'yc/templates/push')['name'])
    session_ok(pw, be, one_only, 'storage full and one change sent', init=OFF)

    # ---- 21. no signal from the start, a set, Delete (which cannot): it is saved later under its own name
    be = new()
    def never_sent(page):
        settled(page); off(page); page.click('#btn-start'); page.wait_for_selector('#f-bench_1-load', state='visible'); log_set(page, 'bench_1', 60, 8); page.wait_for_timeout(300)
        page.click('#sb-more'); page.click('#m-delete'); page.click('#delete-day-go'); until(lambda: 'was not deleted' in page.inner_text('#toast')); off(page, False)
        check('the name and the kind are there', until(lambda: done_sets(ses(be).get(TODAY) or {}) == {'bench_1': (60, 8)}, 12) and (ses(be)[TODAY].get('label'), ses(be)[TODAY].get('split')) == ('Push day', 'Chest'), ses(be))
    session_ok(pw, be, never_sent, 'never sent, not deleted', init=OFF)
done()
