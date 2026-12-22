"""Logging on a phone shows one exercise at a time: chips with set counts, Next / Finish bar, All exercises, Last time column."""
from harness import *

BACK3 = days_ago(3)
def seed(be, history=True):
    seed_root(be)
    seed_push_day(be)
    if history: seed_session(be, BACK3, {'bench_%d' % n: work_set('bench', n) for n in (1, 2, 3)})

def open_day(page):
    start_workout(page, button='text=Start Push day', ready='#sess-chips')

with browse() as pw:
    be = Backend(); seed(be)
    def phone(page):
        open_day(page)
        chips = page.locator('.fchip')
        check('one chip per exercise', chips.count() == 3, chips.count())
        check('the first open exercise is shown, the others are not', vis(page, '#f-bench_1-load') and not vis(page, '#f-row_1-load') and not vis(page, '#f-curl_1-load'))
        check('the current chip is marked', chips.nth(0).get_attribute('aria-current') == 'true' and chips.nth(1).get_attribute('aria-current') == 'false')
        check('chips show set counts', '0/3' in chips.nth(0).inner_text() and '0/2' in chips.nth(1).inner_text(), chips.nth(0).inner_text())
        check('the row knows what was done last time', ('60 kg × 8' if LOOK2 else '8 @ 60') in last_of(page, 'bench_1').replace('60 ×', '60 kg ×'), last_of(page, 'bench_1'))
        check('a set with no history shows a dash', page.locator('.set:has(#f-bench_2-load) .set-last').count() == 1)
        check('bar offers the next exercise, named for screen readers', (LOOK2 or page.text_content('#focus-next').strip() == 'Next exercise') and 'Row' in page.get_attribute('#focus-next', 'aria-label') and page.get_attribute('#focus-next', 'aria-label').startswith('Next exercise: '), page.get_attribute('#focus-next', 'aria-label'))
        log_set(page, 'bench_1', 62, 8)
        check('ticking updates the chip count', until(lambda: '1/3' in chips.nth(0).inner_text()), chips.nth(0).inner_text())
        check('it stays on the same exercise', vis(page, '#f-bench_1-load') and not vis(page, '#f-row_1-load'))
        check('resting: one bar, the rest bar takes the Next bar\'s place and ends in Next', until(lambda: page.evaluate("(() => { const r = document.querySelector('#restbar'), f = document.querySelector('#focusbar'), n = document.querySelector('#rest-next'); return !r.hidden && !!r.getClientRects().length && !f.getClientRects().length && !!n.getClientRects().length && Math.abs(r.getBoundingClientRect().bottom - innerHeight) <= 1; })()")))
        # a typed, unticked value survives switching away and back
        page.fill('#f-bench_2-reps', '7'); page.fill('#f-bench_2-load', '62.5')
        page.evaluate('document.activeElement.blur()') # the keyboard goes down, the bar comes back
        next_exercise(page)
        check('Next shows the next exercise', vis(page, '#f-row_1-load') and not vis(page, '#f-bench_2-load'))
        check('the chip follows', chips.nth(1).get_attribute('aria-current') == 'true')
        page.click('.fchip >> nth=0')
        check('a chip jumps back', vis(page, '#f-bench_2-load'))
        check('the draft is kept', page.input_value('#f-bench_2-load') == '62.5' and page.input_value('#f-bench_2-reps') == '7')
        page.click('.fchip >> nth=2')
        check('last exercise: the bar is Finish workout', (page.locator('#focus-next').is_disabled() if LOOK2 else page.locator('#focus-next').count() == 0) and 'Finish' in page.text_content('#focusbar'), page.text_content('#focusbar'))
        # all exercises
        show_all(page)
        check('All exercises shows every card', vis(page, '#f-bench_1-load') and vis(page, '#f-row_1-load') and vis(page, '#f-curl_1-load'))
        check('and hides chips and the bar', not vis(page, '.fchip') and not vis(page, '#focusbar'))
        check('the choice is remembered on this device', page.evaluate("localStorage.getItem('yc-focus')") == '"all"')
        settled(page); page.reload()
        until(lambda: page.is_visible('#resume-btn') or page.is_visible('#f-bench_1-load'), 10)
        if page.is_visible('#resume-btn'): page.click('#resume-btn')
        page.wait_for_timeout(1500)
        page.wait_for_selector('#f-bench_1-load', state='visible')
        check('still all exercises after a reload', vis(page, '#f-row_1-load'))
        show_all(page, False)
        check('back to one at a time', not vis(page, '#f-curl_1-load') and vis(page, '.fchip'))
        check('no horizontal overflow', page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
    session_ok(pw, be, phone, 'phone', width=390)

    be = Backend(); seed(be)
    def wide(page):
        open_day(page)
        check('wide: a list of exercises on the left, one card on the right', page.locator('.fchip').count() == 3 and vis(page, '#f-bench_1-load') and not vis(page, '#f-row_1-load'))
        check('wide: no Next bar and no toggle', not vis(page, '#focusbar') and not vis(page, '#focus-toggle'))
        check('wide: the list sits left of the card', page.evaluate("(() => { const a = document.querySelector('.fchip').getBoundingClientRect(), b = document.querySelector('#session .ex:not(.off)').getBoundingClientRect(); return a.right <= b.left + 1; })()"))
        check('wide: note and Add exercise sit under the card, right of the list, so the sticky list never covers them', page.evaluate("(() => { const a = document.querySelector('.fchip').getBoundingClientRect(), f = document.querySelector('#session .sess-foot').getBoundingClientRect(), c = document.querySelector('#session .ex:not(.off)').getBoundingClientRect(); return f.left >= a.right - 1 && f.top >= c.bottom - 1; })()"))
        page.click('.fchip >> nth=1')
        check('wide: picking an exercise shows it', vis(page, '#f-row_1-load') and not vis(page, '#f-bench_1-load'))
        check('wide: no horizontal overflow', page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
    session_ok(pw, be, wide, 'wide', width=1280)
    no_outside_requests()
done()
