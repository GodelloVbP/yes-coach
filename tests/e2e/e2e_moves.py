"""Things you move by hand: a workout dragged to another day with the mouse or a held finger, an exercise dragged to another place, an exercise replaced
in the plan (the target goes when the muscle changes, with Undo), the weight step, and a workout opened on another date."""
from harness import *

MON = '2026-11-02T10:00:00'
SCHED = {'enabled': True, 'mode': 'fixed', 'days': ['Mon', 'Wed', 'Fri'], 'week': {'Mon': 'push', 'Wed': 'pull', 'Fri': 'legs'}}

def account():
    be = Backend(); seed_root(be, profile={'experience': 'some', 'session_length': 'medium', 'days_per_week': 3, 'where': 'gym'}, schedule=SCHED)
    seed_exercise(be, 'bench', 'Bench press'); seed_exercise(be, 'row', 'Barbell row', 'Back'); seed_exercise(be, 'dips', 'Dips', unit='bw')
    seed_template(be, 'push', 'Push day', [item('bench', 1, 3, target='60'), item('dips', 2, 3, '10'), item('row', 3, 2)], order=1)
    seed_template(be, 'pull', 'Pull day', [item('row', 1, 3)], order=2, kind='Pull', focus='Back'); seed_template(be, 'legs', 'Leg day', [item('bench', 1, 3)], order=3, kind='Legs', focus='Legs')
    return be

def mid(page, loc):
    b = loc.bounding_box(); return b['x'] + b['width'] / 2, b['y'] + b['height'] / 2
def drag(page, a, b, drop=True):
    page.mouse.move(*a); page.mouse.down(); page.mouse.move(a[0] + 4, a[1] + 9)
    for k in (1, 2, 3, 4): page.mouse.move(a[0] + (b[0] - a[0]) * k / 4, a[1] + (b[1] - a[1]) * k / 4)
    if drop: page.mouse.up()
def finger(page, kind, at, sel=None):
    """A touch, sent to what is under it: Playwright's own mouse is not a finger."""
    page.evaluate("([k, x, y]) => document.elementFromPoint(x, y).dispatchEvent(new PointerEvent(k, { pointerId: 7, pointerType: 'touch', clientX: x, clientY: y, button: 0, bubbles: true, cancelable: true }))", [kind, at[0], at[1]])
def order(be): return [i['ex'] for i in doc(be, 'yc/templates/push')['items']]

if __name__ == '__main__':
  with browse() as pw:
    be = account()
    def week(page):
        panel = lambda: [x.split('\n')[0] for x in page.locator('#wk-sheet:visible, dialog[open]').all_inner_texts()]
        on_week(page); was = week_names(page); before = panel()
        check('the week is as planned', was['2026-11-04'] == 'Pull day' and was['2026-11-05'] == '', was)
        row = lambda d: mid(page, page.locator('#wk-rows .wk-day[data-date="%s"]' % d))
        drag(page, row('2026-11-04'), row('2026-11-05'), drop=False)
        check('while you drag, a copy follows and the day under it is marked', page.locator('.ghost').count() == 1 and page.locator('.wk-day.over').get_attribute('data-date') == '2026-11-05')
        page.mouse.up()
        check('let go: the workout is on that day', until(lambda: (week_names(page)['2026-11-04'], week_names(page)['2026-11-05']) == ('', 'Pull day')), week_names(page))
        check('nothing is left hanging', page.locator('.ghost, .dragging, .over').count() == 0)
        check('it did not open the day as a tap would', panel() == before, panel())
        saved = until(lambda: any('2026-11-05' in (v or '') for v in (doc(be, 'yc/weeks/2026-11-02') or {'moves': {}})['moves'].values()))
        check('and it is saved', saved, doc(be, 'yc/weeks/2026-11-02'))
        page.click('#toast-undo'); check('Undo puts it back', until(lambda: week_names(page) == was), week_names(page))
        # a finger: moving at once scrolls the page; holding first picks the workout up
        a, b = row('2026-11-04'), row('2026-11-05')
        finger(page, 'pointerdown', a); finger(page, 'pointermove', (a[0], a[1] + 30)); finger(page, 'pointerup', b); page.wait_for_timeout(200)
        check('a quick swipe moves nothing', week_names(page) == was, week_names(page))
        finger(page, 'pointerdown', a); page.wait_for_timeout(450)
        check('held: the workout is picked up', page.locator('.wk-blk.held').count() == 1)
        finger(page, 'pointermove', (a[0], a[1] + 12)); finger(page, 'pointermove', b); finger(page, 'pointerup', b)
        check('and goes along to the other day', until(lambda: week_names(page)['2026-11-05'] == 'Pull day' and page.locator('.ghost, .held').count() == 0), week_names(page))
        page.click('#toast-undo'); until(lambda: week_names(page) == was)
        finger(page, 'pointerdown', a); page.wait_for_timeout(450); finger(page, 'pointermove', b); finger(page, 'pointercancel', b); page.wait_for_timeout(200)
        check('a call that comes in between moves nothing', week_names(page) == was and page.locator('.ghost, .dragging').count() == 0, week_names(page))
    session_ok(pw, be, week, 'the week', width=390, clock=MON)

    # a finished workout is the one that was planned on its own date, whatever else of it the week still has
    full = lambda date, tpl: seed_session(be, date, {'bench_1': work_set('bench', 1)}, template=tpl)
    be = account(); root_data(be)['schedule'] = dict(SCHED, week={'Mon': 'push', 'Wed': 'push', 'Fri': 'push'}); full('2026-11-04', 'push')
    def thrice(page):
        page.wait_for_selector('#today-card .t-head')
        check('Push three times a week, Monday missed, today done: Train says so', 'DONE' in page.inner_text('#today-card').upper() and page.locator('#btn-start').count() == 0, page.inner_text('#today-card')[:200])
        on_week(page); w = week_names(page)
        check('and Friday still has it', w['2026-11-04'] == '' and w['2026-11-06'] == 'Push day', w)
    session_ok(pw, be, thrice, 'the same workout three times', width=390, clock='2026-11-04T18:00:00')
    be = account(); full('2026-11-02', 'push'); full('2026-11-04', 'legs')
    seed_doc(be, 'yc/weeks/2026-11-02', {'week': '2026-11-02', 'moves': {'pull@Wed': 'skip', 'repl:pull@Wed': '2026-11-04'}, 'adds': {'2026-11-04': ['legs']}, 'quiet': []})
    def replaced(page):
        page.wait_for_selector('#today-card .t-head')
        check('Leg day in the place of today\'s Pull day, and done: Train says so', 'DONE' in page.inner_text('#today-card').upper() and page.locator('#btn-start').count() == 0, page.inner_text('#today-card')[:200])
        on_week(page); w = week_names(page)
        check('and Friday keeps its own Leg day', w['2026-11-04'] == '' and w['2026-11-06'] == 'Leg day', w)
    session_ok(pw, be, replaced, 'a replaced day that is done', width=390, clock='2026-11-04T18:00:00')

    be = account(); [full(d, t) for d, t in (('2026-10-26', 'push'), ('2026-10-28', 'pull'), ('2026-11-02', 'push'), ('2026-11-03', 'legs'))]
    seed_doc(be, 'yc/weeks/2026-10-26', {'week': '2026-10-26', 'moves': {'legs@Fri': '2026-11-03'}, 'adds': {}, 'quiet': []})
    def late(page):
        page.wait_for_selector('#today-card .t-head')
        check("last Friday's Leg day moved to today and done: Train says so", 'DONE' in page.inner_text('#today-card').upper() and page.locator('#today-more').inner_text().upper().count('LEG DAY') == 0, page.inner_text('#v-train')[:300])
        on_week(page); w = week_names(page)
        check("and this Friday's Leg day stays", w['2026-11-03'] == '' and w['2026-11-06'] == 'Leg day', w)
    session_ok(pw, be, late, 'a missed workout made up', width=390, clock='2026-11-03T18:00:00')

    # a rolling order: a workout of next week can come to this week, and a free day is only one that can take it
    be = account(); root_data(be)['schedule'] = {'enabled': True, 'mode': 'rotation', 'days': ['Mon', 'Wed', 'Fri'], 'rotation': ['push', 'pull', 'legs']}; full('2026-11-02', 'push'); full('2026-11-04', 'pull')
    def earlier(page):
        on_week(page); page.click('#wk-next'); page.wait_for_timeout(150)
        day_move(page, '2026-11-09', '2026-11-07')
        check('next Monday is free', until(lambda: week_names(page).get('2026-11-09') == ''), week_names(page))
        page.click('#wk-prev'); page.wait_for_timeout(150)
        check('and its Push day is on Saturday of this week', until(lambda: week_names(page).get('2026-11-07') == 'Push day'), week_names(page))
        check('Friday keeps its own', week_names(page)['2026-11-06'] == 'Leg day', week_names(page))
        was = week_names(page); row = lambda d: mid(page, page.locator('#wk-rows .wk-day[data-date="%s"]' % d))
        drag(page, row('2026-11-06'), row('2026-11-03')); page.wait_for_timeout(250)
        check('dragged onto a day that is over: nothing moves', week_names(page) == was, week_names(page))
    session_ok(pw, be, earlier, 'moved to an earlier week', width=390, clock='2026-11-05T10:00:00')
    be = account(); root_data(be)['schedule'] = {'enabled': True, 'mode': 'rotation', 'days': list(WEEKDAYS), 'per_week': 7, 'rotation': ['push', 'pull', 'legs']}; full('2026-11-04', 'push')
    def to_today(page):
        on_week(page); day_open(page, '2026-11-07').locator('.wk-move').click(); page.wait_for_selector('.sheet.move')
        cell = page.locator('.sheet [data-date="2026-11-04"]'); cell.click()
        check('today had this very workout: a day has it once, so today is not free for it', page.locator('.sheet.move').count() == 1 and 'already has Push day' in page.inner_text('.mv-say'), page.inner_text('#toast'))
        page.keyboard.press('Escape'); page.wait_for_selector('.sheet.move', state='detached')
        day_move(page, '2026-11-05', '2026-11-04')
        check("tomorrow's Pull day moved to today, after today's workout: it is there", until(lambda: 'Pull day' in week_names(page)['2026-11-04']), week_names(page))
        check('Train offers it', page.click('#tab-train') is None and until(lambda: 'PULL DAY' in page.inner_text('#v-train').upper()), page.inner_text('#v-train')[:300])
    session_ok(pw, be, to_today, 'moved to today', width=390, clock='2026-11-04T18:00:00')

    be = account()
    def day(page):
        plan_workout(page, 'Push day'); page.wait_for_selector('.pw-tap')
        h = lambda i: mid(page, page.locator('.pw-item [title="Drag to reorder"]').nth(i))
        a, b = h(0), h(2); drag(page, a, (b[0], b[1] + 25))
        check('an exercise dragged down is last', until(lambda: order(be) == ['dips', 'row', 'bench']), order(be))
        check('and the page shows it', 'Bench press' in page.locator('.pw-tap').nth(2).inner_text(), page.locator('.pw-tap').all_inner_texts())
        # replace the bench press by an exercise for another muscle: 60 kg says nothing about that one
        page.locator('.pw-tap').nth(2).click(); page.click('.pw-det button:has-text("Replace")'); page.wait_for_selector('.pk-search')
        page.fill('.pw-det .pk-search', 'bench')
        on = lambda: page.locator('.pw-det .pk-chip[aria-pressed="true"]').text_content().strip()
        check('it looks in the same muscle first', on() == 'Chest' and page.locator('.pw-det .pk-item:visible').count() > 0, on())
        page.fill('.pw-det .pk-search', 'barbell curl'); check('and in the others when it is not there', on() == 'All' and page.locator('.pw-det .pk-item:visible').count() > 0, on())
        page.locator('.pw-det .pk-item:visible').first.locator('.pk-go').click()
        now_ = lambda: doc(be, 'yc/templates/push')['items'][2]
        check('replaced: the new exercise, without the old target', until(lambda: now_()['ex'] != 'bench' and not now_().get('target')), now_())
        check('it says so', 'Target cleared for' in page.inner_text('#toast-text'), page.inner_text('#toast-text'))
        check('the sets and reps stay', now_()['sets'] == 3 and now_()['reps'] == '8', now_())
        page.click('#toast-undo'); check('Undo: the bench press with its target', until(lambda: now_()['ex'] == 'bench' and now_().get('target') == '60'), now_())
        # the same muscle, but counted in another way: 60 kg on the bar is no weight for a push-up, and no help on a machine
        def replace(name):
            if page.locator('.pw-det:visible').count() == 0: page.locator('.pw-tap').nth(2).click()
            if page.locator('.pw-det .pk-search:visible').count() == 0: page.click('.pw-det button:has-text("Replace")')
            page.click('.pw-det .pk-chip[data-pt="All"]'); page.fill('.pw-det .pk-search', name); page.locator('.pw-det .pk-item:visible', has=page.locator('.pk-name', has_text=re.compile('^' + name + '$', re.I))).first.locator('.pk-go').click()
        for name in ('Push-up', 'Assisted dip'):
            replace(name)
            check(name + ': the same muscle, another measure: no target', until(lambda: now_()['ex'] != 'bench' and not now_().get('target')) and 'Target cleared for ' + name in page.inner_text('#toast-text'), (now_(), page.inner_text('#toast-text')))
            page.click('#toast-undo'); until(lambda: now_()['ex'] == 'bench')
        replace('Barbell floor press'); check('the same muscle, also in kg: the target stays', until(lambda: now_()['ex'] != 'bench') and now_().get('target') == '60', now_())
        replace('Bench press'); until(lambda: now_()['ex'] == 'bench')
        # an exercise is in a workout once
        was = doc(be, 'yc/templates/push')['items']
        replace('Dips'); said = until(lambda: page.inner_text('#toast-text') == 'Dips is already in Push day.')
        check('replaced by one that is in the workout: it says so and nothing changes', said and settled(page) and doc(be, 'yc/templates/push')['items'] == was, (page.inner_text('#toast-text'), order(be)))
        page.locator('#editor .acts button', has_text=re.compile('^add exercise$', re.I)).click(); page.fill('.pk-search:visible', 'barbell row')
        page.locator('.pk-item:visible .pk-go').first.click(); said = until(lambda: page.inner_text('#toast-text') == 'Barbell row is already in Push day.')
        check('added a second time: the same', said and settled(page) and doc(be, 'yc/templates/push')['items'] == was, (page.inner_text('#toast-text'), order(be)))
        if page.locator('.pw-det:visible').count() == 0: page.locator('.pw-tap').nth(2).click()
        # the weight step, under More options
        if page.locator('[id^=ed-inc-]:visible').count() == 0:
            if page.locator('.pw-det:visible').count() == 0: page.locator('.pw-tap').nth(2).click()
            page.locator('.pw-det summary, .pw-det button:has-text("More")').first.click()
        page.fill('#ed-inc-2', '1.25'); page.press('#ed-inc-2', 'Tab')
        check('the weight step is saved with the exercise', until(lambda: doc(be, 'yc/exercises/bench').get('inc') == 1.25), doc(be, 'yc/exercises/bench'))
    session_ok(pw, be, day, 'the workout', width=390, clock=MON)

    be = account()
    def date(page):
        start_workout(page); tick(page, 'bench_1'); until(lambda: stored_set(be, 'bench_1', '2026-11-02'))
        page.click('#sb-more'); page.click('#m-date')
        check('it says that what is ticked stays on today', 'The 1 set ticked here stay on today' in page.inner_text('#sb-date-note') or 'stays on today' in page.inner_text('#sb-date-note'), page.inner_text('#sb-date-note'))
        page.fill('#sess-date', '2026-11-09'); page.click('#sb-date-go')
        check('a day that is still to come does not open', page.is_visible('#sb-datebox'))
        page.fill('#sess-date', '2026-10-30'); page.click('#sb-date-go')
        check('the other date is open', until(lambda: page.is_hidden('#sb-datebox') and '30' in page.inner_text('#sb-date')), page.inner_text('#sb-date'))
        tick(page, 'bench_1'); check('a set goes to that date', until(lambda: stored_set(be, 'bench_1', '2026-10-30')), docs_under(be, 'yc/sessions/'))
        check('and today keeps its own', stored_set(be, 'bench_1', '2026-11-02') is not None and len(docs_under(be, 'yc/sessions/')) == 2)
    session_ok(pw, be, date, 'another date', width=390, clock=MON)
  done()
