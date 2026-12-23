"""Warm-up sets: the button, the ramp, the rows in front, the last-time column, and the automatic option."""
from harness import *

BACK = days_ago(5)
def seed(be, load=100, auto=False):
    seed_root(be)
    seed_exercise(be, 'bench', 'Bench press', plates=True, **({'warmup': True} if auto else {}))
    seed_template(be, 'push', 'Push day', [item('bench')], weekday=WEEKDAY)
    seed_session(be, BACK, {'bench_%d' % n: work_set('bench', n, 8, load) for n in (1, 2, 3)})

def open_day(page):
    start_workout(page, button='text=Start Push day')

val = lambda page, k: (page.input_value('#f-bench_%s' % k))
warm_btn = lambda page: page.locator('.ex:not(.off) .ex-warm')

with browse() as pw:
    # ---- 1. the button and the ramp (100 kg last time, so 102.5 suggested)
    be = Backend(); seed(be)
    def s1(page):
        open_day(page)
        check('three working rows to begin with', page.locator('.set').count() == 3)
        check('the button is there', warm_btn(page).is_visible())
        warm_btn(page).click()
        check('one warm-up row is added', until(lambda: page.locator('.set').count() == 4), page.locator('.set').count())
        check('the warm-up: half the working weight for 8', (val(page, '1-load'), val(page, '1-reps')) == ('52.5', '8'), (val(page, '1-load'), val(page, '1-reps')))
        check('working sets follow with the suggested weight', [val(page, '2-load'), val(page, '2-reps'), val(page, '4-load')] == ['102.5', '8', '102.5'], (val(page, '2-load'), val(page, '2-reps')))
        check('the row in front is marked warm-up', page.locator('.set-n.warmup').count() == 1, page.locator('.set-n.warmup').count())
        check('generated values look like suggestions, not typing', page.locator('.set:has(#f-bench_1-load) .fld.edited').count() == 0 and page.locator('.set:has(#f-bench_1-load) .fld.sug').count() == 2)
        page.fill('#f-bench_1-load', '25')
        check('typing over one makes it yours', until(lambda: page.locator('#f-bench_1-load').evaluate('e => e.parentElement.classList.contains("edited")')) and page.locator('#f-bench_1-reps').evaluate('e => e.parentElement.classList.contains("sug")'))
        page.fill('#f-bench_1-load', '50')
        check('a warm-up row shows no last time', last_of(page, 'bench_1') == '–' or not page.locator('.set:has(#f-bench_1-load) .set-last').is_visible())
        check('the first working row shows last time\'s first set', '100' in page.locator('.set:has(#f-bench_2-load) .set-last').text_content(), page.locator('.set:has(#f-bench_2-load) .set-last').text_content())
        check('the button now takes it away', until(lambda: warm_btn(page).is_visible() and warm_btn(page).inner_text().strip().lower() == 'remove warm-up'), warm_btn(page).inner_text())
        tick(page, 'bench_1')
        check('a ticked warm-up is stored as a warm-up', until(lambda: stored_set(be, 'bench_1').get('kind') == 'warmup' and stored_set(be, 'bench_1').get('load') == 50), stored_set(be, 'bench_1'))
        tick(page, 'bench_2')
        check('with a working set done the button is gone', until(lambda: not warm_btn(page).is_visible()))
        check('a working set is stored as work', until(lambda: stored_set(be, 'bench_2').get('done') is True and stored_set(be, 'bench_2').get('kind') in (None, 'work')), stored_set(be, 'bench_2'))
    session_ok(pw, be, s1, 'ramp', width=390)

    # ---- 2. under 40 kg there is nothing to warm up for
    be = Backend(); seed(be, load=30)
    def s2(page):
        open_day(page)
        check('no button under 40 kg', not warm_btn(page).is_visible())
    session_ok(pw, be, s2, 'light', width=390)

    # ---- 3. after a working set is done, no button
    be = Backend(); seed(be)
    def s3(page):
        open_day(page)
        tick(page, 'bench_1')
        check('once a set is done the button is gone', until(lambda: not warm_btn(page).is_visible()))
    session_ok(pw, be, s3, 'after work', width=390)

    # ---- 4. automatic, once
    be = Backend(); seed(be, auto=True)
    def s4(page):
        open_day(page)
        check('the warm-up is there without a tap', page.locator('.set').count() == 4, page.locator('.set').count())
        page.reload()
        page.wait_for_selector('#f-bench_1-load', state='visible', timeout=10000) if page.is_visible('#f-bench_1-load') else None
        if page.is_visible('#resume-btn'): page.click('#resume-btn')
        page.wait_for_selector('#f-bench_1-load', state='visible', timeout=10000)
        check('a reload does not add it again', page.locator('.set').count() == 4, page.locator('.set').count())
    session_ok(pw, be, s4, 'auto', width=390)

    # ---- 5. on a big screen
    be = Backend(); seed(be)
    def s5(page):
        open_day(page)
        warm_btn(page).click()
        check('desktop: warm-up added', until(lambda: page.locator('.set').count() == 4))
    session_ok(pw, be, s5, 'desktop', width=1280)
    # ---- 6. taking the warm-up away again, and one row from the middle
    be = Backend(); seed(be)
    def s6(page):
        open_day(page)
        warm_btn(page).click()
        until(lambda: page.locator('.set').count() == 4)
        page.fill('#f-bench_2-load', '105')
        warm_btn(page).click()
        check('the warm-up row is gone, the working rows stay', until(lambda: page.locator('.set').count() == 3), page.locator('.set').count())
        check('what was typed in a working row moved up with it', val(page, '1-load') == '105' and val(page, '2-load') == '102.5', (val(page, '1-load'), val(page, '2-load')))
        check('no row is marked warm-up', page.locator('.set-n.warmup').count() == 0)
        check('the button adds it again', warm_btn(page).inner_text().strip().lower() == '+ warm-up', warm_btn(page).inner_text())
        page.click('#toast-undo')
        check('Undo brings the warm-up back', until(lambda: page.locator('.set').count() == 4 and val(page, '1-load') == '52.5' and val(page, '2-load') == '105'), (page.locator('.set').count(), val(page, '1-load')))
        # a done warm-up stays: the button goes
        tick(page, 'bench_1')
        until(lambda: stored_set(be, 'bench_1').get('done') is True)
        check('a done warm-up cannot be taken away with the button', until(lambda: not warm_btn(page).is_visible()))
        # one row from the middle, through the set menu
        page.fill('#f-bench_4-load', '110')
        page.locator('.set:has(#f-bench_3-load) .set-n').click()
        page.locator('.kmenu .kmenu-rm').click()
        check('a row in the middle can be removed', until(lambda: page.locator('.set').count() == 3 and val(page, '3-load') == '110'), (page.locator('.set').count(), val(page, '3-load')))
        tick(page, 'bench_3')
        until(lambda: stored_set(be, 'bench_3').get('done') is True)
        page.locator('.set:has(#f-bench_2-load) .set-n').click()
        page.locator('.kmenu .kmenu-rm').click()
        check('not while a ticked set comes after it', page.locator('.set').count() == 3 and 'untick' in page.locator('#toast-text').inner_text().lower(), page.locator('#toast-text').inner_text())
        page.locator('.set:has(#f-bench_3-load) .set-n').click()
        check('a ticked set has no remove in its menu', page.locator('.kmenu').count() == 1 and page.locator('.kmenu .kmenu-rm').count() == 0)
    session_ok(pw, be, s6, 'remove', width=390)

    # ---- 7. the second exercise for a body part needs no warm-up
    be = Backend(); seed(be)
    seed_exercise(be, 'incline', 'Incline press', 'Chest', 'kg', plates=True)
    next(d for d in be.docs if d['path'] == 'yc/templates/push')['data']['items'].append({'ex': 'incline', 'order': 2, 'sets': 3, 'reps': '8', 'target': '80', 'target_at': TODAY, 'rest_s': 90, 'note': None})
    def s7(page):
        open_day(page)
        check('the first chest exercise offers a warm-up', warm_btn(page).is_visible())
        check('the second chest exercise does not: the chest is warm', page.locator('.ex-warm').nth(1).evaluate('e => e.hidden'))
    session_ok(pw, be, s7, 'short ramp', width=1280)

    # ---- 8. a machine pin: one warm-up at half the pin, never turned into pounds
    def seed_pin(be, lb=False):
        seed_root(be, **({'settings': {'weight_unit': 'lb'}} if lb else {}))
        seed_exercise(be, 'pd', 'Lat pulldown', 'Back', 'stack', inc=2)
        seed_template(be, 'pull', 'Pull day', [item('pd', reps='10')], weekday=WEEKDAY)
        seed_session(be, BACK, {'pd_%d' % n: work_set('pd', n, 10, 59) for n in (1, 2, 3)})
    pval = lambda page, k: page.input_value('#f-pd_%s' % k)
    for lb in (False, True):
        be = Backend(); seed_pin(be, lb)
        def s8(page, lb=lb):
            start_workout(page, ex='pd', button='text=Start Pull day')
            check('pin%s: the button is there' % (' (lb)' if lb else ''), warm_btn(page).is_visible())
            first = float(pval(page, '1-load'))
            check('pin%s: the working pin is a pin, not pounds' % (' (lb)' if lb else ''), 55 <= first <= 65, first)
            warm_btn(page).click()
            check('pin%s: one warm-up row' % (' (lb)' if lb else ''), until(lambda: page.locator('.set').count() == 4), page.locator('.set').count())
            check('pin%s: half the pin, on a step of 2, for 8' % (' (lb)' if lb else ''), (pval(page, '1-load'), pval(page, '1-reps')) == ('30', '8'), (pval(page, '1-load'), pval(page, '1-reps')))
            tick(page, 'pd_1')
            check('pin%s: stored as a warm-up of 30' % (' (lb)' if lb else ''), until(lambda: stored_set(be, 'pd_1').get('kind') == 'warmup' and stored_set(be, 'pd_1').get('load') == 30), stored_set(be, 'pd_1'))
        session_ok(pw, be, s8, 'pin lb' if lb else 'pin', width=390)

    # ---- 9. weight per dumbbell: the floor counts both, the warm-up is per dumbbell
    def seed_db(be, load):
        seed_root(be)
        seed_exercise(be, 'dbp', 'Dumbbell press', 'Chest', 'kg', load_basis='per_side', inc=2)
        seed_template(be, 'push', 'Push day', [item('dbp')], weekday=WEEKDAY)
        seed_session(be, BACK, {'dbp_%d' % n: work_set('dbp', n, 8, load) for n in (1, 2, 3)})
    be = Backend(); seed_db(be, 24)
    def s9(page):
        start_workout(page, ex='dbp', button='text=Start Push day')
        check('24 kg dumbbells (48 in all) offer a warm-up', warm_btn(page).is_visible())
        warm_btn(page).click()
        check('per dumbbell: one warm-up row', until(lambda: page.locator('.set').count() == 4), page.locator('.set').count())
        w = float(page.input_value('#f-dbp_1-load')); work = float(page.input_value('#f-dbp_2-load'))
        check('per dumbbell: about half of one dumbbell', abs(w - work / 2) <= 1 and w % 2 == 0, (w, work))
    session_ok(pw, be, s9, 'per side', width=390)
    be = Backend(); seed_db(be, 16)
    def s10(page):
        start_workout(page, ex='dbp', button='text=Start Push day')
        check('16 kg dumbbells (32 in all): no warm-up', not warm_btn(page).is_visible())
    session_ok(pw, be, s10, 'per side light', width=390)
    no_outside_requests()
done()
