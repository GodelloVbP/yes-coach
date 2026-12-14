"""End-to-end check of logging a workout: tick, untick, correct a done set, a save that fails and is retried, and a draft that survives a reload."""
from harness import *

class Flaky(Backend):
    """A backend whose session writes can be switched off, like a phone that lost signal."""
    down = False
    def handle(self, route):
        path = route.request.url.split('?')[0]
        # no signal blocks every write: updating a day that exists, and creating a new one
        if self.down and (path.endswith('/rest/v1/rpc/yc_update') or (path.endswith('/rest/v1/docs') and route.request.method in ('POST', 'PATCH'))): return route.abort('internetdisconnected')
        return Backend.handle(self, route)

def seed(be, sets=3):
    seed_root(be)
    seed_exercise(be, 'bench', 'Bench press')
    seed_exercise(be, 'row', 'Row', 'Back')
    seed_template(be, 'push', 'Push day', [item('bench', 1, sets), item('row', 2, 2, '10')])

def start_day(page):
    page.wait_for_selector('text=Start Push day', timeout=8000)
    page.click('text=Start Push day')
    page.wait_for_selector('#f-bench_1-load', state='visible')

with browse() as pw:
    # ---- 1. tick, untick, correct
    be = Flaky(); seed(be)
    def s1(page):
        start_day(page)
        check('three bench rows and two row rows', page.locator('.set').count() == 5, page.locator('.set').count())
        page.fill('#f-bench_1-load', '60'); page.fill('#f-bench_1-reps', '8')
        check('not ticked yet', page.get_attribute('.set:has(#f-bench_1-load) .set-tick', 'aria-pressed') == 'false')
        tick(page, 'bench_1')
        check('tick is saved as done with the typed values', until(lambda: stored_set(be, 'bench_1').get('done') is True and stored_set(be, 'bench_1').get('load') == 60 and stored_set(be, 'bench_1').get('reps') == 8), stored_set(be, 'bench_1'))
        check('tick shows pressed', page.get_attribute('.set:has(#f-bench_1-load) .set-tick', 'aria-pressed') == 'true')
        # Read textContent, not innerText: .lab is text-transform: uppercase, so innerText of a drawn bar says "REST" and never matches 'Rest'. The old
        # check only passed while the bar was display:none (body.typing, for 450 ms after the reps field lost focus), where innerText falls back to
        # textContent. On a slow machine the first poll came after that window.
        rest = lambda: page.evaluate("() => { const b = document.querySelector('#restbar'); return { hidden: b.hidden, lab: b.querySelector('#rest-lab').textContent, t: b.querySelector('#rest-t').textContent }; }")
        # one snapshot per poll: three separate reads could mix two moments of the 250 ms repaint
        def rest_running():
            r = rest()
            return r if not r['hidden'] and r['lab'].startswith('Rest · ') and r['t'] != '0:00' else None
        check('rest timer starts', until(lambda: rest_running() is not None, 15), rest())
        t0 = (rest_running() or rest())['t']
        check('rest timer counts down', until(lambda: (lambda r: r['t'] != t0 and not r['hidden'])(rest()), 8), (t0, rest()))
        tick(page, 'bench_1')
        check('untick keeps the values and drops done', until(lambda: stored_set(be, 'bench_1').get('done') is False and stored_set(be, 'bench_1').get('load') == 60), stored_set(be, 'bench_1'))
        tick(page, 'bench_1')
        until(lambda: stored_set(be, 'bench_1').get('done') is True)
        page.fill('#f-bench_1-load', '62.5')
        check('correcting a done set rewrites its load', until(lambda: stored_set(be, 'bench_1').get('load') == 62.5 and stored_set(be, 'bench_1').get('done') is True, 8), stored_set(be, 'bench_1'))
        page.fill('#f-bench_2-reps', '7'); page.fill('#f-bench_2-load', '62.5'); tick(page, 'bench_2')
        check('second set saved with its own key', until(lambda: stored_set(be, 'bench_2').get('reps') == 7), stored_set(be, 'bench_2'))
        check('both sets counted', page.locator('.set-tick[aria-pressed=true]').count() == 2)
    session_ok(pw, be, s1, 'tick')

    # ---- 2. the save fails, the screen keeps working, the set lands when the connection returns
    be = Flaky(); seed(be)
    def s2(page):
        start_day(page)
        be.down = True
        page.fill('#f-bench_1-load', '55'); page.fill('#f-bench_1-reps', '9')
        tick(page, 'bench_1')
        check('screen shows the set as done while offline', until(lambda: page.get_attribute('.set:has(#f-bench_1-load) .set-tick', 'aria-pressed') == 'true'))
        check('nothing reached the server yet', not stored_set(be, 'bench_1'))
        be.down = False
        check('the queued set is saved once the connection is back', until(lambda: stored_set(be, 'bench_1').get('done') is True and stored_set(be, 'bench_1').get('load') == 55, 25), stored_set(be, 'bench_1'))
    session_ok(pw, be, s2, 'offline')

    # ---- 3. a typed value that was not ticked survives a reload
    be = Flaky(); seed(be)
    def s3(page):
        start_day(page)
        page.fill('#f-bench_2-reps', '6'); page.fill('#f-bench_2-load', '47.5')
        # the draft lives in this device's storage (key ends in yc-drafts); wait for it to be written instead of sleeping
        in_store = lambda: page.evaluate("() => Object.keys(localStorage).some((k) => k.includes('yc-drafts') && localStorage.getItem(k).includes('47.5'))")
        check('the draft reached device storage', until(in_store, 10))
        check('nothing left unsent before the reload', settled(page))  # the same condition the browser's leave prompt uses
        page.reload()
        until(lambda: page.is_visible('#resume-btn') or page.is_visible('#f-bench_2-load'), 10)
        if page.is_visible('#resume-btn'): page.click('#resume-btn')
        page.wait_for_selector('#f-bench_2-load', state='visible', timeout=10000)
        check('draft load is still there', page.input_value('#f-bench_2-load') == '47.5', page.input_value('#f-bench_2-load'))
        check('draft reps is still there', page.input_value('#f-bench_2-reps') == '6', page.input_value('#f-bench_2-reps'))
        check('draft is not a saved set', not stored_set(be, 'bench_2').get('done'))
    session_ok(pw, be, s3, 'draft')

    # ---- 4. nothing left the machine
    no_outside_requests()
done()
