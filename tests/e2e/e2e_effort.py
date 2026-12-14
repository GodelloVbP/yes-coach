"""The effort tap after the last set (only when every set reached the top of the reps) and the easier week: offered on the week view,
started with one tap, half the sets at the same weight, and left out of the next-weight rule."""
import re
from harness import *

def seed(be, root_extra=None, history=(), sets=3):
    seed_root(be, **(root_extra or {}))
    seed_exercise(be, 'bench', 'Bench press')
    seed_template(be, 'push', 'Push day', [item('bench', 1, sets, '8 to 12', days_ago(400))], weekday=WEEKDAY)
    for date, load, reps in history:
        seed_session(be, date, {'bench_%d' % (i + 1): work_set('bench', i + 1, reps, load) for i in range(sets)})

def only(page, who):
    def cfg(r):
        t = r.fetch().text()
        for k in ('easyWeekOnly', 'effortOnly'): t = re.sub(k + r": \[[^\]]*\]", '%s: [%s]' % (k, who), t, count=1)
        r.fulfill(status=200, content_type='application/javascript', body=t)
    page.route('**/config.js*', cfg)

def open_day(page):
    start_workout(page, button='text=Start Push day')

def tick_all(page, n, reps, start=1):
    for i in range(start, n + 1):
        page.fill('#f-bench_%d-reps' % i, str(reps))
        tk = page.locator('.set:has(#f-bench_%d-load) .set-tick' % i)
        tk.click(); page.wait_for_selector('.set:has(#f-bench_%d-load) .set-tick[aria-pressed=true]' % i)  # the set shows as done

ME = "'alice@example.com'"
with browse() as pw:
    # ---- 1. every set at the top of the range: asked, Hard is stored on the last set, and tapping again clears it
    be = Backend(); seed(be, history=[(days_ago(4), 60, 10)])
    def s1(page):
        only(page, ME); open_day(page)
        eff = page.locator('.ex-effort')
        check('not asked before the sets are done', eff.is_hidden())
        tick_all(page, 2, 12)
        check('not asked with a set to go', eff.is_hidden())
        tick_all(page, 3, 12, start=3)
        check('asked when every set reached 12', until(lambda: eff.is_visible()))
        page.click('.ex-effort button.eff:has-text("Hard")')
        check('Hard is stored as 0 in reserve on the last set', until(lambda: stored_set(be, 'bench_3').get('rir') == 0), stored_set(be, 'bench_3'))
        check('the other sets keep no effort', stored_set(be, 'bench_1').get('rir') is None)
        check('Hard shows as picked', page.locator('.ex-effort button.eff[aria-pressed="true"]').inner_text().strip().lower() == 'hard')
        page.click('.ex-effort button.eff:has-text("Hard")')
        check('a second tap clears it', until(lambda: stored_set(be, 'bench_3').get('rir', 'x') is None), stored_set(be, 'bench_3'))
        page.click('.ex-effort button.eff:has-text("Right")')
        check('Right is 1 in reserve', until(lambda: stored_set(be, 'bench_3').get('rir') == 1))
    session_ok(pw, be, s1, 'effort', width=390)

    # ---- 2. not asked when a set fell short, when the RIR column is on, or for someone not on the list
    for label, kw, reps, who in (('a set short of the top', {}, 11, ME), ('RIR column on', {'settings': {'show_rir': True}}, 12, ME), ('not on the list', {}, 12, "'bob@example.com'")):
        be = Backend(); seed(be, root_extra=kw, history=[(days_ago(4), 60, 10)])
        def s2(page, reps=reps, who=who, label=label):
            if who: only(page, who)
            open_day(page)
            tick_all(page, 3, reps)
            # the question would come on the repaint after the last tick: wait for that repaint (the stored set) before asserting it stays away
            check('last set stored first', until(lambda: stored_set(be, 'bench_3').get('done') is True), stored_set(be, 'bench_3'))
            check('not asked: ' + label, page.locator('.ex-effort').is_hidden())
        session_ok(pw, be, s2, '%s' % label, width=390)

    # ---- 3. six weeks of training: the week view offers an easier week; Start makes today half the sets at the same weight
    hist = [(days_ago(d), 60 + d // 7 * 0, 10) for d in range(2, 46, 3)]
    be = Backend(); seed(be, history=hist, sets=4)
    def s3(page):
        only(page, ME); page.goto(BASE); page.wait_for_selector('#wk-rows .wk-blk', timeout=8000)
        until(lambda: page.locator('#easy-card').is_visible(), 10)
        card = page.locator('#easy-card')
        check('the card is offered', card.is_visible() and 'easier week' in card.inner_text().lower(), card.inner_text() if card.count() else '')
        check('it says why', re.search(r'\d+ weeks of training without an easier week', card.inner_text()) is not None, card.inner_text())
        page.click('#easy-start')
        root = lambda: root_data(be)
        check('the week is stored, 7 days from today', until(lambda: (root().get('easy') or {}).get('from') == TODAY and root()['easy'].get('to') == days_ago(-6)), root().get('easy'))
        check('the card now says it is on', until(lambda: 'end the easier week' in page.locator('#easy-card').inner_text().lower()))
        page.click('text=Start Push day'); page.wait_for_selector('#f-bench_1-load', state='visible')
        n_rows = lambda: page.locator('[id^="f-bench_"][id$="-load"]').count()
        check('half the sets: 2 of 4', until(lambda: n_rows() == 2), n_rows())
        check('same weight as last time', until(lambda: page.input_value('#f-bench_1-load') == '60'), page.input_value('#f-bench_1-load'))
        check('the reason says easier week', 'Easier week' in page.locator('.ex-sug').first.text_content(), page.locator('.ex-sug').first.text_content())
    session_ok(pw, be, s3, 'easy week', width=390)

    # ---- 4. Not now hides it for two weeks; a fresh start of training has no offer
    be = Backend(); seed(be, history=hist, sets=4)
    def s4(page):
        only(page, ME); page.goto(BASE); page.wait_for_selector('#wk-rows .wk-blk', timeout=8000)
        page.wait_for_selector('#easy-skip', state='visible')
        page.click('#easy-skip')
        check('Not now hides it', until(lambda: page.locator('#easy-card').is_hidden()))
        root = root_data(be)
        check('and remembers the day', until(lambda: root_data(be).get('easy_skip') == TODAY))
    session_ok(pw, be, s4, 'not now', width=390)
    be = Backend(); seed(be, history=[(days_ago(3), 60, 10), (days_ago(6), 60, 10)])
    def s5(page):
        only(page, ME); page.goto(BASE); page.wait_for_selector('#wk-rows .wk-blk', timeout=8000)
        page.wait_for_load_state('networkidle')  # the offer is decided from the loaded history; absence can only be judged once it is in
        check('one week in: no offer', page.locator('#easy-card').is_hidden())
    session_ok(pw, be, s5, 'new', width=390)

    # ---- 5. after the easier week, its sessions do not count: the next weight comes from the week before
    be = Backend(); seed(be, root_extra={'easy': {'from': days_ago(7), 'to': days_ago(1)}}, history=[(days_ago(3), 50, 8), (days_ago(10), 60, 12)])
    def s6(page):
        only(page, ME); open_day(page)
        check('next weight from before the easier week: 60 + 2.5', page.input_value('#f-bench_1-load') == '62.5', page.input_value('#f-bench_1-load'))
    session_ok(pw, be, s6, 'after', width=390)
done()
