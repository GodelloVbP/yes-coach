"""Train and the workout card in the new look: today's workout stands on top, with Replace, Move and Remove right under it; yesterday's
workout closes by itself; Move opens the coloured month; machines say kg when what was logged is a weight; the card has two short rows and
the reading is under How to do it. And the rolling order: no two leg days in a row, and a moved workout has had its turn."""
from harness import *

NOW = '2026-12-23T10:14:00'  # a Wednesday
NAMES = {'ua': ('Upper A', 'Other'), 'la': ('Legs A', 'Legs'), 'ub': ('Upper B', 'Other'), 'lb': ('Legs B', 'Legs'), 'bb': ('Back B and arms', 'Pull')}
ALL = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
CUE = 'Elbows down toward your hips.'

def seed(be, log, weeks=None, per=5):
    seed_root(be, schedule={'enabled': True, 'mode': 'rotation', 'days': ALL, 'per_week': per, 'rotation': list(NAMES)})
    seed_exercise(be, 'lat', 'Lat pulldown', 'Back', unit='stack', library_id='l10'); seed_exercise(be, 'fly', 'Cable rear delt fly', 'Shoulders', unit='stack'); seed_exercise(be, 'row', 'Barbell row', 'Back')
    lat = item('lat', 1, 3); lat['note'] = CUE
    for i, (k, (n, kind)) in enumerate(NAMES.items()): seed_template(be, k, n, [item('row', 1, 3)], order=i, kind=kind, focus='')
    seed_template(be, 'pull', 'Pull', [lat, item('fly', 2, 3)], order=9, kind='Pull', focus='')
    for d, t in log: seed_session(be, d, {'row_1': work_set('row', 1, 8, 50)}, template=t, finished_at=5, started_at=1)
    for ws, x in (weeks or {}).items(): seed_doc(be, 'yc/weeks/' + ws, dict({'week': ws, 'moves': {}, 'adds': {}, 'quiet': []}, **x))

MIXED = [('2026-12-11', 'la'), ('2026-12-13', 'ua'), ('2026-12-14', 'ub'), ('2026-12-22', 'ua')]  # trained out of turn: Legs A and Legs B wait longest
STEADY = [('2026-12-15', 'la'), ('2026-12-17', 'ub'), ('2026-12-19', 'lb'), ('2026-12-20', 'bb'), ('2026-12-22', 'ua')]

def weeks_ahead(page, n):
    out = {}; on_week(page)
    for i in range(n): out.update(week_names(page)); page.click('#wk-next'); page.wait_for_timeout(80)
    return out

with browse() as pw:
    # ---- the rolling order
    be = Backend(); seed(be, MIXED)
    def legs(page):
        w = weeks_ahead(page, 4); ds = sorted(w)
        twice = [d for d, e in zip(ds, ds[1:]) if 'Legs' in w[d] and 'Legs' in w[e]]
        check('trained out of turn: still no two leg days in a row, for four weeks', not twice and sum('Legs' in x for x in w.values()) >= 6, [(d, w[d]) for d in ds])
    session_ok(pw, be, legs, 'legs', width=390, clock=NOW)
    be = Backend(); seed(be, [('2026-12-09', 'ua'), ('2026-12-10', 'ub'), ('2026-12-19', 'bb'), ('2026-12-20', 'la'), ('2026-12-22', 'lb')])
    def upper(page):
        w = weeks_ahead(page, 4); ds = sorted(w)
        check('nor two upper days, when both waited longest', not [d for d, e in zip(ds, ds[1:]) if w[d][:5] == w[e][:5] and w[d][:5] in ('Upper', 'Legs ')] and sum('Upper' in x for x in w.values()) >= 6, [(d, w[d]) for d in ds])
    session_ok(pw, be, upper, 'upper', width=390, clock=NOW)

    be = Backend(); seed(be, STEADY, {'2026-12-21': {'moves': {'la@2026-12-23': '2026-12-29'}}})
    def moved(page):
        w = weeks_ahead(page, 2)
        check('Legs A moved to Tuesday: tomorrow is for the next one', w['2026-12-24'] == 'Upper B' and w['2026-12-29'] == 'Legs A' and [d for d in w if w[d] == 'Legs A'] == ['2026-12-29'], w)
    session_ok(pw, be, moved, 'moved', width=390, clock=NOW)
    def later(page):
        w = weeks_ahead(page, 1); check('and it is still there once that week has come', w['2026-12-29'] == 'Legs A', w)
    session_ok(pw, be, later, 'moved, that week', width=390, clock='2026-12-28T10:00:00')

    if LOOK2:
        # ---- Train: today on top, whatever was open yesterday
        be = Backend(); seed(be, MIXED[:-1], {'2026-12-21': {'moves': {}, 'adds': {}}}, per=1)
        done_at = 1798020000000 - 86400000
        seed_session(be, '2026-12-22', {'row_%d' % n: work_set('row', n, 8, 50, at=done_at, ticked_at=done_at) for n in (1, 2, 3)}, template='ua', started_at=done_at - 3600000)
        OPEN = "if (!localStorage.getItem('t-once')) { localStorage.setItem('t-once', '1'); localStorage.setItem('yc-active', JSON.stringify({ date: '2026-12-22', tpl: 'ua', sid: '2026-12-22' })); }"
        def train(page):
            page.wait_for_selector('#today-card .t-head', timeout=8000)
            check("yesterday's workout, never finished, is not asked about", page.is_hidden('#resume') and page.is_hidden('#session'))
            check('it is closed in the log, at its last set', until(lambda: (doc(be, 'yc/sessions/2026-12-22') or {}).get('finished_at') == done_at), doc(be, 'yc/sessions/2026-12-22'))
            page.click('#btn-anyway'); pick_slab(page, 'Pull'); page.wait_for_selector('#btn-start')
            until(lambda: page.is_visible('#toast'))
            y = page.evaluate("Object.fromEntries(['.appbar, #appbar', '#today-card', '#toast', '#today-more .wk-move', '#today-more .lifts'].map((s) => [s, document.querySelector(s).getBoundingClientRect().top]))")
            check('Pull with Start is the first thing on the page; the message, the buttons and the list come under it', list(y.values()) == sorted(y.values()), y)
            # Move: the month in colour
            page.click('#today-more .wk-move'); page.wait_for_selector('.sheet.move')
            check('Move shows the month, with the planned workouts in their colours', page.locator('.sheet .mo-blk').count() == 31 and page.locator('.sheet .mo-blk[data-k]:not(:disabled)').count() >= 1 and page.locator('.sheet .mo-key span').count() >= 2)
            check('days that are over cannot be chosen', page.locator('.sheet [data-date="2026-12-20"]').is_disabled() and page.locator('.sheet .mv-prev').is_disabled())
            page.click('.sheet .mv-next'); check('the next month is one tap away', page.locator('.sheet [data-date="2027-01-15"]').count() == 1); page.click('.sheet .mv-prev')
            page.click('.sheet [data-date="2026-12-26"]')
            check('a tap moves it', until(lambda: 'Pull is on Sat 26 Dec' in page.inner_text('#toast-text')) and page.locator('#btn-anyway').count() == 1, page.inner_text('#toast-text'))
            page.click('#toast-undo'); page.wait_for_selector('#btn-start')
            # Remove, also when it was opened already
            page.click('#btn-start'); page.wait_for_selector('.set.now'); page.click('#sb-back'); page.wait_for_selector('#today-more .wk-remove')
            check('a workout you put there says Remove', page.inner_text('#today-more .wk-remove').strip().lower() == 'remove')
            page.click('#today-more .wk-remove')
            check('Remove takes it off today', until(lambda: page.locator('#btn-anyway').count() == 1) and 'Pull is off' in page.inner_text('#toast-text'), page.inner_text('#pickday'))
            page.click('#tab-progress'); check('and nothing is left open', page.is_hidden('#resume')); page.click('#tab-train')
            # looking back at a workout does not open it again
            page.click('#today-last'); page.wait_for_selector('#session', state='visible'); page.click('#sb-back'); page.click('#tab-plan')
            check('looking back at a workout leaves no bar behind', page.is_hidden('#resume'))
        session_ok(pw, be, train, 'train', width=390, clock=NOW, init=OPEN)

        be = Backend(); seed(be, STEADY)
        def taken(page):
            on_week(page); day_open(page, '2026-12-24').locator('.wk-move').click()
            check('a workout from the plan says Skip', page.inner_text('#wk-sheet .wk-remove').strip().lower() == 'skip')
            page.locator('.sheet .taken').first.click()
            check('a day that has a workout says which', 'already has' in page.inner_text('.mv-say') and page.locator('.sheet.move').count() == 1, page.inner_text('.mv-say'))
        session_ok(pw, be, taken, 'taken', width=390, clock=NOW)

        # ---- kg on machines, and the card
        be = Backend(); seed(be, MIXED, {'2026-12-21': {'adds': {'2026-12-23': ['pull']}}}, per=1)
        seed_session(be, '2026-12-16', {'lat_1': work_set('lat', 1, 8, 61.3, unit='stack'), 'lat_2': work_set('lat', 2, 6, 59, unit='stack'), 'fly_1': work_set('fly', 1, 15, 9, unit='stack')}, template='pull', finished_at=5, started_at=1)
        seed_doc(be, 'yc/notes/n1', {'text': 'Fourth set felt light', 'date': '2026-12-16', 'about': 'lat', 'created_at': 1, 'kind': 'note'})
        def card(page):
            u = lambda k: doc(be, 'yc/exercises/' + k).get('unit')
            check('weights logged as pin: every machine says kg', until(lambda: (u('lat'), u('fly')) == ('kg', 'kg')), (u('lat'), u('fly')))
            check('what was logged is not rewritten', doc(be, 'yc/sessions/2026-12-16')['sets']['lat_1'].get('unit') == 'stack')
            page.click('#btn-start'); page.wait_for_selector('.set.now'); c = page.locator('.ex:not(.off)')
            top = c.locator('.ex-brief').inner_text()
            check('last time still counts, in kg', '61.3 kg × 8, 59 kg × 6' in top and '16 Dec' in top, top)
            check('the top is two rows: no cue, no old note', c.locator('.ex-brief .eb-row:visible').count() == 2 and CUE not in top)
            y = lambda s: c.locator(s).first.bounding_box()['y']
            check('the old note comes after the sets', y('.ex-lastnote') > y('.ex-actions'))
            turn = lambda: page.evaluate("getComputedStyle(document.querySelector('.ex:not(.off) .ex-how summary .ico')).transform")
            shut = turn(); check('How to do it has an arrow down', shut == 'none' and c.locator('.ex-how summary .ico').is_visible(), shut)
            c.locator('.ex-how summary').click(); page.wait_for_timeout(350)
            check('and it points up once it is open', turn().startswith('matrix(-1'), turn())
            how = c.locator('.ex-how .how-in').inner_text()
            check('it has the video, the tip, the steps and the muscles', all(x in how.lower() for x in ('play video', 'tip', CUE.lower(), 'steps', 'muscles')) and c.locator('.how-steps li').count() >= 2, how)
        session_ok(pw, be, card, 'card', width=390, clock=NOW)

        be = Backend(); seed(be, MIXED, {'2026-12-21': {'adds': {'2026-12-23': ['pull']}}}, per=1)
        seed_session(be, '2026-12-16', {'lat_1': work_set('lat', 1, 8, 7, unit='stack')}, template='pull', finished_at=5, started_at=1)
        def pins(page):
            page.click('#btn-start'); page.wait_for_selector('.set.now'); page.wait_for_timeout(1200); c = page.locator('.ex:not(.off)')
            check('small whole numbers can be pins: left as they are', doc(be, 'yc/exercises/lat').get('unit') == 'stack' and '7 pin' in c.locator('.ex-brief').inner_text())
            c.locator('.set.now .set-tick').click(); page.wait_for_timeout(200); c.locator('.set.now .pf-kg').click()
            s = lambda: (doc(be, 'yc/exercises/lat').get('unit'), ((doc(be, 'yc/sessions/2026-12-23') or {}).get('sets') or {}).get('lat_1', {}).get('unit'))
            check('Use kg at the number switches it, also with a set ticked', until(lambda: s() == ('kg', 'kg:total')), s())
            page.click('#toast-undo'); check('Undo puts it back', until(lambda: s() == ('stack', 'stack')), s())
        session_ok(pw, be, pins, 'pins', width=390, clock=NOW)

        # ---- the names of the exercise before and the next one stand beside the one you are at, whole
        LONG = ['Warm-up cardio', 'Incline dumbbell press', 'Barbell row', 'Single-arm dumbbell lateral raise', 'Dumbbell preacher curl', 'Triceps pushdown']
        SEEN = """() => { const r = document.querySelector('#sess-chips .chips').getBoundingClientRect();
          return [...document.querySelectorAll('#sess-chips .fchip')].filter((c) => { const b = c.getBoundingClientRect(); return b.left >= r.left && b.right <= r.right + 1; })
            .map((c) => { const t = c.firstChild; return t.textContent + (t.scrollHeight > t.clientHeight + 1 || t.scrollWidth > t.clientWidth + 1 || t.clientHeight < 10 ? ' (cut)' : '') + (c.getAttribute('aria-current') === 'true' ? ' *' : ''); }); }"""
        def six(week):
            be = Backend(); seed_root(be, schedule={'enabled': True, 'mode': 'fixed', 'week': week})
            for k, n in enumerate(LONG): seed_exercise(be, 'x%d' % k, n, 'Back')
            seed_template(be, 'ua', 'Upper A', [item('x%d' % k, k + 1, 1) for k in range(6)], order=1, kind='Other', focus='')
            return be
        def strip(page):
            page.click('#btn-start'); page.wait_for_selector('.ex:not(.off) .set.now'); page.wait_for_timeout(200)
            check('the first exercise, and what comes after it', page.evaluate(SEEN) == [LONG[0] + ' *', LONG[1], LONG[2]], page.evaluate(SEEN))
            for k in (1, 2, 3, 4): page.click('#focus-next')
            check('in the middle of the workout: before, now, next', until(lambda: page.evaluate(SEEN) == [LONG[3], LONG[4] + ' *', LONG[5]]), page.evaluate(SEEN))
            page.locator('.fchip').nth(3).click(); check('a tap on the one before goes there', until(lambda: page.evaluate(SEEN) == [LONG[2], LONG[3] + ' *', LONG[4]]), page.evaluate(SEEN))
            check('Finish is there while you train', page.is_visible('#focus-finish'))
            page.set_viewport_size({'width': 320, 'height': 640}); page.wait_for_timeout(200)
            check('on a narrow phone no name is cut either', not [x for x in page.evaluate("[...document.querySelectorAll('#sess-chips .fchip > span')].filter((t) => t.scrollHeight > t.clientHeight + 1 || t.scrollWidth > t.clientWidth + 1).map((t) => t.textContent)")])
        session_ok(pw, six({'Wed': 'ua'}), strip, 'strip', width=390, clock=NOW)
        be = six({'Tue': 'ua'}); seed_session(be, '2026-12-22', {'x%d_1' % k: work_set('x%d' % k, 1, 8, 50) for k in range(6)}, template='ua', finished_at=5, started_at=1)
        def over(page):
            page.click('#today-last'); page.wait_for_selector('.ahead'); page.wait_for_timeout(200)
            check('a workout that is over has the names too', page.evaluate(SEEN) == [LONG[0] + ' *', LONG[1], LONG[2]], page.evaluate(SEEN))
            check('and nothing to finish', page.locator('#session .skew:visible', has_text='Finish').count() == 0)
        session_ok(pw, be, over, 'over', width=390, clock=NOW)
    no_outside_requests()
done()
