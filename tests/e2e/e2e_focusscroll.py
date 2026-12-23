"""Moving between exercises on a phone: the new card fades in where it is (no sideways slide), the chip row keeps its place,
the page does not bounce past its ends, and the page scrolls to the first open set."""
import harness
from harness import *

harness.MOTION = True  # this file is about what moves

def seed(be):
    seed_root(be)
    for ex, nm, g in (('bench', 'Bench press', 'Chest'), ('row', 'Row', 'Back'), ('curl', 'Curl', 'Arms')):
        seed_exercise(be, ex, nm, g)
    seed_template(be, 'push', 'Push day', [item('bench', 1, 10, '8'), item('row', 2, 2, '8'), item('curl', 3, 2, '8')], weekday=WEEKDAY)

def scroll_settled(page):
    """true once the page has stopped scrolling"""
    a = page.evaluate('scrollY'); page.wait_for_timeout(250); return page.evaluate('scrollY') == a
def in_view(page, sel):
    return page.evaluate("(s) => { const r = document.querySelector(s).getBoundingClientRect(); return r.top >= 0 && r.bottom <= innerHeight; }", sel)
def dx(page, sel): return page.evaluate("(s) => document.querySelector(s).closest('.ex').style.getPropertyValue('--dx')", sel)

with browse() as pw:
    be = Backend(); seed(be)
    def phone(page):
        page.set_viewport_size({'width': 390, 'height': 700})
        start_workout(page, button='text=Start Push day', ready='#sess-chips')
        for n in range(1, 9):
            log_set(page, 'bench_%d' % n, 60, 8)
        check('the page and its sticky bars do not bounce past the top or bottom', page.evaluate("getComputedStyle(document.documentElement).overscrollBehaviorY + ' ' + getComputedStyle(document.body).overscrollBehaviorY") == 'none none')
        check('eight sets ticked', until(lambda: '8/10' in page.locator('.fchip >> nth=0').inner_text()), page.locator('.fchip >> nth=0').inner_text())

        next_exercise(page)
        check('Next shows the next exercise', until(lambda: vis(page, '#f-row_1-load') and not vis(page, '#f-bench_9-load')))
        check('moving forward: the card fades in without moving sideways', dx(page, '#f-row_1-load') == '0px', dx(page, '#f-row_1-load'))
        check('the card plays the entrance animation', page.evaluate("document.querySelector('#f-row_1-load').closest('.ex').classList.contains('enter')"))
        check('a fresh exercise sits at the top', until(lambda: scroll_settled(page) and page.evaluate('scrollY') == 0), page.evaluate('scrollY'))

        page.click('.fchip >> nth=0')
        check('moving back: no sideways slide either', dx(page, '#f-bench_9-load') == '0px', dx(page, '#f-bench_9-load'))
        check('the page scrolls down to the first open set', until(lambda: scroll_settled(page) and in_view(page, '.set:has(#f-bench_9-load)'), 8), page.evaluate('scrollY'))
        check('and not all the way down', LOOK2 or page.evaluate('scrollY') > 0) # the new look has the set to do at the top

        next_exercise(page)
        check('the next exercise starts at the top again', until(lambda: scroll_settled(page) and page.evaluate('scrollY') == 0 and vis(page, '#f-row_1-load')))
        check('no horizontal overflow', page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
    session_ok(pw, be, phone, 'phone', width=390)

    # the chip row stays put: a tick updates the chips in place, and moving on scrolls the row only when the chip is out of view
    be = Backend()
    seed_root(be)
    names = [('ex%d' % k, 'Row %d' % k) for k in range(1, 9)]
    for ex, nm in names: seed_exercise(be, ex, nm, 'Chest')
    seed_template(be, 'long', 'Long day', [item(ex, k + 1, 2, '8') for k, (ex, nm) in enumerate(names)], weekday=WEEKDAY)
    def chips(page):
        page.set_viewport_size({'width': 390, 'height': 700})
        start_workout(page, ex='ex1', button='text=Start Long day', ready='#sess-chips')
        row = '#sess-chips .chips'
        check('the chips overflow the row', page.evaluate("(s) => { const r = document.querySelector(s); return r.scrollWidth > r.clientWidth; }", row))
        page.evaluate("document.querySelectorAll('#sess-chips .fchip')[0].dataset.mark = 'same'")
        page.evaluate("(s) => document.querySelector(s).scrollLeft = 60", row); page.wait_for_timeout(300)
        was = page.evaluate("(s) => document.querySelector(s).scrollLeft", row); log_set(page, 'ex1_1', 60, 8); page.wait_for_timeout(300)
        check('a tick keeps the same chip buttons', page.evaluate("document.querySelectorAll('#sess-chips .fchip')[0].dataset.mark") == 'same')
        check('a tick does not move the chip row', page.evaluate("(s) => document.querySelector(s).scrollLeft", row) == was > 0, page.evaluate("(s) => document.querySelector(s).scrollLeft", row))
        page.evaluate("(s) => document.querySelector(s).scrollLeft = 0", row)
        y0 = page.evaluate('scrollX')
        inview = page.evaluate("(() => { const r = document.querySelector('#sess-chips .chips').getBoundingClientRect(); const b = document.querySelectorAll('#sess-chips .fchip')[1].getBoundingClientRect(); return b.left >= r.left + 24 && b.right <= r.right - 24; })()")
        check('(the second chip is in view)', inview)
        page.click('#sess-chips .fchip >> nth=1'); page.wait_for_timeout(500)
        if LOOK2: check('the exercise you open stands in the middle: the one before and the next one beside it', page.evaluate("(() => { const r = document.querySelector('#sess-chips .chips').getBoundingClientRect(); return [...document.querySelectorAll('#sess-chips .fchip')].slice(0, 3).every((c) => { const b = c.getBoundingClientRect(); return b.left >= r.left && b.right <= r.right; }); })()"))
        else: check('a chip in view: the row stays where it is', page.evaluate("(s) => document.querySelector(s).scrollLeft", row) == 0, page.evaluate("(s) => document.querySelector(s).scrollLeft", row))
        for k in range(5): next_exercise(page); page.wait_for_timeout(350)
        vis_chip = page.evaluate("(() => { const c = document.querySelector('#sess-chips .fchip[aria-current=true]'), r = c.parentElement.getBoundingClientRect(), b = c.getBoundingClientRect(); return b.left >= r.left && b.right <= r.right; })()")
        check('a chip out of view: the row brings it in', vis_chip)
        check('the page never scrolls sideways', page.evaluate('scrollX') == y0 == 0 and page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
    session_ok(pw, be, chips, 'chips', width=390)

    be = Backend(); seed(be)
    def calm(page):
        page.emulate_media(reduced_motion='reduce')
        page.set_viewport_size({'width': 390, 'height': 700})
        start_workout(page, button='text=Start Push day', ready='#sess-chips', settle=0)
        page.click('#focus-next')
        check('reduced motion: the exercise still changes', until(lambda: vis(page, '#f-row_1-load')))
        check('reduced motion: no entrance animation', not page.evaluate("document.querySelector('#f-row_1-load').closest('.ex').classList.contains('enter')"))
    session_ok(pw, be, calm, 'reduced motion', width=390)
    no_outside_requests()
done()
