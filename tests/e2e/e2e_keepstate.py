"""+ Set and - add or take away one row and touch nothing else: an open How to do it, an open Plates panel, a typed note and typed reps stay.
The cases that still rebuild the cards (+ Warm-up) put the open panels back."""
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
        mark = page.evaluate("() => { const e = document.querySelector('.ex:not(.off)'); e.dataset.mark = 'same'; return e.dataset.mark; }")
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
done()
