"""+ Set and - add or take away one row and touch nothing else: an open How to do it, an open Plates panel, a typed note and typed reps stay.
The cases that still rebuild the cards (+ Warm-up, a change of the plan during the workout) put the open panels back, and keep what is typed or ticked."""
from harness import *

def seed(be):
    seed_root(be)
    seed_session(be, days_ago(4), {'bench_%d' % n: work_set('bench', n, 8, 80) for n in (1, 2, 3)}, 'a')
    seed_exercise(be, 'bench', 'Barbell bench press', 'Chest', 'kg', library_id='l04')
    seed_exercise(be, 'row', 'Row', 'Back')
    seed_template(be, 'a', 'Upper A', [item(k, i, 3, '10', '2026-01-01', 60) for i, k in enumerate(('bench', 'row'))], kind='Other', focus='', weekday=WEEKDAY)

STATE = """() => { const ex = document.querySelector('.ex:not(.off)'); const q = (s) => ex.querySelector(s);
  const pb = q('.ex-plates');
  return { how: q('.ex-how') ? q('.ex-how').open : null, plates: pb ? pb.getAttribute('aria-expanded') === 'true' : null, note: q('.nt-in-ex .nt-text') ? q('.nt-in-ex .nt-text').value : null,
           reps2: document.querySelector('#f-bench_2-reps').value, rows: ex.querySelectorAll('.set:not(.set-head)').length, nodes: ex.id || '', all: document.querySelectorAll('.set:not(.set-head)').length }; }"""

with browse() as pw:
    be = Backend(); seed(be)
    def sc(page):
        page.set_viewport_size({'width': 390, 'height': 700})
        start_workout(page, settle=400)
        page.locator('.ex-how summary').first.click()
        page.locator('.ex-plates').first.click(); page.wait_for_timeout(200)
        page.get_by_role('button', name='Note about Barbell bench press').click(); page.get_by_role('button', name='Note about Barbell bench press, this workout only').click(); page.wait_for_timeout(200)  # one note button, then which note
        page.locator('.ex:visible .nt-in-ex .nt-text').first.fill('felt heavy')
        page.fill('#f-bench_2-reps', '9')
        before = page.evaluate(STATE)
        check('set up: how-to open, plates open, note and reps typed', before['how'] and before['plates'] and before['note'] == 'felt heavy' and before['reps2'] == '9', before)
        page.evaluate("() => { document.querySelector('.ex:not(.off)').dataset.mark = 'same'; }")
        # + Set
        page.locator('.ex:visible .ex-actions .skew', has_text='+ Set').click(); page.wait_for_timeout(600)
        a = page.evaluate(STATE)
        check('+ Set: one row more', a['rows'] == before['rows'] + 1, (before, a))
        check('+ Set: How to do it stays open', a['how'] is True, a)
        check('+ Set: Plates stays open', a['plates'] is True, a)
        check('+ Set: the typed note stays', a['note'] == 'felt heavy', a)
        check('+ Set: the typed reps stay', a['reps2'] == '9', a)
        check('+ Set: the card itself is the same element, not a new one', page.evaluate("() => document.querySelector('.ex:not(.off)').dataset.mark") == 'same')
        check('+ Set: the other exercise has the same rows', a['all'] == before['all'] + 1, (before, a))
        # the new row works
        log_set(page, 'bench_4', 60, 8); page.wait_for_timeout(500)
        check('the new row can be ticked and is stored', until(lambda: stored_set(be, 'bench_4').get('load') == 60 and stored_set(be, 'bench_4').get('reps') == 8), stored_set(be, 'bench_4'))
        # -
        page.fill('#f-bench_4-reps', '8')
        tick(page, 'bench_4'); page.wait_for_timeout(300)   # untick so it can go
        page.locator('.ex:visible .ex-actions button[aria-label^="Remove the last set"]').first.click(); page.wait_for_timeout(500)
        r = page.evaluate(STATE)
        check('−: back to the first number of rows', r['rows'] == before['rows'], (before, r))
        check('−: panels, note and reps stay', r['how'] and r['plates'] and r['note'] == 'felt heavy' and r['reps2'] == '9', r)
        check('−: the card is still the same element', page.evaluate("() => document.querySelector('.ex:not(.off)').dataset.mark") == 'same')
        # + Warm-up rebuilds the cards but puts the open panels back
        warm = page.locator('.ex:visible .ex-warm')
        check('the + Warm-up button is there (the exercise has history)', warm.count() == 1 and warm.first.is_visible())
        before_rows = page.evaluate(STATE)['rows']
        warm.first.click(); page.wait_for_timeout(700)
        w = page.evaluate(STATE)
        check('+ Warm-up added rows (so the cards were rebuilt)', w['rows'] > before_rows, (before_rows, w))
        check('+ Warm-up (rebuild): How to do it and Plates are back open', w['how'] and w['plates'], w)
        check('+ Warm-up (rebuild): the typed note is still there', w['note'] == 'felt heavy', w)
    session_ok(pw, be, sc, width=390)

    # ---- the plan changes while the workout is open: the new numbers are there at once, what was typed and ticked stays
    HIDE = "() => { Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => '%s' }); document.dispatchEvent(new Event('visibilitychange')); }"
    line = lambda page, ex: page.locator('.ex:has(#f-%s_1-reps) .eb-target' % ex).text_content()
    val = lambda page, key, f='load': page.input_value('#f-%s-%s' % (key, f))
    def seed2():
        be = Backend(); seed_root(be); seed_exercise(be, 'bench', 'Bench press'); seed_exercise(be, 'row', 'Row', 'Back'); seed_exercise(be, 'curl', 'Curl', 'Arms')
        seed_template(be, 'a', 'Upper A', [item('bench', 1, 3, '8 to 12', target='60'), item('row', 2, 3, '8 to 12', target='40'), item('curl', 3, 2, '10 to 15', target='10')], kind='Other', focus='', weekday=WEEKDAY)
        return be
    be = seed2()
    def s2(page):
        start_workout(page); show_all(page); log_set(page, 'bench_1', 65, 9); page.fill('#f-row_1-load', '42.5'); page.fill('#f-curl_2-reps', '12'); page.fill('#f-bench_2-load', '66')
        check('as planned', '8 to 12' in line(page, 'row') and '40' in line(page, 'row') and val(page, 'row_2') == '40', line(page, 'row'))
        page.click('#sb-back'); plan_workout(page, 'Upper A')
        page.locator('.pw-tap').nth(1).click(); page.fill('#ed-reps-1', '5 to 8'); page.fill('#ed-target-1', '55'); page.press('#ed-target-1', 'Tab')
        page.evaluate("document.getElementById('ed-note-1').closest('details').open = true"); page.fill('#ed-note-1', 'Slow on the way down'); page.press('#ed-note-1', 'Tab')
        until(lambda: doc(be, 'yc/templates/a')['items'][1].get('note') and doc(be, 'yc/templates/a')['items'][1]['target'] == '55')
        page.click('#resume-btn'); page.wait_for_selector('#f-row_1-load', state='visible')
        check('back in the workout: the new reps and weight', '5 to 8' in line(page, 'row') and '55' in line(page, 'row'), line(page, 'row'))
        check('and a set that is still open has them', (val(page, 'row_2'), val(page, 'row_2', 'reps')) == ('55', '5'), (val(page, 'row_2'), val(page, 'row_2', 'reps')))
        check('and the tip', 'Slow on the way down' in page.locator('.ex:has(#f-row_1-reps)').text_content())
        check('what was typed stays', (val(page, 'row_1'), val(page, 'bench_2'), val(page, 'curl_2', 'reps')) == ('42.5', '66', '12'), (val(page, 'row_1'), val(page, 'bench_2'), val(page, 'curl_2', 'reps')))
        check('and what was ticked', page.locator('.set:has(#f-bench_1-load) .set-tick').get_attribute('aria-pressed') == 'true' and stored_set(be, 'bench_1')['load'] == 65 and val(page, 'bench_1') == '65')
        page.locator('.set:has(#f-row_2-load) .set-tick').click()
        check('a tick saves the new numbers', until(lambda: ((stored_set(be, 'row_2') or {}).get('load'), (stored_set(be, 'row_2') or {}).get('reps')) == (55, 5)), stored_set(be, 'row_2'))
        # taken out of the plan while a number is typed in it
        page.click('#sb-back'); plan_workout(page, 'Upper A'); page.locator('.pw-tap').nth(2).click(); page.click('#ed-remove-2')
        until(lambda: len(doc(be, 'yc/templates/a')['items']) == 2)
        page.click('#resume-btn'); page.wait_for_selector('#f-row_1-load', state='visible')
        check('an exercise taken out of the plan with numbers typed in it stays in this workout', page.locator('#f-curl_2-reps').count() == 1 and val(page, 'curl_2', 'reps') == '12')
        page.locator('.set:has(#f-curl_2-load) .set-tick').click(); check('and can be ticked', until(lambda: (stored_set(be, 'curl_2') or {}).get('reps') == 12), stored_set(be, 'curl_2'))
    session_ok(pw, be, s2, 'the plan is changed', width=390)

    # ---- the change comes from elsewhere (another phone, a connected AI) while you type: the cursor and the half-typed text stay
    be = seed2()
    def s3(page):
        start_workout(page); show_all(page); plan = next(d for d in be.docs if d['path'] == 'yc/templates/a')['data']['items']
        at = lambda: page.evaluate("[document.activeElement.id, document.activeElement.value]")
        def change(target):
            plan[1]['target'] = target; page.evaluate(HIDE % 'hidden'); page.evaluate(HIDE % 'visible')
            return until(lambda: page.evaluate("document.querySelector('.ex:has(#f-row_1-reps) .eb-target').textContent").find(target) >= 0)
        page.click('#f-row_1-load'); page.keyboard.type('5')
        check('the new weight shows', change('50'), line(page, 'row'))
        page.keyboard.type('2'); check('the cursor is still in the field, after the 5', at() == ['f-row_1-load', '52'], at())
        check('the other sets have the new weight', val(page, 'row_2') == '50', val(page, 'row_2'))
        page.get_by_role('button', name='Note about Bench press').click(); page.get_by_role('button', name='Note about Bench press, this workout only').click()
        page.click('#note-bench'); page.keyboard.type('felt '); change('52.5'); page.keyboard.type('heavy')
        check('a note for this workout: goes on where it was', at() == ['note-bench', 'felt heavy'], at())
        check('and is saved', until(lambda: any(d['data'].get('text') == 'felt heavy' for d in docs_under(be, 'yc/notes/'))), docs_under(be, 'yc/notes/'))
        page.evaluate("document.getElementById('stick-bench').closest('.ex-stick').classList.add('on')")
        page.focus('#stick-bench'); page.keyboard.type('Seat '); change('55'); page.keyboard.type('on 4')
        check('a note with the exercise: the same', at() == ['stick-bench', 'Seat on 4'], at())
        check('and is saved too', until(lambda: doc(be, 'yc/exercises/bench').get('my_note') == 'Seat on 4'), doc(be, 'yc/exercises/bench'))
        log_set(page, 'row_1', 55, 8); page.fill('#f-row_1-reps', ''); change('57.5')
        check('an emptied field of a ticked set does not lose the set', stored_set(be, 'row_1')['done'] is True and stored_set(be, 'row_1')['load'] == 55, stored_set(be, 'row_1'))
    session_ok(pw, be, s3, 'from elsewhere', width=390)
done()
