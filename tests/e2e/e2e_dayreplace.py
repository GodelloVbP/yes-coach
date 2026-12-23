"""The week: Replace with on a planned day (weekdays and a rolling order), the two-line Start button,
and the note in Plan after your week was changed (Before / Now, go back or keep)."""
from harness import *

T = datetime.date.today().weekday()
N = (T + 1) % 7
DOW = WEEKDAYS
def date_at(i): return days_ago(T - i)
def blk(page, i): return day_bar(page, date_at(i))
def label(page, i): return blk(page, i).get_attribute('aria-label') or ''

with browse() as pw:
    # 1. each day on its own weekday: Replace with skips the old day and adds the new one, Undo puts it back
    be = Backend()
    seed_root(be)
    seed_exercise(be, 'bench', 'Bench press')
    seed_template(be, 'push', 'Push day', [item('bench')], weekday=DOW[T])
    seed_template(be, 'legs', 'Legs day', [item('bench')], order=2, kind='Legs', focus='Legs', weekday=DOW[N])
    seed_template(be, 'pull', 'Pull day', [item('bench')], order=3, kind='Pull', focus='Back')
    def wk(): return doc(be, 'yc/weeks/' + date_at(0)) or {}

    def s1(page):
        page.wait_for_selector('#btn-start', timeout=8000)
        # Start: a small "Start" on top, the name on one line under it
        st = page.evaluate("""(() => { const b = document.querySelector('#btn-start'); const s = b.querySelector('small'), n = b.querySelector('b');
            if (!s || !n) return null; const rs = s.getBoundingClientRect(), rn = n.getBoundingClientRect();
            return { small: s.textContent, name: n.textContent, above: rs.bottom <= rn.top + 1, oneLine: rn.height < parseFloat(getComputedStyle(n).lineHeight) * 1.5, aria: b.getAttribute('aria-label') }; })()""")
        if LOOK2: check('Start says Start; the name is above it in big letters', st and st['small'] == 'Start' and 'PUSH DAY' in page.inner_text('#today-card .t-head').upper(), st)
        else: check('Start is a small word on top, the name on one line under it', st and st['small'] == 'Start' and st['name'] == 'Push day' and st['above'] and st['oneLine'], st)
        check('the button reads as one phrase', st and st['aria'] == 'Start Push day', st)
        on_week(page)
        sheet = day_open(page, date_at(N))
        if LOOK2: sheet.locator('.wk-replace').click(); opts = page.locator('.sheet .sl-n').all_text_contents()
        else: opts = sheet.locator('.wk-replace select option').all_text_contents()
        check('Replace lists the other workouts, not this one', 'Pull day' in opts and 'Push day' in opts and 'Legs day' not in opts, opts)
        if LOOK2: page.click('.sheet .icon-b')
        day_replace(page, date_at(N), 'Pull day')
        check('the day now has Pull day, not Legs day', until(lambda: 'Pull day' in label(page, N) and 'Legs day' not in label(page, N)), label(page, N))
        check('saved: the old one skipped, the new one added on that date', until(lambda: 'skip' in [v for k, v in (wk().get('moves') or {}).items() if k.startswith('legs')] and (wk().get('adds') or {}).get(date_at(N)) == ['pull']), wk())
        toast = page.inner_text('#toast')
        check('the toast says what replaced what', 'Pull day replaces Legs day on' in toast, toast)
        page.click('#toast button:has-text("Undo")')
        check('Undo puts Legs day back', until(lambda: 'Legs day' in label(page, N) and 'Pull day' not in label(page, N)), label(page, N))
        check('Undo clears the week doc', until(lambda: not (wk().get('moves') or {}) and not any((wk().get('adds') or {}).values())), wk())
    session_ok(pw, be, s1, 'weekdays', width=390)

    # 2. a rolling order: a workout from outside the order takes the place of today's, the order goes on after it, and the Plan note
    be = Backend()
    old = {'enabled': True, 'mode': 'fixed', 'week': {DOW[0]: 'a', DOW[2]: 'b'}}
    seed_root(be, schedule={'enabled': True, 'mode': 'rotation', 'days': list(DOW), 'rotation': ['a', 'b'], 'per_week': 7}, schedule_before=old)
    seed_exercise(be, 'bench', 'Bench press')
    seed_template(be, 'a', 'Upper A', [item('bench')])
    seed_template(be, 'b', 'Lower A', [item('bench')], order=2, kind='Legs', focus='Legs')
    seed_template(be, 'c', 'Arms', [item('bench')], order=3, kind='Arms', focus='Arms')

    def s2(page):
        on_week(page)
        check('today is Upper A', 'Upper A' in label(page, T), label(page, T))
        day_replace(page, date_at(T), 'Arms')
        check('today is Arms', until(lambda: 'Arms' in label(page, T)), label(page, T))
        check('the toast says what replaced what', until(lambda: 'Arms replaces Upper A on' in page.inner_text('#toast')), page.inner_text('#toast'))
        if T < 6:
            check('and the order goes on: Lower A is tomorrow, Upper A is not pushed back', until(lambda: 'Lower A' in label(page, N)), label(page, N))
        # Plan: the note says what changed, in plain words
        page.click('#tab-plan'); page.wait_for_selector('#wk-was', timeout=8000)
        note = page.inner_text('#wk-was')
        check('the note names the change', 'Your week was changed' in note, note)
        check('Before: the old weekdays', 'Mon Upper A, Wed Lower A.' in page.text_content('#wk-was dl'), page.text_content('#wk-was dl'))
        check('Now: the rolling order', 'Every day, in this order: Upper A, Lower A.' in note, note)
        page.click('#wk-was button:has-text("Keep the new week")')
        check('Keep closes the note and forgets the old week', until(lambda: page.locator('#wk-was').count() == 0 and not root_data(be).get('schedule_before')), root_data(be).get('schedule_before'))
        page.click('#toast button:has-text("Undo")')
        check('Undo brings the note back', until(lambda: page.locator('#wk-was').count() == 1 and root_data(be).get('schedule_before') == old))
        page.click('#wk-was button:has-text("Go back to the old week")')
        check('Go back puts the old week in place and closes the note', until(lambda: (root_data(be).get('schedule') or {}).get('week') == old['week'] and root_data(be)['schedule'].get('mode') == 'fixed' and not root_data(be).get('schedule_before') and page.locator('#wk-was').count() == 0), root_data(be).get('schedule'))
        page.click('#toast button:has-text("Undo")')
        check('Undo after going back: the new week and the note return', until(lambda: (root_data(be).get('schedule') or {}).get('mode') == 'rotation' and page.locator('#wk-was').count() == 1), root_data(be).get('schedule'))
    session_ok(pw, be, s2, 'rotation', width=390)

    # 2b. a merged save leaves the old order's days in a fixed week: still the same week, so no note
    be = Backend()
    seed_root(be, schedule=dict(old, days=list(DOW), rotation=['a', 'b'], per_week=7), schedule_before=old)
    seed_exercise(be, 'bench', 'Bench press')
    seed_template(be, 'a', 'Upper A', [item('bench')])
    seed_template(be, 'b', 'Lower A', [item('bench')], order=2, kind='Legs', focus='Legs')
    def s2b(page):
        page.wait_for_selector('#tab-plan', timeout=8000); plan_page(page); page.wait_for_timeout(300)
        check('leftover order fields in a fixed week: no note', page.locator('#wk-was').count() == 0)
    session_ok(pw, be, s2b, 'leftover', width=390)
    # 2c. fewer workouts than days: said in Before / Now
    be = Backend()
    seed_root(be, schedule={'enabled': True, 'mode': 'rotation', 'days': list(DOW), 'rotation': ['a', 'b'], 'per_week': 3}, schedule_before={'enabled': True, 'mode': 'rotation', 'days': list(DOW), 'rotation': ['a', 'b'], 'per_week': 4})
    seed_exercise(be, 'bench', 'Bench press')
    seed_template(be, 'a', 'Upper A', [item('bench')])
    seed_template(be, 'b', 'Lower A', [item('bench')], order=2, kind='Legs', focus='Legs')
    def s2c(page):
        page.click('#tab-plan'); page.wait_for_selector('#wk-was', timeout=8000)
        t = page.text_content('#wk-was dl')
        check('only the number a week changed: Before and Now say it', '4 workouts a week, any day, in this order' in t and '3 workouts a week, any day' in t, t)
    session_ok(pw, be, s2c, 'per week', width=390)

    # 3. Dutch: the note and the button translate, weekday names too
    def s3(page):
        page.wait_for_selector('#btn-start', timeout=8000)
        check('Dutch: the small word on Start', page.text_content('#btn-start small') == 'Start')
        page.click('#tab-plan'); page.wait_for_selector('#wk-was', timeout=8000)
        note = page.inner_text('#wk-was')
        check('Dutch: the note', 'je week is aangepast' in note.lower() and 'terug naar de oude week' in note.lower() and 'nieuwe week houden' in note.lower(), note)
        check('Dutch: weekday names in Before', 'ma' in page.text_content('#wk-was dd').lower() and 'Mon' not in page.text_content('#wk-was dd'), page.text_content('#wk-was dd'))
    be = Backend()
    seed_root(be, schedule={'enabled': True, 'mode': 'rotation', 'days': list(DOW), 'rotation': ['a'], 'per_week': 7}, schedule_before=old)
    seed_exercise(be, 'bench', 'Bench press')
    seed_template(be, 'a', 'Upper A', [item('bench')])
    seed_template(be, 'b', 'Lower A', [item('bench')], order=2, kind='Legs', focus='Legs')
    session_ok(pw, be, s3, 'dutch', width=390, lang='nl')
done()
