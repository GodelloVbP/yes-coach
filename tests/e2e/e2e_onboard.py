"""First run: the plan starts today or tomorrow, sessions a week are saved with it, the web goes straight to the copy-and-paste step,
the request is cut to where you train and asks for your language, and old schedules get their sessions a week once."""
from harness import *

SAT = datetime.datetime(2026, 11, 7, 10, 0)  # a Saturday morning
PLAN = {"summary": "Three full-body days.", "weekdays": ["Mon", "Wed", "Fri"], "days": [
    {"name": "Full A", "kind": "Other", "focus": "squat, press", "items": [{"ex": "l290", "sets": 1, "reps": "5 min", "target": "", "rest_s": 0, "note": None, "warmup": True}, {"ex": "l42", "sets": 3, "reps": "8", "target": "", "rest_s": 150, "note": None}]},
    {"name": "Full B", "kind": "Other", "focus": "hinge, pull", "items": [{"ex": "l43", "sets": 3, "reps": "8", "target": "", "rest_s": 150, "note": None}]},
    {"name": "Full C", "kind": "Other", "focus": "lunge, row", "items": [{"ex": "l46", "sets": 3, "reps": "10", "target": "", "rest_s": 120, "note": None}]}]}

def tpl(be, n):
    """The n-th workout of the plan: its id says nothing (it is never used again)."""
    return sorted((d['data'] for d in docs_under(be, 'yc/templates/')), key=lambda t: t['order'])[n - 1]

def answer(page, *picks):
    """The three setup screens. Each pick is an option's position, or None for what the app suggests."""
    for i in range(3):
        until(lambda: page.is_visible('#wiz .wz-opt'))
        pick = picks[i] if i < len(picks) else None
        if pick is None: wz_next(page)
        else: page.locator('#wiz .wz-opt').nth(pick).click()
        page.wait_for_timeout(150)

def to_preview(page, ai=True, picks=()):
    """Answer the setup, build in the app, then (ai=True) change it with your AI on the web: the paste step, with PLAN pasted back."""
    answer(page, *picks)
    check('Build: a plan straight away, no paste step', until(lambda: page.is_visible('#wz-start'), 4) and not page.is_visible('#wz-answer'))
    if not ai: return
    page.click('.wz-aibox > summary')
    page.click('#wz-ai')
    check('web: the AI goes to the paste step', until(lambda: page.is_visible('#wz-answer'), 4))
    check('web: no "building" step on the way', page.locator('#wiz .wz-busy').count() == 0)
    page.fill('#wz-answer', json.dumps(PLAN))
    page.locator('#wiz .foot-row .skew').first.click()
    until(lambda: page.is_visible('#wz-start') and 'Full A' in page.text_content('#wiz'))

with browse() as pw:
    # ---- start today
    be = Backend()
    def today_run(page):
        to_preview(page)
        ck = page.text_content('#wiz .wz-check') if page.locator('#wiz .wz-check').count() else ''
        check("the AI's plan is checked: no press, row or hinge is shown", 'Plan check' in ck and 'No hinge' in ck and '+' in ck, ck)
        check('a single number of reps on a weighted lift becomes a range', 'Squat3 sets, 6 to 10 reps each' in page.text_content('#wiz'), page.text_content('#wiz')[:600])
        check('one tap sends the findings back to the AI', page.is_visible('#wz-fix'))
        n0 = page.locator('#wiz .wz-check li').count()
        page.click('#wiz .wz-more-li button'); page.wait_for_timeout(200)
        check('+N more is a working control: it shows the rest', page.locator('#wiz .wz-check li').count() > n0, (n0, page.locator('#wiz .wz-check li').count()))
        ch = page.get_by_role('radiogroup', name='First workout')
        check('preview: First workout, Today picked', ch.get_by_role('radio', name='Today').get_attribute('aria-checked') == 'true')
        note = page.text_content('#wiz')
        bars = lambda: [t.strip() for t in page.locator('#wiz .wz-slab').all_text_contents()]
        check('preview: Full A today, then the other days, each with its weekday', bars() == ['SatFull A', 'MonFull B', 'WedFull C'] and 'Missed workouts move' not in note, bars())
        page.click('#wz-start')
        check('saved: Train opens on Full A today', until(lambda: page.is_visible('#btn-start') and 'Full A' in page.text_content('#btn-start')))
        check('saved: no rest day on day one', 'Rest day' not in page.text_content('#today-card'))
        check('saved: the start button is the primary one', 'pop' in page.get_attribute('#btn-start', 'class'))
        check('toast: up first today', until(lambda: 'up first today' in page.text_content('body')))  # it comes when the server has the plan; Train is there before that
        sc = root_data(be)['schedule']
        check('schedule: Sat, Mon, Wed with 3 sessions a week', sorted(sc['days']) == sorted(['Sat', 'Mon', 'Wed']) and sc['per_week'] == 3, sc)
        check('schedule: days saved in week order', sc['days'] == ['Mon', 'Wed', 'Sat'], sc['days'])
        check('first day keeps today as its weekday', tpl(be, 1)['weekday'] == 'Sat', tpl(be, 1))
        its = tpl(be, 1)['items']
        check('a warm-up item from the AI is saved as a warm-up, the lift is not', its[0].get('kind') == 'warmup' and its[1].get('kind') is None, its)
        on_week(page); page.click('#wk-next'); page.wait_for_timeout(300)
        mon = page.get_attribute('#wk-rows .wk-blk[data-date="2026-11-09"]', 'aria-label') or ''
        wed = page.get_attribute('#wk-rows .wk-blk[data-date="2026-11-11"]', 'aria-label') or ''
        check('next week: Full B on Mon, Full C on Wed', 'Planned: Full B' in mon and 'Planned: Full C' in wed, mon + ' / ' + wed)
    session(pw, be, ALICE, today_run, width=390, clock=SAT)

    # ---- start tomorrow
    be = Backend()
    def tomorrow_run(page):
        to_preview(page)
        page.get_by_role('radiogroup', name='First workout').get_by_role('radio', name='Tomorrow').click()
        page.wait_for_timeout(200)
        check('preview: Tomorrow picked', page.get_by_role('radiogroup', name='First workout').get_by_role('radio', name='Tomorrow').get_attribute('aria-checked') == 'true')
        check('preview: Full A tomorrow', [t.strip() for t in page.locator('#wiz .wz-slab').all_text_contents()] == ['SunFull A', 'TueFull B', 'ThuFull C'], page.locator('#wiz .wz-slab').all_text_contents())
        page.click('#wz-start')
        until(lambda: page.is_visible('#btn-start'))
        check('toast: up first tomorrow', until(lambda: 'up first tomorrow' in page.text_content('body')))
        sc = root_data(be)['schedule']
        check('schedule: Sun, Tue, Thu', sc['days'] == ['Tue', 'Thu', 'Sun'] and sc['per_week'] == 3, sc)
        check('first day on Sunday', tpl(be, 1)['weekday'] == 'Sun')
    session(pw, be, ALICE, tomorrow_run, width=390, clock=SAT)

    # ---- the plan is made in the evening and started the next morning: it starts on the day that is chosen, as the page says
    HIDE = "() => { Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => %s }); document.dispatchEvent(new Event('visibilitychange')); }"
    bars = lambda page: [t.strip()[:3] for t in page.locator('#wiz .wz-slab').all_text_contents()]
    chosen = lambda page: page.locator('#wiz [role=radiogroup][aria-label="First workout"] [aria-checked=true]').text_content().strip()
    def morning(page, day, reload):
        if not reload: page.evaluate(HIDE % "'hidden'")
        page.clock.set_system_time(SAT + datetime.timedelta(days=day))
        if reload: page.reload()
        else: page.evaluate(HIDE % "'visible'")
        until(lambda: page.is_visible('#wz-start')); page.wait_for_timeout(300)
    for reload in (True, False):
        how = 'opened again' if reload else 'left open'
        be = Backend()
        def next_day(page):
            answer(page, 1); until(lambda: page.is_visible('#wz-start'))
            check(how + ': made on Saturday, for today', (bars(page)[0], chosen(page)) == ('Sat', 'Today'), bars(page))
            morning(page, 1, reload)
            check(how + ' on Sunday: today is Sunday now', (bars(page), chosen(page)) == (['Sun', 'Tue', 'Thu'], 'Today'), (bars(page), chosen(page)))
            page.get_by_role('radiogroup', name='First workout').get_by_role('radio', name='Tomorrow').click(); page.wait_for_timeout(200)
            check(how + ': tomorrow is Monday', bars(page) == ['Mon', 'Wed', 'Fri'], bars(page))
            morning(page, 2, reload)
            check(how + ' on that Monday: it is today, on the same days', (bars(page), chosen(page)) == (['Mon', 'Wed', 'Fri'], 'Today'), (bars(page), chosen(page)))
            morning(page, 3, reload); page.click('#wz-start'); until(lambda: page.is_visible('#btn-start'))
            check(how + ' and started on Tuesday: up first today, and so it is', until(lambda: 'up first today' in page.text_content('body')) and root_data(be)['schedule']['days'] == ['Tue', 'Thu', 'Sat'] and 'Rest day' not in page.text_content('#today-card'), root_data(be)['schedule'])
        session(pw, be, ALICE, next_day, width=390, clock=SAT)

    # ---- the request: home exercises only, and the answer in Dutch
    be = Backend()
    def request_run(page):
        answer(page, 0, 1)  # 2 days a week, at home
        until(lambda: page.is_visible('#wz-start'))
        page.click('.wz-aibox > summary'); page.click('#wz-ai')
        until(lambda: page.is_visible('#wz-answer'))
        page.locator('#wiz .ex-acts .skew').first.click(); page.wait_for_timeout(300)
        req = page.evaluate('navigator.clipboard.readText()')
        lines = [l for l in req.split('\n') if l.startswith('l') and ' | ' in l]
        check('request: still lists exercises', len(lines) > 30, len(lines))
        check('request: no barbell bench press at home', not any(l.startswith('l04 |') for l in lines))
        check('request: short lines, id | name | group', all(len(l.split(' | ')) in (3, 4) for l in lines), lines[:3])
        check('request: no machine-only exercises at home', not any(l.split(' | ')[1].lower().startswith(('leg press', 'lat pulldown', 'seated cable row')) for l in lines))
        check('request: dumbbell work stays', any('Dumbbell' in l for l in lines))
        check('request: much smaller than the full list', len(lines) < 200, len(lines))
        check('request: answer in Dutch', 'in Dutch' in req)
    session(pw, be, ALICE, request_run, width=390, clock=SAT, lang='nl')

    # ---- old schedules get their sessions a week once, from the profile
    be = Backend()
    ALL = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
    seed_root(be, profile={'days_per_week': 4}, schedule={'enabled': True, 'mode': 'rotation', 'days': ALL, 'rotation': ['a', 'b']})
    for k in ('a', 'b'): seed_doc(be, 'yc/templates/' + k, {'name': k.upper(), 'order': 1, 'kind': 'Other', 'items': []})
    def migrate_run(page):
        check('migration: per_week copied from the profile', until(lambda: root_data(be)['schedule'].get('per_week') == 4), root_data(be))
        check('migration: marked done', root_data(be).get('settings', {}).get('sched_v') == 2)
    session(pw, be, ALICE, migrate_run, clock=SAT)
    root_data(be).setdefault('settings', {})['sched_v'] = 2  # as the run above left it, also when another part of a split run did that one
    root_data(be)['profile']['days_per_week'] = 2  # About you changed later, and a connector set the schedule without per_week
    root_data(be)['schedule'] = {'enabled': True, 'mode': 'rotation', 'days': ALL, 'rotation': ['a', 'b']}
    def again_run(page):
        page.wait_for_timeout(1500)
        check('migration: runs once, so a schedule without per_week means every day given', 'per_week' not in root_data(be)['schedule'], root_data(be)['schedule'])
        plan_page(page, 'days'); page.wait_for_selector('.pw-days[aria-label="Workouts a week"]', state='attached')
        per = page.locator('.pw-days[aria-label="Workouts a week"] [aria-pressed=true]').all_text_contents()
        check('Plan: no sessions-a-week chip picked from the profile', per == ['7'], per)  # it says the seven days it means; the profile says 2
    session(pw, be, ALICE, again_run, clock=SAT)

    be = Backend()
    seed_root(be, profile={'days_per_week': 4}, schedule={'enabled': True, 'mode': 'rotation', 'days': ['Mon', 'Wed', 'Fri'], 'rotation': ['a']})
    seed_doc(be, 'yc/templates/a', {'name': 'A', 'order': 1, 'kind': 'Other', 'items': []})
    def nochange_run(page):
        until(lambda: root_data(be).get('settings', {}).get('sched_v') == 2)
        check('migration: more sessions than days changes nothing', 'per_week' not in root_data(be)['schedule'], root_data(be)['schedule'])
    session(pw, be, ALICE, nochange_run, clock=SAT)


    # ---- the plan made in the app: defaults, places, lengths
    be = Backend()
    def local_run(page):
        to_preview(page, ai=False)
        txt = page.text_content('#wiz')
        check('local: three full-body days by default', all(('Full body ' + x) in txt for x in 'ABC'), txt[:300])
        check('local: says the first week finds the weights', 'first week is for finding your weights' in txt)
        check('local: the AI is offered, folded away', page.is_visible('.wz-aibox > summary') and not page.is_visible('#wz-ai'))
        check('local: Start training is the main button', 'Start training' in page.text_content('#wz-start') and 'pop' in page.get_attribute('#wz-start', 'class'))
        page.click('#wz-start')
        check('local: Train opens on Full body A today', until(lambda: page.is_visible('#btn-start') and 'Full body A' in page.text_content('#btn-start')))
        t = tpl(be, 1)
        check('local: about 60 minutes is 6 exercises', len(t['items']) == 6, len(t['items']))
        check('local: a calibration cue on the first loaded lift', bool(t['items'][0].get('note')), t['items'][0])
        check('local: exercises created for the plan', len(docs_under(be, 'yc/exercises/')) >= 10)
        check('local: 3 sessions a week', root_data(be)['schedule']['per_week'] == 3)
    session(pw, be, ALICE, local_run, width=390, clock=SAT)

    be = Backend()
    def home4_run(page):
        to_preview(page, ai=False, picks=(2, 1))   # 4 days, at home
        page.get_by_role('button', name='Workout length').click()  # the length is behind Change
        page.get_by_role('radiogroup', name='Workout length').get_by_role('radio', name='45 min').click(); page.wait_for_timeout(200)
        txt = page.text_content('#wiz')
        check('local: 4 days is upper and lower body', all(x in txt for x in ('Upper A', 'Lower A', 'Upper B', 'Lower B')), txt[:300])
        check('local: home has no machines or barbells', not any(w in txt for w in ('Machine', 'Leg press', 'Barbell', 'Cable', 'pulldown')), txt)
        page.click('#wz-start'); until(lambda: page.is_visible('#btn-start'))
        check('local: 45 minutes is at most 4 exercises', 3 <= len(tpl(be, 1)['items']) <= 4, tpl(be, 1)['items'])
        check('local: 4 sessions a week', root_data(be)['schedule']['per_week'] == 4 and len(root_data(be)['schedule']['days']) == 4)
    session(pw, be, ALICE, home4_run, width=390, clock=SAT)

    # ---- a Hevy export: history without any AI
    HEAD = '"title","start_time","end_time","description","exercise_title","superset_id","exercise_notes","set_index","set_type","weight_kg","reps","distance_km","duration_seconds","rpe"'
    rows = [HEAD]
    for i, day in enumerate(['5', '8', '12', '15', '19', '22']):
        when = '"%s Oct 2026, 18:00"' % day
        for k in range(3):
            rows.append(','.join(['"Push"', when, when, '""', '"Bench Press (Barbell)"', '""', '""', str(k), '"normal"', '80', '5', '""', '""', '""']))
            rows.append(','.join(['"Push"', when, when, '""', '"Squat (Barbell)"', '""', '""', str(k), '"normal"', '100', '5', '""', '""', '""']))
    CSV = '\n'.join(rows)
    def pick_hevy(page):
        until(lambda: page.is_visible('#wz-import'))
        page.click('#wz-import')
        came_from(page, 'Hevy')
        page.set_input_files('#wz-file', files=[{'name': 'workouts.csv', 'mimeType': 'text/csv', 'buffer': CSV.encode()}])
        until(lambda: 'workouts.csv' in page.text_content('#wiz'))

    be = Backend()
    def hevy_only(page):
        pick_hevy(page)
        check('import: Only import my history is offered', page.is_visible('#wz-history'))
        page.click('#wz-history')
        check('import: done without any AI', until(lambda: '6 workouts imported' in page.text_content('body'), 6))
        check('import: the summary waits for Done', page.is_visible('#wz-done'))
        ses = docs_under(be, 'yc/sessions/')
        check('import: six sessions written', len(ses) == 6 and all(d['data']['source'] == 'import' for d in ses), len(ses))
        check('import: no schedule made', not (root_data(be).get('schedule') or {}).get('enabled'))
        page.click('#wz-done')
        check('import: setup does not come back', until(lambda: page.is_visible('#pickday')))
    session(pw, be, ALICE, hevy_only, width=390, clock=SAT)

    be = Backend()
    def hevy_plan(page):
        pick_hevy(page)
        page.click('#wz-go')
        check('import + plan: a plan straight away', until(lambda: page.is_visible('#wz-start'), 6))
        txt = page.text_content('#wiz')
        check('import + plan: weights from the history', 'recent best' in txt, txt[:300])
        check('import + plan: bench at about 90% of the recent best', '@ 72.5 kg' in txt, txt)
        check('import + plan: says the history comes along', 'Also imports 6 workouts' in txt)
        page.click('#wz-start')
        until(lambda: page.is_visible('#btn-start'))
        check('import + plan: sessions written', until(lambda: len(docs_under(be, 'yc/sessions/')) == 6))
    session(pw, be, ALICE, hevy_plan, width=390, clock=SAT)

    # ---- the setup screens: defaults, a tap moves on, Back, experience changes the plan
    be = Backend()
    def setup_run(page):
        until(lambda: page.is_visible('#wiz .wz-opt'))
        check('setup: one question on screen', page.locator('#wiz [role=radiogroup]').count() == 1 and 'How many days' in page.text_content('#wz-qh'))
        check('setup: nothing is marked before a tap, and there is no Next', page.locator('#wiz .wz-opt[aria-checked=true]').count() == 0 and page.locator('#wz-go').count() == 0)
        check('setup: first of three steps', page.locator('.wz-dots span.on').count() == 1 and page.locator('.wz-dots span').count() == 3)
        check('setup: no calorie or goal question any more', 'Calories' not in page.text_content('#wiz') and 'goal' not in page.text_content('#wiz').lower())
        words = len(page.text_content('#intro').split())
        check('setup: a short screen (under 60 words)', words < 60, words)
        page.locator('#wiz .wz-opt').nth(3).click()  # 5 days: the tap moves on
        check('setup: a tap answers and moves on', until(lambda: 'Where' in page.text_content('#wz-qh')))
        page.get_by_role('button', name='Go back', exact=True).click()
        check('setup: Back keeps the answer', until(lambda: page.locator('#wiz .wz-opt[aria-checked=true]').text_content() == '5'))
        wz_next(page); wz_next(page)
        check('setup: the third question', until(lambda: 'How long' in page.text_content('#wz-qh')))
        page.locator('#wiz .wz-opt').nth(0).click()  # new to it: builds
        check('setup: the last answer builds the plan', until(lambda: page.is_visible('#wz-start'), 4))
        txt = page.text_content('#wiz')
        check('new lifter: machines, not the barbell squat, goblet squat or Romanian deadlift', 'Leg press' in txt and not any(x in txt for x in ('Barbell bench press', 'Goblet squat', 'Romanian deadlift')), txt[:500])
        check('new lifter: the plan says how it works', 'How this plan works' in txt and 'Most exercises are on machines' in txt, txt[:500])
        check('5 days: upper and lower body, then push, pull and legs', all(x in txt for x in ('Upper A', 'Lower A', 'Push', 'Pull', 'Legs')), txt[:500])
        page.get_by_role('button', name='Change my answers').click()
        check('preview: Change my answers goes back to the questions', until(lambda: page.is_visible('#wz-qh')))
        for _ in range(3): wz_next(page)
        until(lambda: page.is_visible('#wz-start'))
        page.click('#wz-start'); until(lambda: page.is_visible('#btn-start'))
        check('saved: experience and days in the profile', root_data(be)['profile'].get('experience') == 'new' and root_data(be)['profile'].get('days_per_week') == 5, root_data(be)['profile'])
        check('saved: Food will ask about calories', root_data(be).get('ask_cal') is True)
    session(pw, be, ALICE, setup_run, width=390, clock=SAT)

    # ---- a reload in the middle of setup, or while pasting, keeps the answers
    be = Backend()
    def resume_run(page):
        until(lambda: page.is_visible('#wiz .wz-opt'))
        page.locator('#wiz .wz-opt').nth(2).click()   # 4 days
        until(lambda: 'Where' in page.text_content('#wz-qh'))
        page.reload()
        if until(lambda: page.is_visible('#hm-train'), 3): page.click('#hm-train')
        check('reload: back on the second question', until(lambda: page.is_visible('#wz-qh') and 'Where' in page.text_content('#wz-qh')))
        page.get_by_role('button', name='Go back', exact=True).click()
        check('reload: the first answer kept', until(lambda: page.locator('#wiz .wz-opt[aria-checked=true]').text_content() == '4'))
        for _ in range(3): wz_next(page); page.wait_for_timeout(100)
        until(lambda: page.is_visible('#wz-start'))
        page.click('.wz-aibox > summary'); page.click('#wz-ai')
        until(lambda: page.is_visible('#wz-answer'))
        page.reload()
        if until(lambda: page.is_visible('#hm-train'), 3): page.click('#hm-train')
        check('reload: back on the paste step, so the AI answer can still be pasted', until(lambda: page.is_visible('#wz-answer')))
        page.get_by_role('button', name='Go back', exact=True).click()
        check('reload: the plan is still there', until(lambda: page.is_visible('#wz-start')) and 'Upper A' in page.text_content('#wiz'))
        page.click('#wz-start'); until(lambda: page.is_visible('#btn-start'))
        check('saved: the draft is gone', until(lambda: page.evaluate("localStorage.getItem('yc-wiz-draft')") is None))
    session(pw, be, ALICE, resume_run, width=390, clock=SAT)

    # ---- a slow line: the answers to older writes come in after the plan was saved on this phone, and do not bring the setup back
    SLOW = """(() => { const f = window.fetch; window.fetch = async (...a) => { const r = await f(...a);
      if (String(a[0] && a[0].url || a[0]).includes('/rpc/yc_update')) await new Promise((ok) => setTimeout(ok, 400)); return r; }; })();"""
    be = Backend()
    def slow_run(page):
        answer(page); until(lambda: page.is_visible('#wz-start'))
        page.evaluate("() => { window.__again = 0; new MutationObserver(() => { const q = document.querySelector('#wz-qh'); if (q && q.checkVisibility()) window.__again += 1; }).observe(document.body, { childList: true, subtree: true, attributes: true }); }")
        page.click('#wz-start')
        check('slow line: Train opens on the plan', until(lambda: page.is_visible('#btn-start'), 12))
        page.wait_for_timeout(600)
        check('slow line: the setup questions do not come back after the plan is saved', page.evaluate('window.__again') == 0, page.evaluate('window.__again'))
        check('slow line: no draft of the setup is left behind', page.evaluate("localStorage.getItem('yc-wiz-draft')") is None)
        check('slow line: the plan is on the server', root_data(be).get('intro_seen') is True and len(root_data(be)['schedule']['rotation']) == 3, root_data(be))
    session_ok(pw, be, slow_run, 'slow line', width=390, clock=SAT, init=SLOW)

    # ---- I will build my own: no plan, an empty Train that points at the plan, and Food asks about calories once
    be = Backend()
    def own_run(page):
        until(lambda: page.is_visible('.wz-skip'))
        page.click('.wz-skip')
        check('own: Train with no days', until(lambda: page.is_visible('#btn-build')))
        check('own: Build my plan is the main button', 'pop' in page.get_attribute('#btn-build', 'class'))
        page.click('#tab-plan')
        check('own: Plan is empty too, with the same button', until(lambda: page.is_visible('#plan-build')) and page.is_hidden('#week') and page.is_hidden('#plan-view'))
        check('own: no empty month or calendar button', page.is_hidden('#month') and page.is_hidden('.cal-cta'))
        check('own: setup marked seen, calories still to ask', until(lambda: root_data(be).get('intro_seen') is True and root_data(be).get('ask_cal') is True))
        page.click('#tab-food')
        check('Food: asks about calories once', until(lambda: page.is_visible('#fd-askcal')) and 'Count calories too?' in page.text_content('#fd-askcal'))
        check('Food: Create a food is not the main button', 'pop' not in page.get_attribute('#fd-own-new', 'class'))
        page.click('#fd-cal-on')
        check('Food: the answer is saved', until(lambda: (root_data(be).get('settings') or {}).get('show_calories') is True and root_data(be).get('ask_cal') is False))
        check('Food: the question goes away', page.is_hidden('#fd-askcal'))
        page.click('#tab-train')
        page.click('#btn-build')
        check('own: Build my plan opens the setup', until(lambda: page.is_visible('#wz-qh')))
    session(pw, be, ALICE, own_run, width=390, clock=SAT)

    be = Backend()
    seed_root(be)
    def old_user(page):
        page.click('#tab-food'); page.wait_for_timeout(800)
        check('Food: people who set up before are not asked', page.is_hidden('#fd-askcal'))
    session(pw, be, ALICE, old_user, width=390, clock=SAT)

check('nothing left the machine', not EXTERNAL, EXTERNAL[:3])
done()
