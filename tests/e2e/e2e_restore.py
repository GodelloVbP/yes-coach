"""A full backup and back again: the file holds everything, an empty account gets all of it, an account that has data keeps its own and gets only what
is missing, a restore that stops part way is finished by a second one, and a wrong file changes nothing."""
from harness import *
import copy

OLD = (datetime.date.fromisoformat(TODAY) - datetime.timedelta(days=9)).isoformat()
SCHED = {'enabled': True, 'mode': 'rotation', 'days': ['Mon', 'Wed', 'Fri'], 'per_week': 3, 'rotation': ['push', 'pull']}
EGG = {'food': 'nevo:83', 'name': 'Egg', 'g': 50, 'u': 'g', 'meal': 'breakfast', 'at': 1, 'kcal': 65, 'p': 6}
KINDS = ['exercises', 'templates', 'sessions', 'notes', 'weeks', 'food', 'meals', 'myfoods', 'body']

def full():
    be = Backend(); seed_root(be, profile={'experience': 'some', 'where': 'gym'}, schedule=SCHED)
    seed_exercise(be, 'bench', 'Bench press'); seed_exercise(be, 'row', 'Barbell row', 'Back')
    seed_template(be, 'push', 'Push day', [item('bench', 1, 3, target='60')], order=1); seed_template(be, 'pull', 'Pull day', [item('row', 1, 3)], order=2, kind='Pull', focus='Back')
    seed_session(be, OLD, {'bench_1': work_set('bench', 1, 8, 60), 'bench_2': work_set('bench', 2, 7, 60)}, finished_at=5, started_at=1)
    seed_session(be, days_ago(7), {'row_1': work_set('row', 1, 8, 50)}, template='pull', finished_at=5, started_at=1)
    seed_doc(be, 'yc/notes/%s_general' % OLD, {'text': 'Left knee felt sore', 'date': OLD, 'scope': 'general'})
    seed_doc(be, 'yc/weeks/' + MONDAY, {'week': MONDAY, 'moves': {}, 'adds': {}, 'quiet': []})
    seed_food(be, OLD, {'a': EGG, 'b': dict(EGG, name='Bread', food='nevo:246')})
    seed_doc(be, 'yc/meals/usual', {'name': 'My usual', 'items': [EGG], 'n': 3, 'last': 1, 'kcal': 65, 'p': 6})
    seed_doc(be, 'yc/myfoods/nevo-83', {'food': 'nevo:83', 'name': 'Egg', 'aka': {}, 'n': 2, 'last': 1, 'portions': {}})
    seed_doc(be, 'yc/body/' + OLD, {'date': OLD, 'kg': 81.5})
    return be

def stored(be, kinds=KINDS): return {d['path']: d['data'] for d in be.docs if d['path'].split('/')[1:2] and d['path'].split('/')[1] in kinds}
def pick(page, sel, text, name='backup.json'): page.set_input_files(sel, files=[{'name': name, 'mimeType': 'application/json', 'buffer': text.encode()}])
def shown(page): return page.inner_text('#restore-preview')
def to_backup(page): open_more(page); open_fold(page, '#ex-json')

MONDAY = (datetime.date.fromisoformat(OLD) - datetime.timedelta(days=datetime.date.fromisoformat(OLD).weekday())).isoformat()
def as_file(be):
    """The backup of an account. The first part checks that this is what the app writes, so the other parts can run without it."""
    return json.dumps(dict({k: {p.split('/')[2]: v for p, v in stored(be, [k]).items()} for k in KINDS}, app='yes-coach', schema=1, exported_at=now(), root=root_data(be)))
FILE = as_file(full())

if __name__ == '__main__':
  with browse() as pw:
    # ---- the file: straight from the start, without opening Food or Progress first
    src = full()
    def backup(page):
        to_backup(page)
        with page.expect_download(timeout=8000) as dl: page.click('#ex-json')
        text = pathlib.Path(dl.value.path()).read_text(); bk = json.loads(text)
        check('the backup is one file of this app', bk['app'] == 'yes-coach' and dl.value.suggested_filename.endswith('.json'), dl.value.suggested_filename)
        for k in KINDS: check('it holds ' + k, bk[k] == {p.split('/')[2]: v for p, v in stored(src, [k]).items()} and bk[k], (k, bk[k]))
        check('and it has the same parts as the file the other tests restore', set(json.loads(FILE)) == set(bk) and bk['root']['schedule'] == SCHED, sorted(bk))
        pick(page, '#ex-restore', text)
        check('in the same account there is nothing to restore', until(lambda: 'Nothing to restore' in shown(page)), shown(page))
    session_ok(pw, src, backup, 'backup')

    # ---- an empty account: everything comes back as it was
    be = Backend(); seed_root(be)
    def empty(page):
        to_backup(page); pick(page, '#ex-restore', FILE)
        check('it says what will be added', until(lambda: 'This backup adds: 2 workouts' in shown(page)), shown(page))
        for w in ('2 exercises', '2 training days', '1 note', '1 week plan', '1 day of food', '1 saved meal', '1 remembered food', '1 weight entry'): check('and counts ' + w, w in shown(page), shown(page))
        check('nothing is written before you say so', stored(be) == {}, list(stored(be)))
        page.locator('#restore-preview .skew').click()
        check('it says it is done', until(lambda: 'Restored ' in shown(page)), shown(page))
        check('everything is the same as in the old account', stored(be) == stored(src), [p for p in stored(src) if stored(be).get(p) != stored(src)[p]])
        check('the schedule and About you too', root_data(be).get('schedule') == SCHED and root_data(be)['profile']['where'] == 'gym', root_data(be))
    session_ok(pw, be, empty, 'empty account')

    # ---- an account in use: its own data stays, only what is missing comes in; the plan only when it is ticked
    def used():
        be = full(); be.docs = [d for d in be.docs if d['path'] not in ('yc/meals/usual', 'yc/sessions/' + days_ago(7))]
        doc(be, 'yc/sessions/' + OLD)['sets'] = {'bench_1': work_set('bench', 1, 12, 40)}
        doc(be, 'yc/food/' + OLD)['entries'] = {'a': dict(EGG, g=100, kcal=130)}
        doc(be, 'yc/templates/push')['name'] = 'Chest day'
        return be
    be = used()
    def partly(page):
        to_backup(page); pick(page, '#ex-restore', FILE)
        check('only what is missing is counted', until(lambda: '1 workout, 1 set in existing workouts, 1 saved meal, 1 food entry in existing days' in shown(page)), shown(page))
        check('it asks about the plan by itself', '1 training day goes back to how it was.' in shown(page) and page.is_checked('#rs-plan'), shown(page))
        page.uncheck('#rs-plan'); page.locator('#restore-preview .skew').click(); until(lambda: 'Restored 4 items.' in shown(page))
        sets, food = doc(be, 'yc/sessions/' + OLD)['sets'], doc(be, 'yc/food/' + OLD)['entries']
        check('a set you have is not overwritten, the missing one is added', sets['bench_1']['reps'] == 12 and sets['bench_1']['load'] == 40 and sets['bench_2']['reps'] == 7, sets)
        check('the same for food', food['a']['g'] == 100 and food['b']['name'] == 'Bread', food)
        check('the plan stays when it is not ticked', doc(be, 'yc/templates/push')['name'] == 'Chest day')
        page.set_input_files('#ex-restore', files=[]); pick(page, '#ex-restore', FILE)
        check('the second time only the plan is left', until(lambda: 'This backup adds' not in shown(page) and 'goes back to how it was' in shown(page)), shown(page))
        page.locator('#restore-preview .skew').click()
        check('ticked: the day is as it was', until(lambda: doc(be, 'yc/templates/push')['name'] == 'Push day'), doc(be, 'yc/templates/push'))
    session_ok(pw, be, partly, 'account in use')

    # ---- the connection drops part way: it says so, and the same file finishes the job
    be = Backend(); seed_root(be)
    def broken(page):
        to_backup(page); n = {'left': 5}
        def drop(route):
            if route.request.method in ('POST', 'PATCH'):
                if n['left'] <= 0: route.abort(); return
                n['left'] -= 1
            route.fallback()
        page.route('**/rest/v1/**', drop); pick(page, '#ex-restore', FILE); until(lambda: 'This backup adds' in shown(page))
        page.locator('#restore-preview .skew').click()
        check('it says that it stopped, and what to do', until(lambda: 'Restore stopped after' in shown(page) and 'Pick the file again to finish' in shown(page), 20), shown(page))
        part = copy.deepcopy(stored(be)); check('part of it is in', 0 < len(part) < len(stored(src)), len(part))
        page.unroute('**/rest/v1/**', drop); page.set_input_files('#ex-restore', files=[]); pick(page, '#ex-restore', FILE); until(lambda: 'This backup adds' in shown(page))
        page.locator('#restore-preview .skew').click()
        check('the second time everything is in', until(lambda: stored(be) == stored(src), 15), [p for p in stored(src) if stored(be).get(p) != stored(src)[p]])
    session(pw, be, ALICE, broken)

    # ---- a new account can start with the backup: no questions, everything is there
    be = Backend()
    def first(page):
        until(lambda: page.is_visible('#wz-import')); page.click('#wz-import'); came_from(page, 'Yes Coach backup'); pick(page, '#wz-file', 'nothing'); page.wait_for_timeout(300)
        page.click('#wz-go'); check('a wrong file: it says so', until(lambda: 'not a yes coach! backup' in page.inner_text('#wiz').lower()), page.inner_text('#wiz'))
        page.locator('#wiz button:has-text("Back")').first.click(); until(lambda: page.locator('#wz-file').count() == 1); pick(page, '#wz-file', FILE); page.wait_for_timeout(300); page.click('#wz-go')
        check('from the first screen: everything is in', until(lambda: stored(be) == stored(src), 15), [p for p in stored(src) if stored(be).get(p) != stored(src)[p]])
        check('and the setup is over', until(lambda: page.locator('#wz-go').count() == 0 or page.is_hidden('#wz-go')) and root_data(be).get('intro_seen') is True and root_data(be).get('schedule') == SCHED, root_data(be))
    session_ok(pw, be, first, 'first start')

    # ---- an account that has answered the setup questions: units and About you come back field by field, and an answer you gave stays
    bk = json.loads(FILE); bk['root'].update(settings={'tz': 'America/New_York', 'lang': 'fr', 'sched_v': 9, 'pin_v': 9, 'weight_unit': 'lb', 'run_unit': 'mi', 'plates_lb': [45, 25, 10], 'show_calories': False},
        profile={'experience': 'years', 'where': 'home', 'days_per_week': 5, 'sex': 'female', 'age': 41, 'height_cm': 170, 'goal': 'muscle'}, nutrition={'kcal': 2100, 'protein': 140})
    be = Backend(); seed_root(be, profile={'experience': 'new', 'where': 'gym', 'days_per_week': 3}, settings={'show_calories': True}, nutrition={'protein': 120})
    def fields(page):
        until(lambda: root_data(be).get('settings', {}).get('tz')); mine = dict(root_data(be)['settings'])
        to_backup(page); pick(page, '#ex-restore', json.dumps(bk))
        check('the settings it adds are counted: a schedule, 3 settings, 4 of About you, 1 goal', until(lambda: '9 settings' in shown(page)), shown(page))
        page.locator('#restore-preview .skew').click(); until(lambda: 'Restored ' in shown(page))
        r = root_data(be)
        check('the units are back, what this device fills in and what you chose here stays', r['settings'] == dict(mine, weight_unit='lb', run_unit='mi', plates_lb=[45, 25, 10]) and mine['show_calories'] is True, (mine, r['settings']))
        check('About you is filled in, your own answers stay', r['profile'] == {'experience': 'new', 'where': 'gym', 'days_per_week': 3, 'sex': 'female', 'age': 41, 'height_cm': 170, 'goal': 'muscle'}, r['profile'])
        check('the same for the food goals', r['nutrition'] == {'kcal': 2100, 'protein': 120}, r['nutrition'])
        page.set_input_files('#ex-restore', files=[]); pick(page, '#ex-restore', json.dumps(bk))
        check('the second time there is nothing left', until(lambda: 'Nothing to restore' in shown(page)), shown(page))
    session_ok(pw, be, fields, 'field by field')
    # a target the person took away (null) stays away; one that was never filled in comes along
    be = Backend(); seed_root(be, profile={'experience': 'new', 'where': 'gym', 'days_per_week': 3}, settings={'show_calories': True}, nutrition={'protein': 120, 'kcal': None})
    def emptied(page):
        to_backup(page); pick(page, '#ex-restore', json.dumps(bk)); until(lambda: 'settings' in shown(page)); page.locator('#restore-preview .skew').click()
        check('a calorie target that was taken away does not come back', until(lambda: root_data(be)['profile'].get('sex') == 'female') and root_data(be)['nutrition'].get('kcal') is None, root_data(be)['nutrition'])
    session_ok(pw, be, emptied, 'a target taken away')

    # ---- the other doors: with training days of your own you first see what changes, and the plan is asked about
    be = used()
    def import_page(page):
        until(lambda: root_data(be).get('sched_hist') and (root_data(be).get('settings') or {}).get('tz')); was = copy.deepcopy(be.docs)
        open_more(page); page.click('#more-import'); page.locator('#imp .q-b:has-text("Yes Coach backup")').click()
        check('it says that you see it first', 'You see what it adds before anything changes.' in page.inner_text('#imp-new-how'), page.inner_text('#imp-new-how'))
        pick(page, '#imp-new-file', FILE)
        check('More, Import: the backup page with what it adds', until(lambda: page.is_visible('#restore-preview') and '1 workout, 1 set in existing workouts' in shown(page)) and page.is_visible('#rs-plan'), page.inner_text('#v-settings')[:300])
        check('and nothing has changed yet', be.docs == was)
        page.uncheck('#rs-plan'); page.locator('#restore-preview .skew').click(); until(lambda: 'Restored 4 items.' in shown(page))
        check('without the tick your plan stays', doc(be, 'yc/templates/push')['name'] == 'Chest day' and doc(be, 'yc/sessions/' + days_ago(7)) is not None)
    session_ok(pw, be, import_page, 'import page')
    be = used()
    def plan_door(page):
        until(lambda: root_data(be).get('sched_hist') and (root_data(be).get('settings') or {}).get('tz')); was = copy.deepcopy(be.docs)
        open_more(page); page.click('#more-import'); page.click('#imp-to-plan')
        until(lambda: page.is_visible('#wz-import')); page.click('#wz-import'); came_from(page, 'Yes Coach backup'); pick(page, '#wz-file', FILE); page.wait_for_timeout(300); page.click('#wz-go')
        check('Make a new plan, with the backup: the same page', until(lambda: page.is_visible('#restore-preview') and page.is_visible('#rs-plan')), page.inner_text('body')[:300])
        check('and nothing has changed yet there either', be.docs == was)
    session_ok(pw, be, plan_door, 'new plan')

    # ---- two exercises became one after the backup was made: their sets are here already, under the other name, and do not come back beside them
    TWO = json.loads(FILE); D = days_ago(20); D2 = days_ago(16)
    TWO['exercises']['imp-bench'] = dict(TWO['exercises']['bench'], name='Bench Press (Barbell)')
    TWO['templates']['push']['items'] = TWO['templates']['push']['items'] + [item('imp-bench', 2, 2)]
    TWO['notes']['%s_imp-bench' % D] = {'text': 'Grip a bit wider', 'date': D, 'about': 'imp-bench', 'about_label': 'Bench Press (Barbell)'}
    for d in (D, D2): TWO['sessions'][d] = dict(TWO['sessions'][OLD], date=d, sets={'bench_1': work_set('bench', 1, 8, 60), 'imp-bench_1': work_set('imp-bench', 1, 10, 50), 'imp-bench_2': work_set('imp-bench', 2, 9, 50)})
    def merged(noted):
        be = full()
        seed_session(be, D, {'bench_1': work_set('bench', 1, 8, 60), 'bench_2': work_set('bench', 2, 10, 50), 'bench_3': work_set('bench', 3, 9, 50)}, finished_at=5, started_at=1)
        if noted: doc(be, 'yc/exercises/bench')['merged_from'] = ['imp-bench']
        return be
    for noted in (True, False):
        be = merged(noted)
        def after_merge(page):
            to_backup(page); pick(page, '#ex-restore', json.dumps(TWO))
            check('after a merge: only the workout that is not here and the note', until(lambda: 'This backup adds: 1 workout, 1 note.' in shown(page)), shown(page))
            page.locator('#restore-preview .skew').click(); until(lambda: 'Restored ' in shown(page))
            loads = lambda d: [(k, st['ex'], st['n'], st['reps'], st['load']) for k, st in sorted(doc(be, 'yc/sessions/' + d)['sets'].items())]
            want = [('bench_1', 'bench', 1, 8, 60), ('bench_2', 'bench', 2, 10, 50), ('bench_3', 'bench', 3, 9, 50)]
            check('every set is there once', loads(D) == want and loads(D2) == want, (loads(D), loads(D2)))
            check('the exercise that is gone stays gone, also in the plan', doc(be, 'yc/exercises/imp-bench') is None and [i['ex'] for i in doc(be, 'yc/templates/push')['items']] == ['bench'])
            check('its note is with the other one', (doc(be, 'yc/notes/%s_bench' % D) or {}).get('about') == 'bench' and doc(be, 'yc/notes/%s_imp-bench' % D) is None)
        session_ok(pw, be, after_merge, 'after a merge' if noted else 'after an old merge')

    # ---- a file that is not a backup
    be = full()
    def wrong(page):
        to_backup(page); until(lambda: root_data(be).get('sched_hist') and (root_data(be).get('settings') or {}).get('tz')); was = copy.deepcopy(be.docs)  # at the start the app begins its own schedule history
        for text in ('not json', '{"app":"other","sessions":{}}', '[]', '{"app":"yes-coach"}'):
            page.set_input_files('#ex-restore', files=[]); page.evaluate("document.querySelector('#restore-preview').replaceChildren()"); pick(page, '#ex-restore', text)
            check('not a backup: ' + text, until(lambda: 'not a Yes Coach! backup' in shown(page)) and page.locator('#restore-preview .skew').count() == 0, shown(page))
        check('and nothing changed', be.docs == was)
    session_ok(pw, be, wrong, 'wrong file')
  done()
