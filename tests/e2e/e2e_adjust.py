"""Fix my plan through Adjust my plan: the request says the real schedule (a rotation with repeats, sessions a week) and asks for
only the listed changes with the targets kept; applying keeps the rotation's repeats and the date of every target that did not change.
An answer that changes nothing changes nothing: supersets stay, and a grip version, a copy and an exercise of your own stay themselves."""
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
done()
