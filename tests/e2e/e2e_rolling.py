"""A rolling plan runs over the whole log: the day trained longest ago is next, also after a full round, a swap or a moved day."""
from harness import *

SUN = datetime.datetime(2026, 11, 8, 10, 0)
D = SUN.date().isoformat()
ALL = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

def seed(be, history=None, weeks=None):
    seed_root(be, schedule={'enabled': True, 'mode': 'rotation', 'days': ALL, 'rotation': ['legs', 'back', 'push']})
    for ws, doc in (weeks or {}).items():
        seed_doc(be, 'yc/weeks/' + ws, dict({'week': ws, 'moves': {}, 'adds': {}, 'quiet': []}, **doc))
    seed_exercise(be, 'bench', 'Bench press')
    for i, (id, nm, k) in enumerate([('push', 'Push', 'Push'), ('back', 'Back', 'Pull'), ('legs', 'Legs', 'Legs')]):
        seed_template(be, id, nm, [item('bench', 1, 2, target_at=D)], order=i, kind=k, focus='')
    for date, tpl in (history or []):
        seed_session(be, date, {'bench_1': {'ex': 'bench', 'n': 1, 'kind': 'work', 'kg': 60, 'reps': 8, 'done': True, 'at': 1}}, template=tpl)

def nexts(page):
    """{day name: 'next <date>', the first day after today it is planned on}, from the Plan page"""
    out = {}; on_week(page)
    for w in range(2):
        for d, n in week_names(page).items():
            if n and d > D and n not in out: x = datetime.date.fromisoformat(d); out[n] = 'next ' + x.strftime('%a ') + str(x.day) + x.strftime(' %b')
        page.click('#wk-next'); page.wait_for_timeout(100)
    page.click('#wk-prev'); page.click('#wk-prev')
    return out

with browse() as pw:
    # 1. Sunday: Legs is planned, Back is put in its place before training. The order goes on from Back; Legs is not pushed to Monday.
    be = Backend(); seed(be)
    def s1(page):
        page.wait_for_selector('#today-card .t-head', timeout=8000)
        check('Legs is planned today', 'LEGS' in page.inner_text('#today-card .t-head').upper())
        swap_today(page, 'Back')
        check('the toast says what replaced what', until(lambda: 'Back replaces Legs on Sun 8 Nov.' in (page.evaluate("(document.querySelector('#toast')||document.body).innerText") or '')))
        if page.locator('#sb-back').is_visible(): page.click('#sb-back'); page.wait_for_timeout(300)
        n = nexts(page)
        check('Push follows Back on Monday', 'next Mon 9 Nov' in n['Push'], n)
        check('Legs is after Push, not pushed to tomorrow', 'next Tue 10 Nov' in n['Legs'], n)
        check('Back is not tomorrow', 'next Mon' not in n['Back'] and 'next Tue' not in n['Back'], n)
    session_ok(pw, be, s1, 'replaced', width=390, clock=SUN)

    # 1b. the same with Swap: Legs takes the place Back had, Push stays where it was. Set on the page, and kept.
    be = Backend(); seed(be)
    def s1b(page):
        page.click('#tab-settings'); open_fold(page, '#repl-row')
        check('its row under Logging says Continue', 'Continue from it' in page.inner_text('#repl-row'), page.inner_text('#repl-row')); page.click('#set-repl')
        row = page.locator('#pw-replace')
        check('the setting: Continue is on', row.locator('[aria-checked="true"]').inner_text().lower().startswith('continue from it'), row.inner_text())
        row.locator('button', has_text='Swap the two').click()
        check('Swap is saved', until(lambda: (root_data(be).get('settings') or {}).get('on_replace') == 'swap'), root_data(be).get('settings'))
        page.click('#tab-train'); page.wait_for_selector('#btn-swap'); swap_today(page, 'Back')
        check('the toast says where Legs went', until(lambda: 'Back replaces Legs on Sun 8 Nov. Legs is on Mon 9 Nov.' in (page.evaluate("(document.querySelector('#toast')||document.body).innerText") or '')), page.inner_text('#toast'))
        if page.locator('#sb-back').is_visible(): page.click('#sb-back'); page.wait_for_timeout(300)
        n = nexts(page)
        check('swap: Legs is on the day of Back', 'next Mon 9 Nov' in n['Legs'], n)
        check('swap: Push stays on its day', 'next Tue 10 Nov' in n['Push'], n)
    session_ok(pw, be, s1b, 'swap', width=390, clock=SUN)

    # 1c. a day later on: only the days after it change, Undo puts all of them back, and choosing the old workout again clears it
    be = Backend(); seed(be)
    def s1c(page):
        def week(): return week_names(page)
        def put(date, name): day_replace(page, date, name)
        on_week(page); page.click('#wk-next'); page.wait_for_timeout(200)
        names = lambda: ' '.join(week()['2026-11-%02d' % x] for x in range(9, 16))
        plan = 'Back Push Legs Back Push Legs Back'
        check('the plan', names() == plan, names())
        put('2026-11-11', 'Push')
        check('Wednesday is Push: Monday and Tuesday stay, the order goes on from Push', names() == 'Back Push Push Legs Back Push Legs', names())
        page.click('#toast-undo'); page.wait_for_timeout(200); check('Undo puts the week back', names() == plan, names())
        put('2026-11-11', 'Back'); put('2026-11-11', 'Push')
        check('replaced twice: one workout that day, the order from the last choice', names() == 'Back Push Push Legs Back Push Legs', names())
        put('2026-11-11', 'Legs')
        check('the old workout again: the plan, and nothing left behind', names() == plan and not (doc(be, 'yc/weeks/2026-11-09') or {}).get('moves') and not any((doc(be, 'yc/weeks/2026-11-09') or {}).get('adds', {}).values()), (names(), doc(be, 'yc/weeks/2026-11-09')))
    session_ok(pw, be, s1c, 'a later day', width=390, clock=SUN)

    # 1c2. what is done to a replaced day after that: a workout from outside the order, Skip, the same one again, and a workout that had been moved there
    be = Backend(); seed(be); seed_template(be, 'arms', 'Arms', [item('bench')], order=4, kind='Arms', focus='')
    def s1c2(page):
        def put(date, name): day_replace(page, date, name)
        on_week(page); page.click('#wk-next'); page.wait_for_timeout(200)
        names = lambda: ' '.join(week_names(page)['2026-11-%02d' % x] or '-' for x in range(9, 16))
        plan = 'Back Push Legs Back Push Legs Back'
        put('2026-11-11', 'Push'); put('2026-11-11', 'Arms')
        check('replaced with one of the order, then with one from outside it: one workout that day', names() == 'Back Push Arms Back Push Legs Back', names())
        day_remove(page, '2026-11-11'); page.wait_for_timeout(200)
        check('Skip on a replaced day: a rest day, and what it replaced comes next', names() == 'Back Push - Legs Back Push Legs', names())
        day_add(page, '2026-11-11', 'Arms')
        check('the skipped workout can be put on that day again', names() == 'Back Push Arms Back Push Legs Back', names())
        put('2026-11-11', 'Legs'); check('back to the plan', names() == plan, names())
    session_ok(pw, be, s1c2, 'a replaced day, changed again', width=390, clock=SUN)
    be = Backend(); seed(be, weeks={'2026-11-09': {'moves': {'legs@2026-11-11': '2026-11-13'}}}); seed_template(be, 'arms', 'Arms', [item('bench')], order=4, kind='Arms', focus='')
    def s1c4(page):
        on_week(page); page.click('#wk-next'); page.wait_for_timeout(200)
        names = lambda: ' '.join(week_names(page)['2026-11-%02d' % x] or '-' for x in range(9, 16))
        moved = names(); check('Legs was moved from Wednesday to Friday', moved.split()[2] == '-' and moved.split()[4] == 'Legs', moved)
        day_replace(page, '2026-11-13', 'Arms'); check('replaced on Friday', names().split()[2] == '-' and names().split()[4] == 'Arms', names())
        day_replace(page, '2026-11-13', 'Legs'); check('put back: Legs is on Friday again, not on Wednesday', names() == moved, (moved, names()))
    session_ok(pw, be, s1c4, 'moved, replaced and back', width=390, clock=SUN)

    # 1c3. a workout put on a rest day by hand: skipped it can come back, replaced it can come back
    be = Backend(); seed(be); root_data(be)['schedule']['days'] = ['Mon', 'Wed', 'Fri']
    def s1c3(page):
        on_week(page); page.click('#wk-next'); page.wait_for_timeout(200)
        tue = lambda: week_names(page)['2026-11-10']
        day_add(page, '2026-11-10', 'Push'); check('Push on Tuesday', tue() == 'Push', tue())
        day_remove(page, '2026-11-10'); page.wait_for_timeout(200); check('skipped', tue() == '', tue())
        day_add(page, '2026-11-10', 'Push'); check('and there again, once', tue() == 'Push', tue())
        day_replace(page, '2026-11-10', 'Back'); check('replaced', tue() == 'Back', tue())
        day_replace(page, '2026-11-10', 'Push'); check('and back', tue() == 'Push', tue())
    session_ok(pw, be, s1c3, 'by hand', width=390, clock=SUN)

    # 1d. trained in its place: the next days are the ones the week showed
    be = Backend(); seed(be, [(D, 'back')], {'2026-11-02': {'moves': {'repl:legs@' + D: D}, 'adds': {D: ['back']}}})
    def s1d(page):
        page.wait_for_selector('#today-card', timeout=8000); n = nexts(page)
        check('after training it: Push, then Legs', 'next Mon 9 Nov' in n['Push'] and 'next Tue 10 Nov' in n['Legs'], n)
    session_ok(pw, be, s1d, 'replaced and trained', width=390, clock=SUN)

    # 2. Back was trained today instead of Legs (logged, no swap record): the same order afterwards
    be = Backend(); seed(be, [(D, 'back')])
    def s2(page):
        page.wait_for_selector('#today-card', timeout=8000)
        n = nexts(page)
        check('logged Back first: Legs is next', 'next Mon 9 Nov' in n['Legs'], n)
        check('and Push after it', 'next Tue 10 Nov' in n['Push'], n)
    session_ok(pw, be, s2, 'logged', width=390, clock=SUN)

    # 3. Nothing out of order: the list rolls on as before
    be = Backend(); seed(be, [(D, 'legs')])
    def s3(page):
        page.wait_for_selector('#today-card', timeout=8000)
        n = nexts(page)
        check('in order: Back is next', 'next Mon 9 Nov' in n['Back'], n)
        check('in order: Push after it', 'next Tue 10 Nov' in n['Push'], n)
    session_ok(pw, be, s3, 'in order', width=390, clock=SUN)

    # 4. Push done ahead of Legs and Back: the two never trained come next, in the order of the list
    be = Backend(); seed(be, [(D, 'push')])
    def s4(page):
        page.wait_for_selector('#today-card', timeout=8000)
        n = nexts(page)
        check('Push first: Legs is next, then Back', 'next Mon 9 Nov' in n['Legs'] and 'next Tue 10 Nov' in n['Back'], n)
    session_ok(pw, be, s4, 'two ahead', width=390, clock=SUN)

    # 5. A full round ends on Legs: the next round does not start with Legs again, it starts with the day trained longest ago
    be = Backend(); seed(be, [('2026-11-05', 'push'), ('2026-11-06', 'back'), ('2026-11-07', 'legs')])
    def s5(page):
        page.wait_for_selector('#today-card .t-head', timeout=8000)
        check('after the round, Push is today (not Legs)', 'PUSH' in page.inner_text('#today-card .t-head').upper(), page.inner_text('#today-card .t-head'))
        n = nexts(page)
        check('then Back, then Legs', 'next Mon 9 Nov' in n['Back'] and 'next Tue 10 Nov' in n['Legs'], n)
    session_ok(pw, be, s5, 'round', width=390, clock=SUN)

    # 6. Legs moved from Monday to Wednesday: Monday is free, Legs is kept off Tuesday, and Push follows Legs
    be = Backend(); seed(be, [('2026-11-06', 'legs'), ('2026-11-07', 'back')], {'2026-11-09': {'moves': {'legs@2026-11-09': '2026-11-11'}}})
    def s6(page):
        page.wait_for_selector('#today-card .t-head', timeout=8000)
        check('Push is today', 'PUSH' in page.inner_text('#today-card .t-head').upper())
        n = nexts(page)
        check('moved Legs is on Wednesday', 'next Wed 11 Nov' in n['Legs'], n)
        check('Back takes Tuesday', 'next Tue 10 Nov' in n['Back'], n)
        on_week(page)
        page.click('#wk-next') if page.locator('#wk-next').count() else None
        page.wait_for_timeout(300)
        lab = page.get_attribute('.wk-blk[data-date="2026-11-09"]', 'aria-label') or ''
        check('Monday is a rest day', lab.lower().endswith('rest day'), lab)
        lab = page.get_attribute('.wk-blk[data-date="2026-11-12"]', 'aria-label') or ''
        check('Thursday after the moved Legs is Push', 'Planned: Push' in lab, lab)
    session_ok(pw, be, s6, 'moved', width=390, clock=SUN)

    # 7. Legs put on a rest day ahead (Saturday with a friend): the days after it follow on from it
    be = Backend(); seed(be, [('2026-11-06', 'legs'), ('2026-11-07', 'back')], {'2026-11-09': {'adds': {'2026-11-14': ['legs']}}})
    def s7(page):
        page.wait_for_selector('#today-card', timeout=8000)
        on_week(page)
        page.click('#wk-next') if page.locator('#wk-next').count() else None
        page.wait_for_timeout(300)
        labs = page.evaluate("Object.fromEntries([...document.querySelectorAll('.wk-blk')].map((b) => [b.dataset.date, b.getAttribute('aria-label')]))")
        check('Saturday is Legs', 'Planned: Legs' in labs.get('2026-11-14', ''), labs)
        check('no Legs on Thursday or Friday', 'Legs' not in labs.get('2026-11-12', '') and 'Legs' not in labs.get('2026-11-13', ''), labs)
        check('Sunday after it is not Legs', 'Legs' not in labs.get('2026-11-15', ''), labs)
    session_ok(pw, be, s7, 'added', width=390, clock=SUN)

    # 8. Swap: a day trades with the nearest day that has the workout, and choosing the old workout again takes the trade back
    MON = datetime.datetime(2026, 11, 2, 10, 0)
    def three(days, **more):
        be = Backend(); seed(be); seed_template(be, 'arms', 'Arms', [item('bench', 1, 2)], order=4, kind='Other', focus='')
        root_data(be)['schedule'] = dict({'enabled': True, 'mode': 'rotation', 'days': days, 'rotation': ['push', 'back', 'legs']}, **more); return be
    names = lambda page: ', '.join(datetime.date.fromisoformat(d).strftime('%a ') + n for d, n in week_names(page).items() if n)
    be = three(['Mon', 'Wed', 'Fri']); root_data(be)['settings'] = {'on_replace': 'swap'}
    def s8(page):
        on_week(page); page.click('#wk-next'); page.wait_for_timeout(150)
        check('next week as planned', names(page) == 'Mon Push, Wed Back, Fri Legs', names(page))
        day_replace(page, '2026-11-11', 'Push')
        check("Wednesday's Back trades with Monday's Push of that week", until(lambda: names(page) == 'Mon Back, Wed Push, Fri Legs'), names(page))
        check('and the toast says so', 'Push replaces Back on Wed 11 Nov. Back is on Mon 9 Nov.' in page.inner_text('#toast'), page.inner_text('#toast'))
        page.click('#wk-prev'); page.wait_for_timeout(150)
        check('this week did not change', names(page) == 'Mon Push, Wed Back, Fri Legs', names(page))
    session_ok(pw, be, s8, 'swap, next week', width=390, clock=MON)
    be = three(['Mon', 'Tue', 'Thu', 'Fri']); root_data(be)['settings'] = {'on_replace': 'swap'}
    def s8b(page):
        on_week(page); was = names(page)
        check('the week as planned', was == 'Mon Push, Tue Back, Thu Legs, Fri Push', was)
        day_replace(page, '2026-11-06', 'Legs')
        check('Friday and Thursday trade', until(lambda: names(page) == 'Mon Push, Tue Back, Thu Push, Fri Legs'), names(page))
        day_replace(page, '2026-11-06', 'Push')
        check('Push on Friday again: the week is as it was, today too', until(lambda: names(page) == was), names(page))
        check('and the toast says where the two are', 'Push replaces Legs on Fri 6 Nov. Legs is on Thu 5 Nov.' in page.inner_text('#toast'), page.inner_text('#toast'))
    session_ok(pw, be, s8b, 'swap, taken back', width=390, clock=MON)

    # 9. by way of a workout from outside the order: the same week as chosen at once, and no earlier day changes
    be = three(['Mon', 'Wed', 'Fri'])
    def s9(page):
        on_week(page)
        day_replace(page, '2026-11-04', 'Arms')
        check('Arms on Wednesday', until(lambda: names(page) == 'Mon Push, Wed Arms, Fri Legs'), names(page))
        day_replace(page, '2026-11-04', 'Push')
        check('then Push after all: today stays Push, and the order goes on from Wednesday', until(lambda: names(page) == 'Mon Push, Wed Push, Fri Back'), names(page))
        page.click('#toast-undo'); check('Undo: Arms again', until(lambda: names(page) == 'Mon Push, Wed Arms, Fri Legs'), names(page))
        day_replace(page, '2026-11-04', 'Back')
        check('Back, which stood there: the week is as it was', until(lambda: names(page) == 'Mon Push, Wed Back, Fri Legs'), names(page))
    session_ok(pw, be, s9, 'by way of Arms', width=390, clock=MON)
    be = three(['Mon', 'Wed', 'Fri'])
    def s9b(page):
        page.wait_for_selector('#today-card .t-head'); swap_today(page, 'Arms'); until(lambda: 'ARMS' in page.inner_text('#today-card').upper())
        swap_today(page, 'Back'); until(lambda: 'BACK' in page.inner_text('#today-card').upper())
        on_week(page)
        check('the same on Train: today is Back, and the order goes on from it', names(page) == 'Mon Back, Wed Legs, Fri Push', names(page))
    session_ok(pw, be, s9b, 'by way of Arms, today', width=390, clock=MON)

    # 10. fewer workouts than days: as far apart as they can be, every week the same days, and the ? says so
    be = three(['Mon', 'Tue', 'Wed', 'Thu', 'Fri'], per_week=5); root_data(be)['profile'] = {'experience': 'some', 'session_length': 'medium', 'days_per_week': 5, 'where': 'gym'}
    def s10(page):
        weekdays = lambda: [' '.join(datetime.date.fromisoformat(d).strftime('%a') for d, n in week_names(page).items() if n) for _ in range(3) if page.click('#wk-next') is None and page.wait_for_timeout(120) is None]
        per_week(page, 3); page.click('[data-help]:visible'); page.wait_for_selector('.tour')
        for _ in range(5):
            if 'Workouts a week' in page.inner_text('.tour') or 'WORKOUTS A WEEK' in page.inner_text('.tour'): break
            page.click('#tour-next'); page.wait_for_timeout(150)
        check('the ? says that they are spread over the week', 'They are spread over the week.' in page.inner_text('.tour'), page.inner_text('.tour'))
        page.keyboard.press('Escape'); page.wait_for_timeout(200)
        on_week(page); w = weekdays()
        check('3 of Monday to Friday: Monday, Wednesday, Friday, week after week', w == ['Mon Wed Fri'] * 3, w)
        plan_page(page); per_week(page, 2); on_week(page); w = weekdays()
        check('2: Monday and Thursday', w == ['Mon Thu'] * 3, w)
    session_ok(pw, be, s10, 'fewer than days', width=390, clock=MON, tour=True)
done()
