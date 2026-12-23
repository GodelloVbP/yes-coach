"""Imports keep the measure of the file, and two copies of one exercise can be merged. A version of an exercise is one of its own."""
import datetime
from harness import *
WHOLE = True  # the scenarios hand state to each other, so the runner does not split this file

SAT = datetime.datetime(2026, 11, 7, 10, 0)
TODAY = SAT.date().isoformat()

HEAD = '"title","start_time","end_time","description","exercise_title","superset_id","exercise_notes","set_index","set_type","weight_kg","reps","distance_km","duration_seconds","rpe"'
def csv(*names):
    rows = [HEAD]
    for day in ('5', '12'):
        when = '"%s Oct 2026, 18:00"' % day
        for nm in names:
            for k in range(3):
                rows.append(','.join(['"Legs"', when, when, '""', '"%s"' % nm, '""', '""', str(k), '"normal"', '25', '10', '""', '""', '""']))
    return '\n'.join(rows)

def import_history(page, text):
    until(lambda: page.is_visible('#wz-import')); page.click('#wz-import')
    came_from(page, 'Hevy')
    page.set_input_files('#wz-file', files=[{'name': 'w.csv', 'mimeType': 'text/csv', 'buffer': text.encode()}])
    until(lambda: 'w.csv' in page.text_content('#wiz'))
    page.click('#wz-history')

with browse() as pw:
    # ---- 1. an import keeps kg, also for a machine
    be = Backend()
    def s1(page):
        import_history(page, csv('Leg Extension (Machine)', 'Squat (Barbell)'))
        check('import: both sessions are written', until(lambda: len(docs_under(be, 'yc/sessions/')) == 2))
        ex = {d['path'].split('/')[-1]: d['data'] for d in docs_under(be, 'yc/exercises/')}
        check('import: a machine exercise is counted in kg, as the file has it', ex.get('leg-extension', {}).get('unit') == 'kg' and ex['leg-extension'].get('library_id') == 'l45', ex)
        units = {st['unit'] for d in docs_under(be, 'yc/sessions/') for st in d['data']['sets'].values()}
        check('import: the sets are stored as kg', units == {'kg:total'}, units)
    session_ok(pw, be, s1, 'import', width=390, clock=SAT)

    # ---- 2. a library exercise you already have, with no logged sets, is switched to kg so the history shows
    be = Backend()
    seed_exercise(be, 'leg-extension', 'Leg extension', 'Legs', 'stack', library_id='l45', rest_s=75)
    def s2(page):
        import_history(page, csv('Leg Extension (Machine)'))
        check('import: your empty pin exercise becomes kg', until(lambda: (doc(be, 'yc/exercises/leg-extension') or {}).get('unit') == 'kg'), doc(be, 'yc/exercises/leg-extension'))
        check('import: and the history lands on it, no second exercise', until(lambda: len(docs_under(be, 'yc/sessions/')) == 2) and len(docs_under(be, 'yc/exercises/')) == 1 and all(st['ex'] == 'leg-extension' for d in docs_under(be, 'yc/sessions/') for st in d['data']['sets'].values()))
    session_ok(pw, be, s2, 'empty pin', width=390, clock=SAT)

    # ---- 3. merging two copies
    be = Backend()
    seed_root(be)
    seed_exercise(be, 'imp-leg-extension-machine', 'Leg Extension (Machine)', 'Legs')
    seed_exercise(be, 'leg-extension', 'Leg extension', 'Legs', 'stack', library_id='l45', rest_s=75)
    seed_exercise(be, 'bench', 'Bench press')
    seed_template(be, 'legs', 'Legs', [item('leg-extension', 1, 3, '10', TODAY, 75), item('imp-leg-extension-machine', 2, 3, '10', TODAY, 75), item('bench', 3, 3, '8', TODAY)], kind='Legs', focus='')
    kg = lambda ex, n: {'ex': ex, 'n': n, 'order': n, 'kind': 'work', 'reps': 10, 'load': 25, 'rir': None, 'note': None, 'done': True, 'at': 0, 'ticked_at': 0, 'unit': 'kg:total'}
    for day in ('2026-10-05', '2026-10-12'):
        seed_session(be, day, {'imp-leg-extension-machine_%d' % n: kg('imp-leg-extension-machine', n) for n in (1, 2, 3)}, None, source='import', split='Legs', label='Imported', note=None, started_at=0)
    be.docs.append({'path': 'yc/sessions/2026-11-05', 'data': {'date': '2026-11-05', 'template': 'legs', 'split': 'Legs', 'label': 'Legs', 'note': None, 'started_at': 1, 'finished_at': 2, 'sets': {
        'leg-extension_1': {'ex': 'leg-extension', 'n': 1, 'order': 1, 'kind': 'work', 'reps': 15, 'load': 25, 'rir': None, 'note': None, 'done': True, 'at': 1, 'ticked_at': 1, 'unit': 'stack:'},
        'bench_1': {'ex': 'bench', 'n': 1, 'order': 2, 'kind': 'work', 'reps': 8, 'load': 60, 'rir': None, 'note': None, 'done': True, 'at': 1, 'ticked_at': 1, 'unit': 'kg:total'}}}})
    be.docs.append({'path': 'yc/notes/2026-11-05_imp-leg-extension-machine', 'data': {'text': 'seat on 4', 'about': 'imp-leg-extension-machine', 'about_label': 'Leg Extension (Machine)', 'date': '2026-11-05', 'at': 'x', 'status': 'new'}})
    before = json.dumps(dict({k: {d['path'].split('/')[2]: d['data'] for d in docs_under(be, 'yc/%s/' % k)} for k in ('exercises', 'templates', 'sessions', 'notes')}, app='yes-coach', schema=1, exported_at='2026-11-06T10:00:00Z', root={}))
    def s3(page):
        page.wait_for_selector('#tab-exercises', state='attached')
        page.evaluate("document.querySelector('#tab-exercises').click()"); page.wait_for_selector('#xl-list .xl-row', timeout=8000)
        page.fill('#xl-search', 'leg extension'); page.wait_for_timeout(300)
        rows = page.locator('#xl-list .xl-row:visible')
        names = rows.all_inner_texts()
        check('the two copies show as one row, with both counted', any(t.upper().startswith('LEG EXTENSION') and '3 workouts' in t for t in names), names)
        rows.filter(has_text='Leg extension').first.click()
        check('it says they look like the same exercise', until(lambda: 'Leg Extension (Machine), which looks like the same exercise' in page.text_content(XL)), page.text_content(XL)[:300])
        page.click('#xl-merge-open')
        check('the other copy is preselected', page.eval_on_selector('#xl-merge-from', 'e => e.value') == 'imp-leg-extension-machine')
        check('kg is preselected, because most sets were logged in it', page.eval_on_selector('#xl-merge-measure', 'e => e.value') == 'kg:total')
        page.click('#xl-merge-go')
        check('it asks first and says what happens', until(lambda: page.is_visible('#xl-merge-yes')) and 'cannot be undone' in page.text_content(XL))
        check('it does not offer a backup as the way back', 'backup' not in page.text_content(XL).lower(), page.text_content(XL)[-300:])
        page.click('#xl-merge-yes')
        check('the duplicate is gone', until(lambda: doc(be, 'yc/exercises/imp-leg-extension-machine') is None))
        ex = doc(be, 'yc/exercises/leg-extension')
        check('the kept exercise is counted in kg', ex['unit'] == 'kg' and ex.get('library_id') == 'l45', ex)
        check('and it knows which one went into it', ex.get('merged_from') == ['imp-leg-extension-machine'], ex)
        old = [st for d in docs_under(be, 'yc/sessions/') for st in d['data']['sets'].values() if st['ex'] == 'imp-leg-extension-machine']
        check('no set points at the old exercise', not old, old)
        mine = {d['path'].split('/')[-1]: sorted(st['n'] for st in d['data']['sets'].values() if st['ex'] == 'leg-extension') for d in docs_under(be, 'yc/sessions/')}
        check('the imported sets moved, numbered after the existing ones', mine['2026-10-05'] == [1, 2, 3] and mine['2026-10-12'] == [1, 2, 3] and mine['2026-11-05'] == [1], mine)
        kept = doc(be, 'yc/sessions/2026-11-05')['sets']['leg-extension_1']
        check('a pin set keeps its own measure, so it is not mixed into the kg trend', kept['unit'] == 'stack:' and kept['reps'] == 15)
        items = [it['ex'] for it in doc(be, 'yc/templates/legs')['items']]
        check('the training day lists it once, in order', items == ['leg-extension', 'bench'] and [it['order'] for it in doc(be, 'yc/templates/legs')['items']] == [1, 2], items)
        note = doc(be, 'yc/notes/2026-11-05_leg-extension')
        check('the note moved with it', note and note['about'] == 'leg-extension' and note['text'] == 'seat on 4' and doc(be, 'yc/notes/2026-11-05_imp-leg-extension-machine') is None, note)
        # the history now shows as Previous in a workout
        page.click('#tab-train'); page.wait_for_selector('#btn-start', timeout=8000)
    session_ok(pw, be, s3, 'merge', width=390, clock=SAT)

    # ---- 4. Previous shows after the merge
    def s4(page):
        page.wait_for_selector('#btn-start', timeout=8000); page.click('#btn-start')
        page.wait_for_selector('.set', timeout=8000); page.wait_for_timeout(500)
        first = page.evaluate("document.querySelector('.set').innerText.replace(/\\s+/g, ' ').trim()")
        check('the first workout after the merge shows the old weights as Previous', ('25 kg × 10' in page.inner_text('.eb-last')), first + page.inner_text('.ex-brief'))
    session_ok(pw, be, s4, 'previous', width=390, clock=SAT)

    # ---- 4b. a backup from before the merge adds nothing: every set of it is here already
    def s4b(page):
        open_more(page); open_fold(page, '#ex-json')
        page.set_input_files('#ex-restore', files=[{'name': 'b.json', 'mimeType': 'application/json', 'buffer': before.encode()}])
        check('a backup from before the merge brings nothing back twice', until(lambda: 'Nothing to restore' in page.inner_text('#restore-preview')), page.inner_text('#restore-preview'))
    session_ok(pw, be, s4b, 'backup from before', width=390, clock=SAT)

    # ---- 5. the pin note and a blocked merge
    be = Backend()
    seed_root(be)
    seed_exercise(be, 'a', 'Row', 'Back')
    def s5(page):
        page.evaluate("document.querySelector('#tab-exercises').click()"); page.wait_for_selector('#xl-new', timeout=8000)
        page.click('#xl-new'); page.select_option('#xl-f-unit', 'stack')
        check('choosing pin says what pin is', 'weight stack' in page.inner_text('#xl-unit-note') and 'like kg' in page.inner_text('#xl-unit-note') and page.is_visible('#xl-unit-note'), page.inner_text('#xl-unit-note'))
        page.select_option('#xl-f-unit', 'kg')
        check('and the note goes away for kg', not page.is_visible('#xl-unit-note'))
        page.fill('#xl-search', 'row'); page.wait_for_timeout(200)
        page.locator('#xl-list .xl-row:visible').filter(has_text='Row').first.click()
        check('a lone exercise has nothing to merge into', page.locator('#xl-merge-open').count() == 0)
    session_ok(pw, be, s5, 'pin note', width=390, clock=SAT)

    # ---- 6. the confirmation is translated, with the exercise names kept as they are
    be = Backend()
    seed_root(be)
    seed_exercise(be, 'a', 'Zottman curl', 'Arms')
    seed_exercise(be, 'b', 'Zottman curls', 'Arms')
    def s6(page):
        page.evaluate("document.querySelector('#tab-exercises').click()"); page.wait_for_selector('#xl-list .xl-row', timeout=8000)
        page.fill('#xl-search', 'zottman'); page.wait_for_timeout(300)
        page.locator('#xl-list .xl-row:visible').first.click()
        page.click('#xl-merge-open'); page.click('#xl-merge-go')
        until(lambda: page.is_visible('#xl-merge-yes'))
        t = page.text_content(XL)
        check('French: the question is in French and names the exercises', 'Fusionner Zottman' in t and 'Impossible d\'annuler' in t and 'Make a Full backup' not in t, t[-420:])
    session_ok(pw, be, s6, 'French merge', width=390, clock=SAT, lang='fr')

    # ---- 7. a machine whose pin numbers turned out to be kg (its sets still say stack), with its own note, step and rest, added by hand to an old workout
    be = Backend()
    seed_root(be, settings={'pin_v': 1})
    seed_exercise(be, 'mine', 'Leg press machine', 'Legs', pin_kg=True, load_basis='total', prev_unit='stack', my_note='seat 4, no swinging', inc=5, rest_s=150, warmup=True)
    seed_exercise(be, 'gym', 'Leg press machine (gym)', 'Legs', load_basis='total', my_note='Feet high')
    seed_exercise(be, 'bench', 'Bench press')
    seed_template(be, 'legs', 'Legs', [item('gym', 1, 3, '10', TODAY)], kind='Legs', focus='')
    seed_template(be, 'push', 'Push', [item('bench', 1, 3, '8', TODAY)], order=2)
    pin = lambda n, load, **kw: work_set('mine', n, 10, load, **dict({'unit': 'stack'}, **kw))
    seed_session(be, '2026-10-05', {'mine_1': pin(1, 61.3), 'mine_2': {k: v for k, v in pin(2, 61.3).items() if k != 'unit'}}, 'legs', finished_at=5)
    seed_session(be, '2026-10-12', {'mine_1': pin(1, 66.3), 'mine_2': pin(2, 66.3), 'bench_1': work_set('bench', 1)}, 'push', finished_at=5, added={'mine': True}, order=['mine', 'bench'], rows={'mine': 2, 'bench': 1}, skipped={'mine': False})
    seed_session(be, '2026-10-19', {'bench_1': work_set('bench', 1)}, 'push', finished_at=5, added={'mine': True}, order=['bench', 'mine'])
    seed_session(be, '2026-10-20', {'gym_1': work_set('gym', 1, 8, 70, unit='kg:total')}, 'legs', finished_at=5)
    # Replace in the workout of the plan: the one of the plan taken off for that day, the other in its place
    seed_session(be, '2026-10-06', {'mine_1': pin(1, 66.3)}, 'legs', finished_at=5, added={'mine': True}, skipped={'gym': True}, order=['mine'])
    seed_session(be, '2026-10-07', {'bench_1': work_set('bench', 1)}, 'legs', finished_at=5, added={'mine': False}, skipped={'gym': True})
    old = json.dumps(dict({k: {d['path'].split('/')[2]: d['data'] for d in docs_under(be, 'yc/%s/' % k)} for k in ('exercises', 'templates', 'sessions', 'notes')}, app='yes-coach', schema=1, exported_at='2026-11-06T10:00:00Z', root={}))
    ses = lambda d: doc(be, 'yc/sessions/' + d)
    def s7(page):
        page.wait_for_selector('#tab-exercises', state='attached')
        page.evaluate("document.querySelector('#tab-exercises').click()"); page.wait_for_selector('#xl-list .xl-row', timeout=8000)
        page.fill('#xl-search', 'leg press machine (gym)'); page.wait_for_timeout(300)
        page.locator('#xl-list .xl-row:visible').filter(has_text='(gym)').first.click()
        page.click('#xl-merge-open'); page.select_option('#xl-merge-from', 'mine'); page.select_option('#xl-merge-measure', 'kg:total')
        page.click('#xl-merge-go'); until(lambda: page.is_visible('#xl-merge-yes')); page.click('#xl-merge-yes')
        check('7: merged', until(lambda: doc(be, 'yc/exercises/mine') is None))
        units = [st.get('unit') for d in ('2026-10-05', '2026-10-12') for st in ses(d)['sets'].values() if st['ex'] == 'gym']
        check('7: the sets that counted as kg say kg now', units == ['kg:total'] * 4, units)
        ex = doc(be, 'yc/exercises/gym')
        check('7: the note, the step, the rest and the warm-up come along', ex.get('my_note') == 'Feet high\nseat 4, no swinging' and ex.get('inc') == 5 and ex.get('rest_s') == 150 and ex.get('warmup') is True, ex)
        d = ses('2026-10-12')
        check('7: added, order and rows of the old workout name the one that stayed', d['added'] == {'gym': True} and d['order'] == ['gym', 'bench'] and d['rows'] == {'gym': 2, 'bench': 1} and d['skipped'] == {'gym': False}, d)
        d = ses('2026-10-19')
        check('7: also where it stood without a set', d['added'] == {'gym': True} and d['order'] == ['bench', 'gym'], d)
        d = ses('2026-10-06'); check('7: put in the place of the one that stays: it is on the page of that workout, not taken off', not (d.get('skipped') or {}).get('gym') and [s['ex'] for s in d['sets'].values()] == ['gym'], d)
        d = ses('2026-10-07'); check('7: taken off, and the other was not there: still taken off', d['skipped'] == {'gym': True}, d)
        page.click('#tab-progress'); page.wait_for_selector('#plist .prow')
        row = page.locator('#plist .prow', has_text='Leg press').first.inner_text()
        check('7: Progress goes on from its workouts', '70 kg × 8' in row and '+3.7 kg' in row, row)
    session_ok(pw, be, s7, 'merge a pin that is kg', width=390, clock=SAT)
    # a workout that is gone here comes back from a backup from before the merge under the one that stayed, in kg; the rest is here already
    be.docs = [x for x in be.docs if x['path'] != 'yc/sessions/2026-10-05']
    def s8(page):
        open_more(page); open_fold(page, '#ex-json')
        page.set_input_files('#ex-restore', files=[{'name': 'b.json', 'mimeType': 'application/json', 'buffer': old.encode()}])
        until(lambda: '1 workout' in page.inner_text('#restore-preview'))
        check('8: only the missing workout is offered', '1 workout' in page.inner_text('#restore-preview') and '1 exercise' not in page.inner_text('#restore-preview'), page.inner_text('#restore-preview'))
        page.locator('#restore-preview button', has_text='Restore').first.click()
        check('8: it is back under the exercise that stayed, in kg', until(lambda: ses('2026-10-05') is not None) and {(st['ex'], st.get('unit')) for st in ses('2026-10-05')['sets'].values()} == {('gym', 'kg:total')}, ses('2026-10-05'))
    session_ok(pw, be, s8, 'restore after that merge', width=390, clock=SAT)

    # ---- 9. a version is an exercise of its own: a grip version, and one of your own with something in brackets
    be = Backend()
    seed_root(be, schedule={'enabled': True, 'mode': 'rotation', 'days': ['Mon', 'Thu'], 'rotation': ['pull'], 'per_week': 2})
    seed_exercise(be, 'pull-up', 'Pull-up', 'Back', 'bw', library_id='l11'); seed_exercise(be, 'pull-up-reverse-grip', 'Pull-up (reverse grip)', 'Back', 'bw', library_id=None, variant_of='pull-up')
    seed_exercise(be, 'bench', 'Barbell bench press'); seed_template(be, 'pull', 'Pull day', [item('pull-up-reverse-grip', 1, 3, '6 to 10')], kind='Pull', focus='Back')
    for d in ('2026-11-02', '2026-11-04', '2026-11-05'): seed_session(be, d, {'pull-up-reverse-grip_1': {'ex': 'pull-up-reverse-grip', 'n': 1, 'done': True, 'reps': 8, 'load': None, 'kind': 'work', 'unit': 'bw', 'order': 1, 'at': 1}}, 'pull')
    def s9(page):
        page.evaluate("document.querySelector('#tab-exercises').click()"); page.wait_for_selector('#xl-list .xl-row', timeout=8000)
        def found(q):
            page.fill('#xl-search', q); page.wait_for_timeout(300)
            return [' '.join(t.split()) for t in page.locator('#xl-list .xl-row:visible').all_inner_texts()]
        def one(name):
            page.locator('#xl-list .xl-row:visible', has=page.get_by_text(name, exact=True)).first.click(); page.wait_for_selector(XL, state='visible'); page.wait_for_timeout(200)
            t = page.text_content(XL); page.go_back(); page.wait_for_selector('#xl-list', state='visible'); return t
        grip = [r for r in found('reverse grip') if r.upper().startswith('PULL-UP (REVERSE GRIP)')]
        check('a grip version is found by its name, with its own workouts', len(grip) == 1 and '3 workouts' in grip[0], grip)
        t = one('Pull-up (reverse grip)')
        check('its page has the workout it is in', 'Pull day' in t and 'Not yet' not in t, t[:400])
        check('and does not call the plain one the same exercise', 'looks like the same exercise' not in t, t[-300:])
        base = [r for r in found('pull-up') if r.upper().startswith('PULL-UP BACK')]
        check('the plain exercise does not count those workouts', len(base) == 1 and 'workout' not in base[0], base)
        t = one('Pull-up'); check('nor does its page want to merge the two', 'looks like the same exercise' not in t, t[-300:])
        # the form
        def own(name):
            if page.is_hidden('#xl-form'): page.click('#xl-new')
            page.fill('#xl-f-name', name); page.select_option('#xl-f-group', 'Chest'); page.locator('#xl-form button[type=submit]').click(); page.wait_for_timeout(500)
            return page.inner_text('#xl-f-msg') if page.is_visible('#xl-form') else ''
        check('what it is done with, in brackets, is no other exercise', own('Leg extension (machine)') == 'Leg extension is already in the list.' and own('Bench press (barbell)') == 'Barbell bench press is already in the list.', page.inner_text('#xl-f-msg'))
        said = own('Barbell bench press (paused)')
        check('a version of your own can be added', said == '' and any(d['data']['name'] == 'Barbell bench press (paused)' for d in docs_under(be, 'yc/exercises/')), said)
        rows = found('barbell bench press'); check('and has its own row', any(r.upper().startswith('BARBELL BENCH PRESS (PAUSED)') for r in rows) and any(r.upper().startswith('BARBELL BENCH PRESS CHEST') for r in rows), rows)
        check('it is there once', own('Barbell bench press (paused)') == 'You already have Barbell bench press (paused).', page.inner_text('#xl-f-msg'))
    session_ok(pw, be, s9, 'versions', width=390, clock=SAT)
done()
