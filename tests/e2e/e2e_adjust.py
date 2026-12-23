"""Fix my plan through Adjust my plan: the request says the real schedule (a rotation with repeats, sessions a week) and asks for
only the listed changes with the targets kept; applying keeps the rotation's repeats and the date of every target that did not change.
An answer that changes nothing changes nothing: supersets, rests, notes, an order of your own and fixed days with a workout twice stay, and a grip
version, a copy and an exercise of your own stay themselves. What does change is in the preview. A workout the preview calls new is a new one: the
one it says goes out of the week is still there."""
import re, json
from harness import *

OLD = '2026-10-01'
EX = {'bench': ('Barbell bench press', 'Chest'), 'row': ('Seated cable row', 'Back'), 'squat': ('Squat', 'Legs'), 'curl': ('Alternating dumbbell curl', 'Arms')}
DAYS = {'day-a': ('Day A', [('bench', '60'), ('row', '50')]), 'day-b': ('Day B', [('squat', '80')]), 'day-c': ('Day C', [('curl', '10'), ('row', '50')])}

def seed(be):
    seed_root(be, profile={'experience': 'some', 'session_length': 'medium', 'days_per_week': 4, 'where': 'gym'},
              schedule={'enabled': True, 'mode': 'rotation', 'days': ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'], 'per_week': 3, 'rotation': ['day-a', 'day-b', 'day-a', 'day-c']})
    for k, (nm, g) in EX.items(): seed_exercise(be, k, nm, g)
    for i, (tid, (nm, items)) in enumerate(DAYS.items()):
        seed_template(be, tid, nm, [item(ex, j + 1, 3, '8 to 12', OLD, 120, target=t) for j, (ex, t) in enumerate(items)], order=i, kind='Other', focus='')
    # 9 sessions over the last 34 days: about 1.9 a week, logged for under 5 weeks
    for d in range(2, 37, 4): seed_session(be, days_ago(d), {'bench_1': work_set('bench', 1, 10, 60)}, template='day-a')

ANSWER = {'summary': 'Adds a hinge to Day B.', 'weekdays': ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'], 'days': [
    {'name': 'Day A', 'kind': 'Other', 'focus': '', 'items': [{'ex': 'l04', 'sets': 3, 'reps': '8 to 12', 'target': '60', 'rest_s': 120, 'note': None}, {'ex': 'l14', 'sets': 3, 'reps': '8 to 12', 'target': '50', 'rest_s': 120, 'note': None}]},
    {'name': 'Day B', 'kind': 'Legs', 'focus': '', 'items': [{'ex': 'l42', 'sets': 3, 'reps': '8 to 12', 'target': '85', 'rest_s': 150, 'note': None}, {'ex': 'l50', 'sets': 3, 'reps': '8 to 12', 'target': '', 'rest_s': 120, 'note': None}]},
    {'name': 'Day C', 'kind': 'Other', 'focus': '', 'items': [{'ex': 'l30', 'sets': 3, 'reps': '8 to 12', 'target': '10', 'rest_s': 120, 'note': None}, {'ex': 'l14', 'sets': 3, 'reps': '8 to 12', 'target': '50', 'rest_s': 120, 'note': None}]}]}

def line(be, tid, ex): return next((it for it in (doc(be, 'yc/templates/' + tid) or {}).get('items', []) if it['ex'] == ex), {})

with browse() as pw:
    be = Backend(); seed(be)
    def s1(page):
        on_train(page, '#today-card')
        plan_page(page, 'check')
        card = page.locator('#editor').text_content()
        check('the check counts Day A twice in 4 slots at 3 a week: chest 4.5 sets', 'No hinge' in card, card)
        chest = page.locator('.pc-mus .mbar', has_text='Chest').locator('b').inner_text().split('\n')[0]
        check('chest: 3 sets x 2 of 4 slots x 3 a week = 4.5', chest == '4.5', chest)
        page.click('#pc-fix'); page.wait_for_selector('#wz-adjust', timeout=5000)
        page.click('#wz-go')
        check('web: the paste step', until(lambda: page.is_visible('#wz-answer'), 5))
        page.locator('#wiz .ex-acts .skew').first.click(); page.wait_for_timeout(300)
        req = page.evaluate('navigator.clipboard.readText()')
        check('request: the rotation with its repeats', 'then start again: Day A, Day B, Day A, Day C. About 3 sessions a week' in req, req[:1500])
        check('request: sessions a week from the schedule, and no second number from the profile', 'Sessions a week: 3 in their schedule' in req and 'their profile says' not in req)
        check('request: only the listed changes, targets kept', 'Change only what the list under' in req and 'copy its current target as it is' in req)
        check('request: one per-week number, counted from the first logged session', 'about 1.9 sessions a week' in req and '9 sessions since' in req and 'in 13 weeks' not in req, re.findall(r'.*sessions (?:a week|since).*', req))
        check('request: may move exercises between days to fix frequency', 'move or add exercises between the days' in req)
        check('request: no split rule, no coach line, no mapping', 'Split for' not in req and 'Coach me' not in req and '"mapping"' not in req)
        page.fill('#wz-answer', json.dumps(ANSWER))
        page.locator('#wiz .foot-row .skew').first.click()
        check('preview', until(lambda: page.is_visible('#wz-start'), 5))
        page.click('#wz-start')
        root = lambda: root_data(be)
        check('applied', until(lambda: str(line(be, 'day-b', 'squat').get('target')) == '85' and root().get('schedule_before'), 8))
        check('applied: the rotation keeps Day A twice', root()['schedule'].get('rotation') == ['day-a', 'day-b', 'day-a', 'day-c'], root()['schedule'].get('rotation'))
        check('applied: 3 a week kept', root()['schedule'].get('per_week') == 3, root()['schedule'])
        check('an unchanged target keeps its date', line(be, 'day-a', 'bench').get('target_at') == OLD, line(be, 'day-a', 'bench'))
        check('a changed target gets today', line(be, 'day-b', 'squat').get('target_at') == TODAY and str(line(be, 'day-b', 'squat').get('target')) == '85', line(be, 'day-b', 'squat'))
        check('the new hinge is in Day B', any(it['ex'] not in EX for it in doc(be, 'yc/templates/day-b')['items']), doc(be, 'yc/templates/day-b')['items'])
        # Undo on the toast puts the days and the week back as they were
        check('the toast offers Undo', until(lambda: page.is_visible('#toast button:has-text("Undo")'), 5), page.inner_text('#toast') if page.locator('#toast').count() else '')
        page.click('#toast button:has-text("Undo")')
        check('undo: the changed target is back', until(lambda: str(line(be, 'day-b', 'squat').get('target')) != '85', 8), line(be, 'day-b', 'squat'))
        check('undo: the new hinge is gone from Day B', until(lambda: all(it['ex'] in EX for it in doc(be, 'yc/templates/day-b')['items']), 8), doc(be, 'yc/templates/day-b')['items'])
        check('undo: the week is back', until(lambda: root()['schedule'].get('rotation') == ['day-a', 'day-b', 'day-a', 'day-c'], 8), root()['schedule'])
    session_ok(pw, be, s1, width=390, config={'planCheckOnly': ['alice@example.com']})
    # ---- supersets and exercises that only look like a library one
    be = Backend()
    seed_root(be, profile={'experience': 'some', 'days_per_week': 2, 'where': 'gym'}, schedule={'enabled': True, 'mode': 'rotation', 'days': ['Mon', 'Thu'], 'per_week': 2, 'rotation': ['push', 'pull']})
    seed_exercise(be, 'bench', 'Bench press', library_id='l04'); seed_exercise(be, 'imp-bench', 'Bench Press (Barbell)')
    seed_exercise(be, 'lat-pulldown', 'Lat pulldown', 'Back'); seed_exercise(be, 'lat-pulldown-reverse-grip', 'Lat pulldown (reverse grip)', 'Back', variant_of='lat-pulldown', library_id=None)
    seed_exercise(be, 'raise', 'Lateral raise (cable)', 'Shoulders', 'stack'); seed_exercise(be, 'curl', 'Alternating dumbbell curl', 'Arms')
    seed_template(be, 'push', 'Push day', [item('raise', 1, 3, '12 to 15', OLD, target='4', group='s1'), item('curl', 2, 3, '10 to 15', OLD, target='10', group='s1'), item('bench', 3, 3, '6 to 10', OLD, 150, target='80'), item('imp-bench', 4, 2, '8 to 12', OLD, 120, target='60')], order=1)
    seed_template(be, 'pull', 'Pull day', [item('lat-pulldown', 1, 3, '8 to 12', OLD, 120, target='60'), item('lat-pulldown-reverse-grip', 2, 3, '8 to 12', OLD, 120, target='45')], order=2, kind='Pull')
    def day_of(tid): return [(i['ex'], i['sets'], i['reps'], str(i['target'])) for i in doc(be, 'yc/templates/' + tid)['items']]
    def s2(page):
        was = {t: sorted(day_of(t)) for t in ('push', 'pull')}; ids = sorted(d['path'] for d in docs_under(be, 'yc/exercises/'))
        plan_page(page); page.click('#pl-ai'); page.fill('#wz-adjust', 'rename nothing'); page.click('#wz-go'); page.wait_for_selector('#wz-answer')
        page.locator('#wiz .ex-acts .skew').first.click(); page.wait_for_timeout(300)
        req = page.evaluate('navigator.clipboard.readText()').replace('\r\n', '\n')
        plan = re.search(r'<current_plan>\n(.*?)\n</current_plan>', req, re.S).group(1)
        sent = [[i['ex'] for i in d['items']] for d in json.loads(plan)['days']]
        check('a library exercise goes by its id in the list, every other one by its own', sent[0][2:] == ['l04', 'ex:imp-bench'] and sent[0][0] == 'ex:raise' and sent[1][1] == 'ex:lat-pulldown-reverse-grip' and re.match(r'^l\d+$', sent[1][0]), sent)
        check('those of your own are listed with their body part', 'ex:lat-pulldown-reverse-grip | Lat pulldown (reverse grip) | Back' in req and 'ex:raise | Lateral raise (cable) | Shoulders' in req)
        check('the request says which ones are a superset', '"superset":"s1"' in plan and 'Exercises of a day with the same "superset"' in req)
        page.fill('#wz-answer', plan); page.locator('#wiz .foot-row .skew').first.click()
        check('the same plan back: nothing changes, it says', until(lambda: page.is_visible('#wz-start')) and 'Nothing. Your plan stays as it is.' in page.inner_text('#wiz'), page.inner_text('#wiz')[:500])
        page.click('#wz-start'); until(lambda: root_data(be).get('schedule_before'))
        check('and every exercise is still itself', {t: sorted(day_of(t)) for t in ('push', 'pull')} == was and sorted(d['path'] for d in docs_under(be, 'yc/exercises/')) == ids, (day_of('push'), day_of('pull')))
        push = doc(be, 'yc/templates/push')['items']; at = [i['ex'] for i in push]
        check('the superset is still there, its two next to each other', {i['ex']: i.get('group') for i in push} == {'raise': 's1', 'curl': 's1', 'bench': None, 'imp-bench': None} and abs(at.index('raise') - at.index('curl')) == 1 and [i['order'] for i in push] == [1, 2, 3, 4], push)
        # one of the two goes: no superset of one is left behind
        plan_page(page); page.click('#pl-ai'); page.fill('#wz-adjust', 'no curls'); page.click('#wz-go'); page.wait_for_selector('#wz-answer')
        less = json.loads(plan); less['days'][0]['items'] = [i for i in less['days'][0]['items'] if i['ex'] != sent[0][1]]
        page.fill('#wz-answer', json.dumps(less)); page.locator('#wiz .foot-row .skew').first.click(); page.wait_for_selector('#wz-start'); page.click('#wz-start')
        check('without its partner an exercise is no superset any more', until(lambda: len(day_of('push')) == 3) and not any(i.get('group') for i in doc(be, 'yc/templates/push')['items']), doc(be, 'yc/templates/push')['items'])
    session_ok(pw, be, s2, 'supersets', width=390)
    # ---- a new workout in the place of another: the old one stays under Not in your week, as the preview says
    def ask(page, answer, wish='x'):
        plan_page(page); page.click('#pl-ai'); page.fill('#wz-adjust', wish); page.click('#wz-go'); page.wait_for_selector('#wz-answer')
        page.fill('#wz-answer', json.dumps(answer)); page.locator('#wiz .foot-row .skew').first.click(); page.wait_for_selector('#wz-start')
        return [x for x in page.locator('#wiz .pw-ai:has(> .lab:text-is("What changes"))').inner_text().split('\n')[1:] if x]
    def got(ex, sets=3, reps='8 to 12', target='60', rest=120, note=None, **more): return dict({'ex': ex, 'sets': sets, 'reps': reps, 'target': target, 'rest_s': rest, 'note': note}, **more)
    be = Backend()
    seed_root(be, profile={'experience': 'some', 'days_per_week': 3, 'where': 'gym'}, schedule={'enabled': True, 'mode': 'rotation', 'days': ['Mon', 'Wed', 'Fri'], 'rotation': ['a', 'b', 'c'], 'per_week': 3})
    for k, (nm, g) in EX.items(): seed_exercise(be, k, nm, g)
    seed_template(be, 'a', 'Push', [item('bench', 1, 3, '8 to 12', OLD, 120, target='60')], order=1)
    seed_template(be, 'b', 'Upper B', [item('row', 1, 3, '8 to 12', OLD, 120, target='80', note='Elbows to the hips')], order=2, kind='Other')
    seed_template(be, 'c', 'Legs', [item('squat', 1, 3, '8 to 12', OLD, 120, target='90')], order=3, kind='Legs')
    PULL = {'summary': 'x', 'weekdays': ['Mon', 'Wed', 'Fri'], 'days': [{'name': 'Push', 'kind': 'Push', 'items': [got('l04')]}, {'name': 'Pull', 'kind': 'Pull', 'items': [got('l10', target='')]}, {'name': 'Legs', 'kind': 'Legs', 'items': [got('l42', target='90')]}]}
    def s3(page):
        was = dict(doc(be, 'yc/templates/b')); week = lambda: root_data(be)['schedule']['rotation']
        said = ask(page, PULL)
        check('preview: Pull is new and Upper B goes out of the week', said == ['New day: Pull (Lat pulldown)', 'Upper B moves to Not in your week'], said)
        page.click('#wz-start')
        check('Pull is a workout of its own, in the place of Upper B', until(lambda: len(docs_under(be, 'yc/templates/')) == 4) and until(lambda: week()[0::2] == ['a', 'c'] and (doc(be, 'yc/templates/' + week()[1]) or {}).get('name') == 'Pull'), week())
        check('Upper B is as it was', doc(be, 'yc/templates/b') == was, doc(be, 'yc/templates/b'))
        plan_page(page, 'workouts'); t = page.inner_text('#editor').upper()
        check('and stands under Not in your week', 'UPPER B' in t.split('NOT IN YOUR WEEK')[-1] and 'PULL' in t.split('NOT IN YOUR WEEK')[0], t)
        page.click('#toast button:has-text("Undo")')
        check('undo: the new workout is gone and the week is back', until(lambda: week() == ['a', 'b', 'c'] and len(docs_under(be, 'yc/templates/')) == 3), (week(), len(docs_under(be, 'yc/templates/'))))
        # a save that stopped part way is tried again: the new workout is not made twice
        ask(page, PULL)
        page.evaluate("""() => { const f = window.fetch; let n = 0; window.fetch = (u, o) => (/docs/.test(String(u.url || u)) && String((o || {}).body || '').includes('yc/templates/c') && !n++ ? Promise.reject(new TypeError('no signal')) : f(u, o)); }""")
        page.click('#wz-start'); page.wait_for_selector('#wiz .wz-msg')
        page.get_by_role('button', name='Try again').click()
        until(lambda: week() != ['a', 'b', 'c'])
        check('tried again after a failed save: one Pull', sorted(d['data']['name'] for d in docs_under(be, 'yc/templates/')) == ['Legs', 'Pull', 'Push', 'Upper B'], [d['data']['name'] for d in docs_under(be, 'yc/templates/')])
    session_ok(pw, be, s3, 'a new workout', width=390)

    # ---- an order without a number of workouts a week of its own: Undo of a plan with fewer days brings the old week back whole. And the wish that was carried out is gone from the box
    root_data(be)['schedule'] = {'enabled': True, 'mode': 'rotation', 'days': ['Mon', 'Tue', 'Thu', 'Fri'], 'rotation': ['a', 'b', 'c']}
    def s3b(page):
        per = lambda: root_data(be)['schedule'].get('per_week')
        plan_page(page); page.click('#pl-ai'); page.fill('#wz-adjust', 'Take out Upper B'); page.click('#tab-train') # left open: it waits there
        ask(page, PULL, 'Take out Upper B'); page.click('#wz-start'); check('the plan of three days: three a week', until(lambda: per() == 3), root_data(be)['schedule'])
        page.click('#toast button:has-text("Undo")'); check('Undo: a workout on all four days again', until(lambda: not per() and len(root_data(be)['schedule']['days']) == 4), root_data(be)['schedule'])
        plan_page(page); page.click('#pl-ai'); page.wait_for_selector('#wz-adjust'); check('the box for a new wish is empty', page.input_value('#wz-adjust') == '', page.input_value('#wz-adjust'))
    session_ok(pw, be, s3b, 'undo without a number a week', width=390)

    # ---- a fixed week with a workout twice, rests of their own, one number of reps, an order of their own: the same plan back changes nothing
    be = Backend()
    seed_root(be, profile={'experience': 'some', 'days_per_week': 3, 'where': 'gym'}, schedule={'enabled': True, 'mode': 'fixed', 'week': {'Mon': 'a', 'Tue': '', 'Wed': 'b', 'Thu': '', 'Fri': 'a', 'Sat': '', 'Sun': ''}})
    for k, (nm, g) in EX.items(): seed_exercise(be, k, nm, g)
    seed_exercise(be, 'pushdown', 'Cable triceps pushdown', 'Arms', rest_s=75); seed_exercise(be, 'cuff', 'Shoulder circles', 'Shoulders', 'bw')
    seed_template(be, 'a', 'Day A', [item('cuff', 1, 2, '15', OLD, 30, kind='warmup'), item('curl', 2, 3, '10', OLD, 0, target='10', group='s1'), item('pushdown', 3, 3, '10 to 15', OLD, None, target='20', group='s1'), item('bench', 4, 10, '8', OLD, 60, target='60', note='Feet flat')], order=1, kind='Other', focus='')
    seed_template(be, 'b', 'Day B', [item('squat', 1, 3, '8 to 12', OLD, 60, target='80'), item('row', 2, 3, '8 to 12', OLD, 60, target='50', note='Slow')], order=2, kind='Other', focus='')
    ALL = {'summary': 'x', 'weekdays': ['Mon', 'Wed', 'Fri'], 'days': [
        {'name': 'Day A', 'kind': 'Other', 'focus': '', 'items': [got('ex:cuff', 2, '15', '', 30), got('l30', 3, '10', '10', 0), got('ex:pushdown', 3, '10 to 15', '20', 75), got('l04', 10, '8', '60', 60, 'Feet flat')]},
        {'name': 'Day B', 'kind': 'Other', 'focus': '', 'items': [got('l42', target='80', rest=60), got('l14', target='50', rest=60, note='Slow')]}]}
    def s4(page):
        items = lambda t: doc(be, 'yc/templates/' + t)['items']; week = lambda: {w: t for w, t in root_data(be)['schedule'].get('week', {}).items() if t}
        was = json.dumps([items('a'), items('b')]); fixed = lambda: root_data(be)['schedule']['mode'] == 'fixed'
        said = ask(page, ALL)
        check('the same plan back: nothing changes, it says', said == ['Nothing. Your plan stays as it is.'], said)
        page.click('#wz-start'); page.wait_for_selector('#toast:has-text("Plan updated.")'); settled(page)
        check('and nothing did: rests, supersets, reps, notes and the order', json.dumps([items('a'), items('b')]) == was, (was, json.dumps([items('a'), items('b')])))
        check('the days stay fixed, with Day A twice', fixed() and week() == {'Mon': 'a', 'Wed': 'b', 'Fri': 'a'}, root_data(be)['schedule'])
        # what does change is said
        odd = json.loads(json.dumps(ALL)); a, b = odd['days'][0]['items'], odd['days'][1]['items']
        a[0]['warmup'] = False; a.pop(2); a[2].update(rest_s=150, sets=4, note='Pause low'); b.reverse(); b[0].update(note=None); b[1].update(rest_s=180)
        odd['days'][1]['kind'] = 'Legs'
        said = ask(page, odd)
        check('rests, notes, a warm-up, a superset that ends and another order are said', said == [
            'Day A: Shoulder circles: not a warm-up any more; Alternating dumbbell curl: not a superset any more; Barbell bench press 10 × 8 @ 60 → 4 × 8 @ 60, rest 1:00 → 2:30; − Cable triceps pushdown; new note: Barbell bench press',
            'Day B: Type: Other → Legs; Squat: rest 1:00 → 3:00; another order; note removed: Seated cable row'], said)
        page.click('#wz-start'); until(lambda: len(items('a')) == 3 and items('b')[0]['ex'] == 'row')
        check('and saved like that', [(i['ex'], i['rest_s'], i.get('kind'), i.get('group'), i['note']) for i in items('a') + items('b')] == [('cuff', 30, None, None, None), ('curl', 0, None, None, None), ('bench', 150, None, None, 'Pause low'), ('row', 60, None, None, None), ('squat', 180, None, None, None)], items('a') + items('b'))
        page.click('#toast button:has-text("Undo")'); until(lambda: json.dumps([items('a'), items('b')]) == was)
        # one more weekday, and a third workout: the days stay fixed and the preview says what stands where
        four = json.loads(json.dumps(ALL)); four['weekdays'].append('Sat')
        said = ask(page, four)
        check('one more weekday: the workout whose turn it is', said == ['Training days: Mon, Wed, Fri → Mon, Wed, Fri, Sat', 'Sat: Day B'], said)
        C = {'name': 'Day C', 'kind': 'Other', 'focus': '', 'items': [got('l50', target='')]}
        four['days'].append(C); page.get_by_role('button', name='Go back', exact=True).click()
        said = ask(page, four)
        check('a third workout takes the free day', said[:2] == ['Training days: Mon, Wed, Fri → Mon, Wed, Fri, Sat', 'Sat: Day C'] and said[2].startswith('New day: Day C'), said)
        page.get_by_role('button', name='Go back', exact=True).click()
        three = json.loads(json.dumps(ALL)); three['days'].append(C)
        said = ask(page, three)
        check('on three days: in the place of the second Day A', said[0] == 'Fri: Day A → Day C', said)
        page.click('#wz-start'); until(lambda: week().get('Fri') != 'a')
        check('saved: still fixed days', fixed() and week()['Mon'] == 'a' and week()['Wed'] == 'b' and doc(be, 'yc/templates/' + week()['Fri'])['name'] == 'Day C', root_data(be)['schedule'])
        # more workouts than days: that only works as an order, and the preview says what that means for a missed day
        more = json.loads(json.dumps(three)); more['days'].append({'name': 'Day D', 'kind': 'Other', 'focus': '', 'items': [got('l30', target='')]})
        said = ask(page, more)
        check('more workouts than days: a missed day is done the next time, it says', said[0] == 'Miss a day? Skip it → Do it next time', said)
    session_ok(pw, be, s4, 'nothing changes', width=390)
done()
