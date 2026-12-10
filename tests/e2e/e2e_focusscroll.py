"""Moving between exercises on a phone: the new card slides in from the side you move towards, and the page scrolls to the first open set."""
from harness import *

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
        check('eight sets ticked', until(lambda: '8/10' in page.locator('.fchip >> nth=0').inner_text()), page.locator('.fchip >> nth=0').inner_text())

        page.click("#rest-next:visible, #focus-next:visible")
        check('Next shows the next exercise', until(lambda: vis(page, '#f-row_1-load') and not vis(page, '#f-bench_9-load')))
        check('moving forward: the card slides in from the right', dx(page, '#f-row_1-load') == '28px', dx(page, '#f-row_1-load'))
        check('the card plays the entrance animation', page.evaluate("document.querySelector('#f-row_1-load').closest('.ex').classList.contains('enter')"))
        check('a fresh exercise sits at the top', until(lambda: scroll_settled(page) and page.evaluate('scrollY') == 0), page.evaluate('scrollY'))

        page.click('.fchip >> nth=0')
        check('moving back: the card slides in from the left', dx(page, '#f-bench_9-load') == '-28px', dx(page, '#f-bench_9-load'))
        check('the page scrolls down to the first open set', until(lambda: scroll_settled(page) and in_view(page, '.set:has(#f-bench_9-load)'), 8), page.evaluate('scrollY'))
        check('and not all the way down', page.evaluate('scrollY') > 0)

        page.click("#rest-next:visible, #focus-next:visible")
        check('the next exercise starts at the top again', until(lambda: scroll_settled(page) and page.evaluate('scrollY') == 0 and vis(page, '#f-row_1-load')))
        check('no horizontal overflow', page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
    session_ok(pw, be, phone, 'phone', width=390)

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
