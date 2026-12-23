"""The workout card: your own note stays open under the exercise, the columns are named once above the sets, last time sits in each row."""
from harness import *

PAST = days_ago(6)

def seed(be, note=None):
    seed_root(be, settings={})
    seed_exercise(be, 'legext', 'Leg extension', 'Legs', **({'my_note': note} if note else {}))
    seed_exercise(be, 'pullup', 'Pull-up', 'Back', 'bw')
    seed_template(be, 'legs', 'Legs', [item('legext', 1, 3, '10', note='Look at the angle'), item('pullup', 2, 3, '8')], kind='Legs', focus='', weekday=WEEKDAY)
    sets = {'legext_%d' % i: work_set('legext', i, 10, 25, order=i, at=0, unit='kg:total') for i in (1, 2, 3)}
    seed_session(be, PAST, sets, 'legs', split='Legs', label='Legs', finished_at=1)

def start(page):
    on_train(page); page.click('#btn-start')
    page.wait_for_selector('.set', timeout=8000); page.wait_for_timeout(500)

with browse() as pw:
    # ---- 1. a note you wrote is open under the exercise, no toggle in the way
    be = Backend(); seed(be, note='Seat on 4. Knee in line with the pivot.')
    def s1(page):
        start(page)
        check('no folded Target · Last time row any more', page.locator('.ex-dtog').count() == 0)
        ta = page.locator('#stick-legext')
        check('your note is visible without a tap', ta.is_visible() and 'Seat on 4' in ta.input_value())
        check('the note box is big enough to write in (at least 80 px)', ta.bounding_box()['height'] >= 80, ta.bounding_box())
        if LOOK2: page.locator('.ex:not(.off) .ex-how summary').click()  # the plan's cue stands in How to do it
        check('the plan cue is shown too, plainly', 'Look at the angle' in page.inner_text('.ex-tip'))
        if LOOK2: page.locator('.ex:not(.off) .ex-how summary').click()
        # edit it: saved to the exercise, not to the day
        ta.fill('Seat on 4. Knee in line with the pivot. Slow down.')
        check('the edit is saved on the exercise', until(lambda: (doc(be, 'yc/exercises/legext') or {}).get('my_note') == 'Seat on 4. Knee in line with the pivot. Slow down.'), doc(be, 'yc/exercises/legext'))
        # the other exercise has none: it offers to add one, closed
        page.locator('.fchip', has_text='Pull-up').click(); page.wait_for_timeout(300)
        check('an exercise without a note offers to add one, closed', page.locator('#stick-pullup').is_hidden() and page.locator('.ex:visible').get_by_role('button', name='Note about Pull-up').is_visible())
        page.locator('.ex:visible').get_by_role('button', name='Note about Pull-up').click(); page.locator('.ex:visible').get_by_role('button', name='Exercise note for Pull-up').click(); page.fill('#stick-pullup', 'Full hang, chin over the bar'); page.locator('#stick-pullup').blur()
        check('a new note is saved on blur', until(lambda: (doc(be, 'yc/exercises/pullup') or {}).get('my_note') == 'Full hang, chin over the bar'), doc(be, 'yc/exercises/pullup'))
        # emptying it removes it
        page.locator('.fchip', has_text='Leg extension').click(); page.wait_for_timeout(300)
        ta.fill(''); ta.blur()
        check('an emptied note is cleared', until(lambda: (doc(be, 'yc/exercises/legext') or {}).get('my_note') in (None, '')), doc(be, 'yc/exercises/legext'))
    session_ok(pw, be, s1, 'notes', width=390)

    # ---- 2. it is still there the next time, on another day
    be = Backend(); seed(be, note='Back pad on 3')
    def s2(page):
        start(page)
        check('the note is there at the next workout', 'Back pad on 3' in page.locator('#stick-legext').input_value())
        page.reload(); page.wait_for_selector('.set', timeout=8000); page.wait_for_timeout(500)
        check('and after a reload', 'Back pad on 3' in page.locator('#stick-legext').input_value())
    session_ok(pw, be, s2, 'kept', width=390)

    # ---- 3. columns named once, last time in the row
    be = Backend(); seed(be)
    def s3(page):
        start(page)
        heads = page.evaluate("[...document.querySelectorAll('.ex')].map((e) => [...e.querySelectorAll('.set-head span')].map((s) => s.firstChild ? s.firstChild.textContent : '').filter(Boolean))")
        check('a kg exercise has Set, Last, Reps and kg above its rows', heads[0] == ['Set', 'Last', 'Reps', 'kg'], heads)
        check('and last time comes with its date', re.search(r'\d+ [A-Z][a-z]{2}', page.locator('.eb-last').first.inner_text()) if LOOK2 else page.locator('.ex .set-head .sh-last small').first.inner_text().strip() != '', page.locator('.ex .set-head .sh-last').first.inner_text())
        check('a bodyweight exercise has no weight column', heads[1] == ['Set', 'Last', 'Reps'], heads)
        check('last time is in the row without opening anything', page.locator('.eb-last').first.is_visible() and '25 kg × 10, 10, 10' in page.locator('.eb-last').first.inner_text() if LOOK2 else '10 @ 25' in page.locator('.set:has(#f-legext_1-load) .set-last').inner_text() and page.locator('.set:has(#f-legext_1-load) .set-last').is_visible())
        check('the rows no longer repeat the unit next to every field', LOOK2 or page.evaluate("getComputedStyle(document.querySelector('.set:not(.set-head) .fld small')).fontSize") == '0px')
        check('the Last time line (shown with big text) says how the last session went', 'last time' in page.text_content('.ex-cap').lower() and ('25 kg × 10' if LOOK2 else '@ 25') in page.text_content('.ex-cap'), page.text_content('.ex-cap'))
        check('nothing scrolls sideways', not page.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth"))
    session_ok(pw, be, s3, 'headers', width=360)

    # ---- 4. the note to Claude is a bigger box
    be = Backend(); seed(be)
    def s4(page):
        start(page)
        page.locator('.ex').first.get_by_role('button', name='Note about Leg extension').click(); page.locator('.ex').first.get_by_role('button', name='Note about Leg extension, this workout only').click()
        page.wait_for_selector('.nt-text', state='visible'); page.wait_for_timeout(300)
        h = page.locator('.nt-text').first.bounding_box()['height']
        check('the session note box is at least 100 px tall', h >= 100, h)
    session_ok(pw, be, s4, 'session note', width=390)

    # ---- 4b. a note typed right before Finish is saved, and it is on the page after the workout
    be = Backend(); seed_root(be); seed_exercise(be, 'bench', 'Bench press'); seed_template(be, 'push', 'Push', [item('bench', 1, 1)], weekday=WEEKDAY)
    def s4b(page):
        start_workout(page); log_set(page, 'bench_1', 60, 8); page.wait_for_timeout(500)
        page.evaluate("""() => { const t = document.querySelector('#note-general'); t.value = 'Left knee felt sore'; t.dispatchEvent(new Event('input', { bubbles: true }));
          [...document.querySelectorAll('button')].find((b) => /^\\s*Finish/i.test(b.textContent) && b.getClientRects().length).click(); }""")
        page.wait_for_selector('.fin')
        check('the note is saved', until(lambda: (doc(be, 'yc/notes/%s_general' % TODAY) or {}).get('text') == 'Left knee felt sore'), doc(be, 'yc/notes/%s_general' % TODAY))
        if LOOK2: check('and the page after the workout has it', page.input_value('#fin-note') == 'Left knee felt sore', page.input_value('#fin-note'))
    session_ok(pw, be, s4b, 'note before finish', width=390)

    # ---- 5. the weight step is on the suggestion, and changing it changes the suggestion
    be = Backend(); seed(be)
    def s5(page):
        start(page)
        check('the suggestion shows its step', page.inner_text('.ex-sug-step').replace('\n', ' ').strip().lower() == step_text('2.5 kg').lower(), page.inner_text('.ex-sug-step'))
        check('it starts at the usual jump', '+2.5' in page.inner_text('.ex-sug-why'), page.inner_text('.ex-sug-why'))
        page.click('.ex:not(.off) .ex-menu-btn'); page.click('.ex-sug-step'); page.fill('#step-legext', '2.3'); page.click('.ex-stepbox button')
        check('the step is saved on the exercise', until(lambda: (doc(be, 'yc/exercises/legext') or {}).get('inc') == 2.3), doc(be, 'yc/exercises/legext'))
        check('the suggestion goes up by it', until(lambda: '+2.3' in page.inner_text('.ex-sug-why')), page.inner_text('.ex-sug-why'))
        check('the next weight is last weight plus the step', '27.3' in page.text_content('.ex-cap') and page.input_value('#f-legext_1-load') == '27.3', page.text_content('.ex-cap'))
        check('the editor closes', page.locator('.ex-stepbox').first.is_hidden())
    session_ok(pw, be, s5, 'step', width=390)

    # ---- 6. a new exercise can start with its own step
    be = Backend()
    seed_root(be)
    def s6(page):
        page.evaluate("document.querySelector('#tab-exercises').click()"); page.wait_for_selector('#xl-new', timeout=8000)
        page.click('#xl-new'); page.fill('#xl-f-name', 'Hack squat sled'); page.select_option('#xl-f-group', 'Quads'); page.select_option('#xl-f-unit', 'kg'); page.fill('#xl-f-inc', '2.3')
        page.click('#xl-form button[type=submit]')
        check('the step is saved with the new exercise', until(lambda: any(d['path'].startswith('yc/exercises/') and d['data'].get('inc') == 2.3 for d in be.docs)), [d['data'] for d in be.docs if d['path'].startswith('yc/exercises/')])
    session_ok(pw, be, s6, 'new exercise step', width=390)

    # ---- 7. in German: columns, step and the note prompt are translated
    be = Backend(); seed(be)
    def s7(page):
        start(page)
        heads = page.evaluate("[...document.querySelector('.set-head').querySelectorAll('span')].map((s) => s.textContent).filter(Boolean)")
        check('German: Satz, Zuletzt, Wdh., kg', heads[:1] + [heads[1][:7]] + heads[2:] == ['Satz', 'Zuletzt', 'Wdh.', 'kg'], heads)
        check('German: the step reads Schritt', page.inner_text('.ex-sug-step').strip().lower().startswith('schritt 2,5' if OLD_MENUS else 'gewichtsschritt 2,5'), page.inner_text('.ex-sug-step'))
        page.locator('.fchip').nth(1).click(); page.wait_for_timeout(300)
        page.locator('.ex:visible .ex-note-btn').click(); pick = page.locator('.ex:visible .ex-note-pick').inner_text().lower()
        check('German: the note button and its two choices are translated', page.locator('.ex:visible .ex-note-btn').inner_text().lower() == '+ notiz' and 'jedes training' in pick and 'dieses training' in pick, [page.locator('.ex:visible .ex-note-btn').inner_text(), pick])
    session_ok(pw, be, s7, 'German', width=390, lang='de')
done()
