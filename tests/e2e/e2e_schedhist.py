"""Schedule history (first entry, no duplicates), the missed-workout and long-break line on Today, a move into another week,
and the Consistency block in Progress (YC-02, YC-03, YC-08). The scheduling cases themselves are in tests/schedhist.test.mjs."""
from harness import *

T = datetime.date.today().weekday()
DOW = WEEKDAYS
def date_at(i): return days_ago(T - i)          # the date of weekday i (Mon 0) in this week
def monday_of(iso):
    d = datetime.date.fromisoformat(iso)
    return (d - datetime.timedelta(days=d.weekday())).isoformat()
MISSED = days_ago(2)
MISSED_DOW = DOW[(T - 2) % 7]

def base(be, **root):
    seed_root(be, **root)
    seed_exercise(be, 'bench', 'Bench press')

with browse() as pw:
    # 1. an account with a schedule and no history: one entry, dated today, and no second one when it is opened again
    be = Backend()
    base(be, schedule={'enabled': True, 'mode': 'fixed', 'week': {DOW[T]: 'push'}})
    seed_template(be, 'push', 'Push day', [item('bench')])
    def hist(): return root_data(be).get('sched_hist') or {}
    def s1(page):
        page.wait_for_selector('#btn-start', timeout=8000)
        check('the first use writes one entry, dated today', until(lambda: list(hist()) == [TODAY]), hist())
        e = hist().get(TODAY) or {}
        check('it holds the weekdays, nothing about exercises', e.get('mode') == 'fixed' and e.get('days') == [DOW[T]] and e.get('src') == 'initial' and e.get('week') == {DOW[T]: 'push'} and 'items' not in e and 'exercises' not in e, e)  # the training day's id per weekday, never its exercises
    session_ok(pw, be, s1, 'first use', width=390)
    def s1b(page):
        page.wait_for_selector('#btn-start', timeout=8000)
        page.wait_for_timeout(800)
        check('opened again: still one entry', list(hist()) == [TODAY], hist())
    session_ok(pw, be, s1b, 'opened again', width=390)

    # 2. a fixed week with a missed day: the line offers Move and Skip, and goes when one is used
    for how in ('move', 'skip'):
        be = Backend()
        base(be, sched_hist={days_ago(10): {'v': 1, 'mode': 'fixed', 'days': [MISSED_DOW], 'src': 'initial'}})
        seed_template(be, 'push', 'Push day', [item('bench')], weekday=MISSED_DOW)
        def wk(): return (doc(be, 'yc/weeks/' + monday_of(MISSED)) or {}).get('moves') or {}
        def s2(page, how=how):
            page.wait_for_selector('#catchup', timeout=8000)
            t = page.inner_text('#catchup')
            check('the line names the workout (' + how + ')', 'Push day was not completed on' in t, t)
            check('no entry was written by showing it', list(root_data(be).get('sched_hist') or {}) == [days_ago(10)], root_data(be).get('sched_hist'))
            if how == 'move':
                if LOOK2: page.click('#catchup-move'); page.click('.sheet [data-date="%s"]' % TODAY)
                else: page.select_option('#catchup-move', TODAY)
                check('Move writes the new date in the week it was planned in', until(lambda: wk().get('push') == TODAY), wk())
            else:
                page.click('#btn-catchup-skip')
                check('Skip writes the skip in the week it was planned in', until(lambda: wk().get('push') == 'skip'), wk())
            check('the line is gone once it is dealt with (' + how + ')', until(lambda: page.locator('#catchup').count() == 0))
            page.click('#toast button:has-text("Undo")')
            check('Undo brings it back (' + how + ')', until(lambda: 'push' not in wk() and page.locator('#catchup').count() == 1), wk())
        session_ok(pw, be, s2, 'missed ' + how, width=390)

    # 3. a rolling order carries a missed day forward by itself: nothing to ask
    be = Backend()
    base(be, schedule={'enabled': True, 'mode': 'rotation', 'days': list(DOW), 'rotation': ['a', 'b'], 'per_week': 7},
         sched_hist={days_ago(10): {'v': 1, 'mode': 'rotation', 'days': list(DOW), 'per': 7, 'src': 'initial'}})
    seed_template(be, 'a', 'Upper A', [item('bench')])
    seed_template(be, 'b', 'Lower A', [item('bench')], order=2, kind='Legs', focus='Legs')
    def s3(page):
        page.wait_for_selector('#btn-start', timeout=8000)
        page.wait_for_timeout(500)
        check('rotation: no missed-workout line', page.locator('#catchup').count() == 0)
    session_ok(pw, be, s3, 'rotation', width=390)

    # 4. a long break: a neutral line with Review schedule, and Not now hides it
    be = Backend()
    base(be)
    seed_template(be, 'push', 'Push day', [item('bench')], weekday=DOW[T])
    seed_session(be, days_ago(20), {'bench_%d' % n: work_set('bench', n) for n in (1, 2, 3)}, split='Push')
    def s4(page):
        page.wait_for_selector('#catchup', timeout=8000)
        t = page.inner_text('#catchup')
        check('the line says how long ago', 'Your last workout was 20 days ago.' in t, t)
        check('it offers the schedule', page.locator('#btn-review').count() == 1)
        page.click('#btn-break-hide')
        check('Not now hides it', until(lambda: page.locator('#catchup').count() == 0))
    session_ok(pw, be, s4, 'long break', width=390)

    # 5. a workout moved into another week shows there, and Remove there writes the skip in the week it was planned in
    be = Backend()
    base(be)
    seed_template(be, 'push', 'Push day', [item('bench')], weekday=DOW[T])
    FAR = days_ago(-9)
    def s5(page):
        on_week(page)
        day_move(page, TODAY, FAR)
        wk = lambda: (doc(be, 'yc/weeks/' + monday_of(TODAY)) or {}).get('moves') or {}
        check('the move is stored in the week it was planned in, with a date of another week', until(lambda: wk().get('push') == FAR), wk())
        check('it leaves this week', until(lambda: 'Push day' not in (page.locator('.wk-blk[data-date="%s"]' % TODAY).get_attribute('aria-label') or '')))
        for _ in range(3):
            if page.locator('.wk-blk[data-date="%s"]' % FAR).count(): break
            page.click('#wk-next')
        lab = page.locator('.wk-blk[data-date="%s"]' % FAR).get_attribute('aria-label') or ''
        check('and shows in the week it was moved to', 'Push day' in lab, lab)
        day_remove(page, FAR)
        check('Remove there skips it in the week it was planned in, not in the week shown', until(lambda: wk().get('push') == 'skip' and not (doc(be, 'yc/weeks/' + monday_of(FAR)) or {}).get('moves')), wk())
    session_ok(pw, be, s5, 'across weeks', width=390)

    # 5b. further ahead than the next two weeks: the other days of that week are offered too
    be = Backend()
    base(be)
    seed_template(be, 'push', 'Push day', [item('bench')], weekday=DOW[T])
    LATER, NEAR = days_ago(-21), days_ago(-22 if T < 6 else -20)
    def s5b(page):
        on_week(page)
        for _ in range(3): page.click('#wk-next')
        day_move(page, LATER, NEAR)
        check('a workout three weeks ahead moves to another day of its own week', until(lambda: 'Push day' in day_bar(page, NEAR).get_attribute('aria-label') and 'Push day' not in day_bar(page, LATER).get_attribute('aria-label')), day_bar(page, NEAR).get_attribute('aria-label'))
    session_ok(pw, be, s5b, 'weeks ahead', width=390)

    # 6. Consistency: four whole weeks of history, one missed and one partial workout
    CM = monday_of(TODAY)
    def day(wk, i): return (datetime.date.fromisoformat(CM) + datetime.timedelta(days=-7 * wk + i)).isoformat()
    week = {'Mon': 'push', 'Wed': 'push', 'Fri': 'push'}
    be = Backend()
    base(be, schedule={'enabled': True, 'mode': 'fixed', 'week': week}, sched_hist={day(4, 0): {'v': 1, 'mode': 'fixed', 'days': ['Mon', 'Wed', 'Fri'], 'src': 'initial'}})
    seed_template(be, 'push', 'Push day', [item('bench')])
    for wk_n in (4, 3, 2, 1):
        for i in (0, 2, 4):
            if (wk_n, i) == (3, 2): continue                      # missed
            if (wk_n, i) == (2, 4):                               # partial: 1 of 10 planned sets
                seed_session(be, day(wk_n, i), {'bench_1': work_set('bench', 1)}, split='Push', plan_sets=10)
            else:
                seed_session(be, day(wk_n, i), {'bench_%d' % n: work_set('bench', n) for n in (1, 2, 3)}, split='Push', plan_sets=3)
    def s6(page):
        page.wait_for_selector('#tab-progress', timeout=8000)
        open_tab(page, 'progress'); page.wait_for_selector('#p-tabs .seg-b' if LOOK2 else '#p-grid', state='attached'); prog_tab(page, 'days')
        page.wait_for_selector('#p-cons-sec:not([hidden])', timeout=8000)
        check('10 of 12', page.inner_text('#p-cons-sec .p-cons-n') == '10 of 12', page.inner_text('#p-cons-sec'))
        t = page.inner_text('#p-cons-sec')
        check('partial and missed are named, in the previous four weeks', '1 partial' in t and '1 missed' in t and 'Previous four weeks' in t, t)
    session_ok(pw, be, s6, 'consistency', width=390)

    # 6b. a short history: no block at all
    be = Backend()
    base(be, schedule={'enabled': True, 'mode': 'fixed', 'week': week}, sched_hist={day(2, 0): {'v': 1, 'mode': 'fixed', 'days': ['Mon', 'Wed', 'Fri'], 'src': 'initial'}})
    seed_template(be, 'push', 'Push day', [item('bench')])
    seed_session(be, day(1, 0), {'bench_1': work_set('bench', 1)}, split='Push', plan_sets=3)
    def s6b(page):
        page.wait_for_selector('#tab-progress', timeout=8000)
        open_tab(page, 'progress'); page.wait_for_selector('#p-tabs .seg-b' if LOOK2 else '#p-grid', state='attached'); prog_tab(page, 'days')
        # #take is empty (so not visible) once a history exists; wait for the loading text to be replaced, not for visibility
        page.wait_for_function("(() => { const t = document.querySelector('#take'); return !!t && !t.textContent.includes('Loading your progress'); })()", timeout=8000)
        check('the workout is drawn, so Progress has finished loading', until(lambda: page.locator('#p-tiles .p-tile').count() == 3))
        page.wait_for_timeout(500)
        check('two weeks of history: no Consistency block', page.locator('#p-cons-sec:not([hidden])').count() == 0)
    session_ok(pw, be, s6b, 'short history', width=390)

    # 6c. a replacement that was removed again is a skip, not a miss (Replace with writes the skip and the marker, Remove writes the add's skip)
    be = Backend()
    WED = day(3, 2)
    base(be, schedule={'enabled': True, 'mode': 'fixed', 'week': week},
         sched_hist={day(4, 0): {'v': 1, 'mode': 'fixed', 'days': ['Mon', 'Wed', 'Fri'], 'week': week, 'src': 'initial'}})
    seed_template(be, 'push', 'Push day', [item('bench')])
    seed_template(be, 'pull', 'Pull day', [item('bench')], order=2)
    for wk_n in (4, 3, 2, 1):
        for i in (0, 2, 4):
            if (wk_n, i) == (3, 2): continue
            seed_session(be, day(wk_n, i), {'bench_%d' % n: work_set('bench', n) for n in (1, 2, 3)}, split='Push', plan_sets=3)
    seed_doc(be, 'yc/weeks/' + monday_of(WED), {'moves': {'push@Wed': 'skip', 'repl:push@Wed': WED, 'add:pull:' + WED: 'skip'}, 'adds': {WED: ['pull']}})
    def s6c(page):
        page.wait_for_selector('#tab-progress', timeout=8000)
        open_tab(page, 'progress'); page.wait_for_selector('#p-tabs .seg-b' if LOOK2 else '#p-grid', state='attached'); prog_tab(page, 'days')
        page.wait_for_selector('#p-cons-sec:not([hidden])', timeout=8000)
        t = page.inner_text('#p-cons-sec')
        check('11 of 11, the removed replacement is skipped', page.inner_text('#p-cons-sec .p-cons-n') == '11 of 11' and '1 skipped' in t and 'missed' not in t, t)
    session_ok(pw, be, s6c, 'replacement removed', width=390)

    # 6d. a training day trained on a rest day does not cover a missed workout of another day (the entry names each weekday's day)
    be = Backend()
    week3 = {'Mon': 'push', 'Wed': 'pull', 'Fri': 'legs'}
    base(be, schedule={'enabled': True, 'mode': 'fixed', 'week': week3},
         sched_hist={day(4, 0): {'v': 1, 'mode': 'fixed', 'days': ['Mon', 'Wed', 'Fri'], 'week': week3, 'src': 'initial'}})
    for tid, nm, o in (('push', 'Push day', 1), ('pull', 'Pull day', 2), ('legs', 'Legs day', 3)): seed_template(be, tid, nm, [item('bench')], order=o)
    for wk_n in (4, 3, 2, 1):
        for i, tid in ((0, 'push'), (2, 'pull'), (4, 'legs')):
            if (wk_n, i) == (3, 0):                                # Monday's Push missed, Legs trained on the Tuesday instead
                seed_session(be, day(wk_n, 1), {'bench_%d' % n: work_set('bench', n) for n in (1, 2, 3)}, split='Legs', template='legs', plan_sets=3)
                continue
            seed_session(be, day(wk_n, i), {'bench_%d' % n: work_set('bench', n) for n in (1, 2, 3)}, split=tid.title(), template=tid, plan_sets=3)
    def s6d(page):
        page.wait_for_selector('#tab-progress', timeout=8000)
        open_tab(page, 'progress'); page.wait_for_selector('#p-tabs .seg-b' if LOOK2 else '#p-grid', state='attached'); prog_tab(page, 'days')
        page.wait_for_selector('#p-cons-sec:not([hidden])', timeout=8000)
        t = page.inner_text('#p-cons-sec')
        check('11 of 12, 1 missed: the Tuesday Legs does not cover Push', page.inner_text('#p-cons-sec .p-cons-n') == '11 of 12' and '1 missed' in t, t)
    session_ok(pw, be, s6d, 'rest-day makeup', width=390)

    # 8. a rolling workout moved into another week: Remove and Move there write in the week it was planned in, and a date that already
    #    holds a planned workout is not offered as a target (it would push that workout out of the order)
    be = Backend()
    base(be, schedule={'enabled': True, 'mode': 'rotation', 'days': [DOW[T]], 'rotation': ['a', 'b'], 'per_week': 1})
    seed_template(be, 'a', 'Upper A', [item('bench')])
    seed_template(be, 'b', 'Lower A', [item('bench')], order=2, kind='Legs', focus='Legs')
    NEXT, FREE = days_ago(-7), days_ago(-9)                       # the same weekday next week (planned) and a day that holds nothing
    def s8(page):
        on_week(page)
        sheet = day_open(page, TODAY)
        if LOOK2: sheet.locator('.wk-move').click()
        def offered(d):
            if LOOK2 and not page.locator('.sheet [data-date="%s"]' % d).count(): page.click('.sheet .mv-next')  # in the next month
            return page.locator(('.sheet .free[data-date="%s"]' if LOOK2 else '#wk-sheet .wk-mv >> nth=0 >> option[value="%s"]') % d).count()
        check('a day with a planned workout is not offered', offered(NEXT) == 0)
        check('a free day is', offered(FREE) == 1)
        if LOOK2: page.click('.sheet .icon-b')
        day_move(page, TODAY, FREE)
        wk = lambda ws: (doc(be, 'yc/weeks/' + ws) or {}).get('moves') or {}
        check('the move is written in the week it was planned in', until(lambda: any(v == FREE for v in wk(monday_of(TODAY)).values())), wk(monday_of(TODAY)))
        for _ in range(3):
            if page.locator('.wk-blk[data-date="%s"]' % FREE).count(): break
            page.click('#wk-next')
        day_remove(page, FREE)
        check('Remove there writes the skip in the source week and nothing in the week shown',
              until(lambda: 'skip' in wk(monday_of(TODAY)).values() and (monday_of(FREE) == monday_of(TODAY) or not wk(monday_of(FREE)))), (wk(monday_of(TODAY)), wk(monday_of(FREE))))
        check('and the workout is gone from the week it was moved to', until(lambda: 'Upper A' not in (page.locator('.wk-blk[data-date="%s"]' % FREE).get_attribute('aria-label') or '') and 'Lower A' not in (page.locator('.wk-blk[data-date="%s"]' % FREE).get_attribute('aria-label') or '')))
    session_ok(pw, be, s8, 'rolling pin', width=390)

    # 7. Dutch: the new lines translate
    be = Backend()
    base(be)
    seed_template(be, 'push', 'Push day', [item('bench')], weekday=DOW[T])
    seed_session(be, days_ago(20), {'bench_%d' % n: work_set('bench', n) for n in (1, 2, 3)}, split='Push')
    def s7(page):
        page.wait_for_selector('#catchup', timeout=8000)
        t = page.inner_text('#catchup')
        check('Dutch: the long-break line', 'dagen geleden' in t and 'Schema bekijken'.lower() in t.lower(), t)
    session_ok(pw, be, s7, 'dutch', width=390, lang='nl')
done()
