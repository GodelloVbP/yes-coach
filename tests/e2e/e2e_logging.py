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
    start_workout(page, button='text=Start Push day', settle=0)
    show_all(page)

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
        check('rest timer starts', until(lambda: not rest()['hidden'] and rest()['lab'].startswith('Rest · ') and rest()['t'] != '0:00'), rest())
        t0 = rest()['t']
        check('rest timer counts down', until(lambda: rest()['t'] != t0 and not rest()['hidden'], 5), (t0, rest()))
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
        page.wait_for_timeout(700)
        settled(page); page.reload()
        until(lambda: page.is_visible(RESUME) or page.is_visible('#f-bench_2-load'), 10)
        if page.is_visible(RESUME): page.click(RESUME)
        page.wait_for_selector('#f-bench_2-load', state='visible', timeout=10000)
        check('draft load is still there', page.input_value('#f-bench_2-load') == '47.5', page.input_value('#f-bench_2-load'))
        check('draft reps is still there', page.input_value('#f-bench_2-reps') == '6', page.input_value('#f-bench_2-reps'))
        check('draft is not a saved set', not stored_set(be, 'bench_2').get('done'))
    session_ok(pw, be, s3, 'draft')

    # ---- 4. nothing left the machine
    no_outside_requests()
    # ---- a day saved with the same exercise twice (heavy sets, then lighter ones): one card with all its sets, and every tick is kept
    be = Backend(); seed_root(be); seed_exercise(be, 'bench', 'Bench press'); seed_exercise(be, 'row', 'Row', 'Back')
    seed_template(be, 'push', 'Push day', [item('bench', 1, 3, '5 to 8', target='80', group='s1'), item('row', 2, 2, '10', group='s1'), item('bench', 3, 2, '8 to 12', target='60')])
    def twice(page):
        start_day(page)
        rows = page.locator('.set:has(input[id^="f-bench_"])')
        check('one card, with the sets of both', page.locator('.ex[data-ex=bench], .ex:has(#f-bench_1-load)').count() == 1 and rows.count() == 5 and page.locator('.set').count() == 7, (rows.count(), page.locator('.set').count()))
        check('every row has its number and a weight to start from', page.locator('.set input[id^="f-bench_"][id$="-load"]').evaluate_all('(l) => l.map((x) => x.id)') == ['f-bench_%d-load' % n for n in (1, 2, 3, 4, 5)] and all('80' in (rows.nth(i).inner_text() + rows.nth(i).locator('input').first.input_value() + (rows.nth(i).locator('input').first.get_attribute('placeholder') or '')) for i in range(5)))
        check('its tip says how the other sets were meant', 'After that 2 × 8 to 12, with 75% of the weight.' in (page.locator('.ex:has(#f-bench_1-load) .ex-how').text_content() or ''))
        for n, (load, reps) in enumerate([(80, 6)] * 3 + [(60, 10)] * 2): log_set(page, 'bench_%d' % (n + 1), load, reps)
        check('all five are saved', until(lambda: [(stored_set(be, 'bench_%d' % n).get('load'), stored_set(be, 'bench_%d' % n).get('reps')) for n in (1, 2, 3, 4, 5)] == [(80, 6)] * 3 + [(60, 10)] * 2), (doc(be, 'yc/sessions/' + TODAY) or {}).get('sets'))
        check('the plan itself is not touched', len(doc(be, 'yc/templates/push')['items']) == 3)
    session_ok(pw, be, twice, 'twice on one day', width=390)
done()
