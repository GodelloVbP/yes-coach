"""The workout card after the A2 review: last time's date sits in the LAST column header and each LAST cell fills its own row; the − / +
row stays under the table and names its set; Step, Turn suggestion off, Fill from last and the measure switches live in the card's one
"…" menu; while resting on a phone one bar holds the timer and Next; Next turns orange only once the exercise is done; the date chip
only shows for another day than today."""
from harness import *

def seed(be):
    seed_root(be)
    seed_push_day(be)
    seed_session(be, days_ago(4), {'bench_%d' % n: work_set('bench', n, 8, 60) for n in (1, 2, 3)})

GEOM = """() => { const r = (s) => { const e = document.querySelector(s); if (!e) return null; const b = e.getBoundingClientRect(); return { top: b.top, bottom: b.bottom, shown: !!e.getClientRects().length }; };
  return { rest: r('#restbar'), focus: r('#focusbar'), next: r('#rest-next'), vh: innerHeight }; }"""

with browse() as pw:
    be = Backend(); seed(be)
    def s1(page):
        start_workout(page)
        card = page.locator('.ex:not(.off)').first
        head = card.locator('.eb-last' if LOOK2 else '.set-head .sh-last').inner_text().replace('\n', ' ').lower()
        check('last time comes with its date', head.startswith('last') and re.search(r'\d+ [a-z]{3}', head), head)
        check('and is said once', card.locator('.eb-last').is_visible() == LOOK2 and card.locator('.set-head').is_visible() != LOOK2)
        check('the card has no separate More button', card.locator('.ex-more-btn').count() == 0)
        card.locator('.ex-menu-btn').click()
        items = ' '.join(card.locator('.ex-menu').inner_text().lower().split())
        check('the "…" menu holds Fill from last, Step and Turn suggestion off', all(w in items for w in ('fill from last', step_text('2.5 kg').lower(), 'turn suggestion off' if OLD_MENUS else 'suggestion on', 'remove from today')), items)
        page.keyboard.press('Escape')
        check('the suggestion is 62.5', page.input_value('#f-bench_2-load') == '62.5', page.input_value('#f-bench_2-load'))
        if LOOK2: tick(page, 'bench_1'); page.click('#rest-skip') # the row to do now offers it
        card.locator('.set:has(#f-bench_2-load) .set-last').click()
        check('a tap on LAST puts last time in that row', until(lambda: page.input_value('#f-bench_2-load') == '60'), page.input_value('#f-bench_2-load'))
        check('and only that row', page.input_value('#f-bench_3-load') == '62.5', page.input_value('#f-bench_3-load'))
        check('and it ticks nothing', not stored_set(be, 'bench_2').get('done'))
        if not LOOK2: log_set(page, 'bench_1', 62.5, 8)
        else: tick(page, 'bench_1'); log_set(page, 'bench_1', 62.5, 8)
        check('the LAST cell of a ticked set is off', until(lambda: card.locator('.set:has(#f-bench_1-load) .set-last').is_disabled()))
        lab = lambda: ('set 2 · %s kg' % page.input_value('#f-bench_2-load') if card.locator('.set.now #f-bench_2-load').count() else '') if LOOK2 else card.locator('.wstep-lab').inner_text().strip().lower()
        check('the − / + row names the next set and its weight', until(lambda: lab() == 'set 2 · 60 kg'), lab())
        g = page.evaluate("(() => { const s = document.querySelector('.ex:not(.off) .sets'); return s.lastElementChild.classList.contains('wstep'); })()") if not LOOK2 else card.locator('.set.now').bounding_box()['y'] < card.locator('.set:has(#f-bench_1-load)').bounding_box()['y']
        check('and sits under the last row' if not LOOK2 else 'the set to do now stands above the list', g)
        card.locator('.wstep-up:visible').click()
        check('+ moves the weight and the label with it', until(lambda: page.input_value('#f-bench_2-load') == '62.5' and lab() == 'set 2 · 62.5 kg'), (page.input_value('#f-bench_2-load'), lab()))
        page.evaluate('document.activeElement && document.activeElement.blur()')
        until(lambda: page.evaluate(GEOM)['rest']['shown']); page.wait_for_timeout(400) # it rises in over 0.2 s
        g = page.evaluate(GEOM)
        check('resting on a phone: one bar, the workout bar steps aside', g['rest']['shown'] and not g['focus']['shown'], g)
        check('the rest bar sits at the bottom', abs(g['rest']['bottom'] - g['vh']) <= 1, g)
        check('and ends in Next', g['next']['shown'], g)
        check('Next stays white while sets are left', 'pop' not in page.get_attribute('#rest-next', 'class'))
        tick(page, 'bench_2'); tick(page, 'bench_3')
        check('Next turns orange once the exercise is done', until(lambda: page.locator('.ex:not(.off) .ex-go').is_visible() if LOOK2 else 'pop' in page.get_attribute('#rest-next', 'class')))
        page.click('#rest-next')
        check('Next in the rest bar goes to the next exercise', until(lambda: page.locator('.fchip[aria-current="true"]').inner_text().lower().startswith('row')))
        page.evaluate("document.querySelector('#rest-skip').click()")
        check('rest over: the workout bar is back', until(lambda: page.evaluate(GEOM)['focus']['shown']))
        check('Next exercise is white on an exercise not done yet', 'pop' not in page.get_attribute('#focus-next', 'class'))
        check('today: no date chip in the header', not page.is_visible('#sb-date'))
    session_ok(pw, be, s1, 'phone', width=390)

    be = Backend(); seed(be)
    def s2(page):
        start_workout(page)
        page.evaluate("document.documentElement.classList.add('big-text')"); page.wait_for_timeout(200)
        check('big text: no LAST column, so the Last time line shows', page.locator('.ex:not(.off) .eb-last').is_visible())
    session_ok(pw, be, s2, 'big text', width=390)
    no_outside_requests()
done()
