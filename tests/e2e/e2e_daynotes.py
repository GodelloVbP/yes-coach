"""A workout and what hangs on it: its own note (also for a second workout on the same day), its time, the sets it was planned with, doing the same
workout again, minutes typed as a clock, what comes next, and deleting it with its note."""
from harness import *

at = lambda s: datetime.datetime.fromisoformat(s + '+00:00')
TUE, WED = '2026-12-22', '2026-12-23'
def seed(**more):
    be = Backend()
    seed_root(be, schedule={'enabled': True, 'mode': 'fixed', 'week': {'Tue': 'push', 'Wed': 'legs'}, 'days': ['Tue', 'Wed']}, settings={})
    seed_exercise(be, 'bench', 'Bench press'); seed_exercise(be, 'squat', 'Squat')
    seed_template(be, 'push', 'Push day', [item('bench', 1, 2)], weekday='Tue'); seed_template(be, 'legs', 'Legs day', [item('squat', 1, 2)], order=1, kind='Legs', weekday='Wed')
    return be
sess = lambda be, sid=TUE: doc(be, 'yc/sessions/' + sid) or {}
notes = lambda be: {d['path'].split('/')[-1]: d['data']['text'] for d in docs_under(be, 'yc/notes/')}
def both(page, ex='bench'):
    log_set(page, ex + '_1', 60, 8); log_set(page, ex + '_2', 60, 8)
def finish(page):
    page.click('#sb-more'); page.click('#m-finish'); page.wait_for_timeout(300)
    if page.is_visible('#finish-go'): page.click('#finish-go')
    page.wait_for_selector('.fin')
def write_note(page, text):
    if page.is_hidden('#note-general'): page.click('.fold-note')
    page.fill('#note-general', text); page.wait_for_timeout(1000)

with browse() as pw:
    # ---- 1. two workouts on one day: each its own note; the picture has the note; deleting takes only its own
    be = seed()
    def s1(page):
        start_workout(page); both(page); write_note(page, 'shoulder felt fine'); finish(page)
        check('the note is on the page after the workout', page.input_value('#fin-note') == 'shoulder felt fine')
        check('and can go on the picture', page.is_visible('#fin-n') and not page.is_checked('#fin-n'))
        page.fill('#fin-note', ''); page.wait_for_timeout(1000); check('without a note there is nothing to show', page.is_hidden('#fin-n'))
        page.fill('#fin-note', 'shoulder felt good'); check('and with one there is again', until(lambda: page.is_visible('#fin-n')))
        until(lambda: notes(be) == {TUE + '_general': 'shoulder felt good'}); page.click('#fin-done')
        page.click('#btn-swap'); pick_slab(page, 'Legs day'); page.wait_for_selector('#f-squat_1-load', state='visible')
        check('the second workout of the day starts without a note', page.input_value('#note-general') == '', page.input_value('#note-general'))
        both(page, 'squat'); write_note(page, 'knee hurt')
        check('and has its own', until(lambda: notes(be) == {TUE + '_general': 'shoulder felt good', TUE + '~legs_general': 'knee hurt'}), notes(be))
        page.click('#sb-more'); page.click('#m-delete'); check('deleting it says the note goes too', 'note goes too' in page.inner_text('.ydlg'), page.inner_text('.ydlg')); page.click('#delete-day-go')
        check('its note goes, the other one stays', until(lambda: notes(be) == {TUE + '_general': 'shoulder felt good'}), notes(be))
        page.click('#toast button:has-text("Undo")')
        check('Undo brings both back', until(lambda: TUE + '~legs_general' in notes(be) and sess(be, TUE + '~legs')), notes(be))
    session_ok(pw, be, s1, 'two notes', width=390, clock=at(TUE + 'T18:00:00'))

    # ---- 2. a deleted workout leaves no "notes, no sets logged" behind
    be = seed()
    def s2(page):
        start_workout(page); log_set(page, 'bench_1', 60, 8); write_note(page, 'felt sick, stopped'); until(lambda: notes(be))
        page.click('#sb-more'); page.click('#m-delete'); page.click('#delete-day-go')
        check('the note is gone', until(lambda: not notes(be)), notes(be))
        check('and Train does not ask about it', page.locator('#unfinished .unfin').count() == 0)
    session_ok(pw, be, s2, 'delete with a note', width=390, clock=at(TUE + 'T18:00:00'))

    # ---- 3. the same workout twice
    be = seed()
    def s3(page):
        start_workout(page); both(page); finish(page); page.click('#fin-done'); page.click('#btn-swap'); pick_slab(page, 'Push day')
        check('the same workout again has empty sets', until(lambda: page.is_visible('#f-bench_1-load') and '0/2' in page.inner_text('#sb-count')), page.inner_text('#sbar'))
        both(page); finish(page); page.click('#fin-done'); page.wait_for_timeout(300)
        check('both are in the log', len(docs_under(be, 'yc/sessions/')) == 2)
        check('and Train does not offer it a third time', page.locator('#today-more .slab', has_text='Start').count() == 0, page.inner_text('#today-more'))
        page.clock.set_system_time(at(WED + 'T09:00:00')); page.goto(BASE); page.wait_for_selector('#btn-start')
        check('the next day it was not missed', 'not completed' not in page.inner_text('#v-train'), page.inner_text('#v-train')[:300])
    session_ok(pw, be, s3, 'twice', width=390, clock=at(TUE + 'T18:00:00'))

    # ---- 4. the time: opened in the morning, trained in the evening
    be = seed()
    def s4(page):
        start_workout(page); page.fill('#f-bench_1-load', '60'); page.click('#ex-bench .addset, [aria-label^="Add a set"]') if page.locator('#ex-bench .addset, [aria-label^="Add a set"]').count() else None
        page.wait_for_timeout(500); page.clock.set_system_time(at(TUE + 'T17:00:00')); log_set(page, 'bench_1', 60, 8)
        page.clock.set_system_time(at(TUE + 'T17:45:00')); log_set(page, 'bench_2', 60, 8); finish(page)
        check('45 minutes, not almost five hours', '45' in page.inner_text('.fin-tiles') and ' h' not in page.inner_text('.fin-tiles'), page.inner_text('.fin-tiles'))
    session_ok(pw, be, s4, 'time', width=390, clock=at(TUE + 'T13:00:00'))

    # ---- 5. an old workout that is corrected keeps the plan it was done with; a missed one that is logged today is followed by today's
    be = seed(); seed_session(be, '2026-12-15', {'bench_%d' % n: work_set('bench', n, 60, 8) for n in (1, 2)}, template='push', plan_sets=2, finished_at=1)
    be2 = [d for d in be.docs if d['path'] == 'yc/templates/push'][0]; be2['data']['items'][0]['sets'] = 6
    def s5(page):
        plan_page(page); page.click('#wk-prev'); page.click('#wk-rows .wk-blk[data-date="2026-12-15"]'); page.click('#wk-sheet .wk-open'); page.wait_for_selector('#f-bench_1-reps', state='visible')
        page.fill('#f-bench_1-reps', '9'); page.wait_for_timeout(1200); finish(page)
        check('corrected and finished again: 2 of the 2 sets it had then', until(lambda: sess(be, '2026-12-15')['sets']['bench_1']['reps'] == 9) and sess(be, '2026-12-15')['plan_sets'] == 2 and page.text_content('.fin-h') == 'Done!', (sess(be, '2026-12-15').get('plan_sets'), page.inner_text('.fin-h')))
        check('and it ended when it ended', sess(be, '2026-12-15')['finished_at'] == 1)
        check("what comes next is today's workout", 'NEXT | WED | 23 | LEGS DAY' in page.inner_text('.fin').upper().replace(chr(10), ' | ').replace(' |  | ', ' | '), page.inner_text('.fin').replace(chr(10), ' | '))
    session_ok(pw, be, s5, 'an old one', width=390, clock=at(WED + 'T09:00:00'))

    # ---- 6. minutes as the clock shows them
    be = seed(); seed_exercise(be, 'run', 'Treadmill run', unit='min'); seed_template(be, 'push', 'Run', [item('run', 1, 1, '20 min')], weekday='Tue')
    def s6(page):
        tick = lambda page, key: page.locator('.set:has(#f-%s-minutes) .set-tick' % key).click()  # a run has no weight
        start_workout(page, 'run', ready='#f-run_1-minutes'); m = lambda: (sess(be).get('sets') or {}).get('run_1', {})
        v = lambda: page.input_value('#f-run_1-minutes'); pm = page.locator('.set:has(#f-run_1-minutes) .pf-minutes .pf-b')
        page.fill('#f-run_1-minutes', '27:45'); pm.nth(1).click(); check('+ on 27:45 is a minute more', v() == '28.75', v())
        page.fill('#f-run_1-minutes', '27:45'); pm.nth(0).click(); check('and - a minute less', v() == '26.75', v())
        page.fill('#f-run_1-minutes', '27:45'); page.fill('#f-run_1-km', '5'); tick(page, 'run_1')
        check('27:45 is 27.75 minutes', until(lambda: m().get('minutes') == 27.75), m())
        page.fill('#f-run_1-minutes', '28:'); page.wait_for_timeout(1000); check('half typed changes nothing', m().get('minutes') == 27.75, m())
        page.fill('#f-run_1-minutes', '1:02:30'); check('and a correction with hours', until(lambda: m().get('minutes') == 62.5), m())
        tick(page, 'run_1'); page.fill('#f-run_1-km', 'five'); tick(page, 'run_1')
        check('no number: it says so and does not tick', 'not a number' in page.text_content('#toast') and page.evaluate("document.activeElement.id") == 'f-run_1-km', page.text_content('#toast'))
    session_ok(pw, be, s6, 'minutes', width=390, clock=at(TUE + 'T18:00:00'))

    # ---- 7. the minutes of the plan are what is filled in, and one tick saves them
    be = seed(); SET = dict(kind='work', done=True, at=1, n=1)
    for k, nm in (('run', 'Treadmill run'), ('bike', 'Stationary bike'), ('walk', 'Walking'), ('ropes', 'Battle ropes'), ('row', 'Rowing machine'), ('tempo', 'Outdoor run')): seed_exercise(be, k, nm, 'Other', 'min', category='cardio')
    seed_template(be, 'push', 'Cardio', [item('run', 1, 1, '20 min'), item('bike', 2, 1, '35 min'), item('walk', 3, 1, '20 to 30 min'), item('ropes', 4, 1, '10'), item('row', 5, 1, '15 min', target='25'), item('tempo', 6, 1, 'easy', target='5:30 min/km')], weekday='Tue')
    seed_session(be, '2026-12-15', {'bike_1': dict(SET, ex='bike', minutes=20), 'walk_1': dict(SET, ex='walk', minutes=20, km=2), 'ropes_1': dict(SET, ex='ropes', minutes=3), 'run_1': dict(SET, ex='run', minutes=12, km=2.5)}, 'push')
    def s7(page):
        start_workout(page, 'Cardio', ready='#f-run_1-minutes'); show_all(page)
        v = lambda key, f='minutes': page.input_value('#f-%s_1-%s' % (key, f))
        check('20 min in the plan: 20 is filled in, not the 12 of last time', v('run') == '20', v('run'))
        check('and not the distance of those 12 minutes', v('run', 'km') == '', v('run', 'km'))
        check('raised to 35 min: 35', v('bike') == '35', v('bike'))
        check('20 to 30 min: the 20 it starts with', v('walk') == '20', v('walk'))
        check('no minutes in the plan: those of last time', v('ropes') == '3', v('ropes'))
        check('minutes set under min go first', v('row') == '25', v('row'))
        check('a pace is no number of minutes', v('tempo') == '8', v('tempo'))
        page.locator('.set:has(#f-run_1-minutes) .set-tick').click()
        check('one tick saves the 20 minutes', until(lambda: ((sess(be).get('sets') or {}).get('run_1') or {}).get('minutes') == 20), sess(be))
    session_ok(pw, be, s7, 'minutes of the plan', width=390, clock=at(TUE + 'T18:00:00'))

    # ---- 8. added to today, never done: what the list says it takes
    be = seed()
    def s8(page):
        start_workout(page); page.click('text=Add exercise'); page.fill('.pk-search', 'treadmill run')
        page.locator('.pk-item:has-text("Treadmill run") .pk-go').first.click(); page.wait_for_selector('#f-treadmill-run_1-minutes', state='visible')
        check('a run of 20 min that is new: 20', page.input_value('#f-treadmill-run_1-minutes') == '20', page.input_value('#f-treadmill-run_1-minutes'))
    session_ok(pw, be, s8, 'a new run', width=390, clock=at(TUE + 'T18:00:00'))
done()
